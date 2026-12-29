//! Runtime flight recorder for native Dev and A1. Timestamps are Core Animation
//! seconds, except for the simulator clock. No images, motion history surfaces,
//! command buffers or drawables are retained. Never wait on the render thread.
//! The HUD is still submission FPS. Only a positive presentedTime is a display.
use super::{pacing, render::View};
use crate::session::Session;
use block2::RcBlock;
use metal::{CommandBufferRef, MetalDrawableRef};
use objc::{
    class, msg_send,
    runtime::{Object, BOOL, YES},
    sel, sel_impl,
};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, BufWriter, Write},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering},
        mpsc::{sync_channel, SyncSender, TrySendError},
        Arc,
    },
    time::{Duration, Instant},
};
const PAGE: usize = 48;
// A long attempt or a long gap between attempts should not hold older rows
// hostage to one more drawable. Both times are already on the CA clock.
const SLOW: f64 = 0.100;
const QUEUE: usize = 8;
// Keep space for focus loss, two suspensions and terminal pages.
// Page and Flush count towards pages. One exit Flush may exceed CAPACITY.
// The launch's only Seal has its own slot, independent of the page count.
const FOCUS: usize = QUEUE + 1;
const SUSPEND: usize = FOCUS + 2;
const CAPACITY: usize = SUSPEND + 3;
const EXIT_LIMIT: usize = CAPACITY + 1;
const CHANNEL: usize = EXIT_LIMIT + 1;
// Host::exiting uses 480 ms. Client::active(false) uses 0 or 80 ms.
const EXIT_WAIT_MS: u64 = 480;
#[derive(Default)]
struct Backlog {
    pages: AtomicUsize,
    named_through: AtomicU64,
    through: AtomicU64,
    closed: AtomicBool,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    named_error: AtomicBool,
}
// Even an early open failure can leave pages at QUEUE, in which case a
// normal send never reaches the channel to observe disconnection.
struct CloseWriter<'a>(&'a Backlog);
impl Drop for CloseWriter<'_> {
    fn drop(&mut self) {
        self.0.closed.store(true, Ordering::Release);
    }
}
const SLOT_BYTES: u64 = 8 * 1024 * 1024;
const SLOTS: usize = 8;
// Append diagnostics after all existing columns, including optional lab fields.
macro_rules! cadence_header {
    ($tail:expr) => { concat!(
    "skyarc_v2,build,segment,attempt,submission,event,dropped,marker,live,aircraft,route,view,period,weather,quality,rt,t2,reset,phase,w,h,out_w,out_h,thermal,low_power,",
    "target_s,callback_s,frame_s,begin_s,poll_end_s,sim_end_s,prepare_s,acquire_s,acquired_s,commit_s,cpu_end_s,gpu_start_s,gpu_end_s,complete_cb_s,present_s,present_cb_s,status,",
    "elapsed_ms,interval_ms,jitter_ms,step_error_ms,wait_ms,work_ms,gpu_ms,delivery_ms,queued,wall_ms,step_ms,tick,blend,sim_s,x,y,z,vx,vy,vz,eye_x,eye_y,eye_z,look_x,look_y,look_z,up_x,up_y,up_z,",
    "qx,qy,qz,qw,agl,input_serial,input_s,pitch,roll,yaw,lever,hud,hud_ms,safe_area,dirty,stream,uploads,bytes,planar,clear_pair,batches,triangles,replaced,stale,late,allocated_bytes,session_ns,host_ms,queue_pre,poll_ms,prior_tick,gpu_errors,late_current,clock,phase_ms,camera_fix,keys0,keys1,keys2,brake,airbrake,throttle_rate,raw_ms,history,received,completed,hud_pending,input_source",
    $tail, "\n"
    ) };
}
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
macro_rules! al7_header {
    ($tail:literal) => { cadence_header!(concat!(",town_eligible,town_library,town_twin,town_mixed,town_owners,town_masked,town_pure,ls_arm,ls_valid,ls_primary,ls_mirror,ls_crowns,ls_pre,ls_shaded,ls_mask_tiles,ls_shade_tiles,ls_same,ls_mixed_draw,ls_epoch,ls_publication,ls_cx,ls_cy,ls_cz,ls_pages,ls_added,ls_removed,ls_reloaded,ls_raw,ls_light,ls_event,ls_path,ls_ready,ls_private,ls_restore,ls_clear_only,ls_invalidated,ls_dropped", $tail)) };
}
#[cfg(all(target_os = "ios", not(skyarc_autolink)))]
const HEADER: &str = cadence_header!(",use_rate");
#[cfg(skyarc_autolink)]
const HEADER: &str = cadence_header!(",flight_mode,flight_tick_ms,flight_callbacks,flight_skipped,flight_hold_ms,flight_pref_hz,flight_changes,flight_reason,use_rate");
#[cfg(not(target_os = "ios"))]
const HEADER: &str = cadence_header!("");
#[derive(Default)]
struct Stamp {
    gpu_start: AtomicU64,
    gpu_end: AtomicU64,
    complete: AtomicU64,
    status: AtomicU64,
    present: AtomicU64,
    shown: AtomicU64,
}
#[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
pub(super) struct SlotReceipt(Arc<Stamp>);

#[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
impl super::slot_auto::Receipt for SlotReceipt {
    fn times(&self) -> Option<(f64, f64)> {
        let s = &self.0;
        // Acquire the publication words before reading either payload.
        if s.complete.load(Ordering::Acquire) == 0 {
            return None;
        }
        if s.status.load(Ordering::Relaxed) != 4 {
            return Some((0., 0.));
        }
        // An errored command may never produce a presented callback.
        if s.shown.load(Ordering::Acquire) == 0 {
            return None;
        }
        Some((f64::from_bits(s.present.load(Ordering::Relaxed)),
              f64::from_bits(s.gpu_end.load(Ordering::Relaxed))))
    }
}

#[derive(Default)]
pub(super) struct Frame {
    serial: u64,
    segment: u64,
    submit: u64,
    dropped: u64,
    marker: u8,
    pub event: &'static str,
    pub wall: f64,
    pub step: f64,
    pub begin: f64,
    pub polled: f64,
    pub simulated: f64,
    pub prepare: f64,
    pub acquire: f64,
    pub acquired: f64,
    pub commit: f64,
    end: f64,
    host: f64,
    target: f64,
    deadline: f64,
    callback: f64,
    queued: u64,
    replaced: u64,
    stale: u64,
    late: u64,
    thermal: isize,
    low: i8,
    safe: u8,
    input_serial: u64,
    input_time: f64,
    pub dirty: bool,
    pub hud: u8,
    pub hud_ms: f64,
    pub live: bool,
    pub jet: u8,
    pub route: usize,
    pub view: u8,
    pub period: u8,
    pub weather: u8,
    pub quality: u8,
    pub rt: bool,
    pub temporal: bool,
    pub reset: bool,
    pub phase: u8,
    pub input: [u32; 2],
    pub output: [u32; 2],
    pub tick: u32,
    pub blend: f32,
    pub sim: f64,
    pub pos: [f32; 3],
    pub vel: [f32; 3],
    pub eye: [f32; 3],
    pub look: [f32; 3],
    pub up: [f32; 3],
    pub q: [f32; 4],
    pub agl: f32,
    pub axes: [f64; 3],
    pub lever: f64,
    pub streaming: bool,
    pub uploads: u32,
    pub bytes: u64,
    pub planar: bool,
    pub clear: bool,
    #[cfg(skyarc_day_townleaf)]
    pub(super) canopy: super::lab218::CanopyReceipt,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub town: super::lab218::Town,
    pub batches: u32,
    pub triangles: u64,
    pub allocated: u64,
    pub prior_tick: u32,
    pub errors: u64,
    pub before: u64,
    pub raw: f64,
    pub phase_ms: f64,
    pub clock: u8,
    pub camera: u8,
    pub keys: [i8; 3],
    pub wheel: bool,
    pub air: bool,
    pub throttle_rate: f64,
    pub history: bool,
    pub pending: bool,
    pub source: u8,
    pub use_rate: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    aq: super::aq::Times,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    pub(super) slot: super::slot305::Sample,
    stamp: Option<Arc<Stamp>>,
    #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
    pub(super) probe: Option<Arc<super::j_stages::Probe>>,
}
impl Frame {
    pub fn pose(&mut self, v: &View, s: &Session, input: sky_sim::PilotInput) {
        self.simulated = pacing::seconds();
        self.live = s.live;
        self.jet = if s.is_quad() {
            0
        } else if s.is_arc49() {
            49
        } else {
            7
        };
        self.route = s.demo;
        self.view = v.camera;
        self.period = v.period;
        self.weather = s.weather;
        self.quality = v.quality;
        self.tick = s.cur().tick;
        self.blend = s.blend;
        let i = s.frames.len().saturating_sub(2);
        self.prior_tick = s.frames[i].tick;
        self.sim = (self.prior_tick as f64
            + (self.tick as f64 - self.prior_tick as f64) * self.blend as f64)
            / 120.;
        self.keys = input.keys;
        self.wheel = input.wheel_brake;
        self.air = input.air_brake;
        self.throttle_rate = input.throttle_rate;
        self.pos = v.pose.p.to_array();
        self.vel = v.pose.v.to_array();
        self.eye = v.eye.to_array();
        self.look = v.vp.row(3).truncate().normalize_or_zero().to_array();
        self.up = v.vp.row(1).truncate().normalize_or_zero().to_array();
        self.q = v.pose.q.to_array();
        self.agl = v.pose.power[3];
        self.axes = input.axes;
        self.lever = s.cur().extra[0];
    }
    pub fn observe(&mut self, cmd: &CommandBufferRef, drawable: &MetalDrawableRef) {
        // Each pair of callbacks owns its own record. A delayed completion
        // cannot update a newly reused slot, flight, surface or generation.
        let s = Arc::new(Stamp::default());
        let a = s.clone();
        let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let at = pacing::seconds();
            let t: f64 = unsafe { msg_send![raw.cast::<Object>(), presentedTime] };
            a.present.store(t.to_bits(), Ordering::Relaxed);
            a.shown.store(at.to_bits(), Ordering::Release);
        });
        let b = s.clone();
        let done = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let at = pacing::seconds();
            let obj = raw.cast::<Object>();
            let (start, end, code): (f64, f64, u64) = unsafe {
                (
                    msg_send![obj, GPUStartTime],
                    msg_send![obj, GPUEndTime],
                    msg_send![obj, status],
                )
            };
            b.gpu_start.store(start.to_bits(), Ordering::Relaxed);
            b.gpu_end.store(end.to_bits(), Ordering::Relaxed);
            b.status.store(code, Ordering::Relaxed);
            b.complete.store(at.to_bits(), Ordering::Release);
        });
        // Both methods copy the block. No render-thread or UI references.
        unsafe {
            let a: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
            let b: *mut Object = std::ptr::from_ref(&*done).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:a];
            let _: () = msg_send![cmd,addCompletedHandler:b];
        }
        self.stamp = Some(s);

        self.event = "submitted";
    }
}

