//! The macOS and iOS application shell: one winit window, one CAMetalLayer,
//! and the event translation in front of [`super::Client`].
//!
//! Every coordinate given to the client is in logical points from the top left
//! of the full window, safe areas included. The client owns the drawable size
//! and every other rendering property of the layer.

// The objc 0.2 macros test a cfg that current compilers do not know.
#![allow(unexpected_cfgs)]

use std::{
    collections::{HashMap, HashSet},
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant},
};

use foreign_types::ForeignType;
use metal::MetalLayer;
use objc::{
    class, msg_send,
    rc::autoreleasepool,
    runtime::{Object, YES},
    sel, sel_impl,
};
use winit::{
    application::ApplicationHandler,
    event::{ElementState, Ime, KeyEvent, MouseButton, MouseScrollDelta, TouchPhase, WindowEvent},
    event_loop::{ActiveEventLoop, ControlFlow, EventLoop},
    keyboard::{KeyCode, ModifiersState, PhysicalKey},
    raw_window_handle::{HasWindowHandle, RawWindowHandle},
    window::{Window, WindowAttributes, WindowId},
};

use super::{pacing, Client};
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
use super::aq;
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
type Acquirer = aq::Queue<metal::MetalDrawable>;

#[link(name = "QuartzCore", kind = "framework")]
extern "C" {}
#[link(name = "Foundation", kind = "framework")]
extern "C" {}

type Id = *mut Object;

/// Keep the two existing Build 158 defaults in the app's own domain.
/// Menu changes update only the preference the player actually touched.
#[cfg(target_os = "ios")]
pub(super) fn control_default(hand: bool, change: Option<bool>) -> bool {
    use objc::runtime::{BOOL, NO};
    let name = if hand {
        c"skyarc.floatingLeftStick"
    } else {
        c"skyarc.largeControls"
    };
    // SAFETY: synchronous Foundation calls on the UI thread. Neither
    // autoreleased object escapes this scope.
    autoreleasepool(|| unsafe {
        let defaults: Id = msg_send![class!(NSUserDefaults), standardUserDefaults];
        let key: Id = msg_send![class!(NSString), stringWithUTF8String: name.as_ptr()];
        if let Some(value) = change {
            let flag: BOOL = if value { YES } else { NO };
            let _: () = msg_send![defaults, setBool: flag forKey: key];
            return value;
        }
        let current: BOOL = msg_send![defaults, boolForKey: key];
        current != NO
    })
}

/// Report one transition onto the dry-thrust stop, matching the old slider.
#[cfg(target_os = "ios")]
pub(super) fn throttle_click() {
    if let Some(generator) = objc::runtime::Class::get("UISelectionFeedbackGenerator") {
        // SAFETY: called from winit pointer delivery on the UIKit main thread.
        // +new returns an owned generator. Release immediately after use.
        unsafe {
            let g: Id = msg_send![generator, new];
            if !g.is_null() {
                let _: () = msg_send![g, selectionChanged];
                let _: () = msg_send![g, release];
            }
        }
    }
}

const FRAME: Duration = Duration::from_nanos(16_666_667);

const DOWN: u8 = 0;
const MOVE: u8 = 1;
const END: u8 = 2;
const CANCEL: u8 = 3;

const LEFT: u64 = 1;
const RIGHT: u64 = 2;

/// Trackpad points that count as one wheel notch.
const NOTCH: f32 = 16.;

static TEXT_INPUT: AtomicBool = AtomicBool::new(false);

/// Call with true while a text field is being edited. It enables the input
/// method on macOS and raises the keyboard on iOS. It stays off otherwise,
/// because an active input method swallows flight keys such as W and A.
#[allow(dead_code)]
pub(super) fn text_input(on: bool) {
    TEXT_INPUT.store(on, Ordering::Relaxed);
}

#[cfg(skyarc_autolink)]
fn hand_launch(args: &[String]) -> bool {
    // Only ordinary game flags are eligible. Never reinterpret an unknown or
    // partially specified diagnostic as hand flight just because it has no Trial.
    let mut it = args.iter().skip(1).map(String::as_str);
    while let Some(arg) = it.next() {
        if args.iter().skip(1).filter(|a| a.as_str() == arg).count() != 1 {
            return false;
        }
        match arg {
            "--quality" if matches!(it.next(), Some("0" | "1" | "2")) => {}
            "--period" if matches!(it.next(), Some("0" | "1" | "2" | "3")) => {}
            "--fly" | "--scene-display-link" | "--map" | "--cold" | "--rt-off"
            | "--arc49" | "--drone" => {}
            _ => return false,
        }
    }
    true
}

#[cfg(skyarc_autolink)]
fn autolink_launch(args: &[String]) -> bool {
    // SAFETY: main-thread Foundation calls. No object leaves this pool.
    let unlocked = autoreleasepool(|| unsafe {
        let bundle: Id = msg_send![class!(NSBundle), mainBundle];
        let name = c"CADisableMinimumFrameDurationOnPhone";
        let key: Id = msg_send![class!(NSString), stringWithUTF8String: name.as_ptr()];
        let value: Id = msg_send![bundle, objectForInfoDictionaryKey: key];
        if value.is_null() { return false; }
        let numeric: objc::runtime::BOOL = msg_send![value, isKindOfClass: class!(NSNumber)];
        if numeric != YES { return false; }
        let enabled: objc::runtime::BOOL = msg_send![value, boolValue];
        enabled == YES
    });
    let allowed = hand_launch(args) || matches!(super::reflight::capture(args), Ok(Some(_)));
    let on = unlocked && allowed && env!("SKYARC_A1_PACING") == "autolink";
    eprintln!(concat!("SkyArc A1 AutoLink build=", env!("SKYARC_APPLE_BUILD"),
                      " key={} mode={} schema=flight-v2"),
              u8::from(unlocked), if on { "auto" } else { "native" });
    on
}

