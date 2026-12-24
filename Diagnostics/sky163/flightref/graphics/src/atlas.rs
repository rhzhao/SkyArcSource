//! One host-owned Metal surface, used only on the host's serial render queue.
//!
//! Every exported entry point is panic-free toward the host. A caught panic,
//! an uncaptured wgpu error, or a lost device marks the instance dead. A dead
//! instance never touches the GPU again; the host must close and reopen it.
//! An instance retired because the host left the foreground (cancelled while
//! a fresh world was built, or Metal refused a frame with `NotPermitted`) is
//! equally spent, but `atlas_draw` reports it as -5 instead of -4.
//!
//! Status codes shared with Atlas.swift:
//! - `atlas_open`: null on invalid arguments, panic, or GPU setup failure.
//! - `atlas_draw`: 1 drawn; 0 transient surface or layout state, retry later;
//!   -1 picking readback failed (the frame was submitted); -4 fatal, close the
//!   instance; -5 cancelled because the host is no longer active.
//! - `atlas_pending`: bit 0 terrain, bit 1 GPU still busy, 255 failed.
//! - `atlas_gpu_us`: 0 when unavailable or failed.
use crate::{
    gpu::{Gpu, Renderer, Settings, TimeOfDay},
    session::Sample,
};
use foreign_types::ForeignType;
use glam::Vec3;
use std::cell::{Cell, RefCell};
use std::ffi::{c_char, c_void, CStr};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
use wgpu as w;
use wgpu::hal::api::Metal;
#[path = "mobile/timing.rs"]
mod timing;

const DRAWN: i32 = 1;
const RETRY: i32 = 0;
const PICK_FAILED: i32 = -1;
const FATAL: i32 = -4;
const CANCELLED: i32 = -5;
const PENDING_FAILED: u8 = 255;
const MAX_PICKS: u32 = 1024;

// Matches Game.h. Borrowed only until the next call on the render queue.
#[repr(C)]
struct ArcFXFrame {
    queue: *mut c_void,
    color: *mut c_void,
}

/// Host activity callback. Swift revokes it when the scene leaves the
/// foreground. `None` means always active.
type IsActive = Option<extern "C" fn(*mut c_void) -> bool>;

#[derive(Clone, Copy)]
struct Gate {
    is_active: IsActive,
    context: *mut c_void,
}
impl Gate {
    fn open(self) -> bool {
        self.is_active.is_none_or(|f| f(self.context))
    }
}

struct Atlas {
    /// `None` once retired: the device went with the world it was building.
    gpu: Option<Gpu>,
    active: Option<(TimeOfDay, Renderer)>,
    fx: Option<w::Texture>,
    timer: timing::Timing<1>,
    size: [u32; 2],
    /// Set by a caught panic or a wgpu error/device-loss callback, from any
    /// thread. Never cleared.
    dead: Arc<AtomicBool>,
    /// The instance died because the host left the foreground, not because of
    /// a fault. Serial map queue only.
    cancelled: Cell<bool>,
    // Serial map queue only. A failed initial upload poisons the whole scene.
    submitted: RefCell<Vec<metal::CommandBuffer>>,
}

/// What Metal reported for a set of tracked command buffers.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Retired {
    /// Every buffer completed successfully.
    Clean,
    /// At least one buffer has not finished yet.
    Busy,
    /// iOS refused GPU work from a background app.
    Refused,
    /// Any other command buffer error.
    Failed,
}

#[allow(unexpected_cfgs)] // objc 0.2 msg_send! expands its own cargo-clippy cfg.
fn command_error(cmd: &metal::CommandBufferRef) -> isize {
    use metal::foreign_types::ForeignTypeRef;
    use metal::objc::{msg_send, runtime::Object, sel, sel_impl};
    let raw = cmd.as_ptr().cast::<Object>();
    // SAFETY: `error` is a nullable NSError property of a live MTLCommandBuffer
    // and `code` an NSInteger property of NSError.
    unsafe {
        let error: *mut Object = msg_send![raw, error];
        if error.is_null() {
            0
        } else {
            msg_send![error, code]
        }
    }
}

fn classify(status: metal::MTLCommandBufferStatus, code: impl FnOnce() -> isize) -> Retired {
    use metal::MTLCommandBufferStatus::{Completed, Error};
    match status {
        Completed => Retired::Clean,
        Error if code() == metal::MTLCommandBufferError::NotPermitted as isize => Retired::Refused,
        Error => Retired::Failed,
        _ => Retired::Busy,
    }
}

// Worst outcome first: a failure outranks a refusal, which outranks work
// still in flight.
fn combine(a: Retired, b: Retired) -> Retired {
    let rank = |r| match r {
        Retired::Clean => 0,
        Retired::Busy => 1,
        Retired::Refused => 2,
        Retired::Failed => 3,
    };
    if rank(b) > rank(a) {
        b
    } else {
        a
    }
}

fn retired(commands: &[metal::CommandBuffer]) -> Retired {
    commands.iter().fold(Retired::Clean, |all, cmd| {
        combine(all, classify(cmd.status(), || command_error(cmd)))
    })
}

