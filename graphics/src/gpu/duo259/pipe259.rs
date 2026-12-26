//! SKY259_R02 r3: replay with up to three submissions in flight.
//!
//! Enabled by S259_INFLIGHT=1..3. Without it duo259 keeps its serial loop.
//! Every frame owns a sequence number, its Metal command buffers and its own
//! callback slot, so results are matched by submission and never by arrival.
//! Rows are written when a view is drained. check.py repeats the verdicts.
use crate::gpu::{attachment, Gpu};
use metal::objc::{msg_send, rc::autoreleasepool, runtime::Object, sel, sel_impl};
use std::{
    collections::VecDeque,
    env,
    ffi::{c_char, CStr},
    fs::File,
    io::{self, BufWriter, Write},
    ops::Range,
    path::Path,
    sync::{
        atomic::{AtomicU32, Ordering},
        Arc,
    },
    time::{Duration, Instant},
};
use w::hal::metal::flight_time::{sample_next, track_submission};
use wgpu as w;

/// wgpu-hal renames the last command buffer of every submission to this.
const SIGNAL: &str = "(wgpu internal) Signal";
/// These may be empty. Metal need not give an empty buffer any GPU time.
const QUIET: [&str; 3] = [
    "(wgpu internal) PendingWrites",
    "(wgpu internal) Transit",
    "(wgpu internal) Pre Pass",
];
/// Allowed CPU/GPU clock disagreement in ns. Not calibrated.
const CLOCK_SLACK: u64 = 50_000;
const COMPLETED: u32 = 4;
const ERROR: u32 = 5;

/// Appended to the header and rows of frames.csv in this mode.
pub(super) const COLUMNS: &str = ",seq,inflight,phase,grade,end_gap_ms,own_ms,idle_ms,busy_ms,\
delay_ms,other_ms,room_ms,wait_ms,callback_us";

/// None selects the original serial loop.
pub(super) fn depth(capture: bool) -> Option<usize> {
    let depth = env::var("S259_INFLIGHT").map_or(0, |s| s.parse().expect("S259_INFLIGHT"));
    assert!(depth <= 3, "S259_INFLIGHT must be 0 to 3");
    assert!(depth == 0 || !capture, "captures need the serial loop");
    (depth > 0).then_some(depth)
}

/// Nanoseconds on the mach_absolute_time clock, the base GPUStartTime uses.
/// `judge` rejects frames when the two clocks disagree.
fn now() -> u64 {
    extern "C" {
        fn clock_gettime_nsec_np(clock: u32) -> u64;
    }
    const CLOCK_UPTIME_RAW: u32 = 8;
    // SAFETY: a Darwin libc function without pointers or preconditions.
    unsafe { clock_gettime_nsec_np(CLOCK_UPTIME_RAW) }
}

trait Job {
    fn done(&self) -> bool;
    fn wait(&self);
}

/// Submissions in order. Only the oldest may leave.
struct Lane<T: Job>(VecDeque<T>);
impl<T: Job> Lane<T> {
    /// Hand over finished jobs, oldest first, and block only while more than
    /// `keep` remain. Returns the time spent blocked.
    fn settle(&mut self, keep: usize, mut out: impl FnMut(T)) -> u64 {
        let mut waited = 0;
        while let Some(job) = self.0.front() {
            if !job.done() {
                if self.0.len() <= keep {
                    break;
                }
                let start = now();
                job.wait();
                waited += now() - start;
            }
            out(self.0.pop_front().unwrap());
        }
        waited
    }
}

#[derive(Clone, Copy, Default)]
pub(super) struct Meta {
    pub frame: usize,
    pub t: f32,
    pub leg: usize,
    pub period: usize,
    pub eye: [f32; 3],
    pub id: usize,
    pub pending: u8,
}

#[derive(Clone, Default)]
struct Shot {
    seq: u64,
    meta: Meta,
    /// Frame loop asks for room, encoding starts, submit is called, submit
    /// returns, completion is seen.
    ready: u64,
    begin: u64,
    submit: u64,
    submitted: u64,
    seen: u64,
    /// The part of `ready..begin` spent blocked on the GPU.
    waited: u64,
    /// Frames in the lane including this one.
    depth: usize,
    callback: u32,
    parts: Range<usize>,
}

#[derive(Clone, Copy)]
struct Part {
    status: u32,
    start: u64,
    end: u64,
    label: usize,
}