#[cfg(skyarc_autolink)]
fn dusk_launch(base: bool, value: Option<&std::ffi::OsStr>) -> bool {
    let Some(value) = value else { return false };
    let request = match value.to_str() {
        Some("1") => "1",
        Some("0") => "0",
        _ => "invalid",
    };
    let enabled = base && request == "1";
    eprintln!(concat!("SkyArc DuskLink build=", env!("SKYARC_APPLE_BUILD"),
                      " requested={} enabled={}"), request, u8::from(enabled));
    enabled
}

#[cfg(skyarc_autolink)]
fn flight_eligible(c: &Client, dusk: bool) -> bool {
    c.can_link() && c.trial.is_none() && (c.reflight.is_none() || c.cadence.capturing_reflight())
        && c.options.input_source == 0 && c.cadence.link_open()
        && c.ui.quality == 1 && c.ui.view == 0
        && (c.ui.period == 0 || (dusk && c.ui.period == 1 && !c.ui.clean && !c.ui.replay
            && c.cadence.dusk_source(c.reflight.is_some())))
        && c.orbit == glam::Vec2::ZERO && c.ui.flyout == 0
        && !c.ui.arc49 && !c.ui.drone && !c.ui.finished
        && c.preview.is_none() && c.rt && c.gpu.autolink_ready()
        && super::t2::configured() && super::t2::mode() == super::t2::Mode::T2
        && c.session.as_ref().is_some_and(|s| {
            s.demo == 0 && s.live && !s.finished() && !s.is_arc49() && !s.is_quad() && s.weather == 0
        })
}

// Reject a mixed or malformed arm before any diagnostic can initialize.
// A lab package without the dedicated plist key remains a valid control.
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
fn slot_preflight(args: &[String]) -> bool {
    // SAFETY: Foundation objects are borrowed only inside this autorelease
    // pool. No application, window, renderer, or run loop is needed.
    let unlocked = autoreleasepool(|| unsafe {
        let bundle: Id = msg_send![class!(NSBundle), mainBundle];
        let name = c"CADisableMinimumFrameDurationOnPhone";
        let key: Id = msg_send![class!(NSString), stringWithUTF8String: name.as_ptr()];
        let value: Id = msg_send![bundle, objectForInfoDictionaryKey: key];
        if value.is_null() { return false; }
        let enabled: objc::runtime::BOOL = msg_send![value, boolValue];
        enabled == YES
    });
    if !args.iter().any(|a| matches!(a.as_str(), "--j-live" | "--j-slot" | "--duo")) {
        if unlocked { eprintln!("SkyArc j-slot plist=true arm=Off unscripted"); }
        return true;
    }
    let arm = if unlocked {
        super::slot305::Arm::dedicated(args)
    } else {
        super::slot305::Arm::parse(args)
    };
    let Some(arm) = arm else {
        eprintln!("SkyArc j-live SKIP invalid or incompatible --j-slot plist={unlocked}");
        return false;
    };
    eprintln!("SkyArc j-slot plist={unlocked} arm={arm:?}");
    if !unlocked && arm != super::slot305::Arm::Off {
        eprintln!("SkyArc j-live SKIP --j-slot needs SKYARC_SLOT_LAB=1");
        return false;
    }
    // A dedicated package with the slot arm omitted is still a slot control.
    if !unlocked { let _ = super::j_al7::PLAIN_LAB.set(()); }
    true
}

/// A valid iOS launch stays inside the event loop.
pub(super) fn run() {
    if super::reflight::capture(&std::env::args().collect::<Vec<_>>()).is_err() {
        eprintln!("SkyArc reflight SKIP invalid capture");
        return;
    }
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    if !slot_preflight(&std::env::args().collect::<Vec<_>>()) {
        return;
    }
    let checked = match super::CheckedLaunch::prepare(&std::env::args().collect::<Vec<_>>()) {
        Ok(v) => v,
        Err(why) => {
            eprintln!("SkyArc diagnostic SKIP invalid launch: {why}");
            return;
        }
    };
    #[cfg(target_os = "ios")]
    {
        use objc::{declare::ClassDecl, runtime::Protocol};
        let mut scene = ClassDecl::new("SkyArcSceneDelegate", class!(NSObject)).unwrap();
        scene.add_protocol(Protocol::get("UIWindowSceneDelegate").unwrap());
        scene.register();
    }
    let events = EventLoop::new().expect("event loop");
    let mut host = Host::default();
    host.checked = Some(checked);
    if cfg!(any(feature = "a1-flight", feature = "moire-dev"))
        || std::env::args_os().any(|arg| arg == "--metal-display-link")
    {
        host.display = Some(pacing::Driver::new(events.create_proxy()));
        #[cfg(skyarc_autolink)]
        {
            host.autolink = autolink_launch(&std::env::args().collect::<Vec<_>>());
            host.dusk_autolink = dusk_launch(
                host.autolink, std::env::var_os("SKYARC_DUSK_AUTOLINK").as_deref(),
            );
        }
    }
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    if host.display.is_some() && !matches!(aq::policy(&std::env::args().collect::<Vec<_>>()), Ok(None)) {
        host.aq_wake = Some(events.create_proxy());
    }
    events.run_app(&mut host).expect("event loop");
}

#[repr(C)]
#[derive(Clone, Copy, Default, PartialEq, Debug)]
struct Rect {
    x: f64,
    y: f64,
    w: f64,
    h: f64,
}

/// The window, its native view and the Metal layer that fills it.
struct Stage {
    window: Window,
    // Owned by `window`, which outlives every use here.
    view: Id,
    layer: MetalLayer,
    placed: (Rect, f64),
    #[cfg(target_os = "ios")]
    region_check: Instant,
}

