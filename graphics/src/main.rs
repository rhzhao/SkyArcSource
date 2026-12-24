#![forbid(unsafe_code)]
use sky_arc::{capture, gpu, hud, session};
use sky_battle::{strike, Command, Kind};
mod battle_check;
mod battle_demo;
mod window_test;
use gpu::{Gpu, Renderer, Settings};
use session::Session;
use sky_sim::{Event, PilotInput, Profile};
use std::{collections::HashSet, sync::Arc, time::Instant};
use winit::{
    application::ApplicationHandler,
    dpi::LogicalSize,
    event::{ElementState, MouseButton, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop},
    keyboard::{KeyCode as Key, PhysicalKey},
    window::{Fullscreen, Window, WindowId},
};

use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender};
use std::time::Duration;
use winit::event_loop::EventLoopProxy;

// The OS window and the input callbacks stay on the event thread.
// Only the flight thread acquires, resizes and presents surface textures.
// Construct the Session there too: the opaque C aircraft never crosses threads.
enum Notice {
    Show,
    Resize(LogicalSize<u32>),
    Finished(std::thread::Result<()>),
}
struct Host {
    args: Vec<String>,
    window: Option<Arc<Window>>,
    output: EventLoopProxy<Notice>,
    input: Option<Sender<WindowEvent>>,
    /// The flight thread has saved the battle, or has ended without one.
    saved: Option<Receiver<()>>,
    visible: bool,
    closing: bool,
}
/// Longest wait for that save when the system ends the app.
const SAVE_WAIT: Duration = Duration::from_secs(3);
/// False when the flight thread gave no sign in time.
fn wait_saved(saved: &Receiver<()>, limit: Duration) -> bool {
    !matches!(saved.recv_timeout(limit), Err(RecvTimeoutError::Timeout))
}
struct Display {
    dirty: bool,
    destination: Option<(usize, u8)>,
    /// Where the demo's director stood in the last frame.
    filmed: Option<glam::Vec3>,
    hidden: bool,
    wanted: [u32; 2],
    #[cfg(not(target_os = "macos"))]
    window: Arc<Window>,
    gpu: Gpu,
    renderer: Option<Renderer>,
    period: gpu::TimeOfDay,
    hud: hud::Hud,
    dim: [u32; 2],
    last: Instant,
    stamp: Instant,
    drawn: u32,
    fps: u32,
}
struct Game {
    d: Option<Display>,
    s: Session,
    // The quad always flies live. Restore the jet lesson/replay when cycling back.
    previous_jet: Option<(bool, Profile)>,
    opt: Settings,
    keys: HashSet<Key>,
    hud: bool,
    fast: bool,
    drag: bool,
    press: [f64; 2],
    x: f64,
    y: f64,
    smoke: bool,
    soak: Option<window_test::WindowTest>,
    frames: u32,
    intervals: Vec<u128>,
    /// Message on the tactical display, until this battle time.
    notice: Option<(&'static str, f32)>,
    /// Keep ruins and burnt ground between sessions. Only the window turns this
    /// on: tests, checks, timed runs and the demo never touch the player's file.
    persistent: bool,
    /// Name of the last point given to Blue 2. The battle knows if it still counts.
    order: Option<hud::tactical::Order>,
    /// Key that asked to leave the battle, waiting for a second press.
    leaving: Option<(Key, f32)>,
    /// Option was let go a moment ago without completing a chord.
    option_up: Option<Instant>,
    chorded: bool,
}
/// The scenario over the bay, heading north. Same start as CLOUDS.
const BATTLE: usize = 10;
/// The runway start of the three minute demo.
const DEPARTURE: usize = 1;
/// Keys that replace the flight. During a battle they ask once first.
fn replaces_flight(k: Key) -> bool {
    use Key::*;
    matches!(
        k,
        F1 | Backquote | F5 | KeyU | F6 | BracketLeft | F7 | BracketRight | F8 | Backslash | F9
            | Quote | Digit1 | Digit2 | Digit3 | Digit4 | Digit5 | Digit6 | Digit7 | Digit8
            | Digit9 | KeyO | KeyY | KeyP
    )
}
/// World position of the demo's director camera, None while there is none.
/// Such a view is the same for every camera number.
fn filming(s: &Session) -> Option<glam::Vec3> {
    if !s.sortie_active() && !s.sortie_done() {
        return None;
    }
    let v = s.sample();
    let eye = v.camera(0, 0., 1.).0;
    (eye == v.camera(8, 0., 1.).0).then_some(v.p + eye)
}
/// Camera number for `Renderer::prime_view`. It loads the ground around the
/// aircraft below 8, and around the camera itself from 8.
fn priming(s: &Session, camera: u8) -> u8 {
    if filming(s).is_some() {
        8
    } else {
        camera
    }
}
/// A cut this long shows ground that has not been loaded yet.
const CUT: f32 = 300.;
/// One displayed frame of simulation, shared by the window and the check.
/// Edges stay queued until a step has run: a 120 Hz display has empty frames.
fn advance(s: &mut Session, elapsed: std::time::Duration, input: PilotInput, gun: bool) {
    // The demo flies itself. Nothing held on the keyboard may reach it.
    if s.sortie_active() || s.sortie_done() {
        s.update(elapsed, PilotInput::default());
        return;
    }
    let before = s.battle.as_mut().map(|b| {
        b.input.gun = gun;
        b.snap.time
    });
    s.update(elapsed, input);
    if let Some(b) = s.battle.as_mut() {
        if before != Some(b.snap.time) {
            b.input = Command {
                gun,
                ..Command::default()
            };
        }
    }
}
impl Game {
    fn new(args: &[String]) -> Self {
        let flags = |name: &str| args.iter().any(|v| v == name);
        let soak = args
            .iter()
            .position(|a| a == "--soak")
            .map(|i| window_test::WindowTest::new(args.get(i + 1).expect("--soak PATH")));
        let demo = flags("--battle-demo") && soak.is_none();
        let battle = flags("--battle") && soak.is_none() && !demo;
        let index = args
            .windows(2)
            .find(|a| a[0] == "--preset")
            .and_then(|a| a[1].parse::<usize>().ok())
            .filter(|n| (1..=sky_arc::session::DEMOS.len()).contains(n))
            .unwrap_or(if battle { BATTLE + 1 } else { 1 })
            - 1;
        let live = (flags("--live") || battle) && soak.is_none();
        let drone = flags("--drone") && soak.is_none();
        let mut s = if demo {
            Session::new(DEPARTURE, true)
        } else if drone {
            Session::quadcopter(index)
        } else {
            let mode = if live || index == 2 {
                Profile::Arcade
            } else {
                Profile::Legacy
            };
            Session::for_jet(index, live, mode, flags("--arc49"))
        };
        s.stop_at_end = soak.is_some();
        if battle {
            s.start_battle();
        }
        if demo {
            s.start_sortie();
        }
        Self {
            d: None,
            s,
            previous_jet: None,
            opt: Settings {
                time_of_day: if flags("--night") {
                    gpu::TimeOfDay::Night
                } else if flags("--sunset") || flags("--twilight") {
                    gpu::TimeOfDay::Sunset
                } else {
                    (flags("--day") || (battle || demo) && !flags("--dusk")).into()
                },
                look: if flags("--studio") { 0.32 } else { 0. },
                camera: if demo {
                    0
                } else if drone || flags("--studio") || flags("--follow") {
                    1
                } else if (flags("--chase") || battle) && !flags("--cockpit") {
                    0
                } else {
                    7
                },
                ..Default::default()
            },
            keys: HashSet::new(),
            hud: !flags("--clean"),
            fast: !flags("--quality"),
            drag: false,
            press: [0.; 2],
            x: 0.,
            y: 0.,
            smoke: flags("--smoke") && soak.is_none(),
            soak,
            frames: 0,
            intervals: Vec::new(),
            notice: None,
            persistent: false,
            order: None,
            leaving: None,
            option_up: None,
            chorded: false,
        }
    }
    fn down(&self, k: Key) -> bool {
        self.keys.contains(&k)
    }
    fn option_down(&self) -> bool {
        self.down(Key::AltLeft) || self.down(Key::AltRight)
    }
    fn gun(&self) -> bool {
        self.s.battle.is_some() && !self.s.paused && self.down(Key::Enter)
    }
    fn battle_time(&self) -> f32 {
        self.s.battle.as_ref().map_or(0., |b| b.snap.time)
    }
    fn say(&mut self, msg: &'static str) {
        self.notice = Some((msg, self.battle_time() + 2.));
    }
    fn message(&self) -> Option<&'static str> {
        self.notice
            .filter(|v| self.battle_time() < v.1)
            .map(|v| v.0)
    }
    /// The three minute demo is on screen, running or at its last frame.
    fn demo(&self) -> bool {
        self.s.sortie_active() || self.s.sortie_done()
    }
    /// The window keeps what the player destroys. Call once, before flying.
    fn persist(&mut self) {
        self.persistent = true;
        if self.s.battle.is_some() && !self.demo() {
            self.s.persistent_battle();
        }
    }
    /// Every battle that the player flies starts here. When it replaces another
    /// one, load the new Session first, so that the old battle has been saved.
    fn begin_battle(&mut self) {
        self.s.start_battle();
        if self.persistent && self.s.battle.is_some() {
            self.s.persistent_battle();
        }
        self.notice = None;
        self.leaving = None;
        self.order = None;
    }
    /// Swap in a flight with standard weather, not the settings of the last one.
    fn load(&mut self, next: Session) {
        self.s = next;
        self.settle();
        self.previous_jet = None;
        self.notice = None;
        self.leaving = None;
        self.order = None;
        self.opt.camera = 0;
        self.opt.center();
    }
    fn start_demo(&mut self) {
        let mut next = Session::new(DEPARTURE, true);
        next.start_sortie();
        self.load(next);
    }
    /// From the demo to the same 4v4 that opens with the app.
    fn leave_demo(&mut self) {
        self.load(Session::new(BATTLE, true));
        self.begin_battle();
    }
    fn demo_key(&mut self, k: Key) {
        match k {
            Key::Space if self.s.sortie_active() => self.s.paused = !self.s.paused,
            Key::KeyR => self.start_demo(),
            Key::Enter => self.leave_demo(),
            Key::KeyL => self.opt.time_of_day = self.opt.time_of_day.next(),
            Key::KeyH => self.hud = !self.hud,
            _ => {}
        }
    }
    /// Start a battle from the present position. Live Arc 07 only.
    fn engage(&mut self) {
        self.begin_battle();
        if self.s.battle.is_some() && self.opt.camera >= 8 {
            self.opt.camera = 0;
        }
    }
    /// True once the same key has been pressed twice within three seconds.
    fn confirm(&mut self, k: Key) -> bool {
        let now = self.battle_time();
        if self.leaving.take().is_some_and(|v| v.0 == k && now < v.1) {
            self.notice = None;
            return true;
        }
        self.leaving = Some((k, now + 3.));
        self.notice = Some(("PRESS AGAIN TO LEAVE THE BATTLE", now + 3.));
        false
    }
    /// Launch only with ammunition and a contact the player's Scope still holds.
    /// The battle engine checks the lock again.
    fn launch(&mut self, kind: Kind) {
        let Some(b) = self.s.battle.as_mut() else {
            return;
        };
        if let Some(msg) = hud::tactical::refusal(b, kind) {
            self.say(msg);
            return;
        }
        // A bomb only falls. A point left from an earlier key is not its business.
        b.input.aim = None;
        let mut straight = false;
        if kind == Kind::Ground {
            let me = b.snap.player().pose;
            b.input.aim = strike::designate(me, &b.snap.wards).map(|v| v.0);
            straight = b.input.aim.is_none();
        }
        b.input.launch = Some(kind);
        if straight {
            self.say("NO GROUND POINT   /   UNGUIDED");
        }
    }
    /// Send Blue 2 to whatever lies under the nose.
    fn send_wingman(&mut self) {
        let Some(b) = self.s.battle.as_mut() else {
            return;
        };
        if let Some(msg) = hud::tactical::wingman_refusal(b) {
            self.say(msg);
            return;
        }
        let Some((at, building)) = strike::designate(b.snap.player().pose, &b.snap.wards) else {
            self.say("POINT THE NOSE AT A TARGET");
            return;
        };
        b.assign_strike(Some(at));
        if b.strike_target().is_none() {
            self.say("BLUE 2   CANNOT ATTACK THERE");
            return;
        }
        self.order = Some(hud::tactical::Order { at, building });
        self.say("BLUE 2   ATTACKING");
    }
    fn recall_wingman(&mut self) {
        let Some(b) = self.s.battle.as_mut() else {
            return;
        };
        let had = b.strike_target().is_some();
        b.assign_strike(None);
        self.say(if had {
            "BLUE 2   REJOINING"
        } else {
            "BLUE 2   NO GROUND TARGET"
        });
    }
    /// Combat keys. Plain flight keys are never claimed: the additions are
    /// Tab, Enter and Delete, unused in live flight, and an Option layer.
    /// Returns true when the key belongs to the battle.
    fn combat(&mut self, k: Key) -> bool {
        use Key::*;
        let option = self.option_down();
        // A quick chord may let go of Option just before its key arrives. Do
        // not turn that into the throttle hold or a recorded route.
        let chord = option
            || self
                .option_up
                .is_some_and(|t| t.elapsed().as_millis() < 180);
        // Held, not just released: a plain D is the roll control.
        if option && k == KeyD {
            if self.s.battle.is_none() || self.confirm(k) {
                self.start_demo();
            }
            return true;
        }
        let Some(b) = self.s.battle.as_mut() else {
            if option && k == KeyB && self.s.live && !self.s.crashed() {
                self.engage();
                return self.s.battle.is_some();
            }
            return false;
        };
        let lost = b.snap.player().status != sky_battle::Status::Flying;
        let flying = !lost && !self.s.paused;
        match k {
            KeyR => {
                self.reload(Session::for_jet(
                    self.s.demo,
                    true,
                    self.s.profile(),
                    false,
                ));
                self.begin_battle();
            }
            KeyB if option => {
                if self.confirm(k) {
                    // Keep flying from here. A lost jet needs a fresh start.
                    if lost || self.s.crashed() {
                        self.reload(Session::for_jet(
                            self.s.demo,
                            true,
                            self.s.profile(),
                            false,
                        ));
                    }
                    self.s.exit_battle();
                    self.order = None;
                    // Nothing held for the fight may carry on afterwards.
                    self.keys.remove(&Enter);
                }
            }
            // A press from before the pause must not act after it.
            Space => {
                b.input = Command::default();
                return false;
            }
            Tab | Enter | Backspace => {
                if flying {
                    match k {
                        Tab if hud::tactical::hostiles(b).next().is_none() => {
                            self.say("NO CONTACTS")
                        }
                        Tab => b.input.next_target = true,
                        Backspace => {
                            b.input.flare = b.snap.player().flares > 0;
                            if !b.input.flare {
                                self.say("NO FLARES LEFT");
                            }
                        }
                        _ if b.snap.player().gun == 0 => self.say("GUN EMPTY"),
                        _ => {}
                    }
                }
            }
            Digit1 | Digit2 | Digit3 | Digit4 | Digit5 | Digit6 | KeyT if chord => {
                self.chorded = true;
                self.option_up = None;
                if flying {
                    match k {
                        Digit1 => self.launch(Kind::Radar),
                        Digit2 => self.launch(Kind::Infrared),
                        Digit3 => self.launch(Kind::Ground),
                        Digit4 => self.launch(Kind::Bomb),
                        Digit5 => self.send_wingman(),
                        Digit6 => self.recall_wingman(),
                        _ => b.input.toggle_radar = true,
                    }
                }
            }
            _ if replaces_flight(k) => return !self.confirm(k),
            _ => return false,
        }
        true
    }
    /// A new key press. Automatic repeats never get here.
    fn press(&mut self, k: Key) {
        if matches!(k, Key::AltLeft | Key::AltRight) && !self.option_down() {
            self.chorded = false;
            self.option_up = None;
        }
        self.keys.insert(k);
        // Option B is not the wheel brake, Option D is not a roll.
        let chord = matches!(k, Key::KeyB | Key::KeyD) && self.option_down();
        self.key(k);
        if chord {
            self.chorded = true;
            self.keys.remove(&k);
        }
    }
    fn release(&mut self, k: Key) {
        let held = self.option_down();
        self.keys.remove(&k);
        if held && !self.option_down() && !self.chorded {
            self.option_up = Some(Instant::now());
        }
    }
    /// The window lost the keyboard: their releases will never arrive.
    fn drop_keys(&mut self) {
        self.keys.clear();
        self.drag = false;
        self.option_up = None;
        if let Some(b) = self.s.battle.as_mut() {
            b.input = Command::default();
        }
    }
    fn input(&self) -> PilotInput {
        use Key::*;
        let down = |v| self.keys.contains(&v);
        let axis = |a, b| i8::from(down(a)) - i8::from(down(b));
        if self.s.is_quad() {
            return PilotInput {
                axes: [
                    (axis(KeyS, KeyW) + axis(ArrowDown, ArrowUp)).clamp(-1,1) as f64,
                    (axis(KeyD, KeyA) + axis(ArrowRight, ArrowLeft)).clamp(-1,1) as f64,
                    axis(KeyE, KeyQ) as f64,
                ],
                throttle_rate: (i8::from(down(ShiftLeft) || down(ShiftRight) || down(Equal))
                    - i8::from(down(ControlLeft) || down(ControlRight) || down(Minus))) as f64,
                ..Default::default()
            };
        }
        PilotInput {
            keys: [
                (axis(KeyS, KeyW) + axis(ArrowDown, ArrowUp)).clamp(-1, 1),
                (axis(KeyD, KeyA) + axis(ArrowRight, ArrowLeft)).clamp(-1, 1),
                axis(KeyE, KeyQ),
            ],
            throttle_rate: 0.45
                * (i8::from(down(ShiftLeft) || down(ShiftRight) || down(Equal))
                    - i8::from(down(ControlLeft) || down(ControlRight) || down(Minus)))
                    as f64,
            air_brake: down(KeyX),
            wheel_brake: down(KeyB),
            ..Default::default()
        }
    }
    fn reload(&mut self, next: Session) {
        self.s.reload(next);
        self.settle();
    }
    fn settle(&mut self) {
        self.keys.clear();
        self.drag = false;
        self.option_up = None;
        // A new vehicle can have a different spawn even at the same preset.
        // Prime that view before advancing the new simulation.
        if let Some(d) = self.d.as_mut() {
            d.destination = None;
        }
    }
    fn replay(&mut self, demo: usize, mode: Profile) {
        self.reload(Session::for_jet(demo, false, mode, self.s.is_arc49()));
    }
    fn next_vehicle(&mut self) {
        let demo = self.s.demo;
        let paused = self.s.paused && !self.s.finished();
        let next = if self.s.is_quad() {
            let (live, mode) = self.previous_jet.take().unwrap_or((true, Profile::Arcade));
            Session::for_jet(demo, live, mode, false)
        } else if cfg!(any()) && !self.s.is_arc49() {
            Session::for_jet(demo, self.s.live, self.s.profile(), true)
        } else {
            self.previous_jet = Some((self.s.live, self.s.profile()));
            Session::quadcopter(demo)
        };
        self.reload(next);
        self.s.paused = paused;
        self.opt.camera = 1;
        self.opt.center();
    }
    fn key(&mut self, k: Key) {
        use Key::*;
        if self.demo() {
            self.demo_key(k);
            return;
        }
        if self.combat(k) {
            return;
        }
        if matches!(k, F1 | Backquote) {
            self.next_vehicle();
            return;
        }
        if self.s.is_quad() {
            match k {
                KeyK | KeyC | KeyV | Digit0 => self.opt.toggle_exterior(),
                KeyR | KeyP => {
                    self.reload(Session::quadcopter(self.s.demo));
                    self.opt.center();
                }
                KeyZ => self.opt.center(),
                KeyH => self.hud = !self.hud,
                KeyL => self.opt.time_of_day = self.opt.time_of_day.next(),
                Space => self.s.paused = !self.s.paused,
                F2 | Comma => self.s.set_weather((self.s.weather+1)%3),
                F3 | Slash => self.s.rays = !self.s.rays,
                F4 | Semicolon => self.s.visibility = (self.s.visibility+1)%4,
                _ => {}
            }
            return;
        }
        let event = match k {
            KeyW | KeyS | KeyA | KeyD | KeyE | KeyQ | ArrowUp | ArrowDown | ArrowRight
            | ArrowLeft | ShiftLeft | ShiftRight | ControlLeft | ControlRight | Equal | Minus
            | KeyX | KeyB => Event::None,
            KeyG => {
                if self.s.cur().extra[12] > 0.5 {
                    Event::GearUp
                } else {
                    Event::GearDown
                }
            }
            KeyT => Event::ToggleHold,
            KeyJ => Event::ToggleBoost,
            KeyF => Event::ToggleSas,
            _ => {
                match k {
                    F2 | Comma => {
                        self.s.set_weather((self.s.weather + 1) % 3);
                    }
                    F4 | Semicolon => {
                        self.s.visibility = (self.s.visibility + 1) % 4;
                    }
                    F3 | Slash => {
                        self.s.rays = !self.s.rays;
                    }
                    F5 | KeyU | F6 | BracketLeft | F7 | BracketRight | F8 | Backslash | F9
                    | Quote => {
                        let (index, cam) = match k {
                            F5 | KeyU => (14, 1),
                            F6 | BracketLeft => (15, 0),
                            F7 | BracketRight => (16, 1),
                            F9 | Quote => (18, 1),
                            _ => (17, 1),
                        };
                        self.replay(index, Profile::Legacy);
                        self.opt.center();
                        self.opt.camera = cam;
                    }
                    Digit1 | Digit2 | Digit3 | Digit4 | Digit5 | Digit6 | Digit7 | Digit8 => {
                        let index = [Digit1, Digit2, Digit3, Digit4, Digit5, Digit6, Digit7]
                            .iter()
                            .position(|v| *v == k)
                            .unwrap_or(10);
                        let mode = if matches!(index, 1 | 2) {
                            Profile::Arcade
                        } else {
                            Profile::Legacy
                        };
                        self.replay(index, mode);
                        if self.opt.camera != 7 {
                            self.opt.camera = 0;
                        }
                        self.opt.center();
                    }
                    KeyM if !self.s.crashed() => self.s.switch_handling(),
                    KeyR => {
                        self.reload(Session::for_jet(
                            self.s.demo,
                            self.s.live,
                            self.s.profile(),
                            self.s.is_arc49(),
                        ));
                    }
                    KeyP => self.replay(self.s.demo, Profile::Legacy),
                    Space => self.s.paused = !self.s.paused,
                    KeyK | Digit0 => {
                        self.opt.camera = if self.opt.camera == 7 { 0 } else { 7 };
                        self.opt.orbit = 0.;
                        self.opt.look = 0.;
                    }
                    KeyY => {
                        self.replay(13, Profile::Legacy);
                        self.opt.center();
                        self.opt.camera = 1;
                    }
                    Digit9 | KeyO => {
                        let demo = if k == Digit9 { 11 } else { 12 };
                        self.replay(demo, Profile::Legacy);
                        self.opt.center();
                        self.opt.camera = 1;
                    }
                    Tab if !self.s.live => {
                        self.opt.camera = self.s.station(self.opt.camera);
                        self.opt.center();
                    }
                    KeyI => self.opt.panel.select(3),
                    KeyN => {
                        self.opt.center();
                        self.opt.camera = 7;
                        self.opt.look = -0.37;
                    }
                    KeyZ => {
                        self.opt.orbit = 0.;
                        self.opt.look = 0.;
                    }
                    KeyC | KeyV => {
                        self.opt.toggle_exterior();
                    }
                    KeyL => self.opt.time_of_day = self.opt.time_of_day.next(),
                    KeyH => self.hud = !self.hud,
                    Enter => self.s.control(Event::None),
                    Period if self.s.paused && !self.s.finished() => {
                        self.s.tick(self.input());
                        self.s.blend = 1.;
                    }
                    _ => {}
                }
                return;
            }
        };
        // Flight keys also resume a recording that has stopped on the runway
        // or reached its last frame, as Enter does. A crash needs a reset.
        if !self.s.crashed() {
            self.s.control(event);
        }
    }

