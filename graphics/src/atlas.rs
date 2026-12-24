//! One host-owned Metal surface, used only on the host's serial render queue.
use crate::{
    gpu::{Gpu, Renderer, Settings, TimeOfDay},
    session::Sample,
};
use foreign_types::ForeignType;
use glam::Vec3;
use std::ffi::{c_char, c_void, CStr};
use wgpu as w;
use wgpu::hal::api::Metal;
#[path = "mobile/timing.rs"]
mod timing;

// Matches Game.h. Borrowed only until the next call on the render queue.
#[repr(C)]
struct ArcFXFrame {
    queue: *mut c_void,
    color: *mut c_void,
}
struct Atlas {
    gpu: Gpu,
    active: Option<(TimeOfDay, Renderer)>,
    fx: Option<w::Texture>,
    timer: timing::Timing,
    size: [u32; 2],
}
// A panic crossing the C ABI aborts the process. Record its location before
// invoking the normal panic hook, without depending on the UI or trace queue.
// Never write arbitrary panic payloads, which could contain user input.
fn install_panic_report(path: std::path::PathBuf) {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let previous = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |info| {
            let thread = std::thread::current();
            let location = info.location().map_or_else(String::new, |l| {
                format!(
                    "{}:{}:{}",
                    l.file().rsplit('/').next().unwrap_or("?"),
                    l.line(),
                    l.column()
                )
            });
            let _ = std::fs::write(
                &path,
                format!("{} {}", thread.name().unwrap_or("unnamed"), location),
            );
            previous(info);
        }));
    });
}

#[no_mangle]
unsafe extern "C" fn atlas_open(
    layer: *mut c_void,
    w: u32,
    h: u32,
    report: *const c_char,
) -> *mut Atlas {
    // SAFETY: the caller borrows a NUL-terminated UTF-8 path for this call only.
    if !report.is_null() {
        if let Ok(path) = unsafe { CStr::from_ptr(report) }.to_str() {
            install_panic_report(path.into());
        }
    }
    let size = [w, h];
    // SAFETY: the Swift worker retains the layer until atlas_close.
    let gpu = unsafe { Gpu::apple(layer, size) };
    Box::into_raw(Box::new(Atlas {
        gpu,
        active: None,
        fx: None,
        timer: timing::Timing::default(),
        size,
    }))
}
#[no_mangle]
unsafe extern "C" fn atlas_close(ptr: *mut Atlas) {
    if !ptr.is_null() {
        drop(unsafe { Box::from_raw(ptr) });
    }
}
#[no_mangle]
extern "C" fn atlas_floor(x: f32, z: f32) -> f32 {
    sky_world::relief::floor(x as f64, z as f64) as f32
}

// Reads the last completed scene submission without waiting on the GPU.
// MetalFX is submitted separately and is deliberately not included here.
#[no_mangle]
unsafe extern "C" fn atlas_gpu_us(ptr: *const Atlas) -> u32 {
    unsafe { &*ptr }.timer.micros()
}

// Called only from the same serial queue as atlas_draw. An unopened
// scene has no pending tiles. The caller presents one final frame when done.
#[no_mangle]
unsafe extern "C" fn atlas_pending(ptr: *const Atlas, pump: u8, x: f32, y: f32, z: f32) -> u8 {
    let a = unsafe { &*ptr };
    let Some((_, scene)) = &a.active else { return 0 };
    let pending = if pump != 0 {
        scene.pump_map(&a.gpu, Vec3::new(x, y, z))
    } else {
        scene.map_pending()
    };
    u8::from(pending)
}