struct Live {
    shot: Shot,
    commands: Vec<metal::CommandBuffer>,
    slot: Arc<AtomicU32>,
}
impl Job for Live {
    fn done(&self) -> bool {
        self.commands
            .iter()
            .rev()
            .all(|c| matches!(c.status() as u32, COMPLETED | ERROR))
    }
    fn wait(&self) {
        for c in &self.commands {
            c.wait_until_completed();
        }
    }
}

/// Everything retired since the last drain.
#[derive(Default)]
struct Section {
    shots: Vec<Shot>,
    slots: Vec<Arc<AtomicU32>>,
    parts: Vec<Part>,
    labels: Vec<String>,
}
impl Section {
    fn retire(&mut self, live: Live) {
        let mut shot = live.shot;
        shot.seen = now();
        let first = self.parts.len();
        autoreleasepool(|| {
            for c in &live.commands {
                let part = self.read(c);
                self.parts.push(part);
            }
        });
        shot.parts = first..self.parts.len();
        self.shots.push(shot);
        self.slots.push(live.slot);
    }

    fn read(&mut self, cmd: &metal::CommandBufferRef) -> Part {
        use metal::foreign_types::ForeignTypeRef;
        let raw = cmd.as_ptr().cast::<Object>();
        // SAFETY: a live MTLCommandBuffer. GPUStartTime and GPUEndTime are
        // CFTimeInterval properties. `label` is a nullable NSString, whose
        // UTF8String outlives this call inside `retire`'s autorelease pool.
        let (start, end, label): (f64, f64, &CStr) = unsafe {
            let label: *mut Object = msg_send![raw, label];
            let text: *const c_char = if label.is_null() {
                std::ptr::null()
            } else {
                msg_send![label, UTF8String]
            };
            (
                msg_send![raw, GPUStartTime],
                msg_send![raw, GPUEndTime],
                if text.is_null() {
                    c""
                } else {
                    CStr::from_ptr(text)
                },
            )
        };
        Part {
            status: cmd.status() as u32,
            // A negative or NaN time becomes 0, which counts as untimed.
            start: (start * 1e9).round() as u64,
            end: (end * 1e9).round() as u64,
            label: self.intern(&label.to_string_lossy()),
        }
    }

    fn intern(&mut self, label: &str) -> usize {
        self.labels
            .iter()
            .position(|l| l == label)
            .unwrap_or_else(|| {
                self.labels.push(label.to_owned());
                self.labels.len() - 1
            })
    }