    fn draw_frame(
        &mut self,
        input_rx: &Receiver<WindowEvent>,
        output: &EventLoopProxy<Notice>,
    ) -> bool {
        let d = self.d.as_mut().unwrap();
        if d.period != self.opt.time_of_day {
            drop(d.renderer.take());
            let _ = d.gpu.device.poll(wgpu::Maintain::Wait);
            d.period = self.opt.time_of_day;
            d.destination = None;
            let renderer = Renderer::for_vehicle(&d.gpu, d.dim, if self.fast { 1 } else { 4 }, d.period, self.s.is_quad());
            d.renderer = Some(renderer);
            d.last = Instant::now();
        }
        if d.dim != d.wanted {
            d.dim = d.wanted;
            d.gpu.resize(d.dim);
            d.renderer.as_mut().unwrap().resize(&d.gpu, d.dim);
        }
        let request = Instant::now();
        let frame = d.gpu.surface.as_ref().unwrap().get_current_texture();
        let acquired = Instant::now();
        // Consume input received while waiting for VSync. A resize drops
        // this obsolete drawable before reconfiguring the surface.
        for event in input_rx.try_iter() {
            if matches!(event, WindowEvent::CloseRequested) {
                return false;
            }
            self.handle(event);
        }
        let (input, gun, notice) = (self.input(), self.gun(), self.message());
        if self.opt.camera >= 8 && self.s.live {
            self.opt.camera = 0;
        }

        let d = self.d.as_mut().unwrap();
        if d.period != self.opt.time_of_day || d.dim != d.wanted || d.hidden {
            return true;
        }
        let destination = (self.s.demo, if self.opt.camera >= 8 { self.opt.camera } else { 0 });
        let loading = d.destination != Some(destination);
        if loading {
            d.renderer.as_ref().unwrap().prime_view(&d.gpu, &self.s, priming(&self.s, self.opt.camera));
        }
        let frame = match frame {
            Ok(v) => v,
            Err(wgpu::SurfaceError::OutOfMemory) => panic!("surface out of memory"),
            Err(wgpu::SurfaceError::Timeout) => return true,
            Err(_) => {
                d.gpu.resize(d.dim);
                return true;
            }
        };
        d.dirty = false;
        let now = Instant::now();
        if self.smoke && self.frames >= 15 {
            self.intervals.push((now - d.last).as_micros());
        }
        // The first drawable can block while the OS attaches the Metal layer.
        // Show step 1 through that handoff. Start real time at the next present.
        if self.frames >= 2 && !loading {
            advance(&mut self.s, now - d.last, input, gun);
        }
        d.destination = Some(destination);
        d.last = now;
        // A cut of the demo's director. Load its ground before drawing it, and
        // keep the time that takes out of the flight.
        let filmed = filming(&self.s);
        if let Some(eye) = filmed {
            if d.filmed.map_or(true, |v| v.distance(eye) > CUT) {
                d.renderer.as_ref().unwrap().prime_view(&d.gpu, &self.s, 8);
                d.last = Instant::now();
            }
        }
        d.filmed = filmed;
        let view = frame.texture.create_view(&Default::default());
        let mut e = d.gpu.device.create_command_encoder(&Default::default());
        d.hud.notice.set(notice);
        d.hud.order.set(self.order);
        let overlay = self
            .hud
            .then(|| d.hud.prepare(&d.gpu, &self.s, self.opt, (d.dim, d.fps)));
        d.renderer.as_ref().unwrap()
            .draw(&d.gpu, &mut e, &view, &self.s, self.opt, overlay);
        d.gpu.queue.submit(Some(e.finish()));
        let submitted = Instant::now();
        // On macOS winit 0.30 synchronously dispatches even the empty
        // pre-present hook to AppKit. Only other backends need this hook.
        #[cfg(not(target_os = "macos"))]
        d.window.pre_present_notify();
        frame.present();
        if self.frames < 2 {
            d.last = Instant::now();
        }
        if let Some(test) = &mut self.soak {
            if test.submitted(
                &self.s,
                d.dim,
                &d.gpu.name,
                [request, acquired, now, submitted],
            ) {
                test.streaming(&d.renderer.as_ref().unwrap().stats());
                return false;
            }
        }
        d.drawn += 1;
        let sec = (now - d.stamp).as_secs_f32();
        if sec > 0.67 {
            d.fps = (d.drawn as f32 / sec).round() as u32;
            d.drawn = 0;
            d.stamp = now;
        }
        self.frames += 1;
        if self.smoke {
            match self.frames {
                12 => self.key(Key::KeyK),
                28 => self.key(Key::KeyC),
                43 => self.key(Key::KeyL),
                48 | 56 => {
                    let size = if self.frames == 48 {
                        LogicalSize::new(920, 570)
                    } else {
                        LogicalSize::new(1120, 660)
                    };
                    let _ = output.send_event(Notice::Resize(size));
                }
                61 => {
                    self.key(Key::Digit2);
                    self.key(Key::Enter);
                    self.keys.insert(Key::Equal);
                }
                75 => self.key(Key::KeyM),
                86 => self.key(Key::KeyM),
                92 => {
                    self.key(Key::Digit1);
                    self.key(Key::Space);
                    self.key(Key::Period);
                }
                97 => self.key(Key::Space),
                150 => {
                    let d = self.d.as_ref().unwrap();
                    self.intervals.sort_unstable();
                    let n = self.intervals.len();
                    let avg = self.intervals.iter().sum::<u128>() as f64 / n as f64;
                    println!("PRESENTED {} frames at {:?} with {}. After warmup {} intervals avg {:.1} FPS median {} us p95 {} us",self.frames,d.dim,d.gpu.name,n,1e6/avg,self.intervals[n/2],self.intervals[n*95/100]);
                    return false;
                }
                _ => {}
            }
        }

        true
    }
    fn open(&mut self, _window: Arc<Window>, gpu: Gpu, dim: [u32; 2], start: Instant) {
        let renderer = Renderer::for_vehicle(&gpu, dim, if self.fast { 1 } else { 4 }, self.opt.time_of_day, self.s.is_quad());
        renderer.prime_view(&gpu, &self.s, self.opt.camera);
        let hud = hud::Hud::new(&gpu);
        {
            let target = gpu::attachment(
                &gpu.device,
                dim,
                gpu.format,
                1,
                wgpu::TextureUsages::empty(),
            );
            let view = target.create_view(&Default::default());
            let mut e = gpu.device.create_command_encoder(&Default::default());
            let overlay = Some(hud.prepare(&gpu, &self.s, self.opt, (dim, 0)));
            renderer.draw(&gpu, &mut e, &view, &self.s, self.opt, overlay);
            gpu.queue.submit(Some(e.finish()));
            let _ = gpu.device.poll(wgpu::Maintain::Wait);
        }
        eprintln!(
            "hidden initialization + offscreen warmup {:.2} ms",
            start.elapsed().as_secs_f64() * 1000.
        );
        self.d = Some(Display {
            dirty: true,
            destination: Some((self.s.demo, if self.opt.camera >= 8 { self.opt.camera } else { 0 })),
            filmed: None,
            hidden: false,
            wanted: dim,
            #[cfg(not(target_os = "macos"))]
            window: _window,
            gpu,
            renderer: Some(renderer),
            period: self.opt.time_of_day,
            hud,
            dim,
            last: Instant::now(),
            stamp: Instant::now(),
            drawn: 0,
            fps: 0,
        });
    }

