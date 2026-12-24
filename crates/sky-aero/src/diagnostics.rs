//! Repeatable still-air measurements on private copies, without advancing a session.
use crate::{
    airframe, atmosphere,
    math::{Quat, Vec3},
    propulsion, surface, Aircraft, Result,
};

impl Aircraft {
    pub fn payload(&mut self, kg: f32) -> Result<()> {
        if !kg.is_finite() || kg < 0. {
            return Err("invalid payload");
        }
        airframe::set_payload(&mut self.model, kg);
        Ok(())
    }

    fn still_air(&self, alt: f32) -> crate::types::Air {
        let m = &self.model;
        if m.aerodynamics == crate::Aerodynamics::Reference160 {
            return atmosphere::isa(alt, m.isa_temp_offset_k, Vec3::ZERO);
        }
        let mut air = atmosphere::local(m, alt);
        air.wind_velocity_world = Vec3::ZERO;
        air
    }

    /// Lift and drag (N) and pitch moment (N m) in still air.
    /// Reference160 retains the dry convention of the archived diagnostic.
    pub fn wind_tunnel(
        &self,
        alt: f32,
        mach: f32,
        incidence_rad: f32,
        pitch: f32,
    ) -> Result<[f32; 3]> {
        if !alt.is_finite()
            || !(0.0..=8.0).contains(&mach)
            || !incidence_rad.is_finite()
            || !pitch.is_finite()
        {
            return Err("invalid tunnel input");
        }
        let m = &self.model;
        let air = self.still_air(alt);
        let speed = mach * air.speed_of_sound_mps;
        let (sin, cos) = (incidence_rad.sin(), incidence_rad.cos());
        let mut b = m.body;
        b.position_world = Vec3::new(0., alt, 0.);
        b.orientation = Quat::IDENTITY;
        b.angular_velocity_body = Vec3::ZERO;
        b.velocity_world = Vec3::new(0., -speed * sin, -speed * cos);
        let state = surface::FlowState {
            angular_velocity: b.angular_velocity_body,
            center: b.center_of_mass_body,
            air: &air,
            velocity_body: b.velocity_world,
            mach,
            airbrake: 0.,
            brake_gain: 1.,
        };
        let mut total = Vec3::ZERO;
        let mut moment = Vec3::ZERO;
        for mut part in m.surfaces[..m.surface_count].iter().copied() {
            part.current_deflection_rad = part.pitch_mix_rad * pitch.clamp(-1., 1.);
            let force = surface::evaluate(&mut part, &state, 1., 1., false);
            total += force;
            moment += (part.local_position - b.center_of_mass_body).cross(force);
        }
        Ok(if speed >= 0.2 {
            [
                total.dot(Vec3::new(0., cos, -sin)),
                total.dot(Vec3::new(0., sin, cos)),
                moment.x,
            ]
        } else {
            [0., 0., moment.x]
        })
    }
    /// Reference bench. Returns gross force, ram drag, net force (N), and fuel flow (kg/s).
    pub fn engine_bench(&self, alt: f32, mach: f32, throttle: f32) -> Result<[f32; 4]> {
        if !alt.is_finite() || !(0.0..=8.0).contains(&mach) || !(0.0..=1.0).contains(&throttle) {
            return Err("invalid bench input");
        }
        let m = &self.model;
        let air = self.still_air(alt);
        let mut out = [0.; 4];
        for mut engine in m.thrusters[..m.thruster_count].iter().copied() {
            propulsion::update(
                &mut engine,
                throttle,
                0.,
                0.,
                &air,
                mach,
                alt < 5. && mach < 0.05,
                false,
                0.,
            );
            propulsion::force(
                &mut engine,
                &air,
                mach * air.speed_of_sound_mps,
                mach,
                0.,
                0.,
                true,
            );
            out[0] += engine.gross_thrust_n;
            out[1] += engine.ram_drag_n;
            out[2] += engine.current_thrust_n;
            out[3] += engine.fuel_flow_kg_s;
        }
        Ok(out)
    }
}