    /// One result per frame. A rejected frame also breaks the chain that
    /// `gap`, `own` and `idle` of the next frame depend on.
    fn judge(&self, cap: usize) -> Vec<Result<Time, &'static str>> {
        let mut prev = None;
        self.shots
            .iter()
            .map(|shot| {
                let time = self.one(shot, cap, prev);
                prev = time.as_ref().ok().map(|t| t.last);
                time
            })
            .collect()
    }

    fn one(&self, s: &Shot, cap: usize, prev: Option<u64>) -> Result<Time, &'static str> {
        let parts = &self.parts[s.parts.clone()];
        let label = |p: &Part| self.labels[p.label].as_str();
        let marks = [s.ready, s.begin, s.submit, s.submitted, s.seen];
        if marks.windows(2).any(|m| m[0] > m[1]) || s.waited > s.begin - s.ready {
            return Err("marks");
        }
        if !(1..=cap).contains(&s.depth) {
            return Err("depth");
        }
        let signals = parts.iter().filter(|p| label(p) == SIGNAL).count();
        if signals != 1 || parts.last().is_none_or(|p| label(p) != SIGNAL) {
            return Err("submissions");
        }
        if parts.iter().any(|p| p.status != COMPLETED) {
            return Err("status");
        }
        let is_timed = |p: &Part| p.start > 0 && p.end > 0;
        if parts
            .iter()
            .any(|p| !is_timed(p) && !QUIET.contains(&label(p)))
        {
            return Err("untimed");
        }
        let mut spans: Vec<_> = parts
            .iter()
            .filter(|p| is_timed(p))
            .map(|p| (p.start, p.end))
            .collect();
        if spans.iter().any(|(a, b)| b < a) {
            return Err("reversed");
        }
        spans.sort_unstable();
        let (first, mut last, mut busy) = (spans[0].0, 0u64, 0u64);
        for (a, b) in spans {
            busy += b.saturating_sub(a.max(last));
            last = last.max(b);
        }
        if last - first < 1000 {
            return Err("zero");
        }
        if first + CLOCK_SLACK < s.submit || last > s.seen + CLOCK_SLACK {
            return Err("causal");
        }
        if prev.is_some_and(|p| last < p) {
            return Err("order");
        }
        // The callback reads the same Metal times. It checks pairing and
        // delivery and is not an independent clock.
        let us = (last - first) / 1000;
        if s.callback > 0 && us.abs_diff(s.callback.into()) > 2 {
            return Err("callback");
        }
        Ok(Time {
            grade: if s.callback > 0 {
                "confirmed"
            } else {
                "single"
            },
            first,
            last,
            busy,
            chain: prev.map(|p| Chain {
                gap: last - p,
                own: last - first.max(p),
                idle: first.saturating_sub(p),
            }),
        })
    }

    fn log(&self, out: &mut impl Write, cap: usize) -> io::Result<()> {
        let Some(head) = self.shots.first() else {
            return Ok(());
        };
        let count = self.shots.len();
        writeln!(out, "R,{},{},{count}", head.meta.period, head.meta.id)?;
        for (s, time) in self.shots.iter().zip(self.judge(cap)) {
            writeln!(
                out,
                "F,{},{},{},{},{},{},{},{},{},{},{}",
                s.seq,
                s.meta.frame,
                s.ready,
                s.begin,
                s.submit,
                s.submitted,
                s.seen,
                s.waited,
                s.depth,
                s.callback,
                s.parts.len()
            )?;
            for p in &self.parts[s.parts.clone()] {
                let label = self.labels[p.label].replace(['\n', '\r'], " ");
                writeln!(
                    out,
                    "B,{},{},{},{},{label}",
                    s.seq, p.status, p.start, p.end
                )?;
            }
            writeln!(out, "V,{},{}", s.seq, verdict(&time))?;
        }
        Ok(())
    }

    /// The original columns, then COLUMNS. A rejected frame has gpu_ms 0, which
    /// tools/run.py already treats as invalid.
    fn rows(&self, out: &mut impl Write, cap: usize) -> io::Result<()> {
        let ms = |ns: u64| ns as f64 / 1e6;
        let maybe = |ns: Option<u64>| ns.map_or(String::new(), |ns| format!("{:.6}", ms(ns)));
        for (n, (s, time)) in self.shots.iter().zip(self.judge(cap)).enumerate() {
            let m = &s.meta;
            let good = time.as_ref().ok();
            let [x, y, z] = m.eye;
            write!(
                out,
                "{},{:.6},{},{},{:.6},{:.6},{:.6},{x:.5},{y:.5},{z:.5},{:.6},{},{},{}",
                m.frame,
                m.t,
                m.leg,
                m.period,
                ms(s.submit - s.begin),
                good.map_or(0., |g| ms(g.last.saturating_sub(s.begin))),
                good.map_or(0., |g| ms(g.last - g.first)),
                ms(s.submitted - s.submit),
                m.pending,
                s.parts.len(),
                m.id
            )?;
            let phase = if n < cap {
                "fill"
            } else if n + cap >= self.shots.len() {
                "tail"
            } else {
                "run"
            };
            let chain = good.and_then(|g| g.chain);
            let other = n
                .checked_sub(1)
                .map(|p| s.ready.saturating_sub(self.shots[p].submitted));
            writeln!(
                out,
                ",{},{cap},{phase},{},{},{},{},{},{},{},{},{},{}",
                s.seq,
                time.as_ref().map_or_else(|e| *e, |g| g.grade),
                maybe(chain.map(|c| c.gap)),
                maybe(chain.map(|c| c.own)),
                maybe(chain.map(|c| c.idle)),
                maybe(good.map(|g| g.busy)),
                maybe(good.map(|g| g.first.saturating_sub(s.submit))),
                maybe(other),
                maybe(Some(s.begin - s.ready)),
                maybe(Some(s.waited)),
                s.callback
            )?;
        }
        Ok(())
    }
}

/// GPU times in ns.
#[derive(Clone, Copy, Debug)]
struct Time {
    grade: &'static str,
    first: u64,
    last: u64,
    /// Union of this frame's command buffers.
    busy: u64,
    chain: Option<Chain>,
}

/// Relative to the end of the previous frame. `gap == own + idle`.
#[derive(Clone, Copy, Debug)]
struct Chain {
    /// End to end. Its mean over a steady run is the real frame time.
    gap: u64,
    /// This frame's time after the previous frame has ended.
    own: u64,
    /// The GPU had finished the previous frame and not started this one.
    idle: u64,
}

