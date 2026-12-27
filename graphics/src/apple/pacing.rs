//! Optional CAMetalDisplayLink clock for active native flights.
//!
//! Core Animation and winit share the main run loop. The delegate only keeps
//! the most recent update and signals winit. It must never borrow the Host
//! from Objective-C, including during a nested AppKit layout pass.
#![allow(unexpected_cfgs)]

use foreign_types::{ForeignType, ForeignTypeRef};
use metal::{MetalDrawable, MetalDrawableRef, MetalLayer};
use objc::{
    class,
    declare::ClassDecl,
    msg_send,
    rc::{autoreleasepool, StrongPtr},
    runtime::{Class, Object, Protocol, Sel, BOOL, YES},
    sel, sel_impl,
};
use std::{
    cell::{Cell, RefCell},
    rc::{Rc, Weak},
    sync::OnceLock,
    time::{Duration, Instant},
};
use winit::event_loop::EventLoopProxy;

type Id = *mut Object;

#[link(name = "Foundation", kind = "framework")]
extern "C" {
    static NSRunLoopCommonModes: Id;
}
#[link(name = "QuartzCore", kind = "framework")]
extern "C" {
    fn CACurrentMediaTime() -> f64;
}

// QuartzCore/CAFrameRateRange.h. This is passed by value, including on arm64.
#[repr(C)]
#[derive(Clone, Copy)]
struct RateRange {
    minimum: f32,
    maximum: f32,
    preferred: f32,
}
const RATE: RateRange = RateRange {
    minimum: 30.,
    maximum: 60.,
    preferred: 60.,
};
const WATCHDOG: Duration = Duration::from_millis(150);
const RESIZE_SETTLE: Duration = Duration::from_millis(120);
const MAX_STEP: Duration = Duration::from_millis(100);

// QuartzCore accepts exactly 1.0 or 2.0 frames, even though the ABI is float.
// Only read this override when the host enables the display link.
fn requested_latency(mut args: impl Iterator<Item = std::ffi::OsString>) -> f32 {
    if args.any(|arg| arg == "--metal-display-link-latency-1") {
        1.
    } else {
        2.
    }
}

pub(super) struct Update {
    pub drawable: MetalDrawable,
    pub presentation: f64,
    deadline: f64,
}

// Use differences of targetPresentationTimestamp, not the CPU deadline,
// callback time, or a hard-coded refresh rate. Anchor the first sample to
// the existing flight timeline so enabling the link doesn't add a frame.
#[derive(Default)]
pub(super) struct Timeline {
    target: Option<f64>,
    motion: Option<Instant>,
}

impl Timeline {
    // Forget the old display's phase, but keep one continuous simulation
    // clock across timer hand-offs. A new flight starts with a new Timeline.
    pub fn reset(&mut self) {
        self.target = None;
    }

    pub fn step(
        &mut self,
        now: Instant,
        wall: Duration,
        target: Option<f64>,
    ) -> (Duration, Instant) {
        let target = target.filter(|t| t.is_finite() && *t > 0.);
        let mut dt = wall.min(MAX_STEP);
        if let (Some(t), Some(previous)) = (target, self.target) {
            let delta = t - previous;
            if dt < MAX_STEP && delta > 0. && delta <= MAX_STEP.as_secs_f64() {
                dt = Duration::from_secs_f64(delta);
            }
        }
        self.target = target;
        // Never jump backwards to the wall clock if a previous display
        // target ran ahead. Rejected frames leave both anchors untouched.
        let at = self.motion.map_or(now, |previous| previous + dt);
        if target.is_some() || self.motion.is_some() {
            self.motion = Some(at);
        }
        (dt, at)
    }
}

// A missing class is permanent. A stalled display can recover on the next
// flight, resume or resize. Stay on the timer throughout a live resize.
#[derive(Default)]
enum Availability {
    #[default]
    Ready,
    Resizing(Instant),
    UntilResume,
    Unsupported,
}

impl Availability {
    fn ready(&self, now: Instant) -> bool {
        match self {
            Self::Ready => true,
            Self::Resizing(until) => now >= *until,
            Self::UntilResume | Self::Unsupported => false,
        }
    }

    fn resume(&mut self) {
        if matches!(self, Self::UntilResume) {
            *self = Self::Ready;
        }
    }

    fn resized(&mut self, now: Instant) {
        if !matches!(self, Self::Unsupported) {
            *self = Self::Resizing(now + RESIZE_SETTLE);
        }
    }
}

struct Mailbox {
    link: Id,
    wake: Rc<EventLoopProxy<()>>,
    pending: Cell<Option<Update>>,
    callbacks: Cell<u64>,
    replaced: Cell<u64>,
}