impl Stage {
    fn open(el: &ActiveEventLoop) -> Self {
        let window = el.create_window(attributes()).expect("window");
        let view = match window.window_handle().expect("window handle").as_raw() {
            #[cfg(target_os = "macos")]
            RawWindowHandle::AppKit(h) => h.ns_view.as_ptr() as Id,
            #[cfg(target_os = "ios")]
            RawWindowHandle::UiKit(h) => h.ui_view.as_ptr() as Id,
            other => panic!("unexpected window handle {other:?}"),
        };
        let layer = MetalLayer::new();
        layer.set_opaque(true);
        // SAFETY: winit creates the view on this, the main thread, and it lives
        // as long as `window`. The parent layer retains the sublayer.
        unsafe {
            #[cfg(target_os = "macos")]
            let _: () = msg_send![view, setWantsLayer: YES];
            let parent: Id = msg_send![view, layer];
            assert!(!parent.is_null(), "view has no layer");
            let _: () = msg_send![parent, addSublayer: layer.as_ptr() as Id];
        }
        let mut stage = Self {
            window,
            view,
            layer,
            placed: Default::default(),
            #[cfg(target_os = "ios")]
            region_check: Instant::now(),
        };
        stage.fit();
        stage
    }

    /// Keep the layer on the view. Returns logical width, height and scale.
    fn fit(&mut self) -> (f32, f32, f32) {
        #[cfg(target_os = "ios")]
        self.join_scene();
        let scale = self.window.scale_factor();
        // SAFETY: main thread, live view. `Rect` has the layout of CGRect.
        let bounds: Rect = unsafe { msg_send![self.view, bounds] };
        if self.placed != (bounds, scale) {
            self.placed = (bounds, scale);
            // Without this, Core Animation eases the layer into each new size.
            unsafe {
                let _: () = msg_send![class!(CATransaction), begin];
                let _: () = msg_send![class!(CATransaction), setDisableActions: YES];
                let _: () = msg_send![self.layer.as_ptr() as Id, setFrame: bounds];
                self.layer.set_contents_scale(scale);
                let _: () = msg_send![class!(CATransaction), commit];
            }
        }
        (bounds.w as f32, bounds.h as f32, scale as f32)
    }

    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    fn aq_layout_current(&self) -> bool {
        // Read-only. A fold can update scene space before UIView.bounds catches up.
        unsafe {
            let window: Id = msg_send![self.view, window];
            if window.is_null() { return false; }
            let scene: Id = msg_send![window, windowScene];
            if scene.is_null() { return false; }
            let space: Id = msg_send![scene, coordinateSpace];
            if space.is_null() { return false; }
            let view: Rect = msg_send![self.view, bounds];
            let have: Rect = msg_send![window, frame];
            let want: Rect = msg_send![space, bounds];
            aq_layout(self.placed, view, self.window.scale_factor(), have, want)
        }
    }

    /// The view owns all returned UIKit objects. Convert them immediately
    /// to plain coordinates before dispatching to the Rust HUD painter.
    #[cfg(target_os = "ios")]
    fn flight_regions(&self) -> super::FlightRegions {
        // SAFETY: queried on the UI thread, in the frame's autorelease pool.
        // On the 64-bit SDK, UIEdgeInsets is four CGFloats in T,L,B,R order.
        #[repr(C)]
        struct Insets {
            top: f64,
            left: f64,
            bottom: f64,
            right: f64,
        }
        unsafe {
            let safe: Insets = msg_send![self.view, safeAreaInsets];
            let mut out = super::FlightRegions {
                top: safe.top as f32,
                bottom: safe.bottom as f32,
                left: safe.left as f32,
                right: safe.right as f32,
                ..Default::default()
            };
            // iOS 27.1+. Older systems still expose standard safe areas.
            let Some(kinds) = objc::runtime::Class::get("UIViewReservedRegionKind") else {
                return out;
            };
            let available: objc::runtime::BOOL =
                msg_send![self.view, respondsToSelector: sel!(reservedRegionsOfKind:)];
            if available != YES {
                return out;
            }
            let cover: Id = msg_send![kinds, occlusionRegionKind];
            let fold: Id = msg_send![kinds, divisionRegionKind];
            for kind in [cover, fold] {
                if kind.is_null() {
                    continue;
                }
                let regions: Id = msg_send![self.view, reservedRegionsOfKind: kind];
                let count: usize = msg_send![regions, count];
                for i in 0..count {
                    let region: Id = msg_send![regions, objectAtIndex: i];
                    let r: Rect = msg_send![region, frame];
                    let bounds = [r.x as f32, r.y as f32, r.w as f32, r.h as f32];
                    if !bounds.iter().all(|x| x.is_finite()) || r.w < 0. || r.h < 0. {
                        continue;
                    }
                    if kind == fold {
                        out.divider = Some(bounds);
                        break;
                    }
                    out.occlusions.push(bounds);
                }
            }
            out
        }
    }

    /// winit 0.30 creates a window without a scene, which UIKit leaves off
    /// screen when the bundle declares a scene manifest. Attach it, again if
    /// the system has replaced the scene, and follow the scene's size.
    #[cfg(target_os = "ios")]
    fn join_scene(&self) {
        // SAFETY: UIKit calls on the main thread, with null checks where nil
        // is a normal answer.
        unsafe {
            let window: Id = msg_send![self.view, window];
            if window.is_null() {
                return;
            }
            let mut scene: Id = msg_send![window, windowScene];
            let joined = !scene.is_null();
            if !joined {
                scene = front_scene();
                if scene.is_null() {
                    return;
                }
                let _: () = msg_send![window, setWindowScene: scene];
            }
            let space: Id = msg_send![scene, coordinateSpace];
            let want: Rect = msg_send![space, bounds];
            let have: Rect = msg_send![window, frame];
            if want != have && want.w > 0. && want.h > 0. {
                let _: () = msg_send![window, setFrame: want];
                let _: () = msg_send![window, layoutIfNeeded];
            }
            if !joined {
                let _: () = msg_send![window, makeKeyAndVisible];
            }
        }
    }
}

