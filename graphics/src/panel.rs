//! The camera and the hit ray share the projection and seat transform.
#[cfg(feature = "dev")]
use crate::{gpu::Settings, session::Session};
#[cfg(feature = "dev")]
use glam::Mat4;
use glam::Vec3;
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Panel {
    pub range: u8,
    pub data: bool,
    pub tanks: bool,
    pub dim: bool,
}
impl Panel {
    pub fn select(&mut self, id: u8) {
        match id {
            0 => self.range = (self.range + 1) % 3,
            1 => self.data = !self.data,
            2 => self.tanks = !self.tanks,
            3 => self.dim = !self.dim,
            _ => (),
        }
    }
    pub fn pack(self) -> [f32; 4] {
        [
            [7.3, 3.0, 15.0][self.range as usize],
            self.data as u8 as f32,
            self.tanks as u8 as f32,
            if self.dim { 0.39 } else { 1. },
        ]
    }
}
#[cfg(feature = "dev")]
impl Settings {
    pub fn head(self) -> Mat4 {
        Mat4::from_rotation_y(-self.orbit) * Mat4::from_rotation_x(self.look - 0.081)
    }
    /// Interactive exterior views: 0 original framing, 1 free chase.
    /// Other indices are reserved for survey points and offline captures.
    pub fn toggle_exterior(&mut self) {
        self.camera = if self.camera == 1 { 0 } else { 1 };
        self.center();
    }
    pub fn pan_vehicle(&mut self, quad: bool, dx: f32, dy: f32) {
        if quad && self.camera == 0 {
            self.look = (self.look + dy).clamp(-1.39, 0.67);
            self.orbit = (self.orbit + dx).clamp(-1.57, 1.57);
        } else {
            self.pan_view(dx, dy);
        }
    }
    pub fn pan_view(&mut self, dx: f32, dy: f32) {
        match self.camera {
            1 => {
                self.orbit = (self.orbit - dx) % std::f32::consts::TAU;
                self.look = (self.look + dy).clamp(-1.515, 1.115);
            }
            7 => {
                self.orbit = (self.orbit + dx).clamp(-1.61, 1.61);
                self.look = (self.look + dy).clamp(-1.07, 0.93);
            }
            _ => (),
        }
    }
    pub fn center(&mut self) {
        self.orbit = 0.;
        self.look = 0.;
    }
    pub fn tap(&mut self, session: &mut Session, x: f32, y: f32, aspect: f32) -> bool {
        if self.camera != 7
            || self.tracked.is_some()
            || !(0. ..=1.).contains(&x)
            || !(0. ..=1.).contains(&y)
        {
            return false;
        }
        let proj = sky_view::Eye::desktop(aspect).projection;
        let v = self.head().transform_vector3(Vec3::new(
            (x * 2. - 1.) / proj.x_axis.x,
            (1. - y * 2.) / proj.y_axis.y,
            -1.,
        ));
        match cockpit_hit(Vec3::ZERO, v) {
            // Like the gear key: a recording at rest or at its last frame can
            // be taken over, a crashed one cannot.
            Some(4) if !session.crashed() => session.toggle_gear(),
            Some(id @ 0..=3) => self.panel.select(id),
            _ => return false,
        }
        true
    }
}
/// Ray in seat space, metres. Both tracked pinches and desktop pointer
/// events intersect the actual panel and the nearer gear knob.
pub(crate) fn cockpit_hit(origin: Vec3, ray: Vec3) -> Option<u8> {
    if !origin.is_finite() || !ray.is_finite() || ray.z >= -0.02 {
        return None;
    }
    let at = |z| origin + ray * ((z - origin.z) / ray.z);
    let lever = at(-0.49);
    if origin.z > -0.49 && lever.x.abs() < 0.053 && (lever.y + 0.409).abs() < 0.037 {
        return Some(4);
    }
    if origin.z <= -0.6125 {
        return None;
    }
    let pos = at(-0.6125);
    for i in 0..3 {
        if (pos.x - (i as f32 - 1.) * 0.338).abs() < 0.159 && (pos.y + 0.297).abs() < 0.167 {
            return Some(i);
        }
    }
    if ((pos.y + 0.093).abs() < 0.028 && pos.x.abs() < 0.25)
        || (pos.x.abs() < 0.09 && (-0.86..=-0.66).contains(&pos.y))
    {
        return Some(3);
    }
    None
}

