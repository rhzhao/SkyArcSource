//! Each game owns its state on one serial executor. UIKit uses the main
//! thread. Compositor Services owns a separate render thread and queue.
#[cfg(target_os = "visionos")]
mod immersive;
use crate::{
    gpu::{Gpu, Renderer, Settings, TimeOfDay},
    session::{Session, DEMOS},
};
use sky_sim::{Event, PilotInput, Profile};
use std::{
    ffi::c_void,
    panic::{catch_unwind, AssertUnwindSafe},
    time::Duration,
};

#[repr(C)]
#[derive(Clone, Copy)]
pub struct ArcInput {
    width: u32,
    height: u32,
    flags: u32,
    preset: u32,
    seek: u32,
    dt: f32,
    pitch: f32,
    roll: f32,
    yaw: f32,
    throttle: f32,
    pan: f32,
    tilt: f32,
    tap_x: f32,
    tap_y: f32,
}
#[repr(C)]
#[derive(Default)]
pub struct ArcInfo {
    status: u32,
    tick: u32,
    preset: u32,
    camera: u32,
    pressed: u32,
    mode: u32,
    pages: u32,
    speed: f32,
    altitude: f32,
    mach: f32,
    throttle: f32,
    gear: f32,
    bank: f32,
    load: f32,
    power: f32,
}
// Optional lab mode. Never wait for the GPU during interactive play.
#[cfg(all(target_os = "ios", target_abi = "sim"))]
static PROBE: [std::sync::atomic::AtomicU64; 5] =
    [const { std::sync::atomic::AtomicU64::new(0) }; 5];
