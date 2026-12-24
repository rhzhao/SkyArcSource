//! Body-space section forces. Preserve operation order for historical flight recordings.
use crate::{
    atmosphere::Flow,
    math::{clamp, Vec3},
    types::{Air, Body, Surface},
};
use std::f32::consts::PI;

// The game has a fixed airframe. Cache only the shape-dependent terms, never
// velocity, density, control deflection, or data from other panels or RK stages.
#[derive(Debug, Default, Clone, Copy)]
pub(crate) struct Geometry {
    span: Vec3,
    mean_chord: f32,
    log_ref_re: f32,
    sweep_cos: f32,
}
impl Geometry {
    pub fn new(chord: Vec3, normal: Vec3, area: f32, aspect: f32, sweep: f32) -> Self {
        let axis = chord.cross(normal);
        let len = axis.length();
        let mean_chord = (area / aspect.max(0.25)).sqrt();
        let reference = 1.225 * 180. * mean_chord / 1.7894e-5;
        Self {
            span: if len > 1e-6 { axis / len } else { Vec3::X },
            mean_chord,
            log_ref_re: reference.max(1e5).log10(),
            sweep_cos: sweep.clamp(0., 1.15).cos(),
        }
    }
}

fn blend(t: f32) -> f32 {
    t * t * (3. - 2. * t)
}

fn slope(mach: f32, cosine: f32) -> f32 {
    let sub = |m: f32| {
        let normal = m * cosine;
        1. / (1. - normal * normal).max(0.52).sqrt()
    };
    let sup = |m: f32| 1. / (1. + 0.52 * (m - 1.) * (m - 1.)).sqrt();
    if mach <= 0.95 {
        sub(mach)
    } else if mach < 1.15 {
        let peak = sub(0.95);
        peak + (sup(1.15) - peak) * blend((mach - 0.95) / 0.20)
    } else {
        sup(mach)
    }
}

fn skin(s: &Surface, air: &Air, v: f32) -> f32 {
    if !air.flow.uses_sections() {
        return air
            .density_ratio_sigma
            .max(0.02)
            .powf(-0.06)
            .clamp(0.98, 1.22);
    }
    let mut viscosity = air.dynamic_viscosity_pa_s;
    let mut density_ratio = 1.;
    if air.flow == Flow::Local && air.speed_of_sound_mps > 1. {
        // Sutherland viscosity at the film temperature, evaluated as a ratio.
        // Tangential friction still sees the whole local airspeed.
        let ratio = air.heat.film_ratio(v / air.speed_of_sound_mps);
        let temp = air.temperature_k;
        // At equal pressure the warmer film also has lower density. Use
        // this density in both Re* and the conversion back to freestream q.
        density_ratio = ratio.recip();
        viscosity *= ratio * ratio.sqrt() * ((temp + 110.4) / (temp * ratio + 110.4));
    }
    let re = air.density_kg_m3 * density_ratio * v * s.geometry.mean_chord / viscosity.max(1e-6);
    let friction = density_ratio * (s.geometry.log_ref_re / re.max(1e5).log10()).powf(2.58);
    (0.65 + 0.35 * friction).clamp(0.92, 1.18)
}

