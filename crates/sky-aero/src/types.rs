//! State of one simulation instance. Quantities follow the game’s SI body frame.
use crate::math::{Quat, Vec3};

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Air {
    pub temperature_k: f32,
    pub pressure_pa: f32,
    pub density_kg_m3: f32,
    pub speed_of_sound_mps: f32,
    pub density_ratio_sigma: f32,
    pub pressure_ratio_delta: f32,
    pub temp_ratio_theta: f32,
    pub dynamic_viscosity_pa_s: f32,
    pub wind_velocity_world: Vec3,
    pub flow: crate::atmosphere::Flow,
    pub heat: crate::atmosphere::Heat,
    /// Copied from `Model::arc49`; only LocalFlow with the `arc49` feature uses it.
    pub arc49: bool,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Body {
    pub mass_kg: f32,
    pub inertia_body: Vec3,
    pub inv_inertia_body: Vec3,
    pub center_of_mass_body: Vec3,
    pub position_world: Vec3,
    pub velocity_world: Vec3,
    pub orientation: Quat,
    pub angular_velocity_body: Vec3,
    pub accumulated_force_world: Vec3,
    pub accumulated_torque_body: Vec3,
    pub last_non_grav_force_body: Vec3,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Airfoil {
    pub cl_slope_per_rad: f32,
    pub cl_zero_alpha: f32,
    pub cl_max: f32,
    pub stall_alpha_rad: f32,
    pub cd0_subsonic: f32,
    pub transonic_wave_drag: f32,
    pub control_effectiveness: f32,
    pub sweep_angle_rad: f32,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Surface {
    pub role: Role,
    pub geometry: crate::surface::Geometry,
    pub local_position: Vec3,
    pub chord_forward_body: Vec3,
    pub lift_normal_body: Vec3,
    pub area_m2: f32,
    pub aspect_ratio: f32,
    pub oswald_efficiency: f32,
    pub profile: Airfoil,
    pub pitch_mix_rad: f32,
    pub roll_mix_rad: f32,
    pub yaw_mix_rad: f32,
    pub brake_drag_cd: f32,
    pub current_deflection_rad: f32,
    pub last_local_alpha_rad: f32,
    pub last_dynamic_pressure_pa: f32,
    pub last_stall_fraction: f32,
    pub last_lift_force_body: Vec3,
    pub last_drag_force_body: Vec3,
    pub last_total_force_body: Vec3,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Thruster {
    pub local_nozzle_pos: Vec3,
    pub nominal_thrust_dir_body: Vec3,
    pub max_dry_thrust_sl_n: f32,
    pub max_afterburner_sl_n: f32,
    pub design_air_mass_flow_kg_s: f32,
    pub spool_rate_per_sec: f32,
    pub max_pitch_vector_rad: f32,
    pub max_yaw_vector_rad: f32,
    pub tsfc_dry_base_kg_ns: f32,
    pub tsfc_afterburner_kg_ns: f32,
    pub current_spool: f32,
    pub afterburner_ratio: f32,
    pub n1_fan_pct: f32,
    pub n2_core_pct: f32,
    pub egt_celsius: f32,
    pub inlet_recovery_eta: f32,
    pub air_mass_flow_kg_s: f32,
    pub gross_thrust_n: f32,
    pub ram_drag_n: f32,
    pub current_thrust_n: f32,
    pub fuel_flow_kg_s: f32,
    pub instant_tsfc: f32,
    pub nozzle_pitch_rad: f32,
    pub nozzle_yaw_rad: f32,
    pub flamed_out: bool,
    pub last_thrust_force_body: Vec3,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Tank {
    pub local_centroid_body: Vec3,
    pub half_extents_m: Vec3,
    pub capacity_kg: f32,
    pub current_fuel_kg: f32,
    pub burn_priority: f32,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Fuel {
    pub empty_mass_kg: f32,
    pub empty_inertia_body: Vec3,
    pub empty_cg_body: Vec3,
    pub payload_mass_kg: f32,
    pub payload_pos_body: Vec3,
    pub design_max_g_weight_kg: f32,
    pub max_fuel_capacity_kg: f32,
    pub total_fuel_kg: f32,
    pub unlimited_fuel: bool,
    pub fuel_starved: bool,
    pub negative_g_starve_timer_s: f32,
    pub tank_count: usize,
    pub tanks: [Tank; 4],
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Gear {
    pub local_mount_pos: Vec3,
    pub strut_length_m: f32,
    pub spring_stiffness_npm: f32,
    pub damper_ns_pm: f32,
    pub rolling_friction: f32,
    pub brake_friction: f32,
    pub lateral_grip: f32,
    pub max_steer_rad: f32,
    pub on_ground: bool,
    pub compression_m: f32,
    pub last_contact_force_world: Vec3,
    pub progressive_contact: bool,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Inputs {
    pub pitch_stick: f32,
    pub roll_stick: f32,
    pub yaw_pedal: f32,
    pub throttle: f32,
    pub airbrake: f32,
    pub wheel_brake: f32,
    pub gear_down: bool,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Sas {
    pub enabled: bool,
    pub auto_throttle_enabled: bool,
    pub target_ias_design_knots: f32,
    pub target_mach_number: f32,
    pub max_positive_g: f32,
    pub max_negative_g: f32,
    pub max_alpha_protect_rad: f32,
    pub pitch_rate_gain: f32,
    pub roll_rate_gain: f32,
    pub yaw_damping_gain: f32,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Telemetry {
    pub true_airspeed_mps: f32,
    pub indicated_airspeed_knots: f32,
    pub calibrated_airspeed_knots: f32,
    pub mach_number: f32,
    pub alpha_rad: f32,
    pub beta_rad: f32,
    pub g_load_normal: f32,
    pub structural_g_limit_pos: f32,
    pub altitude_msl: f32,
    pub altitude_agl: f32,
    pub air_density_kg_m3: f32,
    pub dynamic_pressure_pa: f32,
    pub total_temp_kelvin: f32,
    pub pitch_deg: f32,
    pub roll_deg: f32,
    pub heading_deg: f32,
    pub ground_effect_factor: f32,
    pub total_thrust_n: f32,
    pub gross_thrust_n: f32,
    pub ram_drag_n: f32,
    pub total_drag_n: f32,
    pub total_lift_n: f32,
    pub thrust_to_weight_ratio: f32,
    pub specific_excess_power_mps: f32,
    pub effective_throttle: f32,
    pub afterburner_ratio: f32,
    pub avg_n1_fan_pct: f32,
    pub avg_n2_core_pct: f32,
    pub avg_egt_celsius: f32,
    pub inlet_recovery_eta: f32,
    pub gross_mass_kg: f32,
    pub fuel_remaining_kg: f32,
    pub fuel_fraction: f32,
    pub total_fuel_flow_kg_s: f32,
    pub endurance_minutes: f32,
    pub cg_longitudinal_m: f32,
    pub is_supercruising: bool,
    pub weight_on_wheels: bool,
    pub engines_flamed_out: bool,
}

#[derive(Debug, Copy, Clone, Default)]
pub struct Rig {
    pub left_flaperon_rad: f32,
    pub right_flaperon_rad: f32,
    pub left_stabilator_rad: f32,
    pub right_stabilator_rad: f32,
    pub left_rudder_rad: f32,
    pub right_rudder_rad: f32,
    pub left_nozzle_pitch_rad: f32,
    pub right_nozzle_pitch_rad: f32,
    pub gear_deploy_ratio: f32,
    pub canopy_open_ratio: f32,
}

#[derive(Debug, Copy, Clone, Default)]
pub(crate) struct Model {
    pub body: Body,
    pub integrator: Integrator,
    pub sas: Sas,
    pub mass_fuel: Fuel,
    pub isa_temp_offset_k: f32,
    pub surface_count: usize,
    pub surfaces: [Surface; 12],
    pub thruster_count: usize,
    pub thrusters: [Thruster; 4],
    pub gear_count: usize,
    pub gears: [Gear; 4],
    pub gear_deploy_ratio: f32,
    pub actuated_pitch: f32,
    pub actuated_roll: f32,
    pub actuated_yaw: f32,
    pub actuated_airbrake: f32,
    pub auto_throttle_integrator: f32,
    pub ambient_wind_world: Vec3,
    pub telemetry: Telemetry,
    pub visual_rig: Rig,
    pub sky_profile: u32,
    pub aerodynamics: crate::Aerodynamics,
    pub sky_humidity: f32,
    pub sky_starter_tick: u32,
    /// Per-instance Arc 49 engine request. Off by default in every build.
    pub arc49: bool,
}

#[derive(Debug, Copy, Clone, Default, PartialEq, Eq)]
pub(crate) enum Integrator {
    #[default]
    Euler,
    Rk4,
}
#[derive(Debug, Copy, Clone, Default, PartialEq, Eq)]
pub enum Role {
    #[default]
    LeftWing,
    RightWing,
    LeftStabilator,
    RightStabilator,
    LeftVerticalTail,
    RightVerticalTail,
    FuselageLiftBody,
    FuselageSideBody,
}
