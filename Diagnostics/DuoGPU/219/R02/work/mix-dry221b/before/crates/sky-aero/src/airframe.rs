//! Airframe setup, flight reset, mass properties, fuel and payload.
//! Mirrors AeroAircraft.c lines 86–254 and 610–987 (create/destroy are ownership only).
use std::f32::consts::PI;

use crate::math::{clamp, Quat, Vec3};
use crate::types::{Airfoil, Body, Fuel, Integrator, Model, Role, Surface, Tank};
use crate::{atmosphere, dynamics, propulsion, telemetry};
use crate::{Ground, DT};

const MAX_FUEL_TANKS: usize = 4;

/// aero_aircraft_init_f22: zeroed model with the game's F-22 configuration, then a flight reset.
pub(crate) fn new(alt: f32, mach: f32) -> Model {
    let mut m = Model {
        integrator: Integrator::Rk4,
        ..Model::default()
    };

    m.sas.enabled = true;
    m.sas.auto_throttle_enabled = false;
    m.sas.target_ias_design_knots = 350.0;
    m.sas.target_mach_number = 0.85;
    m.sas.max_positive_g = 9.0;
    m.sas.max_negative_g = -3.0;
    m.sas.max_alpha_protect_rad = crate::ALPHA_LIMIT_RAD;
    m.sas.pitch_rate_gain = 0.45;
    m.sas.roll_rate_gain = 0.25;
    m.sas.yaw_damping_gain = 0.65;

    m.mass_fuel = f22_fuel_system();

    m.body = Body::new(
        24200.0,
        Vec3::new(165000.0, 215000.0, 62000.0),
        Vec3::new(0.0, alt, 0.0),
        Vec3::new(0.0, 0.0, 0.0),
        Quat::new(0.0, 0.0, 0.0, 1.0),
    );
    set_fuel(&mut m, 4500.0 / 8200.0);

    m.surface_count = 8;

    let sweep42 = 42.0 * (PI / 180.0);
    let wing_prof = Airfoil {
        cl_slope_per_rad: 3.85,
        cl_zero_alpha: 0.038,
        cl_max: 1.45,
        stall_alpha_rad: 0.40,
        cd0_subsonic: 0.0082,
        transonic_wave_drag: 0.0115,
        control_effectiveness: 0.55,
        sweep_angle_rad: sweep42,
    };
    m.surfaces[0] = make_surface(
        Role::LeftWing,
        Vec3::new(-3.50, 0.05, 0.35),
        Vec3::new(0.0, 1.0, 0.0),
        39.0,
        2.36,
        0.82,
        wing_prof,
        0.0,
        0.32,
        0.0,
        0.035,
    );
    m.surfaces[1] = make_surface(
        Role::RightWing,
        Vec3::new(3.50, 0.05, 0.35),
        Vec3::new(0.0, 1.0, 0.0),
        39.0,
        2.36,
        0.82,
        wing_prof,
        0.0,
        -0.32,
        0.0,
        0.035,
    );

    let stab_prof = Airfoil {
        cl_slope_per_rad: 2.20,
        cl_zero_alpha: -0.015,
        cl_max: 1.45,
        stall_alpha_rad: 0.62,
        cd0_subsonic: 0.0088,
        transonic_wave_drag: 0.0105,
        control_effectiveness: 1.45,
        sweep_angle_rad: sweep42,
    };
    m.surfaces[2] = make_surface(
        Role::LeftStabilator,
        Vec3::new(-2.40, 0.06, 6.80),
        Vec3::new(0.0, 1.0, 0.0),
        6.4,
        2.20,
        0.80,
        stab_prof,
        -0.42,
        0.14,
        0.0,
        0.020,
    );
    m.surfaces[3] = make_surface(
        Role::RightStabilator,
        Vec3::new(2.40, 0.06, 6.80),
        Vec3::new(0.0, 1.0, 0.0),
        6.4,
        2.20,
        0.80,
        stab_prof,
        -0.42,
        -0.14,
        0.0,
        0.020,
    );

    let cant_rad = 28.0 * (PI / 180.0);
    let c28 = cant_rad.cos();
    let s28 = cant_rad.sin();
    let vtail_prof = Airfoil {
        cl_slope_per_rad: 2.80,
        cl_zero_alpha: 0.0,
        cl_max: 1.30,
        stall_alpha_rad: 0.42,
        cd0_subsonic: 0.0088,
        transonic_wave_drag: 0.0105,
        control_effectiveness: 0.65,
        sweep_angle_rad: 38.0 * (PI / 180.0),
    };
    m.surfaces[4] = make_surface(
        Role::LeftVerticalTail,
        Vec3::new(-1.85, 1.55, 6.35),
        Vec3::new(-c28, -s28, 0.0),
        8.3,
        1.85,
        0.78,
        vtail_prof,
        0.0,
        0.0,
        0.35,
        0.045,
    );
    m.surfaces[5] = make_surface(
        Role::RightVerticalTail,
        Vec3::new(1.85, 1.55, 6.35),
        Vec3::new(-c28, s28, 0.0),
        8.3,
        1.85,
        0.78,
        vtail_prof,
        0.0,
        0.0,
        0.35,
        0.045,
    );

    let fuse_lift_prof = Airfoil {
        cl_slope_per_rad: 3.20,
        cl_zero_alpha: 0.055,
        cl_max: 1.35,
        stall_alpha_rad: 0.48,
        cd0_subsonic: 0.0052,
        transonic_wave_drag: 0.0068,
        control_effectiveness: 0.0,
        sweep_angle_rad: 55.0 * (PI / 180.0),
    };
    m.surfaces[6] = make_surface(
        Role::FuselageLiftBody,
        Vec3::new(0.0, 0.0, -0.45),
        Vec3::new(0.0, 1.0, 0.0),
        30.0,
        1.45,
        0.72,
        fuse_lift_prof,
        0.0,
        0.0,
        0.0,
        0.045,
    );

    let fuse_side_prof = Airfoil {
        cl_slope_per_rad: 1.25,
        cl_zero_alpha: 0.0,
        cl_max: 0.95,
        stall_alpha_rad: 0.45,
        cd0_subsonic: 0.0076,
        transonic_wave_drag: 0.0085,
        control_effectiveness: 0.0,
        sweep_angle_rad: 55.0 * (PI / 180.0),
    };
    m.surfaces[7] = make_surface(
        Role::FuselageSideBody,
        Vec3::new(0.0, 0.10, -0.20),
        Vec3::new(1.0, 0.0, 0.0),
        14.0,
        0.85,
        0.65,
        fuse_side_prof,
        0.0,
        0.0,
        0.0,
        0.0,
    );

    m.thruster_count = 2;
    let max_tvc_rad = 20.0 * (PI / 180.0);
    for (i, t) in m.thrusters.iter_mut().take(2).enumerate() {
        let x_pos = if i == 0 { -0.72 } else { 0.72 };
        t.local_nozzle_pos = Vec3::new(x_pos, 0.0, 8.55);
        t.nominal_thrust_dir_body = Vec3::new(0.0, 0.0, -1.0);
        t.max_dry_thrust_sl_n = 116000.0;
        t.max_afterburner_sl_n = 40000.0;
        t.design_air_mass_flow_kg_s = 124.0;
        t.spool_rate_per_sec = 1.85;
        t.max_pitch_vector_rad = max_tvc_rad;
        t.max_yaw_vector_rad = 0.0;
        t.tsfc_dry_base_kg_ns = 2.20e-5;
        t.tsfc_afterburner_kg_ns = 6.10e-5;
    }

    m.gear_count = 3;
    let nose = &mut m.gears[0];
    nose.local_mount_pos = Vec3::new(0.0, -0.65, -5.20);
    nose.strut_length_m = 1.45;
    nose.spring_stiffness_npm = 240000.0;
    nose.damper_ns_pm = 52000.0;
    nose.rolling_friction = 0.018;
    nose.brake_friction = 0.35;
    nose.lateral_grip = 0.85;
    nose.max_steer_rad = 0.52;

    for (g, x_pos) in m.gears[1..3].iter_mut().zip([-1.95, 1.95]) {
        g.local_mount_pos = Vec3::new(x_pos, -0.60, 0.95);
        g.strut_length_m = 1.40;
        g.spring_stiffness_npm = 560000.0;
        g.damper_ns_pm = 130000.0;
        g.rolling_friction = 0.018;
        g.brake_friction = 0.68;
        g.lateral_grip = 0.88;
        g.max_steer_rad = 0.0;
    }

    let start_on_runway = alt <= 2.5 && mach < 0.05;
    let start_pos = Vec3::new(0.0, alt, 0.0);
    reset(&mut m, start_pos, 0.0, mach, start_on_runway);
    m
}