enum Msg {
    Page(Vec<Frame>),
    Seal(u64, u64, Option<String>),
    Flush(Vec<Frame>, SyncSender<()>),
}
type StampKey = (
    bool,
    u8,
    u8,
    bool,
    bool,
    u8,
    u8,
    u8,
    u8,
    [u32; 2],
    [u32; 2],
    bool,
);
#[derive(Default)]
pub(super) struct Recorder {
    tx: Option<SyncSender<Msg>>,
    named: bool,
    reflight: Option<(String, u8)>, // label and active PLAN stage, zero outside flight
    backlog: Arc<Backlog>,
    pub(super) submission_end: Option<f64>,
    latest: Option<(StampKey, u32)>,
    page: Vec<Frame>,
    stopping: bool,
    last_end: f64,
    page_due: f64,
    page_phase: u32,
    count: u64,
    submits: u64,
    #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
    stage_run: Option<Arc<super::j_stages::Run>>,
    #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
    stage_bucket: u64,
    pub(super) segment: u64,
    #[cfg(skyarc_autolink)]
    pub(super) flight_id: u64,
    #[cfg(skyarc_autolink)]
    pub(super) dusk_epoch: u64,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    pub(super) slot_feedback: Option<super::slot_auto::Feedback<SlotReceipt>>,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    slot_faults: (u64, u64),
    dropped: u64,
    therm: (isize, i8),
    sampled: f64,
    pub host: f64,
    pub safe: u8,
    input_serial: u64,
    input_time: f64,
}
impl Recorder {
    pub fn new(args: &[String], trial: Option<&str>) -> Self {
        let Ok(capture) = super::reflight::capture(args) else { return Self::default() };
        if args.iter().any(|a| {
            matches!(
                a.as_str(),
                "--verify"
                    | "--verify-tour"
                    | "--map-only"
                    | "--no-frame-log"
                    | "--no-cadence"
            ) || (a == "--check-reflight" && capture.is_none())
        }) || (trial.is_none()
            && args
                .iter()
                .any(|a| matches!(a.as_str(), "--duo" | "--j-live")))
        {
            return Self::default();
        }
        #[cfg(feature = "jitter-lab")]
        if args.iter().any(|a| a == "--j-no-trace") {
            return Self::default();
        }
        #[cfg(feature = "jitter-lab")]
        let stage_run = super::j_stages::Run::new(args, trial);
        let mut trial = capture.or(trial).map(str::to_owned);
        let named = trial.is_some();
        let reflight = capture.is_some();
        let run = capture.map(|label| (label.to_owned(), 0));
        let (tx, rx) = sync_channel(CHANNEL);
        let backlog = Arc::new(Backlog::default());
        let reader = backlog.clone();
        if std::thread::Builder::new()
            .name("skyarc-cadence".into())
            .spawn(move || {
                let mut run = || -> io::Result<()> {
                    let mut named_failed = false;
                    let mut output: Option<Log> = None;
                    while let Ok(msg) = rx.recv() {
                        let (rows, ack) = match msg {
                            Msg::Page(rows) => (rows, None),
                            Msg::Flush(rows, ack) => (rows, Some(ack)),
                            Msg::Seal(count, dropped, done) => {
                                // Retire the old file in FIFO order. The same worker
                                // services subsequent rolling pages and lifecycle
                                // fences, so even an immediate exit covers this seal.
                                let named = trial.take().is_some();
                                let written = output.take().is_some_and(|mut w| w.out.flush().is_ok());
                                named_failed = false;
                                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                                reader.named_error.store(false, Ordering::Release);
                                if named && written && count > 0 && dropped == 0 {
                                    let seal = format!("SkyArc cadence sealed attempts={count} dropped={dropped}");
                                    if let Some(done) = done {
                                        eprintln!("{done}\n{seal}");
                                    } else {
                                        eprintln!("{seal}");
                                    }
                                } else {
                                    eprintln!("SkyArc cadence unavailable seal attempts={count} dropped={dropped}");
                                }
                                continue;
                            }
                        };
                        reader.pages.fetch_sub(1, Ordering::Relaxed);
                        if named_failed {
                            continue;
                        }
                        if !rows.is_empty() {
                            // A bad diagnostic file must not retire the rolling writer.
                            // Drain that run up to Seal without acknowledging lost rows.
                            let write = || -> io::Result<()> {
                                let w = match &mut output {
                                    Some(w) => w,
                                    None => output.insert(Log::new(trial.as_deref(), reflight)?),
                                };
                                let through = if trial.is_some() { &reader.named_through } else { &reader.through };
                                w.page(rows, through)
                            };
                            if let Err(e) = write() {
                                if trial.is_none() {
                                    return Err(e);
                                }
                                output = None;
                                named_failed = true;
                                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                                reader.named_error.store(true, Ordering::Release);
                                eprintln!("SkyArc cadence unavailable {:?}", e.kind());
                                continue;
                            }
                        }
                        if let Some(ack) = ack {
                            let _ = ack.try_send(());
                        }
                    }
                    Ok(())
                };
                let result = {
                    let _close = CloseWriter(&reader);
                    run()
                };
                if let Err(e) = result {
                    eprintln!("SkyArc cadence unavailable {:?}", e.kind());
                }
            })
            .is_err()
        {
            // An unavailable named writer must not look like an opt-out.
            let mut failed = Self::default();
            failed.named = named;
            failed.reflight = run;
            return failed;
        }
        Self {
            named,
            reflight: run,
            tx: Some(tx),
            backlog,
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            slot_feedback: None,
            #[cfg(feature = "jitter-lab")]
            stage_run,
            #[cfg(skyarc_dusk_stages)]
            stage_run: None,
            page: Vec::with_capacity(PAGE),
            ..Self::default()
        }
    }
    #[cfg(skyarc_dusk_stages)]
    pub(super) fn arm_dusk_stages(&mut self, label: &str) {
        if self.named && self.reflight.is_none() && self.connected() {
            self.stage_run = super::j_stages::Run::dusk(label);
        }
    }
    pub(super) fn capturing_reflight(&self) -> bool {
        self.named && self.reflight.is_some()
    }
    pub(super) fn reflight_stage(&mut self, marker: u8) {
        if let Some((_, stage)) = &mut self.reflight {
            *stage = marker;
        }
    }
    pub(super) fn finish_reflight(&mut self, passed: bool) {
        if self.capturing_reflight() {
            let done = self.reflight.as_ref().filter(|_| passed)
                .map(|(run, _)| format!("SkyArc reflight captured run={run}"));
            self.seal(done);
        }
    }
    pub fn input(&mut self) {
        if self.tx.is_some() {
            self.input_time = pacing::seconds();
            self.input_serial += 1
        }
    }
    #[cfg(skyarc_autolink)]
    pub(super) fn dusk_source(&self, checking: bool) -> bool {
        match &self.reflight {
            None => !checking && !self.named,
            Some((_, 22 | 24)) => checking && self.named,
            _ => false,
        }
    }
    #[cfg(skyarc_autolink)]
    pub(super) fn link_open(&self) -> bool {
        self.reflight.as_ref().is_none_or(|(_, stage)| self.named && *stage != 0)
            && self.tx.is_some() && !self.backlog.closed.load(Ordering::Acquire)
            && (!self.named || !self.backlog.named_error.load(Ordering::Acquire))
    }
    fn connected(&mut self) -> bool {
        if self.tx.is_some() && self.backlog.closed.load(Ordering::Acquire) {
            self.tx = None;
            self.dropped += self.page.len() as u64;
            self.page.clear();
        }
        self.tx.is_some()
    }
    pub fn begin(
        &mut self,
        update: Option<&pacing::Update>,
        queued: u64,
        wall: Duration,
        marker: u8,
    ) -> Option<Frame> {
        // Keep the FIFO exit fence after seal, but never fall back to the cache.
        if self.reflight.as_ref().is_some_and(|(_, stage)| !self.named || *stage == 0) {
            return None;
        }
        if !self.connected() {
            return None;
        }
        let begin = pacing::seconds();
        // Release a due page before the next potentially blocking drawable.
        // Leave a saturated tail for a possible terminal event in this tick.
        if !self.page.is_empty()
            && (begin >= self.page_due || begin - self.last_end >= SLOW)
            && self.backlog.pages.load(Ordering::Relaxed) < QUEUE
        {
            self.send(QUEUE, None);
            self.tx.as_ref()?;
        }
        if begin - self.sampled >= 0.5 || self.sampled == 0. {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                let low: BOOL = msg_send![info, isLowPowerModeEnabled];
                self.therm = (msg_send![info, thermalState], i8::from(low == YES));
            }
            self.sampled = begin;
        }
        self.count += 1;
        Some(Frame {
            serial: self.count,
            segment: self.segment,
            dropped: self.dropped,
            marker,
            begin,
            queued,
            before: queued,
            wall: wall.as_secs_f64() * 1e3,
            thermal: self.therm.0,
            low: self.therm.1,
            target: update.map_or(0., |u| u.presentation),
            deadline: update.map_or(0., |u| u.deadline),
            callback: update.map_or(0., |u| u.callback),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq: update.and_then(|u| u.aq.as_ref()).map_or_else(Default::default, |a| a.times),
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            slot: update.map_or_else(Default::default, |u| u.slot),
            replaced: update.map_or(0, |u| u.replaced),
            stale: update.map_or(0, |u| u.stale),
            late: update.map_or(0, |u| u.late),
            host: self.host,
            safe: self.safe,
            event: "before_draw",
            ..Frame::default()
        })
    }
    // An action outside Host::frame has no poll or callback of its own.
    // Never attribute the previous drawable's host time to this event.
    pub(super) fn detached(&mut self, queued: u64, wall: Duration) -> Option<Frame> {
        let mut f = self.begin(None, queued, wall, 0)?;
        f.host = f.begin;
        f.polled = f.begin;
        f.safe = 0;
        Some(f)
    }
    // A rejected drawable never enters Client::frame. Preserve its actual
    // input source without polling inputs or claiming a submitted frame.
    pub(super) fn reject_layout(&mut self, mut frame: Frame, source: u8, errors: u64) {
        frame.source = source;
        frame.errors = errors;
        self.finish(Some(frame), "layout_drawable");
    }
    pub fn finish(&mut self, trace: Option<Frame>, event: &'static str) {
        if let Some(mut f) = trace {
            f.event = event;
            self.push(f)
        }
    }
    pub fn push(&mut self, mut frame: Frame) {
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        let mut feedback = None;
        frame.end = pacing::seconds();
        frame.input_serial = self.input_serial;
        frame.input_time = self.input_time;
        if frame.stamp.is_some() {
            self.submission_end = Some(frame.end);
            self.submits += 1;
            frame.submit = self.submits;
            // A failed acquire never consumes an anchor. A long hitch never
            // triggers catch-up work for skipped simulation buckets.
            #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
            if frame.probe.is_some()
                || (cfg!(skyarc_dusk_stages) && self.submits == 1 && self.stage_run.is_some())
            {
                self.stage_bucket = super::j_stages::sim_bucket(frame.sim);
            }
            let key = (
                frame.target > 0.,
                frame.jet,
                frame.view,
                frame.live,
                frame.temporal,
                frame.period,
                frame.weather,
                frame.quality,
                frame.clock,
                frame.input,
                frame.output,
                frame.rt,
            );
            if self
                .latest
                .is_some_and(|(prev, tick)| prev != key || frame.tick < tick || frame.history)
            {
                self.boundary();
            }
            self.latest = Some((key, frame.tick));
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            if frame.slot.arm.adaptive() {
                feedback = frame.stamp.as_ref().map(|s| (frame.errors, super::slot_auto::Feedback {
                    epoch: self.segment,
                    reset: frame.history || frame.reset || !frame.temporal || !frame.rt,
                    power_ok: matches!(frame.thermal, 0 | 1) && frame.low == 0,
                    receipt: SlotReceipt(s.clone()),
                }));
            }
        }
        self.enqueue(frame);
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        {
            // Count a whole dropped page once, including a page rejected by
            // this enqueue. A cumulative counter must not poison later frames.
            self.slot_feedback = feedback.filter(|_| {
                self.tx.is_some() && !self.backlog.closed.load(Ordering::Acquire)
                    && (!self.named || !self.backlog.named_error.load(Ordering::Acquire))
            }).map(|(errors, mut value)| {
                let totals = (self.dropped, errors);
                value.reset |= self.slot_faults != totals;
                self.slot_faults = totals;
                value
            });
        }
    }
    fn enqueue(&mut self, mut frame: Frame) {
        let terminal = matches!(frame.event, "trial_end" | "nora_interrupted" | "live_end" | "live_fail");
        let terminal = terminal || self.named && matches!(frame.event,
            "revoked" | "gpu_failed" | "no_session" | "changed_flight" | "app_exit" | "trial_interrupted");
        let slow = (valid(frame.begin) && frame.end - frame.begin >= SLOW)
            || (valid(self.last_end) && frame.end - self.last_end >= SLOW);
        if slow
            && !terminal
            && !self.page.is_empty()
            && self.backlog.pages.load(Ordering::Relaxed) < QUEUE - 1
        {
            self.send(QUEUE, None);
        }
        // A stamp boundary or the split above may have observed writer exit
        // after begin(). Do not leave the in-flight stamp/probe in a dead page.
        if !self.connected() {
            self.dropped += 1;
            return;
        }
        if self.page.is_empty() {
            // Stagger deadlines over 350–400 ms. A normal gap adds <100 ms.
            // One deterministic golden-ratio increment per page, no timer.
            self.page_phase = self.page_phase.wrapping_add(0x9e37_79b9);
            self.page_due = frame.end + 0.350 + f64::from(self.page_phase) * (0.050 / 4294967296.);
        }
        self.last_end = frame.end;
        // Recording provenance only. Clock, controls and renderer saw hand input.
        if let Some((_, stage)) = &self.reflight {
            frame.source = 5;
            frame.marker = *stage;
        }
        frame.segment = self.segment;
        frame.dropped = self.dropped;
        self.page.push(frame);
        // Trial::finished waits 800 ms before seal(). The link stops first
        // and its normal, non-terminal boundary must not consume this page.
        if terminal || slow || self.last_end >= self.page_due || self.page.len() >= PAGE {
            self.send(if terminal { CAPACITY } else { QUEUE }, None);
        }
    }
    fn send(&mut self, limit: usize, ack: Option<SyncSender<()>>) -> bool {
        if !self.connected() || (self.page.is_empty() && ack.is_none()) {
            return false;
        }
        // Only this producer adds pages. A reader can only free space.
        // Keep a short page across brief pressure, even across a boundary:
        // segment, dropped and stamp belong to each row independently.
        if self.backlog.pages.load(Ordering::Relaxed) >= limit {
            if self.page.len() >= PAGE {
                self.dropped += self.page.len() as u64;
                self.page.clear();
            }
            return false;
        }
        let rows = std::mem::replace(&mut self.page, Vec::with_capacity(PAGE));
        let n = rows.len() as u64;
        let msg = match ack {
            Some(ack) => Msg::Flush(rows, ack),
            None => Msg::Page(rows),
        };
        self.backlog.pages.fetch_add(1, Ordering::Relaxed);
        match self.tx.as_ref().unwrap().try_send(msg) {
            Ok(()) => true,
            Err(err) => {
                self.backlog.pages.fetch_sub(1, Ordering::Relaxed);
                self.dropped += n;
                if matches!(err, TrySendError::Disconnected(_)) {
                    self.tx = None;
                }
                false
            }
        }
    }
    fn advance(&mut self) {
        self.segment += 1;
        self.latest = None;
        self.last_end = 0.;
    }
    pub fn boundary(&mut self) {
        self.split(false)
    }
    // Invalidate the link's epoch now. Client::active(false) sends the
    // tail after the iOS GPU drain, or without waiting on macOS.
    pub(super) fn split(&mut self, stopping: bool) {
        if !stopping {
            self.send(QUEUE, None);
        }
        self.stopping = stopping;
        self.advance();
    }
    // The launch owns at most one named run. Seal is the boundary between
    // that run and ordinary play. Never wait on the frame thread.
    pub fn seal(&mut self, done: Option<String>) {
        if !self.named {
            // Photos, stage captures and explicit no-trace runs have no CSV.
            if let Some(done) = done {
                eprintln!("{done}");
            }
            return;
        }
        if !self.page.is_empty() && !self.send(CAPACITY, None) {
            // A short unsent tail cannot cross the file boundary. Report the
            // loss at Seal and still let subsequent hand flights use the FIFO.
            self.dropped += self.page.len() as u64;
            self.page.clear();
        }
        let msg = Msg::Seal(self.count, self.dropped, done);
        if !self.tx.as_ref().is_some_and(|tx| tx.try_send(msg).is_ok()) {
            // Without the FIFO boundary no later hand flight may append
            // to the diagnostic file or announce this run as complete.
            self.tx = None;
            self.page.clear();
            eprintln!("SkyArc cadence unavailable seal");
        }
        self.named = false;
        self.stopping = false;
        self.advance();
        self.count = 0;
        self.submits = 0;
        self.dropped = 0;
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        {
            self.slot_feedback = None;
            self.slot_faults.0 = 0;
        }
        self.input_serial = 0;
        self.input_time = 0.;
        self.backlog.through.store(0, Ordering::Release);
        #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
        {
            self.stage_run = None;
            self.stage_bucket = 0;
        }
    }
    // Zero is a nonblocking split (including macOS focus loss). Only a
    // drained suspension or exit may waive receipts through this attempt.
    pub fn finish_io(&mut self, ms: u64) {
        if !std::mem::take(&mut self.stopping) {
            self.advance();
        }
        if ms == 0 {
            self.send(FOCUS, None);
            return;
        }
        if self.connected() {
            let start = Instant::now();
            let budget = Duration::from_millis(ms);
            let exit = ms >= EXIT_WAIT_MS;
            let (ack, rx) = sync_channel(1);
            if self.send(if exit { EXIT_LIMIT } else { SUSPEND }, Some(ack)) {
                // Healthy receipts and writes return immediately. Keep half the
                // existing budget for flushing even when CA time stops advancing.
                match rx.recv_timeout((budget / 2).saturating_sub(start.elapsed())) {
                    Ok(()) => return,
                    Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {
                        if self.named {
                            self.backlog.named_through.store(self.count, Ordering::Release);
                        } else {
                            self.backlog.through.store(self.count, Ordering::Release);
                            // After Seal a rolling serial never identifies a named
                            // attempt. An exit fence covers both generations.
                            if exit || self.count == 0 {
                                self.backlog.named_through.store(u64::MAX, Ordering::Release);
                            }
                        }
                        if rx.recv_timeout(budget.saturating_sub(start.elapsed())).is_ok() {
                            return;
                        }
                    }
                    Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => {}
                }
            }
            eprintln!("SkyArc cadence flush incomplete");
        }
    }
    #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
    pub(super) fn stage_at_pose(&self, f: &mut Frame) {
        if let Some(run) = &self.stage_run {
            #[cfg(skyarc_dusk_stages)]
            if !(f.target > 0. && f.live && f.jet == 7 && f.view == 0 && f.route == 10
                && f.period <= 2 && f.weather == 0 && f.quality == 1 && f.source == 1)
            {
                return;
            }
            if f.probe.is_none() {
                f.probe = run.select_sim(self.submits, f.marker, f.sim, self.stage_bucket);
            }
        }
    }
    pub fn mark(&self, f: &mut Frame, marker: u8) {
        f.marker = marker;
        #[cfg(feature = "jitter-lab")]
        if let Some(run) = &self.stage_run {
            f.probe = run.select(self.submits, marker);
        }
    }
}
impl Drop for Recorder {
    fn drop(&mut self) {
        self.send(CAPACITY, None);
    }
}
#[derive(Default)]
struct Prior {
    generation: u64,
    id: u64,
    at: f64,
    gap: f64,
    sim: f64,
}
fn valid(t: f64) -> bool {
    t.is_finite() && t > 0.
}
fn delta(a: f64, b: f64) -> f64 {
    if valid(a) && valid(b) && b >= a {
        (b - a) * 1e3
    } else {
        f64::NAN
    }
}
impl Prior {
    fn gaps(&mut self, frame: &Frame, p: f64) -> (f64, f64, f64) {
        if frame.submit == 0 {
            return (f64::NAN, f64::NAN, f64::NAN);
        }
        let gap = if self.generation == frame.segment && self.id + 1 == frame.submit && p > self.at
        {
            delta(self.at, p)
        } else {
            f64::NAN
        };
        let jitter = gap - self.gap;
        let error = if frame.sim >= self.sim {
            (frame.sim - self.sim) * 1e3 - gap
        } else {
            f64::NAN
        };
        *self = Self {
            generation: frame.segment,
            id: frame.submit,
            at: p,
            gap,
            sim: frame.sim,
        };
        (gap, jitter, error)
    }
}
fn home() -> io::Result<PathBuf> {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .ok_or_else(|| io::Error::other("no home"))
}
fn dir() -> io::Result<PathBuf> {
    #[cfg(target_os = "ios")]
    {
        Ok(home()?.join("Library/Caches/SkyFramePacing"))
    }
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::fs::MetadataExt;
        let root = if let Some(p) = std::env::var_os("SKYARC_CADENCE_DIR") {
            PathBuf::from(p)
        } else if Path::new("/Volumes/SkyArcStorage")
            .metadata()
            .is_ok_and(|m| {
                Path::new("/Volumes")
                    .metadata()
                    .is_ok_and(|v| v.dev() != m.dev())
            })
        {
            PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/FrameCadence")
        } else if std::env::current_exe()?.starts_with("/Volumes") {
            return Err(io::Error::other("missing project mount"));
        } else {
            home()?.join("Library/Caches/org.skyarc.flightlab/FrameCadence")
        };
        if !root.is_absolute()
            || root
                .components()
                .any(|c| matches!(c, std::path::Component::ParentDir))
        {
            return Err(io::Error::other("invalid log root"));
        }
        if let Ok(p) = root.strip_prefix("/Volumes") {
            let volume = Path::new("/Volumes").join(
                p.iter()
                    .next()
                    .ok_or_else(|| io::Error::other("empty volume"))?,
            );
            if volume.symlink_metadata()?.dev() == Path::new("/Volumes").metadata()?.dev() {
                return Err(io::Error::other("volume not mounted"));
            }
        }
        Ok(root.join(if cfg!(feature = "moire-dev") {
            "Dev-Apple"
        } else {
            "A1"
        }))
    }
}
const SLOT_PREFIX: &str = "frames-v2-";
#[path = "../cadence_slots.rs"]
mod slots;
use slots::{open_slot, rotate};