    fn run(&mut self, input_rx: &Receiver<WindowEvent>, output: &EventLoopProxy<Notice>) {
        while let Ok(event) = input_rx.recv() {
            if matches!(event, WindowEvent::CloseRequested) {
                return;
            }
            self.handle(event);
            loop {
                for next in input_rx.try_iter() {
                    if matches!(next, WindowEvent::CloseRequested) {
                        return;
                    }
                    self.handle(next);
                }
                let d = self.d.as_ref().unwrap();
                if d.hidden
                    || d.wanted.contains(&0)
                    || (self.s.paused && !self.smoke && self.soak.is_none() && !d.dirty)
                {
                    break;
                }
                if !frame_scope(|| self.draw_frame(input_rx, output)) {
                    return;
                }
            }
        }
    }
    fn handle(&mut self, e: WindowEvent) {
        let demo = self.demo();
        let Some(d) = self.d.as_mut() else { return };
        if matches!(
            &e,
            WindowEvent::KeyboardInput { .. }
                | WindowEvent::MouseInput { .. }
                | WindowEvent::Resized(_)
                | WindowEvent::RedrawRequested
                | WindowEvent::Occluded(_)
                | WindowEvent::Focused(_)
        ) || self.drag
        {
            d.dirty = true;
            if self.s.paused {
                d.last = Instant::now();
            }
        }
        match e {
            WindowEvent::Occluded(hidden) if self.soak.is_none() && !self.smoke => {
                d.hidden = hidden;
                d.last = Instant::now();
                if hidden {
                    self.drop_keys();
                    if self.s.live {
                        self.s.paused = true
                    }
                }
            }
            WindowEvent::Focused(false) => {
                self.drop_keys();
                if self.s.live {
                    self.s.paused = true
                }
            }
            WindowEvent::Resized(sz) => d.wanted = [sz.width, sz.height],
            _ if self.soak.is_some() => {}
            WindowEvent::ModifiersChanged(m) => {
                for (key, pressed) in [
                    (Key::ShiftLeft, m.state().shift_key()),
                    (Key::ControlLeft, m.state().control_key()),
                ] {
                    if pressed {
                        self.keys.insert(key);
                        self.s.control(Event::None);
                    } else {
                        self.keys.remove(&key);
                    }
                }
                // Not a flight control: it never takes over a recording.
                if m.state().alt_key() {
                    if !self.option_down() {
                        self.press(Key::AltLeft);
                    }
                } else {
                    self.release(Key::AltLeft);
                    self.release(Key::AltRight);
                }
            }
            // Second button: the missile that suits the locked range.
            WindowEvent::MouseInput {
                state: ElementState::Pressed,
                button: MouseButton::Right,
                ..
            } if self.s.battle.is_some() && !self.s.paused && !demo => {
                match self.s.battle.as_ref().and_then(hud::tactical::best_missile) {
                    Some(kind) => self.launch(kind),
                    None => self.say("NO TARGET IN RANGE"),
                }
            }
            WindowEvent::MouseInput {
                state,
                button: MouseButton::Left,
                ..
            } => {
                if state == ElementState::Pressed {
                    // The demo has its own camera.
                    self.drag = !demo;
                    self.press = [self.x, self.y];
                } else {
                    if self.drag && (self.x - self.press[0]).hypot(self.y - self.press[1]) < 5. {
                        let [w, h] = d.dim.map(|v| v as f32);
                        let (x, y) = (self.x as f32 / w, self.y as f32 / h);
                        let used = self.opt.tap(&mut self.s, x, y, w / h);
                        let contact = (!used && self.hud && !self.s.paused)
                            .then(|| hud::tactical::pick(&self.s, self.opt, w / h, x, y))
                            .flatten();
                        if let (Some(b), Some(id)) = (self.s.battle.as_mut(), contact) {
                            b.input.select = Some(id);
                        }
                    }
                    self.drag = false;
                }
            }
            WindowEvent::CursorMoved { position, .. } => {
                if self.drag {
                    self.opt.pan_vehicle(self.s.is_quad(),
                        ((position.x - self.x) / d.dim[0] as f64 * std::f64::consts::TAU) as f32,
                        -((position.y - self.y) / d.dim[1] as f64 * 2.4) as f32,
                    );
                }
                self.y = position.y;
                self.x = position.x;
            }
            WindowEvent::KeyboardInput { event, .. } => {
                if let PhysicalKey::Code(k) = event.physical_key {
                    if event.state == ElementState::Released {
                        self.release(k);
                        return;
                    }
                    if event.repeat {
                        return;
                    }
                    self.press(k);
                }
            }
            _ => {}
        }
    }
}

