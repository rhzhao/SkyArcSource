//! Offscreen Dev reference for the paired tree-shadow review (Arc 07, clear
//! day and dusk). It runs the shipping `Renderer::draw`, including its own
//! software rays and final filter, at one sample per native pixel, without
//! HUD. Only the camera is supplied by the caller.
//!
//! `eye` and `vp` follow `Sample::camera_at`: metres relative to
//! `session.sample().p`, reverse-Z. World coordinates are not accepted.
use super::{attachment, w, Gpu, Renderer, Settings, TimeOfDay, OUTPUT};
use crate::session::Session;
use glam::{Mat4, Vec3};
use metal::objc::rc::autoreleasepool;
use std::{
    sync::{atomic::Ordering, mpsc},
    time::{Duration, Instant},
};
use w::hal::metal::flight_time::track_submission;

/// Beyond this distance from the aircraft the view is a fixed lookout. Keep it
/// equal to `LOOKOUT` in apple/tree_run.rs, or the pair streams different trees.
const LOOKOUT: f32 = 256.;
const SETTLE_LIMIT: Duration = Duration::from_secs(30);
const UPLOAD_INTERVAL: Duration = Duration::from_millis(50);

/// Set when the host leaves the foreground, where iOS refuses GPU work.
fn cancelled() -> bool {
    crate::apple::tree_review::CANCELLED.load(Ordering::Acquire)
}

/// Camera slot that selects the streaming and tree-index centre. Chase views
/// follow the aircraft (0), lookouts follow the eye (8), as in the game.
pub(crate) fn camera_slot(eye: Vec3) -> u8 {
    if eye.length() > LOOKOUT {
        8
    } else {
        0
    }
}

pub(crate) struct Backend {
    // Taken first on drop, so the device can retire the scene while it lives.
    renderer: Option<Renderer>,
    view: w::TextureView,
    target: w::Texture,
    gpu: Gpu,
    size: [u32; 2],
    period: TimeOfDay,
    drawn: bool,
}

impl Backend {
    pub(crate) fn streaming(&self) -> bool {
        self.renderer.as_ref().unwrap().map_pending()
    }
    pub(crate) fn evidence(&self) -> String {
        format!(
            "gpu={} renderer=Dev wgsl_software_queries=true streaming={} {} bytes={}",
            self.gpu.name,
            self.streaming(),
            self.renderer.as_ref().unwrap().stats(),
            allocated(&self.gpu.device)
        )
    }
    /// `period`: 0 day, 1 dusk. The ridge bake belongs to the period, so each
    /// period needs its own backend. Drop the previous one first.
    /// Panics if the host is suspended meanwhile.
    pub(crate) fn new(size: [u32; 2], period: u8) -> Self {
        assert!(size[0] > 0 && size[1] > 0, "empty review target");
        let period = match period {
            0 => TimeOfDay::Day,
            1 => TimeOfDay::Dusk,
            _ => panic!("tree review covers day (0) and dusk (1), not {period}"),
        };
        assert!(!cancelled(), "suspended");
        autoreleasepool(|| {
            // `Gpu::open` is desktop only. Without a surface this is the same path.
            let gpu = pollster::block_on(Gpu::connect(Gpu::instance(), None, size));
            assert_eq!(gpu.format, OUTPUT);
            let renderer = build(&gpu, size, period);
            let target = attachment(&gpu.device, size, OUTPUT, 1, w::TextureUsages::COPY_SRC);
            let view = target.create_view(&Default::default());
            let backend = Self {
                renderer: Some(renderer),
                view,
                target,
                gpu,
                size,
                period,
                drawn: false,
            };
            // Scene uploads must not be billed to the first measured frame.
            assert!(
                flush(&backend.gpu.device, &backend.gpu.queue),
                "suspended, or Metal rejected the scene uploads"
            );
            backend
        })
    }

    /// Returns (wall ms, GPU ms). Wall time runs from the start of CPU encoding
    /// until Metal completes the frame. Settling, readback and wgpu cleanup are
    /// outside it. GPU time is NaN when the driver gives no timestamps. Both are
    /// NaN if the frame is invalid: the host was suspended, settling timed out
    /// or Metal rejected the work. Discard it. `rgba` refuses to read it.
    pub(crate) fn render(
        &mut self,
        session: &Session,
        eye: Vec3,
        vp: Mat4,
        settle: bool,
    ) -> (f64, f64) {
        check(session, eye, vp);
        autoreleasepool(|| self.render_in_pool(session, eye, vp, settle))
    }