// Prefer the oldest session and attempt, even if the volume's mtimes tie.
// Reclaim only our v2 rows or a recognizable interrupted first write.
fn rank_row(first: &str) -> Option<(u128, u64)> {
    let part = first.split(',').next()?;
    let prefix = !part.is_empty() && part.bytes().all(|c| c.is_ascii_digit() || c == b'.');
    if !prefix {
        return None;
    }
    if !first.ends_with('\n') {
        return (first.len() < 2048).then_some((0, 0));
    }
    let mut cells = first.trim_end().split(',');
    if cells.clone().count() != HEADER.split(',').count() {
        return None;
    }
    let attempt = cells.clone().nth(3)?.parse().ok()?;
    let started = cells
        .nth(HEADER.split(',').position(|c| c == "session_ns")?)?
        .parse()
        .ok()?;
    Some((started, attempt))
}

fn next_id() -> u64 {
    static SERIAL: AtomicU64 = AtomicU64::new(0);
    let unix = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos() as u64;
    let i = SERIAL.fetch_add(1, Ordering::Relaxed);
    unix.wrapping_add(i)
}
struct Log {
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    aq_columns: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    town_columns: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    al7_columns: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    foam_columns: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    slot_columns: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    auto_columns: bool,
    #[cfg(skyarc_autolink)]
    flight_columns: bool,
    session: u64,
    root: Option<PathBuf>,
    out: BufWriter<File>,
    bytes: u64,
    prev: Prior,
    origin: f64,
    #[cfg(skyarc_day_townleaf)]
    canopy: CanopyWindow,
}
fn create_trial(dir: &Path) -> io::Result<File> {
    let fresh = |p| OpenOptions::new().create_new(true).write(true).open(p);
    match fresh(dir.join("cadence.csv")) {
        Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
            let name = format!("cadence-{}-{}.csv", std::process::id(), next_id());
            let file = fresh(dir.join(&name))?;
            eprintln!("SkyArc cadence repeated run file={name}");
            Ok(file)
        }
        result => result,
    }
}
impl Log {
    fn new(label: Option<&str>, reflight: bool) -> io::Result<Self> {
        let (root, mut out) = if reflight {
            let label = label.ok_or_else(|| io::Error::other("missing reflight label"))?;
            let docs = home()?.join("Documents");
            if !docs.symlink_metadata()?.is_dir() {
                return Err(io::Error::other("invalid documents directory"));
            }
            let root = docs.join("SkyReflight");
            fs::create_dir_all(&root)?;
            if !root.symlink_metadata()?.is_dir() {
                return Err(io::Error::other("invalid reflight directory"));
            }
            let dir = root.join(label);
            fs::create_dir(&dir)?; // A repeated label must never select an old CSV.
            let file = File::create_new(dir.join("cadence.csv"))?;
            (None, BufWriter::with_capacity(65536, file))
        } else if let Some(label) = label {
            let dir = home()?.join("Documents/SkyTrials").join(label);
            fs::create_dir_all(&dir)?;
            if !dir.symlink_metadata()?.is_dir() {
                return Err(io::Error::other("invalid run directory"));
            }
            (None, BufWriter::with_capacity(65536, create_trial(&dir)?))
        } else {
            let root = dir()?;
            fs::create_dir_all(&root)?;
            if !root.symlink_metadata()?.is_dir() {
                return Err(io::Error::other("pacing directory"));
            }
            // Rotation only owns slots with an exact header match. Keep the
            // old ring intact, even when all eight names are already occupied.
            #[cfg(target_os = "ios")]
            let root = {
                #[cfg(not(skyarc_autolink))]
                let dir = root.join("rate-v2");
                #[cfg(skyarc_autolink)]
                let dir = root.join("flight-v2");
                fs::create_dir_all(&dir)?;
                if !dir.symlink_metadata()?.is_dir() {
                    return Err(io::Error::other("rate directory"));
                }
                dir
            };
            let f = open_slot(&root)?;
            (Some(root), f)
        };
        // Keep named Tour/Nora schemas intact. Only this binary's own
        // rolling directory and explicit hand reflight use the extended header.
        #[cfg(skyarc_autolink)]
        let flight_columns = root.is_some() || reflight;
        #[cfg(skyarc_autolink)]
        let header = if flight_columns { HEADER } else { cadence_header!(",use_rate") };
        #[cfg(not(skyarc_autolink))]
        let header = HEADER;
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let extra = (root.is_none() && matches!(super::aq::policy(&std::env::args().collect::<Vec<_>>()), Ok(Some(_))))
            .then_some(cadence_header!(",aq_mode,aq_admit_s,aq_request_s,aq_get_s,aq_ready_s,aq_delivered_s,aq_trigger_deadline_s,aq_last_callback_s,aq_last_target_s,aq_last_deadline_s,aq_observed,aq_trigger_wall_ms,aq_trigger_expired,aq_last_expired,use_rate"));
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let header = extra.unwrap_or(header);
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let town = (root.is_none() && extra.is_none() && super::pipeline::Programs::town_columns())
            .then_some(cadence_header!(",town_eligible,town_library,town_twin,town_mixed,town_owners,town_masked,town_pure,use_rate"));
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let header = town.unwrap_or(header);
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let al7 = (root.is_none() && extra.is_none() && town.is_none() && super::j_al7::arm().is_some())
            .then_some(al7_header!(",use_rate"));
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let slot = if root.is_none() && extra.is_none() && town.is_none() {
            super::slot305::Arm::parse(&std::env::args().collect::<Vec<_>>())
                .filter(|arm| *arm != super::slot305::Arm::Off)
        } else { None };
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let auto_columns = slot.is_some_and(super::slot305::Arm::adaptive);
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let foam_columns = al7.is_some() && slot.is_none()
            && super::j_al7::arm() == Some(super::j_al7::Arm::L)
            && super::pipeline::Programs::foam_trial().is_some();
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let header = match (al7.is_some(), slot.is_some(), auto_columns) {
            (true, true, true) => al7_header!(",slot_mode,slot_tick_ms,slot_callbacks,slot_skipped,slot_hold_ms,slot_pref_hz,slot_changes,slot_reason,use_rate"),
            (true, true, false) => al7_header!(",slot_mode,slot_tick_ms,slot_callbacks,slot_skipped,slot_hold_ms,use_rate"),
            (false, true, true) => cadence_header!(",slot_mode,slot_tick_ms,slot_callbacks,slot_skipped,slot_hold_ms,slot_pref_hz,slot_changes,slot_reason,use_rate"),
            (false, true, false) => cadence_header!(",slot_mode,slot_tick_ms,slot_callbacks,slot_skipped,slot_hold_ms,use_rate"),
            (true, false, _) if foam_columns => al7_header!(",foam_bound,foam_drawn,use_rate"),
            _ => al7.unwrap_or(header),
        };
        if root.is_none() {
            out.write_all(header.as_bytes())?;
            out.flush()?
        }
        Ok(Self {
            session: next_id(),
            root,
            out,
            bytes: header.len() as u64,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq_columns: extra.is_some(),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            town_columns: town.is_some() || al7.is_some(),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            al7_columns: al7.is_some(),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            foam_columns,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            slot_columns: slot.is_some(),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            auto_columns,
            #[cfg(skyarc_autolink)]
            flight_columns,
            prev: Prior {
                gap: f64::NAN,
                ..Prior::default()
            },
            origin: 0.,
            #[cfg(skyarc_day_townleaf)]
            canopy: CanopyWindow::default(),
        })
    }
    fn page(&mut self, rows: Vec<Frame>, through: &AtomicU64) -> io::Result<()> {
        if self.bytes >= SLOT_BYTES && !rows.is_empty() {
            if let Some(dir) = &self.root {
                rotate(dir, &mut self.out)?;
                self.bytes = HEADER.len() as u64;
            }
        }
        #[cfg(skyarc_day_townleaf)]
        let mut canopy = None;
        for f in rows {
            let mut p = f64::NAN;
            let mut shown = f64::NAN;
            let mut a = f64::NAN;
            let mut b = f64::NAN;
            let mut done = f64::NAN;
            let mut code = 0;
            if let Some(s) = &f.stamp {
                // Each outstanding receipt has a deadline relative to its own
                // submission. Never stall a fresh page behind a stale record.
                let limit = Instant::now() + Duration::from_millis(460);
                loop {
                    let read = |t: &AtomicU64| f64::from_bits(t.load(Ordering::Acquire));
                    let waived = through.load(Ordering::Acquire) >= f.serial;
                    let completion = read(&s.complete);
                    let presentation = read(&s.shown);
                    if valid(completion) {
                        done = completion;
                        a = read(&s.gpu_start);
                        b = read(&s.gpu_end);
                        code = s.status.load(Ordering::Relaxed);
                    }
                    if valid(presentation) {
                        shown = presentation;
                        p = read(&s.present);
                    }
                    if (valid(done) && (valid(shown) || code == 5))
                        || waived
                        || pacing::seconds() - f.end >= 0.45
                        || Instant::now() >= limit
                    {
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(2));
                }
            }
            let (interval, jitter, error) = self.prev.gaps(&f, p);
            if self.origin == 0. {
                self.origin = f.begin
            }
            let wait = delta(f.acquire, f.acquired);
            let work = delta(
                if valid(f.host) && f.host <= f.begin {
                    f.host
                } else {
                    f.begin
                },
                f.end,
            ) - if wait.is_finite() { wait } else { 0. };
            let x = &mut self.out;
            macro_rules! emit { ($($n:expr),+) => {$(write!(x,"{},",$n)?;)+} }
            macro_rules! time { ($($n:expr),+) => {$(write!(x,"{:.8},",$n)?;)+} }
            emit!(
                env!("CARGO_PKG_VERSION"),
                env!("SKYARC_APPLE_BUILD"),
                f.segment,
                f.serial,
                f.submit,
                f.event,
                f.dropped,
                f.marker,
                f.live as u8,
                f.jet,
                f.route,
                f.view,
                f.period,
                f.weather,
                f.quality,
                f.rt as u8,
                f.temporal as u8,
                f.reset as u8,
                f.phase,
                f.input[0],
                f.input[1],
                f.output[0],
                f.output[1],
                f.thermal,
                f.low
            );
            time!(
                f.target,
                f.callback,
                f.host,
                f.begin,
                f.polled,
                f.simulated,
                f.prepare,
                f.acquire,
                f.acquired,
                f.commit,
                f.end,
                a,
                b,
                done,
                p,
                shown
            );
            emit!(code);
            time!(
                (f.begin - self.origin) * 1e3,
                interval,
                jitter,
                error,
                wait,
                work,
                delta(a, b),
                delta(b, p)
            );
            emit!(f.queued);
            time!(f.wall, f.step);
            emit!(f.tick, f.blend, f.sim);
            for v in [f.pos.as_slice(), &f.vel, &f.eye, &f.look, &f.up, &f.q] {
                for n in v {
                    write!(x, "{n},")?;
                }
            }
            emit!(f.agl, f.input_serial);
            time!(f.input_time);
            emit!(f.axes[0], f.axes[1], f.axes[2], f.lever, f.hud);
            time!(f.hud_ms);
            emit!(
                f.safe,
                f.dirty as u8,
                f.streaming as u8,
                f.uploads,
                f.bytes,
                f.planar as u8,
                f.clear as u8,
                f.batches,
                f.triangles,
                f.replaced,
                f.stale,
                f.late
            );
            emit!(f.allocated, self.session);
            time!(delta(f.host, f.begin));
            emit!(f.before);
            time!(delta(f.begin, f.polled));
            emit!(
                f.prior_tick,
                f.errors,
                (valid(f.deadline) && f.end > f.deadline && f.submit != 0) as u8,
                f.clock
            );
            time!(f.phase_ms);
            emit!(
                f.camera,
                f.keys[0],
                f.keys[1],
                f.keys[2],
                f.wheel as u8,
                f.air as u8,
                f.throttle_rate
            );
            time!(f.raw);
            emit!(
                f.history as u8,
                valid(shown) as u8,
                valid(done) as u8,
                f.pending as u8
            );
            #[cfg(target_os = "ios")]
            emit!(f.source);
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if self.town_columns {
                // The writer belongs to the sealed run. Ignore pre-acquire
                // attempts, non-submit events and any later Home redraws.
                let t = if f.submit != 0 && f.event == "submitted" { f.town } else { Default::default() };
                emit!(t.eligible as u8, t.library, t.twin as u8, t.mixed as u8, t.owners, t.masked, t.pure);
                if self.al7_columns {
                    let r = t.al7;
                    emit!(r.arm, r.valid as u8, r.primary as u8, r.mirror as u8, r.crowns as u8,
                        r.pre, r.shaded, r.mask_tiles, r.shade_tiles, r.same as u8, r.mixed_draw as u8,
                        r.epoch, r.publication, r.center[0], r.center[1], r.center[2],
                        r.pages, r.added, r.removed, r.reloaded, r.raw as u8, r.light as u8, r.event,
                        r.path, r.ready as u8, r.private as u8, r.restore as u8, r.clear_only as u8,
                        r.invalidated, r.dropped);
                    if self.foam_columns {
                        // The render path also requires a real temporal resolve.
                        emit!((r.valid && r.foam_bound) as u8, (r.valid && r.foam_drawn) as u8);
                    }
                }
            }
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if self.slot_columns {
                let s = f.slot;
                emit!(s.arm as u8);
                time!(s.tick_ms);
                emit!(s.callbacks, s.skipped);
                time!(s.hold_ms);
                if self.auto_columns { emit!(s.pref_hz, s.changes, s.reason); }
            } else if self.aq_columns {
                let t = f.aq;
                emit!(t.policy);
                time!(t.admitted, t.request, t.get, t.ready, t.delivered, t.first_deadline,
                      t.last_callback, t.last_target, t.last_deadline);
                emit!(t.observed);
                time!(t.original_wall_ms);
                emit!((valid(t.first_deadline) && t.delivered >= t.first_deadline) as u8);
                emit!((valid(t.last_deadline) && t.delivered >= t.last_deadline) as u8);
            }
            #[cfg(skyarc_autolink)]
            if self.flight_columns {
                // A disabled native link is also inactive. Do not expose
                // global callback counters as evidence of an adaptive ticket.
                let s = if f.slot.arm == super::slot305::Arm::AutoLink {
                    f.slot
                } else { Default::default() };
                emit!(s.arm as u8);
                time!(s.tick_ms);
                emit!(s.callbacks, s.skipped);
                time!(s.hold_ms);
                emit!(s.pref_hz, s.changes, s.reason);
            }
            #[cfg(target_os = "ios")]
            writeln!(x, "{}", f.use_rate as u8)?;
            #[cfg(not(target_os = "ios"))]
            writeln!(x, "{}", f.source)?;
            #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
            if let Some(probe) = f.probe.as_ref().filter(|_| f.submit != 0) {
                x.flush()?; // Never publish a row for a missing cadence submission.
                let key = [self.session, f.segment, f.serial, f.submit];
                let target = f.live
                    && f.jet == 7
                    && f.view == 0
                    && f.quality == 1
                    && f.weather == 0
                    && f.rt
                    && f.temporal
                    && f.clear;
                probe.record(home, key, code, target, f.planar);
            }
            #[cfg(skyarc_day_townleaf)]
            if canopy.is_none() {
                canopy = self.canopy.record(&f, self.session, code, done, shown, p);
            }
        }
        self.out.flush()?;
        #[cfg(skyarc_day_townleaf)]
        if let Some(line) = canopy { eprintln!("{line}"); }
        self.bytes = self.out.get_ref().metadata()?.len();

        Ok(())
    }
}

