use glam::{Mat4, Vec2, Vec3};
pub(super) struct Camera {
    pub eye: Vec3,
    yaw: f32,
    pitch: f32,
    lens: f32,
}
impl Default for Camera {
    fn default() -> Self {
        Self {
            eye: Vec3::new(1470., 1670., -720.),
            yaw: 0.,
            pitch: -36.,
            lens: 1.,
        }
    }
}
fn ground(p: Vec3) -> f32 {
    sky_world::relief::floor(p.x as f64, p.z as f64) as f32
}
impl Camera {
    pub fn record(&self) -> [f32; 6] {
        [
            self.eye.x, self.eye.y, self.eye.z, self.yaw, self.pitch, self.lens,
        ]
    }
    pub fn zoom(&mut self, f: f32) {
        self.lens = (self.lens * f).clamp(0.5, 8.)
    }
    pub fn lift(&mut self, dir: f32) {
        self.eye.y += dir * (self.eye.y - ground(self.eye)).max(40.) * 0.18;
        self.limit()
    }
    fn limit(&mut self) {
        self.eye = self.eye.clamp(
            Vec3::new(-24570., 1., -24570.),
            Vec3::new(24570., 14000., 24570.),
        );
        self.eye.y = self.eye.y.max(ground(self.eye) + 2.)
    }
    fn forward(&self) -> Vec3 {
        let (s, c) = self.yaw.to_radians().sin_cos();
        Vec3::new(s, 0., -c)
    }
    pub fn turn(&mut self, d: Vec2) {
        self.yaw = (self.yaw - d.x * 0.24).rem_euclid(360.);
        self.pitch = (self.pitch + d.y * 0.22).clamp(-89.9, 80.)
    }
    pub fn pan(&mut self, d: Vec2, h: f32) {
        let forward = self.forward();
        let right = forward.cross(Vec3::Y);
        let scale = (self.eye.y - ground(self.eye)).max(4.) * 1.1547 / (self.lens * h);
        self.eye +=
            (forward * d.y / (-self.pitch.to_radians().sin()).max(0.38) - right * d.x) * scale;
        self.limit()
    }
    pub fn vp(&self, size: Vec2) -> Mat4 {
        self.local_vp(size) * Mat4::from_translation(-self.eye)
    }
    pub fn local_vp(&self, size: Vec2) -> Mat4 {
        let (s, c) = self.pitch.to_radians().sin_cos();
        Mat4::perspective_infinite_reverse_rh(
            2. * (0.57735026 / self.lens).atan(),
            size.x / size.y,
            0.15,
        ) * Mat4::look_to_rh(Vec3::ZERO, self.forward() * c + Vec3::Y * s, Vec3::Y)
    }
    pub fn pick(&self, p: Vec2, size: Vec2) -> Option<Vec3> {
        let uv = (2. * p / size - Vec2::ONE) * Vec2::new(1., -1.);
        let ray = (self.vp(size).inverse() * uv.extend(0.).extend(1.))
            .truncate()
            .normalize();
        let mut lo = 0.;
        let mut hi = 1.;
        while hi < 70000. {
            let q = self.eye + ray * hi;
            if q.x.abs() > 24576. || q.z.abs() > 24576. {
                return None;
            }
            if q.y <= ground(q) {
                for _ in 0..15 {
                    let t = (hi + lo) * 0.5;
                    let m = self.eye + ray * t;
                    if m.y <= ground(m) {
                        hi = t
                    } else {
                        lo = t
                    }
                }
                return Some(self.eye + ray * hi);
            }
            lo = hi;
            hi += (hi * 0.018f32).clamp(0.8, 12.);
        }
        None
    }
}
#[test]
fn map_coordinates() {
    let mut c = Camera::default();
    let size = Vec2::new(960., 600.);
    let p = size * 0.5;
    let q = c.pick(p, size).unwrap();
    assert!(c.vp(size).project_point3(q).truncate().length() < 0.001);
    let h = c.eye.y;
    c.zoom(2.);
    c.pan(Vec2::new(60., 50.), size.y);
    assert_eq!(h, c.eye.y);
    let s = c.vp(size).project_point3(q);
    assert!(s.x > 0. && s.y < 0.);
}

