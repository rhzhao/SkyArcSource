//! SKY259_R02 design3: GPU time of everything one frame submitted.
//!
//! `flight_time::sample_next` times only the first submission after it is
//! armed, skips failed command buffers and writes nothing for a frame of one
//! second or more. `flight_time::track_submission` returns every buffer that
//! wgpu commits on this thread inside its closure. Wrap encoding and submit in
//! it, then read the buffers here. A frame is either measured or an error.
use crate::gpu::Gpu;
use metal::objc::{msg_send, rc::autoreleasepool, runtime::Object, sel, sel_impl};
use std::{
    ffi::{c_char, CStr},
    fs::File,
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};
use w::hal::metal::flight_time::track_submission;
use wgpu as w;

/// wgpu-hal renames the last command buffer of every submission to this.
const SIGNAL: &str = "(wgpu internal) Signal";
/// wgpu's queued uploads. A submission of uploads alone is named SIGNAL.
const UPLOAD: &str = "(wgpu internal) PendingWrites";
/// These may be empty. Metal need not give an empty buffer any GPU time.
const QUIET: [&str; 3] = [
    UPLOAD,
    "(wgpu internal) Transit",
    "(wgpu internal) Pre Pass",
];
const COMPLETED: u32 = 4;
/// Allowed excess of the GPU envelope over the CPU wall time. Not calibrated.
const WALL_SLACK: u64 = 50_000;

struct Part {
    status: u32,
    /// Seconds, as Metal reports them.
    start: f64,
    end: f64,
    label: String,
    queue: usize,
}

/// All times in ns.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Envelope {
    pub submissions: usize,
    pub commands: usize,
    /// Empty wgpu-internal buffers without GPU times.
    pub untimed: usize,
    /// First GPU start to last GPU end, including gaps. With more than one
    /// submission the gaps include CPU encoding between them.
    pub span: u64,
    /// Union of the buffers' intervals.
    pub busy: u64,
    pub upload: u64,
}

fn envelope(parts: &[Part], wall: u64) -> Result<Envelope, String> {
    let Some(tail) = parts.last() else {
        return Err("nothing reached Metal".into());
    };
    let (mut spans, mut uploads, mut untimed) = (Vec::new(), Vec::new(), 0);
    for p in parts {
        let Part {
            status,
            start,
            end,
            label,
            queue,
        } = p;
        if *status != COMPLETED {
            return Err(format!("'{label}' ended with Metal status {status}"));
        }
        if *queue != tail.queue {
            return Err(format!("'{label}' ran on another queue"));
        }
        if *start == 0. && *end == 0. {
            if !QUIET.contains(&label.as_str()) {
                return Err(format!("'{label}' has no GPU time"));
            }
            untimed += 1;
            continue;
        }
        // Written so that NaN fails too.
        if !(*start > 0. && *end >= *start && end.is_finite()) {
            return Err(format!("'{label}' has GPU times {start} to {end}"));
        }
        let span = ((start * 1e9).round() as u64, (end * 1e9).round() as u64);
        spans.push(span);
        if label == UPLOAD {
            uploads.push(span);
        }
    }
    if tail.label != SIGNAL {
        return Err(format!("the last buffer is '{}'", tail.label));
    }
    let busy = union(&mut spans);
    // `tail` is timed, so there is at least one span. `union` sorted them.
    let first = spans[0].0;
    let last = spans.iter().map(|s| s.1).max().unwrap();
    let span = last - first;
    if span == 0 {
        return Err("zero GPU time".into());
    }
    if span > wall + WALL_SLACK {
        return Err(format!("GPU time {span} ns exceeds the wall time {wall} ns"));
    }
    Ok(Envelope {
        submissions: parts.iter().filter(|p| p.label == SIGNAL).count(),
        commands: parts.len(),
        untimed,
        span,
        busy,
        upload: union(&mut uploads),
    })
}

fn union(spans: &mut [(u64, u64)]) -> u64 {
    spans.sort_unstable();
    let (mut total, mut edge) = (0u64, 0u64);
    for &mut (a, b) in spans {
        total += b.saturating_sub(a.max(edge));
        edge = edge.max(b);
    }
    total
}

