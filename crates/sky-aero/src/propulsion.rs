//! Gas-turbine FADEC, installed thrust and landing-gear contact.
//! Exact port of the effective (patched) AeroPropulsionGear.c and the
//! compressed cold-start sequence `sky_start_phase` from airmass.c.
//! f32 operation order follows the C source; no fused multiply-add.
use crate::math::{clamp, Vec3};
use crate::types::{Air, Body, Gear, Thruster};
use crate::{Ground, G};

/// `AERO_DEFAULT_DT`, a single-rounded f32 quotient as in the C header.
const DEFAULT_DT: f32 = 1.0 / 120.0;

fn min_abs_signed(a: f32, b: f32) -> f32 {
    if a.abs() < b.abs() {
        a
    } else {
        b
    }
}

fn sanitize_mach(mach: f32) -> f32 {
    if mach.is_finite() && mach > 0.0 {
        mach
    } else {
        0.0
    }
}

/// Caret S-duct supersonic inlet total pressure recovery eta_r(Mach, AoA, beta).
fn inlet_pressure_recovery(mach: f32, alpha: f32, beta: f32) -> f32 {
    let m = 0.0f32.max(mach);
    let eta_mach = if m <= 1.0 {
        0.988 - 0.014 * m * m
    } else {
        let shock_loss = 0.072 * (m - 1.0).powf(1.35);
        0.974 * 0.32f32.max(1.0 - shock_loss)
    };

    let abs_a = alpha.abs();
    let abs_b = beta.abs();
    let mut eta_distort = 1.0f32;
    if abs_a > 0.48 {
        let ex = abs_a - 0.48;
        eta_distort *= 0.74f32.max(1.0 - 0.30 * ex * ex);
    }
    if abs_b > 0.22 {
        let ex_b = abs_b - 0.22;
        eta_distort *= 0.78f32.max(1.0 - 0.45 * ex_b * ex_b);
    }
    clamp(eta_mach * eta_distort, 0.25, 0.995)
}

