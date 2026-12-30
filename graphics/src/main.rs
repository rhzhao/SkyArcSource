#![forbid(unsafe_code)]
use sky_arc::{capture, gpu, hud, session};
mod window_test;
mod flight_limit;
mod direct;
#[cfg(not(feature = "apple-native"))]
mod dev_cadence;
use gpu::{FlightRenderer, Gpu, Settings};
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

use std::sync::mpsc::{channel, Receiver, Sender};
use winit::event_loop::EventLoopProxy;

// The OS window and the input callbacks stay on the event thread.
// Only the flight thread acquires, resizes and presents surface textures.
// Construct the Session there too: the opaque C aircraft never crosses threads.
enum Notice {
    Show,
    Resize(LogicalSize<u32>),
    Finished,
}
struct Host {
    args: Vec<String>,
    window: Option<Arc<Window>>,
    output: EventLoopProxy<Notice>,
    input: Option<Sender<WindowEvent>>,
    flight: Option<direct::Flight>,
    surface: std::sync::Weak<wgpu::Surface<'static>>,
    failed: bool,
    visible: bool,
    #[cfg(not(feature = "apple-native"))]
    cadence_monitor: Option<dev_cadence::Monitor>,
}
impl Host {
    // Query only a visible window, on the event thread. This supplies a
    // nominal reference, not a per-present display timestamp or VRR sample.
    #[cfg(not(feature = "apple-native"))]
    fn refresh_cadence_reference(&self) {
        if let (Some(reference), Some(window)) = (&self.cadence_monitor, &self.window) {
            reference.update(window.current_monitor().and_then(|m| m.refresh_rate_millihertz()));
        }
    }

    fn stop_input(&mut self) {
        if let Some(flight) = &self.flight {
            flight.request();
        }
        if let Some(tx) = self.input.take() {
            // Wake an idle, paused or occluded flight too.
            let _ = tx.send(WindowEvent::CloseRequested);
        }
    }
    fn request_close(&mut self, el: &ActiveEventLoop) {
        self.stop_input();
        // Keep pumping events until the joined worker posts Finished.
        if self.window.is_none() {
            el.exit();
        }
    }
    fn retire(&mut self) {
        self.stop_input();
        if let Some(flight) = self.flight.take() {
            let clean = flight.finish(|| {
                // Fatal timeout only. The worker may still own a drawable.
                // Do not run the final Window drop on that worker.
                std::mem::forget(self.window.take());
                std::mem::forget(self.surface.upgrade());
            });
            self.failed = !clean;
        }
    }
}
impl Drop for Host {
    fn drop(&mut self) {
        self.retire();
    }
}
struct Display {
    limit: flight_limit::Limit,
    dirty: bool,
    destination: Option<(usize, u8)>,
    hidden: bool,
    wanted: [u32; 2],
    #[cfg(not(target_os = "macos"))]
    window: Arc<Window>,
    gpu: Gpu,
    renderer: Option<FlightRenderer>,
    period: gpu::TimeOfDay,
    hud: hud::Hud,
    dim: [u32; 2],
    last: Instant,
    stamp: Instant,
    drawn: u32,
    fps: u32,
}

// The empty fence remains mandatory even after a failed flight. Its optional
// payload is allowed only for a healthy, retiring generation. Never submit
// from a destructor, a second queue, or the event-loop thread.
fn flight_observation(
    d: &Display,
    allowed: bool,
    stop: &direct::Stop,
) -> Option<(wgpu::CommandBuffer, gpu::B261Observation)> {
    if !allowed || stop.abandoned() || std::thread::panicking() {
        return None;
    }
    let renderer = d.renderer.as_ref()?;
    if !renderer.b261_needs_final_observation() {
        return None;
    }
    let mut e = d.gpu.device.create_command_encoder(&Default::default());
    let ticket = renderer.b261_observe(&d.gpu.device, &mut e, true);
    if !ticket.recorded() {
        return None;
    }
    let command = e.finish();
    if stop.abandoned() {
        return None;
    }
    Some((command, ticket))
}