fn part(cmd: &metal::CommandBufferRef) -> Part {
    use metal::foreign_types::ForeignTypeRef;
    let raw = cmd.as_ptr().cast::<Object>();
    // SAFETY: a live MTLCommandBuffer. GPUStartTime and GPUEndTime are
    // CFTimeInterval properties, `commandQueue` an object, only compared.
    // `label` is a nullable NSString, copied before the caller's autorelease
    // pool ends.
    unsafe {
        let queue: *mut Object = msg_send![raw, commandQueue];
        let label: *mut Object = msg_send![raw, label];
        let text: *const c_char = if label.is_null() {
            std::ptr::null()
        } else {
            msg_send![label, UTF8String]
        };
        Part {
            status: cmd.status() as u32,
            start: msg_send![raw, GPUStartTime],
            end: msg_send![raw, GPUEndTime],
            label: if text.is_null() {
                String::new()
            } else {
                CStr::from_ptr(text).to_string_lossy().into_owned()
            },
            queue: queue as usize,
        }
    }
}

/// `start` is from before the frame's first submission. The wall time is taken
/// after the wait, so a frame that really is slow still passes.
fn read(commands: &[metal::CommandBuffer], start: Instant) -> Result<(Envelope, usize), String> {
    for c in commands {
        c.wait_until_completed();
    }
    let wall = start.elapsed().as_nanos() as u64;
    let parts: Vec<Part> = autoreleasepool(|| commands.iter().map(|c| part(c)).collect());
    let time = envelope(&parts, wall)?;
    Ok((time, parts[0].queue))
}

/// Submit and finish uploads queued while a view was being built, so that its
/// first frame does not carry them. Call it outside `track_submission`.
pub(super) fn flush(gpu: &Gpu) {
    let commands = track_submission(|| {
        gpu.queue.submit(None::<w::CommandBuffer>);
    });
    gpu.device.poll(w::Maintain::Wait);
    for c in &commands {
        c.wait_until_completed();
        assert_eq!(c.status() as u32, COMPLETED, "setup upload failed");
    }
}

/// Reads each frame and keeps the breakdown that frames.csv has no columns for.
pub(super) struct Meter {
    out: BufWriter<File>,
    queue: Option<usize>,
    detail: Option<BufWriter<File>>,
    parts: Vec<Part>,
}
impl Meter {
    pub(super) fn new(path: &Path) -> Self {
        let mut out = BufWriter::new(File::create(path).unwrap());
        writeln!(
            out,
            "frame,period,source_id,submissions,commands,untimed,span_ns,busy_ns,upload_ns,gap_ns"
        )
        .unwrap();
        let detail=(std::env::var("S259_PARTS").as_deref()==Ok("1")).then(|| {
            let mut w=BufWriter::new(File::create(path.with_file_name("passes.csv")).unwrap());
            writeln!(w,"frame,period,source_id,ordinal,label,start_ns,end_ns,duration_ns").unwrap();
            w
        });
        Self { out, queue: None, detail, parts:Vec::new() }
    }

    pub(super) fn read(
        &mut self,
        commands: &[metal::CommandBuffer],
        start: Instant,
    ) -> Result<Envelope, String> {
        let (time, queue) = if self.detail.is_none() { read(commands,start)? } else {
            for cmd in commands {cmd.wait_until_completed();}
            let wall=start.elapsed().as_nanos() as u64;
            self.parts=autoreleasepool(|| commands.iter().map(|c|part(c)).collect());
            (envelope(&self.parts,wall)?,self.parts[0].queue)
        };
        if *self.queue.get_or_insert(queue) != queue {
            return Err("the frame ran on another queue than earlier frames".into());
        }
        Ok(time)
    }

    pub(super) fn row(&mut self, frame: usize, period: usize, id: usize, e: &Envelope) {
        if let Some(w)=self.detail.as_mut(){
            let base=self.parts.iter().map(|p|p.start).filter(|t|*t>0.).fold(f64::INFINITY,f64::min);
            for (idx,p) in self.parts.iter().enumerate(){
                let ns=|t:f64|((t-base)*1e9).round() as u64;
                let (a,b)=(ns(p.start),ns(p.end));
                writeln!(w,"{frame},{period},{id},{idx},{},{a},{b},{}",p.label.replace(','," "),b.saturating_sub(a)).unwrap();
            }
        }
        writeln!(
            self.out,
            "{frame},{period},{id},{},{},{},{},{},{},{}",
            e.submissions,
            e.commands,
            e.untimed,
            e.span,
            e.busy,
            e.upload,
            e.span - e.busy
        )
        .unwrap();
    }
}
impl Drop for Meter {
    fn drop(&mut self) {
        // BufWriter ignores errors when it flushes on drop.
        if !std::thread::panicking() {
            self.out.flush().unwrap(); if let Some(w)=self.detail.as_mut(){w.flush().unwrap();}
        }
    }
}

