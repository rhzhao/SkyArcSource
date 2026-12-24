//! Per-step pilot input processing: auto-throttle, fly-by-wire SAS, actuator
//! servos, gear sequencing, control mixing, engine FADEC, then integration,
//! fuel burn and telemetry. Transcribed from `aero_aircraft_step`
//! (effective AeroAircraft.c 988–1244). The integration block (1172–1232)
//! lives in `dynamics::integrate`.
use crate::airframe;
use crate::atmosphere;
use crate::dynamics;
use crate::math::{clamp, Vec3};
use crate::propulsion;
use crate::telemetry;
use crate::types::{Inputs, Model};
use crate::{Ground, G};

/// Speed-hold auto-throttle. Returns the commanded power lever angle.
fn auto_throttle(
    m: &mut Model,
    pilot_throttle: f32,
    sound_mps: f32,
    sigma: f32,
    step_dt: f32,
) -> f32 {
    if !(m.sas.auto_throttle_enabled && !m.telemetry.weight_on_wheels && !m.mass_fuel.fuel_starved)
    {
        return pilot_throttle;
    }
    let speed_err_mps = if m.sas.target_mach_number >= 0.90 || m.telemetry.mach_number >= 0.92 {
        let tgt_m = m.sas.target_mach_number.max(0.35);
        (tgt_m - m.telemetry.mach_number) * sound_mps
    } else {
        let tgt_kts = m.sas.target_ias_design_knots.max(135.0);
        (tgt_kts - m.telemetry.calibrated_airspeed_knots) * 0.514444
    };
    m.auto_throttle_integrator = clamp(
        m.auto_throttle_integrator + speed_err_mps * 0.008 * step_dt,
        -0.35,
        0.45,
    );
    let max_dry_each = if m.thruster_count > 0 {
        m.thrusters[0].max_dry_thrust_sl_n * m.thruster_count as f32
    } else {
        232000.0
    };
    let ff_pla = clamp(
        (m.telemetry.total_drag_n / (max_dry_each * sigma).max(25000.0)) * 0.58,
        0.08,
        0.78,
    );
    let mut raw_pla = ff_pla + 0.022 * speed_err_mps + m.auto_throttle_integrator;
    if speed_err_mps < 18.0 && m.sas.target_mach_number < 1.70 {
        raw_pla = raw_pla.min(0.80);
    }
    clamp(raw_pla, 0.0, 1.0)
}

/// Fly-by-wire stability augmentation with the weight-scaled G limiter.
/// Returns unclamped (pitch, roll, yaw) commands.
fn fly_by_wire(m: &Model, pilot: (f32, f32, f32), density: f32) -> (f32, f32, f32) {
    let (pilot_pitch, pilot_roll, pilot_yaw) = pilot;
    if !m.sas.enabled {
        return pilot;
    }
    let omega = m.body.angular_velocity_body;
    let tas = m.telemetry.true_airspeed_mps;
    let mach = m.telemetry.mach_number;
    let current_g = m.telemetry.g_load_normal;
    let alpha_rad = m.telemetry.alpha_rad;
    let wow = m.telemetry.weight_on_wheels;
    let q_dyn = 0.5 * density * tas * tas;

    let cmd_roll = pilot_roll + m.sas.roll_rate_gain * omega.z;
    let cmd_yaw = pilot_yaw + m.sas.yaw_damping_gain * omega.y - 0.35 * m.telemetry.beta_rad;

    let cmd_pitch = if wow && tas < 35.0 {
        pilot_pitch - m.sas.pitch_rate_gain * omega.x
    } else if wow {
        let q_cmd = pilot_pitch * 0.32;
        1.8 * (q_cmd - omega.x)
    } else {
        let up_body = m.body.orientation.conjugate().act(Vec3::new(0.0, 1.0, 0.0));

        let mut q_cmd;
        let ff_trim;
        if pilot_pitch.abs() <= 0.02 && tas > 60.0 {
            let climb_rate =
                m.body.velocity_world.y * if m.sky_profile != 0 { up_body.y } else { 1.0 };
            q_cmd = 0.10 * clamp(up_body.y - current_g, -0.8, 0.8)
                - 0.0025 * clamp(climb_rate, -40.0, 40.0);
            ff_trim = 0.0;
        } else {
            q_cmd = pilot_pitch * 0.90;
            ff_trim = if tas > 55.0 { 2.15 * alpha_rad } else { 0.0 };
        }

        if tas > 45.0 {
            let max_pos_g = telemetry::g_limit(m);
            let max_neg_g = m.sas.max_negative_g.min(-1.0);
            let weight_n = m.body.mass_kg * G;

            let cos42: f32 = 0.74314;
            let comp_boost = if mach <= 0.95 {
                1.0 / (1.0 - (mach * cos42) * (mach * cos42)).max(0.52).sqrt()
            } else {
                1.0 / (1.0 + 0.52 * (mach - 1.0) * (mach - 1.0)).sqrt()
            };
            let eff_wing_lift_area_slope = 394.0 * comp_boost;

            let max_alpha_lim = if m.sas.max_alpha_protect_rad > 0.1 {
                m.sas.max_alpha_protect_rad
            } else {
                crate::ALPHA_LIMIT_RAD
            };
            let mut alpha_max_g =
                ((max_pos_g * weight_n) / q_dyn.max(500.0) - 4.10) / eff_wing_lift_area_slope;
            let mut alpha_min_g =
                ((max_neg_g * weight_n) / q_dyn.max(500.0) - 4.10) / eff_wing_lift_area_slope;
            alpha_max_g = clamp(alpha_max_g, 0.022, max_alpha_lim);
            alpha_min_g = clamp(alpha_min_g, -0.42, -0.020);

            let q_steady_max = ((max_pos_g - up_body.y) * G) / tas;
            let q_steady_min = ((max_neg_g - up_body.y) * G) / tas;

            let mut q_upper = q_steady_max + 2.85 * (alpha_max_g - alpha_rad);
            let mut q_lower = q_steady_min + 2.85 * (alpha_min_g - alpha_rad);

            if current_g > max_pos_g {
                q_upper -= 0.30 * (current_g - max_pos_g);
            } else if current_g < max_neg_g {
                q_lower -= 0.30 * (current_g - max_neg_g);
            }

            q_cmd = clamp(q_cmd, q_lower, q_upper);
        }

        let gain_scale = clamp(
            24000.0 / q_dyn.max(3000.0),
            if m.sky_profile != 0 { 0.25 } else { 0.70 },
            3.20,
        );
        ff_trim + (3.6 * m.sas.pitch_rate_gain) * gain_scale * (q_cmd - omega.x)
    };
    (cmd_pitch, cmd_roll, cmd_yaw)
}