impl Atlas {
    fn new(gpu: Gpu, size: [u32; 2]) -> Option<Self> {
        let max = gpu.device.limits().max_texture_dimension_2d;
        if !size_fits(size[0], size[1], max) {
            return None;
        }
        let dead = Arc::new(AtomicBool::new(false));
        // Without a handler wgpu panics on validation and out-of-memory
        // errors. Record them instead; the next entry reports FATAL.
        let flag = dead.clone();
        gpu.device.on_uncaptured_error(Box::new(move |_| {
            flag.store(true, Ordering::Release);
        }));
        let flag = dead.clone();
        gpu.device.set_device_lost_callback(move |_, _| {
            flag.store(true, Ordering::Release);
        });
        Some(Self {
            gpu: Some(gpu),
            active: None,
            fx: None,
            timer: timing::Timing::default(),
            size,
            dead,
            cancelled: Cell::new(false),
            submitted: Default::default(),
        })
    }
    /// Prunes finished submissions. Any error kills the instance, because
    /// lost uploads cannot be replayed. A background refusal is recorded as a
    /// cancellation so the host can reopen silently.
    fn gpu_pending(&self) -> bool {
        let mut commands = self.submitted.borrow_mut();
        commands.retain(|cmd| match retired(std::slice::from_ref(cmd)) {
            Retired::Busy => true,
            Retired::Clean => false,
            outcome => {
                self.fail(outcome == Retired::Refused);
                false
            }
        });
        !commands.is_empty()
    }
    fn fail(&self, cancelled: bool) {
        if cancelled {
            self.cancelled.set(true);
        }
        self.dead.store(true, Ordering::Release);
    }
    /// Releases every GPU object this instance owns, including uploads that
    /// wgpu still queues for the next submission and only frees with the
    /// device. Call while holding the build permit when a fresh world is
    /// abandoned, so that world is gone before another build may start.
    fn retire(&mut self, cancelled: bool) {
        self.fail(cancelled);
        self.active = None;
        self.fx = None;
        self.submitted.get_mut().clear();
        self.gpu = None;
    }
    /// The status `atlas_draw` reports after `draw` returned `status`.
    fn outcome(&self, status: i32) -> i32 {
        if !self.dead.load(Ordering::Acquire) {
            status
        } else if self.cancelled.get() {
            CANCELLED
        } else {
            FATAL
        }
    }
}

// Runs `f` and converts a panic into `fallback`, marking the instance dead so
// that no later call reuses a half-updated renderer or device.
fn shield<T>(dead: &AtomicBool, fallback: T, f: impl FnOnce() -> T) -> T {
    if dead.load(Ordering::Acquire) {
        return fallback;
    }
    match catch_unwind(AssertUnwindSafe(f)) {
        Ok(value) => value,
        Err(_) => {
            dead.store(true, Ordering::Release);
            fallback
        }
    }
}

fn surface_status(error: &w::SurfaceError) -> i32 {
    match error {
        w::SurfaceError::OutOfMemory => FATAL,
        w::SurfaceError::Timeout
        | w::SurfaceError::Outdated
        | w::SurfaceError::Lost
        | w::SurfaceError::Other => RETRY,
    }
}

fn size_fits(w: u32, h: u32, max: u32) -> bool {
    (1..=max).contains(&w) && (1..=max).contains(&h)
}

fn pick_len(points: *const f32, count: u32) -> Option<usize> {
    (!points.is_null() && (1..=MAX_PICKS).contains(&count)).then_some(count as usize * 3)
}

// Records where a panic happened without depending on the UI or trace queue.
// Panics are caught at the C boundary, so this is diagnostics only.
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
    if layer.is_null() || w == 0 || h == 0 {
        return std::ptr::null_mut();
    }
    let opened = catch_unwind(AssertUnwindSafe(|| {
        if !report.is_null() {
            // SAFETY: the caller borrows a NUL-terminated path for this call only.
            if let Ok(path) = unsafe { CStr::from_ptr(report) }.to_str() {
                install_panic_report(path.into());
            }
        }
        // SAFETY: the Swift worker retains the layer until atlas_close.
        let gpu = unsafe { Gpu::apple(layer, [w, h]) };
        Atlas::new(gpu, [w, h]).map(|atlas| Box::into_raw(Box::new(atlas)))
    }));
    match opened {
        Ok(Some(ptr)) => ptr,
        _ => std::ptr::null_mut(),
    }
}
#[no_mangle]
unsafe extern "C" fn atlas_close(ptr: *mut Atlas) {
    if ptr.is_null() {
        return;
    }
    // SAFETY: the handle comes from atlas_open and is consumed exactly once.
    let atlas = unsafe { Box::from_raw(ptr) };
    // Mark first so a device-lost callback during teardown is harmless.
    atlas.dead.store(true, Ordering::Release);
    // A panic while dropping wgpu objects must not cross the C ABI. The
    // remaining fields are still released during unwinding.
    let _ = catch_unwind(AssertUnwindSafe(move || drop(atlas)));
}
#[no_mangle]
extern "C" fn atlas_floor(x: f32, z: f32) -> f32 {
    if !x.is_finite() || !z.is_finite() {
        return 0.;
    }
    catch_unwind(|| sky_world::relief::floor(x as f64, z as f64) as f32).unwrap_or(0.)
}