mod tests {
    use super::*;
    use std::{
        sync::{
            atomic::{AtomicU32, Ordering},
            Arc,
        },
        time::Duration,
    };
    use w::hal::metal::flight_time::sample_next;

    const TRANSIT: &str = "(wgpu internal) Transit";
    const WALL: u64 = 10_000_000_000;

    /// Times in ms after an arbitrary boot time.
    fn at(start: f64, end: f64, label: &str) -> Part {
        Part {
            status: COMPLETED,
            start: 5000. + start / 1e3,
            end: 5000. + end / 1e3,
            label: label.into(),
            queue: 1,
        }
    }
    fn empty(label: &str) -> Part {
        Part {
            start: 0.,
            end: 0.,
            ..at(0., 0., label)
        }
    }
    /// Upload 0-1 ms, gap, "coast" 2-6 ms, last pass 5-9 ms.
    fn frame() -> Vec<Part> {
        vec![
            at(0., 1., UPLOAD),
            empty(TRANSIT),
            at(2., 6., "coast"),
            at(5., 9., SIGNAL),
        ]
    }
    fn near(ns: u64, ms: f64) -> bool {
        // f64 seconds near 5000 resolve to about 1 ps.
        (ns as f64 - ms * 1e6).abs() < 2.
    }

    /// The arithmetic of `flight_time::attach`, in us. 0 means not written.
    fn callback(parts: &[Part]) -> u64 {
        let good = || parts.iter().filter(|p| p.end >= p.start && p.start > 0.);
        let first = good().map(|p| (p.start * 1e9) as u64).min();
        let last = good().map(|p| (p.end * 1e9) as u64).max();
        let us = last.unwrap_or(0).saturating_sub(first.unwrap_or(u64::MAX)) / 1000;
        if (1..1_000_000).contains(&us) {
            us
        } else {
            0
        }
    }

    #[test]
    fn envelope259_covers_every_buffer() {
        let e = envelope(&frame(), WALL).unwrap();
        assert!(near(e.span, 9.) && near(e.busy, 8.) && near(e.upload, 1.));
        assert_eq!((e.submissions, e.commands, e.untimed), (1, 4, 1));

        // Work submitted while the scene was still being encoded.
        let mut parts = vec![at(-6., -4., SIGNAL)];
        parts.extend(frame());
        let e = envelope(&parts, WALL).unwrap();
        assert!(near(e.span, 15.) && near(e.busy, 10.));
        assert_eq!((e.submissions, e.commands), (2, 5));

        // Completion order does not matter, and nested intervals count once.
        let parts = [at(3., 4., "b"), at(1., 8., "a"), at(5., 6., SIGNAL)];
        let e = envelope(&parts, WALL).unwrap();
        assert!(near(e.span, 7.) && near(e.busy, 7.));
    }

    #[test]
    fn envelope259_keeps_slow_frames() {
        for ms in [999., 1000., 1500., 4000.] {
            let mut parts = frame();
            parts[3].end = 5000. + ms / 1e3;
            assert!(near(envelope(&parts, WALL).unwrap().span, ms));
            // The callback loses the frame from one second on.
            assert_eq!(callback(&parts) == 0, ms >= 1000., "{ms}");
        }
        // Under one microsecond is also a result, not a missing one.
        let parts = [at(1., 1.0005, SIGNAL)];
        assert!(near(envelope(&parts, WALL).unwrap().span, 0.0005));
        assert_eq!(callback(&parts), 0);
    }

    #[test]
    fn envelope259_reports_every_fault() {
        type Break = fn(&mut Vec<Part>);
        let faults: [(&str, Break); 13] = [
            ("nothing reached Metal", |p| p.clear()),
            // Metal's error status, with and without times.
            ("status 5", |p| p[3] = Part { status: 5, ..empty(SIGNAL) }),
            ("status 5", |p| p[2].status = 5),
            ("status 3", |p| p[3].status = 3),
            ("'coast' has no GPU time", |p| p[2] = empty("coast")),
            ("Signal' has no GPU time", |p| p[3] = empty(SIGNAL)),
            ("GPU times", |p| p[2].end = 0.),
            ("GPU times", |p| p[2].start = 0.),
            ("GPU times", |p| p[2].start = f64::NAN),
            ("GPU times", |p| p[2].end = f64::INFINITY),
            ("another queue", |p| p[2].queue = 2),
            ("the last buffer is", |p| p[3].label = "post".into()),
            ("zero GPU time", |p| *p = vec![at(1., 1., SIGNAL)]),
        ];
        for (n, (want, fault)) in faults.into_iter().enumerate() {
            let mut parts = frame();
            fault(&mut parts);
            let why = envelope(&parts, WALL).unwrap_err();
            assert!(why.contains(want), "fault {n}: {why}");
        }
        assert!(envelope(&frame(), 8_000_000).unwrap_err().contains("wall"));

        // The callback turns a failed last pass into a faster frame.
        let mut parts = frame();
        parts[3] = Part {
            status: 5,
            ..empty(SIGNAL)
        };
        assert!(callback(&frame()).abs_diff(9000) <= 1);
        assert!(callback(&parts).abs_diff(6000) <= 1);
    }