/// Advance the aircraft by one step of `dt` seconds (capped at 0.1 s).
pub(crate) fn step(m: &mut Model, input: &Inputs, dt: f32, ground: Ground) {
    if !dt.is_finite() || dt <= 0.0 {
        return;
    }

    let step_dt = dt.min(0.1);

    let pilot_pitch = clamp(input.pitch_stick, -1.0, 1.0);
    let pilot_roll = clamp(input.roll_stick, -1.0, 1.0);
    let pilot_yaw = clamp(input.yaw_pedal, -1.0, 1.0);
    let pilot_throttle = clamp(input.throttle, 0.0, 1.0);
    let pilot_airbrake = clamp(input.airbrake, 0.0, 1.0);
    let mut pilot_brake = clamp(input.wheel_brake, 0.0, 1.0);

    let atmo_now = atmosphere::local(m, m.body.position_world.y);

    // 0. FADEC auto-throttle
    let mut commanded_pla = auto_throttle(
        m,
        pilot_throttle,
        atmo_now.speed_of_sound_mps,
        atmo_now.density_ratio_sigma,
        step_dt,
    );

    // 1. Flight control system
    let (cmd_pitch, cmd_roll, cmd_yaw) = fly_by_wire(
        m,
        (pilot_pitch, pilot_roll, pilot_yaw),
        atmo_now.density_kg_m3,
    );
    let cmd_pitch = clamp(cmd_pitch, -1.0, 1.0);
    let cmd_roll = clamp(cmd_roll, -1.0, 1.0);
    let cmd_yaw = clamp(cmd_yaw, -1.0, 1.0);

    // 2. Actuator servo dynamics
    let servo_alpha = (20.0 * step_dt).min(1.0);
    m.actuated_pitch += (cmd_pitch - m.actuated_pitch) * servo_alpha;
    m.actuated_roll += (cmd_roll - m.actuated_roll) * servo_alpha;
    m.actuated_yaw += (cmd_yaw - m.actuated_yaw) * servo_alpha;
    m.actuated_airbrake += (pilot_airbrake - m.actuated_airbrake) * (4.0 * step_dt).min(1.0);

    let gear_target = if input.gear_down { 1.0 } else { 0.0 };
    let gear_step = 0.65 * step_dt;
    if m.gear_deploy_ratio < gear_target {
        m.gear_deploy_ratio = (m.gear_deploy_ratio + gear_step).min(gear_target);
    } else if m.gear_deploy_ratio > gear_target {
        m.gear_deploy_ratio = (m.gear_deploy_ratio - gear_step).max(gear_target);
    }

    if m.sky_starter_tick != 0 {
        commanded_pla = 0.0;
        pilot_brake = 1.0;
    }

    // 3. Control mixing to surfaces and thrusters
    let (act_pitch, act_roll, act_yaw) = (m.actuated_pitch, m.actuated_roll, m.actuated_yaw);
    for s in m.surfaces.iter_mut().take(m.surface_count) {
        s.current_deflection_rad =
            s.pitch_mix_rad * act_pitch + s.roll_mix_rad * act_roll + s.yaw_mix_rad * act_yaw;
    }

    let mach = m.telemetry.mach_number;
    let tvc_mach_sched = if mach > 1.35 {
        clamp(1.0 - 0.55 * (mach - 1.35), 0.30, 1.0)
    } else {
        1.0
    };

    let starter = m.sky_starter_tick;
    let wow = starter != 0 || m.telemetry.weight_on_wheels;
    let starved = m.mass_fuel.fuel_starved;
    let engine_dt = if starter != 0 { 0.0 } else { step_dt };
    for t in m.thrusters.iter_mut().take(m.thruster_count) {
        propulsion::update(
            t,
            commanded_pla,
            act_pitch * tvc_mach_sched,
            act_yaw,
            &atmo_now,
            mach,
            wow,
            starved,
            engine_dt,
        );
        if starter != 0 && !starved {
            propulsion::start_phase(t, atmo_now.temperature_k, starter);
        }
    }
    if m.sky_starter_tick != 0 {
        m.sky_starter_tick = m.sky_starter_tick.wrapping_add(1);
        if m.sky_starter_tick > 720 {
            m.sky_starter_tick = 0;
        }
    }

    // 4. Rigid-body integration
    let step = dynamics::Step {
        yaw: pilot_yaw,
        brake: pilot_brake,
        dt: step_dt,
        ground,
    };
    let (final_air, ground_y) = dynamics::integrate(m, step, &atmo_now);

    // 5. Fuel burn, mass/CG/inertia update
    let mut total_burn_rate_kg_s = 0.0f32;
    for t in m.thrusters.iter().take(m.thruster_count) {
        total_burn_rate_kg_s += t.fuel_flow_kg_s;
    }
    let post_step_g = m.body.last_non_grav_force_body.y / (m.body.mass_kg * G).max(1.0);
    airframe::consume(m, total_burn_rate_kg_s * step_dt, post_step_g, step_dt);

    // 6. Telemetry and visual rig
    telemetry::refresh(m, commanded_pla, ground_y, &final_air);
}

