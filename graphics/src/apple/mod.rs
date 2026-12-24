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
}
struct Hit {
    x: f32,
    y: f32,
    w: f32,
    h: f32,
    action: Action,
}
#[derive(Clone, Default)]
struct Ui {
    mode: u8,
    period: u8,
    quality: u8,
    rt: bool,
    fps: u32,
    alt: i32,
    speed: i32,
    heading: i32,
    throttle: i32,
    paused: bool,
    gear: bool,
    view: u8,
    tool: u8,
    count: usize,
    loading: bool,
    message: String,
    marks: Vec<(f32, f32, String)>,
    lines: Vec<(bool, Vec<(f32, f32)>)>,
    drone: bool,
    cold: bool,
}
struct Touch {
    start: Vec2,
    p: Vec2,
    action: Option<Action>,
    left: bool,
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
            self.touch.clear();
            self.points.clear();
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
                self.session = None;
                self.ui.mode = if a == Home { 0 } else { 1 };
                self.ui.paused = false;
                self.ui.tool = 0;
                self.preview = None;
                self.ui.message.clear();
            }
            Aircraft => self.ui.drone = !self.ui.drone,
            Cold => self.ui.cold = !self.ui.cold,
            Fly | Start | Reset => {
                let id = if self.ui.cold { 15 } else { 0 };
                self.session = Some(if self.ui.drone {
                    Session::quadcopter(id)
                } else {
                    Session::new(id, true)
                });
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
            Period(p) => self.ui.period = p,
            Quality => self.ui.quality = (self.ui.quality + 1) % 3,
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
                    self.last = Instant::now()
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
            let a = self
                .hits
                .iter()
                .rev()
                .find(|r| x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h)
                .map(|h| h.action);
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
            self.touch.insert(
                id,
                Touch {
                    start: p,
                    p,
                    action: a,
                    left: x < self.size.x / 2.,
                },
            );
            if let Some(a) = a {
                self.action(a)
            }
            return;
        }
        let Some(t) = self.touch.get_mut(&id) else {
            return;
        };
        let old = t.p;
        t.p = p;
        let delta = p - old;
        if t.action.is_some() {
            if phase >= 2 {
                self.touch.remove(&id);
            }
            return;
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
        for (&id, t) in &self.touch {
            let d = ((t.p - t.start) / 65.).clamp(Vec2::NEG_ONE, Vec2::ONE);
            match t.action {
                Some(Action::Brake) => {
                    i.wheel_brake = true;
                    i.air_brake = true
                }
                Some(Action::Up | Action::ThrottleUp) if self.ui.drone => i.throttle_rate = 1.,
                Some(Action::Down | Action::ThrottleDown) if self.ui.drone => i.throttle_rate = -1.,
                None if cfg!(target_os = "macos") && id == 2 => {}
                None if t.left && cfg!(target_os = "ios") => {
                    i.axes[2] = d.x.into();
                    i.throttle_rate = -f64::from(d.y)
                }
                None => {
                    i.axes[0] = d.y.into();
                    i.axes[1] = d.x.into()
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
        #[cfg(target_os = "macos")]
        let (w, h) = if self.trial.as_ref().is_some_and(|a| a.fixed) {
            (2853.0 / scale, 2007.0 / scale)
        } else {
            (w, h)
        };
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
            self.ui.alt = f.p.y.round() as i32;
            self.ui.speed = (f.v.length() * 3.6) as i32;
            self.ui.gear = f.act[3] > 0.1;
            let dir = f.q * Vec3::NEG_Z;
            self.ui.heading = dir.x.atan2(-dir.z).to_degrees().rem_euclid(360.) as i32;
            self.ui.throttle = (s.cur().extra[0] * 100.) as i32;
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
        if self.dirty || (fly || v.map) && (now - self.last_hud).as_millis() > 130 {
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

/// Exercise the iOS scene budget and cloud sample count in host GPU tests.
/// Production builds always use their compiled target.
fn mobile_profile() -> bool {
    #[cfg(target_os = "macos")]
    if std::env::var_os("ISO_MOBILE").is_some() {
        return true;
    }
    #[cfg(test)]
    if std::env::var_os("SKYARC_MOBILE_BUDGET").is_some() {
        return true;
    }
    cfg!(target_os = "ios")
}
