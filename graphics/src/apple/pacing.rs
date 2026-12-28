//! Display-synchronized motion for native flights. On iOS, the display link
//! supplies timestamps only. Menus, pauses, re-flights and flight all use
//! the same CAMetalLayer acquisition and command-buffer presentation path.
//!
//! Core Animation and winit share the main run loop. The delegate only keeps
//! the most recent update and signals winit. It must never borrow the Host
//! from Objective-C, including during a nested AppKit layout pass.
#![allow(unexpected_cfgs)]

#[cfg(target_os = "macos")]
use foreign_types::{ForeignType, ForeignTypeRef};
#[cfg(target_os = "macos")]
use metal::MetalDrawableRef;
use metal::{MetalDrawable, MetalLayer};
use objc::{
    class,
    declare::ClassDecl,
    msg_send,
    rc::StrongPtr,
    runtime::{Class, Object, Sel, BOOL, YES},
    sel, sel_impl,
};
#[cfg(target_os = "macos")]
use objc::{rc::autoreleasepool, runtime::Protocol};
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
#[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
const RATE_FINE: RateRange = RateRange { minimum: 30., maximum: 120., preferred: 120. };
const RESIZE_SETTLE: Duration = Duration::from_millis(120);
use super::motion_clock::MAX_STEP;

// QuartzCore accepts exactly 1.0 or 2.0 frames, even though the ABI is float.
// Only read this override when the host enables the display link.
fn requested_latency(mut args: impl Iterator<Item = std::ffi::OsString>) -> f32 {
    if args.any(|arg| arg == "--metal-display-link-latency-1") {
        1.
    } else {
        2.
    }
}

pub(super) fn seconds() -> f64 { unsafe { CACurrentMediaTime() } }

pub(super) struct Update {
    pub callback: f64,
    pub replaced: u64,
    pub stale: u64,
    pub late: u64,
    pub drawable: Option<MetalDrawable>,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) aq: Option<super::aq::Delivery>,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    pub(super) slot: super::slot305::Sample,
    pub presentation: f64,
    pub(super) deadline: f64,
}

// Use differences of targetPresentationTimestamp, not the CPU deadline,
// callback time, or a hard-coded refresh rate. Anchor the first sample to
// the existing flight timeline so enabling the link doesn't add a frame.
#[derive(Default)]
pub(super) struct Timeline {
    target: Option<f64>,
    motion: Option<Instant>,
    filter: super::motion_clock::Filter,
    pub raw_ms: f64,
    // A target interval entered Filter::apply. A late callback can pass it through unchanged.
    pub use_rate: bool,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    last_issue: Option<Instant>,
}

impl Timeline {
    // Forget the old display's phase, but keep one continuous simulation
    // clock across timer hand-offs. A new flight starts with a new Timeline.
    pub fn reset(&mut self) {
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        { self.last_issue = None; }
        self.target = None;
        self.use_rate = false;
        self.filter = Default::default();
    }

