//! Telemetry, visual rig export and the flat snapshot.
//! Port of AeroAircraft.c 426–609 and sky_bridge.c `sky_snapshot`.
use crate::math::{clamp, Vec3};
use crate::types::Model;
use crate::{atmosphere, dynamics, Ground, Snapshot, G};

#[allow(clippy::excessive_precision)]
const KNOTS_PER_MPS: f32 = 1.94384449;

/// `aero_compute_weight_limited_max_g`.
pub(crate) fn g_limit(m: &Model) -> f32 {
    let design_max_g = m.sas.max_positive_g.max(2.0);
    let ref_weight = if m.mass_fuel.design_max_g_weight_kg > 1000.0 {
        m.mass_fuel.design_max_g_weight_kg
    } else {
        24800.0
    };
    let mass_ratio = ref_weight / m.body.mass_kg.max(1000.0);
    design_max_g * clamp(mass_ratio, 0.55, 1.0)
}

/// `aero_aircraft_refresh_telemetry_and_rig`.
pub(crate) fn refresh(m: &mut Model, throttle: f32, ground: Ground, atmo: &crate::types::Air) {
    let v_air_world = m.body.velocity_world - m.ambient_wind_world;
    let v_air_body = m.body.orientation.conjugate().act(v_air_world);
    let tas = v_air_body.length();
    let mach = if atmo.speed_of_sound_mps > 1.0 {
        tas / atmo.speed_of_sound_mps
    } else {
        0.0
    };
    let q_dyn = 0.5 * atmo.density_kg_m3 * tas * tas;

    let eas_mps = tas * 0.0f32.max(atmo.density_ratio_sigma).sqrt();
    let eas_knots = eas_mps * KNOTS_PER_MPS;
    let cas_mps = atmosphere::calibrated(mach, atmo.pressure_pa, atmo.flow.uses_sections());
    let cas_knots = cas_mps * KNOTS_PER_MPS;

    let mut alpha_rad = 0.0;
    let mut beta_rad = 0.0;
    if tas > 0.5 {
        alpha_rad = (-v_air_body.y).atan2(-v_air_body.z);
        beta_rad = clamp(v_air_body.x / tas, -1.0, 1.0).asin();
    }

    let weight_n = m.body.mass_kg * G;
    let g_load_normal = m.body.last_non_grav_force_body.y / weight_n.max(1.0);

    let ground_y = ground.height_at(m.body.position_world.x, m.body.position_world.z);
    let agl = 0.0f32.max(m.body.position_world.y - ground_y);
    let (ge_drag_factor, _) = dynamics::ground_effect(agl);

    let q = m.body.orientation;
    let fwd_world = q.act(Vec3::new(0.0, 0.0, -1.0));
    let up_world = q.act(Vec3::new(0.0, 1.0, 0.0));
    let right_world = q.act(Vec3::new(1.0, 0.0, 0.0));

    let rad2deg = 180.0 / std::f32::consts::PI;
    let pitch_deg = clamp(fwd_world.y, -1.0, 1.0).asin() * rad2deg;
    let roll_deg = (-right_world.y).atan2(up_world.y) * rad2deg;
    let mut heading_deg = fwd_world.x.atan2(-fwd_world.z) * rad2deg;
    if heading_deg < 0.0 {
        heading_deg += 360.0;
    }

    let mut total_aero_body = Vec3::new(0.0, 0.0, 0.0);
    for s in &m.surfaces[..m.surface_count] {
        total_aero_body += s.last_total_force_body;
    }

    let mut total_lift_n = 0.0;
    let mut total_drag_n = 0.0;
    if tas > 0.2 {
        let drag_dir_body = -v_air_body / tas;
        total_drag_n = 0.0f32.max(total_aero_body.dot(drag_dir_body));
        if m.gear_deploy_ratio > 0.02 {
            total_drag_n += q_dyn * (1.15 * m.gear_deploy_ratio);
        }

        let lift_raw = Vec3::new(1.0, 0.0, 0.0).cross(v_air_body);
        let lift_raw_len = lift_raw.length();
        if lift_raw_len > 1e-5 {
            total_lift_n = total_aero_body.dot(lift_raw / lift_raw_len);
        }
    }

    let mut total_net_thrust_n = 0.0f32;
    let mut total_gross_n = 0.0f32;
    let mut total_ram_drag_n = 0.0f32;
    let mut total_fuel_flow = 0.0f32;
    let mut ab_sum = 0.0f32;
    let mut n1_sum = 0.0f32;
    let mut n2_sum = 0.0f32;
    let mut egt_sum = 0.0f32;
    let mut eta_sum = 0.0f32;
    let mut all_flamed_out = m.thruster_count > 0;

    for th in &m.thrusters[..m.thruster_count] {
        total_net_thrust_n += th.current_thrust_n;
        total_gross_n += th.gross_thrust_n;
        total_ram_drag_n += th.ram_drag_n;
        total_fuel_flow += th.fuel_flow_kg_s;
        ab_sum += th.afterburner_ratio;
        n1_sum += th.n1_fan_pct;
        n2_sum += th.n2_core_pct;
        egt_sum += th.egt_celsius;
        eta_sum += th.inlet_recovery_eta;
        if !th.flamed_out {
            all_flamed_out = false;
        }
    }
    let inv_n = if m.thruster_count > 0 {
        1.0 / m.thruster_count as f32
    } else {
        0.0
    };
    let avg_ab = ab_sum * inv_n;

    let wow = m.gear_deploy_ratio > 0.5 && m.gears[..m.gear_count].iter().any(|g| g.on_ground);

    let fuel_rem = m.mass_fuel.total_fuel_kg;
    let fuel_cap = m.mass_fuel.max_fuel_capacity_kg.max(1.0);
    let mut endur_min = if total_fuel_flow > 0.01 {
        (fuel_rem / total_fuel_flow) / 60.0
    } else {
        999.0
    };
    if endur_min > 999.0 {
        endur_min = 999.0;
    }

    let structural_g_limit_pos = g_limit(m);
    let t = &mut m.telemetry;
    t.true_airspeed_mps = tas;
    t.indicated_airspeed_knots = eas_knots;
    t.calibrated_airspeed_knots = cas_knots;
    t.mach_number = mach;
    t.alpha_rad = alpha_rad;
    t.beta_rad = beta_rad;
    t.g_load_normal = g_load_normal;
    t.structural_g_limit_pos = structural_g_limit_pos;
    t.altitude_msl = m.body.position_world.y;
    t.altitude_agl = agl;
    t.air_density_kg_m3 = atmo.density_kg_m3;
    t.dynamic_pressure_pa = q_dyn;
    t.total_temp_kelvin = atmo.temperature_k * atmo.heat.total_ratio(mach);
    t.pitch_deg = pitch_deg;
    t.roll_deg = roll_deg;
    t.heading_deg = heading_deg;
    t.ground_effect_factor = ge_drag_factor;

    t.total_thrust_n = total_net_thrust_n;
    t.gross_thrust_n = total_gross_n;
    t.ram_drag_n = total_ram_drag_n;
    t.total_drag_n = total_drag_n;
    t.total_lift_n = total_lift_n;
    t.thrust_to_weight_ratio = total_net_thrust_n / weight_n.max(1.0);
    t.specific_excess_power_mps = ((total_net_thrust_n - total_drag_n) * tas) / weight_n.max(1.0);

    t.effective_throttle = throttle;
    t.afterburner_ratio = avg_ab;
    t.avg_n1_fan_pct = n1_sum * inv_n;
    t.avg_n2_core_pct = n2_sum * inv_n;
    t.avg_egt_celsius = egt_sum * inv_n;
    t.inlet_recovery_eta = eta_sum * inv_n;
    t.gross_mass_kg = m.body.mass_kg;
    t.fuel_remaining_kg = fuel_rem;
    t.fuel_fraction = clamp(fuel_rem / fuel_cap, 0.0, 1.0);
    t.total_fuel_flow_kg_s = total_fuel_flow;
    t.endurance_minutes = endur_min;
    t.cg_longitudinal_m = m.body.center_of_mass_body.z;

    t.is_supercruising = mach > 1.05 && avg_ab <= 1e-3 && !wow && !all_flamed_out;
    t.weight_on_wheels = wow;
    t.engines_flamed_out = all_flamed_out;

    // Export visual articulation rig.
    let mut deflection = [0.0f32; 6];
    for (i, d) in deflection.iter_mut().enumerate() {
        if m.surface_count > i {
            *d = m.surfaces[i].current_deflection_rad;
        }
    }
    let mut nozzle = [0.0f32; 2];
    for (i, n) in nozzle.iter_mut().enumerate() {
        if m.thruster_count > i {
            *n = m.thrusters[i].nozzle_pitch_rad;
        }
    }
    let rig = &mut m.visual_rig;
    rig.left_flaperon_rad = deflection[0];
    rig.right_flaperon_rad = deflection[1];
    rig.left_stabilator_rad = deflection[2];
    rig.right_stabilator_rad = deflection[3];
    rig.left_rudder_rad = deflection[4];
    rig.right_rudder_rad = deflection[5];
    rig.left_nozzle_pitch_rad = nozzle[0];
    rig.right_nozzle_pitch_rad = nozzle[1];
    rig.gear_deploy_ratio = m.gear_deploy_ratio;
}