// Kept only by the existing asynchronous cadence writer. K14 uses indirect
// draws: the mask proves both calls, never their GPU-produced index counts.
#[cfg(skyarc_day_townleaf)]
#[derive(Default)]
struct CanopyWindow {
    job: u64,
    first_tick: u32,
    tick: u32,
    segment: u64,
    submitted: u64,
    source: u8,
    closed: bool,
}

#[cfg(skyarc_day_townleaf)]
impl CanopyWindow {
    fn record(&mut self, f: &Frame, session: u64, code: u64, done: f64, shown: f64, p: f64) -> Option<String> {
        if self.closed || f.submit == 0 { return None; }
        // A cut, retired job or failed command closes this writer's window.
        // Never reopen it on a later flight with the same process-local job.
        self.closed = true;
        let proof = &f.canopy;
        let scope = match (f.source, f.route, f.clock, f.camera, f.marker) {
            (0, 0, 4, 1, 0) => super::lab218::DayView::Hand,
            (1, 10, 0, 0, 0) => super::lab218::DayView::Nora,
            (4, 10, 0, 0, 1..=14) => super::lab218::DayView::Tour258,
            _ => return None,
        };
        if code != 4 || !valid(done) || f.errors != 0 || f.dropped != 0 || f.event != "submitted"
            || !f.live || f.jet != 7 || f.view != 0 || f.quality != 1 || f.period != 0
            || f.weather != 0 || !f.rt || !f.temporal || !f.clear || proof.job == 0 || proof.view != scope
            || self.submitted.checked_add(1) != Some(f.submit) || f.tick < self.tick
        { return None; }
        if f.submit == 1 {
            if !proof.fresh || !f.reset { return None; }
            // Live play may already have a display link. A scripted route
            // must still start with its timer and change the segment once.
            self.segment = if f.target == 0. && f.callback == 0. {
                f.segment.checked_add(1)?
            } else if f.source == 0 && valid(f.target) && valid(f.callback) {
                f.segment
            } else { return None; };
            self.job = proof.job;
            self.first_tick = f.tick;
            self.source = f.source;
        } else if proof.job != self.job || self.segment != f.segment || self.source != f.source
            || !valid(f.target) || !valid(f.callback) || f.history
        { return None; }
        self.tick = f.tick;
        self.submitted = f.submit;
        // Wait for more than two simulated seconds at the existing 120 Hz.
        // No new callback, GPU work, readback, display request or wait.
        if f.tick.saturating_sub(self.first_tick) <= 240 || !proof.ready || f.reset || !f.planar
            || !valid(shown) || !valid(p) || p < f.begin || shown < f.begin
        {
            self.closed = false;
            return None;
        }
        let c = proof.crowns;
        Some(format!(concat!(
            "SkyArc A1 Canopy build={} job={} variant={} event=presented session_ns={} ",
            "source={} view={} seq={} attempt={} segment={} tick={} phase={} present_s={:.8} ",
            "indirect_owners={} mixed_draw={} reflected={} pre={} shade={} ",
            "fine_pre={} fine_shade={} stems_pre={} stems_shade={}"
        ), env!("SKYARC_APPLE_BUILD"), proof.job, env!("SKYARC_DAY_PROGRAM"), session,
           f.source, scope as u8, f.submit, f.serial, f.segment, f.tick, f.phase, p,
           proof.owners, u8::from(proof.mixed), u8::from(proof.reflected), c.pre, c.shaded,
           c.mask_tiles, c.shade_tiles, c.mask_instances, c.shade_instances))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn cadence_tracks_submission_order_and_rejects_gaps() {
        let mut p = Prior::default();
        let mut f = Frame {
            submit: 1,
            segment: 1,
            sim: 0.,
            ..Default::default()
        };
        assert!(p.gaps(&f, 10.).0.is_nan());
        f.submit += 1;
        f.sim = 0.02;
        let (d, j, e) = p.gaps(&f, 10.02);
        assert!((d - 20.).abs() < 1e-7 && j.is_nan() && e.abs() < 0.0001);
        f.submit += 1;
        f.sim = 0.04;
        let (_, j, e) = p.gaps(&f, 10.05);
        assert!((j - 10.).abs() < 1e-6 && (e + 10.).abs() < 0.0001);
        f.submit += 1;
        assert!(p.gaps(&f, 0.).0.is_nan());
        f.submit += 1;
        assert!(p.gaps(&f, 10.09).0.is_nan());
        f.submit += 2;
        assert!(p.gaps(&f, 10.11).0.is_nan());
        f.segment += 1;
        f.submit += 1;
        assert!(p.gaps(&f, 10.13).0.is_nan());
    }
}

#[cfg(test)]
mod io_tests {
    use super::*;
    fn temp(kind: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("cadence-{}-{}", kind, next_id()));
        fs::create_dir(&dir).unwrap();
        dir
    }