/// Mass/fuel block of aero_aircraft_init_f22: OEW 19,700 kg, four internal tanks, all empty.
fn f22_fuel_system() -> Fuel {
    let mut f = Fuel {
        empty_mass_kg: 19700.0,
        empty_inertia_body: Vec3::new(145000.0, 192000.0, 51500.0),
        empty_cg_body: Vec3::new(0.0, 0.0, -0.02),
        payload_mass_kg: 0.0,
        payload_pos_body: Vec3::new(0.0, -0.25, -0.10),
        design_max_g_weight_kg: 24800.0,
        unlimited_fuel: false,
        tank_count: 4,
        ..Fuel::default()
    };
    // Wing tanks burn first (priority 2), fuselage tanks after (priority 1).
    f.tanks[0] = Tank {
        local_centroid_body: Vec3::new(-2.85, 0.05, 0.38),
        half_extents_m: Vec3::new(1.65, 0.18, 1.45),
        capacity_kg: 1500.0,
        current_fuel_kg: 0.0,
        burn_priority: 2.0,
    };
    f.tanks[1] = Tank {
        local_centroid_body: Vec3::new(2.85, 0.05, 0.38),
        half_extents_m: Vec3::new(1.65, 0.18, 1.45),
        capacity_kg: 1500.0,
        current_fuel_kg: 0.0,
        burn_priority: 2.0,
    };
    f.tanks[2] = Tank {
        local_centroid_body: Vec3::new(0.0, 0.12, -2.10),
        half_extents_m: Vec3::new(0.85, 0.50, 1.35),
        capacity_kg: 2500.0,
        current_fuel_kg: 0.0,
        burn_priority: 1.0,
    };
    f.tanks[3] = Tank {
        local_centroid_body: Vec3::new(0.0, 0.14, 1.96),
        half_extents_m: Vec3::new(0.95, 0.48, 1.50),
        capacity_kg: 2700.0,
        current_fuel_kg: 0.0,
        burn_priority: 1.0,
    };
    f
}

