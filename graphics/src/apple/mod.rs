//! Apple client. The host only forwards events and lends its Metal layer.
#![allow(unexpected_cfgs)]
mod camera;
mod city294;
mod rim294;
mod trees294;
mod glass294;
#[cfg(all(feature="a1-bake",target_os="macos"))]
pub fn bake294(dst: &std::path::Path) -> Result<(),String> { city294::bake(dst) }
mod effects;
mod frame;
mod fx;
mod geometry;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod ga3;
mod host;
mod inputs;
mod instruments;
mod mirror_crop;
// One source with Dev. It has no wgpu types, and its tests expect the
// renderer's plain `runs` in the parent module.
#[path = "../gpu/mixsets.rs"]
mod mixsets;
#[cfg(test)]
use scene::runs;
mod notes;
#[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
mod aq;
#[cfg(all(skyarc_autolink, not(all(target_os = "ios", feature = "a1-flight",
                                  skyarc_t2, not(feature = "jitter-lab")))))]
compile_error!("AutoLink is restricted to the separate iOS A1 flight build");
#[cfg(any(test, skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
#[cfg_attr(any(not(target_os = "ios"), skyarc_autolink), allow(dead_code))]
mod slot305;
#[cfg(any(test, skyarc_autolink, all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
#[cfg_attr(not(target_os = "ios"), allow(dead_code))]
mod slot_auto;
mod pacing;
mod cadence;
mod motion_clock;
mod rate340;
#[cfg(feature="jitter-lab")]
mod live305;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod launch305;
mod reflight;
mod lab218;
mod pipeline;
mod ray;
#[cfg(all(test, target_os = "macos"))]
#[path = "../../../bench/render020/proxy/metal/probe.rs"]
mod proxy_metal_check;
pub(crate) mod render;
#[cfg(all(test, target_os = "macos"))]
mod review;
#[cfg(all(test,target_os="macos",not(feature="a1-bake")))]
mod review294;
#[cfg(all(test, target_os="macos", not(feature = "a1-bake")))]
#[cfg_attr(feature = "moire-dev", path = "review303.rs")]
mod review299;
#[cfg(skyarc_t2)]
mod t2;
mod route;
mod scene;
mod stages;
#[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
mod j_stages;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod j_leaf;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod j_still;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod j_al7;
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
mod j_still_pass;
#[cfg(all(feature = "jitter-lab", skyarc_t2))]
mod j_leaf_snap;
#[cfg(feature = "facade-history")]
mod windows;
mod trace;
mod trial;
mod ui;
use crate::session::Session;
use camera::Camera;
use glam::{Mat4, Vec2, Vec3};
use render::{Renderer, View};
use sky_sim::PilotInput;
use std::{
    collections::{HashMap, HashSet},
    time::{Duration, Instant},
};

pub fn run() {
    host::run()
}
#[derive(Clone, Copy, PartialEq, Debug)]
enum Action {
    Home,
    Fly,
    Map,
    Aircraft(u8),
    Start,
    Cold,
    Period(u8),
    Quality,
    Pause,
    Gear,
    View,
    Up,
    Down,
    ZoomIn,
    ZoomOut,
    Tool(u8),
    Undo,
    Clear,
    Export,
    ThrottleUp,
    ThrottleDown,
    Brake,
    Reset,
    RT,
    // Build 158 flight screen.
    /// Open a flyout page (0 closes): 1 scenes, 2 settings, 3 quality,
    /// 4 weather and reflections, 5 touch layout, 6 visibility.
    Flyout(u8),
    /// Flyout background; swallows taps and scrolls.
    Panel,
    /// Eye button: hide or show the controls.
    Clean,
    Debug,
    /// ARCADE+ → SIM → WEB.
    Handle,
    /// Initial ↔ tracking camera.
    Track,
    Recenter,
    SetQuality(u8),
    Hand,
    Large,
    /// Floating stick surface; diameter in points.
    Stick(u16),
    Lever,
    Rudder,
    /// Drone stick, left or right.
    Quad(bool),
    /// 158 「天气与反射」: 0 clear, 1 sea mist, 2 gusts.
    Weather(u8),
    /// 158 「能见度」: 0 follows weather, 1 16 km, 2 8 km, 3 3.5 km.
    Visibility(u8),
    /// 158 route menu (`deck.choose`): preset 1–20 = `DEMOS` index + 1.
    /// Jets start the original recording; the drone flies that scene.
    Route(u8),
    /// 从头播放: the current scene's original recording from the start.
    Replay,
    /// 「回放」 button: take over the replay (158 `deck.action(8)`).
    Takeover,
    /// 地面观景机位: a station of the current replay, 31 back to tracking.
    Station(u8),
    /// 仪表特写: cockpit view framed on the instrument panel.
    Instruments,
    /// Cockpit panel page: 0 chart range, 1 flight data, 2 tanks, 3 dimmer.
    Mfd(u8),
}
struct Hit {
    x: f32,
    y: f32,
    w: f32,
    h: f32,
    action: Action,
}
/// Logical UIKit coordinates. The game and all hit regions use this same space.
#[derive(Clone, Debug, Default, PartialEq)]
struct FlightRegions {
    top: f32,
    bottom: f32,
    left: f32,
    right: f32,
    occlusions: Vec<[f32; 4]>,
    divider: Option<[f32; 4]>,
}

impl Ui {
    // Match the six data sources in Build 158's ArcInfo. In particular
    // surface() is the seabed in a fjord, not the drone's AGL reference.
    fn flight_values(&mut self, f: &sky_sim::Frame) {
        self.mps = f.extra[6] as f32;
        self.agl = f.extra[7] as f32;
        self.climb = f.state[4];
        self.mach = f.state[16];
        self.gear = f.extra[12] > 0.5;
        self.gear_pos = f.state[13];
        self.throttle = (f.extra[0] * 100.).round() as i32;
        // 158 strip on the cold-start lesson: spool time and N1.
        self.tick = f.tick;
        self.power = f.state[48];
    }
}

#[test]
fn legacy_instruments_use_same_simulation_tick() {
    let mut ui = Ui::default();
    let q = Session::quadcopter(0);
    ui.flight_values(q.cur());
    assert!((ui.agl - 55.).abs() < 0.01);
    assert_eq!(ui.mps, 0.);
    let jet = Session::new(15, true);
    ui.flight_values(jet.cur());
    assert_eq!(ui.agl, jet.cur().extra[7] as f32);
    assert_eq!(ui.mach, jet.cur().state[16]);
    assert_eq!(ui.gear, jet.cur().extra[12] > 0.5);
}

#[derive(Clone, Default)]
struct Ui {
    regions: Option<FlightRegions>,
    mode: u8,
    period: u8,
    quality: u8,
    rt: bool,
    fps: u32,

    /// Ground speed (m/s), Mach, vertical speed and height above land or water.
    mps: f32,
    mach: f32,
    climb: f32,
    agl: f32,
    throttle: i32,
    paused: bool,
    gear: bool,
    gear_pos: f32,
    view: u8,
    tool: u8,
    count: usize,
    loading: bool,
    message: String,
    marks: Vec<(f32, f32, String)>,
    lines: Vec<(bool, Vec<(f32, f32)>)>,
    drone: bool,
    arc49: bool,
    cold: bool,
    flyout: u8,
    scroll: f32,
    clean: bool,
    debug: bool,
    /// Stick on the left, controls on the right.
    left: bool,
    large: bool,
    /// 0 ARCADE+, 1 SIM, 2 WEB.
    handle: u8,
    /// Mirrors `Session::weather` and `Session::visibility` for the menu.
    weather: u8,
    range: u8,
    finished: bool,
    /// Live control feedback: stick anchor and knob offset, drone knobs,
    /// lever while held, rudder and brake.
    stick: Option<[f32; 4]>,
    quad: [[f32; 2]; 2],
    lever: Option<f32>,
    yaw: f32,
    /// A finger is on the yaw bar, also inside its dead zone.
    rudder: bool,
    braking: bool,
    /// 158 `data.preset`: current scene, `DEMOS` index + 1; 0 before flight.
    route: u8,
    /// The session is flown by hand (`Session::live`); false while the
    /// original recording replays. Drones are always live.
    live: bool,
    /// The flight was started from the route menu: restarting it replays
    /// the recording. Flights from 开始飞行 / 进入飞行 restart live.
    replay: bool,
    tick: u32,
    /// N1 (%) for the cold-start strip.
    power: f32,
    /// Cockpit screens and dimmer, mirrored from `Session::panel`.
    panel: crate::panel::Panel,
}
struct Touch {
    start: Vec2,
    p: Vec2,
    action: Option<Action>,
    /// Hit rectangle of `action` (x, y, w, h).
    rect: [f32; 4],
    dragged: bool,
    /// Menu taps fire on release without a drag, so the list can scroll.
    deferred: bool,
}
// FingerTrack in 158 owned an axis until the original contact was
// released or cancelled. The HUD and the simulation must see one owner.
fn same_axis(a: Option<Action>, b: Option<Action>) -> bool {
    use Action::*;
    match (a, b) {
        (Some(Stick(_)), Some(Stick(_)))
        | (Some(Lever), Some(Lever))
        | (Some(Rudder), Some(Rudder)) => true,
        (Some(Quad(left)), Some(Quad(other))) => left == other,
        _ => false,
    }
}

#[test]
fn first_finger_owns_its_axis() {
    use Action::*;
    let axes = [Stick(148), Lever, Rudder, Quad(true), Quad(false)];
    for a in axes {
        for b in axes {
            assert_eq!(same_axis(Some(a), Some(b)), a == b);
        }
        assert!(!same_axis(Some(a), None));
        assert!(!same_axis(Some(a), Some(Brake)));
    }
    // Resizing an active stick must not let another touch take over.
    assert!(same_axis(Some(Stick(148)), Some(Stick(178))));
    assert!(!same_axis(None, None)); // two-finger map zoom
}

// Reject an unstartable script before it can disable ordinary flight logging.
// Trial::new may reserve a fresh run directory, so consume its result exactly once.
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
use launch305::Checked as CheckedLaunch;