struct Game {
    gpu_stalled: bool,
    b261_ready: bool,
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
    #[cfg(not(feature = "apple-native"))]
    cadence: Option<dev_cadence::Recorder>,
}
impl Game {
    fn new(args: &[String]) -> Self {
        let flags = |name: &str| args.iter().any(|v| v == name);
        let soak = args
            .iter()
            .position(|a| a == "--soak")
            .map(|i| window_test::WindowTest::new(args.get(i + 1).expect("--soak PATH")));
        let index = args
            .windows(2)
            .find(|a| a[0] == "--preset")
            .and_then(|a| a[1].parse::<usize>().ok())
            .filter(|n| (1..=sky_arc::session::DEMOS.len()).contains(n))
            .unwrap_or(1)
            - 1;
        let live = flags("--live") && soak.is_none();
        let drone = flags("--drone") && soak.is_none();
        let mut s = if drone {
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
                    flags("--day").into()
                },
                look: if flags("--studio") { 0.32 } else { 0. },
                camera: if drone || flags("--studio") || flags("--follow") {
                    1
                } else if flags("--chase") && !flags("--cockpit") {
                    0
                } else {
                    7
                },
                ..Default::default()
            },
            gpu_stalled: false,
            b261_ready: false,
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
            #[cfg(not(feature = "apple-native"))]
            cadence: None,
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
        #[cfg(not(feature = "apple-native"))]
        if let Some(log) = &mut self.cadence {
            log.events.reloaded = true;
        }
        self.keys.clear();
        self.drag = false;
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
        stop: &direct::Stop,
    ) -> bool {
        let d = self.d.as_mut().unwrap();
        if (d.period != self.opt.time_of_day || d.dim != d.wanted)
            && flight_limit::finish_observing(&d.gpu, "reconfigure", self.smoke, || {
                flight_observation(
                    d,
                    d.period != self.opt.time_of_day && self.b261_ready && !self.gpu_stalled,
                    stop,
                )
            }) != flight_limit::Drain::Complete
        {
            self.gpu_stalled = true;
            return false;
        }
        if stop.requested() { return false; }
        if d.period != self.opt.time_of_day {
            #[cfg(not(feature = "apple-native"))]
            if let Some(log) = &mut self.cadence {
                log.events.period_changed = true;
            }
            self.b261_ready = false;
            drop(d.renderer.take());
            d.period = self.opt.time_of_day;
            d.destination = None;
            let renderer = FlightRenderer::new(&d.gpu, d.dim, if self.fast { 1 } else { 4 }, d.period, self.s.is_quad());
            d.renderer = Some(renderer);
            d.last = Instant::now();
        }
        if stop.requested() { return false; }
        if d.dim != d.wanted {
            #[cfg(not(feature = "apple-native"))]
            if let Some(log) = &mut self.cadence {
                log.events.resized = true;
            }
            d.dim = d.wanted;
            d.gpu.resize(d.dim);
            d.renderer.as_mut().unwrap().resize(&d.gpu, d.dim);
        }
        // Keep the ordinary 1x flight loop free of callbacks. During
        // high-quality backpressure handle input before acquiring a drawable.
        if !self.fast && d.limit.full() {
            let start = Instant::now();
            loop {
                for event in input_rx.try_iter() {
                    if matches!(event, WindowEvent::CloseRequested) {
                        return false;
                    }
                    self.handle(event);
                }
                let d = self.d.as_ref().unwrap();
                if d.period != self.opt.time_of_day || d.dim != d.wanted || d.hidden {
                    return true;
                }
                let _ = d.gpu.device.poll(wgpu::Maintain::Poll);
                match flight_limit::wait(start, !d.limit.full()) {
                    Ok(true) => break,
                    Ok(false) => continue,
                    Err(()) => {
                        eprintln!("Flight GPU retirement timed out while waiting for a slot");
                        self.gpu_stalled = true;
                        return false;
                    }
                }
            }
        }
        let d = self.d.as_ref().unwrap();
        if stop.requested() { return false; }
        let request = Instant::now();
        let frame = d.gpu.surface.as_ref().unwrap().get_current_texture();
        // The loop may close before matching a pending surface error.
        if frame.is_err() { self.b261_ready = false; }
        let acquired = Instant::now();
        // Count failed acquisitions before any close or reconfigure can
        // discard the result. Retrying still follows the ordinary path.
        #[cfg(not(feature = "apple-native"))]
        if let (Err(error), Some(log)) = (&frame, &mut self.cadence) {
            match error {
                wgpu::SurfaceError::Timeout => log.events.timeouts += 1,
                wgpu::SurfaceError::OutOfMemory => {}
                _ => log.events.recoveries += 1,
            }
        }
        if stop.requested() { return false; }
        // Consume input received while waiting for VSync. A resize drops
        // this obsolete drawable before reconfiguring the surface.
        for event in input_rx.try_iter() {
            if matches!(event, WindowEvent::CloseRequested) {
                return false;
            }
            self.handle(event);
        }
        let input = self.input();
        if self.opt.camera >= 8 && self.s.live {
            self.opt.camera = 0;
        }

        let d = self.d.as_mut().unwrap();
        if d.period != self.opt.time_of_day || d.dim != d.wanted || d.hidden {
            #[cfg(not(feature = "apple-native"))]
            if let (Ok(_), Some(log)) = (&frame, &mut self.cadence) {
                log.events.discarded += 1;
            }
            return true;
        }
        let destination = (self.s.demo, if self.opt.camera >= 8 { self.opt.camera } else { 0 });
        let loading = d.destination != Some(destination);
        if loading {
            #[cfg(not(feature = "apple-native"))]
            if let Some(log) = &mut self.cadence {
                // Keep this event if the acquired surface turns out invalid.
                log.events.primed = true;
            }
            d.renderer.as_ref().unwrap().prime_view(&d.gpu, &self.s, self.opt.camera);
        }
        let frame = match frame {
            Ok(v) => v,
            Err(wgpu::SurfaceError::OutOfMemory) => panic!("surface out of memory"),
            Err(wgpu::SurfaceError::Timeout) => return true,
            Err(_) => {
                if !flight_limit::drain(&d.gpu, "recover", self.smoke) {
                    self.gpu_stalled = true;
                    return false;
                }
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
        #[cfg(not(feature = "apple-native"))]
        let update_elapsed = (self.frames >= 2 && !loading).then(|| now - d.last);
        if self.frames >= 2 && !loading {
            self.s.update(now - d.last, input);
        }
        d.destination = Some(destination);
        d.last = now;
        let view = frame.texture.create_view(&Default::default());
        let mut e = d.gpu.device.create_command_encoder(&Default::default());
        let overlay = self
            .hud
            .then(|| d.hud.prepare(&d.gpu, &self.s, self.opt, (d.dim, d.fps)));
        d.renderer.as_ref().unwrap()
            .draw(&d.gpu, &mut e, &view, &self.s, self.opt, overlay);
        if stop.requested() { return false; }
        let recovery = d.renderer.as_ref().unwrap().b261_observe(&d.gpu.device, &mut e, false);
        d.gpu.queue.submit(Some(e.finish()));
        recovery.submitted();
        if !self.fast {
            d.gpu.queue.on_submitted_work_done(d.limit.mark());
        }
        let submitted = Instant::now();
        // On macOS winit 0.30 synchronously dispatches even the empty
        // pre-present hook to AppKit. Only other backends need this hook.
        #[cfg(not(target_os = "macos"))]
        d.window.pre_present_notify();
        frame.present();
        #[cfg(not(feature = "apple-native"))]
        let returned = self.cadence.as_ref().map(|_| Instant::now());
        self.b261_ready = true;
        if self.frames < 2 {
            d.last = Instant::now();
        }
        #[cfg(not(feature = "apple-native"))]
        if let (Some(log), Some(returned)) = (&mut self.cadence, returned) {
            let scene = dev_cadence::Scene {
                update_elapsed,
                tick: self.s.cur().tick,
                blend: self.s.blend,
                paused: self.s.paused,
                live: self.s.live,
                aircraft: if self.s.is_quad() { "Quad" } else if self.s.is_arc49() { "Arc49" } else { "Arc07" },
                preset: self.s.demo + 1,
                route: self.s.route(),
                profile: match self.s.profile() {
                    Profile::Legacy => "Legacy",
                    Profile::Arcade => "Arcade",
                    Profile::Sim => "Sim",
                },
                camera: self.opt.camera,
                period: match d.period {
                    gpu::TimeOfDay::Day => "day",
                    gpu::TimeOfDay::Dusk => "dusk",
                    gpu::TimeOfDay::Sunset => "sunset",
                    gpu::TimeOfDay::Night => "night",
                },
                weather: self.s.weather,
                visibility: self.s.visibility,
                rays: self.s.rays,
                hud: self.hud,
                msaa: if self.fast { 1 } else { 4 },
                dim: d.dim,
                prime: loading,
            };
            log.frame([request, acquired, now, submitted, returned], scene);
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
    fn open(&mut self, _window: Arc<Window>, gpu: Gpu, dim: [u32; 2], start: Instant, stop: &direct::Stop) {
        let renderer = FlightRenderer::new(&gpu, dim, if self.fast { 1 } else { 4 }, self.opt.time_of_day, self.s.is_quad());
        let hud = hud::Hud::new(&gpu);
        // Own the device and renderer before warmup can submit to the queue.
        self.d = Some(Display {
            limit: flight_limit::Limit::default(),
            dirty: true,
            destination: Some((self.s.demo, if self.opt.camera >= 8 { self.opt.camera } else { 0 })),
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
        let d = self.d.as_ref().unwrap();
        let gpu = &d.gpu;
        let renderer = d.renderer.as_ref().unwrap();
        // Display now owns all uploads and the normal drain remains authoritative.
        if stop.requested() { return; }
        renderer.prime_view(gpu, &self.s, self.opt.camera);
        if stop.requested() { return; }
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
            let overlay = Some(d.hud.prepare(gpu, &self.s, self.opt, (dim, 0)));
            renderer.draw(gpu, &mut e, &view, &self.s, self.opt, overlay);
            if stop.requested() { return; }
            gpu.queue.submit(Some(e.finish()));
            renderer.b261_warmup_submitted();
            self.gpu_stalled = !flight_limit::drain(gpu, "warmup", self.smoke);
            self.b261_ready = !self.gpu_stalled;
        }
        eprintln!(
            "hidden initialization + offscreen warmup {:.2} ms",
            start.elapsed().as_secs_f64() * 1000.
        );
    }

    fn run(&mut self, input_rx: &Receiver<WindowEvent>, output: &EventLoopProxy<Notice>, stop: &direct::Stop) {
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
                    #[cfg(not(feature = "apple-native"))]
                    if let Some(log) = &mut self.cadence {
                        log.events.idle = if d.hidden {
                            "occluded"
                        } else if d.wanted.contains(&0) {
                            "zero_size"
                        } else {
                            "paused"
                        };
                    }
                    break;
                }
                if !frame_scope(|| self.draw_frame(input_rx, output, stop)) {
                    return;
                }
            }
        }
    }
    fn handle(&mut self, e: WindowEvent) {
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
        #[cfg(not(feature = "apple-native"))]
        if let Some(log) = &mut self.cadence {
            match &e {
                WindowEvent::Focused(focused) => log.events.focus(*focused),
                WindowEvent::Occluded(hidden) => log.events.occlude(*hidden),
                _ => {}
            }
        }
        match e {
            WindowEvent::Occluded(hidden) if self.soak.is_none() && !self.smoke => {
                d.hidden = hidden;
                d.last = Instant::now();
                if hidden {
                    self.keys.clear();
                    self.drag = false;
                    if self.s.live {
                        self.s.paused = true
                    }
                }
            }
            WindowEvent::Focused(false) => {
                self.keys.clear();
                self.drag = false;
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
            }
            WindowEvent::MouseInput {
                state,
                button: MouseButton::Left,
                ..
            } => {
                if state == ElementState::Pressed {
                    self.drag = true;
                    self.press = [self.x, self.y];
                } else {
                    if self.drag && (self.x - self.press[0]).hypot(self.y - self.press[1]) < 5. {
                        let [w, h] = d.dim.map(|v| v as f32);
                        self.opt
                            .tap(&mut self.s, self.x as f32 / w, self.y as f32 / h, w / h);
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
                        self.keys.remove(&k);
                        return;
                    }
                    if event.repeat {
                        return;
                    }
                    self.keys.insert(k);
                    self.key(k);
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
        #[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
        let gpu = pollster::block_on(Gpu::open_flight(Some(window.clone()), dim));
        #[cfg(not(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native")))))]
        let gpu = pollster::block_on(Gpu::open(Some(window.clone()), dim));

        self.window = Some(window.clone());
        // Accept input only once the hidden window has warmed up.
        let (tx, rx) = channel();
        self.input = Some(tx);
        let args = std::mem::take(&mut self.args);
        #[cfg(not(feature = "apple-native"))]
        let monitor = {
            self.cadence_monitor = dev_cadence::Monitor::for_args(&args);
            self.cadence_monitor.clone()
        };
        let output = self.output.clone();
        self.surface = Arc::downgrade(gpu.surface.as_ref().expect("window surface"));
        let notify = self.output.clone();
        self.flight = Some(direct::Flight::start(
                move |stop| {
                    if stop.requested() { return true; }
                    let mut game = Game::new(&args);
                    if stop.requested() { return true; }
                    // Complete GPU shutdown outside stack unwinding, even if a
                    // surface or the render loop failed. Preserve the failure.
                    let flight = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                        #[cfg(not(feature = "apple-native"))]
                        if let Some(monitor) = monitor {
                            let mode = gpu.config.as_ref()
                                .map(|cfg| format!("{:?}", cfg.present_mode))
                                .unwrap_or_default();
                            game.cadence = dev_cadence::Recorder::start(
                                env!("CARGO_PKG_VERSION"),
                                env!("SKYARC_DEV_BUILD"),
                                monitor,
                                &gpu.name,
                                &mode,
                            );
                        }
                        frame_scope(|| game.open(window, gpu, dim, start, &stop));
                        if !stop.requested() && !game.gpu_stalled && output.send_event(Notice::Show).is_ok() {
                            game.run(&rx, &output, &stop);
                        }
                    }));
                    // The renderer may have to be retained. Keep the logger
                    // outside ManuallyDrop so its bounded drain still runs.
                    #[cfg(not(feature = "apple-native"))]
                    let mut cadence_tail = game.cadence.take().map(|mut log| {
                        let aircraft = if game.s.is_quad() { "Quad" }
                            else if game.s.is_arc49() { "Arc49" } else { "Arc07" };
                        // Seal a known failure before drain. A normal exit
                        // needs the outcome of shutdown before it can be named.
                        let stats = if flight.is_ok() && !game.gpu_stalled && !stop.abandoned() {
                            game.d.as_ref().and_then(|d| d.renderer.as_ref())
                                .map(|renderer| renderer.stats()).unwrap_or_default()
                        } else {
                            let reason = if flight.is_err() { "flight_panic" }
                                else if game.gpu_stalled { "gpu_stalled" }
                                else { "abandoned" };
                            log.finish(reason, aircraft, String::new());
                            String::new()
                        };
                        (log, aircraft, stats)
                    });
                    // No display existed yet if renderer creation itself failed.
                    if game.d.is_none() {
                        if let Err(payload) = flight {
                            std::panic::resume_unwind(payload);
                        }
                        return false;
                    }
                    // Keep the session alive if the final poll itself panics.
                    // Metal draw commands can use unretained resource references.
                    let game = std::mem::ManuallyDrop::new(game);
                    if stop.abandoned() {
                        #[cfg(not(feature = "apple-native"))]
                        if let Some((log, aircraft, _)) = &mut cadence_tail {
                            log.finish("abandoned", *aircraft, String::new());
                        }
                        return false;
                    }
                    let clean = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                        frame_scope(|| {
                            let d = game.d.as_ref().unwrap();
                            // Always drain, including after an earlier timeout. Late
                            // retirement permits destruction but never counts as success.
                            use flight_limit::Drain;
                            let end = flight_limit::finish_observing(&d.gpu, "shutdown", game.smoke, || {
                                flight_observation(
                                    d,
                                    flight.is_ok() && !game.gpu_stalled && game.b261_ready,
                                    &stop,
                                )
                            });
                            if end == Drain::Pending || stop.abandoned() {
                                // Fatal, not a recoverable scene switch. Keep the device
                                // and its resources alive until this process exits.
                                eprintln!("Flight shutdown: pending GPU work, retaining session");
                                return false;
                            }
                            let ok = !game.gpu_stalled && end == Drain::Complete && d.limit.done();
                            let trace = game.smoke && ok && flight.is_ok();
                            let limited = !game.fast;
                            // Drop without unwinding. A device failure in Queue::drop
                            // is caught independently from the render loop.
                            drop(std::mem::ManuallyDrop::into_inner(game));
                            if trace {
                                eprintln!("Flight queue drained cap_active={limited} pending=0");
                            }
                            ok
                        })
                    }));
                    #[cfg(not(feature = "apple-native"))]
                    if let Some((mut log, aircraft, stats)) = cadence_tail {
                        let reason = match &clean {
                            Ok(true) => "loop_end",
                            Ok(false) => "shutdown_incomplete",
                            Err(_) => "shutdown_panic",
                        };
                        log.finish(reason, aircraft, stats);
                    }
                    // Preserve the original failure even if cleanup also failed.
                    match (flight, clean) {
                        (Err(first), Err(secondary)) => {
                            // Panic payloads can panic themselves when dropped.
                            std::mem::forget(secondary);
                            std::panic::resume_unwind(first)
                        }
                        (Err(first), _) | (_, Err(first)) => std::panic::resume_unwind(first),
                        (Ok(()), Ok(complete)) => complete,
                    }
                },
                move || { let _ = notify.send_event(Notice::Finished); },
        ));
    }
    fn user_event(&mut self, el: &ActiveEventLoop, event: Notice) {
        let Some(window) = &self.window else {
            return;
        };
        match event {
            Notice::Show | Notice::Resize(_) if self.input.is_none() => return,
            Notice::Show => {
                self.visible = true;
                window.set_visible(true);
                #[cfg(not(feature = "apple-native"))]
                self.refresh_cadence_reference();
                if let Some(tx) = &self.input {
                    let _ = tx.send(WindowEvent::Resized(window.inner_size()));
                }
            }
            Notice::Resize(size) => {
                let _ = window.request_inner_size(size);
            }
            Notice::Finished => el.exit(),
        }
    }
    fn window_event(&mut self, el: &ActiveEventLoop, _: WindowId, e: WindowEvent) {
        if matches!(e, WindowEvent::CloseRequested | WindowEvent::Destroyed) {
            self.request_close(el);
            return;
        }
        if let WindowEvent::KeyboardInput { event, .. } = &e {
            if event.state == ElementState::Pressed && !event.repeat {
                if let PhysicalKey::Code(key) = event.physical_key {
                    if key == Key::Escape {
                        self.request_close(el);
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
        if !self.visible {
            return;
        }
        #[cfg(not(feature = "apple-native"))]
        if matches!(&e, WindowEvent::Moved(_) | WindowEvent::ScaleFactorChanged { .. }
            | WindowEvent::Focused(true) | WindowEvent::Occluded(false) | WindowEvent::Resized(_))
        {
            self.refresh_cadence_reference();
        }
        if let Some(tx) = &self.input {
            // The worker sends Finished after teardown, including on panic.
            let _ = tx.send(e);
        }
    }
    fn exiting(&mut self, _: &ActiveEventLoop) {
        self.retire();
    }
}
fn launch_args(mut args: Vec<String>) -> Result<Vec<String>, &'static str> {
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
fn main() -> std::process::ExitCode {
    use std::process::ExitCode;
    let exe = std::env::current_exe().ok();
    let (args, bundled) = direct::args(exe.as_deref(), std::env::args().skip(1).collect());
    if bundled {
        eprintln!("SkyArc Dev: starting bundled chase flight");
    }
    let args = match launch_args(args) {
        Ok(args) => args,
        Err(message) => {
            eprintln!("SkyArc: {message}");
            return ExitCode::from(2);
        }
    };
    #[cfg(target_os = "macos")]
    if let Some(i) = args.iter().position(|x| x == "--studio") {
        let path = args.get(i + 1).expect("missing studio plan");
        if let Err(e) = sky_arc::studio::load(path) {
            eprintln!("Studio: {e}");
            return ExitCode::from(2);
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
            return ExitCode::SUCCESS;
        }
    }
    if args
        .first()
        .is_some_and(|x| x == "--shots" || x == "--video")
    {
        capture::run(&args);
        return ExitCode::SUCCESS;
    }

    let events = EventLoop::<Notice>::with_user_event().build().unwrap();
    let mut app = Host {
        window: None,
        input: None,
        flight: None,
        surface: std::sync::Weak::new(),
        failed: false,
        visible: false,
        #[cfg(not(feature = "apple-native"))]
        cadence_monitor: None,
        output: events.create_proxy(),
        args,
    };
    let result = events.run_app(&mut app);
    app.retire();
    if let Err(error) = result {
        eprintln!("SkyArc Dev: event loop failed: {error}");
        return ExitCode::FAILURE;
    }
    if app.failed { ExitCode::FAILURE } else { ExitCode::SUCCESS }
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