#[cfg(test)]
#[allow(clippy::field_reassign_with_default)]
mod tests {
    use super::*;

    #[test]
    fn rejects_bad_dt_without_mutation() {
        let mut m = Model::default();
        m.gear_deploy_ratio = 0.5;
        let input = Inputs {
            gear_down: true,
            ..Default::default()
        };
        for dt in [0.0, -1.0, f32::NAN, f32::INFINITY] {
            step(&mut m, &input, dt, Ground::default());
            assert_eq!(m.gear_deploy_ratio, 0.5);
        }
    }

    #[test]
    fn auto_throttle_passthrough_when_disengaged() {
        let mut m = Model::default();
        assert_eq!(auto_throttle(&mut m, 0.42, 340.0, 1.0, 1.0 / 120.0), 0.42);
        assert_eq!(m.auto_throttle_integrator, 0.0);
        m.sas.auto_throttle_enabled = true;
        m.telemetry.weight_on_wheels = true;
        assert_eq!(auto_throttle(&mut m, 0.42, 340.0, 1.0, 1.0 / 120.0), 0.42);
    }

    #[test]
    fn auto_throttle_cas_hold() {
        let mut m = Model::default();
        m.sas.auto_throttle_enabled = true;
        m.sas.target_ias_design_knots = 300.0;
        m.telemetry.calibrated_airspeed_knots = 290.0;
        let dt = 1.0f32 / 120.0;
        let pla = auto_throttle(&mut m, 0.0, 340.0, 1.0, dt);
        let err = (300.0f32 - 290.0) * 0.514444;
        let integ = 0.0f32 + err * 0.008 * dt;
        assert_eq!(m.auto_throttle_integrator, integ);
        // No thrusters: 232 kN reference, zero drag → feed-forward floor 0.08.
        assert_eq!(pla, 0.08 + 0.022 * err + integ);
    }

    #[test]
    fn fbw_passthrough_when_disabled() {
        let m = Model::default();
        assert_eq!(fly_by_wire(&m, (0.3, -0.2, 0.1), 1.225), (0.3, -0.2, 0.1));
    }

    #[test]
    fn fbw_ground_low_speed_rate_damping() {
        let mut m = Model::default();
        m.sas.enabled = true;
        m.sas.pitch_rate_gain = 0.5;
        m.sas.roll_rate_gain = 0.25;
        m.sas.yaw_damping_gain = 0.75;
        m.telemetry.weight_on_wheels = true;
        m.telemetry.true_airspeed_mps = 20.0;
        m.telemetry.beta_rad = 0.1;
        m.body.angular_velocity_body = Vec3::new(0.2, 0.4, 0.8);
        let (p, r, y) = fly_by_wire(&m, (0.5, 0.1, 0.2), 1.225);
        assert_eq!(p, 0.5 - 0.5 * 0.2f32);
        assert_eq!(r, 0.1 + 0.25 * 0.8f32);
        assert_eq!(y, 0.2 + 0.75 * 0.4f32 - 0.35 * 0.1f32);
    }
}
