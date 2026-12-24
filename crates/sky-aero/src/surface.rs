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
    if air.flow == Flow::Local && air.speed_of_sound_mps > 1. {
        // Sutherland viscosity at the film temperature, evaluated as a ratio.
        // Tangential friction still sees the whole local airspeed.
        let ratio = air.heat.film_ratio(v / air.speed_of_sound_mps);
        let temp = air.temperature_k;
        viscosity *= ratio * ratio.sqrt() * ((temp + 110.4) / (temp * ratio + 110.4));
    }
    let re = air.density_kg_m3 * v * s.geometry.mean_chord / viscosity.max(1e-6);
    let friction = (s.geometry.log_ref_re / re.max(1e5).log10()).powf(2.58);
    (0.65 + 0.35 * friction).clamp(0.92, 1.18)
}

pub(crate) fn evaluate(
    s: &mut Surface,
    body: &Body,
    air: &Air,
    mach: f32,
    airbrake: f32,
    ge_drag: f32,
    ge_lift: f32,
) -> Vec3 {
    let flow = body.air_velocity(s.local_position, air.wind_velocity_world);
    let v = flow.length();
    if !v.is_finite() || v < 0.2 {
        s.last_local_alpha_rad = 0.;
        s.last_dynamic_pressure_pa = 0.;
        s.last_stall_fraction = 0.;
        s.last_lift_force_body = Vec3::ZERO;
        s.last_drag_force_body = Vec3::ZERO;
        s.last_total_force_body = Vec3::ZERO;
        return Vec3::ZERO;
    }
    let q = 0.5 * air.density_kg_m3 * v * v;
    s.last_dynamic_pressure_pa = q;
    let axis = s.geometry.span;
    let planar = flow - axis * flow.dot(axis);
    let speed = planar.length();
    let alpha = if speed >= 0.05 {
        (-planar.dot(s.lift_normal_body)).atan2(planar.dot(s.chord_forward_body))
    } else {
        0.
    };
    s.last_local_alpha_rad = alpha;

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
    s.last_stall_fraction = stalled;
    let post = 0.78 * max_cl * (2. * incidence).sin();
    let cl = (1. - stalled) * pre + stalled * post;

    let dm = (m - 1.04) / 0.14;
    let peak = foil.transonic_wave_drag * (-dm * dm).exp();
    let increment = if m > 0.96 {
        let t = blend(((m - 0.96) / 0.26).clamp(0., 1.));
        foil.transonic_wave_drag * t * (0.68 + 0.40 * (m - 1.20).max(0.))
    } else {
        0.
    };
    let base = foil.cd0_subsonic * skin(s, air, v);
    let brake = s.brake_drag_cd * airbrake.clamp(0., 1.);
    let induced = (cl * cl / (PI * s.oswald_efficiency.max(0.15) * s.aspect_ratio.max(0.25)))
        * ge_drag.clamp(0.35, 1.);
    let section = if air.flow.uses_sections() {
        (speed * speed / (v * v)).clamp(0., 1.)
    } else {
        1.
    };
    let sin = alpha.sin();
    let separated = 1.15 * sin * sin * stalled;
    let cd = match air.flow {
        Flow::Legacy => base + peak + increment + brake + induced + separated,
        Flow::Reference => base + peak + increment + brake + section * (induced + separated),
        Flow::Local => base + brake + section * (peak + increment + induced + separated),
    };
    let lift = axis.cross(planar);
    let length = lift.length();
    s.last_lift_force_body = if speed >= 0.05 && length > 1e-6 {
        lift / length * (q * s.area_m2 * cl * section)
    } else {
        Vec3::ZERO
    };
    s.last_drag_force_body = -flow / v * (q * s.area_m2 * cd);
    s.last_total_force_body = s.last_lift_force_body + s.last_drag_force_body;
    s.last_total_force_body
}