    #[test]
    fn initialized_locked_slots_survive_and_skip_unknown_files() {
        let root = temp("slot");
        let path = |i| root.join(format!("frames-v2-{i}.csv"));
        fs::write(path(1), b"personal").unwrap();
        fs::write(path(3), b"").unwrap();
        std::os::unix::fs::symlink(path(1), path(5)).unwrap();
        let mut open = Vec::new();
        for _ in 0..(SLOTS - 3) {
            let mut file = open_slot(&root).unwrap();
            assert_eq!(
                file.get_ref().metadata().unwrap().len() as usize,
                HEADER.len()
            );
            file.write_all(b"0.10.92,").unwrap();
            open.push(file);
        }
        assert!(open_slot(&root).is_err());
        drop(open.pop());
        assert_eq!(
            open_slot(&root)
                .unwrap()
                .get_ref()
                .metadata()
                .unwrap()
                .len() as usize,
            HEADER.len()
        );
        assert_eq!(fs::read(path(1)).unwrap(), b"personal");
        assert!(fs::read(path(3)).unwrap().is_empty());
    }
    #[test]
    fn gaps_and_terminal_rows_keep_schema_and_expired_stamps_unknown() {
        let dir = temp("gaps");
        let path = dir.join("run.csv");
        let mut log = Log {
            session: 3,
            root: None,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            town_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            al7_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            foam_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            slot_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            auto_columns: false,
            #[cfg(skyarc_autolink)]
            flight_columns: true,
            out: BufWriter::new(File::create(&path).unwrap()),
            bytes: 0,
            prev: Prior {
                gap: f64::NAN,
                ..Default::default()
            },
            origin: 0.,
            #[cfg(skyarc_day_townleaf)]
            canopy: CanopyWindow::default(),
        };
        let record = |id, ts: f64, sim: f64| {
            let s = Arc::new(Stamp::default());
            if ts >= 0. {
                s.status.store(4, Ordering::Relaxed);
                s.present.store(ts.to_bits(), Ordering::Relaxed);
                s.shown.store((ts + 0.01).to_bits(), Ordering::Release);
                s.complete.store(ts.to_bits(), Ordering::Release);
            }
            Frame {
                stamp: Some(s),
                submit: id,
                begin: 1.,
                end: 1.1,
                serial: id,
                event: "submitted",
                sim,
                ..Default::default()
            }
        };
        log.page(
            vec![
                record(1, -1., 0.),
                record(2, 20., 19000.),
                record(3, 20.025, 19000.025),
                record(4, 0., 19000.05),
                record(5, 20.075, 19000.075),
                Frame {
                    event: "live_end",
                    ..Default::default()
                },
            ],
            &AtomicU64::new(0),
        )
        .unwrap();
        let content = fs::read_to_string(&path).unwrap();
        let cols: Vec<_> = HEADER.trim().split(',').collect();
        let ix = |k| cols.iter().position(|c| *c == k).unwrap();
        let rows: Vec<Vec<_>> = content.lines().map(|s| s.split(',').collect()).collect();
        assert!(rows.iter().all(|r| r.len() == cols.len()));
        assert_eq!(rows[0][ix("present_s")], "NaN");
        assert_eq!(rows[0][ix("complete_cb_s")], "NaN");
        assert_eq!(rows[0][ix("received")], "0");
        assert_eq!(rows[1][ix("interval_ms")], "NaN");
        assert!(rows[2][ix("step_error_ms")].parse::<f64>().unwrap().abs() < 1e-5);
        assert_eq!(rows[3][ix("received")], "1");
        assert_eq!(rows[3][ix("present_s")], "0.00000000");
        assert_eq!(rows[4][ix("interval_ms")], "NaN");
        assert_eq!(rows[5][ix("event")], "live_end");
    }
    #[test]
    fn bounded_pages_split_before_a_stall_and_release_each_slow_frame() {
        let (tx, rx) = sync_channel(CHANNEL);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        let row = |begin, end| Frame { begin, end, ..Default::default() };
        for i in 0..31 {
            let t = 10. + i as f64 / 60.;
            r.enqueue(row(t, t + 0.001));
        }
        let Msg::Page(first) = rx.try_recv().unwrap() else { panic!() };
        let age = first.last().unwrap().end - first[0].end;
        assert!((0.350..0.500).contains(&age));
        r.enqueue(row(10.52, 12.));
        let Msg::Page(prior) = rx.try_recv().unwrap() else { panic!() };
        assert_eq!(prior.len() + first.len(), 31);
        for i in 0..4 {
            if i != 0 {
                let end = 12. + i as f64 * 0.2;
                r.enqueue(row(end - 0.01, end));
            }
            assert!(matches!(rx.try_recv(), Ok(Msg::Page(rows)) if rows.len() == 1));
            assert!(r.page.is_empty());
        }
        assert_eq!(r.dropped, 0);
    }