#[cfg(any(test, target_os = "visionos"))]
#[no_mangle]
pub extern "C" fn arcvr_action(ox: f32, oy: f32, oz: f32, dx: f32, dy: f32, dz: f32) -> u32 {
    match cockpit_hit(Vec3::new(ox, oy, oz), Vec3::new(dx, dy, dz)) {
        Some(0) => 4096,
        Some(1) => 8192,
        Some(2) => 16384,
        Some(3) => 128,
        Some(4) => 4,
        _ => 2, // Pause in empty space.
    }
}
#[cfg(all(test, feature = "dev"))]
mod tests {
    use super::*;
    #[test]
    fn horizontal_drag_reverses_only_in_free_chase() {
        for (camera, expected) in [(1, -0.4), (7, 0.4), (0, 0.)] {
            let mut view = Settings {
                camera,
                ..Default::default()
            };
            view.center();
            view.pan_view(0.4, 0.2);
            assert_eq!(view.orbit, expected);
            assert_eq!(view.look, if camera == 0 { 0. } else { 0.2 });
            view.pan_view(-0.4, -0.2);
            assert_eq!((view.orbit, view.look), (0., 0.));
        }
    }
    #[test]
    fn leaning_pilot_routes_input_to_the_same_controls() {
        for p in [
            Vec3::ZERO,
            Vec3::new(0.138, 0.078, -0.105),
            Vec3::new(-0.15, -0.11, -0.21),
        ] {
            let action = |target: Vec3| {
                let dir = (target - p).normalize();
                arcvr_action(p.x, p.y, p.z, dir.x, dir.y, dir.z)
            };
            for (i, expected) in [4096, 8192, 16384].into_iter().enumerate() {
                assert_eq!(
                    action(Vec3::new((i as f32 - 1.) * 0.338, -0.297, -0.6125)),
                    expected
                );
            }
            assert_eq!(action(Vec3::new(0., -0.409, -0.49)), 4);
            assert_eq!(action(Vec3::new(0., -0.093, -0.6125)), 128);
            assert_eq!(action(p + Vec3::Z), 2);
        }
    }
    /// Tap the drawn gear knob, wherever the pilot is looking.
    fn tap_gear(s: &mut Settings, session: &mut Session) -> bool {
        let p = sky_view::Eye::desktop(1.72).projection
            * s.head().inverse()
            * Vec3::new(0., -0.409, -0.521).extend(1.);
        let (x, y) = (0.5 + 0.5 * p.x / p.w, 0.5 - 0.5 * p.y / p.w);
        s.tap(session, x, y, 1.72)
    }
    #[test]
    fn gear_knob_resumes_an_ended_recording_unless_it_crashed() {
        use sky_sim::{End, Profile};
        for (demo, mode, tick, end) in [
            (2, Profile::Arcade, 3500, End::Landed),
            (0, Profile::Legacy, 3600, End::Flying), // last recorded frame
            (6, Profile::Legacy, 1157, End::Water),
        ] {
            let mut session = Session::with_profile(demo, false, mode);
            session.seek(tick);
            assert!(session.finished() && session.cur().end == end);
            let before = session.cur().state;
            let mut s = Settings {
                camera: 7,
                look: -0.37,
                ..Default::default()
            };
            let accepted = end != End::Water;
            assert_eq!(tap_gear(&mut s, &mut session), accepted, "{end:?}");
            assert_eq!(session.live, accepted, "{end:?}");
            assert_eq!(session.events.len(), usize::from(accepted), "{end:?}");
            assert_eq!(session.cur().state, before);
            if accepted {
                session.tick(Default::default());
                // Lowers in the air. A parked aircraft keeps its gear down.
                assert!(session.cur().extra[12] > 0.5, "{end:?}");
                assert!(!session.finished(), "{end:?}");
            } else {
                assert!(session.finished() && session.profile() == mode);
            }
        }
    }
    #[test]
    fn gear_hit_takes_control_once_even_with_tilt() {
        let mut session = Session::new(0, false);
        let mut s = Settings {
            camera: 7,
            look: -0.37,
            orbit: 0.14,
            ..Default::default()
        };
        assert!(tap_gear(&mut s, &mut session));
        assert!(session.live);
        session.tick(Default::default());
        assert!(session.cur().extra[12] > 0.5);
        assert!(session.events.is_empty());
    }
    #[test]
    fn hit_testing_tracks_seat_and_window() {
        let mut session = Session::new(0, false);
        for aspect in [1.3, 1.78, 2.18] {
            for id in 0..3 {
                let mut s = Settings {
                    camera: 7,
                    orbit: (id as f32 - 1.) * 0.49,
                    look: -0.28,
                    ..Default::default()
                };
                let p = sky_view::Eye::desktop(aspect).projection
                    * s.head().inverse()
                    * Vec3::new((id as f32 - 1.) * 0.338, -0.297, -0.6125).extend(1.);
                assert!(s.tap(
                    &mut session,
                    0.5 + 0.5 * p.x / p.w,
                    0.5 - 0.5 * p.y / p.w,
                    aspect
                ));
                assert_eq!(
                    [s.panel.range == 1, s.panel.data, s.panel.tanks]
                        .iter()
                        .position(|x| *x),
                    Some(id)
                );
                assert!(!s.tap(&mut session, 0., 0., aspect));
            }
        }
    }
}
