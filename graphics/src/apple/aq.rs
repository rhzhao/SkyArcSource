//! iOS live diagnostics. One worker, one layer and one outstanding request.
//! Only an empty drawable travels back. The host retains all flight state.
use super::pacing::{Plan, Timeline, Update};
use std::{
    sync::{
        atomic::{AtomicU8, Ordering},
        mpsc::{sync_channel, Receiver, SyncSender, TryRecvError},
        Arc,
    },
    time::{Duration, Instant},
};

#[cfg(target_os = "ios")]
use objc::rc::autoreleasepool;
#[cfg(not(target_os = "ios"))]
fn autoreleasepool(f: impl FnOnce()) {
    f()
}

pub(super) const STALL: Duration = Duration::from_millis(150);
// Suppress a back-to-back burst when a late completion is followed immediately
// by a fresh clock tick. Keep the acquired drawable until this one physics tick.
const MIN_GAP: Duration = Duration::from_nanos(8_333_334);
const QUIESCE: Duration = Duration::from_millis(20);

#[derive(Debug, PartialEq, Eq, Copy, Clone)]
#[repr(u8)]
pub(super) enum Policy {
    Original = 1,
    Wall = 2,
}
pub(super) fn policy(args: &[String]) -> Result<Option<Policy>, &'static str> {
    let count = |flag: &str| args.iter().filter(|v| *v == flag).count();
    if count("--j-live") == 0 || count("--j-aq") + count("--j-aq-wall") == 0 {
        return Ok(None);
    }
    if count("--j-live") != 1
        || count("--j-aq") != 1
        || count("--townleaf305") != 0
        || count("--j-aq-wall") > 1
        || [
            "--duo",
            "--j-clock",
            "--j-track",
            "--j-agl",
            "--j-slot",
            "--j-no-trace",
            "--j-stages", "--j-stages-sim", "--j-still", "--j-ga3", "--j-leaf", "--j-leaf-snap",
            "--clear305", "--town305", "--glass305", "--helper305", "--leaf305",
            "--leafpre305", "--j-city-combo", "--experiment218", "--full-mirror",
            "--no-frame-log",
            "--no-cadence",
        ]
        .iter()
        .any(|k| count(k) > 0)
    {
        return Err(
            "requires one --j-live and --j-aq, default clock and camera, enabled recording",
        );
    }
    Ok(Some(if count("--j-aq-wall") == 1 {
        Policy::Wall
    } else {
        Policy::Original
    }))
}

// This record lives on the original trigger. The first callback, target and
// CPU deadline are never advanced by a later observation.
#[derive(Default, Copy, Clone)]
pub(super) struct Times {
    pub policy: u8,
    pub admitted: f64,
    pub request: f64,
    pub get: f64,
    pub ready: f64,
    pub delivered: f64,
    pub first_deadline: f64,
    pub last_callback: f64,
    pub last_target: f64,
    pub last_deadline: f64,
    pub observed: u32,
    pub original_wall_ms: f64,
}
pub(super) struct Delivery {
    pub epoch: u64,
    pub plan: Option<Plan>,
    pub times: Times,
}

