//! One physical pose, one or two independently projected eyes. All distances
//! are metres. Right handed, +Y up and -Z forward. Keep render coordinates local.
use glam::{Mat4, Quat, Vec3};
pub const SEAT: Vec3 = Vec3::new(0., 1.26, -3.51);
/// Physical eye point shared with the selected cockpit and its shader.
pub const fn seat_for(arc49: bool) -> Vec3 {
    let _ = arc49; SEAT
}
#[derive(Debug, Clone, Copy)]
pub struct Eye {
    pub head_from_eye: Mat4,
    pub projection: Mat4,
}
impl Eye {
    pub fn desktop(aspect: f32) -> Self {
        let vfov = 2. * (0.652 * (1.64 / aspect).max(1.)).atan();
        Self {
            head_from_eye: Mat4::IDENTITY,
            projection: Mat4::perspective_infinite_reverse_rh(vfov, aspect, 0.025),
        }
    }
    pub fn compose(self, body: Quat, seat_from_head: Mat4) -> Option<(Vec3, Mat4)> {
        self.compose_for(body, seat_from_head, false)
    }
    pub fn compose_for(self, body: Quat, seat_from_head: Mat4, arc49: bool) -> Option<(Vec3, Mat4)> {
        // Small drift during f64-to-f32 handoff must not snap to a desktop
        // camera mid-flight. Reject non-rigid poses before taking an inverse.
        let rigid = |m: Mat4| {
            let basis = glam::Mat3::from_mat4(m);
            m.is_finite()
                && m.transpose().w_axis.abs_diff_eq(glam::Vec4::W, 0.0001)
                && basis.determinant() > 0.
                && (basis.transpose() * basis).abs_diff_eq(glam::Mat3::IDENTITY, 0.005)
        };
        if !body.is_finite()
            || (body.length_squared() - 1.).abs() > 0.005
            || !self.projection.is_finite()
            || !rigid(seat_from_head)
            || !rigid(self.head_from_eye)
            || self.projection.determinant().abs() < 1e-10
        {
            return None;
        }
        let eye = Mat4::from_quat(body.normalize())
            * Mat4::from_translation(seat_for(arc49))
            * seat_from_head
            * self.head_from_eye;
        if !eye.is_finite() || eye.determinant().abs() < 1e-6 {
            return None;
        }
        let vp = self.projection * eye.inverse();
        vp.is_finite().then_some((eye.w_axis.truncate(), vp))
    }
}
#[repr(C)]
pub struct EyeInput {
    pub attitude: [f32; 4],
    pub seat_from_head: [f32; 16],
    pub head_from_eye: [f32; 16],
    pub projection: [f32; 16],
}
#[repr(C)]
pub struct EyeOutput {
    pub view_projection: [f32; 16],
    pub origin: [f32; 3],
    pub valid: u32,
}
/// No pointers, no tracked data retained. The host supplies its predicted
/// head transform relative to the user's seated, recentered pose.
#[no_mangle]
pub extern "C" fn arc_eye(input: EyeInput) -> EyeOutput {
    let eye = Eye {
        head_from_eye: Mat4::from_cols_array(&input.head_from_eye),
        projection: Mat4::from_cols_array(&input.projection),
    };
    match eye.compose(
        Quat::from_array(input.attitude),
        Mat4::from_cols_array(&input.seat_from_head),
    ) {
        Some((origin, v)) => EyeOutput {
            view_projection: v.to_cols_array(),
            origin: origin.to_array(),
            valid: 1,
        },
        None => EyeOutput {
            view_projection: [0.; 16],
            origin: [0.; 3],
            valid: 0,
        },
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn stable_eye_spacing_and_stereo_parallax() {
        for i in 0..720 {
            let q = Quat::from_rotation_x((i as f32).to_radians()) * Quat::from_rotation_z(0.28);
            let pose = Mat4::from_rotation_y(0.12);
            let make = |x| {
                Eye {
                    head_from_eye: Mat4::from_translation(Vec3::X * x),
                    ..Eye::desktop(1.4)
                }
                .compose(q, pose)
                .unwrap()
            };
            let (l, a) = make(-0.032);
            let (r, b) = make(0.032);
            assert!((l.distance(r) - 0.064).abs() < 2e-6);
            let disparity = |z| {
                let p = q * (SEAT + Vec3::NEG_Z * z);
                (a.project_point3(p) - b.project_point3(p)).abs()
            };
            assert!(disparity(1.).x > 100. * disparity(1000.).x && disparity(1.).y < 1e-4);
        }
    }
    #[test]
    fn tracked_lean_rotates_with_vehicle_and_survives_roundoff() {
        let e = Eye::desktop(1.5);
        let q = Quat::from_rotation_z(1.0);
        let lean = Vec3::new(0.11, 0.02, -0.105);
        let near = e
            .compose(q * 1.0005, Mat4::from_translation(lean))
            .unwrap()
            .0;
        assert!(near.abs_diff_eq(q * (SEAT + lean), 1e-5));
        assert!(e.compose(q * 0.2, Mat4::IDENTITY).is_none());
        for scale in [-1., 1.2, f32::NAN] {
            assert!(e
                .compose(q, Mat4::from_scale(Vec3::new(scale, 1., 1.)))
                .is_none());
        }
    }
    #[test]
    fn projection_and_tracking_input_are_checked() {
        let mut e = Eye::desktop(1.5);
        assert!(e.compose(Quat::IDENTITY, Mat4::ZERO).is_none());
        e.projection.z_axis.x = 0.27;
        let (_, vp) = e.compose(Quat::IDENTITY, Mat4::IDENTITY).unwrap();
        assert!((vp.project_point3(SEAT + Vec3::NEG_Z).x + 0.27).abs() < 1e-5);
    }
}

#[test]
fn selected_cockpit_tracks_head_without_moving_the_other_seat() {
    let eye = Eye::desktop(1.5);
    let head = Mat4::from_translation(Vec3::new(0.1, -0.1, 0.02));
    let body = Quat::from_rotation_y(0.4);
    for alt in [false, true, false] {
        let (p, _) = eye.compose_for(body, head, alt).unwrap();
        assert!(p.abs_diff_eq(body * seat_for(alt) + body * head.w_axis.truncate(), 1e-5));
        assert_eq!(seat_for(alt), SEAT);
    }
}