    fn render_in_pool(
        &mut self,
        session: &Session,
        eye: Vec3,
        vp: Mat4,
        settle: bool,
    ) -> (f64, f64) {
        self.drawn = false;
        let camera = camera_slot(eye);
        if settle && !self.settle(session, camera, eye) {
            return (f64::NAN, f64::NAN);
        }
        let settings = Settings {
            camera,
            time_of_day: self.period,
            ..Default::default()
        };
        let renderer = self.renderer.as_ref().unwrap();

        let start = Instant::now();
        let mut encoder = self.gpu.device.create_command_encoder(&Default::default());
        renderer.review_view.set(Some((eye, vp)));
        renderer.draw(&self.gpu, &mut encoder, &self.view, session, settings, None);
        renderer.review_view.set(None);
        let commands = encoder.finish();
        if cancelled() {
            eprintln!("Tree review: suspended before submission");
            return (f64::NAN, f64::NAN);
        }
        let _busy = crate::apple::tree_run::submit();
        let submitted = track_submission(|| {
            self.gpu.queue.submit(Some(commands));
        });
        // wgpu polls its fence with 1 ms sleeps, too coarse for this clock.
        for command in &submitted {
            command.wait_until_completed();
        }
        let wall = start.elapsed().as_secs_f64() * 1e3;

        // Retire staging and evicted terrain now, outside the measurement.
        let _ = self.gpu.device.poll(w::Maintain::Wait);
        if !completed(&submitted) {
            eprintln!("Tree review: Metal did not complete the frame");
            return (f64::NAN, f64::NAN);
        }
        self.drawn = true;
        (wall, gpu_ms(&submitted))
    }

    /// Tightly packed sRGB RGBA8 of the last frame, top row first. Separate
    /// from `render`, with a transfer buffer that lives only for this call.
    /// Panics if the host is suspended.
    pub(crate) fn rgba(&self) -> Vec<u8> {
        assert!(self.drawn, "no completed frame to read");
        autoreleasepool(|| self.read_in_pool())
    }

    fn read_in_pool(&self) -> Vec<u8> {
        let [width, height] = self.size;
        let row = width as usize * 4;
        let stride = (width * 4).next_multiple_of(w::COPY_BYTES_PER_ROW_ALIGNMENT);
        let d = &self.gpu.device;
        let buffer = d.create_buffer(&w::BufferDescriptor {
            label: Some("Tree review pixels"),
            size: u64::from(stride) * u64::from(height),
            usage: w::BufferUsages::COPY_DST | w::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let mut encoder = d.create_command_encoder(&Default::default());
        encoder.copy_texture_to_buffer(
            self.target.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &buffer,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(stride),
                    rows_per_image: None,
                },
            },
            self.target.size(),
        );
        let commands = encoder.finish();
        assert!(!cancelled(), "suspended");
        let _busy = crate::apple::tree_run::submit();
        let submitted = track_submission(|| {
            self.gpu.queue.submit(Some(commands));
        });
        let slice = buffer.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |result| {
            let _ = tx.send(result);
        });
        let _ = d.poll(w::Maintain::Wait);
        rx.recv().unwrap().expect("map review pixels");
        assert!(completed(&submitted), "Metal did not complete the readback");
        let mut pixels = Vec::with_capacity(row * height as usize);
        {
            let mapped = slice.get_mapped_range();
            for line in mapped.chunks_exact(stride as usize) {
                pixels.extend_from_slice(&line[..row]);
            }
        }
        buffer.unmap();
        pixels
    }

    // Load every tile the budget allows around the same centre `draw` will use.
    fn settle(&self, session: &Session, camera: u8, eye: Vec3) -> bool {
        let renderer = self.renderer.as_ref().unwrap();
        let (focus, drift) = session.sample().streaming_focus(camera, eye);
        let start = Instant::now();
        loop {
            if cancelled() {
                eprintln!("Tree review: suspended while settling");
                return false;
            }
            {
                let mut terrain = renderer.terrain.borrow_mut();
                terrain.advance(&self.gpu.device, &renderer.land.tiles, focus, drift, true);
                if !terrain.unsettled() {
                    break;
                }
            }
            if start.elapsed() > SETTLE_LIMIT {
                eprintln!("Tree review: terrain did not settle. {}", renderer.stats());
                return false;
            }
            // A tile may still be in the hands of the terrain worker.
            std::thread::sleep(Duration::from_millis(1));
        }
        let flushed = flush(&self.gpu.device, &self.gpu.queue);
        if !flushed {
            eprintln!("Tree review: suspended, or Metal rejected the terrain uploads");
        }
        flushed
    }
}