    fn congested(pages: usize) -> (Recorder, std::sync::mpsc::Receiver<Msg>) {
        let (tx, rx) = sync_channel(CHANNEL);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        for _ in 0..pages {
            r.page.push(Frame::default());
            r.boundary();
        }
        (r, rx)
    }

    #[test]
    fn rejected_layout_keeps_provenance_but_is_never_a_submission() {
        for source in 0..=5 {
            let (mut recorder, rx) = congested(0);
            recorder.sampled = pacing::seconds();
            if source == 5 {
                recorder.named = true;
                recorder.reflight = Some(("retry".into(), 7));
            }
            let frame = recorder.begin(None, 0, Duration::ZERO, 0).unwrap();
            recorder.reject_layout(frame, if source == 5 { 0 } else { source }, 3);
            recorder.boundary();
            let Msg::Page(batch) = rx.try_recv().unwrap() else { panic!("no layout page") };
            assert_eq!(batch.len(), 1);
            let f = &batch[0];
            assert_eq!((f.source, f.errors, f.submit), (source, 3, 0));
            assert_eq!(f.marker, if source == 5 { 7 } else { 0 });
            assert_eq!(f.event, "layout_drawable");
            assert!(f.stamp.is_none() && recorder.submission_end.is_none());
        }
    }