    pub fn offset(&self) -> f64 { self.filter.offset() }
    #[cfg(test)]
    pub fn step(&mut self,now:Instant,wall:Duration,target:Option<f64>)->(Duration,Instant){
        self.follow(now,wall,target,super::motion_clock::Mode::Target)
    }
    pub fn follow(
        &mut self,
        now: Instant,
        wall: Duration,
        target: Option<f64>,
        mode: super::motion_clock::Mode,
    ) -> (Duration, Instant) {
        let target = target.filter(|t| t.is_finite() && *t > 0.);
        let mut dt = wall.min(MAX_STEP);
        let mut use_rate=false;
        if let (Some(t), Some(previous)) = (target, self.target) {
            let delta = t - previous;
            // The 100 ms cap bounds the simulation step, not callback jitter.
            // A pause or link hand-off already cleared the target anchor. Keep
            // a separate stall guard even if a fresh ticket beats the watchdog.
            let stall = if cfg!(target_os = "ios") && mode == super::motion_clock::Mode::Conserved {
                WATCHDOG
            } else {
                MAX_STEP
            };
            if wall < stall && delta > 0. {
                if mode == super::motion_clock::Mode::Conserved {
                    // Compare at the same precision as the simulation. A nominal
                    // 100 ms delta can straddle the f64 cutoff at different uptimes.
                    if let Ok(step) = Duration::try_from_secs_f64(delta) {
                        if !step.is_zero() && step <= MAX_STEP {
                            dt = step;
                            use_rate = true;
                        }
                    }
                } else if delta <= MAX_STEP.as_secs_f64() {
                    dt = Duration::from_secs_f64(delta);
                    use_rate = true;
                }
            }
        }
        self.target = target;
        self.use_rate = use_rate;
        self.raw_ms=dt.as_secs_f64()*1e3;
        if use_rate {
            dt=self.filter.apply(dt,wall,mode);
        } else if mode == super::motion_clock::Mode::Conserved {
            // Missing tickets invalidate the cadence estimate only. Clearing
            // phase on each gap would lose real time on repeated same-sign gaps.
            self.filter.forget_rate();
        } else {
            self.filter=Default::default();
        }
        // A rejected or delayed timestamp inside the same flight passes through
        // without losing outstanding phase. Explicit link hand-offs call reset().
        // Never jump backwards to the wall clock if a previous display
        // target ran ahead. Rejected frames leave both anchors untouched.
        let at = self.motion.map_or(now, |previous| previous + dt);
        if target.is_some() || self.motion.is_some() {
            self.motion = Some(at);
        }
        (dt, at)
    }
}

// An AQ trigger may reserve a step while its deadline is still in the future.
// Nothing is published until Client::tick passes the original frame-slot check.
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
pub(super) struct Plan {
    issued: Instant,
    pub(super) wall: Duration,
    step: Duration,
    motion: Instant,
    target: f64,
    use_rate: bool,
}

#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
impl Timeline {
    pub(super) fn reserve(&self, issued: Instant, last: Instant, target: f64) -> Plan {
        // Original is restricted to Mode::Target, whose filter has no rate state.
        let mut next = Self { target: self.target, motion: self.motion, ..Self::default() };
        let wall = issued.saturating_duration_since(self.last_issue.unwrap_or(last));
        let (step, motion) = next.follow(issued, wall, Some(target), super::motion_clock::Mode::Target);
        Plan { issued, wall, step, motion, target, use_rate: next.use_rate }
    }

