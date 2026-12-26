//! Centered, square-pixel, infinite reverse-Z projections used by Dev Arc07.
//! Both lens axes and the near distance are homogeneous ratios. Non-centered
//! or skewed cameras must keep the original city, including on resize.
use super::{Mat4, Vec3};
const TOL: f32 = 2.0e-4;
pub(super) fn normalize(vp: Mat4, dim: Option<[u32; 2]>) -> Option<Mat4> {
    let w = vp.row(3).truncate().length();
    if !vp.is_finite() || !w.is_finite() || w < 1e-5 {
        return None;
    }
    let m = vp * (1. / w);
    let [x, y, z, d] = [0, 1, 2, 3].map(|i| m.row(i).truncate());
    let (fx, fy) = (x.length(), y.length());
    if !m.is_finite()
        || !fx.is_finite()
        || !fy.is_finite()
        || fx <= 1e-5
        || fy <= 1e-5
        || z.length_squared() > 1e-12
        || m.row(2).w <= 0.
    {
        return None;
    }
    let (u, v) = (x / fx, y / fy);
    if u.dot(v).abs() > TOL
        || u.dot(d).abs() > TOL
        || v.dot(d).abs() > TOL
        || (u.cross(v).dot(d) + 1.).abs() > TOL
    {
        return None;
    }
    if let Some([width, height]) = dim {
        let (a, b) = (width as f32 * fx, height as f32 * fy);
        if width == 0
            || height == 0
            || !a.is_finite()
            || !b.is_finite()
            || (a - b).abs() > TOL * a.max(b)
        {
            return None;
        }
    }
    Some(m)
}
#[cfg(test)]
mod tests {
    use super::super::Config;
    use super::*;
    use glam::Vec4;
    #[test]
    fn b261_reject_skew_and_accept_homogeneous_camera() {
        let eye = Vec3::new(3., 2., -10.);
        let f = Vec3::new(0.3, 0.6, 0.8).normalize();
        for [w, h] in [[1920u32, 1080u32], [1440, 960], [720, 1280]] {
            for near in [0.55, 0.025] {
                let vp = Mat4::perspective_infinite_reverse_rh(1.07, w as f32 / h as f32, near)
                    * Mat4::look_to_rh(eye, f, Vec3::Y);
                for s in [0.125, 1., 2., 123.] {
                    let c = Config::parse("g2")
                        .unwrap()
                        .cut(vp * s, h, [Vec4::X; 4], Vec3::ZERO, eye, 5.)
                        .unwrap();
                    assert!((c.origin[3] - near).abs() < 1e-5);
                    assert!((c.eye[3] - 0.25 * h as f32 / (1.07f32 * 0.5).tan()).abs() < 1e-3);
                    assert!(normalize(vp * s, Some([w, h])).is_some());
                }
                assert!(normalize(vp, Some([h, w])).is_none());
                for mut rows in [vp.transpose(); 1] {
                    rows.x_axis += rows.w_axis * 0.1;
                    assert!(normalize(rows.transpose(), None).is_none());
                    rows = vp.transpose();
                    rows.w_axis = Vec4::ZERO;
                    assert!(normalize(rows.transpose(), None).is_none());
                    rows = vp.transpose();
                    rows.y_axis = rows.x_axis;
                    assert!(normalize(rows.transpose(), None).is_none());
                }
                assert!(normalize(vp * -1., None).is_none());
                assert!(normalize(vp * f32::NAN, None).is_none());
            }
        }
    }
}