// This app has one CAMetalLayer. The weak slot is confined to the run loop
// that installed the delegate. Ignore stale and off-thread deliveries.
thread_local! {
    static CURRENT: RefCell<Weak<Mailbox>> = const { RefCell::new(Weak::new()) };
}

extern "C" fn update(_: &Object, _: Sel, link: Id, info: Id) {
    let Some(slot) = CURRENT
        .try_with(|s| s.try_borrow().ok()?.upgrade())
        .ok()
        .flatten()
    else {
        return;
    };
    if slot.link != link || info.is_null() {
        return;
    }
    slot.callbacks.set(slot.callbacks.get() + 1);
    // SAFETY: callback values are borrowed for this invocation. The drawable
    // gets exactly one independent retain until consumed, superseded or stopped.
    autoreleasepool(|| unsafe {
        let presentation: f64 = msg_send![info, targetPresentationTimestamp];
        let deadline: f64 = msg_send![info, targetTimestamp];
        let raw: Id = msg_send![info, drawable];
        if raw.is_null()
            || !presentation.is_finite()
            || !deadline.is_finite()
            || presentation <= 0.
            || deadline <= 0.
        {
            return;
        }
        let drawable = MetalDrawableRef::from_ptr(raw.cast()).to_owned();
        if slot
            .pending
            .replace(Some(Update {
                drawable,
                presentation,
                deadline,
            }))
            .is_some()
        {
            slot.replaced.set(slot.replaced.get() + 1);
        } else {
            let _ = slot.wake.send_event(());
        }
    });
}

fn delegate_class() -> Option<&'static Class> {
    static DELEGATE: OnceLock<Option<&'static Class>> = OnceLock::new();
    *DELEGATE.get_or_init(|| {
        let mut decl = ClassDecl::new("SkyArcMetalDisplayDelegate", class!(NSObject))?;
        // Some QuartzCore builds expose the link class but no runtime
        // protocol object in a pure Rust executable. The required selector
        // is sufficient for Objective-C dispatch in that case.
        if let Some(protocol) = Protocol::get("CAMetalDisplayLinkDelegate") {
            decl.add_protocol(protocol);
        }
        // SAFETY: CAMetalDisplayLinkDelegate's only required method is
        // void metalDisplayLink:(CAMetalDisplayLink*) needsUpdate:(...*).
        unsafe {
            decl.add_method(
                sel!(metalDisplayLink:needsUpdate:),
                update as extern "C" fn(&Object, Sel, Id, Id),
            );
        }
        Some(decl.register())
    })
}

struct Link {
    raw: StrongPtr,
    // CAMetalDisplayLink.delegate is weak.
    _delegate: StrongPtr,
    slot: Rc<Mailbox>,
}

impl Link {
    fn install(layer: &MetalLayer, wake: Rc<EventLoopProxy<()>>, latency: f32) -> Option<Self> {
        // Class lookup keeps macOS <14 and iOS <17 on the old timer.
        let class = Class::get("CAMetalDisplayLink")?;
        let delegate_class = delegate_class()?;
        // SAFETY: main thread only. All +1 objects have an RAII owner
        // before registration. The run loop and mode are Foundation-owned.
        unsafe {
            let main: BOOL = msg_send![class!(NSThread), isMainThread];
            if main != YES || CURRENT.with(|s| s.borrow().upgrade().is_some()) {
                return None;
            }
            let run_loop: Id = msg_send![class!(NSRunLoop), mainRunLoop];
            let delegate = StrongPtr::new(msg_send![delegate_class, new]);
            if run_loop.is_null() || (*delegate).is_null() {
                return None;
            }
            let alloc: Id = msg_send![class, alloc];
            let raw = StrongPtr::new(msg_send![alloc, initWithMetalLayer: layer.as_ptr() as Id]);
            if (*raw).is_null() {
                return None;
            }
            let slot = Rc::new(Mailbox {
                link: *raw,
                wake,
                pending: Cell::new(None),
                callbacks: Cell::new(0),
                replaced: Cell::new(0),
            });
            let link = Self {
                raw,
                _delegate: delegate,
                slot,
            };
            CURRENT.with(|s| s.replace(Rc::downgrade(&link.slot)));
            let _: () = msg_send![*link.raw, setPreferredFrameRateRange: RATE];
            let _: () = msg_send![*link.raw, setPreferredFrameLatency: latency];
            let _: () = msg_send![*link.raw, setDelegate: *link._delegate];
            let _: () = msg_send![*link.raw, addToRunLoop: run_loop forMode: NSRunLoopCommonModes];
            Some(link)
        }
    }
}

impl Drop for Link {
    fn drop(&mut self) {
        let _ = CURRENT.try_with(|s| s.replace(Weak::new()));
        // SAFETY: same main thread and still-owned link and delegate.
        // Invalidate before another caller can use layer.nextDrawable.
        unsafe {
            let _: () = msg_send![*self.raw, setPaused: YES];
            let _: () = msg_send![*self.raw, setDelegate: std::ptr::null_mut::<Object>()];
            let _: () = msg_send![*self.raw, invalidate];
        }
        self.slot.pending.take();
    }
}