// Only a completed gesture requests readback. Normal browsing discards depth
// on the tile GPU. A whole stroke shares one frame and one staging buffer.
struct PickFrame {
    depth: w::Texture,
    buffer: w::Buffer,
    stride: u32,
}
impl PickFrame {
    fn new(gpu: &Gpu, size: [u32; 2]) -> Self {
        let stride = (size[0] * 4).next_multiple_of(w::COPY_BYTES_PER_ROW_ALIGNMENT);
        Self {
            depth: crate::gpu::attachment(
                &gpu.device,
                size,
                w::TextureFormat::Depth32Float,
                1,
                w::TextureUsages::COPY_SRC,
            ),
            buffer: gpu.device.create_buffer(&w::BufferDescriptor {
                label: Some("Map annotation depth"),
                size: u64::from(stride) * u64::from(size[1]),
                usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            stride,
        }
    }
    fn copy(&self, enc: &mut w::CommandEncoder) {
        let mut src = self.depth.as_image_copy();
        src.aspect = w::TextureAspect::DepthOnly;
        enc.copy_texture_to_buffer(
            src,
            w::TexelCopyBufferInfo {
                buffer: &self.buffer,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(self.stride),
                    rows_per_image: None,
                },
            },
            self.depth.size(),
        );
    }
    fn resolve(&self, gpu: &Gpu, points: &mut [f32]) -> bool {
        let slice = self.buffer.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |result| {
            let _ = tx.send(result);
        });
        gpu.device.poll(w::Maintain::Wait);
        if !matches!(rx.recv(), Ok(Ok(()))) {
            return false;
        }
        let data = slice.get_mapped_range();
        let size = self.depth.size();
        for p in points.chunks_exact_mut(3) {
            let x = ((p[0] * size.width as f32) as u32).min(size.width - 1);
            let y = ((p[1] * size.height as f32) as u32).min(size.height - 1);
            // Depth came from the centre of this raster sample. Use that
            // same ray for unprojection, especially at grazing angles.
            p[0] = (x as f32 + 0.5) / size.width as f32;
            p[1] = (y as f32 + 0.5) / size.height as f32;
            let offset = (y * self.stride + x * 4) as usize;
            let depth = f32::from_le_bytes(data[offset..offset + 4].try_into().unwrap());
            // Infinite reverse-Z projection, same near plane as draw_scene.
            p[2] = if depth > 0. { 0.15 / depth } else { 0. };
        }
        drop(data);
        self.buffer.unmap();
        true
    }
}
#[no_mangle]
unsafe extern "C" fn atlas_draw(
    ptr: *mut Atlas,
    w: u32,
    h: u32,
    period: u8,
    x: f32,
    y: f32,
    z: f32,
    yaw: f32,
    pitch: f32,
    fov: f32,
    time: f32,
    economy: u8,
    points: *mut f32,
    count: u32,
    fx: *mut ArcFXFrame,
) -> i32 {
    let a = unsafe { &mut *ptr };
    let size = [w, h];
    let sun = [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ][period as usize % 4];
    let preview = economy & 2 != 0;
    let economy = economy & 1 != 0;
    let upscale = !economy && !fx.is_null();
    if size != a.size || (!upscale && a.fx.is_some()) {
        a.fx = None;
        // A previous MetalFX presentation may have resized the layer to the
        // screen even when the renderer dimensions haven't changed.
        a.gpu.resize(size);
    }
    if size != a.size {
        if let Some((_, scene)) = &mut a.active {
            scene.resize(&a.gpu, size);
        }
        a.size = size;
    }
    if a.active.as_ref().is_none_or(|(t, _)| *t != sun) {
        a.active = None;
        a.gpu.device.poll(wgpu::Maintain::Wait);
        a.active = Some((sun, Renderer::atlas(&a.gpu, size, sun)));
    }
    let mut encoder = a.gpu.device.create_command_encoder(&Default::default());
    let mut present = None;
    let target = if upscale {
        let color = a.fx.get_or_insert_with(|| {
            crate::gpu::attachment(
                &a.gpu.device,
                size,
                a.gpu.format,
                1,
                w::TextureUsages::TEXTURE_BINDING,
            )
        });
        // SAFETY: Swift submits on this same queue before it can resize,
        // release, or write the color texture on the next frame.
        unsafe {
            (*fx).color = color.as_hal::<Metal, _, _>(|t| t.unwrap().raw_handle().as_ptr().cast());
            (*fx).queue = encoder.as_hal_mut::<Metal, _, _>(|e| e.unwrap().skyarc_queue());
        }
        &*color
    } else {
        let Ok(frame) = a.gpu.surface.as_ref().unwrap().get_current_texture() else {
            a.gpu.resize(size);
            return 0;
        };
        &present.insert(frame).texture
    };
    let view = target.create_view(&Default::default());
    let settings = Settings {
        time_of_day: sun,
        orbit: yaw,
        look: pitch,
        map_fov: fov,
        economy,
        fx: !preview,
        ..Default::default()
    };
    let pick =
        (!points.is_null() && (1..=1024).contains(&count)).then(|| PickFrame::new(&a.gpu, size));
    let view_depth = pick
        .as_ref()
        .map(|p| p.depth.create_view(&Default::default()));
    a.active.as_ref().unwrap().1.draw_map(
        &a.gpu,
        &mut encoder,
        &view,
        Sample::map(Vec3::new(x, y, z), time),
        settings,
        view_depth.as_ref(),
    );
    if let Some(p) = &pick {
        p.copy(&mut encoder);
    }
    let cmd = encoder.finish();
    a.timer.start(true);
    a.gpu.queue.submit(Some(cmd));
    a.timer.finish();
    if let Some(frame) = present {
        frame.present();
    }
    if let Some(p) = pick {
        // Swift owns the packed [u, v, depth] triples until this call returns.
        let samples = unsafe { std::slice::from_raw_parts_mut(points, count as usize * 3) };
        if !p.resolve(&a.gpu, samples) {
            return -1;
        }
    }
    1
}

