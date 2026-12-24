//! Stereo path for Compositor Services. The Swift compositor and wgpu share
//! one ordered Metal command queue. All access is serialized by the render loop.
use super::*;
use crate::gpu::{attachment, OUTPUT};
use foreign_types::{ForeignType, ForeignTypeRef};
use glam::Mat4;
use wgpu::{
    self as w,
    hal::{self, api::Metal, Adapter as _},
};

struct Target {
    color: w::Texture,
    depth: w::Texture,
}
struct Stereo {
    game: Game,
    eyes: [Target; 2],
}
#[repr(C)]
pub struct LayerTextures {
    color: *mut c_void,
    depth: *mut c_void,
}
impl Target {
    fn new(g: &Gpu, dim: [u32; 2]) -> Self {
        let image =
            |format| attachment(&g.device, dim, format, 1, w::TextureUsages::TEXTURE_BINDING);
        Self {
            color: image(OUTPUT),
            depth: image(w::TextureFormat::Depth32Float),
        }
    }
    fn textures(&self) -> LayerTextures {
        // SAFETY: Owned by Stereo for the whole session. Swift only borrows
        // these handles while encoding on the same queue and keeps them alive.
        let raw = |tex: &w::Texture| unsafe {
            tex.as_hal::<Metal, _, _>(|t| t.unwrap().raw_handle().as_ptr().cast())
        };
        LayerTextures {
            color: raw(&self.color),
            depth: raw(&self.depth),
        }
    }
}
impl Stereo {
    unsafe fn new(queue: *mut c_void, size: [u32; 2]) -> Self {
        // SAFETY: Swift supplies an MTLCommandQueue borrowed for the call.
        // Clone it to retain it for the full lifetime of the wgpu device.
        let queue = unsafe { metal::CommandQueueRef::from_ptr(queue.cast()) }.to_owned();
        let instance = Gpu::instance();
        let desc = w::DeviceDescriptor::default();
        let (adapter, device) = instance
            .enumerate_adapters(w::Backends::METAL)
            .into_iter()
            .find_map(|a| {
                // SAFETY: use the same adapter, OS device, limits and features as
                // create_device_from_hal. Reject a queue from any other GPU.
                let native = unsafe {
                    a.as_hal::<Metal, _, _>(|v| {
                        let mut dev = v?
                            .open(
                                desc.required_features,
                                &desc.required_limits,
                                &desc.memory_hints,
                            )
                            .ok()?;
                        if dev.device.raw_device().lock().as_ptr() != queue.device().as_ptr() {
                            return None;
                        }
                        dev.queue = hal::metal::Queue::queue_from_raw(queue.clone(), 1.);
                        Some(dev)
                    })
                };
                native.map(|dev| (a, dev))
            })
            .expect("No matching compositor Metal device");
        // SAFETY: adapter and open device are the pair selected above.
        let (device, queue) =
            unsafe { adapter.create_device_from_hal::<Metal>(device, &desc, None) }.unwrap();
        let gpu = Gpu {
            device,
            queue,
            format: OUTPUT,
            surface: None,
            config: None,
            name: adapter.get_info().name,
        };
        let renderer = Renderer::new(&gpu, size, 1);
        let session = Session::new(0, false);
        renderer.prime(&gpu, &session);
        let eyes = std::array::from_fn(|_| Target::new(&gpu, size));
        let opt = Settings {
            camera: 7,
            time_of_day: true.into(),
            ..Default::default()
        };
        Self {
            game: Game {
                first: false,
                waiting_tiles: false,
                renderer,
                session,
                opt,
                gpu,
                size,
            },
            eyes,
        }
    }
    fn render(
        &mut self,
        input: ArcInput,
        views: &[[f32; 16]],
        out: &mut [LayerTextures],
        step: bool,
    ) -> ArcInfo {
        let g = &mut self.game;
        let head = Mat4::from_cols_array(&views[0]);
        let mut optics = [sky_view::Eye::desktop(1.); 2];
        for (lens, pair) in optics.iter_mut().zip(views[1..].chunks_exact(2)) {
            *lens = sky_view::Eye {
                head_from_eye: Mat4::from_cols_array(&pair[0]),
                projection: Mat4::from_cols_array(&pair[1]),
            };
            if lens.compose(glam::Quat::IDENTITY, head).is_none() {
                return ArcInfo {
                    status: 2,
                    ..Default::default()
                };
            }
        }
        if step {
            g.advance(input, true);
        }
        let mut result = g.info();
        result.camera = 7;
        for (i, target) in out.iter_mut().enumerate() {
            let eye = &self.eyes[i];
            let mut opt = g.opt;
            opt.tracked = Some((optics[i], head));
            let mut enc = g.gpu.device.create_command_encoder(&Default::default());
            let color = eye.color.create_view(&Default::default());
            let depth = eye.depth.create_view(&Default::default());
            g.renderer.draw_to(
                &g.gpu,
                &mut enc,
                (&color, Some(&depth), step && i == 0),
                &g.session,
                opt,
                None,
            );
            // Queue::write_buffer belongs to the *next* submit. End the
            // submission before encoding another eye, or both see right-eye
            // uniforms. The drawable receives two distinct color/depth pairs.
            g.gpu.queue.submit(Some(enc.finish()));
            *target = eye.textures();
        }
        result
    }
}

#[no_mangle]
pub unsafe extern "C" fn arcvr_open(q: *mut c_void, w: u32, h: u32) -> *mut c_void {
    if q.is_null() || !(64..=4096).contains(&w) || !(64..=4096).contains(&h) {
        return std::ptr::null_mut();
    }
    // SAFETY: the caller holds the Metal queue and invokes us on one thread.
    catch_unwind(|| Box::into_raw(Box::new(unsafe { Stereo::new(q, [w, h]) })).cast())
        .unwrap_or(std::ptr::null_mut())
}
#[no_mangle]
pub unsafe extern "C" fn arcvr_render(
    handle: *mut c_void,
    i: ArcInput,
    views: *const [f32; 16],
    count: u32,
    advance: u32,
    out: *mut LayerTextures,
) -> ArcInfo {
    if handle.is_null() || views.is_null() || out.is_null() || !(1..=2).contains(&count) {
        return ArcInfo::default();
    }
    // SAFETY: buffers have the sizes specified by Game.h, do not alias the
    // session and are held by Swift for the duration of this synchronous call.
    catch_unwind(AssertUnwindSafe(|| unsafe {
        let vr = &mut *handle.cast::<Stereo>();
        vr.render(
            i,
            std::slice::from_raw_parts(views, (1 + 2 * count) as usize),
            std::slice::from_raw_parts_mut(out, count as usize),
            advance != 0,
        )
    }))
    .unwrap_or_default()
}
#[no_mangle]
pub unsafe extern "C" fn arcvr_close(handle: *mut c_void) {
    if !handle.is_null() {
        let _ = catch_unwind(AssertUnwindSafe(|| {
            // SAFETY: caller consumes exactly one arcvr_open handle once.
            let vr = unsafe { Box::from_raw(handle.cast::<Stereo>()) };
            vr.game.gpu.device.poll(w::Maintain::Wait);
            drop(vr);
        }));
    }
}