/// `aero_thruster_update_fadec_detailed`.
#[allow(clippy::too_many_arguments)]
pub(crate) fn update(
    t: &mut Thruster,
    throttle: f32,
    pitch: f32,
    yaw: f32,
    a: &Air,
    mach: f32,
    wow: bool,
    starved: bool,
    dt: f32,
) {
    let m = sanitize_mach(mach);
    let p_cmd = clamp(pitch, -1.0, 1.0);
    let y_cmd = clamp(yaw, -1.0, 1.0);
    t.nozzle_pitch_rad = p_cmd * t.max_pitch_vector_rad;
    t.nozzle_yaw_rad = y_cmd * t.max_yaw_vector_rad;

    let dt_ok = dt > 0.0 && dt.is_finite();

    if starved {
        t.flamed_out = true;
        let wind_n1 = 8.0 + 24.0 * m.min(1.4);
        let wind_n2 = 12.0 + 26.0 * m.min(1.4);
        let amb_c = a.temperature_k * a.heat.total_ratio(m) - 273.15;

        if dt_ok {
            t.afterburner_ratio = 0.0f32.max(t.afterburner_ratio - 14.0 * dt);
            t.current_spool = 0.0f32.max(t.current_spool - 1.2 * dt);
            t.n1_fan_pct += (wind_n1 - t.n1_fan_pct) * 1.0f32.min(1.1 * dt);
            t.n2_core_pct += (wind_n2 - t.n2_core_pct) * 1.0f32.min(1.3 * dt);
            t.egt_celsius += (amb_c - t.egt_celsius) * 1.0f32.min(0.8 * dt);
        } else {
            t.afterburner_ratio = 0.0;
            t.current_spool = 0.0;
            t.n1_fan_pct = wind_n1;
            t.n2_core_pct = wind_n2;
            t.egt_celsius = amb_c;
        }
        return;
    }

    t.flamed_out = false;
    let throttle = clamp(throttle, 0.0, 1.0);

    // FADEC idle governor: ground idle vs Mach-scheduled flight idle.
    let idle_spool_floor = if wow {
        0.085
    } else {
        0.065 + 0.055 * clamp(m, 0.0, 1.25)
    };

    // 0 .. 0.80 = idle to military; > 0.805 lights the afterburner.
    let dry_norm = clamp(throttle / 0.80, 0.0, 1.0);
    let target_spool = idle_spool_floor + (1.0 - idle_spool_floor) * dry_norm;
    let raw_ab = if throttle > 0.805 {
        clamp((throttle - 0.805) / 0.195, 0.0, 1.0)
    } else {
        0.0
    };

    if dt_ok {
        let base_rate = t.spool_rate_per_sec.max(0.25);

        let delta_t2 = a.pressure_ratio_delta * a.heat.total_ratio(m).powf(a.heat.pressure_power);
        let alt_density_accel = clamp(delta_t2.max(0.08).powf(0.18), 0.62, 1.15);

        let spooling_up = target_spool > t.current_spool;
        let band_gain = if spooling_up {
            (0.52 + 0.86 * clamp(t.current_spool, 0.02, 1.0).sqrt()) * alt_density_accel
        } else {
            1.45
        };

        let alpha_dry = 1.0f32.min(base_rate * band_gain * dt);
        t.current_spool += (target_spool - t.current_spool) * alpha_dry;
        t.current_spool = clamp(t.current_spool, 0.0, 1.0);

        // Afterburner interlock: spray bars ignite only once spool >= 0.84.
        let permitted_ab = if t.current_spool >= 0.84 { raw_ab } else { 0.0 };
        let ab_rate = if permitted_ab > t.afterburner_ratio {
            base_rate * 2.4
        } else {
            base_rate * 4.5
        };
        t.afterburner_ratio += (permitted_ab - t.afterburner_ratio) * 1.0f32.min(ab_rate * dt);
    } else {
        t.current_spool = target_spool;
        t.afterburner_ratio = raw_ab;
    }

    if raw_ab == 0.0 && t.afterburner_ratio < 1e-4 {
        t.afterburner_ratio = 0.0;
    } else {
        t.afterburner_ratio = clamp(t.afterburner_ratio, 0.0, 1.0);
    }

    let s = t.current_spool;
    let theta_t2 = a.temp_ratio_theta * a.heat.total_ratio(m);
    let cold_corr_boost = clamp(1.0 / theta_t2.max(0.5).sqrt(), 0.94, 1.035);

    t.n2_core_pct = 62.0 + 38.0 * s.powf(0.58);
    t.n1_fan_pct = (27.0 + 73.0 * s.powf(0.78)) * cold_corr_boost;
    t.egt_celsius = 415.0 + 475.0 * s.powf(0.85) + 85.0 * t.afterburner_ratio;
}