// Queued -> InGet is the only permission to enter the blocking system call.
// Cancellation atomically closes that gate. No lock spans nextDrawable.
const QUEUED: u8 = 0;
const IN_GET: u8 = 1;
const CLOSED: u8 = 2;
#[derive(Default)]
struct Permit(AtomicU8);
impl Permit {
    #[inline(always)]
    fn enter(&self) -> bool {
        self.0
            .compare_exchange(QUEUED, IN_GET, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
    }
    fn close(&self) {
        self.0.store(CLOSED, Ordering::Release);
    }
    fn open(&self) -> bool {
        self.0.load(Ordering::Acquire) != CLOSED
    }
}
struct Job<D> {
    gate: Arc<Permit>,
    out: SyncSender<(Option<D>, f64, f64)>,
    retired: SyncSender<()>,
}
struct Pending<D> {
    first: Update,
    epoch: u64,
    start: Instant,
    gate: Arc<Permit>,
    reply: Option<Receiver<(Option<D>, f64, f64)>>,
    retired: Receiver<()>,
}
impl<D> Pending<D> {
    fn done(&self) -> bool {
        matches!(self.retired.try_recv(), Err(TryRecvError::Disconnected))
    }
    fn cancel(&mut self) {
        self.gate.close();
        self.reply.take(); // discard any unconsumed +1 and close this generation's destination
    }
}
pub(super) struct Queue<D> {
    jobs: SyncSender<Job<D>>,
    request: Option<Pending<D>>,
    policy: Policy,
    clock: fn() -> f64,
    earliest: Option<Instant>,
    pub(super) failed: bool,
    pub(super) started: bool,
    retries: u8,
    pub(super) settling_reported: bool,
}
impl<D> Drop for Queue<D> {
    fn drop(&mut self) {
        if let Some(p) = &mut self.request {
            p.cancel();
        }
        // Closing jobs retires the worker. Never join a blocked system call.
    }
}
impl<D: Send + 'static> Queue<D> {
    pub(super) fn start(
        policy: Policy,
        get: impl Fn() -> Option<D> + Send + 'static,
        clock: fn() -> f64,
        wake: impl Fn() -> bool + Send + 'static,
    ) -> std::io::Result<Self> {
        let (jobs, inbox) = sync_channel::<Job<D>>(1);
        std::thread::Builder::new()
            .name("SkyArc AQ".into())
            .spawn(move || {
                while let Ok(Job { gate, out, retired }) = inbox.recv() {
                    autoreleasepool(|| {
                        let start = clock();
                        // Last operation before get. A pause while preparing the job
                        // closes QUEUED, so it can no longer acquire after suspension.
                        if gate.enter() {
                            let draw = get();
                            let end = clock();
                            if gate.open() {
                                let _ = out.try_send((draw, start, end));
                            }
                        }
                        drop(out);
                    });
                    drop(retired);
                    if gate.open() && !wake() {
                        return;
                    }
                }
            })?;
        Ok(Self {
            jobs,
            request: None,
            policy,
            clock,
            earliest: None,
            failed: false,
            started: false,
            retries: 0,
            settling_reported: false,
        })
    }
    pub(super) fn outstanding(&self) -> bool {
        self.request.is_some()
    }
    pub(super) fn may_retry_startup(&mut self) -> bool {
        if self.started || self.retries >= 3 {
            return false;
        }
        self.retries += 1;
        true
    }
    pub(super) fn deadline(&self) -> Option<Instant> {
        let p = self.request.as_ref()?;
        let stall = p.start + STALL;
        if p.done() {
            Some(self.earliest.map_or(stall, |t| t.min(stall)))
        } else {
            Some(stall)
        }
    }
    pub(super) fn cancel(&mut self) -> bool {
        if let Some(p) = &mut self.request {
            p.cancel();
            if !p.done() {
                return true;
            }
        }
        self.request = None;
        false
    }
    pub(super) fn fail(&mut self, why: &'static str) {
        self.cancel(); // Close immediately, even if diagnostics could block.
        if !self.failed {
            eprintln!("SkyArc AQ abort {why}");
        }
        self.failed = true;
    }
    // Only during inactive teardown, after foreground(false) has drained the GPU.
    // A timeout never permits a second get, a resize or access to the old result.
    pub(super) fn quiesce(&mut self) {
        if let Some(p) = &self.request {
            let _ = p.retired.recv_timeout(QUIESCE);
            if self.cancel() {
                eprintln!("SkyArc AQ pending system get after bounded suspend fence");
            }
        }
    }