#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "requires Metal"]
fn atlas_smoke() {
    let size = [768, 480];
    let gpu = pollster::block_on(Gpu::open(None, size));
    let target = crate::gpu::attachment(
        &gpu.device,
        size,
        gpu.format,
        1,
        wgpu::TextureUsages::COPY_SRC,
    );
    for time_of_day in [
        TimeOfDay::Day,
        TimeOfDay::Sunset,
        TimeOfDay::Dusk,
        TimeOfDay::Night,
    ] {
        let scene = Renderer::atlas(&gpu, size, time_of_day);
        let pick = PickFrame::new(&gpu, size);
        let depth = pick.depth.create_view(&Default::default());
        for read in [false, true] {
            let mut encoder = gpu.device.create_command_encoder(&Default::default());
            scene.draw_map(
                &gpu,
                &mut encoder,
                &target.create_view(&Default::default()),
                Sample::map(Vec3::new(2440., 1019.6, -3218.), 1.),
                Settings {
                    time_of_day,
                    look: -std::f32::consts::FRAC_PI_2,
                    ..Default::default()
                },
                read.then_some(&depth),
            );
            if read {
                pick.copy(&mut encoder);
            }
            gpu.queue.submit(Some(encoder.finish()));
        }
        let mut p = [0.5, 0.5, 0., 0.51, 0.5, 0., 0.49, 0.49, 0.];
        assert!(pick.resolve(&gpu, &mut p));
        eprintln!("{time_of_day:?} lake: {p:?}");
        for q in p.chunks_exact(3) {
            assert!((q[2] - 1000.).abs() < 1.);
        }
    }
}

#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "requires Metal and ATLAS_SHOTS directory with views.txt"]
fn atlas_review() {
    let dir = std::path::PathBuf::from(std::env::var("ATLAS_SHOTS").unwrap());
    let size = [1024, 640];
    let gpu = pollster::block_on(Gpu::open(None, size));
    let target =
        crate::gpu::attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let period = if std::env::var_os("ATLAS_NIGHT").is_some() {
        TimeOfDay::Night
    } else if std::env::var_os("ATLAS_SUNSET").is_some() {
        TimeOfDay::Sunset
    } else {
        TimeOfDay::Day
    };
    let scene = Renderer::atlas(&gpu, size, period);
    let buf = gpu.device.create_buffer(&w::BufferDescriptor {
        label: None,
        size: u64::from(size[0] * size[1] * 4),
        usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    for line in std::fs::read_to_string(dir.join("views.txt"))
        .unwrap()
        .lines()
    {
        let v: Vec<f32> = line
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect();
        let mut enc = gpu.device.create_command_encoder(&Default::default());
        let view = target.create_view(&Default::default());
        scene.draw_map(
            &gpu,
            &mut enc,
            &view,
            Sample::map(Vec3::new(v[1], v[2], v[3]), 1.),
            Settings {
                orbit: v[4].to_radians(),
                look: v[5].to_radians(),
                time_of_day: period,
                economy: std::env::var_os("ATLAS_ECO").is_some(),
                fx: std::env::var_os("ATLAS_PREVIEW").is_none(),
                ..Default::default()
            },
            None,
        );
        enc.copy_texture_to_buffer(
            target.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &buf,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(4 * size[0]),
                    rows_per_image: None,
                },
            },
            target.size(),
        );
        gpu.queue.submit(Some(enc.finish()));
        let slice = buf.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |r| tx.send(r).unwrap());
        gpu.device.poll(w::Maintain::Wait);
        rx.recv().unwrap().unwrap();
        let out = dir.join(format!("{:02}.png", v[0] as u32));
        let mut png = png::Encoder::new(std::fs::File::create(out).unwrap(), size[0], size[1]);
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.write_header()
            .unwrap()
            .write_image_data(&slice.get_mapped_range())
            .unwrap();
        buf.unmap();
    }
}