fn frame_scope<T>(f: impl FnOnce() -> T) -> T {
    #[cfg(target_os = "macos")]
    {
        objc::rc::autoreleasepool(f)
    }
    #[cfg(not(target_os = "macos"))]
    {
        f()
    }
}

impl ApplicationHandler<Notice> for Host {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if self.window.is_some() {
            return;
        }
        let start = Instant::now();
        let attrs = Window::default_attributes()
            .with_visible(false)
            .with_title(concat!(
                "SkyArc   /   Dev   ",
                env!("CARGO_PKG_VERSION"),
                "   /   Build ",
                env!("SKYARC_DEV_BUILD")
            ))
            .with_inner_size(LogicalSize::new(1120, 660))
            .with_min_inner_size(LogicalSize::new(720, 420));
        let window = Arc::new(el.create_window(attrs).unwrap());
        let sz = window.inner_size();
        let dim = [sz.width.max(1), sz.height.max(1)];
        let gpu = pollster::block_on(Gpu::open(Some(window.clone()), dim));

        self.window = Some(window.clone());
        // Accept input only once the hidden window has warmed up.
        let (tx, rx) = channel();
        self.input = Some(tx);
        let (done, saved) = channel();
        self.saved = Some(saved);
        let args = std::mem::take(&mut self.args);
        let output = self.output.clone();
        std::thread::Builder::new()
            .name("skyarc-flight".into())
            .spawn(move || {
                let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                    let mut game = Game::new(&args);
                    if !game.smoke && game.soak.is_none() {
                        game.persist();
                    }
                    frame_scope(|| game.open(window, gpu, dim, start));
                    if output.send_event(Notice::Show).is_ok() {
                        game.run(&rx, &output);
                    }
                    // Save first, and say so before the slower GPU teardown.
                    // After a panic, dropping the battle saves and `done` closes.
                    if let Some(b) = game.s.battle.as_mut() {
                        b.checkpoint();
                    }
                    let _ = done.send(());
                }));
                let _ = output.send_event(Notice::Finished(result));
            })
            .expect("flight worker");
    }
    fn user_event(&mut self, el: &ActiveEventLoop, event: Notice) {
        let Some(window) = &self.window else {
            return;
        };
        match event {
            Notice::Show => {
                self.visible = true;
                window.set_visible(true);
                if let Some(tx) = &self.input {
                    let _ = tx.send(WindowEvent::Resized(window.inner_size()));
                }
            }
            Notice::Resize(size) => {
                let _ = window.request_inner_size(size);
            }
            Notice::Finished(Ok(())) => el.exit(),
            Notice::Finished(Err(payload)) => std::panic::resume_unwind(payload),
        }
    }
    fn window_event(&mut self, el: &ActiveEventLoop, _: WindowId, e: WindowEvent) {
        if let WindowEvent::KeyboardInput { event, .. } = &e {
            if event.state == ElementState::Pressed && !event.repeat {
                if let PhysicalKey::Code(key) = event.physical_key {
                    if key == Key::Escape {
                        // The same way out as the close button: the flight
                        // thread saves, then Finished ends the loop. A second
                        // press does not wait for a thread that is stuck.
                        match &self.input {
                            Some(tx) if self.visible && !self.closing => {
                                self.closing = true;
                                let _ = tx.send(WindowEvent::CloseRequested);
                            }
                            _ => el.exit(),
                        }
                        return;
                    }
                    if key == Key::F11 {
                        if let Some(w) = &self.window {
                            w.set_fullscreen(if w.fullscreen().is_some() {
                                None
                            } else {
                                Some(Fullscreen::Borderless(None))
                            });
                        }
                        return;
                    }
                }
            }
        }
        if !self.visible && !matches!(e, WindowEvent::CloseRequested) {
            return;
        }
        if let Some(tx) = &self.input {
            // The worker sends Finished after teardown, including on panic.
            let _ = tx.send(e);
        }
    }
    fn exiting(&mut self, _: &ActiveEventLoop) {
        if let Some(tx) = self.input.take() {
            let _ = tx.send(WindowEvent::CloseRequested);
        }
        // Command Q ends the process as soon as this returns. The flight thread
        // needs nothing from this one to finish its frame and save.
        if let Some(saved) = self.saved.take().filter(|_| self.visible) {
            if !wait_saved(&saved, SAVE_WAIT) {
                eprintln!("SkyArc: closed before the battle damage was saved");
            }
        }
    }
}
fn launch_args(mut args: Vec<String>) -> Result<Vec<String>, &'static str> {
    // Opening the Mac app goes straight to 4v4. Any other command is explicit.
    if args.is_empty() && cfg!(target_os = "macos") {
        args.push("--battle".into());
    }
    let has = |name: &str| args.iter().any(|v| v == name);
    let fight = [
        "--battle",
        "--battle-check",
        "--battle-demo",
        "--battle-demo-check",
    ];
    if fight.into_iter().any(has) {
        if has("--arc49") || has("--drone") || has("--solo") {
            return Err("a battle flies Arc 07 only, without --arc49, --drone or --solo");
        }
    }
    args.retain(|v| v != "--solo");
    if args.iter().any(|v| v == "--arc49") {
        if !cfg!(any()) {
            return Err("--arc49 requires a build with the arc49 feature");
        }
        if args.iter().any(|v| v == "--drone") {
            return Err("choose one aircraft with --arc49 or --drone");
        }
        // Keep the command, destination and optional width in their legacy slots
        // even when --arc49 precedes --shots or --video.
        args.retain(|v| v != "--arc49");
        args.push("--arc49".into());
    }
    Ok(args)
}
fn main() {
    let args = launch_args(std::env::args().skip(1).collect()).unwrap_or_else(|message| {
        eprintln!("SkyArc: {message}");
        std::process::exit(2)
    });
    #[cfg(target_os = "macos")]
    if let Some(i) = args.iter().position(|x| x == "--studio") {
        let path = args.get(i + 1).expect("missing studio plan");
        if let Err(e) = sky_arc::studio::load(path) {
            eprintln!("Studio: {e}");
            std::process::exit(2)
        }
        if let Some(i) = args.iter().position(|x| x == "--studio-shot") {
            let arc49 = args.iter().any(|v| v == "--arc49");
            let mut s = Session::for_jet(0, true, Profile::Arcade, arc49);
            let cap = capture::Capture::new([1500, 950], 4);
            for _ in 0..506 {
                s.tick(Default::default());
                assert!(!s.finished());
            }
            let opt = Settings {
                camera: 1,
                time_of_day: true.into(),
                look: 0.50,
                ..Default::default()
            };
            for _ in 0..4 {
                cap.render(&s, opt);
            }
            cap.shot(&s, opt, std::path::Path::new(&args[i + 1]));
            println!(
                "STUDIO SHOT tick={} position={:?}",
                s.cur().tick,
                s.sample().p
            );
            return;
        }
    }
    if args
        .first()
        .is_some_and(|x| x == "--shots" || x == "--video")
    {
        capture::run(&args);
        return;
    }
    type Check = fn(&std::path::Path, &[String]) -> bool;
    let checks: [(&str, Check); 2] = [
        ("--battle-check", battle_check::run),
        ("--battle-demo-check", battle_demo::run),
    ];
    for (name, check) in checks {
        let Some(i) = args.iter().position(|v| v == name) else {
            continue;
        };
        let Some(dir) = args.get(i + 1).filter(|v| !v.starts_with("--")) else {
            eprintln!("SkyArc: {name} needs an output directory");
            std::process::exit(2)
        };
        std::process::exit(i32::from(!check(dir.as_ref(), &args)));
    }

    let events = EventLoop::<Notice>::with_user_event().build().unwrap();
    let mut app = Host {
        window: None,
        input: None,
        saved: None,
        visible: false,
        closing: false,
        output: events.create_proxy(),
        args,
    };
    events.run_app(&mut app).unwrap();
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn aircraft_flags_keep_the_numbered_capture_command() {
        let shots = ["--shots", "out", "1280", "--fjord", "--only", "299"].map(String::from);
        assert_eq!(launch_args(shots.to_vec()).unwrap(), shots);
        let mut selected = shots.to_vec();
        selected.insert(0, "--arc49".into());
        let parsed = launch_args(selected);
        if cfg!(any()) {
            let args = parsed.unwrap();
            assert_eq!(&args[..shots.len()], &shots);
            assert_eq!(args.last().unwrap(), "--arc49");
        } else {
            assert!(parsed.is_err());
        }
        assert!(launch_args(["--drone", "--arc49"].map(String::from).to_vec()).is_err());
    }

    #[test]
    fn opening_the_mac_app_starts_a_battle_and_solo_is_unchanged() {
        let opened = launch_args(Vec::new()).unwrap();
        if cfg!(target_os = "macos") {
            assert_eq!(opened, ["--battle"]);
        }
        let app = Game::new(&["--battle".into()]);
        assert!(app.s.battle.is_some() && app.s.live && !app.s.is_arc49());
        assert_eq!((app.s.demo, app.opt.camera), (BATTLE, 0));
        assert!(app.opt.time_of_day.daylight());
        let solo = launch_args(vec!["--solo".into()]).unwrap();
        assert!(solo.is_empty());
        let app = Game::new(&solo);
        assert!(app.s.battle.is_none() && !app.s.live);
        assert_eq!((app.s.demo, app.opt.camera), (0, 7));
        for bad in ["--arc49", "--drone", "--solo"] {
            for mode in ["--battle", "--battle-demo", "--battle-demo-check"] {
                assert!(launch_args([mode, bad].map(String::from).to_vec()).is_err());
            }
        }
    }

    #[test]
    fn the_demo_is_one_chord_away_and_hands_back_a_fresh_battle() {
        for (light, time) in [
            ("--day", gpu::TimeOfDay::Day),
            ("--dusk", gpu::TimeOfDay::Dusk),
            ("--night", gpu::TimeOfDay::Night),
        ] {
            let app = Game::new(&["--battle-demo", light].map(String::from));
            assert!(app.demo() && app.s.sortie_active() && !app.persistent);
            assert_eq!((app.s.demo, app.opt.camera), (DEPARTURE, 0));
            assert_eq!(app.opt.time_of_day, time);
        }
        // Leaving a battle asks first. The chord never rolls the aircraft.
        let mut app = Game::new(&["--battle".into()]);
        app.s.set_weather(2);
        app.press(Key::AltLeft);
        app.press(Key::KeyD);
        assert!(!app.demo() && app.message().is_some() && app.input().keys == [0; 3]);
        app.press(Key::KeyD);
        assert!(app.demo() && app.keys.is_empty());
        assert_eq!((app.s.demo, app.s.weather), (DEPARTURE, 0));
        // Keys, buttons and flight controls stay out of the show.
        let (tick, queued) = (app.s.cur().tick, app.s.events.len());
        for k in [Key::KeyW, Key::KeyD, Key::Tab, Key::Digit2, Key::F1, Key::KeyP, Key::KeyC] {
            app.press(k);
        }
        assert!(app.demo() && app.s.cur().tick == tick && app.s.events.len() == queued);
        app.press(Key::Space);
        assert!(app.s.paused);
        app.press(Key::Space);
        for _ in 0..30 {
            let input = app.input();
            advance(&mut app.s, std::time::Duration::from_millis(10), input, true);
        }
        assert!(app.s.cur().tick > tick + 20 && !app.s.paused);
        app.press(Key::KeyR);
        assert!(app.demo() && app.s.cur().tick <= tick);
        app.press(Key::Enter);
        assert!(!app.demo() && app.s.battle.is_some() && app.s.live && !app.gun());
        assert_eq!((app.s.demo, app.opt.camera), (BATTLE, 0));
        assert!(!app.persistent);
        // A plain D right after Option is still the roll control.
        app.press(Key::AltLeft);
        app.release(Key::AltLeft);
        app.press(Key::KeyD);
        assert!(!app.demo() && app.input().keys == [0, 1, 0]);
    }

    #[test]
    fn closing_waits_for_the_save_but_not_for_ever() {
        let limit = Duration::from_millis(20);
        let (done, saved) = channel();
        assert!(!wait_saved(&saved, limit), "still flying");
        done.send(()).unwrap();
        assert!(wait_saved(&saved, limit));
        // The thread ended, by itself or in a panic.
        drop(done);
        assert!(wait_saved(&saved, limit));
    }

    #[test]
    fn the_directors_ground_is_loaded_and_nobody_elses() {
        let mut app = Game::new(&["--battle-demo".into()]);
        assert!(filming(&app.s).is_none() && priming(&app.s, 0) == 0, "takeoff");
        // 14 s: the first cut, to the AWACS.
        app.s.seek(14 * 120);
        let (eye, me) = (filming(&app.s).unwrap(), app.s.sample().p);
        assert!(eye.distance(me) > CUT && priming(&app.s, 0) == 8);
        let battle = Game::new(&["--battle".into()]);
        assert!(filming(&battle.s).is_none() && priming(&battle.s, 7) == 7);
    }

    #[test]
    fn ground_weapons_and_the_wingman_follow_the_nose() {
        let mut app = Game::new(&["--battle".into()]);
        let sent = |app: &Game| app.s.battle.as_ref().unwrap().input;
        let chord = |app: &mut Game, k: Key| {
            app.press(Key::AltLeft);
            app.press(k);
            app.release(k);
            app.release(Key::AltLeft);
        };
        // Nose down over the bay, so that there is a point below it.
        let b = app.s.battle.as_mut().unwrap();
        let me = b.snap.planes.iter_mut().find(|p| p.id == sky_battle::PLAYER).unwrap();
        me.pose.q *= glam::Quat::from_rotation_x(-0.9);
        chord(&mut app, Key::Digit4);
        assert_eq!(sent(&app).launch, Some(Kind::Bomb));
        assert!(sent(&app).aim.is_none() && app.s.demo == BATTLE);
        chord(&mut app, Key::Digit3);
        assert_eq!(sent(&app).launch, Some(Kind::Ground));
        assert!(sent(&app).aim.is_some_and(|p| p.is_finite()));
        chord(&mut app, Key::Digit5);
        let target = |app: &Game| app.s.battle.as_ref().unwrap().strike_target();
        assert!(target(&app).is_some() && app.order.map(|o| o.at) == target(&app));
        chord(&mut app, Key::Digit6);
        assert!(target(&app).is_none() && app.message() == Some("BLUE 2   REJOINING"));
        chord(&mut app, Key::Digit6);
        assert_eq!(app.message(), Some("BLUE 2   NO GROUND TARGET"));
        // Empty racks and a lost wingman are refused with a reason.
        let b = app.s.battle.as_mut().unwrap();
        b.input = Command::default();
        for p in b.snap.planes.iter_mut().take(2) {
            (p.ag, p.bombs) = (0, 0);
        }
        for k in [Key::Digit3, Key::Digit4, Key::Digit5] {
            app.notice = None;
            chord(&mut app, k);
            assert!(sent(&app).launch.is_none() && target(&app).is_none());
            assert!(app.message().is_some());
        }
    }

    #[test]
    fn combat_keys_are_single_edges_and_leave_flight_keys_alone() {
        let mut app = Game::new(&["--battle".into()]);
        let sent = |app: &Game| app.s.battle.as_ref().unwrap().input;
        let contacts = |app: &mut Game, on: bool| {
            let b = app.s.battle.as_mut().unwrap();
            if b.snap.plane(5).is_none() {
                b.snap.planes.push(sky_battle::Plane {
                    id: 5,
                    team: sky_battle::Team::Red,
                    ..Default::default()
                });
            }
            let track = sky_battle::Track {
                id: 5,
                ..Default::default()
            };
            b.scope.tracks = vec![track; usize::from(on)];
        };
        contacts(&mut app, false);
        app.press(Key::Tab);
        assert!(!sent(&app).next_target && app.message() == Some("NO CONTACTS"));
        contacts(&mut app, true);
        app.press(Key::Tab);
        app.press(Key::Backspace);
        assert!(sent(&app).next_target && sent(&app).flare);
        // T alone is still the throttle hold. Option T is the radar.
        app.press(Key::KeyT);
        assert!(!sent(&app).toggle_radar);
        assert_eq!(app.s.events.pop_back(), Some(Event::ToggleHold));
        app.press(Key::AltLeft);
        app.press(Key::KeyT);
        assert!(sent(&app).toggle_radar && app.s.events.is_empty());
        // An unlocked missile is refused, with a message.
        app.press(Key::Digit1);
        assert!(sent(&app).launch.is_none() && app.message().is_some());
        app.press(Key::Digit3);
        assert_eq!(sent(&app).launch, Some(Kind::Ground));
        assert_eq!(app.s.demo, BATTLE);
        app.keys.clear();
        // Nothing queues while paused, and the gun is a hold.
        app.s.battle.as_mut().unwrap().input = Command::default();
        app.press(Key::Enter);
        assert!(app.gun());
        app.press(Key::Space);
        app.press(Key::Tab);
        assert!(!app.gun() && !sent(&app).next_target);
        app.press(Key::Space);
        app.keys.remove(&Key::Enter);
        assert!(!app.gun());
        // All flight axes still arrive.
        app.keys.extend([Key::KeyS, Key::KeyD, Key::KeyQ, Key::KeyX, Key::ShiftLeft]);
        assert_eq!(app.input().keys, [1, 1, -1]);
        assert!(app.input().air_brake && app.input().throttle_rate > 0.);
    }

    #[test]
    fn a_sloppy_option_chord_and_a_lost_window_leave_nothing_behind() {
        let mut app = Game::new(&["--battle".into()]);
        let sent = |app: &Game| app.s.battle.as_ref().unwrap().input;
        // Option let go just before T: still the radar, never the throttle hold.
        app.press(Key::AltLeft);
        app.release(Key::AltLeft);
        app.press(Key::KeyT);
        assert!(sent(&app).toggle_radar && app.s.events.is_empty());
        app.release(Key::KeyT);
        // After a completed chord the next plain T is the throttle hold at once.
        app.press(Key::AltRight);
        app.press(Key::KeyT);
        app.release(Key::AltRight);
        app.release(Key::KeyT);
        app.press(Key::KeyT);
        assert_eq!(app.s.events.pop_back(), Some(Event::ToggleHold));
        // Unused edges do not survive a pause.
        app.press(Key::Space);
        assert!(app.s.paused && !sent(&app).toggle_radar);
        app.press(Key::Space);
        // Losing the window releases the gun, Option and every queued edge.
        app.press(Key::Backspace);
        app.keys.extend([Key::Enter, Key::AltLeft, Key::KeyB, Key::KeyW]);
        app.drop_keys();
        assert!(!sent(&app).flare && !app.gun() && !app.option_down());
        assert_eq!(app.input().keys, [0; 3]);
        assert!(!app.input().wheel_brake);
        // A held gun ends with the battle.
        app.press(Key::Enter);
        for _ in 0..2 {
            app.press(Key::AltLeft);
            app.press(Key::KeyB);
            app.release(Key::AltLeft);
            app.release(Key::KeyB);
        }
        assert!(app.s.battle.is_none() && app.s.live);
        assert!(app.keys.is_empty() && !app.input().wheel_brake);
    }

    #[test]
    fn leaving_a_battle_takes_two_presses_and_restart_takes_one() {
        let mut app = Game::new(&["--battle".into()]);
        app.press(Key::Digit2);
        assert!(app.s.battle.is_some() && app.message().is_some());
        // A different key starts its own question.
        app.press(Key::KeyO);
        assert!(app.s.battle.is_some());
        app.press(Key::KeyO);
        assert!(app.s.battle.is_none() && !app.s.live);
        assert_eq!(app.s.demo, 12);

        let mut app = Game::new(&["--battle".into()]);
        for _ in 0..40 {
            app.s.tick(Default::default());
        }
        app.press(Key::KeyR);
        assert!(app.s.battle.is_some() && app.s.live && app.s.cur().tick == 1);
        let at = app.s.sample().p;
        app.press(Key::AltLeft);
        app.press(Key::KeyB);
        app.press(Key::KeyB);
        assert!(app.s.battle.is_none() && app.s.live);
        assert_eq!(app.s.sample().p, at);
        assert!(!app.input().wheel_brake);
        app.press(Key::KeyB);
        assert!(app.s.battle.is_some());
    }

    #[test]
    fn cycle_aircraft_preserves_lesson_and_environment() {
        let mut app = Game::new(&["--preset", "3", "--night"].map(String::from));
        assert!(!app.s.is_quad() && !app.s.is_arc49() && !app.s.live);
        assert!(!app.s.sample().arc49);
        assert_eq!(app.s.profile(), Profile::Arcade);
        for key in [Key::Comma, Key::Slash, Key::Semicolon, Key::Space] {
            app.key(key);
        }
        app.keys.insert(Key::KeyE);
        app.drag = true;
        if cfg!(any()) {
            app.key(Key::F1);
            assert!(app.s.is_arc49() && !app.s.is_quad() && !app.s.live);
            assert!(app.s.sample().arc49);
            assert_eq!(app.s.profile(), Profile::Arcade);
        }
        app.key(Key::Backquote);
        assert!(app.s.is_quad() && !app.s.is_arc49() && app.s.paused);
        assert!(!app.s.sample().arc49);
        assert_eq!(app.opt.camera, 1);
        assert!(app.keys.is_empty() && !app.drag);
        app.key(Key::KeyP);
        assert!(app.s.is_quad());
        app.key(Key::F1);
        assert!(!app.s.is_quad() && !app.s.is_arc49() && !app.s.live);
        assert_eq!((app.s.demo, app.s.profile()), (2, Profile::Arcade));
        assert_eq!((app.s.weather, app.s.rays, app.s.visibility), (1, false, 1));
        assert_eq!(app.opt.time_of_day, gpu::TimeOfDay::Night);
    }

    #[cfg(any())]
    #[test]
    fn aircraft_cycle_matches_the_fjord_299_replay_pose() {
        let mut app = Game::new(&["--preset", "13", "--day"].map(String::from));
        app.s.seek(188);
        let stock = app.s.sample();
        assert!(!stock.arc49);
        app.key(Key::F1);
        app.s.seek(188);
        let selected = app.s.sample();
        assert!(selected.arc49);
        assert_eq!((app.s.demo, app.s.cur().tick), (12, 188));
        assert_eq!((selected.p, selected.q), (stock.p, stock.q));
        let (eye, projection) = selected.camera(4, -0.26, 16. / 9.);
        assert!(eye.is_finite() && projection.is_finite());
    }

    #[cfg(any())]
    #[test]
    fn arc49_survives_restart_replay_seek_and_scene_changes() {
        let mut app = Game::new(&["--arc49", "--preset", "14", "--live"].map(String::from));
        assert!(app.s.live && app.s.is_arc49());
        app.key(Key::KeyM);
        app.key(Key::KeyR);
        assert!(app.s.live && app.s.is_arc49());
        assert_eq!((app.s.demo, app.s.profile()), (13, Profile::Sim));
        app.key(Key::KeyP);
        assert!(!app.s.live && app.s.is_arc49());
        assert_eq!(app.s.profile(), Profile::Legacy);
        for (key, demo) in [
            (Key::Digit3, 2),
            (Key::Digit8, 10),
            (Key::Digit9, 11),
            (Key::KeyO, 12),
            (Key::F9, 18),
            (Key::KeyY, 13),
        ] {
            app.key(key);
            assert_eq!(app.s.demo, demo);
            assert!(!app.s.live && app.s.is_arc49());
            app.s.seek(6);
            app.s.seek(1);
            assert!(app.s.is_arc49() && app.s.sample().arc49);
        }
    }

    #[test]
    fn quad_keys_do_not_select_a_jet_or_cockpit() {
        let mut app = Game::new(&["--preset", "14", "--drone"].map(String::from));
        app.keys.extend([Key::KeyW, Key::KeyQ, Key::ShiftLeft]);
        assert_eq!(app.input().axes, [-1., 0., -1.]);
        assert_eq!(app.input().throttle_rate, 1.);
        for k in [Key::KeyN, Key::KeyG, Key::Digit3, Key::KeyR, Key::KeyC] { app.key(k); }
        assert!(app.s.is_quad());
        assert_eq!(app.opt.camera, 0);
    }
    #[test]
    fn launch_preset_selects_session_and_light_before_first_frame() {
        for (arg, time) in [
            ("--day", gpu::TimeOfDay::Day),
            ("--dusk", gpu::TimeOfDay::Dusk),
            ("--sunset", gpu::TimeOfDay::Sunset),
            ("--night", gpu::TimeOfDay::Night),
        ] {
            let app = Game::new(&["--preset", "14", arg, "--follow"].map(String::from));
            assert_eq!(app.s.demo, 13);
            assert_eq!(app.opt.time_of_day, time);
            assert_eq!(app.opt.camera, 1);
        }
    }
    #[test]
    fn landing_lesson_then_web_reset() {
        let mut app = Game::new(&[]);
        assert_eq!(app.opt.camera, 7);
        app.key(Key::Digit3);
        assert_eq!(app.s.profile(), sky_sim::Profile::Arcade);
        app.s.seek(3500);
        assert_eq!(app.s.cur().end, sky_sim::End::Landed);
        app.s.seek(1);
        assert_eq!(app.s.profile(), sky_sim::Profile::Arcade);
        app.key(Key::KeyP);
        assert_eq!(app.s.profile(), sky_sim::Profile::Legacy);
        app.key(Key::Digit8);
        assert_eq!(app.s.demo, 10);
        app.key(Key::KeyK);
        assert_eq!(app.opt.camera, 0);
        app.key(Key::Digit0);
        assert_eq!(app.opt.camera, 7);
    }
    #[test]
    fn keyboard_landing_stops_and_rolls_again_without_a_reset() {
        let mut app = Game::new(&["--preset", "3", "--live"].map(String::from));
        assert!(app.s.live && app.s.demo == 2);
        for i in 0..120 * 60 {
            if i == 470 {
                app.keys.extend([Key::ControlLeft, Key::KeyB, Key::KeyX]);
            }
            let input = app.input();
            app.s.tick(input);
            assert_eq!(app.s.cur().end, sky_sim::End::Flying);
            if app.s.parked() {
                break;
            }
        }
        assert!(app.s.parked());
        app.keys.clear();
        for _ in 0..1200 {
            app.s.tick(app.input());
        }
        assert!(app.s.parked() && !app.s.finished());
        // Pause and single step still work on the ground.
        let tick = app.s.cur().tick;
        app.key(Key::Space);
        app.key(Key::Period);
        app.key(Key::Space);
        assert!(!app.s.paused && app.s.cur().tick == tick + 1);
        app.key(Key::ShiftLeft);
        app.keys.insert(Key::ShiftLeft);
        for _ in 0..120 * 8 {
            app.s.tick(app.input());
        }
        assert!(!app.s.parked() && !app.s.finished());
        assert!(app.s.cur().extra[6] > 30.);
    }
    #[test]
    fn flight_keys_resume_an_ended_recording_but_not_a_crash() {
        use sky_sim::{End, Profile};
        for key in [
            Key::KeyW,
            Key::KeyB,
            Key::KeyG,
            Key::KeyJ,
            Key::KeyM,
            Key::Enter,
        ] {
            for (preset, tick, end) in [
                (Key::Digit3, 3500, End::Landed),
                (Key::Digit1, 3600, End::Flying), // last recorded frame
                (Key::Digit7, 1157, End::Water),
            ] {
                let mut app = Game::new(&[]);
                app.key(preset);
                app.s.seek(tick);
                app.s.paused = true;
                assert!(app.s.finished() && app.s.cur().end == end);
                let (before, mode) = (app.s.cur().state, app.s.profile());
                app.key(key);
                let name = format!("{key:?} {end:?}");
                assert_eq!(app.s.cur().state, before, "{name}");
                assert!(app.s.paused, "{name}");
                if end == End::Water {
                    assert!(!app.s.live && app.s.finished(), "{name}");
                    assert!(app.s.events.is_empty(), "{name}");
                    assert_eq!(app.s.profile(), mode, "{name}");
                    continue;
                }
                assert!(app.s.live && !app.s.finished(), "{name}");
                let expected = if key == Key::KeyM {
                    Profile::Sim
                } else {
                    Profile::Arcade
                };
                assert_eq!(app.s.profile(), expected, "{name}");
                let last = app.s.cur().tick;
                app.s.tick(Default::default());
                assert_eq!((app.s.cur().tick, app.s.cur().end), (last + 1, End::Flying));
            }
        }
    }
    #[test]
    fn waterfront_flyover_can_be_replayed_and_taken_over() {
        let mut app = Game::new(&[]);
        app.key(Key::KeyY);
        assert_eq!((app.s.demo, app.opt.camera), (13, 1));
        app.s.seek(821);
        assert_eq!(app.s.cur().end, sky_sim::End::Flying);
        app.key(Key::Enter);
        assert!(app.s.live);
        app.key(Key::KeyY);
        assert!(!app.s.live);
        assert_eq!(app.s.demo, 13);
    }

    #[test]
    fn console_shortcut_keeps_existing_controls() {
        let mut app = Game::new(&[]);
        app.key(Key::Digit9);
        assert_eq!((app.s.demo, app.opt.camera), (11, 1));
        app.key(Key::KeyO);
        assert_eq!((app.s.demo, app.opt.camera), (12, 1));
        app.key(Key::KeyN);
        assert_eq!(app.opt.camera, 7);
        assert!(!app.s.live && app.opt.look < -0.3);
        app.key(Key::KeyJ);
        assert_eq!(app.s.events.back(), Some(&Event::ToggleBoost));
    }
    #[test]
    fn observation_controls_replay_and_environment() {
        let mut app = Game::new(&[]);
        app.key(Key::Comma);
        app.key(Key::Slash);
        app.key(Key::Semicolon);
        app.key(Key::F4);
        for (route, demo, first) in [
            (Key::KeyU, 14, 8),
            (Key::BracketLeft, 15, 14),
            (Key::Backslash, 17, 10),
            (Key::Quote, 18, 18),
        ] {
            app.key(route);
            assert_eq!(app.s.visibility_m(), 8000.);
            assert_eq!((app.s.demo, app.s.weather, app.s.rays), (demo, 1, false));
            app.key(Key::Space);
            let tick = app.s.cur().tick;
            app.key(Key::Tab);
            assert_eq!(app.opt.camera, first);
            for _ in 0..app.s.stations().len() {
                app.key(Key::Tab);
            }
            assert_eq!((app.opt.camera, app.s.cur().tick), (0, tick));
            assert!(app.s.paused && !app.s.live);
        }
        app.key(Key::F7);
        assert_eq!(app.s.demo, 16);
        app.key(Key::F2);
        app.key(Key::F2);
        app.key(Key::F3);
        assert_eq!((app.s.weather, app.s.rays), (0, true));
    }

    #[test]
    fn keyboard_maps_and_pauses() {
        let mut app = Game::new(&[]);
        app.key(Key::KeyS);
        app.keys
            .extend([Key::KeyS, Key::KeyD, Key::KeyQ, Key::ShiftLeft]);
        assert!(app.s.live);
        assert_eq!(app.input().keys, [1, 1, -1]);
        assert_eq!(app.input().throttle_rate, 0.45);
        app.key(Key::Space);
        app.key(Key::Period);
        assert_eq!(app.s.cur().tick, 2);
        app.key(Key::KeyP);
        assert!(!app.s.live);
        assert_eq!(app.s.cur().tick, 1);
    }
}