#[allow(clippy::too_many_arguments)]
fn make_surface(
    role: Role,
    pos: Vec3,
    lift_normal: Vec3,
    area_m2: f32,
    aspect_ratio: f32,
    oswald_eff: f32,
    profile: Airfoil,
    pitch_mix: f32,
    roll_mix: f32,
    yaw_mix: f32,
    brake_cd: f32,
) -> Surface {
    let lift_normal_body = lift_normal.normalize();
    let chord_forward_body = Vec3::NEG_Z;
    Surface {
        role,
        geometry: crate::surface::Geometry::new(
            chord_forward_body,
            lift_normal_body,
            area_m2,
            aspect_ratio,
            profile.sweep_angle_rad,
        ),
        local_position: pos,
        chord_forward_body,
        lift_normal_body,
        area_m2,
        aspect_ratio,
        oswald_efficiency: oswald_eff,
        profile,
        pitch_mix_rad: pitch_mix,
        roll_mix_rad: roll_mix,
        yaw_mix_rad: yaw_mix,
        brake_drag_cd: brake_cd,
        ..Surface::default()
    }
}

/// aero_aircraft_reset_flight.
pub(crate) fn reset(m: &mut Model, pos: Vec3, heading_deg: f32, mach: f32, runway: bool) {
    recompute(m);

    let mut spawn_pos = pos;
    if runway && spawn_pos.y < 1.50 {
        spawn_pos.y += 1.84;
    }

    let heading_rad = heading_deg * (PI / 180.0);
    let q_heading = Quat::axis(-heading_rad, Vec3::new(0.0, 1.0, 0.0)).normalize();

    let atmo = atmosphere::isa(spawn_pos.y, m.isa_temp_offset_k, m.ambient_wind_world);
    let mach_clamped = 0.0f32.max(mach);
    let speed = mach_clamped * atmo.speed_of_sound_mps;
    let fwd_world = q_heading.act(Vec3::new(0.0, 0.0, -1.0));

    m.body.position_world = spawn_pos;
    m.body.velocity_world = fwd_world * speed;
    m.body.orientation = q_heading;
    m.body.angular_velocity_body = Vec3::new(0.0, 0.0, 0.0);
    m.body.clear_forces();

    m.gear_deploy_ratio = if runway { 1.0 } else { 0.0 };
    m.actuated_pitch = 0.0;
    m.actuated_roll = 0.0;
    m.actuated_yaw = 0.0;
    m.actuated_airbrake = 0.0;
    m.auto_throttle_integrator = 0.0;
    m.mass_fuel.negative_g_starve_timer_s = 0.0;
    m.mass_fuel.fuel_starved = !m.mass_fuel.unlimited_fuel && m.mass_fuel.total_fuel_kg <= 0.05;

    let surface_count = m.surface_count;
    for s in m.surfaces.iter_mut().take(surface_count) {
        s.current_deflection_rad = 0.0;
    }

    let init_pla = if runway {
        if mach_clamped > 0.05 {
            0.45
        } else {
            0.0
        }
    } else if mach_clamped >= 1.0 {
        0.80
    } else {
        0.62
    };
    let starved = m.mass_fuel.fuel_starved;
    let thruster_count = m.thruster_count;
    for t in m.thrusters.iter_mut().take(thruster_count) {
        propulsion::update(
            t,
            init_pla,
            0.0,
            0.0,
            &atmo,
            mach_clamped,
            runway,
            starved,
            0.0,
        );
    }

    let gear_count = m.gear_count;
    for g in m.gears.iter_mut().take(gear_count) {
        g.on_ground = false;
        g.compression_m = 0.0;
        g.last_contact_force_world = Vec3::new(0.0, 0.0, 0.0);
    }

    let brake = if runway { 0.5 } else { 0.0 };
    let mut body_copy = m.body;
    let step = dynamics::Step {
        yaw: 0.,
        brake,
        dt: DT as f32,
        ground: Ground::default(),
    };
    let local = atmosphere::local(m, body_copy.position_world.y);
    let ground_y = dynamics::forces(m, &mut body_copy, step, &local, true);
    m.body = body_copy;
    telemetry::refresh(m, init_pla, ground_y, &local);

    m.sas.target_ias_design_knots = 145.0f32.max(m.telemetry.calibrated_airspeed_knots);
    m.sas.target_mach_number = 0.35f32.max(m.telemetry.mach_number);
}