#[cfg(all(target_os = "ios", target_abi = "sim"))]
#[no_mangle]
pub extern "C" fn arcgame_metric(index: u32) -> u64 {
    PROBE
        .get(index as usize)
        .map_or(0, |v| v.load(std::sync::atomic::Ordering::Relaxed))
}
#[cfg(all(target_os = "ios", target_abi = "sim"))]
fn simulator_fence() -> bool {
    static ENABLED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ENABLED.get_or_init(|| {
        std::env::args().any(|a| a == "--profile-simulator")
            && std::env::args().any(|a| a == "--wait-gpu")
    })
}
#[cfg(target_os = "ios")]
mod timing;
struct Game {
    first: bool,
    waiting_tiles: bool,
    #[cfg(target_os = "ios")]
    timer: timing::Timing,
    renderer: Renderer,
    session: Session,
    opt: Settings,
    gpu: Gpu,
    size: [u32; 2],
}
impl Game {
    fn draw(&mut self, i: ArcInput) -> ArcInfo {
        let dim = [i.width, i.height];
        if dim != self.size {
            self.gpu.resize(dim);
            self.renderer.resize(&self.gpu, dim);
            self.size = dim;
        }
        let frame = match self.gpu.surface.as_ref().unwrap().get_current_texture() {
            Ok(frame) => frame,
            Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {
                self.gpu.resize(dim);
                return ArcInfo {
                    status: 2,
                    ..Default::default()
                };
            }
            Err(wgpu::SurfaceError::Timeout) => {
                return ArcInfo {
                    status: 2,
                    ..Default::default()
                }
            }
            Err(_) => return ArcInfo::default(),
        };
        self.advance(i, false);
        if self.waiting_tiles {
            // Input has been consumed. Poll without replaying one-shot commands.
            return ArcInfo { status: 3, ..Default::default() };
        }
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        if i.seek > 0 || i.preset > 0 {
            let pose = self.session.sample();
            eprintln!(
                "Scene {} tick {} position {:?} tail {:?} axes {:?}",
                self.session.demo + 1,
                self.session.cur().tick,
                pose.p,
                pose.tail,
                &pose.act[..2]
            );
        }
        let s = &self.session;
        let o = &self.opt;
        let view = frame.texture.create_view(&Default::default());
        let mut encoder = self.gpu.device.create_command_encoder(&Default::default());
        self.renderer
            .draw(&self.gpu, &mut encoder, &view, s, *o, None);
        let cmd = encoder.finish();
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        PROBE[4].store(self.renderer.critical_missing.get() as u64, std::sync::atomic::Ordering::Relaxed);
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        PROBE[3].store(
            self.renderer.world_triangles.get(),
            std::sync::atomic::Ordering::Relaxed,
        );
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        let start = simulator_fence().then(std::time::Instant::now);
        #[cfg(target_os = "ios")]
        self.timer.start(i.flags & (1 << 28) != 0);
        self.gpu.queue.submit(Some(cmd));
        #[cfg(target_os = "ios")]
        self.timer.finish();
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        if let Some(start) = start {
            use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
            static SEQ: AtomicU32 = AtomicU32::new(0);
            let _ = self.gpu.device.poll(wgpu::Maintain::Wait);
            PROBE[0].store(start.elapsed().as_nanos() as u64, Relaxed);
            let pair = self
                .renderer
                .post
                .measure(&self.gpu, SEQ.fetch_add(1, Relaxed));
            PROBE[1].store(pair[0], Relaxed);
            PROBE[2].store(pair[1], Relaxed);
        }
        frame.present();
        self.info()
    }
    fn controls(i: ArcInput, s: &mut Session, o: &mut Settings, immersive: bool, first: bool) -> bool {
        let key = |k: u32| i.flags & k != 0;
        let previous_camera = o.camera;
        if i.preset > 0 && i.preset as usize <= DEMOS.len() {
            let n = i.preset as usize - 1;
            if n != s.demo || !first {
                s.reload(start_scene(n));
            }
            o.center();
            if !key(1) {
                o.camera = match n {
                    15 => 0,
                    11..=14 | 16..=19 => 1,
                    _ if o.camera >= 8 => 1,
                    _ => o.camera,
                };
            }
        }
        // Frame the west glass wall on this replay. The player can still
        // orbit, recenter and switch cameras as on every other route.
        if i.preset == 20 && !key(1) && !immersive {
            o.orbit = -1.11;
            o.look = -0.065;
        }
        if !immersive {
            if key(1 << 27) {
                s.visibility = ((i.flags >> 25) & 3) as u8;
            }
            for level in 0..=2u8 {
                if key(32768 << level) {
                    s.set_weather(level);
                }
            }
            if key(262144) {
                s.rays = !s.rays;
            }
        }
        if i.seek > 0 {
            s.seek(i.seek);
        }
        if key(1) {
            o.camera = if o.camera == 7 { 1 } else { 7 };
            o.center();
        }
        if key(2) {
            s.paused = !s.paused;
        }
        if key(4) {
            s.toggle_gear();
        }
        if key(8) {
            s.control(Event::None);
        }
        o.time_of_day = period(i.flags, o.time_of_day);
        if key(32) {
            o.center();
        }
        if key(64) {
            s.switch_handling();
        }
        if key(128) {
            o.panel.select(3);
        }
        if key(256) {
            o.toggle_exterior();
        }
        // Bits 25..28 carry visibility and frame timing. Bits 29..30
        // extend the original station field while retaining 31 for reset.
        let station = (((i.flags >> 20) & 31) | ((i.flags >> 24) & 96)) as u8;
        if !immersive
            && station != 0
            && !s.live
            && (station == 31 || s.stations().contains(&station))
        {
            o.camera = if station == 31 { 1 } else { station };
            o.center();
        }
        if !immersive && key(524288) {
            o.camera = s.station(o.camera);
            o.center();
        }
        if key(512) {
            o.center();
            o.camera = 7;
            o.look = -0.37;
        }
        for (index, mask) in [4096, 8192, 16384].into_iter().enumerate() {
            if key(mask) {
                o.panel.select(index as u8);
            }
        }
        if i.tap_x >= 0. {
            o.tap(s, i.tap_x, i.tap_y, i.width as f32 / i.height as f32);
        }
        o.pan_view(i.pan, i.tilt);
        if i.throttle >= 0. {
            s.control(Event::None);
            s.throttle_target = Some((i.throttle as f64).clamp(0., 1.2));
        }
        if o.camera >= 8 && s.live {
            o.camera = 1;
        }
        if immersive {
            o.camera = 7;
        }
        !immersive && (first || i.preset > 0 || i.seek > 0 ||
            (o.camera != previous_camera && (o.camera >= 8 || previous_camera >= 8)))
    }

    fn fill_tiles(&mut self) {
        self.waiting_tiles = self.renderer.interactive_tiles(
            &self.gpu, self.session.sample(), self.opt, false
        ) != 0;
    }

