//! Deterministic, fixed-step gameplay. The state and all computation live in Rust.
//! The archived C17 implementation is only used by the separate differential tests.
#![forbid(unsafe_code)]
mod airframe;
mod atmosphere;
mod body;
mod controls;
mod diagnostics;
mod dynamics;
mod math;
mod propulsion;
mod surface;
mod telemetry;
mod types;
use math::{Quat, Vec3};
pub use propulsion::LIVE_NET_THRUST_GAIN;
use types::{Inputs, Model};
pub use types::{Rig, Role};
// Rounded design input from the old replays. Changing to π/4 alters the controls.
#[allow(clippy::approx_constant)]
const ALPHA_LIMIT_RAD: f32 = 0.7854;
const G: f32 = 9.80665;
pub type Snapshot = [f32; 76];
pub const HZ: u32 = 120;
pub const DT: f64 = 1.0 / HZ as f64;
pub type Result<T> = std::result::Result<T, &'static str>;

#[derive(Clone, Copy, Debug)]
pub struct Launch {
    pub xyz: [f32; 3],
    pub heading_deg: f32,
    pub speed: f32,
    pub ground_y: f32,
    pub grounded: bool,
    pub fuel_fraction: f32,
    pub temperature_delta: f32,
}
#[derive(Default, Clone, Copy)]
pub struct Command {
    pub pitch: f32,
    pub roll: f32,
    pub yaw: f32,
    pub throttle: f32,
    pub air_brake: bool,
    pub wheel_brake: bool,
    pub gear: bool,
    pub sas: bool,
    pub smooth_trim: bool,
}
#[repr(u32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Profile {
    Legacy,
    Sim,
    Arcade,
}
/// A separate choice from handling assists. Legacy always uses its original solver.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub enum Aerodynamics {
    /// Pure Rust reproduction of the old recordings, including Sim and Arcade.
    Reference160,
    /// Humid gas properties and local section flow, enabled since Build 161.
    #[default]
    LocalFlow,
    /// LocalFlow with twice the air-brake drag, for live battle flights since
    /// Dev 237. Identical to LocalFlow, bit for bit, while the brake is shut.
    Battle237,
}
impl Aerodynamics {
    /// Multiplier on every panel's air-brake drag coefficient.
    pub(crate) fn brake_gain(self) -> f32 {
        match self {
            Self::Reference160 | Self::LocalFlow => 1.,
            Self::Battle237 => 2.,
        }
    }
}
#[derive(Clone, Copy, Default)]
struct Ground {
    query: Option<fn(f32, f32) -> f32>,
    fallback: f32,
    sample_normals: bool,
    height: f32,
}
impl Ground {
    fn at(self, height: f32) -> Self {
        Self { height, ..self }
    }
    // Center-of-mass and instrument queries never need terrain derivatives.
    fn height_at(self, x: f32, z: f32) -> f32 {
        let y = self.query.map_or(self.fallback, |query| query(x, z));
        if y.is_finite() {
            y
        } else {
            self.fallback
        }
    }
    fn contact(self, wheel: Vec3) -> (f32, Vec3) {
        let Vec3 { x, y: bottom, z } = wheel;
        let Some(query) = self.query else {
            return (self.fallback, Vec3::Y);
        };
        let y = query(x, z);
        if !y.is_finite() {
            return (self.fallback, Vec3::Y);
        }
        // A slope only scales positive penetration. A wheel above the
        // sampled height cannot touch, so skip all four finite differences.
        if self.sample_normals && bottom < y && self.height - y < 12. {
            let dx = query(x - 0.6, z) - query(x + 0.6, z);
            let dz = query(x, z - 0.6) - query(x, z + 0.6);
            if dx.is_finite() && dz.is_finite() {
                return (y, Vec3::new(dx, 1.2, dz).normalize());
            }
        }
        (y, Vec3::Y)
    }
}
pub struct Aircraft {
    model: Model,
    ground: Ground,
    trim_load: Option<f32>,
}
impl Aircraft {
    pub fn launch(params: Launch) -> Result<Self> {
        Self::with_ground(params, None)
    }
    /// Optional terrain height query in world metres. Return NaN outside coverage.
    pub fn with_ground(params: Launch, query: Option<fn(f32, f32) -> f32>) -> Result<Self> {
        let Launch {
            xyz: [x, y, z],
            heading_deg,
            speed,
            ground_y,
            grounded,
            fuel_fraction,
            temperature_delta,
        } = params;
        if ![x, y, z, ground_y, heading_deg]
            .iter()
            .all(|v| v.is_finite())
            || !(0.0..=1.0).contains(&fuel_fraction)
            || !(-15.0..=20.0).contains(&temperature_delta)
            || !(0.0..=2000.0).contains(&speed)
        {
            return Err("invalid launch");
        }
        let mach = speed / atmosphere::isa(y, temperature_delta, Vec3::ZERO).speed_of_sound_mps;
        let mut model = airframe::new(y, mach);
        model.isa_temp_offset_k = temperature_delta;
        airframe::set_fuel(&mut model, fuel_fraction);
        airframe::reset(&mut model, params.xyz.into(), heading_deg, mach, grounded);
        Ok(Self {
            model,
            ground: Ground {
                query,
                fallback: ground_y,
                ..Default::default()
            },
            trim_load: None,
        })
    }
    /// Per-panel role, incidence (rad), dynamic pressure (Pa), separated fraction.
    pub fn sections(&self) -> impl Iterator<Item = (Role, f32, f32, f32)> + '_ {
        self.model.surfaces[..self.model.surface_count]
            .iter()
            .map(|s| {
                (
                    s.role,
                    s.last_local_alpha_rad,
                    s.last_dynamic_pressure_pa,
                    s.last_stall_fraction,
                )
            })
    }
    pub fn rig(&self) -> Rig {
        self.model.visual_rig
    }
    pub fn snapshot(&self) -> Result<Snapshot> {
        let s = telemetry::snapshot(&self.model);
        if s.iter().all(|v| v.is_finite()) {
            Ok(s)
        } else {
            Err("non-finite native state")
        }
    }
    pub fn step(&mut self, input: Command) -> Result<Snapshot> {
        let Command {
            pitch,
            roll,
            yaw,
            throttle,
            air_brake,
            wheel_brake,
            gear,
            sas,
            smooth_trim,
        } = input;
        if ![pitch, roll, yaw].iter().all(|v| (-1.0..=1.0).contains(v))
            || !(0.0..=1.0).contains(&throttle)
        {
            return Err("invalid native command");
        }
        let controls = Inputs {
            pitch_stick: pitch,
            roll_stick: roll,
            yaw_pedal: yaw,
            throttle,
            airbrake: u8::from(air_brake) as f32,
            wheel_brake: u8::from(wheel_brake) as f32,
            gear_down: gear,
        };
        let m = &mut self.model;
        m.sas.enabled = sas;
        let h = DT as f32;
        let t = &mut m.telemetry;
        // Only filter the previous sample used for neutral trim. The HUD
        // receives the actual load calculated by the current step.
        if smooth_trim && sas && pitch.abs() <= 0.02 && !t.weight_on_wheels {
            let load = self.trim_load.get_or_insert(t.g_load_normal);
            *load += (t.g_load_normal - *load) * (h / (0.085 + h));
            let u = ((t.dynamic_pressure_pa - 43500.) / 11500.).clamp(0., 1.);
            t.g_load_normal += (*load - t.g_load_normal) * u * u * (3. - 2. * u);
        } else {
            self.trim_load = None;
        }
        let ground = self.ground.at(m.body.position_world.y);
        controls::step(m, &controls, h, ground);
        self.snapshot()
    }
    pub fn apply_motion(&mut self, a: &Snapshot) -> Result<()> {
        let norm = a[9..13].iter().map(|x| x * x).sum::<f32>();
        if !(0.999..=1.001).contains(&norm) || !a[..13].iter().all(|x| x.is_finite()) {
            return Err("invalid motion");
        }
        let b = &mut self.model.body;
        b.position_world = Vec3::new(a[0], a[1], a[2]);
        b.velocity_world = Vec3::new(a[3], a[4], a[5]);
        b.angular_velocity_body = Vec3::new(a[6], a[7], a[8]);
        b.orientation = Quat::new(a[9], a[10], a[11], a[12]);
        Ok(())
    }
    pub fn set_body(&mut self, a: &Snapshot) -> Result<()> {
        if !a[13..=14].iter().all(|v| (0.0..=1.0).contains(v)) {
            return Err("invalid initial body");
        }
        self.apply_motion(a)?;
        self.trim_load = None;
        self.model.gear_deploy_ratio = a[13];
        for engine in &mut self.model.thrusters[..self.model.thruster_count] {
            engine.current_spool = a[14];
        }
        Ok(())
    }
    /// Select before starting a recording. Has no effect on the Legacy profile.
    pub fn set_aerodynamics(&mut self, version: Aerodynamics) {
        self.model.aerodynamics = version;
    }
    /// Request the Arc 49 engine (+12 % net thrust) for this instance only.
    /// Takes effect only with the `arc49` feature and LocalFlow air; Legacy
    /// and Reference160 keep Arc 07. Default false. Set before the first tick.
    pub fn set_arc49(&mut self, enabled: bool) {
        self.model.arc49 = enabled;
    }
    pub fn arc49(&self) -> bool {
        self.model.arc49
    }
    pub fn handling(&mut self, profile: Profile) {
        let m = &mut self.model;
        if m.sky_profile == profile as u32 {
            return;
        }
        m.sky_profile = profile as u32;
        let active = profile != Profile::Legacy;
        self.ground.sample_normals = active;
        let gears = &mut m.gears[..m.gear_count];
        for gear in gears.iter_mut() {
            gear.progressive_contact = active;
        }
        if let Some(nose) = gears.first_mut() {
            nose.local_mount_pos.y = if active { -0.47 } else { -0.65 };
        }
    }
    pub fn density(&self, altitude: f32) -> f32 {
        atmosphere::local(&self.model, altitude).density_kg_m3
    }
    /// World-space [east, up, south] m/s. Relative humidity is a fraction.
    pub fn environment(&mut self, wind: [f32; 3], humidity: f32) -> Result<()> {
        if !wind.iter().all(|v| (-150.0..=150.0).contains(v)) || !(0.0..=1.0).contains(&humidity) {
            return Err("invalid atmosphere");
        }
        self.model.ambient_wind_world = wind.into();
        self.model.sky_humidity = humidity;
        Ok(())
    }
    pub fn cold_start(&mut self) {
        self.model.sky_starter_tick = 1;
    }
    /// Static temperature K, pressure Pa, density kg/m³, sound speed and CAS m/s.
    pub fn airdata(&self, altitude: f32, mach: f32) -> Result<[f32; 5]> {
        if !altitude.is_finite() || !(0.0..=8.0).contains(&mach) {
            return Err("invalid airdata query");
        }
        let a = atmosphere::local(&self.model, altitude);
        Ok([
            a.temperature_k,
            a.pressure_pa,
            a.density_kg_m3,
            a.speed_of_sound_mps,
            atmosphere::calibrated(mach, a.pressure_pa, a.flow.uses_sections()),
        ])
    }
    pub fn hold(&mut self, on: bool) {
        let m = &mut self.model;
        m.sas.auto_throttle_enabled = on;
        if on {
            m.sas.target_ias_design_knots = m.telemetry.calibrated_airspeed_knots.max(145.);
            m.sas.target_mach_number = m.telemetry.mach_number.max(0.35);
        }
        m.auto_throttle_integrator = 0.;
    }
    pub fn fuel(&mut self, fraction: f32) -> Result<()> {
        if !(0.0..=1.0).contains(&fraction) {
            return Err("invalid fuel preset");
        }
        airframe::set_fuel(&mut self.model, fraction);
        Ok(())
    }
    pub fn temperature(&mut self, delta: f32) -> Result<()> {
        if !(-15.0..=20.0).contains(&delta) {
            return Err("invalid temperature");
        }
        self.model.isa_temp_offset_k = delta;
        self.trim_load = None;
        Ok(())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn spec() -> Launch {
        Launch {
            xyz: [137., 8.6, 9380.],
            heading_deg: 0.,
            speed: 242.,
            ground_y: 0.,
            grounded: false,
            fuel_fraction: 4500. / 8200.,
            temperature_delta: 0.,
        }
    }
    #[test]
    fn still_air_diagnostics_follow_profile_and_do_not_mutate_flight() {
        let mut a = Aircraft::launch(spec()).unwrap();
        a.temperature(15.).unwrap();
        let read = |a: &Aircraft| {
            (
                a.engine_bench(0., 0., 0.65).unwrap(),
                a.wind_tunnel(0., 0.5, 0.09, 0.).unwrap(),
            )
        };
        let legacy = read(&a);
        a.handling(Profile::Sim);
        let dry = read(&a);
        a.environment([5., 0., 0.], 0.).unwrap();
        assert_eq!(read(&a), dry);
        a.environment([5., 0., 0.], 0.9).unwrap();
        let before = a.snapshot().unwrap();
        let wet = read(&a);
        assert!(wet.0[2] < dry.0[2] && wet.0[2] > 0.);
        assert!(wet.1[0] < dry.1[0] && wet.1[0] > 0.);
        assert_eq!(before, a.snapshot().unwrap());
        a.set_aerodynamics(Aerodynamics::Reference160);
        assert_eq!(read(&a), legacy);
    }
    #[test]
    fn handle_isolation() {
        let mut a = Aircraft::launch(spec()).unwrap();
        let mut b = Aircraft::launch(spec()).unwrap();
        let mut reference = Aircraft::launch(spec()).unwrap();
        let initial = b.snapshot().unwrap();
        for _ in 0..120 {
            a.step(Command {
                roll: 0.45,
                ..Default::default()
            })
            .unwrap();
            b.step(Command {
                sas: true,
                smooth_trim: true,
                throttle: 0.38,
                ..Default::default()
            })
            .unwrap();
        }
        assert_eq!(reference.snapshot().unwrap(), initial);
        for _ in 0..120 {
            reference
                .step(Command {
                    sas: true,
                    smooth_trim: true,
                    throttle: 0.38,
                    ..Default::default()
                })
                .unwrap();
        }
        assert_eq!(reference.snapshot().unwrap(), b.snapshot().unwrap());
    }
    #[test]
    fn rejects_nonfinite_before_mutation() {
        let mut a = Aircraft::launch(spec()).unwrap();
        let initial = a.snapshot().unwrap();
        assert!(a
            .step(Command {
                pitch: f32::NAN,
                ..Default::default()
            })
            .is_err());
        assert!(a.apply_motion(&[0.; 76]).is_err());
        assert!(a.fuel(1.2).is_err());
        assert!(a.temperature(f32::INFINITY).is_err());
        assert_eq!(initial, a.snapshot().unwrap());
    }
    #[test]
    fn diagnostics_leave_the_running_session_untouched() {
        let a = Aircraft::launch(spec()).unwrap();
        let before = a.snapshot().unwrap();
        assert_eq!(a.wind_tunnel(0., 0., 0., 0.).unwrap(), [0.; 3]);
        assert!(a.wind_tunnel(2000., 0.6, 0.08, 0.).unwrap()[0] > 0.);
        assert!(a.engine_bench(0., 0., 0.5).unwrap()[2] > 0.);
        assert_eq!(a.sections().count(), 8);
        assert_eq!(a.snapshot().unwrap(), before);
    }
    #[test]
    fn terrain_normal_only_on_close_approach() {
        let g = Ground {
            fallback: 3.,
            sample_normals: true,
            query: Some(|x, _| x),
            height: 12.,
        };
        let down = Vec3::new(0., -0.1, 0.);
        assert_eq!(g.contact(down), (0., Vec3::Y));
        assert!(g.at(11.).contact(down).1.x < -0.70);
        assert_eq!(g.at(11.).contact(Vec3::Y), (0., Vec3::Y));
        assert_eq!(g.contact(Vec3::new(f32::NAN, 0., 0.)), (3., Vec3::Y));
    }
}
