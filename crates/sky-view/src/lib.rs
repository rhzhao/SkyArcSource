//! One physical pose, one or two independently projected eyes. All distances
//! are metres. Right handed, +Y up and -Z forward. Keep render coordinates local.
use glam::{Mat4, Quat, Vec3};
pub const SEAT: Vec3 = Vec3::new(0., 1.26, -3.51);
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
        if !body.is_normalized()
            || !self.projection.is_finite()
            || !seat_from_head.is_finite()
            || !self.head_from_eye.is_finite()
            || self.projection.determinant().abs() < 1e-10
        {
            return None;
        }
        let eye = Mat4::from_quat(body)
            * Mat4::from_translation(SEAT)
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
    fn projection_and_tracking_input_are_checked() {
        let mut e = Eye::desktop(1.5);
        assert!(e.compose(Quat::IDENTITY, Mat4::ZERO).is_none());
        e.projection.z_axis.x = 0.27;
        let (_, vp) = e.compose(Quat::IDENTITY, Mat4::IDENTITY).unwrap();
        assert!((vp.project_point3(SEAT + Vec3::NEG_Z).x + 0.27).abs() < 1e-5);
    }
}