/// `aero_thruster_evaluate_thermodynamics`: installed thrust in body space.
pub(crate) fn force(
    t: &mut Thruster,
    a: &Air,
    tas: f32,
    mach: f32,
    alpha: f32,
    beta: f32,
    commit: bool,
) -> Vec3 {
    let m = sanitize_mach(mach);
    let v0 = if tas.is_finite() && tas > 0.0 {
        tas
    } else {
        m * a.speed_of_sound_mps
    };

    // 1. Stagnation conditions at the compressor face.
    let ram_temp_ratio = a.heat.total_ratio(m);
    let ram_pres_ratio = ram_temp_ratio.powf(a.heat.pressure_power);

    let tt2 = a.temperature_k * ram_temp_ratio;
    let theta_t2 = tt2 / 288.15;
    let eta_r = inlet_pressure_recovery(m, alpha, beta);
    let delta_t2 = a.pressure_ratio_delta * ram_pres_ratio * eta_r;

    // 2. High-Mach thermal limiter.
    let mut thermal_protect = 1.0f32;
    if tt2 > 385.0 {
        thermal_protect = clamp(1.0 - (tt2 - 385.0) / 110.0, 0.20, 1.0);
    }

    // 3. Air mass flow.
    let m_dot_design = if t.design_air_mass_flow_kg_s > 10.0 {
        t.design_air_mass_flow_kg_s
    } else {
        124.0
    };
    let corr_flow = clamp(1.0 / theta_t2.max(0.45).sqrt(), 0.70, 1.10);

    let s_eff = clamp(t.current_spool * thermal_protect, 0.0, 1.0);
    let airflow_spool_frac = if t.flamed_out {
        0.14 + 0.20 * m.min(1.5)
    } else {
        0.24 + 0.76 * s_eff.powf(0.62)
    };

    let m_dot_air =
        m_dot_design * (delta_t2 / 0.988) * corr_flow * airflow_spool_frac * a.heat.mass_factor;

    // 4. C-D nozzle expansion and gross thrust.
    let ve_dry_sl = t.max_dry_thrust_sl_n / m_dot_design;
    let ve_ab_incr = t.max_afterburner_sl_n / m_dot_design;

    let gross_thrust_n = if t.flamed_out {
        m_dot_air * (0.60 * v0)
    } else {
        let pi_eng = 1.18 + 2.72 * s_eff.powf(1.12);
        let npr = 1.03f32.max(pi_eng * eta_r * ram_pres_ratio);

        const EXP_K: f32 = 0.24812;
        let denom_ref = 1.0 - 3.8532f32.powf(-EXP_K);
        let num_exp = 0.01f32.max(1.0 - npr.powf(-EXP_K));
        let nozzle_exp_gain = (num_exp / denom_ref).sqrt();

        let core_energy_frac = s_eff.powf(0.69);
        let ab_eff = t.afterburner_ratio * thermal_protect;
        let ve_effective = nozzle_exp_gain * (ve_dry_sl * core_energy_frac + ve_ab_incr * ab_eff);

        m_dot_air * ve_effective
    };

    // 5. Ram drag and installed net thrust.
    let ram_drag_n = m_dot_air * v0;
    let net_thrust_n = gross_thrust_n - ram_drag_n;

    // Thrust vectoring in body space; ram drag acts purely along +Z.
    let cp = t.nozzle_pitch_rad.cos();
    let sp = t.nozzle_pitch_rad.sin();
    let cy = t.nozzle_yaw_rad.cos();
    let sy = t.nozzle_yaw_rad.sin();

    let nozzle_reaction_dir = Vec3::new(-cp * sy, -sp, -cp * cy);
    let ram_drag_body = Vec3::new(0.0, 0.0, ram_drag_n);
    let force_body = nozzle_reaction_dir * gross_thrust_n + ram_drag_body;

    // Trial stages only request a force. Persist instruments and account
    // for fuel once, after the integrator has chosen the final state.
    if !commit {
        return force_body;
    }
    t.inlet_recovery_eta = eta_r;
    // 6. TSFC and fuel flow.
    let mut fuel_flow_kg_s = 0.0f32;
    let mut tsfc = 0.0f32;
    if !t.flamed_out {
        let tsfc_dry = if t.tsfc_dry_base_kg_ns > 1e-7 {
            t.tsfc_dry_base_kg_ns
        } else {
            2.20e-5
        };
        let tsfc_ab = if t.tsfc_afterburner_kg_ns > 1e-7 {
            t.tsfc_afterburner_kg_ns
        } else {
            6.10e-5
        };

        let cycle_factor = theta_t2.max(0.55).sqrt() * (1.0 + 0.10 * m);
        let ab_blend = t.afterburner_ratio.powf(1.12);
        tsfc = (tsfc_dry * (0.88 + 0.12 * s_eff) + (tsfc_ab - tsfc_dry) * ab_blend) * cycle_factor;

        let equiv_combustor_thrust = net_thrust_n.max(0.16 * gross_thrust_n + 1800.0);
        fuel_flow_kg_s = tsfc * equiv_combustor_thrust;
    }

    t.air_mass_flow_kg_s = m_dot_air;
    t.gross_thrust_n = gross_thrust_n;
    t.ram_drag_n = ram_drag_n;
    t.current_thrust_n = net_thrust_n;
    t.fuel_flow_kg_s = fuel_flow_kg_s;
    t.instant_tsfc = tsfc;
    t.last_thrust_force_body = force_body;
    force_body
}

