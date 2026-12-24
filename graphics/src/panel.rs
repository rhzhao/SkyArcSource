//! The camera and the hit ray share the projection and seat transform.
use crate::{gpu::Settings, session::Session};
use glam::{Mat4, Vec3};
#[derive(Clone, Copy, Default)]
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
impl Settings {
    pub fn head(self) -> Mat4 {
        Mat4::from_rotation_y(-self.orbit) * Mat4::from_rotation_x(self.look - 0.081)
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
        if v.z >= -0.02 {
            return false;
        }
        let pos = v * (-0.6125 / v.z);
        for i in 0..3 {
            if (pos.x - (i as f32 - 1.) * 0.338).abs() < 0.159 && (pos.y + 0.297).abs() < 0.167 {
                self.panel.select(i);
                return true;
            }
        }
        if (pos.y + 0.093).abs() < 0.028 && pos.x.abs() < 0.25 {
            self.panel.select(3);
            return true;
        }
        // The pedestal sits in front of the MFD plane. Require a positive
        // hit inside the projected gate before a tap can leave replay.
        if pos.x.abs() < 0.063 && (-0.601..=-0.466).contains(&pos.y) && !session.finished() {
            session.toggle_gear();
            return true;
        }
        if pos.x.abs() < 0.090 && (-0.86..=-0.66).contains(&pos.y) {
            self.panel.select(3);
            return true;
        }
        false
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn gear_hit_takes_control_once_even_with_tilt() {
        let mut session = Session::new(0, false);
        let mut s = Settings {
            camera: 7,
            look: -0.37,
            orbit: 0.14,
            ..Default::default()
        };
        let p = sky_view::Eye::desktop(1.72).projection
            * s.head().inverse()
            * Vec3::new(0., -0.409, -0.521).extend(1.);
        assert!(s.tap(
            &mut session,
            0.5 + 0.5 * p.x / p.w,
            0.5 - 0.5 * p.y / p.w,
            1.72
        ));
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