// Reads the last completed scene submission without waiting on the GPU.
// MetalFX is submitted separately and is deliberately not included here.
#[no_mangle]
unsafe extern "C" fn atlas_gpu_us(ptr: *const Atlas) -> u32 {
    // SAFETY: the host keeps the handle alive until atlas_close.
    let Some(a) = (unsafe { ptr.as_ref() }) else {
        return 0;
    };
    shield(&a.dead, 0, || a.timer.micros())
}

// Called only from the same serial queue as atlas_draw. An unopened
// scene has no pending tiles. The caller presents one final frame when done.
#[no_mangle]
unsafe extern "C" fn atlas_pending(ptr: *const Atlas, pump: u8, x: f32, y: f32, z: f32) -> u8 {
    // SAFETY: the host keeps the handle alive until atlas_close.
    let Some(a) = (unsafe { ptr.as_ref() }) else {
        return PENDING_FAILED;
    };
    let pending = shield(&a.dead, PENDING_FAILED, || {
        let Some(gpu) = &a.gpu else {
            return PENDING_FAILED;
        };
        let Some((_, scene)) = &a.active else {
            return 0;
        };
        let pending = if pump != 0 && x.is_finite() && y.is_finite() && z.is_finite() {
            scene.pump_map(gpu, Vec3::new(x, y, z))
        } else {
            scene.map_pending()
        };
        u8::from(pending) | (u8::from(a.gpu_pending()) << 1)
    });
    // Tile uploads may have raised an uncaptured device error.
    if a.dead.load(Ordering::Acquire) {
        PENDING_FAILED
    } else {
        pending
    }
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
        // try_recv: if the wait ended without running the callback, a
        // blocking recv would hang the render queue forever.
        if !matches!(rx.try_recv(), Ok(Ok(()))) {
            return false;
        }
        let data = slice.get_mapped_range();
        let size = self.depth.size();
        for p in points.chunks_exact_mut(3) {
            // NaN and negative coordinates saturate to 0 in the cast.
            let x = ((p[0] * size.width as f32) as u32).min(size.width - 1);
            let y = ((p[1] * size.height as f32) as u32).min(size.height - 1);
            // Depth came from the centre of this raster sample. Use that
            // same ray for unprojection, especially at grazing angles.
            p[0] = (x as f32 + 0.5) / size.width as f32;
            p[1] = (y as f32 + 0.5) / size.height as f32;
            let offset = (y * self.stride + x * 4) as usize;
            let mut bytes = [0; 4];
            bytes.copy_from_slice(&data[offset..offset + 4]);
            let depth = f32::from_le_bytes(bytes);
            // Infinite reverse-Z projection, same near plane as draw_scene.
            p[2] = if depth > 0. { 0.15 / depth } else { 0. };
        }
        drop(data);
        self.buffer.unmap();
        true
    }
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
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
    is_active: IsActive,
    context: *mut c_void,
) -> i32 {
    // SAFETY: the host serializes calls on its render queue until atlas_close.
    let Some(a) = (unsafe { ptr.as_mut() }) else {
        return FATAL;
    };
    let gate = Gate { is_active, context };
    let dead = a.dead.clone();
    let status = shield(&dead, FATAL, || {
        // SAFETY: Swift owns the frame struct and the packed [u, v, depth]
        // triples until this call returns.
        let fx = unsafe { fx.as_mut() };
        let picks = pick_len(points, count)
            .map(|len| unsafe { std::slice::from_raw_parts_mut(points, len) });
        draw(
            a,
            gate,
            [w, h],
            period,
            [x, y, z, yaw, pitch, fov, time],
            economy,
            picks,
            fx,
        )
    });
    // Any uncaptured error raised while encoding or submitting is fatal; a
    // background refusal or an abandoned build is a cancellation.
    a.outcome(status)
}