fn verdict(time: &Result<Time, &'static str>) -> String {
    match time {
        Err(why) => format!("{why},,,,,,"),
        Ok(t) => {
            let chain = t
                .chain
                .map_or(",,".into(), |c| format!("{},{},{}", c.gap, c.own, c.idle));
            format!("{},{},{},{},{chain}", t.grade, t.first, t.last, t.busy)
        }
    }
}

pub(super) struct Pipe {
    cap: usize,
    seq: u64,
    frames: usize,
    /// One target per frame in flight, like a swapchain. A shared one would
    /// serialise the frames.
    views: Vec<w::TextureView>,
    lane: Lane<Live>,
    section: Section,
    log: BufWriter<File>,
}
impl Pipe {
    pub(super) fn new(gpu: &Gpu, cap: usize, size: [u32; 2], out: &Path) -> Self {
        let views = (0..cap)
            .map(|_| {
                attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC)
                    .create_view(&Default::default())
            })
            .collect();
        let mut log = BufWriter::new(File::create(out.join("pipe.log")).unwrap());
        writeln!(log, "P259,1,{cap}").unwrap();
        Self {
            cap,
            seq: 0,
            frames: 0,
            views,
            lane: Lane(VecDeque::with_capacity(cap)),
            section: Section::default(),
            log,
        }
    }

    fn settle(&mut self, keep: usize) -> u64 {
        let Self { lane, section, .. } = self;
        lane.settle(keep, |live| section.retire(live))
    }

    /// Wait for room, then encode and submit one frame without waiting for it.
    pub(super) fn frame(
        &mut self,
        gpu: &Gpu,
        meta: Meta,
        draw: impl FnOnce(&mut w::CommandEncoder, &w::TextureView),
    ) {
        let ready = now();
        let waited = self.settle(self.cap - 1);
        let seq = self.seq;
        self.seq += 1;
        // Frame `seq - cap` has retired, so this target is free.
        let view = &self.views[seq as usize % self.cap];
        let slot = Arc::new(AtomicU32::new(0));
        let live = autoreleasepool(|| {
            let begin = now();
            let mut submit = 0;
            // Encoding is inside, so `one` rejects a frame whose draw submits.
            let commands = track_submission(|| {
                let mut encoder = gpu.device.create_command_encoder(&Default::default());
                draw(&mut encoder, view);
                let cmd = encoder.finish();
                sample_next(Some(slot.clone()));
                submit = now();
                gpu.queue.submit(Some(cmd));
            });
            let submitted = now();
            // A failed submission would leave this armed for the next one.
            sample_next(None);
            Live {
                shot: Shot {
                    seq,
                    meta,
                    ready,
                    begin,
                    submit,
                    submitted,
                    waited,
                    depth: self.lane.0.len() + 1,
                    ..Default::default()
                },
                commands,
                slot,
            }
        });
        self.lane.0.push_back(live);
    }

    /// Streaming state of the frame just submitted.
    pub(super) fn pending(&mut self, pending: bool) {
        if let Some(live) = self.lane.0.back_mut() {
            live.shot.meta.pending = pending.into();
        }
    }

    /// Finish every frame, then write this view. Nothing is carried over.
    pub(super) fn drain(&mut self, gpu: &Gpu, rows: &mut impl Write) {
        self.settle(0);
        gpu.device.poll(w::Maintain::Wait);
        // Callbacks can trail completion. One limit covers all of them.
        let limit = Instant::now() + Duration::from_millis(50);
        let Section { shots, slots, .. } = &mut self.section;
        for (shot, slot) in shots.iter_mut().zip(slots.drain(..)) {
            while slot.load(Ordering::Acquire) == 0 && Instant::now() < limit {
                std::thread::sleep(Duration::from_micros(50));
            }
            shot.callback = slot.load(Ordering::Acquire);
        }
        self.section.log(&mut self.log, self.cap).unwrap();
        self.section.rows(rows, self.cap).unwrap();
        self.frames += self.section.shots.len();
        self.section.shots.clear();
        self.section.parts.clear();
    }

    /// Without this footer check.py treats the log as truncated.
    pub(super) fn finish(mut self) {
        assert!(self.lane.0.is_empty(), "drain before finish");
        writeln!(self.log, "E,{}", self.frames).unwrap();
        self.log.flush().unwrap();
    }
}
impl Drop for Pipe {
    /// Also on panic, so that no submission outlives the run unnoticed.
    fn drop(&mut self) {
        self.lane.settle(0, drop);
    }
}

mod tests {
    use super::*;
    use std::cell::{Cell, RefCell};