// Dev camera 7 is composed at the pilot's eye with the cockpit projection.
// Sample::camera_at only knows about the exterior views.
pub(super) fn flight(
    s: &crate::session::Sample,
    view: u8,
    orbit: Vec2,
    aspect: f32,
) -> (Vec3, Mat4) {
    if view == 7 {
        if let Some(c) = sky_view::Eye::desktop(aspect).compose_for(s.q, head(orbit), s.arc49) {
            return c;
        }
    }
    s.camera_at(view, orbit.x, orbit.y, aspect)
}

/// Seat-space head rotation of camera 7, as `Settings::head` in panel.rs:
/// `orbit.x` turns left/right, `orbit.y` is the look pitch.
pub(super) fn head(orbit: Vec2) -> Mat4 {
    Mat4::from_rotation_y(-orbit.x) * Mat4::from_rotation_x(orbit.y - 0.081)
}

/// Seat-space ray through a point of the flight view, `uv` in 0–1 from the
/// top left. Same projection and head as the cockpit camera above, so a tap
/// lands on the MFD or gear knob that is actually drawn there (158 `deck.tap`
/// → `Settings::tap`).
pub(super) fn cockpit_ray(orbit: Vec2, uv: Vec2, aspect: f32) -> Option<Vec3> {
    if !(0. ..=1.).contains(&uv.x)
        || !(0. ..=1.).contains(&uv.y)
        || !orbit.is_finite()
        || !(aspect.is_finite() && aspect > 0.)
    {
        return None;
    }
    let proj = sky_view::Eye::desktop(aspect).projection;
    Some(head(orbit).transform_vector3(Vec3::new(
        (uv.x * 2. - 1.) / proj.x_axis.x,
        (1. - uv.y * 2.) / proj.y_axis.y,
        -1.,
    )))
}

/// Screen position (0–1, top left) of a seat-space point, for tests.
#[cfg(test)]
pub(super) fn cockpit_uv(orbit: Vec2, target: Vec3, aspect: f32) -> Vec2 {
    let p = sky_view::Eye::desktop(aspect).projection * head(orbit).inverse() * target.extend(1.);
    Vec2::new(0.5 + 0.5 * p.x / p.w, 0.5 - 0.5 * p.y / p.w)
}

#[test]
fn cockpit_ray_hits_the_drawn_screens() {
    use crate::panel::cockpit_hit;
    for aspect in [667. / 375., 720. / 420., 951. / 669., 1.3] {
        for orbit in [Vec2::ZERO, Vec2::new(0.49, -0.28), Vec2::new(-0.49, -0.37)] {
            // Three MFDs, the dimmer strip and the gear knob (panel.rs).
            for (target, id) in [
                (Vec3::new(-0.338, -0.297, -0.6125), 0),
                (Vec3::new(0., -0.297, -0.6125), 1),
                (Vec3::new(0.338, -0.297, -0.6125), 2),
                (Vec3::new(0., -0.093, -0.6125), 3),
                (Vec3::new(0., -0.409, -0.521), 4),
            ] {
                let uv = cockpit_uv(orbit, target, aspect);
                if !(0. ..=1.).contains(&uv.x) || !(0. ..=1.).contains(&uv.y) {
                    continue; // turned away from this screen
                }
                let ray = cockpit_ray(orbit, uv, aspect).unwrap();
                assert_eq!(
                    cockpit_hit(Vec3::ZERO, ray),
                    Some(id),
                    "{aspect} {orbit} {id}"
                );
            }
        }
        // Straight ahead is open sky; off-screen points are rejected.
        let ray = cockpit_ray(Vec2::ZERO, Vec2::new(0.5, 0.2), aspect).unwrap();
        assert_eq!(cockpit_hit(Vec3::ZERO, ray), None);
        assert!(cockpit_ray(Vec2::ZERO, Vec2::new(1.2, 0.5), aspect).is_none());
    }
    // 仪表特写 (orbit 0, look −0.37) faces the centre MFD.
    let uv = cockpit_uv(
        Vec2::new(0., -0.37),
        Vec3::new(0., -0.297, -0.6125),
        667. / 375.,
    );
    assert!(
        (0. ..=1.).contains(&uv.x) && (0. ..=1.).contains(&uv.y),
        "{uv}"
    );
}