fn lift_off(g: &mut Gear) {
    g.on_ground = false;
    g.compression_m = 0.0;
    g.last_contact_force_world = Vec3::ZERO;
}

/// `aero_gear_evaluate_and_apply`: strut contact force applied to the body.
pub(crate) fn gear(
    g: &mut Gear,
    b: &mut Body,
    deploy: f32,
    yaw: f32,
    brake: f32,
    dt: f32,
    ground: Ground,
) {
    if deploy <= 0.5 {
        lift_off(g);
        return;
    }

    let wheel_uncompressed_body = g.local_mount_pos + Vec3::new(0.0, -g.strut_length_m, 0.0);
    let wheel_offset_world = b
        .orientation
        .act(wheel_uncompressed_body - b.center_of_mass_body);
    let wheel_pos_world = b.position_world + wheel_offset_world;

    let (ground_height_y, normal) = ground.contact(wheel_pos_world);
    if wheel_pos_world.y >= ground_height_y {
        lift_off(g);
        return;
    }
    let n_len = normal.length();
    let ground_normal = if n_len > 1e-5 {
        normal / n_len
    } else {
        Vec3::Y
    };

    let penetration = (ground_height_y - wheel_pos_world.y) * 0.1f32.max(ground_normal.y);
    if penetration <= 0.0 || !penetration.is_finite() {
        lift_off(g);
        return;
    }

    g.on_ground = true;
    let comp = penetration.min(g.strut_length_m * 0.95);
    g.compression_m = comp;

    let contact_local_body = g.local_mount_pos + Vec3::new(0.0, -(g.strut_length_m - comp), 0.0);
    let r_contact_world = b
        .orientation
        .act(contact_local_body - b.center_of_mass_body);
    let omega_world = b.orientation.act(b.angular_velocity_body);
    let v_contact_world = b.velocity_world + omega_world.cross(r_contact_world);

    // Progressive oleo-pneumatic gas spring.
    let stroke_frac = comp / g.strut_length_m.max(0.2);
    let oleo_gain = 1.0 + 0.55 * stroke_frac * stroke_frac;
    let mut v_normal = v_contact_world.dot(ground_normal);
    // Engage damping progressively on compression. Retain rebound damping.
    let ramp = if g.progressive_contact && v_normal < 0.0 {
        1.0f32.min(comp / 0.115)
    } else {
        1.0
    };
    if g.progressive_contact && v_normal < 0.0 {
        v_normal = 3.2 * (v_normal / 3.2).tanh();
    }
    let mut f_normal = (g.spring_stiffness_npm * oleo_gain) * comp
        - g.damper_ns_pm * (ramp * ramp * (3.0 - 2.0 * ramp)) * v_normal;
    if f_normal < 0.0 {
        f_normal = 0.0;
    }
    let max_normal_cap = b.mass_kg * G * 6.0;
    if f_normal > max_normal_cap {
        f_normal = max_normal_cap;
    }

    // Nosewheel steering fades with groundspeed.
    let ground_speed = b.velocity_world.length();
    let steer_fade = 1.0 / (1.0 + (ground_speed / 32.0) * (ground_speed / 32.0));
    let steer_angle = clamp(yaw, -1.0, 1.0) * g.max_steer_rad * steer_fade;

    let wheel_fwd_body = Vec3::new(steer_angle.sin(), 0.0, -steer_angle.cos());
    let mut fwd_world = b.orientation.act(wheel_fwd_body);
    fwd_world -= ground_normal * fwd_world.dot(ground_normal);
    let fwd_len = fwd_world.length();
    fwd_world = if fwd_len > 1e-5 {
        fwd_world / fwd_len
    } else {
        Vec3::NEG_Z
    };

    let right_world = fwd_world.cross(ground_normal);
    let right_len = right_world.length();
    let right_world = if right_len > 1e-5 {
        right_world / right_len
    } else {
        Vec3::X
    };

    let v_roll = v_contact_world.dot(fwd_world);
    let v_lat = v_contact_world.dot(right_world);

    let dt_safe = if dt.is_finite() && dt > 1e-4 {
        dt
    } else {
        DEFAULT_DT
    };
    let mass_share = b.mass_kg * 0.34;

    let brake_norm = clamp(brake, 0.0, 1.0);
    let mu_long = g.rolling_friction + brake_norm * g.brake_friction;
    let f_long_coulomb = -(mu_long * f_normal) * (v_roll / 0.45).tanh();
    let f_long_impulse = -(mass_share * v_roll) / dt_safe;
    let f_long = min_abs_signed(f_long_coulomb, f_long_impulse);

    let f_lat_coulomb = -(g.lateral_grip * f_normal) * (v_lat / 0.35).tanh();
    let f_lat_impulse = -(mass_share * v_lat) / dt_safe;
    let f_lat = min_abs_signed(f_lat_coulomb, f_lat_impulse);

    let f_contact_world = ground_normal * f_normal + fwd_world * f_long + right_world * f_lat;
    g.last_contact_force_world = f_contact_world;

    let f_contact_body = b.orientation.conjugate().act(f_contact_world);
    b.add_force_at(f_contact_body, contact_local_body);
}

