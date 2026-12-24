use crate::{
    math::{Quat, Vec3},
    types::Body,
    G,
};

impl Body {
    pub fn new(
        mass: f32,
        inertia: Vec3,
        position_world: Vec3,
        velocity_world: Vec3,
        orientation: Quat,
    ) -> Self {
        let mut body = Self {
            position_world,
            velocity_world,
            orientation: orientation.normalize(),
            ..Self::default()
        };
        body.set_mass(mass, inertia);
        body
    }
    pub fn set_mass(&mut self, mass: f32, inertia: Vec3) {
        fn valid(x: f32) -> f32 {
            if x.is_finite() && x > 1. {
                x
            } else {
                1.
            }
        }
        self.mass_kg = valid(mass);
        let [x, y, z] = inertia.to_array().map(valid);
        self.inertia_body = Vec3::new(x, y, z);
        self.inv_inertia_body = Vec3::new(1. / x, 1. / y, 1. / z);
    }
    pub fn clear_forces(&mut self) {
        self.accumulated_force_world = Vec3::ZERO;
        self.accumulated_torque_body = Vec3::ZERO;
        self.last_non_grav_force_body = Vec3::ZERO;
    }
    #[allow(dead_code)] // Optional world-space force entry from the original body API.
    pub fn add_force_world(&mut self, force: Vec3) {
        self.accumulated_force_world += force;
        self.last_non_grav_force_body += self.orientation.conjugate().act(force);
    }
    pub fn add_force_body(&mut self, force: Vec3) {
        self.accumulated_force_world += self.orientation.act(force);
        self.last_non_grav_force_body += force;
    }
    pub fn add_torque_body(&mut self, torque: Vec3) {
        self.accumulated_torque_body += torque;
    }
    pub fn add_force_at(&mut self, force: Vec3, point: Vec3) {
        self.add_force_body(force);
        self.add_torque_body((point - self.center_of_mass_body).cross(force));
    }
    pub fn air_velocity(&self, point: Vec3, wind: Vec3) -> Vec3 {
        self.orientation.conjugate().act(self.velocity_world - wind)
            + self
                .angular_velocity_body
                .cross(point - self.center_of_mass_body)
    }
    pub fn integrate_euler(&mut self, dt: f32, gravity: bool) {
        if !dt.is_finite() || dt <= 0. {
            return;
        }
        let mut accel = self.accumulated_force_world / self.mass_kg;
        if gravity {
            accel.y -= G;
        }
        self.velocity_world += accel * dt;
        self.position_world += self.velocity_world * dt;
        let w = self.angular_velocity_body;
        let gyro = w.cross(self.inertia_body * w);
        let alpha = (self.accumulated_torque_body - gyro) * self.inv_inertia_body;
        let w = w + alpha * dt;
        self.angular_velocity_body = w;
        let dq = self.orientation * Quat::new(w.x, w.y, w.z, 0.);
        self.orientation = (self.orientation + (0.5 * dt) * dq).normalize();
    }
}