pub(super) struct Driver {
    wake: Rc<EventLoopProxy<()>>,
    latency: f32,
    link: Option<Link>,
    availability: Availability,
    expires: Instant,
    last_target: f64,
    taken: u64,
    submitted: u64,
    stale: u64,
    late: u64,
    fallbacks: u64,
}

impl Driver {
    pub fn new(wake: EventLoopProxy<()>) -> Self {
        let latency = requested_latency(std::env::args_os());
        eprintln!("SkyArc display link requested (30–60 Hz, preferred 60) latency={latency}");
        Self {
            wake: Rc::new(wake),
            latency,
            link: None,
            availability: Availability::default(),
            expires: Instant::now(),
            last_target: 0.,
            taken: 0,
            submitted: 0,
            stale: 0,
            late: 0,
            fallbacks: 0,
        }
    }

    pub fn active(&self) -> bool {
        self.link.is_some()
    }

    fn report(&self, reason: &str) {
        let (received, replaced) = self
            .link
            .as_ref()
            .map_or((0, 0), |l| (l.slot.callbacks.get(), l.slot.replaced.get()));
        eprintln!("SkyArc display link {reason} callbacks={received} taken={} submitted={} replaced={replaced} stale={} late={} fallbacks={}",
            self.taken, self.submitted, self.stale, self.late, self.fallbacks);
    }

    pub fn stop(&mut self) {
        if self.active() {
            self.report("stopped");
            self.link = None;
        }
        self.availability.resume();
    }

    pub fn resized(&mut self, now: Instant) {
        self.availability.resized(now);
    }

    // None hands control back to the original timer.
    // An empty update just means the main loop woke for an unrelated event.
    pub fn poll(&mut self, layer: &MetalLayer, now: Instant) -> Option<(Instant, Option<Update>)> {
        if !self.availability.ready(now) {
            return None;
        }
        if self.link.is_none() {
            self.taken = 0;
            self.submitted = 0;
            self.stale = 0;
            self.late = 0;
            self.last_target = 0.;
            self.link = Link::install(layer, self.wake.clone(), self.latency);
            if self.link.is_none() {
                self.availability = Availability::Unsupported;
                self.fallbacks += 1;
                self.report("unsupported");
                return None;
            }
            self.expires = Instant::now() + WATCHDOG;
            self.report("started");
        }
        let slot = &self.link.as_ref()?.slot;
        if let Some(ticket) = slot.pending.take() {
            // SAFETY: both timestamps are on Core Animation's media clock.
            if ticket.presentation > self.last_target
                && ticket.deadline > unsafe { CACurrentMediaTime() }
            {
                self.last_target = ticket.presentation;
                self.expires = now + WATCHDOG;
                self.taken += 1;
                return Some((self.expires, Some(ticket)));
            }
            self.stale += 1;
        }
        if now >= self.expires {
            self.fallbacks += 1;
            self.report("timeout");
            self.link = None;
            self.availability = Availability::UntilResume;
            return None;
        }
        Some((self.expires, None))
    }

