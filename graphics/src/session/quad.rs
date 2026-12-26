// Stabilised camera quad. Commands are velocities in the level heading frame,
// so a turn does not rotate existing momentum and releasing both sticks brakes.
use super::*;
use glam::DVec3;

const DT: f32 = 1. / 120.;
const GEAR_HEIGHT: f32 = 0.87;
fn floor(p: DVec3) -> f32 {
    sky_world::relief::floor(p.x, p.z) as f32
}

pub(super) struct Quad {
    position: DVec3,
    velocity: Vec3,
    yaw: f32,
    yaw_rate: f32,
    tilt: glam::Vec2,
}
impl Quad {
    fn new(demo: usize) -> Self {
        // North is -Z. Keep spawn heights relative to the local land or water.
        let (x, z, height, bearing): (f64, f64, f64, f32) = match demo {
            0 => (-276., -2420., 55., 25.),
            1 => (1160., 7530., 3., 0.),
            15 => (1160., 7610., GEAR_HEIGHT as f64, 0.),
            14 => (3550., 21860., 68., 21.),
            16 => (2530., 6940., 125., 0.),
            17 => (1090., 7500., 100., 42.),
            18 => (-8550., 4850., 125., 90.),
            4 => (1580., 6920., 100., -30.),
            10 => (1420., 2360., 1590., 0.),
            _ => (2270., -2930., 72., 17.),
        };
        Self {
            position: DVec3::new(x, sky_world::relief::floor(x, z) + height, z),
            velocity: Vec3::ZERO,
            yaw: -bearing.to_radians(),
            yaw_rate: 0.,
            tilt: glam::Vec2::ZERO,
        }
    }
    pub(super) fn step(&mut self, input: PilotInput, tick: u32) -> (Frame, Quat) {
        let [pitch, roll, yaw] = input.axes.map(|a| a.clamp(-1., 1.) as f32);
        self.yaw_rate += (-yaw * 1.65 - self.yaw_rate) * 0.065;
        self.yaw = (self.yaw + self.yaw_rate * DT) % std::f32::consts::TAU;
        let heading = Quat::from_rotation_y(self.yaw);
        let grounded = self.position.y - floor(self.position) as f64 <= GEAR_HEIGHT as f64 + 0.001;
        let travel = if grounded {
            Vec3::ZERO
        } else {
            Vec3::new(roll, 0., pitch).clamp_length_max(1.)
        };
        let goal = heading * travel * 32.;
        let delta = (goal - self.velocity).with_y(0.);
        let thrust = (delta * 2.8).clamp_length_max(15.);
        self.velocity += thrust * DT;
        let climb = input.throttle_rate.clamp(-1., 1.) as f32 * 10.;
        self.velocity.y += (climb - self.velocity.y).clamp(-13. * DT, 13. * DT);
        if self.velocity.length_squared() < 1e-6 {
            self.velocity = Vec3::ZERO;
        }
        self.position += self.velocity.as_dvec3() * DT as f64;
        let edge = sky_world::HALF_EXTENT - 16.;
        for axis in [0, 2] {
            if self.position[axis].abs() > edge {
                self.position[axis] = self.position[axis].clamp(-edge, edge);
                self.velocity[axis] = 0.;
            }
        }
        let ground = floor(self.position);
        let height = (self.position.y - ground as f64) as f32;
        if height < GEAR_HEIGHT {
            self.position.y = ground as f64 + GEAR_HEIGHT as f64;
            self.velocity = Vec3::Y * self.velocity.y.max(0.);
            self.tilt = glam::Vec2::ZERO;
        }
        if self.position.y > 6500. {
            self.position.y = 6500.;
            self.velocity.y = self.velocity.y.min(0.);
        }
        let agl = (self.position.y - ground as f64) as f32;
        let accel = heading.conjugate() * thrust;
        let target = glam::Vec2::new(accel.z, -accel.x) * 0.024
            + glam::Vec2::new(travel.z, -travel.x) * 0.13;
        self.tilt += (target * ((agl - GEAR_HEIGHT) * 0.8).clamp(0., 1.) - self.tilt) * 0.051;
        let body =
            heading * Quat::from_rotation_x(self.tilt.x) * Quat::from_rotation_z(self.tilt.y);
        let mut frame = Frame {
            tick,
            side_g: 0.,
            state: std::array::from_fn(|_| 0.),
            extra: [0.; 20],
            end: End::Flying,
        };
        frame.state[..3].copy_from_slice(&self.position.as_vec3().to_array());
        frame.state[3..6].copy_from_slice(&self.velocity.to_array());
        frame.state[9..13].copy_from_slice(&body.to_array());
        frame.extra[6] = self.velocity.with_y(0.).length() as f64;
        frame.extra[7] = agl as f64;
        frame.extra[8] = self.tilt.y as f64;
        frame.extra[10] = -self.yaw as f64;
        (frame, heading)
    }
}
impl Session {
    pub fn quadcopter(demo: usize) -> Self {
        Self::create(demo, true, Profile::Arcade, Some(Quad::new(demo)), false)
    }
    pub fn is_quad(&self) -> bool {
        self.quad.is_some()
    }
}