/// aero_aircraft_recompute_mass_properties: mass, composite CG and principal inertia (parallel axis).
pub(crate) fn recompute(m: &mut Model) {
    let mf = &mut m.mass_fuel;
    let empty_m = mf.empty_mass_kg.max(100.0);
    let payload_m = mf.payload_mass_kg.max(0.0);

    let mut fuel_sum = 0.0f32;
    let mut cap_sum = 0.0f32;
    let mut weighted_pos = empty_m * mf.empty_cg_body + payload_m * mf.payload_pos_body;

    let n_tanks = mf.tank_count.min(MAX_FUEL_TANKS);
    for tk in mf.tanks.iter_mut().take(n_tanks) {
        tk.current_fuel_kg = clamp(tk.current_fuel_kg, 0.0, tk.capacity_kg.max(0.0));
        fuel_sum += tk.current_fuel_kg;
        cap_sum += tk.capacity_kg.max(0.0);
        weighted_pos += tk.current_fuel_kg * tk.local_centroid_body;
    }

    mf.total_fuel_kg = fuel_sum;
    mf.max_fuel_capacity_kg = cap_sum;

    let total_mass = empty_m + payload_m + fuel_sum;
    let cg = weighted_pos / total_mass;

    let d_empty = mf.empty_cg_body - cg;
    let mut ixx =
        mf.empty_inertia_body.x + empty_m * (d_empty.y * d_empty.y + d_empty.z * d_empty.z);
    let mut iyy =
        mf.empty_inertia_body.y + empty_m * (d_empty.x * d_empty.x + d_empty.z * d_empty.z);
    let mut izz =
        mf.empty_inertia_body.z + empty_m * (d_empty.x * d_empty.x + d_empty.y * d_empty.y);

    if payload_m > 0.0 {
        let d_pay = mf.payload_pos_body - cg;
        ixx += payload_m * (d_pay.y * d_pay.y + d_pay.z * d_pay.z);
        iyy += payload_m * (d_pay.x * d_pay.x + d_pay.z * d_pay.z);
        izz += payload_m * (d_pay.x * d_pay.x + d_pay.y * d_pay.y);
    }

    for tk in mf.tanks.iter().take(n_tanks) {
        let mass = tk.current_fuel_kg;
        if mass <= 0.01 {
            continue;
        }
        let he = tk.half_extents_m;
        // Solid cuboid with half extents h: (1/12)·m·(2h)² terms = (1/3)·m·h² terms.
        let self_ixx = (1.0 / 3.0) * mass * (he.y * he.y + he.z * he.z);
        let self_iyy = (1.0 / 3.0) * mass * (he.x * he.x + he.z * he.z);
        let self_izz = (1.0 / 3.0) * mass * (he.x * he.x + he.y * he.y);

        let d = tk.local_centroid_body - cg;
        ixx += self_ixx + mass * (d.y * d.y + d.z * d.z);
        iyy += self_iyy + mass * (d.x * d.x + d.z * d.z);
        izz += self_izz + mass * (d.x * d.x + d.y * d.y);
    }

    m.body.center_of_mass_body = cg;
    m.body.set_mass(total_mass, Vec3::new(ixx, iyy, izz));
}