    pub fn finished(&mut self, frame: &Update, submitted: bool) {
        if !submitted {
            return;
        }
        self.submitted += 1;
        // A conservative upper bound on missed present deadlines. Includes
        // the CPU work between presenting the drawable and ending the tick.
        if unsafe { CACurrentMediaTime() } > frame.deadline {
            self.late += 1;
        }
        if self.submitted == 1 {
            self.report("running");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn latency_override_is_discrete_and_opt_in() {
        let read = |arg: &str| requested_latency(std::iter::once(arg.into()));
        assert_eq!(read("--metal-display-link"), 2.);
        assert_eq!(read("--metal-display-link-latency-1.5"), 2.);
        assert_eq!(read("--metal-display-link-latency-1"), 1.);
    }

    #[test]
    fn future_targets_cancel_host_jitter_without_adding_startup_latency() {
        let mut timeline = Timeline::default();
        let origin = Instant::now();
        let first = Duration::from_millis(14);
        assert_eq!(timeline.step(origin, first, Some(12.)), (first, origin));
        let mut previous = origin;
        let mut cumulative = Duration::ZERO;
        for (i, elapsed_ms) in [23, 33, 65, 67, 83, 100].into_iter().enumerate() {
            let now = origin + Duration::from_millis(elapsed_ms);
            let target = 12. + (i + 1) as f64 / 60.;
            let (dt, at) = timeline.step(now, now - previous, Some(target));
            assert_eq!(dt, Duration::from_nanos(16_666_667));
            cumulative += dt;
            assert_eq!(at, origin + cumulative);
            previous = now;
        }
    }

    #[test]
    fn variable_refresh_dropped_updates_and_fallback_keep_wall_accounting() {
        let mut timeline = Timeline::default();
        let mut now = Instant::now();
        let mut at = now;
        let mut target = 200.;
        timeline.step(now, Duration::ZERO, Some(target));
        for delta in [1. / 60., 1. / 48., 1. / 40., 1. / 30., 2. / 30.] {
            let wall = Duration::from_secs_f64(delta + 0.002);
            now += wall;
            target += delta;
            let dt = Duration::from_secs_f64(delta);
            at += dt;
            assert_eq!(timeline.step(now, wall, Some(target)), (dt, at));
        }
        let wall = Duration::from_millis(15);
        // The route stays on the flight's accumulated clock even when
        // the display callback and wall time disagree at hand-off.
        for target in [None, None, Some(999.)] {
            now += wall;
            at += wall;
            assert_eq!(timeline.step(now, wall, target), (wall, at));
        }
    }

    #[test]
    fn backwards_nonfinite_and_stalled_clocks_reanchor() {
        let mut clock = Timeline::default();
        let mut now = Instant::now();
        let elapsed = Duration::from_millis(21);
        for bad in [100., 100., 99., -1., f64::NAN, f64::INFINITY, 100., 100.2] {
            now += elapsed;
            assert_eq!(clock.step(now, elapsed, Some(bad)), (elapsed, now));
        }
        let cap = Duration::from_millis(100);
        let stall = Duration::from_millis(425);
        assert_eq!(
            clock.step(now + stall, stall, Some(100.22)),
            (cap, now + cap)
        );
    }

    #[test]
    fn timer_only_keeps_wall_time_and_existing_simulation_cap() {
        let mut clock = Timeline::default();
        let mut now = Instant::now();
        for ms in [16, 17, 45, 180, 16] {
            let wall = Duration::from_millis(ms);
            now += wall;
            assert_eq!(clock.step(now, wall, None), (wall.min(MAX_STEP), now));
        }
    }

    #[test]
    fn ahead_of_wall_restart_and_queue_skips_never_rewind_or_double_count() {
        let mut clock = Timeline::default();
        let start = Instant::now();
        let ms = Duration::from_millis;
        clock.step(start, Duration::ZERO, Some(1.));
        // One intervening callback was rejected before admission.
        let at = start + ms(40);
        assert_eq!(clock.step(start + ms(10), ms(10), Some(1.04)), (ms(40), at));
        clock.reset();
        assert_eq!(clock.step(start + ms(15), ms(5), None), (ms(5), at + ms(5)));
        assert_eq!(
            clock.step(start + ms(25), ms(10), Some(2.)),
            (ms(10), at + ms(15))
        );
        assert_eq!(
            clock.step(start + ms(250), ms(225), Some(2.2)),
            (MAX_STEP, at + ms(115))
        );
    }

    #[test]
    fn transient_failures_retry_on_resume_and_resize_waits_until_stable() {
        let now = Instant::now();
        let mut state = Availability::UntilResume;
        assert!(!state.ready(now + WATCHDOG));
        state.resume();
        assert!(state.ready(now));
        state.resized(now);
        state.resized(now + RESIZE_SETTLE / 2);
        state.resume();
        assert!(!state.ready(now + RESIZE_SETTLE));
        assert!(state.ready(now + RESIZE_SETTLE * 2));
        state = Availability::Unsupported;
        state.resume();
        state.resized(now);
        assert!(!state.ready(now + RESIZE_SETTLE * 2));
    }

    #[test]
    fn callback_abi_matches_quartz_core_without_creating_a_gpu_device() {
        assert_eq!(std::mem::size_of::<RateRange>(), 12);
        assert_eq!(std::mem::align_of::<RateRange>(), 4);
        let Some(link) = Class::get("CAMetalDisplayLink") else {
            return;
        };
        let range = link
            .instance_method(sel!(setPreferredFrameRateRange:))
            .unwrap();
        assert_eq!(
            range.argument_type(2).unwrap().as_str(),
            "{CAFrameRateRange=fff}"
        );
        let class = delegate_class().unwrap();
        let callback = class
            .instance_method(sel!(metalDisplayLink:needsUpdate:))
            .unwrap();
        assert_eq!(callback.arguments_count(), 4);
        assert_eq!(callback.return_type().as_str(), "v");
        assert_eq!(callback.argument_type(2).unwrap().as_str(), "@");
        assert_eq!(callback.argument_type(3).unwrap().as_str(), "@");
        if let Some(protocol) = Protocol::get("CAMetalDisplayLinkDelegate") {
            assert!(class.conforms_to(protocol));
        }
    }
}