#[cfg(not(all(skyarc_t2, feature = "jitter-lab")))]
struct CheckedLaunch {
    trial: Option<trial::Trial>,
    #[cfg(feature = "jitter-lab")]
    live305: Option<live305::Run>,
}
#[cfg(not(all(skyarc_t2, feature = "jitter-lab")))]
impl CheckedLaunch {
    fn prepare(args: &[String]) -> Result<Self, &'static str> {
        let duo = args.iter().any(|a| a == "--duo");
        if !duo && args.iter().any(|a| a.starts_with("--dusk-")) { return Err("dusk-route"); }
        let live = args.iter().any(|a| a == "--j-live");
        if live && (duo || !cfg!(feature = "jitter-lab")) { return Err("j-live"); }
        #[cfg(feature = "jitter-lab")]
        let live305 = live305::Run::new(args);
        #[cfg(feature = "jitter-lab")]
        if live != live305.is_some() { return Err("j-live"); }
        let trial = trial::Trial::new(args);
        if duo != trial.is_some() { return Err("duo"); }
        Ok(Self {
            trial,
            #[cfg(feature = "jitter-lab")]
            live305,
        })
    }
}

struct Client {
    gpu: Renderer,
    ui: Ui,
    painter: instruments::Painter,
    hits: Vec<Hit>,
    cam: Camera,
    /// Logical size of the painted layout. Zero from a resize until the next
    /// frame lays out again.
    size: Vec2,
    scale: f32,
    notes: notes::Notes,
    points: Vec<[f32; 3]>,
    keys: HashSet<String>,
    touch: HashMap<u64, Touch>,
    session: Option<Session>,
    orbit: Vec2,
    dirty: bool,
    redraw: bool,
    active: bool,
    rt: bool,
    verify: bool,
    tour: Option<usize>,
    trial: Option<trial::Trial>,
    reflight: Option<reflight::Check>,
    start: Instant,
    last: Instant,
    timeline: pacing::Timeline,
    cadence: cadence::Recorder,
    options: motion_clock::Options,
    #[cfg(feature="jitter-lab")]
    live305: Option<live305::Run>,
    last_hud: Instant,
    last_fps: Instant,
    frames: u32,
    preview: Option<Instant>,
    toast: Option<Instant>,
}
impl Client {
    #[cfg(test)]
    fn new(layer: metal::MetalLayer, scale: f32) -> Self {
        Self::open(layer, scale,
            CheckedLaunch::prepare(&std::env::args().collect::<Vec<_>>()).expect("test launch"),
        )
    }