    fn advance(&mut self, i: ArcInput, immersive: bool) {
        let jump = Self::controls(i, &mut self.session, &mut self.opt, immersive, self.first);
        self.first = false;
        if jump {
            self.fill_tiles();
            return;
        }
        if i.dt <= 0. { return; }
        let key = |k: u32| i.flags & k != 0;
        let s = &mut self.session;
        s.update(
            Duration::from_secs_f32(i.dt.max(0.)),
            PilotInput {
                axes: [i.pitch as f64, i.roll as f64, i.yaw as f64],
                wheel_brake: key(1024),
                air_brake: key(2048),
                ..Default::default()
            },
        );
    }
    fn info(&self) -> ArcInfo {
        let s = &self.session;
        let o = &self.opt;
        let f = s.cur();
        ArcInfo {
            status: 1,
            tick: f.tick,
            preset: s.demo as u32 + 1,
            camera: o.camera as u32,
            pressed: s.live as u32
                | (s.paused as u32) << 1
                | (o.time_of_day.daylight() as u32) << 2
                | ((o.time_of_day == crate::gpu::TimeOfDay::Night) as u32) << 12
                | (o.panel.dim as u32) << 3
                | ((f.extra[12] > 0.5) as u32) << 4
                | (s.finished() as u32) << 5
                | (s.weather as u32) << 6
                | (s.rays as u32) << 8
                | (s.visibility as u32) << 9
                | (self.renderer.city_light.is_some() as u32) << 11,
            mode: match s.profile() {
                Profile::Arcade => 0,
                Profile::Sim => 1,
                Profile::Legacy => 2,
            },
            pages: o.panel.range as u32 | (o.panel.data as u32) << 2 | (o.panel.tanks as u32) << 3,
            speed: f.extra[6] as f32,
            altitude: f.extra[7] as f32,
            mach: f.state[16],
            throttle: f.extra[0] as f32,
            gear: f.state[13],
            bank: f.extra[8] as f32,
            load: f.state[17],
            power: f.state[48],
        }
    }
}
// The Core Animation layer stays on UIKit's main thread. The worker owns
// only a device, queue and format. It can finish safely after window closure.
fn start_scene(n: usize) -> Session {
    if n == 2 {
        Session::with_profile(n, false, Profile::Arcade)
    } else {
        Session::new(n, false)
    }
}

fn period(flags: u32, fallback: TimeOfDay) -> TimeOfDay {
    match (flags >> 31, flags & 16) {
        (0, 0) => fallback,
        (0, _) => TimeOfDay::Dusk,
        (_, 0) => TimeOfDay::Night,
        _ => TimeOfDay::Day,
    }
}

enum Destination {
    Launch(usize, ArcInput),
    Resume(crate::session::Sample, Settings),
}

fn prepare(gpu: &Gpu, size: [u32; 2], time: TimeOfDay, destination: Destination)
    -> std::io::Result<std::sync::mpsc::Receiver<Renderer>> {
    let offline = Gpu {
        device: gpu.device.clone(),
        queue: gpu.queue.clone(),
        format: gpu.format,
        name: gpu.name.clone(),
        config: None,
        surface: None,
    };
    let (tx, pending) = std::sync::mpsc::sync_channel(1);
    std::thread::Builder::new()
        .name("skyarc-prepare".to_owned())
        .spawn(move || {
            let _ = offline.device.poll(wgpu::Maintain::Wait);
            let renderer = Renderer::for_period(&offline, size, 1, time);
            // Session owns a thread-local native handle. Reconstruct the launch
            // pose after the height field is ready, never move the live handle.
            let (pose, settings) = match destination {
                Destination::Resume(pose, settings) => (pose, settings),
                Destination::Launch(demo, input) => {
                    let mut preview = start_scene(demo);
                    let mut settings = Settings { camera: 7, time_of_day: time, ..Default::default() };
                    Game::controls(input, &mut preview, &mut settings, false, true);
                    #[cfg(all(target_os = "ios", target_abi = "sim"))]
                    if std::env::args().any(|a| a == "--capture") {
                        renderer.prime_view(&offline, &preview, settings.camera);
                        let _ = tx.send(renderer);
                        return;
                    }
                    (preview.sample(), settings)
                }
            };
            renderer.interactive_tiles(&offline, pose, settings, true);
            let _ = offline.device.poll(wgpu::Maintain::Wait);
            let _ = tx.send(renderer);
        })?;
    Ok(pending)
}

