//! A1 flight defaults to W4. Other builds can opt in. Keep a single prior resolve
//! per scene, never carry samples across view/scene/lighting discontinuities.
//! Static geometry, shadow caches, reflection and RT remain contemporaneous.
use super::{
    frame::Uniforms,
    pipeline::{self, Pipe, COLOR},
    render::{texture, View, W4Input},
};
use glam::{Mat4, Vec3};
use metal::*;

#[derive(Clone, Copy)]
struct Camera {
    vp: Mat4,
    origin: Vec3,
    eye: Vec3,
    time: f32,
    size: [u32; 2],
    view: [u8; 3],
    sun: [f32; 4],
    sky: [f32; 3],
}
impl Camera {
    fn read(v: &View, u: &Uniforms, size: [u32; 2]) -> Option<Self> {
        let near = v.vp.row(2);
        // The flight camera uses an infinite reverse-Z projection.
        if !v.vp.is_finite()
            || !v.pose.p.is_finite()
            || !v.eye.is_finite()
            || !v.pose.time.is_finite()
            || near.truncate() != Vec3::ZERO
            || near.w <= 0.
            || !v.vp.inverse().is_finite()
        {
            return None;
        }
        Some(Self {
            vp: v.vp,
            origin: v.pose.p,
            eye: v.eye,
            time: v.pose.time,
            size,
            view: [v.camera, v.period, v.quality],
            sun: u.sun,
            sky: [u.climate[0], u.atmosphere[0], u.canopy_origin[3]],
        })
    }
    fn focal(&self) -> f32 {
        self.vp.row(1).truncate().length() * self.size[1] as f32 * 0.5
    }
    fn prior(&self, old: Self) -> Option<Mat4> {
        let dt = self.time - old.time;
        if self.view != old.view
            || self.size != old.size
            || self.sun != old.sun
            || self.sky != old.sky
            || !(0.0 < dt && dt <= 0.10)
            || ((self.origin - old.origin) + (self.eye - old.eye)).length_squared() > 100. * 100.
            || self.vp.row(3).truncate().dot(old.vp.row(3).truncate()) < 0.96
            || self
                .vp
                .row(1)
                .truncate()
                .normalize()
                .dot(old.vp.row(1).truncate().normalize())
                < 0.96
            || (self.focal() / old.focal() - 1.).abs() > 0.05
        {
            return None;
        }
        // v.vp is relative to the aircraft position, NOT the world origin.
        let mat = old.vp * Mat4::from_translation(self.origin - old.origin) * self.vp.inverse();
        mat.is_finite().then_some(mat)
    }
}

// Interpret the setting at 30 Hz. Cap the influence of older samples
// at high rates, so the current lighting always gets a meaningful share.
fn weight_for_step(reference: f32, dt: f32) -> f32 {
    reference.powf(30. * dt).min(0.79)
}

struct Pair {
    size: [u32; 2],
    buffers: [Texture; 2],
    write: usize,
}

// The packaged client must not depend on a shell or a debugger to enable W4.
#[cfg(feature = "a1-flight")]
pub(super) fn configured_weight() -> Option<f32> {
    Some(0.70)
}

#[cfg(not(feature = "a1-flight"))]
pub(super) fn configured_weight() -> Option<f32> {
    std::env::var("SKYARC_WINDOW")
        .ok()
        .and_then(|s| s.parse::<f32>().ok())
        .filter(|v| *v > 0. && *v <= 0.90)
}