/// aero_aircraft_consume_fuel: drains `burned` kg from the highest-priority non-empty tank group,
/// shared in proportion to contents; also tracks negative-G collector starvation.
pub(crate) fn consume(m: &mut Model, burned: f32, current_g: f32, dt: f32) {
    let mf = &mut m.mass_fuel;
    let n_tanks = mf.tank_count.min(MAX_FUEL_TANKS);

    if current_g < -0.45 {
        mf.negative_g_starve_timer_s += dt;
    } else {
        mf.negative_g_starve_timer_s = 0.0f32.max(mf.negative_g_starve_timer_s - 2.5 * dt);
    }

    if !mf.unlimited_fuel && burned > 0.0 && mf.total_fuel_kg > 0.0 {
        let mut remaining_to_burn = burned;
        let mut pass = 0;
        while pass < 4 && remaining_to_burn > 1e-6 {
            let tanks = &mut mf.tanks[..n_tanks];
            let mut max_prio = -1e9f32;
            for tk in tanks.iter() {
                if tk.current_fuel_kg > 1e-4 && tk.burn_priority > max_prio {
                    max_prio = tk.burn_priority;
                }
            }
            if max_prio < -1e8 {
                break;
            }

            let mut group_fuel = 0.0f32;
            for tk in tanks.iter() {
                if tk.current_fuel_kg > 1e-4 && (tk.burn_priority - max_prio).abs() < 0.05 {
                    group_fuel += tk.current_fuel_kg;
                }
            }
            if group_fuel <= 1e-5 {
                break;
            }

            let take_from_group = remaining_to_burn.min(group_fuel);
            for tk in tanks.iter_mut() {
                if tk.current_fuel_kg > 1e-4 && (tk.burn_priority - max_prio).abs() < 0.05 {
                    let share = tk.current_fuel_kg / group_fuel;
                    tk.current_fuel_kg = 0.0f32.max(tk.current_fuel_kg - take_from_group * share);
                }
            }
            remaining_to_burn -= take_from_group;
            pass += 1;
        }
        recompute(m);
    }

    let mf = &mut m.mass_fuel;
    let out_of_fuel = !mf.unlimited_fuel && mf.total_fuel_kg <= 0.05;
    let neg_g_starved = mf.negative_g_starve_timer_s > 12.0;
    mf.fuel_starved = out_of_fuel || neg_g_starved;
}