    #[test]
    fn begin_dispatches_a_due_page_before_the_next_attempt() {
        let (mut r, rx) = congested(0);
        r.page.push(Frame::default());
        r.sampled = pacing::seconds();
        r.last_end = r.sampled;
        r.page_due = r.sampled;
        let _attempt = r.begin(None, 0, Duration::ZERO, 0).unwrap();
        assert!(matches!(rx.try_recv(), Ok(Msg::Page(rows)) if rows.len() == 1));
    }

    #[test]
    fn slow_attempt_shares_last_free_page_with_older_rows() {
        let (mut r, rx) = congested(QUEUE - 1);
        r.page.resize_with(5, Frame::default);
        r.page_due = 3.;
        r.enqueue(Frame { serial: 6, begin: 1., end: 1.2, ..Default::default() });
        assert_eq!(r.dropped, 0);
        assert!(matches!(rx.try_iter().nth(QUEUE - 1),
            Some(Msg::Page(rows)) if rows.len() == 6 && rows[5].serial == 6));
    }

    #[test]
    fn due_partial_page_survives_pressure_until_link_stop() {
        let (mut r, rx) = congested(QUEUE);
        for i in 0..26 {
            let begin = 1. + i as f64 / 60.;
            r.enqueue(Frame { begin, end: begin + 0.005, ..Default::default() });
        }
        assert_eq!((r.dropped, r.page.len()), (0, 26));
        r.split(true);
        r.finish_io(0);
        assert!(matches!(rx.try_iter().nth(QUEUE), Some(Msg::Page(rows)) if rows.len() == 26));
    }

    #[test]
    fn pause_does_not_make_the_next_attempt_slow() {
        let (mut r, _rx) = congested(0);
        r.enqueue(Frame { begin: 1., end: 1.005, ..Default::default() });
        r.boundary();
        r.enqueue(Frame { begin: 2., end: 2.005, ..Default::default() });
        assert_eq!(r.page.len(), 1);
    }

    #[test]
    fn closing_mid_attempt_releases_both_old_and_current_stamps() {
        let (mut r, _rx) = congested(0);
        let stamp = Arc::new(Stamp::default());
        r.page.push(Frame { stamp: Some(stamp.clone()), ..Default::default() });
        drop(CloseWriter(&r.backlog));
        r.enqueue(Frame {
            stamp: Some(stamp.clone()), begin: 1., end: 1.2, ..Default::default()
        });
        assert!(r.tx.is_none() && r.page.is_empty());
        assert_eq!((Arc::strong_count(&stamp), r.dropped), (1, 2));
    }

    #[test]
    fn repeated_focus_loss_keeps_rows_separate_by_segment() {
        let (mut r, rx) = congested(QUEUE);
        for i in 1..=5 {
            let segment = r.segment;
            r.enqueue(Frame {
                serial: i, begin: i as f64, end: i as f64 + 0.005, ..Default::default()
            });
            r.split(true);
            r.finish_io(0);
            assert_eq!(r.segment, segment + 1);
            r.boundary();
        }
        assert_eq!((r.dropped, r.backlog.through.load(Ordering::Acquire)), (0, 0));
        r.enqueue(Frame { serial: 6, event: "live_end", ..Default::default() });
        r.named = true;
        r.seal(None);
        let mut messages = rx.try_iter().skip(QUEUE);
        assert!(matches!(messages.next(), Some(Msg::Page(rows)) if rows[0].serial == 1));
        let Some(Msg::Page(rows)) = messages.next() else { panic!() };
        assert_eq!(rows.len(), 5);
        assert!(rows.windows(2).all(|p| p[0].segment < p[1].segment));
        assert!(matches!(messages.next(), Some(Msg::Seal(_, 0, None))));
    }

    #[test]
    fn suspension_dispatches_after_the_drain_and_waits_for_the_tail() {
        let (mut r, rx) = congested(QUEUE);
        r.count = 15;
        r.page.push(Frame { serial: 15, ..Default::default() });
        r.split(true);
        assert_eq!(r.page.len(), 1);
        assert_eq!(r.backlog.through.load(Ordering::Acquire), 0);
        let backlog = r.backlog.clone();
        let reader = std::thread::spawn(move || {
            let Some(Msg::Flush(rows, ack)) = rx.iter().nth(QUEUE) else { panic!() };
            assert_eq!((rows.len(), rows[0].serial), (1, 15));
            assert_eq!(backlog.through.load(Ordering::Acquire), 0);
            ack.try_send(()).unwrap();
        });
        r.finish_io(80);
        reader.join().unwrap();
        assert!(r.page.is_empty());
        assert_eq!(r.dropped, 0);
    }

    #[test]
    fn seal_orders_tail_completion_and_reflight_on_one_queue() {
        let (mut r, rx) = congested(0);
        r.named = true;
        r.count = 7;
        r.submits = 6;
        r.input_serial = 3;
        r.page.push(Frame { serial: 7, event: "trial_end", ..Frame::default() });
        r.seal(Some("done".into()));
        assert_eq!((r.segment, r.count, r.submits, r.input_serial), (1, 0, 0, 0));
        r.enqueue(Frame { serial: 1, begin: 2., end: 2.01, ..Frame::default() });
        r.finish_io(0);
        assert!(matches!(rx.try_recv(), Ok(Msg::Page(rows)) if rows[0].serial == 7));
        assert!(matches!(rx.try_recv(), Ok(Msg::Seal(7, 0, Some(done))) if done == "done"));
        assert!(matches!(rx.try_recv(), Ok(Msg::Page(rows))
            if rows[0].serial == 1 && rows[0].segment == 1));
    }