    fn open(layer: metal::MetalLayer, scale: f32, checked: CheckedLaunch) -> Self {
        let now = Instant::now();
        let args: Vec<_> = std::env::args().collect();
        let arg = |name: &str| {
            args.windows(2)
                .find(|a| a[0] == name)
                .and_then(|a| a[1].parse::<u8>().ok())
        };
        let CheckedLaunch {
            trial,
            #[cfg(feature = "jitter-lab")]
            live305,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            ga3,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            leaf_snap,
        } = checked;
        #[cfg(not(all(skyarc_t2, feature = "jitter-lab")))]
        lab218::init(&args, trial.is_some());
        let drone = trial.is_none() && args.iter().any(|s| s == "--drone");
        let arc49 = cfg!(any()) && !drone && trial.as_ref().map_or_else(
            || args.iter().any(|s| s == "--arc49"), |t| t.inspecting_arc49());
        let reflight = reflight::Check::new(&args);
        let period = arg("--period").unwrap_or(0).min(3);
        #[cfg(feature="jitter-lab")]
        let period = live305.as_ref().map_or(period, |r| r.period);
        let label=trial.as_ref().and_then(trial::Trial::sample_label);
        #[cfg(feature="jitter-lab")]
        let label=label.or_else(||live305.as_ref().map(|r|r.label.as_str()));
        let mut c = Self {
            options: motion_clock::Options::for_run(&args, label.is_some(), true),
            cadence: cadence::Recorder::new(&args,label),
            #[cfg(feature="jitter-lab")]
            live305,
            gpu: Renderer::new(
                layer, reflight.is_some(),
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                ga3,
            ).expect("Apple Metal renderer"),
            painter: instruments::Painter::default(),
            ui: Ui {
                loading: true,
                quality: arg("--quality").unwrap_or(1).min(2),
                period,
                drone,
                arc49,
                cold: args.iter().any(|s| s == "--cold"),
                ..Ui::default()
            },
            hits: vec![],
            cam: Camera::default(),
            size: Vec2::ONE,
            scale,
            notes: notes::Notes::new(),
            points: vec![],
            keys: Default::default(),
            touch: Default::default(),
            session: None,
            orbit: Vec2::ZERO,
            dirty: true,
            redraw: true,
            active: true,
            rt: !args.iter().any(|s| s == "--rt-off"),
            verify: args.iter().any(|s| s == "--verify" || s == "--verify-tour"),
            trial,
            reflight,
            tour: args.iter().any(|s| s == "--verify-tour").then_some(0),
            start: now,
            last: now,
            timeline: Default::default(),
            last_hud: now,
            last_fps: now,
            frames: 0,
            preview: None,
            toast: None,
        };
        #[cfg(skyarc_dusk_stages)]
        if let Some(label) = c.trial.as_ref().and_then(trial::Trial::dusk_stage_label) {
            c.cadence.arm_dusk_stages(label);
        }
        if c.trial.as_ref().is_some_and(trial::Trial::tour258_timing) {
            c.options.input_source = 4;
            eprintln!("SkyArc cadence mode={:?} camera={} source=4", c.options.mode, c.options.camera);
        }
        #[cfg(all(feature = "jitter-lab", skyarc_t2))]
        { c.gpu.pending_leaf_snap = leaf_snap; }
        #[cfg(target_os = "ios")]
        if c.trial.is_none() && !c.verify {
            c.ui.left = host::control_default(true, None);
            c.ui.large = host::control_default(false, None);
        }
        if args.iter().any(|s| s == "--map") {
            c.action(Action::Map)
        }
        if c.trial.is_some() || args.iter().any(|s| s == "--fly") {
            c.action(Action::Start)
        }
        c
    }
    // Trial launch deliberately skips saved control layout. Recover the
    // player's choices only after leaving the explicit timed replay. Keep
    // the renderer's Day job intact so separate flights cannot share proof.
    fn retire_trial(&mut self) -> bool {
        let retired = self.trial.take();
        #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
        if !self.verify && retired.as_ref().is_some_and(trial::Trial::tour258_timing) {
            self.ui.left = host::control_default(true, None);
            self.ui.large = host::control_default(false, None);
        }
        retired.is_some()
    }
    fn active(&mut self, on: bool) {
        let transition=self.active != on;
        #[cfg(feature="jitter-lab")]
        if !on { if let Some(r) = self.live305.as_mut() { r.interrupt(); } }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if !on && transition {
            self.gpu.abort_labs("suspended");
        }
        self.active = on;
        self.frames = 0;
        self.last_fps = Instant::now();
        if cfg!(target_os = "ios") {
            self.gpu.foreground(on);
        }
        // The iOS foreground gate has drained scheduled GPU commands, so
        // completed times have a chance to arrive before suspension. macOS
        // can keep drawing after focus loss and must not wait on the disk.
        if transition {
            if on {self.cadence.boundary()}
            else {self.cadence.finish_io(if cfg!(target_os="ios"){80}else{0})}
        }
        // Visible, unfocused windows can still draw on macOS. Drop both
        // histories at both edges, without blocking the host on a drain.
        #[cfg(all(skyarc_t2, target_os = "macos"))]
        self.gpu.reset_history();
        self.last = Instant::now();
        self.timeline.reset();
        self.dirty = true;
        if !on {
            if let Some(t) = self.trial.as_mut() {
                t.interrupt();
            }
            self.keys.clear();
            self.release_controls();
        }
    }
    fn message(&mut self, s: String) {
        self.ui.message = s;
        self.toast = Some(Instant::now());
        self.dirty = true
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    fn abort_diagnostics(&mut self, reason: &str) {
        if let Some(r) = &mut self.live305 { r.interrupt(); }
        if let Some(t) = self.trial.as_mut().filter(|t| t.live_timing()) { t.interrupt(); }
        self.gpu.abort_labs(reason);
    }
    fn scripted(&self) -> bool {
        #[cfg(feature = "jitter-lab")]
        if self.live305.is_some() { return true; }
        self.trial.is_some()
    }
    // Retire the script in its own segment, even if there is no next drawable.
    fn fail_detached_run(&mut self, trace: Option<cadence::Frame>, event: &'static str) {
        if !self.scripted() { return; }
        let mut trace = trace.or_else(||
            self.cadence.detached(self.gpu.pending_frames(), self.last.elapsed()));
        if let Some(f) = &mut trace {
            f.source = self.options.input_source;
            f.errors = self.gpu.submission_errors();
        }
        self.cadence.finish(trace, event);
        self.cadence.seal(None);
        self.options = Default::default();
        #[cfg(feature = "jitter-lab")]
        if let Some(r) = self.live305.take() {
            eprintln!("SkyArc j-live failed {} {event}", r.label);
        }
        if self.retire_trial() {
            stages::reset();
            eprintln!("Duo aborted interrupted=true reason={event}");
        }
    }
    fn action(&mut self, a: Action) {
        use Action::*;
        if matches!(a, Home | Map) {
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            self.abort_diagnostics("home_or_map");
            self.fail_detached_run(None, "no_session");
        }
        if matches!(a, Home | Map | Aircraft(_) | Station(_) | Instruments | Track | Recenter |
            View | Pause | ZoomIn | ZoomOut | RT | Period(_) | Weather(_) | Visibility(_) |
            Quality | SetQuality(_) | Takeover) { self.cadence.boundary(); }
        #[cfg(skyarc_t2)]
        if matches!(a, Home | Map | Aircraft(_) | Station(_) | Instruments | Track | Recenter |
            View | Pause | ZoomIn | ZoomOut | RT | Period(_) | Weather(_) | Visibility(_) |
            Quality | SetQuality(_) | Takeover) {
            // Even two changes between consecutive drawables may break history.
            self.gpu.restart_t2();
        }
        self.dirty = true;
        self.points.clear();
        match a {
            Home | Map => {
                self.release_controls();
                self.session = None;
                self.timeline = Default::default();
                self.ui.mode = if a == Home { 0 } else { 1 };
                self.ui.paused = false;
                self.ui.flyout = 0;
                self.ui.clean = false;
                self.ui.tool = 0;
                self.ui.weather = 0;
                self.ui.range = 0;
                self.ui.route = 0;
                self.ui.live = false;
                self.ui.replay = false;
                self.ui.panel = Default::default();
                self.preview = None;
                self.ui.message.clear();
            }
            Aircraft(id) => {
                self.ui.drone = id == 2;
                self.ui.arc49 = id == 1 && cfg!(any());
            }
            Cold => self.ui.cold = !self.ui.cold,
            // A restart replays a route-menu flight (158 `deck.choose`).
            Reset if self.ui.replay && self.session.is_some() => self.action(Replay),
            Replay => {
                let id = self.session.as_ref().map_or(self.ui.route.max(1), |s| s.demo as u8 + 1);
                self.action(Route(id))
            }
            Fly | Start | Reset => {
                // 开始飞行 and 进入飞行 keep direct, live flight from 掠海 or
                // 冷启动. 重新开始 restarts the scene being flown.
                let id = match (a, &self.session) {
                    (Reset, Some(s)) => s.demo,
                    _ if self.ui.cold => 15,
                    _ => 0,
                };
                self.enter(scene_aircraft(id, self.ui.drone, false, self.ui.arc49));
                self.ui.replay = false;
                self.ui.view = if self.ui.drone { 1 } else { 0 };
            }
            Route(id) => {
                let n = usize::from(id.clamp(1, crate::session::DEMOS.len() as u8)) - 1;
                let drone = self.ui.drone;
                self.enter(scene_aircraft(n, drone, true, self.ui.arc49));
                self.ui.replay = !drone;
                let (view, orbit) = route_view(n, drone, self.ui.view);
                self.ui.view = view;
                self.orbit = orbit;
            }
            Takeover => {
                if let Some(s) = self.session.as_mut() {
                    take_over(s);
                    self.ui.live = s.live || s.is_quad();
                }
            }
            Station(id) => {
                if let Some(view) = self.session.as_ref().and_then(|s| station_view(s, id)) {
                    self.ui.view = view;
                    self.orbit = Vec2::ZERO;
                }
            }
            Instruments => {
                if !self.ui.drone && self.session.is_some() {
                    self.ui.view = 7;
                    self.orbit = Vec2::new(0., -0.37);
                }
            }
            Mfd(id) => {
                if let Some(s) = self.session.as_mut().filter(|s| !s.is_quad()) {
                    s.panel.select(id);
                    self.ui.panel = s.panel;
                }
            }
            Period(p) => {
                // Record each crossing, including a round trip between two host polls.
                // The original host policy ignores this counter when the probe is off.
                #[cfg(skyarc_autolink)]
                if (self.ui.period == 1) != (p == 1) {
                    self.cadence.dusk_epoch = self.cadence.dusk_epoch.wrapping_add(1);
                }
                self.ui.period = p;
                self.ui.flyout = 0
            }
            Quality => self.ui.quality = (self.ui.quality + 1) % 3,
            SetQuality(q) => self.ui.quality = q.min(2),
            Flyout(p) => {
                self.release_controls();
                self.ui.flyout = p;
                self.ui.scroll = 0.
            }
            Clean => {
                self.release_controls();
                self.ui.debug = false;
                self.ui.clean = !self.ui.clean
            }
            Debug => self.ui.debug = !self.ui.debug,
            Handle => {
                if let Some(s) = self.session.as_mut().filter(|s| !s.is_quad()) {
                    s.switch_handling()
                }
            }
            Track => {
                self.ui.view = if self.ui.view == 1 { 0 } else { 1 };
                self.orbit = Vec2::ZERO
            }
            Recenter => self.orbit = Vec2::ZERO,
            Weather(level) => {
                // Flight wind and gusts, condensation and the per-frame
                // cloud, fog and water uniforms all read this one value.
                if let Some(s) = self.session.as_mut() {
                    s.set_weather(level);
                    self.ui.weather = s.weather;
                }
            }
            Visibility(range) => {
                if let Some(s) = self.session.as_mut() {
                    s.visibility = range.min(3);
                    self.ui.range = s.visibility;
                }
            }
            Hand | Large => {
                self.release_controls();
                if a == Hand {
                    self.ui.left = !self.ui.left
                } else {
                    self.ui.large = !self.ui.large
                }
                #[cfg(target_os = "ios")]
                if self.trial.is_none() && !self.verify {
                    host::control_default(
                        a == Hand,
                        Some(if a == Hand { self.ui.left } else { self.ui.large }),
                    );
                }
            }
            RT => {
                self.rt = !self.rt;
                if self.rt && !self.gpu.supports_rt() {
                    self.message("此环境暂不可用硬件光追".into())
                }
            }
            Pause => {
                self.gpu.reset_history();
                if let Some(s) = self.session.as_mut() {
                    s.paused = !s.paused;
                    self.ui.paused = s.paused;
                    self.last = Instant::now();
                    self.timeline.reset();
                    if s.paused {
                        self.release_controls()
                    }
                }
            }
            Gear => {
                if let Some(s) = self.session.as_mut() {
                    s.toggle_gear()
                }
            }
            View => {
                self.ui.view = match (self.ui.drone, self.ui.view) {
                    (true, v) => (v + 1) % 2,
                    (false, 3) => 7,
                    (false, 7) => 0,
                    // From a ground station, as 158 key 1: into the cockpit.
                    (false, v) if v >= 8 => 7,
                    (_, v) => v + 1,
                };
                self.orbit = Vec2::ZERO;
            }
            Up | Down if self.ui.mode == 1 => {
                self.cam.lift(if a == Up { 1. } else { -1. });
                self.motion()
            }
            ZoomIn | ZoomOut => self.scroll(if a == ZoomIn { 2. } else { -2. }),
            Tool(t) => self.ui.tool = t,
            Undo => self.notes.undo(),
            Clear => self.notes.clear(),
            Export => self.notes.export(),
            ThrottleUp | ThrottleDown => {
                if let Some(s) = self.session.as_mut() {
                    let t = s.throttle_target.unwrap_or(s.cur().extra[0]);
                    set_throttle(s, t + if a == ThrottleUp { 0.1 } else { -0.1 });
                }
            }
            _ => {}
        }
    }
    /// Shared start of every flight: release controls, close menus, keep
    /// weather and visibility across restarts.
    fn enter(&mut self, next: Session) {
        // Reset, Replay, Route, Fly and Start converge here, including nested actions.
        if self.session.is_some() {
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            self.abort_diagnostics("changed_flight");
            self.fail_detached_run(None, "changed_flight");
        }
        self.cadence.boundary();
        // Only entering a new flight retires the mailbox. Recenter,
        // visibility, T2 invalidation and skipped steps are segment changes.
        #[cfg(skyarc_autolink)]
        { self.cadence.flight_id = self.cadence.flight_id.wrapping_add(1); }
        self.gpu.reset_history();
        self.ui.drone = next.is_quad();
        self.ui.arc49 = next.is_arc49();
        eprintln!("SkyArc selected aircraft={}", if next.is_quad() { "Quad" } else if next.is_arc49() { "Arc49" } else { "Arc07" });
        self.release_controls();
        self.ui.flyout = 0;
        self.ui.finished = false;
        restart(&mut self.session, next);
        if let Some(s) = &self.session {
            self.ui.weather = s.weather;
            self.ui.range = s.visibility;
            self.ui.route = s.demo as u8 + 1;
            self.ui.live = s.live || s.is_quad();
            self.ui.panel = s.panel;
        }
        self.ui.mode = 2;
        self.frames = 0;
        self.last_fps = Instant::now();
        self.ui.fps = 0;
        self.ui.paused = false;
        self.orbit = Vec2::ZERO;
        self.last = Instant::now();
        self.timeline = Default::default();
        self.preview = None;
        self.ui.message.clear();
    }
    /// The window has a new logical size. Held rectangles, grips and buttons
    /// belong to the old layout: let go at once, as for a fold or hand change,
    /// and take no press until `tick` has laid out again. A finger still down
    /// has to press again. The throttle keeps its last setting. UIKit also
    /// reports layout passes that change nothing; those leave the controls be.
    fn resized(&mut self, w: f32, h: f32) {
        if self.size == Vec2::new(w, h) {
            return;
        }
        #[cfg(skyarc_t2)]
        self.gpu.restart_t2();
        self.release_controls();
        self.hits.clear();
        self.size = Vec2::ZERO;
    }
    /// A held flight control takes over the replay, as 158 `deck.stick`,
    /// the rudder, brake and lever did with `action(8)`.
    fn take_control(&mut self) {
        if let Some(s) = self.session.as_mut() {
            if take_over(s) {
                self.ui.live = true;
                self.dirty = true;
            }
        }
    }
    /// 158 `deck.tap` in the cockpit: MFD pages, dimmer and gear knob.
    fn cockpit_tap(&mut self, p: Vec2) -> bool {
        if self.ui.mode != 2 || self.ui.drone || self.ui.view != 7 || self.ui.flyout != 0 {
            return false;
        }
        let size = self.size.max(Vec2::ONE);
        let Some(s) = self.session.as_mut() else {
            return false;
        };
        if !cockpit_tap(s, self.orbit, p / size, size.x / size.y) {
            return false;
        }
        self.ui.panel = s.panel;
        self.ui.live = s.live || s.is_quad();
        self.dirty = true;
        true
    }
    fn motion(&mut self) {
        #[cfg(skyarc_t2)]
        self.gpu.restart_t2();
        self.preview = Some(Instant::now());
        self.redraw = true;
    }
    fn scroll(&mut self, delta: f32) {
        if self.ui.mode == 1 {
            self.cam.zoom((delta * 0.11).exp());
            self.motion()
        }
    }
    fn text(&mut self, _text: &str) {}
    fn key(&mut self, k: &str, pressed: bool) {
        self.cadence.input();
        if self.trial.is_some() {
            return;
        }
        if !pressed {
            self.keys.remove(k);
            return;
        }
        if !self.keys.insert(k.into()) {
            return;
        }
        if self.ui.mode == 2 && self.session.as_mut().is_some_and(|s| key_takes_over(s, k)) {
            self.ui.live = true;
            self.dirty = true;
        }
        use Action::*;
        let a = match k {
            "Escape" if self.ui.flyout != 0 => Flyout(0),
            "Escape" => Home,
            "KeyM" => Map,
            "KeyR" => RT,
            "KeyT" => Period((self.ui.period + 1) % 4),
            "KeyQ" if self.ui.mode != 2 => Quality,
            "Enter" if self.ui.mode == 0 => Start,
            "KeyC" if self.ui.mode == 0 => Cold,
            "KeyG" => Gear,
            "Space" => Pause,
            "KeyV" => View,
            "Equal" => ZoomIn,
            "Minus" => ZoomOut,
            "PageUp" => Up,
            "PageDown" => Down,
            "KeyW" | "KeyS" if self.ui.mode == 2 => {
                if let Some(s) = &mut self.session {
                    s.throttle_target = None
                }
                return;
            }
            _ => return,
        };
        self.action(a)
    }
    fn pointer(&mut self, id: u64, phase: u8, x: f32, y: f32) {
        self.cadence.input();
        if self.trial.is_some() {
            return;
        }
        let p = Vec2::new(x, y);
        if !p.is_finite() {
            return;
        }
        if phase == 0 {
            if self.size == Vec2::ZERO {
                return;
            }
            let hit = self
                .hits
                .iter()
                .rev()
                .find(|r| x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h)
                .map(|h| (h.action, [h.x, h.y, h.w, h.h]));
            let a = hit.map(|h| h.0);
            // Ignored fingers cannot move or release another finger's axis.
            if self.ui.mode == 2 && self.touch.values().any(|t| same_axis(t.action, a)) {
                return;
            }
            if self.ui.mode == 1 && a.is_none() {
                if let Some((_, _, label)) = self
                    .ui
                    .marks
                    .iter()
                    .find(|(u, v, _)| Vec2::new(*u, *v - 14.).distance(p) < 19.)
                {
                    if let Ok(n) = label.parse() {
                        self.notes.edit(n);
                        return;
                    }
                }
                if self.ui.tool != 0 && self.touch.is_empty() {
                    self.mark(p)
                } else {
                    self.points.clear()
                }
            }
            let deferred = self.ui.mode == 2 && self.ui.flyout != 0 && a.is_some();
            self.touch.insert(
                id,
                Touch {
                    start: p,
                    p,
                    action: a,
                    rect: hit.map_or([0.; 4], |h| h.1),
                    dragged: false,
                    deferred,
                },
            );
            match a {
                Some(a) if !deferred => self.action(a),
                _ => {}
            }
            self.drive(id);
            return;
        }
        let Some(t) = self.touch.get_mut(&id) else {
            return;
        };
        let old = t.p;
        t.p = p;
        let delta = p - old;
        t.dragged |= p.distance(t.start) > 6.;
        let (action, dragged, deferred) = (t.action, t.dragged, t.deferred);
        if deferred {
            if phase == 1 && dragged && self.ui.flyout != 0 {
                let max = ui::flyout_overflow(&self.ui, self.size.x, self.size.y);
                self.ui.scroll = (self.ui.scroll - delta.y).clamp(0., max);
                self.dirty = true;
            }
            if phase >= 2 {
                self.touch.remove(&id);
                if let (2, false, Some(a)) = (phase, dragged, action) {
                    // Rows close the menu like the original buttons did.
                    if !matches!(a, Action::Flyout(_) | Action::Panel) {
                        self.ui.flyout = 0;
                    }
                    self.action(a);
                }
            }
            return;
        }
        if action.is_some() {
            if phase >= 2 {
                self.touch.remove(&id);
                // 158 kept deliberate taps on the MFDs under the stick zone.
                if phase == 2 && !dragged && matches!(action, Some(Action::Stick(_))) {
                    self.cockpit_tap(p);
                }
                self.settle();
            } else {
                self.drive(id);
            }
            return;
        }
        // Drag on open sky looks around (FlightScreen "Look" area).
        if phase == 1 && self.ui.mode == 2 && dragged && !(cfg!(target_os = "macos") && id == 2) {
            let turn = if self.ui.view == 1 {
                std::f32::consts::TAU
            } else {
                3.1
            };
            self.orbit.x += delta.x / self.size.x.max(1.) * turn;
            self.orbit.y = (self.orbit.y + delta.y / self.size.y.max(1.) * 1.48).clamp(-1.4, 1.4);
            if self.ui.paused {
                self.redraw = true;
            }
        }
        let other = self
            .touch
            .iter()
            .find(|(k, t)| **k != id && t.action.is_none())
            .map(|(_, t)| t.p);
        if phase == 1 && self.ui.mode == 1 {
            if let Some(b) = other {
                let l = old.distance(b);
                if l > 16. {
                    self.cam.zoom((p.distance(b) / l).clamp(0.7, 1.4))
                }
                self.cam.turn(delta * 0.5);
                self.motion()
            } else if self.ui.tool != 0 {
                if !self.points.is_empty() && delta.length_squared() > 0.01 {
                    self.mark(p)
                }
            } else {
                if (cfg!(target_os = "macos") && id == 2) || self.keys.contains("ShiftLeft") {
                    self.cam.turn(delta)
                } else {
                    self.cam.pan(delta, self.size.y)
                }
                self.motion()
            }
        }
        if phase == 1
            && self.ui.mode == 2
            && !self.ui.paused
            && cfg!(target_os = "macos")
            && id == 2
        {
            if self.ui.view != 7 {
                self.ui.view = 1;
            }
            self.orbit += delta * 0.007;
            self.orbit.y = self.orbit.y.clamp(-1.4, 1.4);
        }
        if phase >= 2 {
            self.touch.remove(&id);
            if phase == 2 && self.ui.mode == 2 && !dragged {
                self.cockpit_tap(p);
            }
            if phase == 2 && self.ui.mode == 1 && !self.points.is_empty() && other.is_none() {
                let pts = std::mem::take(&mut self.points);
                self.notes
                    .add(self.ui.tool, pts, self.cam.record(), self.ui.period);
                self.dirty = true;
            } else {
                self.points.clear()
            }
        }
    }
    /// Mirror held controls into the HUD and the throttle lever.
    fn drive(&mut self, id: u64) {
        let Some(t) = self.touch.get(&id) else {
            return;
        };
        let [rx, ry, rw, rh] = t.rect;
        let (p, start, action) = (t.p, t.start, t.action);
        match action {
            Some(Action::Stick(d)) => {
                let d = f32::from(d);
                let (out, tip) = ui::stick_input(start, p, d, t.rect, self.size);
                self.ui.stick = Some([start.x, start.y, tip.x, tip.y]);
                // A tap inside the dead zone stays a tap (cockpit screens).
                if out != Vec2::ZERO {
                    self.take_control();
                }
            }
            Some(Action::Quad(left)) => {
                let (x, y) = ui::stick_response(p.x - rx - rw * 0.5, p.y - ry - rh * 0.5, rw);
                self.ui.quad[usize::from(!left)] = [x * rw * 0.31, y * rw * 0.31];
            }
            Some(Action::Lever) => {
                let v = ui::lever_response(p.y - ry, rh);
                self.take_control();
                // Released lever holds its setting. A crashed flight takes
                // none, so the handle neither moves nor clicks.
                let held = self.session.as_mut().is_some_and(|s| set_throttle(s, v.into()));
                #[cfg(target_os = "ios")]
                if held && enters_detent(self.ui.lever, v) {
                    host::throttle_click();
                }
                self.ui.lever = held.then_some(v);
            }
            Some(Action::Rudder) => {
                self.ui.rudder = true;
                self.ui.yaw = ui::yaw_response(p.x - rx, rw);
                if self.ui.yaw != 0. {
                    self.take_control();
                }
            }
            Some(Action::Brake) => {
                // `action` marked the HUD dirty on touch-down, so the lit
                // button is painted on the next frame.
                self.ui.braking = true;
                self.take_control();
            }
            _ => return,
        }
        // Flight repaints the HUD on a timer; paused flight does not.
        self.dirty |= self.ui.paused;
    }
    fn settle(&mut self) {
        self.ui.stick = None;
        self.ui.quad = [[0.; 2]; 2];
        self.ui.lever = None;
        self.ui.yaw = 0.;
        self.ui.rudder = false;
        self.ui.braking = false;
        let ids: Vec<u64> = self.touch.keys().copied().collect();
        for id in ids {
            self.drive(id)
        }
        self.dirty = true;
    }
    /// FlightScreen.releaseControls: drop every held contact.
    fn release_controls(&mut self) {
        self.touch.clear();
        self.points.clear();
        self.settle();
    }
    fn controls_live(&self) -> bool {
        self.ui.stick.is_some()
            || self.ui.lever.is_some()
            || self.ui.rudder
            || self.ui.quad != [[0.; 2]; 2]
    }
    fn mark(&mut self, p: Vec2) {
        if self.ui.tool == 1 && !self.points.is_empty() {
            return;
        }
        if let Some(q) = self.cam.pick(p, self.size) {
            if self
                .points
                .last()
                .is_none_or(|last| q.distance(Vec3::from_array(*last)) > 0.3)
            {
                self.points.push(q.to_array());
                self.dirty = true;
            }
        }
    }
    fn controls(&self) -> PilotInput {
        let key = |k: &str| self.keys.contains(k) as i8;
        let mut i = PilotInput {
            keys: [
                key("ArrowDown") - key("ArrowUp"),
                key("ArrowRight") - key("ArrowLeft"),
                key("KeyE") - key("KeyQ"),
            ],
            throttle_rate: 0.55 * f64::from(key("KeyW") - key("KeyS")),
            wheel_brake: key("KeyB") > 0,
            air_brake: key("KeyB") > 0,
            ..Default::default()
        };
        for t in self.touch.values() {
            let [rx, ry, rw, rh] = t.rect;
            match t.action {
                Some(Action::Brake) => {
                    i.wheel_brake = true;
                    i.air_brake = true
                }
                Some(Action::Up | Action::ThrottleUp) if self.ui.drone => i.throttle_rate = 1.,
                Some(Action::Down | Action::ThrottleDown) if self.ui.drone => i.throttle_rate = -1.,
                // Positive y pulls back, as on the 158 stick.
                Some(Action::Stick(d)) => {
                    let (out, _) = ui::stick_input(t.start, t.p, f32::from(d), t.rect, self.size);
                    i.axes[0] = out.y.into();
                    i.axes[1] = out.x.into()
                }
                Some(Action::Rudder) => i.axes[2] = ui::yaw_response(t.p.x - rx, rw).into(),
                Some(Action::Quad(left)) => {
                    let (x, y) =
                        ui::stick_response(t.p.x - rx - rw * 0.5, t.p.y - ry - rh * 0.5, rw);
                    if left {
                        i.axes[2] = x.into();
                        i.throttle_rate = -f64::from(y)
                    } else {
                        i.axes[0] = y.into();
                        i.axes[1] = x.into()
                    }
                }
                _ => {}
            }
        }
        if self.ui.drone {
            for j in 0..3 {
                i.axes[j] += f64::from(i.keys[j])
            }
        }
        i
    }
    // Keep the timer during bootstrap, maps, paused flight and fixed-frame
    // diagnostics. A resize first needs to configure the new drawable size.
    fn can_link(&self) -> bool {
        self.ui.mode == 2
            && !self.ui.paused
            && self.active
            && self.gpu.ready()
            && !self.gpu.failed
            && self.session.is_some()
            && !self.verify
            && self.tour.is_none()
            && self.size.x >= 1.
            && self.size.y >= 1.
            && self.trial.as_ref().is_none_or(trial::Trial::can_link)
    }
    fn output_size(&self, w: f32, h: f32, scale: f32) -> [u32; 2] {
        // Cocoa rounds odd dimensions to whole backing points. Keep the test
        // drawable at the requested phone size even if NSView adds a pixel.
        #[cfg(target_os = "macos")]
        if self.trial.is_some() && std::env::var_os("SKYARC_CHECK218_EXACT").is_some() {
            return [2853, 2007];
        }
        [w, h].map(|x| (x * scale).round().clamp(1., 8192.) as u32)
    }
    fn tick(&mut self, w: f32, h: f32, scale: f32, update: Option<&pacing::Update>) -> bool {
        if w < 1. || h < 1. {
            return false;
        }
        if cfg!(target_os = "ios") && !self.active {
            return false;
        }
        let now = Instant::now();
        let before_poll = pacing::seconds();
        let errors = self.gpu.submission_errors();
        let pending = self.gpu.pending_frames();
        if self.gpu.poll() {
            self.dirty = true;
            self.ui.loading = !self.gpu.ready();
            self.last_fps = now;
            self.frames = 0;
            if self.gpu.failed {
                #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                self.abort_diagnostics("gpu_failed");
                self.message("场景初始化失败，请重新启动".into())
            }
        }
        #[cfg(skyarc_t2)]
        if self.gpu.submission_errors() != errors {
            // A recoverable Metal error still invalidates this timing run.
            #[cfg(feature = "jitter-lab")]
            if let Some(r) = &mut self.live305 { r.interrupt(); }
            if let Some(t) = self.trial.as_mut().filter(|t| t.live_timing()) { t.interrupt(); }
        }
        let polled = pacing::seconds();
        let detached = if !self.scripted() { None }
            else if self.gpu.access_revoked() { Some("revoked") }
            else if self.gpu.failed { Some("gpu_failed") }
            else if self.session.is_none() { Some("no_session") }
            else { None };
        if detached.is_none()
            && (self.gpu.submission_errors()!=errors || self.size!=Vec2::new(w,h) || scale!=self.scale)
        {
            self.cadence.boundary();
        }
        let mut trace = if self.session.is_some() && self.active && !self.ui.paused && self.gpu.ready() &&
            self.trial.as_ref().is_none_or(trial::Trial::recording) {
            self.cadence.begin(update, self.gpu.pending_frames(), now-self.last, 0)
        } else { None };
        if let Some(f) = &mut trace {
            f.begin=before_poll; f.polled=polled; f.before=pending;
            f.source=self.options.input_source;
            f.errors=self.gpu.submission_errors();
        }
        if let Some(event) = detached {
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            self.abort_diagnostics(event);
            self.fail_detached_run(trace, event);
            self.action(Action::Home);
            return false;
        }
        if self.gpu.access_revoked() {
            if let Some(mut f) = trace { f.event = "revoked"; self.cadence.push(f); }
            self.cadence.boundary();
            return false;
        }
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        if update.and_then(|u| u.aq.as_ref()).is_some_and(|d| d.epoch != self.cadence.segment) {
            // gpu.poll or a size change just cut the segment after host admission.
            self.cadence.finish(trace, "aq_changed_before_step");
            if let Some(run) = &mut self.live305 { run.interrupt(); }
            return false;
        }
        // Admit display ticks before advancing the simulation. Reap completed
        // work before admission, then let the next accepted frame cover any
        // skipped time once, subject to the usual 100 ms simulation cap.
        if update.is_some() && !self.gpu.has_frame_slot() {
            if let Some(mut f) = trace { f.event = "slot_before_step"; self.cadence.push(f); }
            if let Some(t) = &mut self.trial {
                t.rejected();
            }
            return false;
        }
        // Skip only a first link ticket that would resubmit the timer pose.
        // Keep the link, both clocks and the first successful submission intact.
        #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
        if let Some(t) = self.trial.as_mut() {
            if update.is_some() && t.tour258_lead_early(now) {
                t.rejected();
                self.cadence.finish(trace, "tour_lead_early");
                return false;
            }
        }
        // Rejected ticks must not take ownership. Clear stale touch grips
        // before sampling, then use this same input for the admitted step.
        self.resized(w, h);
        let ordinary = self.trial.is_none() && self.tour.is_none() && !self.verify;
        let replay_input = (cfg!(target_os = "ios") && ordinary && self.options.input_source == 0
            && self.active && !self.ui.paused
            && self.session.as_ref().is_some_and(|s| !s.live && !s.is_arc49() && !s.is_quad())
            && self.gpu.ready()).then(|| self.controls());
        if let (Some(s), Some(input)) = (&mut self.session, replay_input) {
            take_over_if_held(s, input);
        }
        let timing = self.options.for_frame(
            cfg!(target_os = "ios"),
            ordinary,
            self.session.as_ref().is_some_and(|s| s.live && !s.is_arc49() && !s.is_quad()),
        );
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let (dt, motion) = self.timeline.admit(now, now - self.last, update, timing.mode);
        #[cfg(not(all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        let (dt, motion) = self.timeline.follow(now, now - self.last, update.map(|u| u.presentation),timing.mode);
        if let Some(f) = &mut trace {
            f.step = dt.as_secs_f64() * 1e3;
            f.raw=self.timeline.raw_ms; f.phase_ms=self.timeline.offset(); f.clock=timing.mode as u8;
            f.use_rate = self.timeline.use_rate;
        }
        self.last = now;
        if self.toast.is_some_and(|t| t.elapsed().as_secs() > 3) {
            self.ui.message.clear();
            self.toast = None;
            self.dirty = true;
        }
        if let Some(m) = self.notes.poll() {
            self.message(m)
        }
        if self.size != Vec2::new(w, h) || scale != self.scale {
            self.size = Vec2::new(w, h);
            self.scale = scale;
            self.dirty = true
        }
        if self.preview.is_some_and(|t| t.elapsed().as_millis() >= 160) {
            self.preview = None;
            self.dirty = true
        }
        // One pass through the live presentation path. No annotation writes.
        if let Some(i) = self.tour.filter(|_| self.gpu.ready() && !self.redraw) {
            use Action::*;
            let actions = [
                Home,
                Map,
                Period(1),
                Period(2),
                Period(3),
                Quality,
                Quality,
                Quality,
                ZoomIn,
                ZoomOut,
                Period(0),
                Start,
                View,
                View,
                View,
                View,
                Gear,
                Pause,
                Pause,
                Home,
                Aircraft(1),
                Start,
                View,
                Instruments,
                Reset,
                Home,
                Aircraft(2),
                Start,
                View,
                Home,
                Aircraft(0),
                Cold,
                Start,
                Home,
                Cold,
            ];
            if let Some(&a) = actions.get(i) {
                eprintln!("Apple tour {i} {a:?}");
                self.action(a);
                self.tour = Some(i + 1);
            } else {
                self.tour = None;
                eprintln!("Apple tour complete");
            }
        }
        let fly = self.session.is_some()
            && !self.ui.paused
            && (self.active || self.tour.is_some())
            && self.gpu.ready();
        if !self.dirty && !self.redraw && !fly && !self.gpu.pump() {
            self.cadence.finish(trace,"idle");
            return false;
        }
        if let Some(t) = self.trial.as_mut().filter(|_| self.gpu.ready()) {
            let Some(s) = self.session.as_mut() else {
                #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                self.gpu.abort_labs("no_session");
                self.fail_detached_run(trace, "no_session");
                return false;
            };
            let ready = t.advance(s, motion);
            // Trial flight follows the same clock as live flight. CPU
            // accounting, UI refresh, FPS and timeouts stay on wall time.
            t.cpu = now;
            if !ready {
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                let event = if t.interrupted_timing() {
                    self.gpu.abort_labs("nora_interrupted");
                    "nora_interrupted"
                } else {
                    self.gpu.finish_leaf_snap("trial_end");
                    self.gpu.finish_leaf_lab();
                    self.gpu.finish_ga3("nora_end");
                    "trial_end"
                };
                #[cfg(all(skyarc_t2, not(feature = "jitter-lab")))]
                let event = if t.interrupted_timing() { "trial_interrupted" } else { "trial_end" };
                #[cfg(not(skyarc_t2))]
                let event = "trial_end";
                self.cadence.finish(trace,event);
                if let Some(result) = t.finished(now) {
                    self.cadence.seal(match result {
                        Ok(done) => Some(done),
                        Err(e) => { eprintln!("Duo save error {e}"); None }
                    });
                    self.options = Default::default();
                    self.retire_trial();
                    self.action(Action::Home);
                }
                return false;
            }
            if let (Some(f), Some(id)) = (&mut trace, t.tour258_marker()) {
                self.cadence.mark(f, id);
            }
            #[cfg(skyarc_dusk_study)]
            if t.begin_dusk_change(self.ui.period) {
                self.action(Action::Period(1));
            } else {
                self.ui.period = t.period;
            }
            #[cfg(not(skyarc_dusk_study))]
            { self.ui.period = t.period; }
        }
        #[cfg(feature="jitter-lab")]
        if let Some(mut r) = self.live305.take() {
            use live305::Event;
            match r.step(self, fly) {
                Event::End => {
                    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                    { self.gpu.finish_leaf_snap("live_end"); self.gpu.finish_leaf_lab(); }
                    self.cadence.finish(trace,"live_end");
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    self.gpu.finish_ga3("live_end");
                    self.cadence.seal(Some(format!("SkyArc j-live done {}", r.label)));
                    self.options = Default::default();
                    self.action(Action::Home);
                    return false;
                }
                Event::Fail(why) => {
                    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                    self.gpu.abort_labs("live_fail");
                    self.cadence.finish(trace,"live_fail");
                    self.cadence.seal(None);
                    self.options = Default::default();
                    eprintln!("SkyArc j-live failed {} {why}", r.label);
                    self.action(Action::Home);
                    return false;
                }
                _ => {
                    if let Some(f) = &mut trace { self.cadence.mark(f, r.marker()); }
                    self.live305 = Some(r);
                }
            }
        }
        let input = replay_input.unwrap_or_else(|| self.controls());
        let out = self.output_size(w, h, scale);
        let elapsed = self.start.elapsed().as_secs_f32();
        let mut v = View {
            pose: crate::session::Sample::map(self.cam.eye, elapsed),
            camera: 0,
            vp: self.cam.local_vp(self.size),
            eye: Vec3::ZERO,
            period: self.ui.period,
            quality: self.ui.quality,
            preview: self.preview.is_some(),
            map: self.ui.mode == 1,
            rays: self.gpu.supports_rt()
                && self.rt
                && self.ui.quality != 0
                && self.preview.is_none(),
        };
        if self.ui.mode == 0 {
            v.pose.p = Vec3::new(1150., 770., -890.);
            v.vp = Mat4::perspective_infinite_reverse_rh(54f32.to_radians(), w / h, 0.5)
                * Mat4::look_to_rh(
                    Vec3::ZERO,
                    Vec3::new(2140., 120., -3240.) - v.pose.p,
                    Vec3::Y,
                );
        }
        if let Some(s) = &mut self.session {
            if fly {
                if replay_input.is_none() && self.trial.is_none() {
                    take_over_if_held(s, input);
                }
                if input.throttle_rate != 0. {
                    s.throttle_target = None;
                }
                if self.trial.is_none() {
                    s.update(dt, input);
                }
                if self.ui.paused != s.paused {
                    self.ui.paused = s.paused;
                    self.timeline.reset();
                    self.dirty = true;
                }
            }
            let live = s.live || s.is_quad();
            if live != self.ui.live {
                self.ui.live = live;
                self.dirty = true;
            }
            // Ground stations belong to the replay (mobile.rs).
            if live && self.ui.view >= 8 {
                self.ui.view = 1;
                self.dirty = true;
            }
            let f;
            // While shaders load there is a Session but no active trial frame yet.
            let (eye, local, view) = if let Some(t) = self.trial.as_ref().filter(|_| fly) {
                f = s.sample();
                t.camera(&f, w / h)
            } else {
                // Preserve the chase camera on paused redraws and across
                // quality changes. A scripted trial owns its camera.
                if timing.camera != 0 && self.trial.is_none() && s.live
                    && !s.is_arc49() && !s.is_quad() && self.ui.view == 0
                {
                    if let Some(t) = &mut trace { t.camera = timing.camera; }
                    let (pose, (eye, vp)) = s.arc07_initial_camera(
                        self.orbit, w / h, timing.camera & 1 != 0, timing.camera & 2 != 0,
                    );
                    f = pose;
                    (eye, vp, 0)
                } else {
                    f = s.sample();
                    let (eye, vp) = camera::flight(&f, self.ui.view, self.orbit, w / h);
                    (eye, vp, self.ui.view)
                }
            };
            v.eye = eye;
            v.vp = local;
            v.pose = f;
            v.camera = view;
            if let Some(t) = &mut trace {
                t.pose(&v, s, input);
                #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
                self.cadence.stage_at_pose(t);
            }
            self.ui.flight_values(s.cur());
            self.ui.weather = s.weather;
            self.ui.range = s.visibility;
            self.ui.route = s.demo as u8 + 1;
            self.ui.panel = s.panel;
            self.ui.handle = match s.profile() {
                sky_sim::Profile::Arcade => 0,
                sky_sim::Profile::Sim => 1,
                sky_sim::Profile::Legacy => 2,
            };
            if s.finished() != self.ui.finished {
                self.ui.finished = s.finished();
                self.dirty = true;
            }
            if now - self.last_fps >= Duration::from_secs(1) {
                self.ui.fps =
                    (self.frames as f32 / (now - self.last_fps).as_secs_f32()).round() as u32;
                self.last_fps = now;
                self.frames = 0
            }
        }
        if self.ui.rt != v.rays {
            self.ui.rt = v.rays;
            self.dirty = true
        }
        if let Some(f) = &mut trace { f.dirty = self.dirty; }
        if self.dirty || !fly {
            self.painter.invalidate();
        }
        if let Some(bitmap) = self.painter.take() {
            let before = Instant::now();
            self.hits = bitmap.hits;
            self.gpu.overlay(bitmap.size, &bitmap.data);
            if let Some(f) = &mut trace { f.hud |= 1; f.hud_ms += before.elapsed().as_secs_f64() * 1e3; }
            if let Some(t) = self.trial.as_mut() {
                t.hud = before.elapsed().as_secs_f64() * 1e3;
            }
        }
        // Held flight controls refresh at ~30 Hz, telemetry at ~7 Hz.
        let cadence = if self.controls_live() { 33 } else { 130 };
        if self.dirty || (fly || v.map) && (now - self.last_hud).as_millis() > cadence {
            self.ui.marks.clear();
            self.ui.lines.clear();
            self.ui.count = self.notes.count();
            if v.map {
                let project = |p: &[f32; 3]| {
                    let clip = v.vp * (Vec3::from_array(*p) - v.pose.p).extend(1.);
                    if clip.w < 0.1 {
                        return None;
                    }
                    let uv = clip.truncate().truncate() / clip.w;
                    Some(((uv.x + 1.) * 0.5 * w, (1. - uv.y) * 0.5 * h))
                };
                for (id, kind, pts) in self.notes.entries() {
                    let path: Vec<_> = pts.iter().filter_map(project).collect();
                    if let Some(&(x, y)) = path.get(path.len() / 2) {
                        self.ui.marks.push((x, y, format!("{id:02}")))
                    }
                    if kind > 1 {
                        self.ui.lines.push((kind == 3, path))
                    }
                }
                self.ui
                    .lines
                    .push((false, self.points.iter().filter_map(project).collect()));
            }
            let sc = scale.min(2.);
            let dim = [w, h].map(|x| (x * sc).round().max(1.) as u32);
            if let Some(f) = &mut trace {
                if !self.dirty && fly && !self.verify { f.hud |= if self.painter.busy() { 4 } else { 2 }; }
            }
            if self.dirty || !fly || self.verify || !self.painter.request(&self.ui, dim, sc) {
                let before = Instant::now();
                let (data, hits) = ui::paint(&self.ui, dim[0] as usize, dim[1] as usize, sc);
                self.hits = hits;
                self.gpu.overlay(dim, &data);
                if let Some(f) = &mut trace { f.hud |= 8; f.hud_ms += before.elapsed().as_secs_f64() * 1e3; }
                if let Some(t) = self.trial.as_mut() {
                    t.hud = before.elapsed().as_secs_f64() * 1e3;
                }
            }
            self.last_hud = now;
        }
        self.dirty = false;
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let lab_marker = if fly && (self.gpu.ga3.is_some() || self.gpu.townleaf.is_some()
            || j_leaf::enabled() || j_still::enabled()) {
            self.live305.as_ref().map(live305::Run::marker)
                .or_else(|| self.trial.as_ref().filter(|t| t.live_timing()).map(|_| 0))
        } else { None };
        #[cfg(skyarc_day_proof)]
        let day_view = {
            use lab218::DayView;
            // Decide from this tick's input and selected camera. A replay can
            // display camera zero, and a cold start can itself be live.
            if !fly || self.verify || self.tour.is_some() {
                DayView::Off
            } else if self.ui.view != 0 || self.orbit != Vec2::ZERO {
                DayView::Outside
            } else if ordinary && timing.input_source == 0 && timing.camera == 1
                && timing.mode == motion_clock::Mode::Conserved
                && self.session.as_ref().is_some_and(|s| s.live && s.demo == 0)
            {
                DayView::Hand
            } else if timing.input_source == 4 && timing.mode == motion_clock::Mode::Target
                && timing.camera == 0 && self.session.as_ref().is_some_and(|s| s.live && s.demo == 10)
                && self.trial.as_ref().is_some_and(|t| t.tour258_timing() && t.live_timing())
            {
                DayView::Tour258
            } else if timing.input_source == 1 && timing.mode == motion_clock::Mode::Target
                && timing.camera == 0 && self.session.as_ref().is_some_and(|s| s.live && s.demo == 10)
                && self.trial.as_ref().is_some_and(|t| !t.tour258_timing() && t.wants_temporal())
            {
                DayView::Nora
            } else {
                DayView::Outside
            }
        };
        self.redraw = !self.gpu.draw(
            out,
            v,
            self.session.as_ref(),
            self.verify,
            self.trial.as_mut().filter(|_| fly),
            update.and_then(|u| u.drawable.as_deref()),
            trace.as_mut(),
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            lab_marker,
            #[cfg(skyarc_day_proof)]
            day_view,
        );
        if let Some(f) = trace { self.cadence.push(f); }
        if fly && self.ui.paused { self.cadence.boundary(); }
        if self.redraw && fly {
            if let Some(t) = self.trial.as_mut() {
                t.rejected();
            }
        }
        if !self.redraw {
            self.frames += 1
        }
        !self.redraw
    }
}

/// Dry thrust and closed throttle click; the latter lets a stopped aircraft
/// be parked without looking at the lever.
#[cfg(any(target_os = "ios", test))]
fn enters_detent(previous: Option<f32>, next: f32) -> bool {
    previous.is_some_and(|p| p != next && (next == 1.0 || next == 0.0))
}

#[test]
fn lever_feedback_requires_a_held_crossing() {
    let detent = ui::power_response(20., 120.);
    assert_eq!(detent, 1.);
    assert!(!enters_detent(None, detent));
    assert!(!enters_detent(Some(detent), detent));
    assert!(!enters_detent(Some(detent), 0.9));
    assert!(enters_detent(Some(0.9), detent));
    assert!(enters_detent(Some(1.2), detent));
    let idle = ui::power_response(116., 120.);
    assert_eq!(idle, 0.);
    assert!(enters_detent(Some(0.1), idle));
    assert!(!enters_detent(Some(idle), idle) && !enters_detent(None, idle));
    assert!(!enters_detent(Some(idle), 0.1));
}

/// Replay, restart and scene changes keep weather and visibility, as
/// `Session::reload` did on the 158 bridge. A new flight from the start
/// menu keeps the clear, weather-driven default.
fn restart(slot: &mut Option<Session>, next: Session) {
    match slot {
        Some(s) => s.reload(next),
        None => *slot = Some(next),
    }
}

/// 158 bridge: route-menu scenes start the original recording (`start_scene`,
/// with the landing lesson in ARCADE+); 开始飞行 and 进入飞行 fly live from
/// the start. The drone always flies its scene.
fn scene_aircraft(n: usize, drone: bool, replay: bool, arc49: bool) -> Session {
    if drone {
        return Session::quadcopter(n);
    }
    let profile = if !replay || n == 2 { sky_sim::Profile::Arcade } else { sky_sim::Profile::Legacy };
    Session::for_jet(n, !replay, profile, arc49)
}

#[cfg(test)]
fn scene_session(n: usize, drone: bool, replay: bool) -> Session {
    scene_aircraft(n, drone, replay, false)
}

/// Camera after choosing a route, as mobile.rs `controls` for a preset.
fn route_view(n: usize, drone: bool, view: u8) -> (u8, Vec2) {
    if drone {
        return (1, Vec2::ZERO);
    }
    let view = match n {
        15 => 0,
        11..=14 | 16..=19 => 1,
        _ if view >= 8 => 1,
        _ => view,
    };
    // 幕墙飞越 frames the west glass wall; the player can still orbit.
    let orbit = if n == 19 { Vec2::new(-1.11, -0.065) } else { Vec2::ZERO };
    (view, orbit)
}

/// Replay → hand flying in ARCADE+ (`Session::control(Event::None)`).
/// False when nothing changed hands, also for a crashed recording.
fn take_over(s: &mut Session) -> bool {
    if s.live || s.is_quad() {
        return false;
    }
    s.control(sky_sim::Event::None);
    s.live
}

fn take_over_if_held(s: &mut Session, input: PilotInput) {
    if input.keys != [0; 3] || input.throttle_rate != 0. || input.wheel_brake {
        take_over(s);
    }
}

/// A flight key pressed on a paused replay takes it over at once, as a touch
/// does. The flight stays paused. While it runs, `Client::tick` takes over from
/// the keys held in that frame. The names are those `Client::controls` reads.
fn key_takes_over(s: &mut Session, key: &str) -> bool {
    s.paused
        && matches!(
            key,
            "ArrowUp" | "ArrowDown" | "ArrowLeft" | "ArrowRight"
                | "KeyW" | "KeyS" | "KeyQ" | "KeyE" | "KeyB"
        )
        && take_over(s)
}

/// Lever setting for a jet the player is flying. A recording and a crashed
/// flight refuse it, so nothing is left behind for a later takeover.
fn set_throttle(s: &mut Session, value: f64) -> bool {
    if s.is_quad() || !s.live || s.crashed() {
        return false;
    }
    s.throttle_target = Some(value.clamp(0., 1.2));
    true
}

/// mobile.rs station field: only during a replay, 31 returns to tracking.
fn station_view(s: &Session, id: u8) -> Option<u8> {
    if s.live || s.is_quad() {
        return None;
    }
    if id == 31 {
        return Some(1);
    }
    s.stations().contains(&id).then_some(id)
}

/// `Settings::tap` on the Apple client: the same seat ray and targets.
fn cockpit_tap(s: &mut Session, orbit: Vec2, uv: Vec2, aspect: f32) -> bool {
    if s.is_quad() {
        return false;
    }
    let Some(ray) = camera::cockpit_ray(orbit, uv, aspect) else {
        return false;
    };
    match crate::panel::cockpit_hit(Vec3::ZERO, ray) {
        // Like the GEAR button: a recording at rest or at its last frame can
        // be taken over, a crashed one cannot.
        Some(4) if !s.crashed() => s.toggle_gear(),
        Some(id @ 0..=3) => s.panel.select(id),
        _ => return false,
    }
    true
}

#[cfg(test)]
#[test]
fn route_menu_replays_and_fly_stays_live() {
    use crate::session::DEMOS;
    use sky_sim::Profile;
    // 开始飞行 / 进入飞行 / 重新开始 stay live, as before.
    for id in [0, 15] {
        let s = scene_session(id, false, false);
        assert!(s.live && !s.is_quad() && s.demo == id);
        assert_eq!(s.profile(), Session::new(id, true).profile());
    }
    // Every menu route (presets 1–20) replays its recording.
    for n in 0..DEMOS.len() {
        let s = scene_session(n, false, true);
        assert!(!s.live && s.demo == n, "{n}");
        assert_eq!(s.profile(), if n == 2 { Profile::Arcade } else { Profile::Legacy });
    }
    // The 158 drone routes fly live.
    for id in ui::route_ids(true) {
        let q = scene_session(usize::from(id) - 1, true, true);
        assert!(q.is_quad() && q.live && q.demo + 1 == usize::from(id));
    }
    // Takeover once, then the handling button cycles as before.
    let mut s = scene_session(13, false, true);
    assert!(take_over(&mut s));
    assert!(s.live && s.profile() == Profile::Arcade);
    assert!(!take_over(&mut s));
    let mut q = scene_session(0, true, true);
    assert!(!take_over(&mut q));
    // Weather and visibility survive a route change and its replay.
    let mut slot = Some(scene_session(0, false, false));
    slot.as_mut().unwrap().set_weather(1);
    slot.as_mut().unwrap().visibility = 2;
    for n in [13, 13, 0] {
        restart(&mut slot, scene_session(n, false, true));
        let s = slot.as_ref().unwrap();
        assert_eq!((s.demo, s.weather, s.visibility), (n, 1, 2));
    }
}

#[cfg(test)]
#[test]
fn route_cameras_and_stations() {
    // mobile.rs preset cameras: cold start initial, scenic routes tracking.
    assert_eq!(route_view(15, false, 7), (0, Vec2::ZERO));
    assert_eq!(route_view(13, false, 0), (1, Vec2::ZERO));
    assert_eq!(route_view(0, false, 7), (7, Vec2::ZERO));
    assert_eq!(route_view(0, false, 9), (1, Vec2::ZERO));
    assert_eq!(route_view(19, false, 0), (1, Vec2::new(-1.11, -0.065)));
    assert_eq!(route_view(19, true, 7), (1, Vec2::ZERO));
    // Every named 158 station exists for its scene, only during replay.
    let mut named = 0;
    for route in 1..=crate::session::DEMOS.len() as u8 {
        let mut s = scene_session(usize::from(route) - 1, false, true);
        for &(id, _) in ui::stations(route) {
            assert_eq!(station_view(&s, id), Some(id), "route {route} station {id}");
            named += 1;
        }
        assert_eq!(station_view(&s, 31), Some(1));
        assert_eq!(station_view(&s, 7), None);
        take_over(&mut s);
        assert!(ui::stations(route).iter().all(|&(id, _)| station_view(&s, id).is_none()));
    }
    assert_eq!(named, 4 + 28 + 1 + 9 * 3 + 16);
}

#[cfg(test)]
#[test]
fn cockpit_screens_respond_to_taps() {
    let aspect = 667. / 375.;
    let orbit = Vec2::new(0., -0.37); // 仪表特写
    let mut s = scene_session(0, false, true);
    let at = |p: Vec3| camera::cockpit_uv(orbit, p, aspect);
    let before = s.panel;
    assert!(cockpit_tap(&mut s, orbit, at(Vec3::new(0., -0.297, -0.6125)), aspect));
    assert_eq!(s.panel.data, !before.data);
    assert!(cockpit_tap(&mut s, orbit, at(Vec3::new(0., -0.093, -0.6125)), aspect));
    assert_eq!(s.panel.dim, !before.dim);
    // Screen pages never take over the replay; open sky does nothing.
    assert!(!s.live);
    assert!(!cockpit_tap(&mut s, orbit, Vec2::new(0.5, 0.02), aspect));
    // The gear knob does, like the 158 lever.
    assert!(cockpit_tap(&mut s, orbit, at(Vec3::new(0., -0.409, -0.521)), aspect));
    assert!(s.live);
    // A reload keeps the cockpit pages (Session::reload contract).
    let panel = s.panel;
    let mut slot = Some(s);
    restart(&mut slot, scene_session(0, false, true));
    let s = slot.unwrap();
    assert_eq!((s.panel.data, s.panel.dim), (panel.data, panel.dim));
    // Drones have no cockpit.
    let mut q = scene_session(0, true, true);
    assert!(!cockpit_tap(&mut q, orbit, at(Vec3::new(0., -0.297, -0.6125)), aspect));
}

/// Every Apple path into the flight at the three ways a recording can end.
#[cfg(test)]
#[test]
fn ended_recordings_resume_but_a_crash_refuses_every_control() {
    use sky_sim::{End, Profile};
    let aspect = 667. / 375.;
    let orbit = Vec2::new(0., -0.37);
    let knob = camera::cockpit_uv(orbit, Vec3::new(0., -0.409, -0.521), aspect);
    let ended = |demo: usize, tick: u32, end: End| {
        let mut s = scene_session(demo, false, true);
        s.seek(tick);
        s.paused = true;
        assert!(s.finished() && !s.live && s.cur().end == end);
        s
    };
    // A recording that still plays never stores a lever setting.
    let mut s = scene_session(2, false, true);
    assert!(!set_throttle(&mut s, 0.5) && s.throttle_target.is_none());
    // Crashed: takeover, lever and gear knob all leave it untouched.
    let mut s = ended(6, 1157, End::Water);
    let before = s.cur().channels();
    assert!(!take_over(&mut s));
    assert!(!set_throttle(&mut s, 1.2));
    assert!(!cockpit_tap(&mut s, orbit, knob, aspect));
    assert!(!s.live && s.crashed() && s.events.is_empty() && s.throttle_target.is_none());
    assert_eq!(s.profile(), Profile::Legacy);
    assert_eq!(s.cur().channels(), before);
    // The loop starts a clean recording, which can be taken over again.
    s.paused = false;
    s.update(Duration::from_nanos(8_333_334), PilotInput::default());
    assert!(!s.live && s.cur().tick == 1 && s.throttle_target.is_none());
    assert!(take_over(&mut s) && s.live);
    assert!(set_throttle(&mut s, 2.) && s.throttle_target == Some(1.2));
    // On the runway and at the last recorded frame, both paths resume.
    for (demo, tick, end) in [(2, 3500, End::Landed), (0, 3600, End::Flying)] {
        let mut s = ended(demo, tick, end);
        assert!(cockpit_tap(&mut s, orbit, knob, aspect), "{end:?}");
        assert!(s.live && !s.finished() && s.events.len() == 1, "{end:?}");
        let mut s = ended(demo, tick, end);
        assert!(take_over(&mut s) && !take_over(&mut s), "{end:?}");
        assert!(set_throttle(&mut s, 0.) && !s.finished(), "{end:?}");
    }
    // A drone has no lever.
    assert!(!set_throttle(&mut scene_session(0, true, true), 0.5));
}

#[cfg(test)]
#[test]
fn held_replay_input_selects_live_timing_on_the_first_step() {
    let mut s = scene_session(0, false, true);
    let options = motion_clock::Options::default();
    let mut input = PilotInput::default();
    take_over_if_held(&mut s, input);
    assert!(!s.live);
    let tick = s.cur().tick;
    input.keys[0] = 1;
    take_over_if_held(&mut s, input);
    let timing = options.for_frame(true, true, s.live);
    assert_eq!((timing.mode, timing.camera), (motion_clock::Mode::Conserved, 1));
    assert_eq!(s.cur().tick, tick);
    assert!(s.events.is_empty());
}

/// Hardware flight keys on a paused replay: the same hand-over as a touch,
/// without starting the clock.
#[cfg(test)]
#[test]
fn flight_keys_take_over_a_paused_replay_but_not_a_crash() {
    use sky_sim::{End, Profile};
    const FLIGHT: [&str; 9] = [
        "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "KeyW", "KeyS", "KeyQ", "KeyE", "KeyB",
    ];
    let paused = |demo: usize, tick: u32, end: End| {
        let mut s = scene_session(demo, false, true);
        s.seek(tick);
        s.paused = true;
        assert!(!s.live && s.cur().end == end);
        s
    };
    // Stopped on the runway, at the last recorded frame, and in mid flight.
    for (demo, tick, end, keys) in [
        (2, 3500, End::Landed, &FLIGHT[4..6]),
        (0, 3600, End::Flying, &FLIGHT[4..6]),
        (0, 600, End::Flying, &FLIGHT[..]),
    ] {
        let ready = paused(demo, tick, end);
        let (state, at) = (ready.cur().state, ready.cur().tick);
        for &key in keys {
            let mut s = paused(demo, tick, end);
            assert!(key_takes_over(&mut s, key), "{key} {end:?}");
            assert!(s.live && !s.finished() && s.profile() == Profile::Arcade, "{key}");
            // Still paused, on the same frame, with no command queued.
            assert!(s.paused && s.events.is_empty() && s.throttle_target.is_none(), "{key}");
            s.update(Duration::from_millis(100), PilotInput::default());
            assert!(s.cur().tick == at && s.cur().state == state, "{key}");
            // The pilot's own paused flight is left alone.
            assert!(set_throttle(&mut s, 0.6));
            assert!(!key_takes_over(&mut s, key), "{key}");
            assert!(s.paused && s.throttle_target == Some(0.6), "{key}");
        }
        // Other bindings do not fly.
        let mut s = paused(demo, tick, end);
        for key in ["Space", "KeyR", "KeyV", "KeyT", "KeyM", "KeyA", "Escape", "ShiftLeft"] {
            assert!(!key_takes_over(&mut s, key) && !s.live && s.paused, "{key}");
        }
        // A running replay is left to the frame loop.
        s.paused = false;
        assert!(FLIGHT.iter().all(|key| !key_takes_over(&mut s, key)) && !s.live);
    }
    // In the water every key leaves the recording as it is.
    let mut s = paused(6, 1157, End::Water);
    let before = s.cur().channels();
    for key in FLIGHT {
        assert!(!key_takes_over(&mut s, key), "{key}");
    }
    assert!(!s.live && s.paused && s.crashed() && s.events.is_empty());
    assert!(s.throttle_target.is_none() && s.profile() == Profile::Legacy);
    assert_eq!(s.cur().channels(), before);
    // Drones are always flown by hand.
    let mut q = scene_session(0, true, true);
    q.paused = true;
    assert!(FLIGHT.iter().all(|key| !key_takes_over(&mut q, key)) && q.paused);
}

/// Resize, then more input before the next frame. `Client` reads the map notes
/// below HOME, so run this with HOME set to an empty folder.
#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "requires a Metal device and a scratch HOME"]
fn a_resize_drops_touches_and_old_buttons_at_once() {
    objc::rc::autoreleasepool(|| {
        let mut c = Client::new(metal::MetalLayer::new(), 1.);
        c.action(Action::Start);
        let layout = |c: &mut Client| {
            c.size = Vec2::new(800., 400.);
            c.hits = [(0., Action::Pause), (100., Action::Gear), (200., Action::Brake)]
                .map(|(x, action)| Hit { x, y: 0., w: 80., h: 80., action })
                .into();
        };
        layout(&mut c);
        assert!(set_throttle(c.session.as_mut().unwrap(), 0.7));
        c.pointer(1, 0, 240., 40.);
        assert!(c.ui.braking && c.controls().wheel_brake);
        // A layout pass at the same size keeps the held brake.
        c.resized(800., 400.);
        assert!(c.ui.braking && c.touch.len() == 1 && c.hits.len() == 3);
        // A new size lets go before any frame, and keeps the thrust. Going
        // straight back to the old size does not revive the old buttons.
        for (w, h) in [(400., 800.), (800., 400.)] {
            c.resized(w, h);
            assert!(!c.ui.braking && !c.controls().wheel_brake);
            for x in [40., 140., 240., 600.] {
                c.pointer(2, 0, x, 40.);
                assert!(c.touch.is_empty());
                c.pointer(2, 2, x, 40.);
            }
            let s = c.session.as_ref().unwrap();
            assert!(!s.paused && s.events.is_empty() && s.throttle_target == Some(0.7));
        }
        // The next frame lays out again and takes presses.
        c.tick(800., 400., 1., None);
        assert_eq!(c.size, Vec2::new(800., 400.));
        layout(&mut c);
        c.pointer(3, 0, 40., 40.);
        assert!(c.session.as_ref().unwrap().paused);
        c.gpu.drain();
    })
}

/// Stop, wait, roll and stop again on the lever alone, from a recording that
/// has landed. Brakes hold the aircraft at closed throttle.
#[cfg(test)]
#[test]
fn a_landed_recording_parks_and_rolls_on_the_lever() {
    let mut s = scene_session(2, false, true);
    s.seek(3500);
    assert!(take_over(&mut s));
    let run = |s: &mut Session, ticks: u32, brake: bool, done: fn(&Session) -> bool| {
        for _ in 0..ticks {
            s.tick(PilotInput { wheel_brake: brake, air_brake: brake, ..Default::default() });
            assert!(!s.finished(), "{:?}", s.cur().end);
            if done(s) {
                return true;
            }
        }
        false
    };
    for _ in 0..2 {
        assert!(set_throttle(&mut s, 0.));
        let stopped = |s: &Session| s.parked() && s.cur().extra[0] < 0.01;
        assert!(run(&mut s, 120 * 30, true, stopped), "never stopped");
        let at = (s.cur().state[0], s.cur().state[2]);
        assert!(!run(&mut s, 120 * 10, false, |s| !s.parked()), "let go by itself");
        assert_eq!((s.cur().state[0], s.cur().state[2]), at);
        assert!(set_throttle(&mut s, 0.6));
        assert!(run(&mut s, 120 * 20, false, |s| s.cur().extra[6] > 12.), "did not roll");
        assert!(!s.parked());
    }
}

/// H11/H12 CPU check: menu weather and visibility reach the simulation and
/// the frame inputs, and survive replay, restart and scene changes.
#[cfg(test)]
#[test]
fn weather_and_visibility_follow_the_flight() {
    let mut slot = None;
    restart(&mut slot, Session::new(0, true));
    let s = slot.as_mut().unwrap();
    // The original default stays clear with weather-driven fog.
    assert_eq!((s.weather, s.visibility, s.visibility_m()), (0, 0, 0.));
    s.set_weather(1);
    s.visibility = 3;
    // Scene change (掠海 → 冷启动), then replay of the same scene.
    for id in [15, 15, 0] {
        restart(&mut slot, Session::new(id, true));
        let s = slot.as_ref().unwrap();
        assert_eq!(s.demo, id);
        assert_eq!((s.weather, s.visibility_m()), (1, 3500.));
    }
    // The flight model sees the same level: gusts build up, then clear.
    let s = slot.as_mut().unwrap();
    // Sea run starts airborne; 1 s up and 1.25 s down stays in flight.
    assert_eq!(s.demo, 0);
    s.set_weather(2);
    for _ in 0..120 {
        s.tick(PilotInput::default());
    }
    assert_ne!(s.wind(), [0.; 3]);
    s.set_weather(0);
    for _ in 0..150 {
        s.tick(PilotInput::default());
    }
    assert_eq!(s.wind(), [0.; 3]);
    // Drone flights keep the setting across 返回起点 too.
    let mut drone = None;
    restart(&mut drone, Session::quadcopter(0));
    drone.as_mut().unwrap().set_weather(2);
    drone.as_mut().unwrap().visibility = 1;
    restart(&mut drone, Session::quadcopter(0));
    let d = drone.unwrap();
    assert_eq!((d.weather, d.visibility_m()), (2, 16000.));
}

/// Exercise the iOS scene budget and cloud sample count in host GPU tests.
/// Production builds always use their compiled target.
fn mobile_profile() -> bool {
    #[cfg(test)]
    if std::env::var_os("SKYARC_MOBILE_BUDGET").is_some() {
        return true;
    }
    cfg!(target_os = "ios")
}

// Explicit Mac Dev A/B replay. The packaged A1 renderer does not read this.
#[cfg(any(test, all(feature = "moire-dev", target_os = "macos")))]
fn reference_304() -> bool {
    static REFERENCE: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *REFERENCE.get_or_init(|| std::env::var("SKYARC_REFERENCE_BASE").as_deref() == Ok("1"))
}

#[cfg(any(test, all(feature = "moire-dev", target_os = "macos")))]
fn reference_houses() -> bool {
    static LEGACY: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *LEGACY.get_or_init(|| std::env::var("SKYARC_BASE_HOUSES").as_deref() == Ok("1"))
}