    struct Fake<'a> {
        id: usize,
        finished: &'a Cell<usize>,
        waits: &'a RefCell<Vec<usize>>,
    }
    impl Job for Fake<'_> {
        fn done(&self) -> bool {
            self.id < self.finished.get()
        }
        fn wait(&self) {
            self.waits.borrow_mut().push(self.id);
            self.finished.set(self.id + 1);
        }
    }

    #[test]
    fn pipe259_lane_is_bounded_ordered_and_drained() {
        for cap in 1..=3 {
            // `ahead`: how many frames the GPU finishes by itself.
            for ahead in [0, 1, 5] {
                let (finished, waits) = (Cell::new(0), RefCell::new(Vec::new()));
                let mut lane = Lane(VecDeque::new());
                let mut out = Vec::new();
                for id in 0..20 {
                    if id % 6 == 5 {
                        finished.set(finished.get().max((id + 1).min(finished.get() + ahead)));
                    }
                    lane.settle(cap - 1, |j: Fake| out.push(j.id));
                    assert!(lane.0.len() < cap);
                    lane.0.push_back(Fake {
                        id,
                        finished: &finished,
                        waits: &waits,
                    });
                }
                lane.settle(0, |j| out.push(j.id));
                assert!(lane.0.is_empty());
                assert_eq!(out, (0..20).collect::<Vec<_>>());
                let waits = waits.borrow();
                assert!(waits.windows(2).all(|w| w[0] < w[1]));
                assert!(ahead > 0 || waits.len() == 20);
            }
        }
    }

    /// Cases and verdicts written by model.py.
    #[test]
    fn pipe259_matches_the_checker() {
        let golden = include_str!("pipe259.golden");
        let num = |s: &str| s.parse::<u64>().unwrap();
        let mut section = Section::default();
        let (mut cap, mut out, mut total) = (0, Vec::new(), 0);
        for line in golden.lines() {
            let f: Vec<_> = line.split(',').collect();
            if matches!(f[0], "R" | "E") {
                section.log(&mut out, cap).unwrap();
                total += section.shots.len();
                section = Section::default();
            }
            match f[0] {
                "P259" => {
                    cap = num(f[2]) as usize;
                    writeln!(out, "{line}").unwrap();
                }
                "R" => {
                    // The next F lines belong to this view.
                    section.labels = vec![format!("{},{}", f[1], f[2])];
                }
                "F" => {
                    let view: Vec<_> = section.labels[0].split(',').map(num).collect();
                    let at = section.parts.len();
                    section.shots.push(Shot {
                        seq: num(f[1]),
                        meta: Meta {
                            frame: num(f[2]) as usize,
                            period: view[0] as usize,
                            id: view[1] as usize,
                            ..Default::default()
                        },
                        ready: num(f[3]),
                        begin: num(f[4]),
                        submit: num(f[5]),
                        submitted: num(f[6]),
                        seen: num(f[7]),
                        waited: num(f[8]),
                        depth: num(f[9]) as usize,
                        callback: num(f[10]) as u32,
                        parts: at..at,
                    });
                }
                "B" => {
                    let label = section.intern(&f[5..].join(","));
                    section.parts.push(Part {
                        status: num(f[2]) as u32,
                        start: num(f[3]),
                        end: num(f[4]),
                        label,
                    });
                    section.shots.last_mut().unwrap().parts.end += 1;
                }
                "E" => writeln!(out, "E,{total}").unwrap(),
                "V" => {}
                kind => panic!("record {kind}"),
            }
        }
        assert!(total > 40);
        let out = String::from_utf8(out).unwrap();
        for (n, (ours, theirs)) in out.lines().zip(golden.lines()).enumerate() {
            assert_eq!(ours, theirs, "line {}", n + 1);
        }
        assert_eq!(out.lines().count(), golden.lines().count());
    }
}

// P2 paced261 Mac Dev diagnostic r4
pub(super) fn p2_now() -> u64 {
    now()
}
impl Pipe {
    // The two pilot binaries emitted 10 and 12-13 parts per frame.
    // Reserve in the P2-only path. These are capacities, never frame limits.
    pub(super) fn p2_reserve(&mut self, frames: usize) {
        self.section.shots.reserve_exact(frames);
        self.section.slots.reserve_exact(frames);
        self.section.parts.reserve_exact(frames * 16);
    }
    pub(super) fn p2_meta(&mut self, meta: Meta) {
        let live = self.lane.0.back_mut().expect("P2 just submitted");
        assert_eq!(live.shot.seq, meta.frame as u64);
        live.shot.meta = meta;
    }
}