#[allow(clippy::too_many_arguments)]
fn draw(
    a: &mut Atlas,
    gate: Gate,
    size: [u32; 2],
    period: u8,
    [x, y, z, yaw, pitch, fov, time]: [f32; 7],
    economy: u8,
    picks: Option<&mut [f32]>,
    mut fx: Option<&mut ArcFXFrame>,
) -> i32 {
    if let Some(frame) = fx.as_deref_mut() {
        frame.queue = std::ptr::null_mut();
        frame.color = std::ptr::null_mut();
    }
    a.gpu_pending();
    if a.dead.load(Ordering::Acquire) {
        return FATAL;
    }
    // Before any heavy work.
    if !gate.open() {
        return CANCELLED;
    }
    if size[0] == 0 || size[1] == 0 {
        // The host view has no layout yet.
        return RETRY;
    }
    let Some(gpu) = a.gpu.as_mut() else {
        return FATAL;
    };
    if !size_fits(
        size[0],
        size[1],
        gpu.device.limits().max_texture_dimension_2d,
    ) {
        a.fail(false);
        return FATAL;
    }
    let sun = [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ][period as usize % 4];
    let preview = economy & 2 != 0;
    let economy = economy & 1 != 0;
    // Settled economy uses the light scene *and* spatial upscaling.
    // Keep the pre-existing direct economy preview while the camera moves.
    let upscale = !(preview && economy) && fx.is_some();
    if size != a.size || (!upscale && a.fx.is_some()) {
        a.fx = None;
        // A previous MetalFX presentation may have resized the layer to the
        // screen even when the renderer dimensions haven't changed.
        gpu.resize(size);
    }
    if size != a.size {
        if let Some((_, scene)) = &mut a.active {
            scene.resize(gpu, size);
        }
        a.size = size;
    }
    if a.active.as_ref().is_none_or(|(t, _)| *t != sun) {
        if !gate.open() {
            return CANCELLED;
        }
        // The previous world goes before the permit is requested.
        a.active = None;
        gpu.device.poll(w::Maintain::Wait);
        // Serializes this build with the flight world build. Held only for
        // the build itself, on this render queue, never across calls.
        let permit = crate::preparation::exclusive();
        // The host may have left while this queue waited for the permit.
        if !gate.open() {
            return CANCELLED;
        }
        let built = catch_unwind(AssertUnwindSafe(|| Renderer::atlas(gpu, size, sun)));
        let faulted = a.dead.load(Ordering::Acquire);
        match built {
            Ok(scene) if !faulted && gate.open() => a.active = Some((sun, scene)),
            built => {
                // Abandoned or failed: the new world, its queued uploads and
                // the device all go while the permit is still held.
                let cancelled = built.is_ok() && !faulted;
                drop(built);
                a.retire(cancelled);
                drop(permit);
                return if cancelled { CANCELLED } else { FATAL };
            }
        }
        drop(permit);
    }
    let Some(gpu) = a.gpu.as_ref() else {
        return FATAL;
    };
    let Some((_, scene)) = &a.active else {
        return FATAL;
    };
    let mut encoder = gpu.device.create_command_encoder(&Default::default());
    let mut present = None;
    let target = if upscale {
        let color = a.fx.get_or_insert_with(|| {
            crate::gpu::attachment(
                &gpu.device,
                size,
                gpu.format,
                1,
                w::TextureUsages::TEXTURE_BINDING,
            )
        });
        &*color
    } else {
        let Some(surface) = gpu.surface.as_ref() else {
            a.fail(false);
            return FATAL;
        };
        match surface.get_current_texture() {
            Ok(frame) => &present.insert(frame).texture,
            Err(error) => {
                let status = surface_status(&error);
                if status == RETRY {
                    if let Some(gpu) = a.gpu.as_mut() {
                        gpu.resize(size);
                    }
                } else {
                    a.fail(false);
                }
                return status;
            }
        }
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
    let pick = picks.is_some().then(|| PickFrame::new(gpu, size));
    let view_depth = pick
        .as_ref()
        .map(|p| p.depth.create_view(&Default::default()));
    scene.draw_map(
        gpu,
        &mut encoder,
        &view,
        Sample::map(Vec3::new(x, y, z), time),
        settings,
        view_depth.as_ref(),
    );
    if let Some(p) = &pick {
        p.copy(&mut encoder);
    }
    if a.dead.load(Ordering::Acquire) {
        return FATAL;
    }
    // Last chance before the GPU sees work. An unpresented drawable is
    // simply released.
    if !gate.open() {
        return CANCELLED;
    }
    let mut handles = None;
    if let (true, Some(color)) = (upscale, &a.fx) {
        // SAFETY: Swift submits on this same queue before it can resize,
        // release, or write the color texture on the next frame.
        let raw = unsafe {
            (
                color.as_hal::<Metal, _, _>(|t| t.map(|t| t.raw_handle().as_ptr().cast())),
                encoder.as_hal_mut::<Metal, _, _>(|e| e.map(|e| e.skyarc_queue())),
            )
        };
        let (Some(color), Some(queue)) = raw else {
            a.fail(false);
            return FATAL;
        };
        handles = Some((color, queue));
    }
    let cmd = encoder.finish();
    if !gate.open() {
        return CANCELLED;
    }
    // Swift sees MetalFX handles only for a frame that is really submitted.
    if let (Some(frame), Some((color, queue))) = (fx, handles) {
        frame.color = color;
        frame.queue = queue;
    }
    a.timer.start(true);
    let submitted = w::hal::metal::flight_time::track_submission(|| {
        gpu.queue.submit(Some(cmd));
    });
    a.timer.finish();
    if submitted.is_empty() {
        a.fail(false);
        return FATAL;
    }
    // This frame's own buffers decide whether a pick may be trusted.
    let frame_commands = pick.as_ref().map(|_| submitted.clone());
    a.submitted.get_mut().extend(submitted);
    if !gate.open() {
        return CANCELLED;
    }
    if let Some(frame) = present {
        frame.present();
    }
    if a.dead.load(Ordering::Acquire) {
        return FATAL;
    }
    if let (Some(p), Some(samples), Some(commands)) = (pick, picks, frame_commands) {
        // Resolve into a copy. Swift's buffer changes only for a pick whose
        // copy really completed, never for zeros from a refused or failed
        // frame that wgpu already counts as retired.
        let mut resolved = samples.to_vec();
        let mapped = p.resolve(gpu, &mut resolved);
        let outcome = retired(&commands);
        a.gpu_pending();
        match outcome {
            Retired::Refused => a.fail(true),
            Retired::Failed => a.fail(false),
            Retired::Clean | Retired::Busy => {}
        }
        if a.dead.load(Ordering::Acquire) {
            return FATAL;
        }
        if !mapped || outcome != Retired::Clean {
            return PICK_FAILED;
        }
        samples.copy_from_slice(&resolved);
    }
    DRAWN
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
        let mut tracked = Vec::new();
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
            let cmd = encoder.finish();
            // Tracking must see the real Metal buffers of every submission,
            // including the first one that carries the queued scene uploads.
            let submitted = w::hal::metal::flight_time::track_submission(|| {
                gpu.queue.submit(Some(cmd));
            });
            assert!(
                !submitted.is_empty(),
                "{time_of_day:?}: untracked submission"
            );
            tracked.extend(submitted);
        }
        // Outside a scope nothing is captured, and scopes never leak.
        assert!(w::hal::metal::flight_time::track_submission(|| ()).is_empty());
        let mut p = [0.5, 0.5, 0., 0.51, 0.5, 0., 0.49, 0.49, 0.];
        assert!(pick.resolve(&gpu, &mut p));
        assert_eq!(retired(&tracked), Retired::Clean, "{time_of_day:?}");
        eprintln!("{time_of_day:?} lake: {p:?}");
        for q in p.chunks_exact(3) {
            assert!((q[2] - 1000.).abs() < 1.);
        }
    }
    drop(target);
    drop(gpu);
    atlas_smoke_c_path(size);
}

