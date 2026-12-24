//! Each game owns its state on one serial executor. UIKit uses the main
//! thread. Compositor Services owns a separate render thread and queue.
#[cfg(target_os = "visionos")]
mod immersive;
use crate::{
    gpu::{Gpu, Renderer, Settings},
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
struct Game {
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
        let s = &self.session;
        let o = &self.opt;
        let view = frame.texture.create_view(&Default::default());
        let mut encoder = self.gpu.device.create_command_encoder(&Default::default());
        self.renderer
            .draw(&self.gpu, &mut encoder, &view, s, *o, None);
        self.gpu.queue.submit(Some(encoder.finish()));
        frame.present();
        self.info()
    }
    fn advance(&mut self, i: ArcInput, immersive: bool) {
        let key = |k: u32| i.flags & k != 0;
        let s = &mut self.session;
        let o = &mut self.opt;
        if i.preset > 0 && i.preset as usize <= DEMOS.len() {
            let n = i.preset as usize - 1;
            *s = if n == 2 {
                Session::with_profile(n, false, Profile::Arcade)
            } else {
                Session::new(n, false)
            };
            self.renderer.prime(&self.gpu, s);
            o.center();
            if !key(1) {
                o.camera = match n {
                    11 => 2,
                    12 => 1,
                    13 => 3,
                    _ => o.camera,
                };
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
        if key(16) {
            o.day = !o.day;
        }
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
            o.camera = if o.camera == 7 { 0 } else { (o.camera + 1) % 5 };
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
        o.orbit += i.pan;
        if o.camera == 7 {
            o.orbit = o.orbit.clamp(-1.61, 1.61);
            o.look = (o.look + i.tilt).clamp(-1.07, 0.93);
        }
        if i.throttle >= 0. {
            s.control(Event::None);
            s.throttle_target = Some((i.throttle as f64).clamp(0., 1.2));
        }
        if immersive {
            o.camera = 7;
        }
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
                | (o.day as u32) << 2
                | (o.panel.dim as u32) << 3
                | ((f.extra[12] > 0.5) as u32) << 4
                | (s.finished() as u32) << 5,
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
#[no_mangle]
pub unsafe extern "C" fn arcgame_open(layer: *mut c_void, w: u32, h: u32) -> *mut c_void {
    if layer.is_null() || w == 0 || h == 0 {
        return std::ptr::null_mut();
    }
    catch_unwind(|| {
        let size = [w, h];
        // SAFETY: The view keeps its CAMetalLayer alive until arcgame_close.
        let gpu = unsafe { Gpu::apple(layer, size) };
        let renderer = Renderer::new(&gpu, size, 1);
        let session = Session::new(0, false);
        renderer.prime(&gpu, &session);
        Box::into_raw(Box::new(Game {
            renderer,
            session,
            opt: Settings {
                camera: 7,
                day: true,
                ..Default::default()
            },
            gpu,
            size,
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
        unsafe { &mut *p.cast::<Game>() }.draw(i)
    }))
    .unwrap_or_default()
}
#[no_mangle]
pub unsafe extern "C" fn arcgame_close(p: *mut c_void) {
    if !p.is_null() {
        // SAFETY: handle comes from arcgame_open and is consumed exactly once.
        drop(unsafe { Box::from_raw(p.cast::<Game>()) });
    }
}