impl Sample {
    pub(super) fn quad_camera(
        &self,
        view: u8,
        orbit: f32,
        elevation: f32,
        aspect: f32,
    ) -> (Vec3, Mat4) {
        let basis = self.track * Quat::from_rotation_y(orbit);
        let (mut eye, dir, fov) = if view == 0 {
            let tilt = (elevation - 0.17).clamp(-1.56, 0.50);
            (
                self.q * Vec3::new(0., -0.40, -1.43),
                basis * Quat::from_rotation_x(tilt) * Vec3::NEG_Z,
                61_f32,
            )
        } else {
            let angle = (0.34 + elevation).clamp(-1.18, 1.43);
            let offset = basis * Vec3::new(0., angle.sin(), angle.cos()) * 9.1;
            (offset, -offset, 43_f32)
        };
        eye.y = eye
            .y
            .max(floor((self.p + eye).as_dvec3()) + 0.24 - self.p.y);
        let dir = if view == 0 { dir } else { -eye };
        let vfov = 2. * ((fov.to_radians() * 0.5).tan() * (1.42 / aspect).max(1.)).atan();
        (
            eye,
            Mat4::perspective_infinite_reverse_rh(vfov, aspect, 0.15)
                * Mat4::look_to_rh(eye, dir.normalize(), Vec3::Y),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn independent_sticks_and_braking() {
        let mut s = Session::quadcopter(1);
        let p = point(s.cur());
        for _ in 0..120 {
            s.tick(Default::default());
        }
        assert_eq!(point(s.cur()), p);
        for _ in 0..120 {
            s.tick(PilotInput {
                axes: [-1., 0.5, 0.],
                throttle_rate: 1.,
                ..Default::default()
            });
        }
        let d = point(s.cur()) - p;
        assert!(d.z < -5. && d.x > 2. && d.y > 5.);
        for _ in 0..500 {
            s.tick(Default::default());
        }
        assert_eq!(velocity(s.cur()), Vec3::ZERO);
        assert!((attitude(s.cur()) * Vec3::Y - Vec3::Y).length() < 0.001);
        for _ in 0..120 {
            s.tick(PilotInput {
                axes: [0., 0., 1.],
                ..Default::default()
            });
        }
        assert!((attitude(s.cur()) * Vec3::NEG_Z).x > 0.98);
        for _ in 0..500 {
            s.tick(PilotInput {
                throttle_rate: -1.,
                ..Default::default()
            });
        }
        assert!((s.cur().extra[7] - GEAR_HEIGHT as f64).abs() < 0.001);
        assert_eq!(velocity(s.cur()).y, 0.);
        let landed = point(s.cur());
        for _ in 0..60 {
            s.tick(PilotInput {
                axes: [-1., 1., 0.],
                ..Default::default()
            });
        }
        assert_eq!(landed, point(s.cur()));
        for _ in 0..60 {
            s.tick(PilotInput {
                throttle_rate: 1.,
                ..Default::default()
            });
        }
        assert!(point(s.cur()).y > landed.y + 1.);
    }
    #[test]
    fn cold_start_is_stationary_on_the_runway_until_lift() {
        let mut s = Session::quadcopter(15);
        let p = point(s.cur());
        assert_eq!((p.x, p.z), (1160., 7610.));
        assert!((s.cur().extra[7] - GEAR_HEIGHT as f64).abs() < 0.001);
        for _ in 0..60 {
            s.tick(Default::default());
        }
        assert_eq!(point(s.cur()), p);
        for _ in 0..60 {
            s.tick(PilotInput {
                throttle_rate: 1.,
                ..Default::default()
            });
        }
        assert!(point(s.cur()).y > p.y + 1.);
    }
    #[test]
    fn all_sites_hover_and_pause() {
        for demo in [0, 1, 4, 10, 13, 14, 16, 17, 18] {
            let mut s = Session::quadcopter(demo);
            let p = point(s.cur());
            assert!(s.cur().extra[7] > 2.);
            for view in [0, 1] {
                assert!(s.sample().camera_at(view, 0., -1.5, 1.42).1.is_finite());
            }
            s.paused = true;
            s.update(
                Duration::from_millis(120),
                PilotInput {
                    throttle_rate: 1.,
                    ..Default::default()
                },
            );
            assert_eq!(p, point(s.cur()));
        }
    }
}