/// aero_aircraft_set_fuel_fraction: empties every tank, then fills the lowest burn priority first.
pub(crate) fn set_fuel(m: &mut Model, fraction: f32) {
    let mf = &mut m.mass_fuel;
    let n_tanks = mf.tank_count.min(MAX_FUEL_TANKS);
    let tanks = &mut mf.tanks[..n_tanks];

    let mut total_cap = 0.0f32;
    for tk in tanks.iter_mut() {
        total_cap += tk.capacity_kg.max(0.0);
        tk.current_fuel_kg = 0.0;
    }

    let frac = clamp(if fraction.is_finite() { fraction } else { 0.55 }, 0.0, 1.0);
    let mut fuel_to_distribute = frac * total_cap;

    let mut pass = 0;
    while pass < 4 && fuel_to_distribute > 1e-4 {
        let mut min_prio = 1e9f32;
        for tk in tanks.iter() {
            let space = tk.capacity_kg - tk.current_fuel_kg;
            if space > 1e-4 && tk.burn_priority < min_prio {
                min_prio = tk.burn_priority;
            }
        }
        if min_prio > 1e8 {
            break;
        }

        let mut group_space = 0.0f32;
        for tk in tanks.iter() {
            let space = tk.capacity_kg - tk.current_fuel_kg;
            if space > 1e-4 && (tk.burn_priority - min_prio).abs() < 0.05 {
                group_space += space;
            }
        }
        if group_space <= 1e-4 {
            break;
        }

        let add_group = fuel_to_distribute.min(group_space);
        for tk in tanks.iter_mut() {
            let space = tk.capacity_kg - tk.current_fuel_kg;
            if space > 1e-4 && (tk.burn_priority - min_prio).abs() < 0.05 {
                let share = space / group_space;
                tk.current_fuel_kg += add_group * share;
            }
        }
        fuel_to_distribute -= add_group;
        pass += 1;
    }

    mf.negative_g_starve_timer_s = 0.0;
    recompute(m);
    let mf = &mut m.mass_fuel;
    mf.fuel_starved = !mf.unlimited_fuel && mf.total_fuel_kg <= 0.05;
}

/// aero_aircraft_set_payload_mass.
pub(crate) fn set_payload(m: &mut Model, mass: f32) {
    m.mass_fuel.payload_mass_kg = 0.0f32.max(if mass.is_finite() { mass } else { 0.0 });
    recompute(m);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fuel_model() -> Model {
        let mut m = Model {
            mass_fuel: f22_fuel_system(),
            ..Model::default()
        };
        m.body = Body::new(
            24200.0,
            Vec3::new(165000.0, 215000.0, 62000.0),
            Vec3::new(0.0, 0.0, 0.0),
            Vec3::new(0.0, 0.0, 0.0),
            Quat::new(0.0, 0.0, 0.0, 1.0),
        );
        m
    }

    #[test]
    fn default_load_fills_fuselage_first() {
        let mut m = fuel_model();
        set_fuel(&mut m, 4500.0 / 8200.0);
        let t = &m.mass_fuel.tanks;
        assert_eq!(m.mass_fuel.max_fuel_capacity_kg, 8200.0);
        assert!((m.mass_fuel.total_fuel_kg - 4500.0).abs() < 0.01);
        assert_eq!(t[0].current_fuel_kg, 0.0);
        assert_eq!(t[1].current_fuel_kg, 0.0);
        assert!((t[2].current_fuel_kg / t[3].current_fuel_kg - 2500.0 / 2700.0).abs() < 1e-5);
        assert!((m.body.mass_kg - 24200.0).abs() < 0.01);
        assert!(!m.mass_fuel.fuel_starved);
    }

    #[test]
    fn burn_drains_wings_first_then_starves() {
        let mut m = fuel_model();
        set_fuel(&mut m, 1.0);
        consume(&mut m, 1000.0, 1.0, 0.01);
        let t = m.mass_fuel.tanks;
        assert!((t[0].current_fuel_kg - 1000.0).abs() < 0.01);
        assert!((t[1].current_fuel_kg - 1000.0).abs() < 0.01);
        assert_eq!(t[2].current_fuel_kg, 2500.0);
        consume(&mut m, 9000.0, 1.0, 0.01);
        assert!(m.mass_fuel.total_fuel_kg <= 0.05);
        assert!(m.mass_fuel.fuel_starved);
    }

    #[test]
    fn negative_g_timer_and_payload() {
        let mut m = fuel_model();
        set_fuel(&mut m, f32::NAN);
        assert!((m.mass_fuel.total_fuel_kg - 0.55 * 8200.0).abs() < 0.01);
        for _ in 0..13 {
            consume(&mut m, 0.0, -1.0, 1.0);
        }
        assert!(m.mass_fuel.fuel_starved);
        let mass = m.body.mass_kg;
        let cg_y = m.body.center_of_mass_body.y;
        set_payload(&mut m, f32::INFINITY);
        assert_eq!(m.mass_fuel.payload_mass_kg, 0.0);
        set_payload(&mut m, 1000.0);
        assert!((m.body.mass_kg - mass - 1000.0).abs() < 0.01);
        assert!(m.body.center_of_mass_body.y < cg_y);
    }
}