// wgpu keeps a staging copy of every new buffer until the next submission. The
// whole city would exist twice at the end of the build. Submit finished uploads
// as it proceeds, so their copies are released early. The scene is the same.
fn build(gpu: &Gpu, size: [u32; 2], period: TimeOfDay) -> Renderer {
    let (device, queue) = (gpu.device.clone(), gpu.queue.clone());
    let (done, building) = mpsc::channel::<()>();
    std::thread::scope(|scope| {
        let done = done; // close before scope joins, even on unwind
        let uploads = scope.spawn(move || {
            // Dropping `done`, also by a panicking build, ends this loop.
            while let Err(mpsc::RecvTimeoutError::Timeout) = building.recv_timeout(UPLOAD_INTERVAL)
            {
                if !autoreleasepool(|| flush(&device, &queue)) {
                    return false;
                }
            }
            true
        });
        let renderer = Renderer::for_period(gpu, size, 1, period);
        drop(done);
        assert!(
            uploads.join().unwrap(),
            "suspended, or Metal rejected the scene uploads"
        );
        renderer
    })
}

// Submit queued uploads on their own and wait for them.
fn flush(device: &w::Device, queue: &w::Queue) -> bool {
    if cancelled() {
        return false;
    }
    let _busy = crate::apple::tree_run::submit();
    let submitted = track_submission(|| {
        queue.submit(std::iter::empty());
    });
    let _ = device.poll(w::Maintain::Wait);
    // Empty when nothing was queued.
    submitted.is_empty() || completed(&submitted)
}

impl Drop for Backend {
    fn drop(&mut self) {
        // Submits nothing, so it is also safe once suspended.
        autoreleasepool(|| {
            drop(self.renderer.take());
            let _ = self.gpu.device.poll(w::Maintain::Wait);
        });
    }
}

// Fail loudly instead of producing a pair that does not compare the same scene.
fn check(session: &Session, eye: Vec3, vp: Mat4) {
    assert!(
        !session.is_arc49() && !session.is_quad(),
        "review uses Arc 07 only"
    );
    assert!(session.rays, "review needs scene rays");
    assert!(
        session.weather == 0 && session.visibility_m() == 0.,
        "review needs clear weather"
    );
    assert!(eye.is_finite() && vp.is_finite(), "invalid review camera");
    // A perspective matrix has w = 0 at its own eye.
    let w = (vp * eye.extend(1.)).w;
    assert!(w.abs() < 0.25, "eye and vp disagree: w = {w}");
}

// Same figure as `bytes` in the A1 evidence line.
fn allocated(device: &w::Device) -> u64 {
    // SAFETY: only reads a property. The raw device never leaves the closure.
    unsafe {
        device.as_hal::<w::hal::api::Metal, _, _>(|d| {
            d.map_or(0, |d| d.raw_device().lock().current_allocated_size())
        })
    }
}

fn completed(commands: &[metal::CommandBuffer]) -> bool {
    !commands.is_empty()
        && commands
            .iter()
            .all(|c| c.status() == metal::MTLCommandBufferStatus::Completed)
}

// First GPU start to last GPU end over the whole submission, including any
// upload commands wgpu puts in front of the frame.
#[allow(unexpected_cfgs)] // objc 0.2 msg_send! expands its own cargo-clippy cfg.
fn gpu_ms(commands: &[metal::CommandBuffer]) -> f64 {
    use metal::foreign_types::ForeignType;
    use metal::objc::{msg_send, runtime::Object, sel, sel_impl};
    let (mut first, mut last) = (f64::INFINITY, 0f64);
    for command in commands {
        let raw = command.as_ptr().cast::<Object>();
        // SAFETY: both are CFTimeInterval properties of a live, completed
        // MTLCommandBuffer retained by `commands`.
        let (start, end): (f64, f64) =
            unsafe { (msg_send![raw, GPUStartTime], msg_send![raw, GPUEndTime]) };
        if start > 0. && end >= start {
            first = first.min(start);
            last = last.max(end);
        }
    }
    if last > first {
        (last - first) * 1e3
    } else {
        f64::NAN
    }
}
