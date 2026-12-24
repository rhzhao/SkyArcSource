#![forbid(unsafe_code)]
use sky_arc::{capture, gpu, hud, session};
mod window_test;
use gpu::{Gpu, Renderer, Settings};
use session::Session;
use sky_sim::{Event, PilotInput};
use std::{collections::HashSet, sync::Arc, time::Instant};
use winit::{
    application::ApplicationHandler,
    dpi::LogicalSize,
    event::{ElementState, MouseButton, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop},
    keyboard::{KeyCode as Key, PhysicalKey},
    window::{Fullscreen, Window, WindowId},
};

// A Metal drawable can take much longer than a refresh to become
// available. Keep input, focus, resize and close events on the main thread.
struct Ready {
    request: Instant,
    acquired: Instant,
    frame: Result<wgpu::SurfaceTexture, wgpu::SurfaceError>,
}
struct Display {
    acquire: std::sync::mpsc::SyncSender<()>,
    pending: bool,
    dirty: bool,
    hidden: bool,
    wanted: [u32; 2],
    window: Arc<Window>,
    gpu: Gpu,
    renderer: Renderer,
    hud: hud::Hud,
    dim: [u32; 2],
    last: Instant,
    stamp: Instant,
    drawn: u32,
    fps: u32,
}
struct Game {
    events: Option<winit::event_loop::EventLoopProxy<Ready>>,
    d: Option<Display>,
    s: Session,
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
}
impl Game {
    fn new(args: &[String]) -> Self {
        let flags = |name: &str| args.iter().any(|v| v == name);
        let soak = args
            .iter()
            .position(|a| a == "--soak")
            .map(|i| window_test::WindowTest::new(args.get(i + 1).expect("--soak PATH")));
        let mut s = Session::new(0, flags("--live") && soak.is_none());
        s.stop_at_end = soak.is_some();
        Self {
            d: None,
            events: None,
            s,
            opt: Settings {
                day: flags("--day"),
                camera: if flags("--chase") && !flags("--cockpit") {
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
        }
    }
    fn input(&self) -> PilotInput {
        use Key::*;
        let down = |v| self.keys.contains(&v);
        let axis = |a, b| i8::from(down(a)) - i8::from(down(b));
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
    fn key(&mut self, k: Key) {
        use Key::*;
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
                    Digit1 | Digit2 | Digit3 | Digit4 | Digit5 | Digit6 | Digit7 | Digit8 => {
                        let index = [Digit1, Digit2, Digit3, Digit4, Digit5, Digit6, Digit7]
                            .iter()
                            .position(|v| *v == k)
                            .unwrap_or(10);
                        self.s = if matches!(index, 1 | 2) {
                            Session::with_profile(index, false, sky_sim::Profile::Arcade)
                        } else {
                            Session::new(index, false)
                        };
                        self.keys.clear();
                        if self.opt.camera != 7 {
                            self.opt.camera = 0;
                        }
                        self.opt.look = 0.;
                        self.opt.orbit = 0.;
                    }
                    KeyM if !self.s.finished() => self.s.switch_handling(),
                    KeyR => {
                        let m = self.s.profile();
                        self.s = Session::with_profile(self.s.demo, self.s.live, m);
                        self.keys.clear()
                    }
                    KeyP => {
                        self.s = Session::new(self.s.demo, false);
                        self.keys.clear()
                    }
                    Space => self.s.paused = !self.s.paused,
                    KeyK | Digit0 => {
                        self.opt.camera = if self.opt.camera == 7 { 0 } else { 7 };
                        self.opt.orbit = 0.;
                        self.opt.look = 0.;
                    }
                    KeyY => {
                        self.s = Session::new(13, false);
                        self.keys.clear();
                        self.opt.center();
                        self.opt.camera = 3;
                    }
                    Digit9 | KeyO => {
                        let demo = if k == Digit9 { 11 } else { 12 };
                        self.s = Session::new(demo, false);
                        self.keys.clear();
                        self.opt.center();
                        self.opt.camera = if demo == 11 { 2 } else { 1 };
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
                        self.opt.camera = (self.opt.camera + 1) % 5;
                        self.opt.orbit = 0.;
                    }
                    KeyL => self.opt.day = !self.opt.day,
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
        if !self.s.finished() {
            self.s.control(event);
        }
    }
    fn render(&mut self, el: &ActiveEventLoop, ready: Ready) {
        // AppKit can deliver a queued redraw after the final present.
        if el.exiting() {
            return;
        }
        let input = self.input();
        let Some(d) = self.d.as_mut() else { return };
        d.pending = false;
        // The old texture is dropped before about_to_wait reconfigures.
        if d.dim != d.wanted || d.hidden {
            return;
        }
        let Ready {
            request,
            acquired,
            frame,
        } = ready;
        let frame = match frame {
            Ok(v) => v,
            Err(wgpu::SurfaceError::OutOfMemory) => {
                el.exit();
                return;
            }
            Err(wgpu::SurfaceError::Timeout) => return,
            Err(_) => {
                d.gpu.resize(d.dim);
                return;
            }
        };
        d.dirty = false;
        let now = Instant::now();
        if self.smoke && self.frames >= 15 {
            self.intervals.push((now - d.last).as_micros());
        }
        // The first drawable can block while the OS attaches the Metal layer.
        // Show step 1 through that handoff. Start real time at the next present.
        if self.frames >= 2 {
            self.s.update(now - d.last, input);
        }
        d.last = now;
        let view = frame.texture.create_view(&Default::default());
        let mut e = d.gpu.device.create_command_encoder(&Default::default());
        let overlay = self
            .hud
            .then(|| d.hud.prepare(&d.gpu, &self.s, self.opt, (d.dim, d.fps)));
        d.renderer
            .draw(&d.gpu, &mut e, &view, &self.s, self.opt, overlay);
        d.gpu.queue.submit(Some(e.finish()));
        let submitted = Instant::now();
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
                test.streaming(&d.renderer.stats());
                el.exit();
                return;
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
                    let _ = d.window.request_inner_size(size);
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
                    el.exit();
                }
                _ => {}
            }
        }
    }
}
impl ApplicationHandler<Ready> for Game {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if self.d.is_some() {
            return;
        }
        let start = Instant::now();
        let attrs = Window::default_attributes()
            .with_visible(false)
            .with_title("SkyArc   /   Flight Lab   0.9.4")
            .with_inner_size(LogicalSize::new(1120, 660))
            .with_min_inner_size(LogicalSize::new(720, 420));
        let window = Arc::new(el.create_window(attrs).unwrap());
        let sz = window.inner_size();
        let dim = [sz.width.max(1), sz.height.max(1)];
        let gpu = pollster::block_on(Gpu::open(Some(window.clone()), dim));
        let renderer = Renderer::new(&gpu, dim, if self.fast { 1 } else { 4 });
        let hud = hud::Hud::new(&gpu);
        renderer.prime(&gpu, &self.s);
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
        window.set_visible(true);
        let (acquire, requests) = std::sync::mpsc::sync_channel(1);
        let surface = gpu.surface.as_ref().unwrap().clone();
        let events = self.events.as_ref().unwrap().clone();
        std::thread::Builder::new()
            .name("skyarc-drawable".into())
            .spawn(move || {
                while requests.recv().is_ok() {
                    let request = Instant::now();
                    let frame = surface.get_current_texture();
                    let acquired = Instant::now();
                    if events
                        .send_event(Ready {
                            request,
                            acquired,
                            frame,
                        })
                        .is_err()
                    {
                        break;
                    }
                }
            })
            .expect("drawable worker");
        self.d = Some(Display {
            acquire,
            pending: false,
            dirty: true,
            hidden: false,
            wanted: dim,
            window,
            gpu,
            renderer,
            hud,
            dim,
            last: Instant::now(),
            stamp: Instant::now(),
            drawn: 0,
            fps: 0,
        });
    }
    fn user_event(&mut self, el: &ActiveEventLoop, ready: Ready) {
        self.render(el, ready)
    }
    fn about_to_wait(&mut self, el: &ActiveEventLoop) {
        let Some(d) = self.d.as_mut() else { return };
        if el.exiting() || d.pending || d.hidden || d.wanted.contains(&0) {
            return;
        }
        if self.s.paused && !self.smoke && self.soak.is_none() && !d.dirty {
            return;
        }
        if d.dim != d.wanted {
            d.dim = d.wanted;
            d.gpu.resize(d.dim);
            d.renderer.resize(&d.gpu, d.dim);
        }
        // A single outstanding request bounds latency and texture lifetime.
        if d.acquire.try_send(()).is_ok() {
            d.pending = true
        } else {
            el.exit()
        }
    }
    fn window_event(&mut self, el: &ActiveEventLoop, _: WindowId, e: WindowEvent) {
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
                    self.keys.clear();
                    self.drag = false;
                    if self.s.live {
                        self.s.paused = true
                    }
                }
            }
            WindowEvent::CloseRequested => el.exit(),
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
                    self.opt.orbit += ((position.x - self.x) / d.dim[0] as f64 * 5.4) as f32;
                }
                if self.drag && self.opt.camera == 7 {
                    self.opt.look = (self.opt.look
                        - ((position.y - self.y) / d.dim[1] as f64 * 2.4) as f32)
                        .clamp(-1.1, 1.2);
                    self.opt.orbit = self.opt.orbit.clamp(-1.61, 1.61);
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
                    if k == Key::Escape {
                        el.exit()
                    } else if k == Key::F11 {
                        d.window.set_fullscreen(if d.window.fullscreen().is_some() {
                            None
                        } else {
                            Some(Fullscreen::Borderless(None))
                        })
                    } else {
                        self.key(k)
                    }
                }
            }
            _ => {}
        }
    }
}
fn main() {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    if args
        .first()
        .is_some_and(|x| x == "--shots" || x == "--video")
    {
        capture::run(&args);
        return;
    }
    let events = EventLoop::<Ready>::with_user_event().build().unwrap();
    let mut app = Game::new(&args);
    app.events = Some(events.create_proxy());
    events.run_app(&mut app).unwrap();
}
#[cfg(test)]
mod tests {
    use super::*;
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
    fn waterfront_flyover_can_be_replayed_and_taken_over() {
        let mut app = Game::new(&[]);
        app.key(Key::KeyY);
        assert_eq!((app.s.demo, app.opt.camera), (13, 3));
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
        assert_eq!((app.s.demo, app.opt.camera), (11, 2));
        app.key(Key::KeyO);
        assert_eq!((app.s.demo, app.opt.camera), (12, 1));
        app.key(Key::KeyN);
        assert_eq!(app.opt.camera, 7);
        assert!(!app.s.live && app.opt.look < -0.3);
        app.key(Key::KeyJ);
        assert_eq!(app.s.events.back(), Some(&Event::ToggleBoost));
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