    pub(super) fn admit(&mut self, now: Instant, wall: Duration, tick: Option<&Update>,
                        mode: super::motion_clock::Mode) -> (Duration, Instant) {
        if let Some(delivery) = tick.and_then(|t| t.aq.as_ref()) {
            if let Some(p) = &delivery.plan {
                self.last_issue = Some(p.issued);
                self.target = Some(p.target);
                self.motion = Some(p.motion);
                self.use_rate = p.use_rate;
                self.raw_ms = p.step.as_secs_f64() * 1e3;
                self.filter = Default::default();
                return (p.step, p.motion);
            }
            // Separate wall experiment. No target deltas, even on a fresh wake.
            self.last_issue = None;
            return self.follow(now, wall, None, super::motion_clock::Mode::Target);
        }
        self.last_issue = None;
        self.follow(now, wall, tick.map(|u| u.presentation), mode)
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
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    arm: Cell<super::slot305::Arm>,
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

fn mailbox(link: Id) -> Option<Rc<Mailbox>> {
    let slot = CURRENT
        .try_with(|s| s.try_borrow().ok()?.upgrade())
        .ok()??;
    (slot.link == link).then_some(slot)
}

impl Mailbox {
    fn deliver(&self, frame: Update) {
        self.callbacks.set(self.callbacks.get() + 1);
        if self.pending.replace(Some(frame)).is_some() {
            self.replaced.set(self.replaced.get() + 1);
        } else {
            let _ = self.wake.send_event(());
        }
    }
}

// Only a timestamp crosses the callback boundary. In particular, there is
// never a retained IOSurface to abandon on a pause, resize or restart.
extern "C" fn display_tick(_: &Object, _: Sel, link: Id) {
    let Some(slot) = mailbox(link) else { return };
    // SAFETY: only the registered CADisplayLink can reach this point.
    let target: f64 = unsafe { msg_send![link, targetTimestamp] };
    if target.is_finite() && target > 0. {
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        let tick_ms = if slot.arm.get() != super::slot305::Arm::Off {
            // SAFETY: this is the registered iOS CADisplayLink. Its
            // timestamp and targetTimestamp share the same media clock.
            let stamp: f64 = unsafe { msg_send![link, timestamp] };
            if stamp.is_finite() && stamp > 0. && stamp < target {
                (target - stamp) * 1e3
            } else { f64::NAN }
        } else { 0. };
        slot.deliver(Update {
            drawable: None,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq: None,
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            slot: super::slot305::Sample { arm: slot.arm.get(), tick_ms, ..Default::default() },
            callback: seconds(), replaced: 0, stale: 0, late: 0,
            presentation: target,
            deadline: target,
        });
    }
}

#[cfg(target_os = "macos")]
extern "C" fn update(_: &Object, _: Sel, link: Id, info: Id) {
    let Some(slot) = mailbox(link) else { return };
    if info.is_null() {
        return;
    }
    // SAFETY: callback values are borrowed for this invocation. The drawable
    // gets exactly one independent retain until consumed, superseded or stopped.
    autoreleasepool(|| unsafe {
        let presentation: f64 = msg_send![info, targetPresentationTimestamp];
        let deadline: f64 = msg_send![info, targetTimestamp];
        let raw: Id = msg_send![info, drawable];
        if !raw.is_null()
            && presentation.is_finite()
            && deadline.is_finite()
            && presentation > 0.
            && deadline > 0.
        {
            slot.deliver(Update {
                callback: seconds(), replaced: 0, stale: 0, late: 0,
                drawable: Some(MetalDrawableRef::from_ptr(raw.cast()).to_owned()),
                presentation,
                deadline,
            });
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
        #[cfg(target_os = "macos")]
        if let Some(protocol) = Protocol::get("CAMetalDisplayLinkDelegate") {
            decl.add_protocol(protocol);
        }
        // SAFETY: the selectors use the Objective-C sender / delegate ABIs.
        unsafe {
            decl.add_method(
                sel!(displayTick:),
                display_tick as extern "C" fn(&Object, Sel, Id),
            );
            #[cfg(target_os = "macos")]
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
    clock_only: bool,
    // CAMetalDisplayLink.delegate is weak.
    _delegate: StrongPtr,
    slot: Rc<Mailbox>,
}

impl Link {
    fn install(
        _layer: &MetalLayer,
        view: Id,
        wake: Rc<EventLoopProxy<()>>,
        _latency: f32,
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        arm: super::slot305::Arm,
    ) -> Option<Self> {
        let clock_only =
            cfg!(target_os = "ios") || std::env::args_os().any(|a| a == "--scene-display-link");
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
            #[cfg(target_os = "macos")]
            let raw = if clock_only {
                // Allow exercising the phone's clock-only path on an NSView.
                let available: BOOL =
                    msg_send![view, respondsToSelector: sel!(displayLinkWithTarget:selector:)];
                if available != YES {
                    return None;
                }
                let link: Id =
                    msg_send![view, displayLinkWithTarget: *delegate selector: sel!(displayTick:)];
                if link.is_null() {
                    return None;
                }
                StrongPtr::retain(link)
            } else {
                let class = Class::get("CAMetalDisplayLink")?;
                let alloc: Id = msg_send![class, alloc];
                StrongPtr::new(msg_send![alloc, initWithMetalLayer: _layer.as_ptr() as Id])
            };
            #[cfg(target_os = "ios")]
            let raw = {
                // UIKit's scene API follows the active screen of a folding phone.
                let window: Id = msg_send![view, window];
                let scene: Id = msg_send![window, windowScene];
                let available: BOOL =
                    msg_send![scene, respondsToSelector: sel!(displayLinkWithTarget:selector:)];
                let link: Id = if available == YES {
                    msg_send![scene, displayLinkWithTarget: *delegate selector: sel!(displayTick:)]
                } else {
                    msg_send![class!(CADisplayLink), displayLinkWithTarget: *delegate selector: sel!(displayTick:)]
                };
                if link.is_null() {
                    return None;
                }
                StrongPtr::retain(link)
            };
            if (*raw).is_null() {
                return None;
            }
            let slot = Rc::new(Mailbox {
                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                arm: Cell::new(arm),
                link: *raw,
                wake,
                pending: Cell::new(None),
                callbacks: Cell::new(0),
                replaced: Cell::new(0),
            });
            let link = Self {
                raw,
                clock_only,
                _delegate: delegate,
                slot,
            };
            CURRENT.with(|s| s.replace(Rc::downgrade(&link.slot)));
            let rate = RATE;
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            let rate = if arm.link() { RATE_FINE } else { rate };
            let _: () = msg_send![*link.raw, setPreferredFrameRateRange: rate];
            #[cfg(target_os = "macos")]
            if !clock_only {
                let _: () = msg_send![*link.raw, setPreferredFrameLatency: _latency];
                let _: () = msg_send![*link.raw, setDelegate: *link._delegate];
            }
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
            #[cfg(target_os = "macos")]
            if !self.clock_only {
                let _: () = msg_send![*self.raw, setDelegate: std::ptr::null_mut::<Object>()];
            }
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
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) observing: bool,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    pub(super) slot_arm: super::slot305::Arm,
    // Energy debt belongs to this driver, never to a scene or a link.
    #[cfg(skyarc_autolink)]
    flight_debt: (f64, u16),
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    slot_skipped: u64,
    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    adaptive: Option<Box<super::slot_auto::Control<super::cadence::SlotReceipt>>>,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    observed: u64,
    taken: u64,
    submitted: u64,
    stale: u64,
    late: u64,
    fallbacks: u64,
}

impl Driver {
    pub fn new(wake: EventLoopProxy<()>) -> Self {
        let latency = requested_latency(std::env::args_os());
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let show_default = !std::env::args_os().any(|a| a == "--j-slot");
        #[cfg(not(all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        let show_default = true;
        if show_default { eprintln!("SkyArc display link requested (30–60 Hz, preferred 60)"); }
        Self {
            wake: Rc::new(wake),
            latency,
            link: None,
            availability: Availability::default(),
            expires: Instant::now(),
            last_target: 0.,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            observing: false,
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            slot_arm: Default::default(),
            #[cfg(skyarc_autolink)]
            flight_debt: (0., 0),
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            slot_skipped: 0,
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            adaptive: None,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            observed: 0,
            taken: 0,
            submitted: 0,
            stale: 0,
            late: 0,
            fallbacks: 0,
        }
    }

    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) fn aq_settling(&self, now: Instant) -> bool {
        matches!(self.availability, Availability::Resizing(until) if now < until)
    }

    pub fn active(&self) -> bool {
        self.link.is_some()
    }

    fn report(&self, reason: &str) {
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        if self.slot_arm != super::slot305::Arm::Off {
            let request = self.adaptive.as_ref().map_or(
                if self.slot_arm.link() { 120 } else { 60 }, |a| a.mode.preferred);
            #[cfg(not(skyarc_autolink))]
            eprintln!("SkyArc j-slot {reason} arm={:?} preferred={request} skipped={}",
                      self.slot_arm, self.slot_skipped);
            #[cfg(skyarc_autolink)]
            eprintln!("SkyArc A1 AutoLink {reason} arm={:?} preferred={request} skipped={}",
                      self.slot_arm, self.slot_skipped);
        }
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        if self.observed != 0 {
            eprintln!("SkyArc AQ intermediate callbacks={}", self.observed);
        }
        let (received, replaced) = self
            .link
            .as_ref()
            .map_or((0, 0), |l| (l.slot.callbacks.get(), l.slot.replaced.get()));
        eprintln!("SkyArc display link {reason} callbacks={received} taken={} submitted={} replaced={replaced} stale={} late={} fallbacks={}",
            self.taken, self.submitted, self.stale, self.late, self.fallbacks);
    }

    #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
    pub(super) fn adapt(
        &mut self,
        ticket: &Update,
        feedback: Option<super::slot_auto::Feedback<super::cadence::SlotReceipt>>,
        #[cfg(skyarc_autolink)] submitted: bool,
    ) {
        let (Some(state), Some(link)) = (self.adaptive.as_mut(), self.link.as_ref()) else { return };
        let previous = state.mode;
        #[cfg(skyarc_autolink)]
        {
            state.flight(ticket.callback, submitted, ticket.slot.tick_ms, feedback);
            self.flight_debt = state.debt();
        }
        #[cfg(not(skyarc_autolink))]
        state.update(ticket.slot.tick_ms, feedback);
        if state.mode != previous {
            let m = state.mode;
            if previous.preferred == m.preferred {
                #[cfg(not(skyarc_autolink))]
                eprintln!("SkyArc j-slot state preferred={} changes={} reason={} arm={:?}",
                          m.preferred, m.changes, m.reason, self.slot_arm);
                #[cfg(skyarc_autolink)]
                eprintln!("SkyArc A1 AutoLink state preferred={} changes={} reason={} arm={:?}",
                          m.preferred, m.changes, m.reason, self.slot_arm);
                return;
            }
            let rate = if m.preferred == 120 { RATE_FINE } else { RATE };
            // SAFETY: main run loop, live CADisplayLink retained by this Driver.
            // No invalidation, timeline reset, callback work or synchronous wait.
            unsafe { let _: () = msg_send![*link.raw, setPreferredFrameRateRange: rate]; }
            #[cfg(not(skyarc_autolink))]
            eprintln!("SkyArc j-slot switch preferred={} changes={} reason={} arm={:?}",
                      m.preferred, m.changes, m.reason, self.slot_arm);
            #[cfg(skyarc_autolink)]
            eprintln!("SkyArc A1 AutoLink switch preferred={} changes={} reason={} arm={:?}",
                      m.preferred, m.changes, m.reason, self.slot_arm);
        }
    }

    #[cfg(skyarc_autolink)]
    pub(super) fn attach_flight(&mut self) {
        let Some(link) = self.link.as_ref() else { return };
        link.slot.arm.set(self.slot_arm);
        self.adaptive = Some(Box::new(super::slot_auto::Control::resume(self.flight_debt)));
        self.report("attached");
    }

    pub fn stop(&mut self) {
        if self.active() {
            self.report("stopped");
            self.link = None;
        }
        self.availability.resume();
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        { self.adaptive = None; }
    }

    pub fn resized(&mut self, now: Instant) {
        self.availability.resized(now);
    }

    // None hands control back to the original timer.
    // An empty update just means the main loop woke for an unrelated event.
    pub fn poll(
        &mut self,
        layer: &MetalLayer,
        view: Id,
        now: Instant,
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        timeline: &Timeline,
    ) -> Option<(Instant, Option<Update>)> {
        if !self.availability.ready(now) {
            return None;
        }
        if self.link.is_none() {
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            { self.observed = 0; self.slot_skipped = 0; }
            #[cfg(skyarc_autolink)]
            { self.slot_skipped = 0; }
            self.taken = 0;
            self.submitted = 0;
            self.stale = 0;
            self.late = 0;
            self.last_target = 0.;
            self.link = Link::install(
                layer, view, self.wake.clone(), self.latency,
                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                self.slot_arm,
            );
            if self.link.is_none() {
                self.availability = Availability::Unsupported;
                self.fallbacks += 1;
                self.report("unsupported");
                return None;
            }
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            {
                #[cfg(not(skyarc_autolink))]
                let new = || super::slot_auto::Control::lab(self.slot_arm);
                #[cfg(skyarc_autolink)]
                let new = || super::slot_auto::Control::resume(self.flight_debt);
                self.adaptive = self.slot_arm.adaptive().then(|| Box::new(new()));
            }
            self.expires = Instant::now() + WATCHDOG;
            if self.link.as_ref()?.clock_only {
                eprintln!("SkyArc CADisplayLink clock-only, queue presentation");
            } else {
                eprintln!("SkyArc CAMetalDisplayLink latency={}", self.latency);
            }
            self.report("started");
        }
        let slot = &self.link.as_ref()?.slot;
        if let Some(mut ticket) = slot.pending.take() {
            // SAFETY: both timestamps are on Core Animation's media clock.
            let valid = ticket.presentation > self.last_target
                && ticket.deadline > unsafe { CACurrentMediaTime() };
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            let skip = valid && ticket.slot.skip(timeline.target, ticket.presentation);
            #[cfg(not(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2))))]
            let skip = false;
            if !valid {
                self.stale += 1;
            } else if skip {
                // Suppress before tick, never rearm the watchdog for a skipped
                // target. Stale, duplicate and expired updates stay observable.
                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                { self.slot_skipped += 1; }
            } else {
                #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                {
                    ticket.slot.callbacks = slot.callbacks.get();
                    ticket.slot.skipped = self.slot_skipped;
                    if let Some(a) = &self.adaptive {
                        ticket.slot.pref_hz = a.mode.preferred;
                        ticket.slot.changes = a.mode.changes;
                        ticket.slot.reason = a.mode.reason;
                    }
                }
                ticket.replaced = slot.replaced.get();
                ticket.stale = self.stale;
                ticket.late = self.late;
                self.last_target = ticket.presentation;
                self.expires = now + WATCHDOG;
                #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
                if self.observing { self.observed += 1; } else { self.taken += 1; }
                #[cfg(not(all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
                { self.taken += 1; }
                return Some((self.expires, Some(ticket)));
            }
        }
        if now >= self.expires {
            self.fallbacks += 1;
            self.report("timeout");
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            { self.adaptive = None; }
            self.link = None;
            self.availability = Availability::UntilResume;
            return None;
        }
        Some((self.expires, None))
    }

    pub fn finished(&mut self, frame: &Update, submitted: bool, cpu_end: Option<f64>) {
        if !submitted {
            return;
        }
        self.submitted += 1;
        // Same CPU endpoint as late_current for sampled frames. The CPU
        // deadline can differ from target presentation on CAMetalDisplayLink.
        // Passing it does not prove that an image missed a refresh.
        if cpu_end.unwrap_or_else(seconds) > frame.deadline {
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
    fn conserved_restarts_rate_after_skipped_callback_without_rewinding() {
        use super::super::motion_clock::Mode::Conserved;
        let mut t=Timeline::default();
        let now=Instant::now();
        let mut stamp=100.;
        for _ in 0..10 {
            stamp+=0.040;
            t.follow(now,Duration::from_millis(40),Some(stamp),Conserved);
        }
        stamp+=0.2;
        let (step,prev)=t.follow(now,Duration::from_millis(200),Some(stamp),Conserved);
        assert_eq!(step,MAX_STEP);
        let dt=Duration::from_nanos(16_666_667);
        let (step,next)=t.follow(now,dt,Some(stamp+dt.as_secs_f64()),Conserved);
        assert_eq!((step,next-prev),(dt,dt));
    }

    #[test]
    fn conserved_uses_duration_precision_at_the_cap() {
        use super::super::motion_clock::Mode::Conserved;
        let now = Instant::now();
        for start in [100.0, 1000.0, 1_000_000.0] {
            for (d, want) in [(0.1, 100), (0.100_000_002, 99), (0.000_000_000_1, 99)] {
                let mut t = Timeline::default();
                t.follow(now, Duration::ZERO, Some(start), Conserved);
                let wall = Duration::from_millis(99);
                let (step, _) = t.follow(now, wall, Some(start + d), Conserved);
                assert_eq!(step, Duration::from_millis(want));
            }
        }
    }

    #[test]
    fn conserved_late_wall_interval_preserves_valid_ios_targets_only() {
        use super::super::motion_clock::Mode::{Conserved, Target};
        let start = Instant::now();
        let ios = cfg!(target_os = "ios");
        for wall in [99, 100, 101, 115, 149, 150, 151, 425] {
            let elapsed = Duration::from_millis(wall);
            for ns in [83_333_333, 100_000_000, 100_000_001] {
                let mut t = Timeline::default();
                t.follow(start, Duration::ZERO, Some(100.), Conserved);
                let d = Duration::from_nanos(ns);
                let (step, at) = t.follow(start + elapsed, elapsed, Some(100. + d.as_secs_f64()), Conserved);
                let usable = d <= MAX_STEP && elapsed < if ios { WATCHDOG } else { MAX_STEP };
                assert_eq!(t.use_rate, usable);
                assert_eq!(step, if usable { d } else { elapsed.min(MAX_STEP) });
                assert_eq!(at, start + step);
                t.reset();
                t.follow(start + elapsed, elapsed, Some(100.15), Conserved);
                assert!(!t.use_rate);
            }
            let mut legacy = Timeline::default();
            legacy.follow(start, Duration::ZERO, Some(100.), Target);
            legacy.follow(start + elapsed, elapsed, Some(100.08), Target);
            assert_eq!(legacy.use_rate, elapsed < MAX_STEP);
        }
    }

    #[test]
    fn conserved_late_target_preserves_phase_and_restarts_the_estimate() {
        use super::super::motion_clock::Mode::Conserved;
        let mut t = Timeline::default();
        let mut now = Instant::now();
        t.follow(now, Duration::ZERO, Some(100.), Conserved);
        for (ms, stamp) in [(17, 100.017), (33, 100.050)] {
            let d = Duration::from_millis(ms);
            now += d;
            t.follow(now, d, Some(stamp), Conserved);
        }
        let phase = t.offset();
        assert_ne!(phase, 0.);
        let late = Duration::from_millis(101);
        now += late;
        let (step, _) = t.follow(now, late, Some(100.140), Conserved);
        let expected = if cfg!(target_os = "ios") { Duration::from_millis(90) } else { MAX_STEP };
        assert_eq!(step, expected);
        assert_eq!(t.offset(), phase);
        let fast = Duration::from_millis(17);
        let (next, _) = t.follow(now + fast, fast, Some(100.157), Conserved);
        assert!(next > fast && next < Duration::from_millis(20));
    }

    #[test]
    fn conserved_keeps_phase_through_repeated_gaps_until_reset() {
        use super::super::motion_clock::Mode::Conserved;
        let mut t = Timeline::default();
        let now = Instant::now();
        let mut stamp = 100.;
        let mut gap = 0i64;
        t.follow(now, Duration::ZERO, Some(stamp), Conserved);
        for _ in 0..128 {
            for ms in [17, 50, 120] {
                let wall = Duration::from_millis(ms);
                stamp += wall.as_secs_f64();
                let (step, _) = t.follow(now, wall, Some(stamp), Conserved);
                gap += wall.min(MAX_STEP).as_nanos() as i64 - step.as_nanos() as i64;
                assert!(gap.abs() <= 16_666_667);
                assert_eq!(gap, (t.offset() * 1e6).round() as i64);
            }
        }
        assert!(gap > 0);
        t.reset();
        assert_eq!(t.offset(), 0.);
    }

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
    fn time_only_callback_uses_a_single_sender_and_no_drawable() {
        let callback = delegate_class()
            .unwrap()
            .instance_method(sel!(displayTick:))
            .unwrap();
        assert_eq!(callback.arguments_count(), 3);
        assert_eq!(callback.return_type().as_str(), "v");
        assert_eq!(callback.argument_type(2).unwrap().as_str(), "@");
        assert!(mailbox(std::ptr::null_mut()).is_none());
    }

    #[cfg(target_os = "macos")]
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