    /// A candidate cannot open its own scope inside the frame unnoticed.
    #[test]
    #[should_panic]
    fn envelope259_nested_scope_panics() {
        track_submission(|| {
            track_submission(|| ());
        });
    }

    const SIDE: u32 = 1024;

    fn clear(gpu: &Gpu, view: &w::TextureView) -> w::CommandBuffer {
        let mut enc = gpu.device.create_command_encoder(&Default::default());
        enc.begin_render_pass(&w::RenderPassDescriptor {
            label: Some("envelope259 clear"),
            color_attachments: &[Some(w::RenderPassColorAttachment {
                view,
                resolve_target: None,
                ops: w::Operations {
                    load: w::LoadOp::Clear(w::Color::BLACK),
                    store: w::StoreOp::Store,
                },
            })],
            ..Default::default()
        });
        enc.finish()
    }

    fn open() -> (Gpu, w::TextureView) {
        let gpu = pollster::block_on(Gpu::open(None, [SIDE; 2]));
        let usage = w::TextureUsages::COPY_SRC;
        let target =
            crate::gpu::attachment(&gpu.device, [SIDE; 2], crate::gpu::OUTPUT, 1, usage);
        let view = target.create_view(&Default::default());
        flush(&gpu);
        (gpu, view)
    }

    fn timed(gpu: &Gpu, work: impl FnOnce()) -> Envelope {
        let start = Instant::now();
        let commands = track_submission(work);
        gpu.device.poll(w::Maintain::Wait);
        read(&commands, start).unwrap().0
    }

    #[test]
    #[ignore = "Requires a Mac GPU"]
    fn envelope259_gpu_counts_inner_submissions() {
        let (gpu, view) = open();
        for _ in 0..8 {
            let submit = || {
                gpu.queue.submit(Some(clear(&gpu, &view)));
            };
            // The old wiring: the inner submission falls outside the scope.
            submit();
            let partial = timed(&gpu, submit);
            let slot = Arc::new(AtomicU32::new(0));
            sample_next(Some(slot.clone()));
            let whole = timed(&gpu, || {
                submit();
                submit();
            });
            sample_next(None);
            std::thread::sleep(Duration::from_millis(20));
            let first = slot.load(Ordering::Acquire);
            println!("partial {partial:?}\nwhole {whole:?}\ncallback {first} us");
            assert_eq!((partial.submissions, whole.submissions), (1, 2));
            assert_eq!(whole.commands, 2 * partial.commands);
            // The callback saw only the first of the two.
            assert!(first > 0 && u64::from(first) * 1000 < whole.span);
        }
    }

    #[test]
    #[ignore = "Requires a Mac GPU"]
    fn envelope259_gpu_flush_removes_setup_uploads() {
        let (gpu, view) = open();
        let size = 32 << 20;
        let buffer = gpu.device.create_buffer(&w::BufferDescriptor {
            label: Some("envelope259 setup"),
            size,
            usage: w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let data = vec![1u8; size as usize];
        for _ in 0..4 {
            gpu.queue.write_buffer(&buffer, 0, &data);
            let dirty = timed(&gpu, || {
                gpu.queue.submit(Some(clear(&gpu, &view)));
            });
            gpu.queue.write_buffer(&buffer, 0, &data);
            flush(&gpu);
            let clean = timed(&gpu, || {
                gpu.queue.submit(Some(clear(&gpu, &view)));
            });
            println!("dirty {dirty:?}\nclean {clean:?}");
            assert!(dirty.upload > 0);
            assert_eq!(clean.upload, 0);
            assert_eq!(clean.commands + 1, dirty.commands);
        }
    }
}