/// The foreground window scene, or any connected one.
#[cfg(target_os = "ios")]
unsafe fn front_scene() -> Id {
    unsafe {
        use objc::runtime::{BOOL, NO};
        let app: Id = msg_send![class!(UIApplication), sharedApplication];
        let scenes: Id = msg_send![app, connectedScenes];
        let scenes: Id = msg_send![scenes, allObjects];
        let count: usize = msg_send![scenes, count];
        let mut found: Id = std::ptr::null_mut();
        for i in 0..count {
            let scene: Id = msg_send![scenes, objectAtIndex: i];
            let fits: BOOL = msg_send![scene, isKindOfClass: class!(UIWindowScene)];
            if fits == NO {
                continue;
            }
            // UISceneActivationStateForegroundActive
            let state: isize = msg_send![scene, activationState];
            if state == 0 {
                return scene;
            }
            if found.is_null() {
                found = scene;
            }
        }
        found
    }
}

#[cfg(target_os = "macos")]
fn attributes() -> WindowAttributes {
    use winit::dpi::LogicalSize;
    if std::env::args().any(|x|x=="--duo") && std::env::args().any(|x|x=="--experiment218") {
        return Window::default_attributes()
            .with_title("SkyArc 218 · Metal check")
            .with_resizable(false)
            .with_inner_size(winit::dpi::PhysicalSize::new(2853u32,2007u32));
    }
    Window::default_attributes()
        .with_title(if cfg!(feature = "moire-dev") { "SkyArc Dev" } else { "SkyArc Apple" })
        .with_inner_size(LogicalSize::new(1280., 800.))
        .with_min_inner_size(LogicalSize::new(720., 420.))
}

#[cfg(target_os = "ios")]
fn attributes() -> WindowAttributes {
    use winit::platform::ios::{ScreenEdge, ValidOrientations, WindowAttributesExtIOS};
    // Edge deferral keeps a thumb on the controls from opening a system panel.
    // UIKit ignores it if the home indicator is also set to hide.
    Window::default_attributes()
        .with_title("SkyArc Apple")
        .with_valid_orientations(ValidOrientations::Landscape)
        .with_prefers_status_bar_hidden(true)
        .with_preferred_screen_edges_deferring_system_gestures(ScreenEdge::ALL)
}

/// Holds off display sleep, and on macOS App Nap, while frames are drawn.
#[derive(Default)]
struct Awake {
    on: bool,
    #[cfg(target_os = "macos")]
    token: Option<objc::rc::StrongPtr>,
}

impl Awake {
    fn set(&mut self, on: bool) {
        if self.on == on {
            return;
        }
        self.on = on;
        #[cfg(target_os = "ios")]
        unsafe {
            let app: Id = msg_send![class!(UIApplication), sharedApplication];
            let _: () =
                msg_send![app, setIdleTimerDisabled: if on { YES } else { objc::runtime::NO }];
        }
        #[cfg(target_os = "macos")]
        unsafe {
            // UserInitiated | IdleDisplaySleepDisabled | LatencyCritical
            const OPTIONS: u64 = 0x00FF_FFFF | 1 << 40 | 0xFF_0000_0000;
            let info: Id = msg_send![class!(NSProcessInfo), processInfo];
            if on {
                let why: Id = msg_send![class!(NSString),
                    stringWithUTF8String: b"SkyArc rendering\0".as_ptr()];
                let token: Id = msg_send![info, beginActivityWithOptions: OPTIONS reason: why];
                self.token = Some(objc::rc::StrongPtr::retain(token));
            } else if let Some(token) = self.token.take() {
                let _: () = msg_send![info, endActivity: *token];
            }
        }
    }
}