/// One shared state per force evaluation. Each RK stage constructs a new one.
pub(crate) struct FlowState<'a> {
    pub angular_velocity: Vec3,
    pub center: Vec3,
    pub air: &'a Air,
    pub velocity_body: Vec3,
    pub mach: f32,
    pub airbrake: f32,
    /// 1 for every archived solver. See `Aerodynamics::brake_gain`.
    pub brake_gain: f32,
}
pub(crate) fn evaluate(
    s: &mut Surface,
    state: &FlowState<'_>,
    ge_drag: f32,
    ge_lift: f32,
    commit: bool,
) -> Vec3 {
    let FlowState {
        angular_velocity,
        center,
        air,
        velocity_body,
        mach,
        airbrake,
        brake_gain,
    } = *state;
    let flow = Body::air_velocity(s.local_position - center, velocity_body, angular_velocity);
    let v = flow.length();
    if !v.is_finite() || v < 0.2 {
        if commit {
            s.last_local_alpha_rad = 0.;
            s.last_dynamic_pressure_pa = 0.;
            s.last_stall_fraction = 0.;
            s.last_lift_force_body = Vec3::ZERO;
            s.last_drag_force_body = Vec3::ZERO;
            s.last_total_force_body = Vec3::ZERO;
        }
        return Vec3::ZERO;
    }
    let q = 0.5 * air.density_kg_m3 * v * v;
    let axis = s.geometry.span;
    let planar = flow - axis * flow.dot(axis);
    let speed = planar.length();
    let alpha = if speed >= 0.05 {
        (-planar.dot(s.lift_normal_body)).atan2(planar.dot(s.chord_forward_body))
    } else {
        0.
    };

    // The same section velocity now controls the polar and its dynamic pressure.
    let m = if air.flow == Flow::Local && air.speed_of_sound_mps > 1. {
        speed / air.speed_of_sound_mps
    } else if mach.is_finite() {
        mach.max(0.)
    } else {
        0.
    };
    let foil = &s.profile;
    let control = if m > 1.1 {
        (1. - 0.18 * (m - 1.1)).clamp(0.58, 1.)
    } else {
        1.
    };
    let incidence = clamp(
        alpha + (foil.control_effectiveness * control) * s.current_deflection_rad,
        -PI,
        PI,
    );
    let dm = (m - 0.98) / 0.16;
    let max_cl = (foil.cl_max * (1. - 0.10 * (-dm * dm).exp())).max(0.05);
    let gradient = foil.cl_slope_per_rad * slope(m, s.geometry.sweep_cos) * ge_lift.clamp(1., 1.12);
    let norm = (foil.cl_zero_alpha + gradient * incidence) / max_cl;
    let n2 = norm * norm;
    let pre = max_cl * (norm / (1. + n2 * n2 * n2).powf(1. / 6.));
    let angle = foil.stall_alpha_rad.max(0.10);
    let stalled =
        blend(((incidence.abs() - angle * 0.90) / (angle * 0.45).max(0.08)).clamp(0., 1.));
    // Attached flow is by far the common case. Avoid both post-stall sines
    // then, but retain the original arithmetic (including signed zeros) for
    // archived recordings.
    let (cl, separated) = if air.flow == Flow::Local && stalled == 0. {
        (pre, 0.)
    } else {
        let post = 0.78 * max_cl * (2. * incidence).sin();
        let sin = alpha.sin();
        (
            (1. - stalled) * pre + stalled * post,
            1.15 * sin * sin * stalled,
        )
    };

    // The game apportions a whole-shape wave-drag curve to the panels.
    // A second span projection here would discount it twice in a sideslip.
    let wave_mach = if air.flow == Flow::Local && air.speed_of_sound_mps > 1. {
        v / air.speed_of_sound_mps
    } else {
        m
    };
    let dm = (wave_mach - 1.04) / 0.14;
    let peak = foil.transonic_wave_drag * (-dm * dm).exp();
    let increment = if wave_mach > 0.96 {
        let t = blend(((wave_mach - 0.96) / 0.26).clamp(0., 1.));
        foil.transonic_wave_drag * t * (0.68 + 0.40 * (wave_mach - 1.20).max(0.))
    } else {
        0.
    };
    let base = foil.cd0_subsonic * skin(s, air, v);
    let brake = s.brake_drag_cd * brake_gain * airbrake.clamp(0., 1.);
    let induced = (cl * cl / (PI * s.oswald_efficiency.max(0.15) * s.aspect_ratio.max(0.25)))
        * ge_drag.clamp(0.35, 1.);
    let section = if air.flow.uses_sections() {
        (speed * speed / (v * v)).clamp(0., 1.)
    } else {
        1.
    };
    // Only the induced and separated terms belong to the section polar.
    let drag = -flow / v;
    let force_scale = q * s.area_m2;
    let drag_force = match air.flow {
        Flow::Local => {
            let full = drag * (force_scale * (base + peak + increment + brake));
            if speed >= 0.05 {
                let pressure = force_scale * section * (induced + separated);
                full - planar / speed * pressure
            } else {
                full
            }
        }
        Flow::Legacy => {
            drag * (force_scale * (base + peak + increment + brake + induced + separated))
        }
        Flow::Reference => {
            drag * (force_scale
                * (base + peak + increment + brake + section * (induced + separated)))
        }
    };
    let lift = axis.cross(planar);
    let length = lift.length();
    let lift_force = if speed >= 0.05 && length > 1e-6 {
        lift / length * (q * s.area_m2 * cl * section)
    } else {
        Vec3::ZERO
    };
    let total = lift_force + drag_force;
    if commit {
        s.last_dynamic_pressure_pa = q;
        s.last_local_alpha_rad = alpha;
        s.last_stall_fraction = stalled;
        s.last_drag_force_body = drag_force;
        s.last_lift_force_body = lift_force;
        s.last_total_force_body = total;
    }
    total
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{airframe, atmosphere};
    fn sample() -> (Surface, Air) {
        let mut model = airframe::new(1000., 0.7);
        model.sky_profile = 1;
        (model.surfaces[0], atmosphere::local(&model, 1000.))
    }
    fn panel(mut s: Surface, a: &Air, v: Vec3) -> Surface {
        let state = FlowState {
            angular_velocity: Vec3::ZERO,
            center: Vec3::ZERO,
            air: a,
            velocity_body: v,
            mach: v.length() / a.speed_of_sound_mps,
            airbrake: 0.,
            brake_gain: 1.,
        };
        evaluate(&mut s, &state, 1., 1., true);
        s
    }
    #[test]
    fn spanwise_flow_has_friction_but_no_section_pressure() {
        let (mut s, a) = sample();
        s.profile.transonic_wave_drag = 0.;
        let v = s.geometry.span * (a.speed_of_sound_mps * 1.04);
        let only_skin = panel(s, &a, v);
        assert!(only_skin.last_drag_force_body.dot(v) < 0.);
        assert!(only_skin.last_lift_force_body.length() < 0.001);
        s.profile.cd0_subsonic = 0.;
        let none = panel(s, &a, v);
        assert_eq!(none.last_total_force_body, Vec3::ZERO);
        let normal = Vec3::new(0., -12., -320.);
        let straight = panel(s, &a, normal);
        let slip = panel(s, &a, normal + v);
        assert!(
            (straight.last_total_force_body - slip.last_total_force_body).length()
                / straight.last_total_force_body.length()
                < 2e-6
        );
    }
    #[test]
    fn yaw_does_not_discount_whole_shape_wave_drag() {
        let (s, a) = sample();
        let mut no_wave = s;
        no_wave.profile.transonic_wave_drag = 0.;
        for mach in [0.95, 1.04, 1.15] {
            let contribution = |yaw: f32| {
                let v = (s.chord_forward_body * yaw.cos() + s.geometry.span * yaw.sin())
                    * (mach * a.speed_of_sound_mps);
                let delta = panel(s, &a, v).last_drag_force_body
                    - panel(no_wave, &a, v).last_drag_force_body;
                assert!(delta.dot(v) < 0.);
                delta.length()
            };
            let straight = contribution(0.);
            for angle in [-30_f32, -15., 15., 30.] {
                assert!((contribution(angle.to_radians()) / straight - 1.).abs() < 1e-5);
            }
        }
    }
    #[test]
    fn section_lift_does_no_work_and_drag_dissipates() {
        let (s, a) = sample();
        for speed in [0., 0.01, 0.2, 3., 280., 320., 350., 500., 1500.] {
            for degree in (-180..=180).step_by(5) {
                let angle = (degree as f32).to_radians();
                let v = Vec3::new(0.18 * speed, -angle.sin() * speed, -angle.cos() * speed);
                let part = panel(s, &a, v);
                let lift = part.last_lift_force_body;
                assert!(part.last_total_force_body.length().is_finite());
                assert!(lift.dot(v).abs() <= 2e-6 * lift.length() * v.length());
                assert!(part.last_drag_force_body.dot(v) <= 0.);
                assert!((0.0..=1.0).contains(&part.last_stall_fraction));
            }
        }
    }
    #[test]
    fn film_viscosity_and_transonic_join() {
        let (s, a) = sample();
        let baseline = Air {
            flow: Flow::Reference,
            ..a
        };
        assert!(skin(&s, &a, 400.) < skin(&s, &baseline, 400.));
        for m in [0.95, 0.96, 1., 1.1, 1.15, 1.22] {
            let at = |x: f32| {
                panel(s, &a, Vec3::NEG_Z * (x * a.speed_of_sound_mps)).last_total_force_body
            };
            assert!((at(m + 1e-5) - at(m - 1e-5)).length() / at(m).length() < 0.001);
        }
    }
}
