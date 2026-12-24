//! Arc07 tree-shadow review. Drives the shipping A1 encoder off screen, with
//! no HUD, scaler or drawable. Diagnostic only (`tree-review`).
//!
//! `eye` is relative to `session.sample().p` and `vp` maps that same local
//! space to clip space, exactly as returned by `Sample::camera_at`,
//! `route::Pose::camera` and `nora::camera`. The aspect of `vp` must match
//! `size`. Call from one worker thread, never from the UI thread.
use super::{
    ray,
    render::{shared, View},
    scene::{Scene, Targets},
};
use crate::session::Session;
use glam::{Mat4, Vec3};
use metal::*;
use objc::{msg_send, rc::autoreleasepool, sel, sel_impl};
use std::time::Instant;

/// 原生, the highest A1 setting: hardware RT at native resolution. It runs the
/// general RT library, as the application does. With 1 (均衡) this off-screen
/// target stays native, but the encoder picks the daylight or clear-dusk one.
const QUALITY: u8 = 2;
/// A camera farther than this from the aircraft is a fixed lookout. Streaming
/// must then follow the eye (camera >= 8), or the park loses its trees.
const LOOKOUT: f32 = 256.;

pub(crate) struct Backend {
    d: Device,
    q: CommandQueue,
    // Optional only so that Drop can release them inside a pool.
    scene: Option<Scene>,
    targets: Option<Targets>,
    size: [u32; 2],
    period: u8,
    frames: u32,
}

impl Backend {
    /// Blocks while the city, acceleration structures and pipelines build.
    /// Panics without hardware ray tracing. There is no raster fallback here.
    pub(crate) fn streaming(&self) -> bool {
        self.scene.as_ref().unwrap().streaming()
    }
    pub(crate) fn new(size: [u32; 2], period: u8) -> Self {
        assert!(period < 2, "tree review covers 0 day and 1 dusk");
        assert!(size[0] > 0 && size[1] > 0, "empty tree review target");
        autoreleasepool(|| {
            let d = Device::system_default().expect("Metal unavailable");
            // Refuse before the expensive build.
            ray::support(&d).expect("hardware ray tracing required");
            let q = d.new_command_queue();
            let scene = Scene::build(&d, &q, Default::default()).expect("A1 scene");
            assert!(scene.supports_rt(), "A1 scene fell back to raster");
            let targets = Targets::new(&d, size).expect("tree review targets");
            eprintln!(
                "Tree review A1 • {} • {size:?} native, 1 sample • period {period} • {} B",
                d.name(),
                d.current_allocated_size()
            );
            Self {
                d,
                q,
                scene: Some(scene),
                targets: Some(targets),
                size,
                period,
                frames: 0,
            }
        })
    }