impl Drop for Awake {
    fn drop(&mut self) {
        self.set(false);
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Frame {
    Submitted,
    Skipped,
    WrongSize,
}

impl Frame {
    fn timer_start(self, now: Instant) -> Instant {
        if self == Self::Submitted {
            now + FRAME
        } else {
            now
        }
    }
}

fn drawable_fits(view: [f32; 2], output: [u32; 2], texture: [u64; 2]) -> bool {
    view.into_iter().all(|n| n.is_finite() && n >= 1.) && output.map(u64::from) == texture
}

#[test]
fn reject_old_dpi_or_rotation_even_if_logical_width_is_unchanged() {
    let view = [800., 400.];
    assert!(drawable_fits(view, [1600, 800], [1600, 800]));
    assert!(!drawable_fits(view, [1600, 800], [800, 400]));
    assert!(!drawable_fits(view, [1600, 800], [800, 1600]));
    assert!(!drawable_fits([800., 0.], [800, 1], [800, 1]));
}

#[test]
fn handing_back_to_timer_waits_only_for_a_submitted_frame() {
    let now = Instant::now();
    assert_eq!(Frame::Submitted.timer_start(now), now + FRAME);
    assert_eq!(Frame::Skipped.timer_start(now), now);
    assert_eq!(Frame::WrongSize.timer_start(now), now);
}

#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
fn aq_layout(placed: (Rect, f64), view: Rect, scale: f64, window: Rect, scene: Rect) -> bool {
    placed == (view, scale) && window == scene && scene.w == view.w && scene.h == view.h
}

struct Host {
    // Stop consuming drawables before dropping the scene or the window.
    display: Option<pacing::Driver>,
    #[cfg(skyarc_autolink)]
    autolink: bool,
    #[cfg(skyarc_autolink)]
    dusk_autolink: bool,
    #[cfg(skyarc_autolink)]
    flight_epoch: (u64, u64),
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    aq_wake: Option<winit::event_loop::EventLoopProxy<()>>,
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    aq: Option<Acquirer>,
    // Fields drop in order: the client lets go of the layer before the window.
    checked: Option<super::CheckedLaunch>,
    client: Option<Client>,
    stage: Option<Stage>,
    awake: Awake,
    running: bool,
    hidden: bool,
    focused: bool,
    active: bool,
    next: Instant,
    cursor: (f32, f32),
    pointers: HashMap<u64, (f32, f32)>,
    keys: HashSet<KeyCode>,
    mods: ModifiersState,
    typing: bool,
}

impl Default for Host {
    fn default() -> Self {
        Self {
            display: None,
            #[cfg(skyarc_autolink)]
            autolink: false,
            #[cfg(skyarc_autolink)]
            dusk_autolink: false,
            #[cfg(skyarc_autolink)]
            flight_epoch: (0, 0),
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq_wake: None,
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            aq: None,
            checked: None,
            client: None,
            stage: None,
            awake: Default::default(),
            running: false,
            hidden: false,
            focused: true,
            active: false,
            next: Instant::now(),
            cursor: (0., 0.),
            pointers: Default::default(),
            keys: Default::default(),
            mods: Default::default(),
            typing: false,
        }
    }
}

impl Host {
    fn reset_timer(&mut self, next: Instant) {
        self.next = next;
        if let Some(client) = &mut self.client {
            client.timeline.reset();
            client.cadence.split(!self.active);
        }
    }

    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    fn abort_aq(&mut self, now: Instant, why: &'static str) -> Option<Instant> {
        if let Some(q) = &mut self.aq { q.fail(why); }
        if let Some(run) = self.client.as_mut().and_then(|c| c.live305.as_mut()) {
            run.interrupt();
        }
        self.stop_display(now);
        None
    }

    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    fn reclaim_aq(&mut self) {
        if self.client.as_ref().is_none_or(|c| c.live305.is_none())
            && self.aq.as_mut().is_some_and(|q| !q.cancel())
        {
            self.aq = None;
        }
    }

    fn stop_display(&mut self, next: Instant) {
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        if let Some(q) = &mut self.aq { q.cancel(); }
        if let Some(driver) = &mut self.display {
            let active = driver.active();
            driver.stop();
            if active {
                self.reset_timer(next);
            }
        }
    }

    fn resizing(&mut self, now: Instant) {
        self.stop_display(now);
        if let Some(driver) = &mut self.display {
            driver.resized(now);
        }
    }

    #[cfg(skyarc_autolink)]
    fn select_flight(&mut self, now: Instant) -> Option<()> {
        use super::slot305::Arm;
        let c = self.client.as_ref()?;
        let arm = if self.autolink && flight_eligible(c, self.dusk_autolink) {
            Arm::AutoLink
        } else {
            Arm::Off
        };
        // Both periods can select AutoLink. Retire pending tickets on a crossing
        // just as on a new flight. Driver::flight_debt survives a link restart.
        let id = (c.cadence.flight_id, if self.dusk_autolink { c.cadence.dusk_epoch } else { 0 });
        let next = self.flight_epoch != id;
        self.flight_epoch = id;
        let driver = self.display.as_ref()?;
        if driver.slot_arm != arm || (next && arm == Arm::AutoLink) {
            // A cold launch can install the normal 60 Hz link before the
            // first actual T2 surface. Keep its timeline and all counters.
            // Already queued tickets retain their original inactive arm.
            let attach = !next && driver.active() && driver.slot_arm == Arm::Off;
            if !attach && driver.active() {
                self.stop_display(now);
            }
            self.client.as_mut()?.cadence.slot_feedback = None;
            let driver = self.display.as_mut()?;
            driver.slot_arm = arm;
            if attach { driver.attach_flight(); }
        }
        Some(())
    }

    fn display_deadline(&mut self, now: Instant) -> Option<Instant> {
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        {
            self.reclaim_aq();
            if let Some(q) = &mut self.aq {
                // Never reinstall a link between resume and the interrupted run's terminal row.
                if q.failed { return self.abort_aq(now, "retiring"); }
                let c = self.client.as_ref()?;
                if c.live305.is_none() || !self.active {
                    self.stop_display(now);
                    return None;
                }
                if c.can_link() {
                    if c.ui.quality != 1 || c.ui.view != 0 || !c.rt || c.ui.drone || c.ui.arc49
                        || c.options.camera != 0 || c.trial.is_some() || !c.gpu.aq_bootstrap()
                    {
                        return self.abort_aq(now, "changed-input-or-gpu");
                    }
                    // Keep the normal launch timer during resize settle and while
                    // the first successful T2 surface has yet to be submitted.
                    if !q.started && (c.redraw || !c.gpu.aq_ready()) && (now < self.next || q.may_retry_startup()) {
                        return None;
                    }
                    if !c.gpu.aq_ready() { return self.abort_aq(now, "missing-surface"); }
                    if self.display.as_ref().is_some_and(|d| d.aq_settling(now)) {
                        if q.started { return self.abort_aq(now, "resize-after-start"); }
                        if !q.settling_reported {
                            eprintln!("SkyArc AQ resize settle on startup timer");
                            q.settling_reported = true;
                        }
                        return None;
                    }
                } else if q.started {
                    return self.abort_aq(now, "flight-ended");
                }
            }
        }
        if !self.active || !self.client.as_ref().is_some_and(Client::can_link) {
            self.stop_display(now);
            return None;
        }
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        {
            // The pilot owns the arm. A terminal row, focus loss or a new
            // ordinary flight cannot inherit the previous link preference.
            let c = self.client.as_mut()?;
            let mut arm = c.live305.as_ref().map_or(super::slot305::Arm::Off, |r| r.slot);
            if arm != super::slot305::Arm::Off &&
                (!c.gpu.aq_bootstrap() || !super::t2::configured() || super::t2::mode() != super::t2::Mode::T2)
            {
                if let Some(r) = &mut c.live305 { r.interrupt(); }
                arm = super::slot305::Arm::Off;
            }
            if self.display.as_ref()?.slot_arm != arm {
                self.stop_display(now);
                self.display.as_mut()?.slot_arm = arm;
            }
        }
        #[cfg(skyarc_autolink)]
        self.select_flight(now)?;
        let driver = self.display.as_mut()?;
        let was_active = driver.active();
        let stage = self.stage.as_ref()?;
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        { driver.observing = self.aq.as_ref().is_some_and(Acquirer::outstanding); }
        let Some((watchdog, update)) = driver.poll(
            &stage.layer, stage.view, now,
            #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            &self.client.as_ref()?.timeline,
        ) else {
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if self.aq.is_some() {
                if was_active { self.reset_timer(now); }
                return self.abort_aq(now, "display-link-lost");
            }
            // A timeout invalidated an active link. Re-enter the timer once,
            // preserving its deadlines on unrelated input or window events.
            if was_active {
                self.reset_timer(now);
            }
            return None;
        };
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let update = if let Some(q) = &mut self.aq {
            let c = self.client.as_ref()?;
            let ready = q.poll(now, update, c.cadence.segment, &c.timeline, c.last);
            if q.failed { return self.abort_aq(now, "request-failed"); }
            if ready.is_some() && !stage.aq_layout_current() {
                return self.abort_aq(now, "layout-before-update");
            }
            ready.map(|(mut first, draw)| { first.drawable = Some(draw); first })
        } else { update };
        if let Some(frame) = update {
            let outcome = self.frame(Some(&frame));
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if outcome == Frame::Skipped && frame.aq.as_ref().is_some_and(|d|
                self.client.as_ref().is_none_or(|c| c.cadence.segment != d.epoch && c.live305.is_some())) {
                return self.abort_aq(now, "generation-before-step");
            }
            if outcome == Frame::WrongSize {
                #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
                if self.aq.is_some() { self.abort_aq(now, "wrong-size"); }
                drop(frame);
                // The timer path will configure the layer for the new size.
                self.resizing(now);
                return None;
            }
            let cpu_end=self.client.as_mut().and_then(|c| c.cadence.submission_end.take());
            self.display
                .as_mut()?
                .finished(&frame, outcome == Frame::Submitted, cpu_end);
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if frame.slot.arm.adaptive() && outcome == Frame::Submitted {
                let feedback = self.client.as_mut()?.cadence.slot_feedback.take();
                self.display.as_mut()?.adapt(&frame, feedback);
            }
            #[cfg(skyarc_autolink)]
            if frame.slot.arm.adaptive() {
                let c = self.client.as_mut()?;
                // The feedback epoch handles all non-flight boundaries.
                // Recheck the asynchronous writer after tick as well.
                let open = c.cadence.link_open();
                let feedback = c.cadence.slot_feedback.take().filter(|_| open);
                self.display.as_mut()?.adapt(&frame, feedback, outcome == Frame::Submitted);
                if !open {
                    eprintln!("SkyArc A1 AutoLink inactive reason=recorder");
                    drop(frame);
                    self.stop_display(outcome.timer_start(now));
                    return None;
                }
            }
            // Pause, trial completion or a crash can end flight inside tick.
            if !self.client.as_ref().is_some_and(Client::can_link) {
                drop(frame);
                self.stop_display(outcome.timer_start(now));
                #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
                self.reclaim_aq();
                return None;
            }
        }
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let watchdog = self.aq.as_ref().and_then(Acquirer::deadline)
            .map_or(watchdog, |deadline| watchdog.min(deadline));
        Some(watchdog)
    }

    fn drawing(&self) -> bool {
        self.client.is_some() && self.running && !self.hidden
    }

    /// Apply a lifecycle change. A visible macOS window without focus is
    /// inactive, so the client can pause, but it still draws.
    fn lifecycle(&mut self) {
        let drawing = self.drawing();
        if drawing && !self.awake.on {
            self.next = Instant::now();
        }
        self.awake.set(drawing);
        let active = drawing && self.focused;
        if active == self.active {
            return;
        }
        self.active = active;
        if !active {
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if let Some(q) = &mut self.aq { q.fail("inactive"); }
            self.stop_display(Instant::now());
            self.release();
        }
        if let Some(c) = &mut self.client {
            c.active(active);
        }
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        if !active {
            if let Some(q) = &mut self.aq { q.quiesce(); }
        }
    }

    /// The matching up events never arrive once input goes elsewhere.
    fn release(&mut self) {
        self.mods = Default::default();
        let Some(c) = &mut self.client else { return };
        for (id, (x, y)) in self.pointers.drain() {
            c.pointer(id, CANCEL, x, y);
        }
        release_keys(c, &mut self.keys);
    }

    fn frame(&mut self, update: Option<&pacing::Update>) -> Frame {
        if !self.drawing() {
            return Frame::Skipped;
        }
        let (Some(c), Some(stage)) = (&mut self.client, &mut self.stage) else {
            return Frame::Skipped;
        };
        c.cadence.submission_end=None;
        #[cfg(any(skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        { c.cadence.slot_feedback = None; }
        c.cadence.host = pacing::seconds();
        c.cadence.safe = 0;
        let (w, h, scale) = stage.fit();
        // Layout or DPI may have changed between callback and dispatch.
        // Reject before touching flight, trial, input or HUD state.
        if let Some(drawable) = update.and_then(|u| u.drawable.as_ref()) {
            let texture = drawable.texture();
            let expected = c.output_size(w, h, scale);
            if !drawable_fits([w, h], expected, [texture.width(), texture.height()]) {
                if c.session.is_some() && c.active && !c.ui.paused && c.gpu.ready(){
                    let f=c.cadence.begin(update,c.gpu.pending_frames(),c.last.elapsed(),0);
                    if let Some(frame) = f {
                        c.cadence.reject_layout(frame, c.options.input_source, c.gpu.submission_errors());
                    }
                    c.cadence.boundary();
                }
                return Frame::WrongSize;
            }
        }
        if w >= 1. && h >= 1. {
            #[cfg(target_os = "ios")]
            if c.ui.mode == 2
                && c.trial.is_none()
                && (c.ui.regions.is_none()
                    || c.size.x != w
                    || c.size.y != h
                    || Instant::now() >= stage.region_check)
            {
                stage.region_check = Instant::now() + Duration::from_millis(250);
                c.cadence.safe = 1;
                let next = stage.flight_regions();
                if c.ui.regions.as_ref() != Some(&next) {
                    c.cadence.safe = 2;
                    c.release_controls();
                    c.hits.clear();
                    #[cfg(target_abi = "sim")]
                    eprintln!("SkyArc simulator flight safe area {next:?}");
                    c.ui.regions = Some(next);
                    c.dirty = true;
                }
            }
            if c.tick(w, h, scale, update) {
                return Frame::Submitted;
            }
        }
        Frame::Skipped
    }

    fn pointer(&mut self, id: u64, phase: u8, x: f32, y: f32) {
        let known = match phase {
            DOWN => self.pointers.insert(id, (x, y)).is_none(),
            MOVE => self.pointers.get_mut(&id).map(|p| *p = (x, y)).is_some(),
            // Already cancelled by a lifecycle change, or never started.
            _ => self.pointers.remove(&id).is_some(),
        };
        if known {
            if let Some(c) = &mut self.client {
                c.pointer(id, phase, x, y);
            }
        }
    }

    fn key(&mut self, e: KeyEvent) {
        let Some(c) = &mut self.client else { return };
        let pressed = e.state == ElementState::Pressed;
        match e.physical_key {
            PhysicalKey::Code(code) => {
                let name = format!("{code:?}");
                if !pressed {
                    if self.keys.remove(&code) {
                        c.key(&name, false);
                    }
                } else if self.keys.insert(code) || (e.repeat && self.typing) {
                    // Held keys repeat only in a text field, as for Backspace.
                    c.key(&name, true);
                }
            }
            // The iOS keyboard sends Return as text with no key code.
            PhysicalKey::Unidentified(_) if e.text.as_deref() == Some("\n") => {
                c.key("Enter", true);
                c.key("Enter", false);
            }
            _ => {}
        }
        if pressed && !self.mods.super_key() && !self.mods.control_key() {
            if let Some(text) = &e.text {
                typed(c, text);
            }
        }
    }

    fn sync_text_input(&mut self) {
        let want = self.active && TEXT_INPUT.load(Ordering::Relaxed);
        if want == self.typing {
            return;
        }
        self.typing = want;
        let (Some(c), Some(stage)) = (&mut self.client, &self.stage) else {
            return;
        };
        // An input method hides key releases while it composes.
        release_keys(c, &mut self.keys);
        stage.window.set_ime_allowed(want);
    }
}

fn release_keys(c: &mut Client, keys: &mut HashSet<KeyCode>) {
    for code in keys.drain() {
        c.key(&format!("{code:?}"), false);
    }
}

/// Pass on printable text. AppKit reports arrows and function keys as
/// characters in U+F700..U+F8FF.
fn typed(c: &mut Client, text: &str) {
    let text: String = text
        .chars()
        .filter(|c| !c.is_control() && !('\u{f700}'..='\u{f8ff}').contains(c))
        .collect();
    if !text.is_empty() {
        c.text(&text);
    }
}

impl ApplicationHandler for Host {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        autoreleasepool(|| {
            if self.stage.is_none() {
                let mut stage = Stage::open(el);
                let (_, _, scale) = stage.fit();
                self.client = Some(Client::open(stage.layer.clone(), scale,
                    self.checked.take().expect("first stage owns the checked launch"),
                ));
                #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
                if let (Some(wake), Some(run)) = (
                    self.aq_wake.take(),
                    self.client.as_mut().and_then(|c| c.live305.as_mut()),
                ) {
                    match aq::policy(&std::env::args().collect::<Vec<_>>()) {
                        Ok(Some(policy)) => {
                            let layer = aq::WorkerLayer(Some(stage.layer.clone()));
                            match Acquirer::start(policy, move || layer.next(), pacing::seconds,
                                                  move || wake.send_event(()).is_ok()) {
                                Ok(q) => {
                                    eprintln!("SkyArc AQ single drawable {policy:?}");
                                    self.aq = Some(q);
                                }
                                Err(e) => {
                                    eprintln!("SkyArc AQ worker failed {e}");
                                    run.interrupt();
                                }
                            }
                        }
                        Err(why) => {
                            eprintln!("SkyArc AQ invalid arguments {why}");
                            run.interrupt();
                        }
                        Ok(None) => {}
                    }
                }
                self.stage = Some(stage);
            }
            self.running = true;
            self.lifecycle();
        })
    }

    /// On iOS this precedes the background, where Metal work is refused.
    fn suspended(&mut self, _: &ActiveEventLoop) {
        autoreleasepool(|| {
            self.running = false;
            self.lifecycle();
        })
    }

    fn window_event(&mut self, el: &ActiveEventLoop, _: WindowId, e: WindowEvent) {
        autoreleasepool(|| match e {
            WindowEvent::CloseRequested => el.exit(),
            WindowEvent::RedrawRequested => {
                // The iOS view draws from `about_to_wait`. See there.
                if cfg!(target_os = "macos")
                    && !self.display.as_ref().is_some_and(pacing::Driver::active)
                {
                    self.frame(None);
                }
            }
            WindowEvent::Resized(_) | WindowEvent::ScaleFactorChanged { .. } => {
                let now = Instant::now();
                #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
                if self.aq.as_ref().is_some_and(|q| q.started || q.outstanding()) {
                    if matches!(e, WindowEvent::Resized(_))
                        && self.stage.as_ref().is_some_and(Stage::aq_layout_current) {
                        return;
                    }
                    self.abort_aq(now, "scene-resized");
                    self.resizing(now);
                    if let Some(c) = &mut self.client { c.resized(0., 0.); }
                    self.next = now;
                    return;
                }
                if let Some(stage) = &mut self.stage {
                    let previous = stage.placed;
                    let (w, h, _) = stage.fit();
                    if previous != stage.placed || matches!(e, WindowEvent::ScaleFactorChanged { .. })
                    {
                        self.resizing(now);
                    }
                    // Events of this batch may still follow before the next
                    // frame. They must not reach buttons of the old layout.
                    if let Some(c) = &mut self.client {
                        c.resized(w, h);
                    }
                }
                self.next = now;
            }
            WindowEvent::Occluded(hidden) => {
                #[cfg(all(skyarc_t2, target_os = "macos"))]
                if self.hidden != hidden && !self.focused {
                    // No active transition is emitted while unfocused.
                    if let Some(c) = &mut self.client {
                        c.gpu.reset_history();
                    }
                }
                self.hidden = hidden;
                self.lifecycle();
            }
            WindowEvent::Focused(on) if cfg!(target_os = "macos") => {
                self.focused = on;
                self.lifecycle();
            }
            WindowEvent::Touch(t) => {
                let Some(stage) = &self.stage else { return };
                let p = t.location.to_logical::<f32>(stage.window.scale_factor());
                let phase = match t.phase {
                    TouchPhase::Started => DOWN,
                    TouchPhase::Moved => MOVE,
                    TouchPhase::Ended => END,
                    TouchPhase::Cancelled => CANCEL,
                };
                self.pointer(t.id, phase, p.x, p.y);
            }
            WindowEvent::CursorMoved { position, .. } => {
                let Some(stage) = &self.stage else { return };
                let p = position.to_logical::<f32>(stage.window.scale_factor());
                self.cursor = (p.x, p.y);
                // Only buttons that are down are known, so hover stays quiet.
                self.pointer(LEFT, MOVE, p.x, p.y);
                self.pointer(RIGHT, MOVE, p.x, p.y);
            }
            WindowEvent::MouseInput { state, button, .. } => {
                let id = match button {
                    MouseButton::Left => LEFT,
                    MouseButton::Right => RIGHT,
                    _ => return,
                };
                let phase = if state == ElementState::Pressed {
                    DOWN
                } else {
                    END
                };
                self.pointer(id, phase, self.cursor.0, self.cursor.1);
            }
            WindowEvent::MouseWheel { delta, .. } => {
                let Some(stage) = &self.stage else { return };
                let notches = match delta {
                    MouseScrollDelta::LineDelta(_, y) => y,
                    MouseScrollDelta::PixelDelta(p) => {
                        p.to_logical::<f32>(stage.window.scale_factor()).y / NOTCH
                    }
                };
                if let Some(c) = self.client.as_mut().filter(|_| notches != 0.) {
                    c.scroll(notches);
                }
            }
            WindowEvent::ModifiersChanged(m) => self.mods = m.state(),
            WindowEvent::KeyboardInput { event, .. } => self.key(event),
            WindowEvent::Ime(Ime::Commit(text)) => {
                if let Some(c) = &mut self.client {
                    typed(c, &text);
                }
            }
            _ => {}
        })
    }

    fn about_to_wait(&mut self, el: &ActiveEventLoop) {
        autoreleasepool(|| {
            self.sync_text_input();
            if !self.drawing() {
                self.stop_display(Instant::now());
                el.set_control_flow(ControlFlow::Wait);
                return;
            }
            let now = Instant::now();
            if self.active {
                if let Some(c) = self.client.as_mut() {
                    if let Some(mut check) = c.reflight.take() {
                        if check.step(c) {
                            c.reflight = Some(check);
                        }
                    }
                }
            }
            if self.display.is_some() {
                if let Some(deadline) = self.display_deadline(now) {
                    // The delegate wakes winit. Only arm a safety timeout.
                    el.set_control_flow(ControlFlow::WaitUntil(deadline));
                    return;
                }
            }
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if self.aq.as_mut().is_some_and(Acquirer::cancel) {
                el.set_control_flow(ControlFlow::WaitUntil(now + FRAME));
                return;
            }
            if now >= self.next {
                // Hold the cadence, but do not chase frames already missed.
                self.next = (self.next + FRAME).max(now);
                // A redraw request on iOS goes through drawRect:, which makes
                // UIKit fill and upload a full-screen bitmap behind the layer.
                #[cfg(target_os = "ios")]
                self.frame(None);
                #[cfg(target_os = "macos")]
                if let Some(stage) = &self.stage {
                    stage.window.request_redraw();
                }
            }
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            self.reclaim_aq();
            el.set_control_flow(ControlFlow::WaitUntil(self.next));
        })
    }

    fn exiting(&mut self, _: &ActiveEventLoop) {
        autoreleasepool(|| {
            if let Some(c) = &mut self.client {
                c.fail_detached_run(None, "app_exit");
            }
            self.running = false;
            self.lifecycle();
            if let Some(c) = &mut self.client {
                c.gpu.drain();
                c.cadence.finish_io(480);
            }
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            { self.aq = None; }
            self.client = None;
        })
    }
}
