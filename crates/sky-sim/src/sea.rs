//! CPU launch conditions for the Web 0.7.4 spray renderer. They are not
//! aerodynamic forces. Positive bank lowers the right wing.
use crate::assist::{rotate, smooth, Quat, Vec3};

pub fn flow(y: f64, [vx, vy, vz]: Vec3, [x, q, z, w]: Quat, bed: f64) -> [f64; 5] {
    let speed = vx.hypot(vz);
    if !(0.0..20.0).contains(&y) || speed <= 0. || bed >= 0. {
        return [0., 0., 0., 0., 1.];
    }
    let h = 1. - y / 20.;
    let strength =
        h * (0.62 + 0.38 * h) * (1. - (-(speed / 179.).powf(1.6)).exp()) * smooth(0., 2.1, -bed);
    let span_x = 1. - 2. * (q * q + z * z);
    let span_z = 2. * (x * z - w * q);
    let span_y = 2. * (x * q + w * z);
    let forward_y = 2. * (x * w - q * z);
    let (rx, rz) = (-vz / speed, vx / speed);
    let bank = span_y * (3. * (span_x * rx + span_z * rz)).tanh();
    let slip = rx * (-2. * (x * z + w * q)) + rz * (2. * (x * x + q * q) - 1.);
    let sink = (-vy / 24.).tanh();
    let gain = strength * (1. + 0.19 * sink + 0.21 * forward_y);
    let diff = (7.8 * bank / (4.6 + 0.26 * y)).tanh() * 0.92;
    [
        strength,
        (gain * (1. + diff)).min(1.),
        (gain * (1. - diff)).min(1.),
        slip,
        (1. + 0.38 * forward_y + 0.36 * sink - 0.16 * span_y * span_y).max(0.42),
    ]
}
const PROBES: [Vec3; 8] = [
    [0., -0.74, 0.],
    [0., -0.12, -10.1],
    [0., -0.39, 6.9],
    [-7.86, -0.2, 1.84],
    [7.86, -0.2, 1.84],
    [0., 1.77, -3.4],
    [-3.15, 3.28, 5.8],
    [3.15, 3.28, 5.8],
];
pub fn contact([x, y, z]: Vec3, agl: f64, q: Quat) -> Option<bool> {
    if agl >= 12. {
        return None;
    }
    for p in PROBES {
        let [dx, dy, dz] = rotate(q, p);
        let floor = sky_world::relief::floor(x + dx, z + dz);
        if y + dy <= floor {
            return Some(floor <= sky_world::water(x + dx, z + dz) + 0.001);
        }
    }
    None
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn spray_has_correct_side_cutoff_and_contact() {
        let q = [0., 0., (-0.275_f64).sin(), 0.275_f64.cos()];
        let v = [0., 0., -240.];
        let a = flow(7., v, q, -12.);
        assert!(a[2] > 2. * a[1]);
        assert!(flow(5., v, q, -12.)[0] > a[0]);
        assert_eq!(flow(20., v, q, -12.)[0], 0.);
        assert_eq!(flow(1., v, q, 0.)[0], 0.);
        assert_eq!(contact([137., 3., 9380.], 3., q), Some(true));
        assert_eq!(contact([137., 7., 9380.], 7., q), None);
    }
}