fn flag(b: bool) -> f32 {
    if b {
        1.0
    } else {
        0.0
    }
}

/// `sky_snapshot`: the 76-channel replay/HUD record, in its exact channel order.
pub(crate) fn snapshot(m: &Model) -> Snapshot {
    let mut state: Snapshot = [0.0; 76];
    let b = &m.body;
    let pos = b.position_world.to_array();
    let vel = b.velocity_world.to_array();
    let omega = b.angular_velocity_body.to_array();
    for i in 0..3 {
        state[i] = pos[i];
        state[3 + i] = vel[i];
        state[6 + i] = omega[i];
        state[28 + i] = m.gears[i].compression_m;
        state[31 + i] = flag(m.gears[i].on_ground);
    }
    state[9..13].copy_from_slice(&b.orientation.to_array());
    state[13] = m.gear_deploy_ratio;
    state[14] = m.thrusters[0].current_spool;
    state[15] = m.telemetry.afterburner_ratio;
    state[16] = m.telemetry.mach_number;
    state[17] = m.telemetry.g_load_normal;
    state[18] = m.telemetry.alpha_rad;
    state[19] = m.telemetry.beta_rad;
    state[20] = m.telemetry.total_drag_n;
    state[21] = m.surfaces[0].last_total_force_body.y;
    state[22] = m.surfaces[1].last_total_force_body.y;
    state[23] = m.actuated_pitch;
    state[24] = m.actuated_roll;
    state[25] = m.actuated_yaw;
    state[26] = m.actuated_airbrake;
    state[27] = flag(m.telemetry.weight_on_wheels);
    state[34] = m.telemetry.true_airspeed_mps;
    state[35] = m.telemetry.total_thrust_n;
    state[36] = m.telemetry.total_lift_n;
    for i in 0..6 {
        state[37 + i] = m.surfaces[i].current_deflection_rad;
    }
    let t = &m.telemetry;
    let fuel = &m.mass_fuel;
    state[43] = t.calibrated_airspeed_knots;
    state[44] = t.indicated_airspeed_knots;
    state[45] = t.ground_effect_factor;
    state[46] = t.structural_g_limit_pos;
    state[47] = t.effective_throttle;
    state[48] = t.avg_n1_fan_pct;
    state[49] = t.avg_n2_core_pct;
    state[50] = t.avg_egt_celsius;
    state[51] = t.gross_thrust_n;
    state[52] = t.ram_drag_n;
    state[53] = t.total_fuel_flow_kg_s;
    state[54] = fuel.total_fuel_kg;
    state[55] = fuel.max_fuel_capacity_kg;
    state[56] = b.mass_kg;
    state[57] = t.specific_excess_power_mps;
    state[58] = t.thrust_to_weight_ratio;
    state[59] = flag(t.engines_flamed_out);
    state[60] = flag(fuel.fuel_starved);
    state[61] = t.air_density_kg_m3;
    state[62] = t.dynamic_pressure_pa;
    state[63] = flag(m.sas.auto_throttle_enabled);
    state[64] = m.sas.target_ias_design_knots;
    state[65] = m.sas.target_mach_number;
    for i in 0..4 {
        state[66 + i] = fuel.tanks[i].current_fuel_kg;
    }
    let cg = b.center_of_mass_body.to_array();
    let inertia = b.inertia_body.to_array();
    state[70..73].copy_from_slice(&cg);
    state[73..76].copy_from_slice(&inertia);
    state
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::Quat;

    #[test]
    fn g_limit_weight_scaling() {
        let mut m = Model::default();
        m.sas.max_positive_g = 9.0;
        m.body.mass_kg = 24800.0;
        assert_eq!(g_limit(&m), 9.0);
        m.body.mass_kg = 100_000.0;
        assert_eq!(g_limit(&m), 9.0 * 0.55);
        m.sas.max_positive_g = 1.0;
        m.mass_fuel.design_max_g_weight_kg = 2000.0;
        m.body.mass_kg = 3000.0;
        assert_eq!(g_limit(&m), 2.0 * (2000.0f32 / 3000.0));
    }

    #[test]
    fn zeroed_model_refresh_is_finite() {
        let mut m = Model::default();
        m.body.orientation = Quat::IDENTITY;
        let air = atmosphere::local(&m, m.body.position_world.y);
        refresh(&mut m, 0.3, Ground::default(), &air);
        let t = m.telemetry;
        assert_eq!(t.effective_throttle, 0.3);
        assert_eq!(t.endurance_minutes, 999.0);
        assert_eq!(t.heading_deg, 0.0);
        assert!(!t.engines_flamed_out);
        assert!(snapshot(&m).iter().all(|v| v.is_finite()));
    }

    #[test]
    fn attitude_wow_and_snapshot_channels() {
        let mut m = Model::default();
        m.body.mass_kg = 20000.0;
        m.body.orientation = Quat::axis(std::f32::consts::FRAC_PI_2, Vec3::new(0.0, 1.0, 0.0));
        m.body.velocity_world = Vec3::new(-100.0, 0.0, 0.0);
        m.body.position_world = Vec3::new(1.0, 2.0, 3.0);
        m.gear_count = 3;
        m.gear_deploy_ratio = 1.0;
        m.gears[1].on_ground = true;
        m.thruster_count = 2;
        m.thrusters[0].flamed_out = true;
        m.thrusters[0].current_spool = 0.25;
        m.thrusters[1].nozzle_pitch_rad = 0.1;
        m.surface_count = 1;
        m.surfaces[0].current_deflection_rad = 0.2;
        m.surfaces[3].current_deflection_rad = 0.7;
        m.mass_fuel.fuel_starved = true;
        m.mass_fuel.tanks[3].current_fuel_kg = 42.0;
        let air = atmosphere::local(&m, m.body.position_world.y);
        refresh(&mut m, 1.0, Ground::default(), &air);
        let t = m.telemetry;
        assert!((t.heading_deg - 270.0).abs() < 1e-3);
        assert!(t.alpha_rad.abs() < 1e-5 && t.beta_rad.abs() < 1e-5);
        assert!(t.weight_on_wheels);
        assert!(!t.engines_flamed_out);
        assert_eq!(t.altitude_agl, 2.0);
        assert_eq!(m.visual_rig.left_flaperon_rad, 0.2);
        assert_eq!(m.visual_rig.right_stabilator_rad, 0.0);
        assert_eq!(m.visual_rig.right_nozzle_pitch_rad, 0.1);
        let s = snapshot(&m);
        assert_eq!(s[..3], [1.0, 2.0, 3.0]);
        assert_eq!(s[9..13], m.body.orientation.to_array());
        assert_eq!(s[14], 0.25);
        assert_eq!(s[27], 1.0);
        assert_eq!(s[31..34], [0.0, 1.0, 0.0]);
        assert_eq!(s[40], 0.7);
        assert_eq!(s[60], 1.0);
        assert_eq!(s[69], 42.0);
    }
}
