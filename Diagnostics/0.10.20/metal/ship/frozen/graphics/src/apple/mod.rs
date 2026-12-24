//! Apple client. The host only forwards events and lends its Metal layer.
#![allow(unexpected_cfgs)]
mod camera;
mod effects;
mod frame;
mod fx;
mod geometry;
mod host;
mod inputs;
mod instruments;
mod mirror_crop;
mod notes;
mod pipeline;
mod ray;
pub(crate) mod render;
#[cfg(all(test, target_os = "macos"))]
mod review;
mod route;
mod scene;
mod stages;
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
    Aircraft,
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
    Scene(bool),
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
    braking: bool,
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

struct Client {
    gpu: Renderer,
    ui: Ui,
    painter: instruments::Painter,
    hits: Vec<Hit>,
    cam: Camera,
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
    start: Instant,
    last: Instant,
    last_hud: Instant,
    last_fps: Instant,
    frames: u32,
    preview: Option<Instant>,
    toast: Option<Instant>,
}
impl Client {
    fn new(layer: metal::MetalLayer, scale: f32) -> Self {
        let now = Instant::now();
        let args: Vec<_> = std::env::args().collect();
        let arg = |name: &str| {
            args.windows(2)
                .find(|a| a[0] == name)
                .and_then(|a| a[1].parse::<u8>().ok())
        };
        let mut c = Self {
            gpu: Renderer::new(layer).expect("Apple Metal renderer"),
            painter: instruments::Painter::default(),
            ui: Ui {
                loading: true,
                quality: arg("--quality").unwrap_or(1).min(2),
                period: arg("--period").unwrap_or(0).min(3),
                drone: args.iter().any(|s| s == "--drone"),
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
            trial: trial::Trial::new(&args),
            tour: args.iter().any(|s| s == "--verify-tour").then_some(0),
            start: now,
            last: now,
            last_hud: now,
            last_fps: now,
            frames: 0,
            preview: None,
            toast: None,
        };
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
    fn active(&mut self, on: bool) {
        self.active = on;
        self.frames = 0;
        self.last_fps = Instant::now();
        if cfg!(target_os = "ios") {
            self.gpu.foreground(on);
        }
        self.last = Instant::now();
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
    fn action(&mut self, a: Action) {
        use Action::*;
        self.dirty = true;
        self.points.clear();
        match a {
            Home | Map => {
                self.release_controls();
                self.session = None;
                self.ui.mode = if a == Home { 0 } else { 1 };
                self.ui.paused = false;
                self.ui.flyout = 0;
                self.ui.clean = false;
                self.ui.tool = 0;
                self.ui.weather = 0;
                self.ui.range = 0;
                self.preview = None;
                self.ui.message.clear();
            }
            Aircraft => self.ui.drone = !self.ui.drone,
            Cold => self.ui.cold = !self.ui.cold,
            Fly | Start | Reset => {
                self.release_controls();
                self.ui.flyout = 0;
                self.ui.finished = false;
                let id = if self.ui.cold { 15 } else { 0 };
                let next = if self.ui.drone {
                    Session::quadcopter(id)
                } else {
                    Session::new(id, true)
                };
                restart(&mut self.session, next);
                if let Some(s) = &self.session {
                    self.ui.weather = s.weather;
                    self.ui.range = s.visibility;
                }
                self.ui.mode = 2;
                self.frames = 0;
                self.last_fps = Instant::now();
                self.ui.fps = 0;
                self.ui.paused = false;
                self.ui.view = if self.ui.drone { 1 } else { 0 };
                self.orbit = Vec2::ZERO;
                self.last = Instant::now();
                self.preview = None;
                self.ui.message.clear();
            }
            Period(p) => {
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
            Scene(cold) => {
                self.ui.cold = cold;
                self.action(Reset)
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
                if let Some(s) = self.session.as_mut() {
                    s.paused = !s.paused;
                    self.ui.paused = s.paused;
                    self.last = Instant::now();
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
                    if !s.is_quad() {
                        let t = s.throttle_target.unwrap_or(s.cur().extra[0]);
                        s.throttle_target =
                            Some((t + if a == ThrottleUp { 0.1 } else { -0.1 }).clamp(0., 1.2));
                    }
                }
            }
            _ => {}
        }
    }
    fn motion(&mut self) {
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
        if self.trial.is_some() {
            return;
        }
        let p = Vec2::new(x, y);
        if !p.is_finite() {
            return;
        }
        if phase == 0 {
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
                let (x, y) = ui::stick_response(p.x - start.x, p.y - start.y, d);
                self.ui.stick = Some([start.x, start.y, x * d * 0.31, y * d * 0.31]);
            }
            Some(Action::Quad(left)) => {
                let (x, y) = ui::stick_response(p.x - rx - rw * 0.5, p.y - ry - rh * 0.5, rw);
                self.ui.quad[usize::from(!left)] = [x * rw * 0.31, y * rw * 0.31];
            }
            Some(Action::Lever) => {
                let v = ui::power_response(p.y - ry, rh);
                #[cfg(target_os = "ios")]
                if enters_detent(self.ui.lever, v) {
                    host::throttle_click();
                }
                self.ui.lever = Some(v);
                if let Some(s) = self.session.as_mut().filter(|s| !s.is_quad()) {
                    // Released lever holds its setting.
                    s.throttle_target = Some(f64::from(v));
                }
            }
            Some(Action::Rudder) => self.ui.yaw = ui::yaw_response(p.x - rx, rw),
            Some(Action::Brake) => self.ui.braking = true,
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
            || self.ui.yaw != 0.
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
                    let (x, y) =
                        ui::stick_response(t.p.x - t.start.x, t.p.y - t.start.y, f32::from(d));
                    i.axes[0] = y.into();
                    i.axes[1] = x.into()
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
    fn tick(&mut self, w: f32, h: f32, scale: f32) {
        if w < 1. || h < 1. {
            return;
        }
        if cfg!(target_os = "ios") && !self.active {
            return;
        }
        let now = Instant::now();
        let dt = (now - self.last).min(Duration::from_millis(100));
        self.last = now;
        if self.gpu.poll() {
            self.dirty = true;
            self.ui.loading = !self.gpu.ready();
            self.last_fps = now;
            self.frames = 0;
            if self.gpu.failed {
                self.message("场景初始化失败，请重新启动".into())
            }
        }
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
                Aircraft,
                Start,
                View,
                Home,
                Aircraft,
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
            return;
        }
        if let Some(t) = self.trial.as_mut().filter(|_| self.gpu.ready()) {
            let Some(s) = self.session.as_mut() else {
                self.trial = None;
                return;
            };
            if !t.advance(s, now) {
                if t.finished(now) {
                    self.trial = None;
                    self.action(Action::Home);
                }
                return;
            }
            self.ui.period = t.period;
        }
        let input = self.controls();
        let out = [w, h].map(|x| (x * scale).round().clamp(1., 8192.) as u32);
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
                if input.throttle_rate != 0. {
                    s.throttle_target = None;
                }
                if self.trial.is_none() {
                    s.update(dt, input);
                }
                if self.ui.paused != s.paused {
                    self.ui.paused = s.paused;
                    self.dirty = true;
                }
            }
            let f = s.sample();
            let (eye, local) = camera::flight(&f, self.ui.view, self.orbit, w / h);
            let (eye, local) = self
                .trial
                .as_ref()
                .map_or((eye, local), |t| t.pose.camera(w / h));
            v.eye = eye;
            v.vp = local;
            v.pose = f;
            v.camera = self.ui.view;
            self.ui.flight_values(s.cur());
            self.ui.weather = s.weather;
            self.ui.range = s.visibility;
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
        if self.dirty || !fly {
            self.painter.invalidate();
        }
        if let Some(bitmap) = self.painter.take() {
            let before = Instant::now();
            self.hits = bitmap.hits;
            self.gpu.overlay(bitmap.size, &bitmap.data);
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
            if self.dirty || !fly || self.verify || !self.painter.request(&self.ui, dim, sc) {
                let before = Instant::now();
                let (data, hits) = ui::paint(&self.ui, dim[0] as usize, dim[1] as usize, sc);
                self.hits = hits;
                self.gpu.overlay(dim, &data);
                if let Some(t) = self.trial.as_mut() {
                    t.hud = before.elapsed().as_secs_f64() * 1e3;
                }
            }
            self.last_hud = now;
        }
        self.dirty = false;
        self.redraw = !self.gpu.draw(
            out,
            v,
            self.session.as_ref(),
            self.verify,
            self.trial.as_mut().filter(|_| fly),
        );
        if self.redraw && fly {
            if let Some(t) = self.trial.as_mut() {
                t.rejected();
            }
        }
        if !self.redraw {
            self.frames += 1
        }
    }
}

#[cfg(any(target_os = "ios", test))]
fn enters_detent(previous: Option<f32>, next: f32) -> bool {
    previous.is_some_and(|p| p != 1.0 && next == 1.0)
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