    #[test]
    fn lost_tail_fails_seal_without_disabling_hand_flight() {
        let (mut r, rx) = congested(QUEUE);
        r.named = true;
        for _ in QUEUE..CAPACITY {
            r.page.push(Frame::default());
            assert!(r.send(CAPACITY, None));
        }
        let stamp = Arc::new(Stamp::default());
        r.page.push(Frame { stamp: Some(stamp.clone()), ..Frame::default() });
        r.seal(Some("must not announce".into()));
        assert_eq!(Arc::strong_count(&stamp), 1);
        assert!(r.page.is_empty());
        let f = r.begin(None, 0, Duration::ZERO, 0).unwrap();
        r.push(f);
        let (ack, _wait) = sync_channel(1);
        assert!(r.send(EXIT_LIMIT, Some(ack)));
        let mut messages = rx.try_iter().skip(CAPACITY);
        assert!(matches!(messages.next(), Some(Msg::Seal(_, 1, _))));
        assert!(matches!(messages.next(), Some(Msg::Flush(rows, _))
            if rows.len() == 1 && rows[0].serial == 1 && rows[0].dropped == 0));
    }

    #[test]
    fn suspension_timeouts_do_not_share_serial_numbers_across_seal() {
        let (mut r, _rx) = congested(0);
        r.named = true;
        r.count = 19;
        r.finish_io(2);
        assert_eq!(r.backlog.named_through.load(Ordering::Acquire), 19);
        assert_eq!(r.backlog.through.load(Ordering::Acquire), 0);
        r.seal(None);
        r.count = 1;
        r.finish_io(2);
        assert_eq!(r.backlog.named_through.load(Ordering::Acquire), 19);
        assert_eq!(r.backlog.through.load(Ordering::Acquire), 1);
    }

    #[test]
    fn writer_exit_stops_sampling_even_at_capacity() {
        let (tx, _rx) = sync_channel(CHANNEL);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        r.page.push(Frame::default());
        r.backlog.pages.store(QUEUE, Ordering::Relaxed);
        drop(CloseWriter(&r.backlog));
        assert!(r.begin(None, 0, Duration::ZERO, 0).is_none());
        assert!(r.tx.is_none() && r.page.is_empty());
        assert_eq!((r.count, r.dropped), (0, 1));
    }

    #[test]
    fn terminal_page_survives_the_display_link_stop_before_trial_seal() {
        let (tx, rx) = sync_channel(CHANNEL);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        for _ in 0..QUEUE {
            r.page.push(Frame::default());
            r.boundary();
        }
        r.enqueue(Frame { serial: 9, begin: 1., end: 1.01, ..Default::default() });
        r.count = 10;
        r.enqueue(Frame {
            serial: 10, begin: 1.02, end: 1.03, event: "trial_end", ..Default::default()
        });
        r.boundary(); // Link stopped while Trial::finished is waiting.
        r.named = true;
        r.seal(None);
        assert_eq!(r.dropped, 0);
        let mut messages = rx.try_iter().skip(QUEUE);
        assert!(matches!(messages.next(), Some(Msg::Page(rows))
            if rows.len() == 2 && rows[1].event == "trial_end"));
        assert!(matches!(messages.next(), Some(Msg::Seal(10, 0, None))));
    }

    #[test]
    fn link_stop_at_capacity_keeps_focus_tail_without_waiving_receipts() {
        let (tx, rx) = sync_channel(CHANNEL);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        for _ in 0..QUEUE {
            r.page.push(Frame::default());
            r.boundary();
        }
        r.count = 23;
        r.page.push(Frame { serial: 23, ..Default::default() });
        r.split(true);
        r.finish_io(0);
        assert_eq!(r.backlog.through.load(Ordering::Acquire), 0);
        assert_eq!(r.dropped, 0);
        assert!(matches!(rx.try_iter().nth(QUEUE), Some(Msg::Page(rows)) if rows[0].serial == 23));
    }

    #[test]
    fn disconnect_stops_sampling_and_full_queue_drops_whole_page() {
        let (tx, rx) = sync_channel(1);
        let mut r = Recorder::default();
        r.tx = Some(tx);
        for _ in 0..2 * PAGE {
            r.push(Frame::default())
        }
        assert_eq!(r.dropped, PAGE as u64);
        drop(rx);
        r.push(Frame::default());
        r.boundary();
        assert!(r.tx.is_none() && r.dropped == PAGE as u64 + 1);
    }
    #[test]
    fn invalid_diagnostic_invocations_do_not_create_ordinary_logs() {
        for flag in [
            "--duo",
            "--verify",
            "--no-frame-log",
            "--no-cadence",
            "--j-live",
            "--check-reflight",
        ] {
            assert!(Recorder::new(&[flag.into()], None).tx.is_none())
        }
    }

    fn fake_output(path: &Path) -> Log {
        Log {
            session: next_id(),
            root: None,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            town_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            al7_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            foam_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            slot_columns: false,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            auto_columns: false,
            #[cfg(skyarc_autolink)]
            flight_columns: true,
            out: BufWriter::new(File::create(path).unwrap()),
            bytes: 0,
            prev: Prior {
                gap: f64::NAN,
                ..Prior::default()
            },
            origin: 0.,
            #[cfg(skyarc_day_townleaf)]
            canopy: CanopyWindow::default(),
        }
    }

    #[test]
    fn only_owned_slot_recycles_when_all_others_are_busy() {
        let dir = temp("held");
        let _held: Vec<_> = (1..SLOTS).map(|_| open_slot(&dir).unwrap()).collect();
        let mut log = Log {
            out: open_slot(&dir).unwrap(),
            root: Some(dir.clone()),
            ..fake_output(&dir.join("extra.csv"))
        };
        let path = dir.join(format!("{SLOT_PREFIX}{}.csv", SLOTS - 1));
        let mut rec = Frame {
            serial: 14,
            begin: 12.,
            event: "old",
            ..Frame::default()
        };
        let flag = AtomicU64::new(0);
        log.page(vec![rec], &flag).unwrap();
        log.bytes = SLOT_BYTES;
        assert!(fs::read_to_string(&path).unwrap().contains(",old,"));
        rec = Frame {
            serial: 15,
            begin: 13.,
            event: "new",
            ..Frame::default()
        };
        log.page(vec![rec], &flag).unwrap();
        let raw = fs::read_to_string(&path).unwrap();
        assert!(raw.starts_with(HEADER) && raw.contains(",new,") && !raw.contains(",old,"));
        assert_eq!(
            rank_row(raw.split_inclusive('\n').nth(1).unwrap()),
            Some((log.session as u128, 15))
        );
        assert!(open_slot(&dir).is_err());
        let saved = dir.join("archive.csv");
        fs::rename(&path, &saved).unwrap();
        fs::write(&path, b"personal").unwrap();
        log.bytes = SLOT_BYTES;
        assert!(log.page(vec![Frame::default()], &flag).is_err());
        assert_eq!(fs::read(&path).unwrap(), b"personal");
        assert_eq!(fs::read_to_string(saved).unwrap(), raw);
    }

    #[test]
    fn repeated_run_labels_never_overwrite_old_results() {
        let dir = temp("repeat");
        create_trial(&dir).unwrap().write_all(b"first").unwrap();
        create_trial(&dir).unwrap().write_all(b"second").unwrap();
        assert_eq!(fs::read(dir.join("cadence.csv")).unwrap(), b"first");
        assert_eq!(fs::read_dir(dir).unwrap().count(), 2);
    }

    #[test]
    fn congestion_preserves_terminal_page_and_control_messages() {
        let (tx, rx) = sync_channel(CHANNEL);
        let mut rec = Recorder::default();
        rec.tx = Some(tx);
        for _ in 0..QUEUE {
            rec.push(Frame::default());
            rec.boundary();
        }
        for _ in 0..PAGE {
            rec.push(Frame::default());
        }
        assert_eq!(rec.dropped, PAGE as u64);
        rec.push(Frame {
            event: "live_end",
            ..Frame::default()
        });
        rec.named = true;
        rec.seal(None);
        for _ in 0..QUEUE {
            assert!(matches!(rx.try_recv(), Ok(Msg::Page(_))));
        }
        assert!(
            matches!(rx.try_recv(),Ok(Msg::Page(rows)) if rows.last().unwrap().event=="live_end")
        );
        assert!(matches!(rx.try_recv(), Ok(Msg::Seal(0, n, None)) if n == PAGE as u64));
    }

    #[test]
    fn suspend_waives_only_old_receipts_and_keeps_delayed_new_times() {
        let root = temp("waiver");
        let path = root.join("late.csv");
        let mut log = fake_output(&path);
        let through = AtomicU64::new(4);
        let stamp = Arc::new(Stamp::default());
        let new = stamp.clone();
        let make = |id, state| Frame {
            serial: id,
            submit: id,
            stamp: Some(state),
            begin: pacing::seconds(),
            end: pacing::seconds(),
            ..Frame::default()
        };
        let rows = vec![make(4, Arc::default()), make(5, stamp)];
        let before = Instant::now();
        let job = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(12));
            new.status.store(4, Ordering::Relaxed);
            new.complete.store(7.0f64.to_bits(), Ordering::Release);
            new.present.store(8.0f64.to_bits(), Ordering::Relaxed);
            new.shown.store(9.0f64.to_bits(), Ordering::Release);
        });
        log.page(rows, &through).unwrap();
        job.join().unwrap();
        assert!(before.elapsed() < Duration::from_millis(400));
        let raw = fs::read_to_string(path).unwrap();
        let col = HEADER.split(',').position(|x| x == "present_s").unwrap();
        assert_eq!(
            raw.lines()
                .map(|s| s.split(',').nth(col).unwrap())
                .collect::<Vec<_>>(),
            ["NaN", "8.00000000"]
        );
    }
}