    /// Returns (wall ms, GPU ms). Wall time runs from the start of encoding
    /// until the GPU has finished. Settling happens before the clock starts.
    /// The first call also initializes the scene and must not be a sample.
    pub(crate) fn render(
        &mut self,
        session: &Session,
        eye: Vec3,
        vp: Mat4,
        settle: bool,
    ) -> (f64, f64) {
        assert!(
            !session.is_arc49() && !session.is_quad(),
            "tree review is Arc07 only"
        );
        assert!(
            session.weather == 0 && session.visibility == 0,
            "tree review needs clear weather"
        );
        assert!(eye.is_finite() && vp.is_finite(), "invalid review camera");
        let view = View {
            vp,
            eye,
            pose: session.sample(),
            camera: if eye.length() > LOOKOUT { 8 } else { 0 },
            period: self.period,
            quality: QUALITY,
            preview: false,
            map: false,
            rays: true,
        };
        let Self {
            d,
            q,
            scene,
            targets,
            frames,
            ..
        } = self;
        let scene = scene.as_mut().unwrap();
        let targets = targets.as_ref().unwrap();
        autoreleasepool(|| {
            if settle {
                scene.settle_only(d, &view);
            }
            let start = Instant::now();
            let cmd = q.new_command_buffer();
            cmd.set_label("Tree review");
            scene.encode(d, cmd, targets, &view, Some(session), false);
            cmd.commit();
            cmd.wait_until_completed();
            let wall = start.elapsed().as_secs_f64() * 1e3;
            // Never report the time or image of a failed frame.
            assert_eq!(
                cmd.status(),
                MTLCommandBufferStatus::Completed,
                "tree review frame failed"
            );
            // Set by the encoder from the pipelines it actually used:
            // 0 raster, 1 general RT, 2 daylight RT, 3 clear-dusk RT.
            let library = scene.experiment218.library;
            assert!((1..=3).contains(&library), "frame did not use hardware RT");
            assert!(!settle || !scene.streaming(), "terrain did not settle");
            let (begin, end): (f64, f64) =
                unsafe { (msg_send![cmd, GPUStartTime], msg_send![cmd, GPUEndTime]) };
            let gpu = if begin > 0. && end > begin {
                (end - begin) * 1e3
            } else {
                f64::NAN
            };
            if *frames == 0 {
                eprintln!("Tree review A1 first frame {wall:.1} ms includes initialization");
            }
            *frames += 1;
            (wall, gpu)
        })
    }

    /// Last rendered frame, tightly packed from the top left, sRGB encoded.
    /// A separate submission, so it never enters a sample of `render`.
    pub(crate) fn rgba(&self) -> Vec<u8> {
        assert!(self.frames > 0, "no tree review frame to read");
        let [w, h] = self.size.map(u64::from);
        let bytes = w * h * 4;
        autoreleasepool(|| {
            let read = shared(&self.d, bytes).expect("tree review readback");
            let cmd = self.q.new_command_buffer();
            let blit = cmd.new_blit_command_encoder();
            blit.copy_from_texture_to_buffer(
                &self.targets.as_ref().unwrap().color,
                0,
                0,
                MTLOrigin { x: 0, y: 0, z: 0 },
                MTLSize {
                    width: w,
                    height: h,
                    depth: 1,
                },
                &read,
                0,
                w * 4,
                bytes,
                MTLBlitOption::None,
            );
            blit.end_encoding();
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(
                cmd.status(),
                MTLCommandBufferStatus::Completed,
                "tree review readback failed"
            );
            // SAFETY: a live shared allocation of at least `bytes` bytes, and
            // the only command that writes it has completed.
            let mut data =
                unsafe { std::slice::from_raw_parts(read.contents().cast::<u8>(), bytes as usize) }
                    .to_vec();
            for c in data.chunks_exact_mut(4) {
                c.swap(0, 2);
                c[3] = 255; // compose_fs presents an opaque image.
            }
            data
        })
    }

    /// Drops the cached foliage depth, so the next frame rebuilds it. Use it to
    /// time a tree-shadow update, or to compare a cached and a rebuilt frame.
    #[allow(dead_code)]
    pub(crate) fn invalidate_shadows(&mut self) {
        self.scene.as_mut().unwrap().invalidate_shadows();
    }

    /// One line to store beside the samples.
    #[allow(dead_code)]
    pub(crate) fn evidence(&self) -> String {
        let scene = self.scene.as_ref().unwrap();
        format!(
            "gpu={} rt_support={} rt_library={} planar={} streaming={} quality={QUALITY} size={}x{} period={} frames={} bytes={}",
            self.d.name(),
            ray::supported(&self.d) && scene.supports_rt(),
            scene.experiment218.library,
            scene.planar_encoded,
            scene.streaming(),
            self.size[0],
            self.size[1],
            self.period,
            self.frames,
            self.d.current_allocated_size()
        )
    }
}

impl Drop for Backend {
    fn drop(&mut self) {
        // Every submission was waited for, so nothing still reads these.
        autoreleasepool(|| {
            self.targets = None;
            self.scene = None;
        });
    }
}