#[derive(Default)]
pub(super) struct History {
    pipe: Option<Pipe>,
    storage: Option<Pair>,
    last: Option<Camera>,
    weight: f32,
    #[cfg(test)]
    pub(super) applied: usize,
}
impl History {
    pub fn new(d: &DeviceRef) -> Self {
        let Some(weight) = configured_weight() else {
            return Self::default();
        };
        let pipe = match pipeline::facade_history(d) {
            Ok(p) => p,
            Err(err) => {
                eprintln!("Facade history unavailable: {err}");
                return Self::default();
            }
        };
        eprintln!("Arc07 native facade history weight={weight}");
        Self {
            pipe: Some(pipe),
            weight,
            ..Self::default()
        }
    }
    pub fn clear(&mut self) {
        self.last = None;
    }
    pub fn active(&self) -> bool {
        self.pipe.is_some()
    }
    fn ensure(&mut self, d: &DeviceRef, size: [u32; 2]) -> bool {
        if self.storage.as_ref().is_some_and(|s| s.size == size) {
            return true;
        }
        self.last = None;
        self.storage = None;
        let make = || texture(d, size, COLOR, false);
        let (Some(a), Some(b)) = (make(), make()) else {
            eprintln!("Disable facade history after allocation failure");
            self.pipe = None;
            return false;
        };
        self.storage = Some(Pair {
            size,
            buffers: [a, b],
            write: 0,
        });
        true
    }
    #[allow(clippy::too_many_arguments)]
    pub fn resolve(
        &mut self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        v: &View,
        u: &Uniforms,
        size: [u32; 2],
        input: &TextureRef,
        depth: &TextureRef,
        output: &TextureRef,
        linear: &SamplerStateRef,
        measured: bool,
    ) -> W4Input {
        let Some(camera) = Camera::read(v, u, size) else {
            self.clear();
            return W4Input::Off;
        };
        if !self.ensure(d, size) {
            return W4Input::Off;
        }
        let Some(pipe) = &self.pipe else { return W4Input::Off };
        let pair = self.storage.as_mut().unwrap();
        let prior = self.last.and_then(|old| camera.prior(old));
        let mut data = [0f32; 20];
        data[..16].copy_from_slice(&prior.unwrap_or(Mat4::IDENTITY).to_cols_array());
        data[16] = match (prior, self.last) {
            (Some(_), Some(old)) => weight_for_step(self.weight, camera.time - old.time),
            _ => 0.,
        };
        data[17] = v.vp.row(2).w;
        data[18] = camera.focal();
        let pass = RenderPassDescriptor::new();
        for (id, texture) in [(0, output), (1, &*pair.buffers[pair.write])] {
            let a = pass.color_attachments().object_at(id).unwrap();
            a.set_texture(Some(texture));
            a.set_load_action(MTLLoadAction::DontCare);
            a.set_store_action(MTLStoreAction::Store);
        }
        const NAME: &str = "Edge AA and grade";
        if measured {
            #[cfg(all(test, target_os = "macos"))]
            super::review::observe(pass, NAME);
            super::stages::attach(pass, NAME);
        }
        let e = cmd.new_render_command_encoder(pass);
        e.set_label(NAME);
        e.set_render_pipeline_state(pipe);
        e.set_fragment_texture(0, Some(input));
        e.set_fragment_texture(
            1,
            Some(if prior.is_some() {
                &pair.buffers[1 - pair.write]
            } else {
                input
            }),
        );
        e.set_fragment_texture(2, Some(depth));
        e.set_fragment_sampler_state(0, Some(linear));
        e.set_fragment_bytes(0, std::mem::size_of_val(&data) as u64, data.as_ptr().cast());
        e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        e.end_encoding();
        // Observe the same texture selection and weight that we just encoded,
        // before replacing the previous camera. No second projection test.
        let history_input = if prior.is_some() && data[16] > 0. {
            W4Input::Reused
        } else if self.last.is_some() {
            W4Input::Rejected
        } else {
            W4Input::Empty
        };
        // Same tracked Metal queue, read from the previous write only.
        // A cancelled command buffer or a GPU error invalidates last.
        pair.write = 1 - pair.write;
        self.last = measured.then_some(camera);
        #[cfg(test)]
        if prior.is_some() && measured {
            self.applied += 1;
        }
        history_input
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn camera() -> Camera {
        let eye = Vec3::new(4., 3., -25.);
        let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 1.42, 0.55)
            * Mat4::look_at_rh(eye, Vec3::Z * 5., Vec3::Y);
        Camera {
            vp,
            origin: Vec3::new(1800., 142., -2240.),
            eye,
            time: 4.,
            size: [1536, 1081],
            view: [0, 0, 1],
            sun: [1.; 4],
            sky: [0.; 3],
        }
    }
    #[test]
    fn weight_tracks_elapsed_motion_and_bounds_feedback() {
        let at = |hz: f32| weight_for_step(0.60, hz.recip());
        assert!((at(30.) - 0.6).abs() < 1e-6);
        assert!((at(60.).powi(2) - at(30.)).abs() < 1e-6);
        assert!((at(15.) - 0.36).abs() < 1e-6);
        assert_eq!(at(120.), 0.79);
    }

    #[test]
    fn projects_a_static_surface_into_the_prior_aircraft_frame() {
        let old = camera();
        let new = Camera {
            origin: old.origin + Vec3::new(3., 4., 7.),
            time: 4.03,
            vp: old.vp * Mat4::from_rotation_y(0.023),
            ..old
        };
        let delta = new.prior(old).unwrap();
        let world = Vec3::new(2260., 58., -280.);
        let projected = new.vp * (world - new.origin).extend(1.);
        let ndc = projected / projected.w;
        let previous = delta * ndc;
        let expected = old.vp * (world - old.origin).extend(1.);
        assert!(
            (previous / previous.w - expected / expected.w)
                .abs()
                .max_element()
                < 1.0e-5
        );
        assert!((previous.w - expected.w / projected.w).abs() < 1.0e-5);
    }
    #[test]
    fn discontinuities_drop_the_previous_view() {
        let a = camera();
        let b = Camera { time: 4.03, ..a };
        assert!(b.prior(a).is_some());
        for cut in [
            a,
            Camera { time: 3., ..b },
            Camera { time: 5., ..b },
            Camera {
                time: f32::NAN,
                ..b
            },
            Camera {
                eye: Vec3::X * 140.,
                ..b
            },
            Camera {
                origin: a.origin + Vec3::X * 200.,
                ..b
            },
            Camera {
                size: [900, 900],
                ..b
            },
            Camera {
                view: [1, 0, 1],
                ..b
            },
            Camera {
                view: [0, 2, 1],
                ..b
            },
            Camera { sky: [2.; 3], ..b },
            Camera { sun: [0.; 4], ..b },
            Camera {
                vp: b.vp * Mat4::from_rotation_y(1.),
                ..b
            },
            Camera {
                vp: b.vp * Mat4::from_rotation_z(1.),
                ..b
            },
        ] {
            assert!(cut.prior(a).is_none());
        }
    }
}