struct Opening {
    demo: usize,
    time: TimeOfDay,
    resume: Option<(Session, Settings)>,
    gpu: Option<Gpu>,
    size: [u32; 2],
    pending: std::sync::mpsc::Receiver<Renderer>,
    game: Option<Game>,
}
impl Opening {
    // Leave the last drawable on screen. Release the old period's renderer
    // before creating the next one. Retain the flight, not a second world.
    fn select(&mut self, time: TimeOfDay) -> u32 {
        if time == self.time { return 1; }
        let Some(Game { renderer, session, mut opt, gpu, size, .. }) = self.game.take()
            else { return 0; };
        drop(renderer);
        opt.time_of_day = time;
        let Ok(pending) = prepare(&gpu, size, time, Destination::Resume(session.sample(), opt)) else { return 0; };
        self.resume = Some((session, opt));
        self.gpu = Some(gpu);
        self.size = size;
        self.time = time;
        self.pending = pending;
        2
    }
    fn poll(&mut self) -> u32 {
        if let Some(game) = self.game.as_mut() {
            if game.waiting_tiles {
                game.fill_tiles();
                if game.waiting_tiles { return 2; }
            }
            return 1;
        }
        match self.pending.try_recv() {
            Ok(renderer) => {
                let (session, opt) = self.resume.take().unwrap_or_else(|| (
                    start_scene(self.demo),
                    Settings { camera: 7, time_of_day: self.time, ..Default::default() }
                ));
                self.game = Some(Game {
                    first: true, waiting_tiles: false,
                    #[cfg(target_os = "ios")]
                    timer: timing::Timing::default(),
                    renderer, session, opt,
                    gpu: self.gpu.take().unwrap(),
                    size: self.size,
                });
                1
            }
            Err(std::sync::mpsc::TryRecvError::Empty) => 2,
            Err(std::sync::mpsc::TryRecvError::Disconnected) => 0,
        }
    }
}
#[no_mangle]
pub unsafe extern "C" fn arcgame_ready(p: *mut c_void) -> u32 {
    if p.is_null() {
        return 0;
    }
    catch_unwind(AssertUnwindSafe(|| {
        // SAFETY: the live handle is polled serially by the owning view.
        unsafe { &mut *p.cast::<Opening>() }.poll()
    }))
    .unwrap_or(0)
}
#[no_mangle]
pub unsafe extern "C" fn arcgame_open(
    layer: *mut c_void,
    w: u32,
    h: u32,
    mut initial: ArcInput,
) -> *mut c_void {
    if layer.is_null() || w == 0 || h == 0 {
        return std::ptr::null_mut();
    }
    catch_unwind(move || {
        let size = [w, h];
        // SAFETY: The view keeps its CAMetalLayer alive until arcgame_close.
        let gpu = unsafe { Gpu::apple(layer, size) };
        initial.width = w;
        initial.height = h;
        let time = period(initial.flags, TimeOfDay::Day);
        let demo = (initial.preset.saturating_sub(1) as usize).min(DEMOS.len()-1);
        let Ok(pending) = prepare(&gpu, size, time, Destination::Launch(demo, initial)) else { return std::ptr::null_mut(); };
        Box::into_raw(Box::new(Opening {
            time,
            resume: None,
            demo,
            gpu: Some(gpu),
            pending,
            size,
            game: None,
        }))
        .cast()
    })
    .unwrap_or(std::ptr::null_mut())
}
#[no_mangle]
pub unsafe extern "C" fn arcgame_draw(p: *mut c_void, i: ArcInput) -> ArcInfo {
    if p.is_null() || i.width == 0 || i.height == 0 {
        return ArcInfo::default();
    }
    // SAFETY: UIKit serializes draws on the main thread.
    catch_unwind(AssertUnwindSafe(|| {
        let opening = unsafe { &mut *p.cast::<Opening>() };
        let mut status = opening.poll();
        if status == 1 {
            status = opening.select(period(i.flags, opening.time));
        }
        if let (1, Some(g)) = (status, opening.game.as_mut()) {
            g.draw(i)
        } else {
            ArcInfo {
                status,
                ..Default::default()
            }
        }
    }))
    .unwrap_or_default()
}
#[no_mangle]
pub unsafe extern "C" fn arcgame_close(p: *mut c_void) {
    if !p.is_null() {
        // SAFETY: handle comes from arcgame_open and is consumed exactly once.
        drop(unsafe { Box::from_raw(p.cast::<Opening>()) });
    }
}

#[cfg(target_os = "ios")]
#[no_mangle]
pub unsafe extern "C" fn arcgame_gpu_us(p: *const c_void) -> u32 {
    // SAFETY: The main thread owns this handle until arcgame_close.
    unsafe { p.cast::<Opening>().as_ref() }
        .and_then(|o| o.game.as_ref())
        .map_or(0, |g| g.timer.micros())
}