fn smooth_ramp(x: f32) -> f32 {
    let x = 1.0f32.min(0.0f32.max(x));
    x * x * (3.0 - 2.0 * x)
}

/// `sky_start_phase`: compressed six-second game start sequence applied on
/// top of the governor's idle target. Before lightoff the fan spins but
/// there is no combustion.
pub(crate) fn start_phase(t: &mut Thruster, ambient: f32, tick: u32) {
    let progress = tick as f32 / 720.0;
    let crank = smooth_ramp(progress / 0.33);
    let burn = smooth_ramp((progress - 0.33) / 0.67);
    let spool = smooth_ramp((progress - 0.12) / 0.88);
    let heat = smooth_ramp((progress - 0.33) / 0.49);
    t.n2_core_pct *= 0.32 * crank + 0.68 * burn;
    t.n1_fan_pct *= spool;
    t.current_spool *= burn;
    t.egt_celsius = (ambient - 273.15) * (1.0 - heat) + heat * t.egt_celsius;
    t.afterburner_ratio = 0.0;
    t.flamed_out = burn == 0.0;
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::Quat;

    fn sea_level() -> Air {
        Air {
            temperature_k: 288.15,
            pressure_pa: 101325.0,
            density_kg_m3: 1.225,
            speed_of_sound_mps: 340.294,
            density_ratio_sigma: 1.0,
            pressure_ratio_delta: 1.0,
            temp_ratio_theta: 1.0,
            ..Default::default()
        }
    }

    fn engine() -> Thruster {
        Thruster {
            max_dry_thrust_sl_n: 100_000.0,
            max_afterburner_sl_n: 50_000.0,
            design_air_mass_flow_kg_s: 124.0,
            spool_rate_per_sec: 1.0,
            ..Default::default()
        }
    }

    #[test]
    fn zero_dt_snaps_to_targets() {
        let mut t = engine();
        update(&mut t, 1.0, 0.0, 0.0, &sea_level(), 0.0, true, false, 0.0);
        assert_eq!(t.current_spool, 1.0);
        assert_eq!(t.afterburner_ratio, 1.0);
        assert!(!t.flamed_out);
        update(
            &mut t,
            0.0,
            0.0,
            0.0,
            &sea_level(),
            0.0,
            true,
            false,
            f32::NAN,
        );
        assert_eq!(t.current_spool, 0.085);
        assert_eq!(t.afterburner_ratio, 0.0);
    }

    #[test]
    fn starved_engine_windmills_and_drags() {
        let mut t = engine();
        update(&mut t, 1.0, 2.0, -2.0, &sea_level(), 0.5, false, true, 0.0);
        assert!(t.flamed_out);
        assert_eq!(t.n1_fan_pct, 8.0 + 24.0 * 0.5);
        let f = force(&mut t, &sea_level(), 170.0, 0.5, 0.0, 0.0, true);
        assert_eq!(t.fuel_flow_kg_s, 0.0);
        assert!(t.current_thrust_n < 0.0);
        assert_eq!(f.to_array(), t.last_thrust_force_body.to_array());
    }

    #[test]
    fn static_military_thrust_is_calibrated() {
        let mut t = engine();
        t.current_spool = 1.0;
        let f = force(&mut t, &sea_level(), 0.0, 0.0, 0.0, 0.0, true);
        assert!((t.current_thrust_n - 100_000.0).abs() < 100.0);
        assert!(f.z < 0.0 && f.x == 0.0);
    }

    #[test]
    fn retracted_or_airborne_gear_clears_contact() {
        let mut g = Gear {
            strut_length_m: 1.0,
            on_ground: true,
            compression_m: 0.3,
            ..Default::default()
        };
        let mut b = Body::new(
            10_000.0,
            Vec3::new(1.0, 1.0, 1.0),
            Vec3::new(0.0, 5.0, 0.0),
            Vec3::ZERO,
            Quat::IDENTITY,
        );
        gear(&mut g, &mut b, 0.0, 0.0, 0.0, DEFAULT_DT, Ground::default());
        assert!(!g.on_ground);
        g.on_ground = true;
        gear(&mut g, &mut b, 1.0, 0.0, 0.0, DEFAULT_DT, Ground::default());
        assert!(!g.on_ground && g.compression_m == 0.0);
    }

    #[test]
    fn compressed_gear_pushes_up() {
        let mut g = Gear {
            strut_length_m: 1.0,
            spring_stiffness_npm: 200_000.0,
            damper_ns_pm: 10_000.0,
            lateral_grip: 0.8,
            rolling_friction: 0.02,
            ..Default::default()
        };
        let mut b = Body::new(
            10_000.0,
            Vec3::new(1.0, 1.0, 1.0),
            Vec3::new(0.0, 0.8, 0.0),
            Vec3::ZERO,
            Quat::IDENTITY,
        );
        gear(&mut g, &mut b, 1.0, 0.0, 0.0, DEFAULT_DT, Ground::default());
        assert!(g.on_ground);
        assert!(g.last_contact_force_world.y > 0.0);
    }

    #[test]
    fn start_sequence_endpoints() {
        let mut t = engine();
        t.n1_fan_pct = 30.0;
        t.n2_core_pct = 60.0;
        t.current_spool = 0.1;
        t.egt_celsius = 400.0;
        t.afterburner_ratio = 0.5;
        start_phase(&mut t, 288.15, 0);
        assert!(t.flamed_out);
        assert_eq!(
            (t.n1_fan_pct, t.n2_core_pct, t.current_spool),
            (0.0, 0.0, 0.0)
        );
        assert_eq!(t.afterburner_ratio, 0.0);
        let mut t = engine();
        t.n2_core_pct = 60.0;
        t.egt_celsius = 400.0;
        start_phase(&mut t, 288.15, 720);
        assert!(!t.flamed_out);
        assert_eq!((t.n2_core_pct, t.egt_celsius), (60.0, 400.0));
    }
}