// The exported draw path on a headless device: the offscreen MetalFX target
// needs no surface. Covers cancellation inside the build permit, tracked
// submissions, and a pick that is only accepted after Metal completed it.
#[cfg(all(test, target_os = "macos"))]
fn atlas_smoke_c_path(size: [u32; 2]) {
    use std::sync::atomic::AtomicU32;
    struct Script {
        calls: AtomicU32,
        // The gate closes on this call, 1-based. 0 keeps it open.
        close_on: u32,
    }
    extern "C" fn scripted(context: *mut c_void) -> bool {
        // SAFETY: the test keeps the script alive across atlas_draw.
        let s = unsafe { &*context.cast::<Script>() };
        let n = s.calls.fetch_add(1, Ordering::AcqRel) + 1;
        s.close_on == 0 || n < s.close_on
    }
    let open = || {
        let gpu = pollster::block_on(Gpu::open(None, size));
        Box::into_raw(Box::new(Atlas::new(gpu, size).unwrap()))
    };
    let draw = |atlas: *mut Atlas, script: &Script, points: &mut [f32]| {
        let mut frame = ArcFXFrame {
            queue: std::ptr::null_mut(),
            color: std::ptr::null_mut(),
        };
        let count = (points.len() / 3) as u32;
        let status = unsafe {
            atlas_draw(
                atlas,
                size[0],
                size[1],
                0,
                2440.,
                1019.6,
                -3218.,
                0.,
                -std::f32::consts::FRAC_PI_2,
                1.,
                1.,
                0,
                if count == 0 {
                    std::ptr::null_mut()
                } else {
                    points.as_mut_ptr()
                },
                count,
                &mut frame,
                Some(scripted),
                (script as *const Script).cast_mut().cast(),
            )
        };
        (status, frame)
    };

    // Gate calls while building: entry, before the old world goes, after the
    // permit, after the build. Closing on the fourth abandons a finished world.
    let atlas = open();
    let script = Script {
        calls: AtomicU32::new(0),
        close_on: 4,
    };
    let (status, frame) = draw(atlas, &script, &mut []);
    assert_eq!(status, CANCELLED);
    assert!(frame.queue.is_null() && frame.color.is_null());
    {
        let a = unsafe { &*atlas };
        assert!(
            a.gpu.is_none() && a.active.is_none(),
            "world kept after cancel"
        );
        assert!(a.cancelled.get() && a.dead.load(Ordering::Acquire));
        assert_eq!(
            unsafe { atlas_pending(atlas, 1, 0., 0., 0.) },
            PENDING_FAILED
        );
    }
    // A retired instance stays cancelled and never draws again.
    let idle = Script {
        calls: AtomicU32::new(0),
        close_on: 0,
    };
    assert_eq!(draw(atlas, &idle, &mut []).0, CANCELLED);
    assert_eq!(idle.calls.load(Ordering::Acquire), 0);
    unsafe { atlas_close(atlas) };
    // The permit was released, after the world.
    drop(crate::preparation::exclusive());

    // Closing on the third call: cancelled after the permit, before building.
    let atlas = open();
    let script = Script {
        calls: AtomicU32::new(0),
        close_on: 3,
    };
    assert_eq!(draw(atlas, &script, &mut []).0, CANCELLED);
    assert!(unsafe { &*atlas }.active.is_none());
    unsafe { atlas_close(atlas) };
    drop(crate::preparation::exclusive());

    // A full frame with a pick, through the tracked submission.
    let atlas = open();
    let mut p = [0.5, 0.5, 0., 0.51, 0.5, 0., 0.49, 0.49, 0.];
    let (status, frame) = draw(atlas, &idle, &mut p);
    assert_eq!(status, DRAWN);
    assert!(!frame.queue.is_null() && !frame.color.is_null());
    for q in p.chunks_exact(3) {
        assert!((q[2] - 1000.).abs() < 1., "{p:?}");
    }
    {
        let a = unsafe { &*atlas };
        assert!(a.active.is_some() && !a.dead.load(Ordering::Acquire));
        // The pick waited for completion; tracking drains without error.
        a.gpu.as_ref().unwrap().device.poll(w::Maintain::Wait);
        assert!(!a.gpu_pending());
        assert!(!a.dead.load(Ordering::Acquire));
    }
    let pending = unsafe { atlas_pending(atlas, 0, 0., 0., 0.) };
    assert_ne!(pending, PENDING_FAILED);
    assert_eq!(pending & 2, 0, "GPU bit set after completion");
    // Cancelled just before submission: the world is kept, nothing is
    // submitted, and Swift's pick buffer is untouched.
    let before = p;
    let late = Script {
        calls: AtomicU32::new(0),
        close_on: 3,
    };
    let (status, frame) = draw(atlas, &late, &mut p);
    assert_eq!(status, CANCELLED);
    assert!(frame.queue.is_null() && frame.color.is_null());
    assert_eq!(p, before);
    assert!(unsafe { &*atlas }.submitted.borrow().is_empty());
    unsafe { atlas_close(atlas) };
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
    } else if std::env::var_os("ATLAS_DUSK").is_some() {
        TimeOfDay::Dusk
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
        if std::env::var_os("ATLAS_SETTLE").is_some() {
            let eye = Vec3::new(v[1], v[2], v[3]);
            let start = std::time::Instant::now();
            while scene.pump_map(&gpu, eye) {
                assert!(start.elapsed().as_secs() < 30, "map did not settle");
                std::thread::sleep(std::time::Duration::from_millis(3));
            }
        }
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

// GPU-free checks of the C boundary. They never open a device.
#[cfg(test)]
mod boundary {
    use super::*;

    extern "C" fn host_flag(context: *mut c_void) -> bool {
        // SAFETY: tests pass a live AtomicBool.
        unsafe { &*context.cast::<AtomicBool>() }.load(Ordering::Acquire)
    }

    #[test]
    fn swift_signatures() {
        let _: unsafe extern "C" fn(*mut c_void, u32, u32, *const c_char) -> *mut Atlas =
            atlas_open;
        let _: unsafe extern "C" fn(*const Atlas, u8, f32, f32, f32) -> u8 = atlas_pending;
        let _: unsafe extern "C" fn(*const Atlas) -> u32 = atlas_gpu_us;
        let _: unsafe extern "C" fn(
            *mut Atlas,
            u32,
            u32,
            u8,
            f32,
            f32,
            f32,
            f32,
            f32,
            f32,
            f32,
            u8,
            *mut f32,
            u32,
            *mut ArcFXFrame,
            Option<extern "C" fn(*mut c_void) -> bool>,
            *mut c_void,
        ) -> i32 = atlas_draw;
        // The callback must stay a nullable C function pointer.
        assert_eq!(
            std::mem::size_of::<IsActive>(),
            std::mem::size_of::<usize>()
        );
    }

    #[test]
    fn null_handles_fail_closed() {
        let mut fx = ArcFXFrame {
            queue: 1 as *mut c_void,
            color: 1 as *mut c_void,
        };
        unsafe {
            assert!(atlas_open(std::ptr::null_mut(), 64, 64, std::ptr::null()).is_null());
            let layer = std::ptr::NonNull::<u8>::dangling().as_ptr().cast();
            assert!(atlas_open(layer, 0, 64, std::ptr::null()).is_null());
            assert!(atlas_open(layer, 64, 0, std::ptr::null()).is_null());
            assert_eq!(atlas_pending(std::ptr::null(), 1, 0., 0., 0.), 255);
            assert_eq!(atlas_gpu_us(std::ptr::null()), 0);
            let status = atlas_draw(
                std::ptr::null_mut(),
                64,
                64,
                0,
                0.,
                0.,
                0.,
                0.,
                0.,
                1.,
                0.,
                0,
                std::ptr::null_mut(),
                0,
                &mut fx,
                None,
                std::ptr::null_mut(),
            );
            assert_eq!(status, FATAL);
            atlas_close(std::ptr::null_mut());
        }
    }

    #[test]
    fn gate_follows_host() {
        let none = Gate {
            is_active: None,
            context: std::ptr::null_mut(),
        };
        assert!(none.open());
        let live = AtomicBool::new(true);
        let gate = Gate {
            is_active: Some(host_flag),
            context: (&live as *const AtomicBool).cast_mut().cast(),
        };
        assert!(gate.open());
        live.store(false, Ordering::Release);
        assert!(!gate.open());
    }

    #[test]
    fn panic_poisons_for_good() {
        let dead = AtomicBool::new(false);
        assert_eq!(shield(&dead, FATAL, || DRAWN), DRAWN);
        assert_eq!(shield(&dead, FATAL, || -> i32 { panic!("render") }), FATAL);
        assert!(dead.load(Ordering::Acquire));
        let mut ran = false;
        assert_eq!(
            shield(&dead, FATAL, || {
                ran = true;
                DRAWN
            }),
            FATAL
        );
        assert!(!ran, "a dead instance must not run GPU work again");
        assert_eq!(shield(&dead, PENDING_FAILED, || 0), PENDING_FAILED);
    }

    #[test]
    fn surface_errors() {
        for e in [
            w::SurfaceError::Timeout,
            w::SurfaceError::Outdated,
            w::SurfaceError::Lost,
            w::SurfaceError::Other,
        ] {
            assert_eq!(surface_status(&e), RETRY);
        }
        assert_eq!(surface_status(&w::SurfaceError::OutOfMemory), FATAL);
    }

    #[test]
    fn argument_bounds() {
        assert!(size_fits(1, 1, 8192));
        assert!(size_fits(8192, 8192, 8192));
        assert!(!size_fits(0, 10, 8192));
        assert!(!size_fits(10, 0, 8192));
        assert!(!size_fits(8193, 10, 8192));
        let mut p = [0f32; 3];
        assert_eq!(pick_len(p.as_mut_ptr(), 1), Some(3));
        assert_eq!(pick_len(p.as_mut_ptr(), 1024), Some(3072));
        assert_eq!(pick_len(p.as_mut_ptr(), 0), None);
        assert_eq!(pick_len(p.as_mut_ptr(), 1025), None);
        assert_eq!(pick_len(std::ptr::null(), 4), None);
        assert_eq!(atlas_floor(f32::NAN, 0.), 0.);
        assert_eq!(atlas_floor(0., f32::INFINITY), 0.);
    }

    #[test]
    fn metal_status_classification() {
        use metal::{MTLCommandBufferError as E, MTLCommandBufferStatus as S};
        let never = || -> isize { panic!("code read for a non-error status") };
        assert_eq!(classify(S::Completed, never), Retired::Clean);
        for busy in [S::NotEnqueued, S::Enqueued, S::Committed, S::Scheduled] {
            assert_eq!(classify(busy, never), Retired::Busy);
        }
        assert_eq!(
            classify(S::Error, || E::NotPermitted as isize),
            Retired::Refused
        );
        for code in [
            E::None,
            E::Internal,
            E::Timeout,
            E::OutOfMemory,
            E::InvalidResource,
        ] {
            assert_eq!(classify(S::Error, || code as isize), Retired::Failed);
        }
        use Retired::*;
        assert_eq!(combine(Clean, Busy), Busy);
        assert_eq!(combine(Refused, Busy), Refused);
        assert_eq!(combine(Busy, Refused), Refused);
        assert_eq!(combine(Refused, Failed), Failed);
        assert_eq!(combine(Failed, Clean), Failed);
        assert_eq!(retired(&[]), Clean);
    }

    fn retired_atlas() -> Atlas {
        Atlas {
            gpu: None,
            active: None,
            fx: None,
            timer: timing::Timing::default(),
            size: [64, 64],
            dead: Arc::new(AtomicBool::new(false)),
            cancelled: Cell::new(false),
            submitted: Default::default(),
        }
    }

    #[test]
    fn cancellation_and_faults_report_distinct_codes() {
        let mut a = retired_atlas();
        assert_eq!(a.outcome(DRAWN), DRAWN);
        a.retire(true);
        assert_eq!(a.outcome(DRAWN), CANCELLED);
        assert_eq!(a.outcome(FATAL), CANCELLED);
        let mut b = retired_atlas();
        b.retire(false);
        assert_eq!(b.outcome(DRAWN), FATAL);
        // A refusal after a fault still reports the instance as spent.
        b.fail(true);
        assert_eq!(b.outcome(DRAWN), CANCELLED);
        let c = retired_atlas();
        c.fail(false);
        assert_eq!(c.outcome(PICK_FAILED), FATAL);
    }

    #[test]
    fn a_retired_instance_fails_closed() {
        for cancelled in [false, true] {
            let mut a = retired_atlas();
            a.retire(cancelled);
            let ptr = Box::into_raw(Box::new(a));
            let mut p = [0.5f32, 0.5, 7.];
            let mut fx = ArcFXFrame {
                queue: 1 as *mut c_void,
                color: 1 as *mut c_void,
            };
            unsafe {
                assert_eq!(atlas_pending(ptr, 1, 0., 0., 0.), PENDING_FAILED);
                assert_eq!(atlas_gpu_us(ptr), 0);
                let status = atlas_draw(
                    ptr,
                    64,
                    64,
                    0,
                    0.,
                    0.,
                    0.,
                    0.,
                    0.,
                    1.,
                    0.,
                    0,
                    p.as_mut_ptr(),
                    1,
                    &mut fx,
                    None,
                    std::ptr::null_mut(),
                );
                assert_eq!(status, if cancelled { CANCELLED } else { FATAL });
                atlas_close(ptr);
            }
            assert_eq!(p, [0.5, 0.5, 7.]);
        }
    }

    #[test]
    fn a_live_instance_without_a_device_fails_closed() {
        // Not retired, but the device is gone: never a panic, never drawn.
        let ptr = Box::into_raw(Box::new(retired_atlas()));
        let mut fx = ArcFXFrame {
            queue: std::ptr::null_mut(),
            color: std::ptr::null_mut(),
        };
        unsafe {
            assert_eq!(atlas_pending(ptr, 1, 0., 0., 0.), PENDING_FAILED);
            let status = atlas_draw(
                ptr,
                64,
                64,
                0,
                0.,
                0.,
                0.,
                0.,
                0.,
                1.,
                0.,
                0,
                std::ptr::null_mut(),
                0,
                &mut fx,
                None,
                std::ptr::null_mut(),
            );
            assert_eq!(status, FATAL);
            atlas_close(ptr);
        }
    }
}

#[cfg(test)]
#[test]
#[ignore]
fn flight159() {
    let dir = std::path::PathBuf::from(std::env::var("ATLAS_SHOTS").unwrap());
    let size = [1024, 640];
    let gpu = pollster::block_on(Gpu::open(None, size));
    let target =
        crate::gpu::attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let period = if std::env::var_os("ATLAS_NIGHT").is_some() {
        TimeOfDay::Night
    } else if std::env::var_os("ATLAS_SUNSET").is_some() {
        TimeOfDay::Sunset
    } else if std::env::var_os("ATLAS_DUSK").is_some() {
        TimeOfDay::Dusk
    } else {
        TimeOfDay::Day
    };
    let scene=Renderer::for_period(&gpu,size,1,period);
 let flight=crate::session::Session::new(0,true);
 let start_id=std::env::var("INDEX").unwrap().parse::<u32>().unwrap();
    let buf = gpu.device.create_buffer(&w::BufferDescriptor {
        label: None,
        size: u64::from(size[0] * size[1] * 4),
        usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    for (i,camera) in [0_u8,7].into_iter().enumerate() {
 let n=start_id+i as u32;
 scene.prime_view(&gpu,&flight,camera);
 let mut enc = gpu.device.create_command_encoder(&Default::default());
 let view = target.create_view(&Default::default());
 scene.draw(&gpu,&mut enc,&view,&flight,Settings{camera,time_of_day:period,..Default::default()},None);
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
        let out = dir.join(format!("{:02}.png", n));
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

// A1B 159
#[test]
#[ignore]
fn timed_159() {
    let dir = std::path::PathBuf::from(std::env::var("ATLAS_SHOTS").unwrap());
    let size = [1024, 640];
    let gpu = pollster::block_on(Gpu::open(None, size));
    let target =
        crate::gpu::attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let period = if std::env::var_os("ATLAS_NIGHT").is_some() {
        TimeOfDay::Night
    } else if std::env::var_os("ATLAS_SUNSET").is_some() {
        TimeOfDay::Sunset
    } else if std::env::var_os("ATLAS_DUSK").is_some() {
        TimeOfDay::Dusk
    } else {
        TimeOfDay::Day
    };
    let scene = Renderer::atlas(&gpu, size, period);
    for line in std::fs::read_to_string(dir.join("views.txt"))
        .unwrap()
        .lines()
    {
        let v: Vec<f32> = line
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect();
        if std::env::var_os("ATLAS_SETTLE").is_some() {
            let eye = Vec3::new(v[1], v[2], v[3]);
            let start = std::time::Instant::now();
            while scene.pump_map(&gpu, eye) {
                assert!(start.elapsed().as_secs() < 30, "map did not settle");
                std::thread::sleep(std::time::Duration::from_millis(3));
            }
        }
        let mut file=std::fs::OpenOptions::new().create(true).append(true).open("/tmp/sky163/time-159.csv").unwrap();
        use std::io::Write;
        for repeat in 0..=120 {
        let now=std::time::Instant::now();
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
        gpu.queue.submit(Some(enc.finish()));
        gpu.device.poll(w::Maintain::Wait);
        let ms=now.elapsed().as_secs_f64()*1000.;
        if repeat>0 {writeln!(file,"{:02},{repeat},{ms:.4}",v[0] as u32).unwrap();}
        }
    }
}