    pub(super) fn poll(
        &mut self,
        now: Instant,
        ticket: Option<Update>,
        epoch: u64,
        timeline: &Timeline,
        last: Instant,
    ) -> Option<(Update, D)> {
        if self.failed {
            return None;
        }
        if let Some(p) = &mut self.request {
            if p.epoch != epoch || p.reply.is_none() {
                self.fail("generation-changed");
                return None;
            }
            if now >= p.start + STALL {
                self.fail("drawable-watchdog");
                return None;
            }
            if let Some(later) = ticket {
                let t = &mut p.first.aq.as_mut()?.times;
                t.last_callback = later.callback;
                t.last_target = later.presentation;
                t.last_deadline = later.deadline;
                t.observed += 1;
            }
            if !p.done() || self.earliest.is_some_and(|t| now < t) {
                return None;
            }
            let mut p = self.request.take()?;
            let Ok((Some(draw), get, ready)) = p.reply?.try_recv() else {
                self.fail("nil-or-disconnected");
                return None;
            };
            let t = &mut p.first.aq.as_mut()?.times;
            t.get = get;
            t.ready = ready;
            t.delivered = (self.clock)();
            self.earliest = Some(now + MIN_GAP);
            return Some((p.first, draw));
        }
        let mut first = ticket?;
        let stamp = (self.clock)();
        // A real link tick may trigger only while still fresh. Seal a *step*
        // now, never reinterpret its old target as a future one on worker wake.
        if !(first.callback > 0.
            && first.callback <= stamp
            && stamp < first.deadline
            && first.presentation.is_finite()
            && first.presentation > stamp)
        {
            return None;
        }
        let plan = (self.policy == Policy::Original)
            .then(|| timeline.reserve(now, last, first.presentation));
        let gate = Arc::new(Permit::default());
        let (out, reply) = sync_channel(1);
        let (retired, ack) = sync_channel(1);
        let times = Times {
            policy: self.policy as u8,
            admitted: stamp,
            request: (self.clock)(),
            first_deadline: first.deadline,
            last_callback: first.callback,
            last_target: first.presentation,
            last_deadline: first.deadline,
            original_wall_ms: plan.as_ref().map_or(0., |p| p.wall.as_secs_f64() * 1000.),
            ..Default::default()
        };
        first.aq = Some(Delivery { epoch, plan, times });
        if self
            .jobs
            .try_send(Job {
                gate: gate.clone(),
                out,
                retired,
            })
            .is_err()
        {
            self.fail("worker-unavailable");
            return None;
        }
        self.started = true;
        self.request = Some(Pending {
            first,
            epoch,
            start: now,
            gate,
            reply: Some(reply),
            retired: ack,
        });
        None
    }
}

// Keep just one worker retain. The final release runs on the UI queue even if
// the host exits during a blocked get. No layer access from its callback.
#[cfg(target_os = "ios")]
pub(super) struct WorkerLayer(pub Option<metal::MetalLayer>);
#[cfg(target_os = "ios")]
impl WorkerLayer {
    pub(super) fn next(&self) -> Option<metal::MetalDrawable> {
        self.0.as_ref()?.next_drawable().map(ToOwned::to_owned)
    }
}
#[cfg(target_os = "ios")]
impl Drop for WorkerLayer {
    fn drop(&mut self) {
        use std::ffi::c_void;
        extern "C" {
            static _dispatch_main_q: u8;
            fn dispatch_async_f(
                queue: *const c_void,
                context: *mut c_void,
                work: extern "C" fn(*mut c_void),
            );
        }
        extern "C" fn release(p: *mut c_void) {
            autoreleasepool(|| unsafe {
                drop(Box::from_raw(p.cast::<metal::MetalLayer>()));
            });
        }
        if let Some(layer) = self.0.take() {
            // dispatch/queue.h defines dispatch_get_main_queue() as &_dispatch_main_q.
            let p = Box::into_raw(Box::new(layer)).cast();
            unsafe {
                dispatch_async_f(std::ptr::addr_of!(_dispatch_main_q).cast(), p, release);
            }
        }
    }
}
