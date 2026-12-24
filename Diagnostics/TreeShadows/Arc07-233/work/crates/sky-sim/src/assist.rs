//! SkyArcWeb 0.7.4 response.js and physics.js. Keep double precision until
//! writing the same float32 values the browser writes to the WASM boundary.
use sky_aero::DT;
pub type Quat = [f64; 4];
pub type Vec3 = [f64; 3];

pub fn length([x, y, z]: Vec3) -> f64 {
    (x * x + y * y + z * z).sqrt()
}
pub fn unit([x, y, z, w]: Quat) -> Quat {
    let inv = 1.0 / (x * x + y * y + z * z + w * w).sqrt();
    [x * inv, y * inv, z * inv, w * inv]
}
pub fn rotate([x, y, z, w]: Quat, [u, v, r]: Vec3) -> Vec3 {
    let a = 2.0 * (y * r - z * v);
    let b = 2.0 * (z * u - x * r);
    let c = 2.0 * (x * v - y * u);
    [
        u + w * a + y * c - z * b,
        v + w * b + z * a - x * c,
        r + w * c + x * b - y * a,
    ]
}
pub fn smooth(lo: f64, hi: f64, x: f64) -> f64 {
    let t = ((x - lo) / (hi - lo)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
/// Gamepad response for the two live modes. A continuous speed blend
/// leaves small airport corrections alone and reserves stick travel at speed.
/// These are game design choices, not manufacturer control laws.
pub fn live_stick(prev: &mut [f64; 2], pitch: f64, roll: f64, mach: f64, air: f64) -> (f64, f64) {
    let fast = air * smooth(0.72, 1.32, mach);
    let high = air * smooth(0.65, 0.96, mach);
    let p = pitch * (1. - high * (0.76 - 0.39 * pitch.abs()));
    let r = roll * (1. - 0.18 * high - 0.19 * fast);
    // Smooth sudden changes of input rather than rotating the camera or
    // body after the physics step. On release return control promptly.
    for (state, goal) in prev.iter_mut().zip([p, r]) {
        let time = if goal.abs() < state.abs() || *state * goal < 0. {
            0.03
        } else {
            0.115
        };
        *state += (goal - *state) * crate::DT / (crate::DT + high * time);
    }
    (prev[0], prev[1])
}
pub fn pitch_command(p: f64, speed: f64, density: f64, air: f64, sas: bool) -> (f64, f64) {
    if p == 0. || air == 0. {
        return (p, 0.);
    }
    let eq = (2. * (0.5 * density * speed * speed) / 1.225).sqrt();
    let low = smooth(34., 187., eq);
    let high = smooth(264., 439., eq);
    let sensitivity = (0.19 + 0.81 * low) * (1. - 0.66 * high);
    let trim = if sas && p > 0.02 {
        (0.080 * (1. - low) + 0.004 * high) * (1. - p)
    } else {
        0.
    };
    let command = p + air * ((sensitivity - 1.) * p + trim);
    let outer = smooth(0.60 - 0.34 * high, 1., p.abs());
    let curvature = 1.22 / (1. + (speed / 320.).powi(4)).sqrt();
    let extra = p * outer * (if p > 0. { 0.70 } else { 0.64 }) * smooth(63., 224., eq) * curvature;
    (command, extra)
}
#[derive(Default)]
pub struct Turn {
    pub rate: [f64; 2],
    hold: [f64; 2],
    sign: [i8; 2],
}
fn direction(x: f64) -> i8 {
    (x > 0.) as i8 - (x < 0.) as i8
}
pub struct Correction {
    pub q: Quat,
    pub velocity: Vec3,
    pub extra_g: f64,
    pub side_g: f64,
}
impl Turn {
    /// Apply the same small rotation to attitude and solved velocity. Leave
    /// native angular rates alone, so feedback damping sees the C state only.
    pub fn update(
        &mut self,
        extra: f64,
        yaw: f64,
        air: f64,
        g_limit: f64,
        q: Quat,
        velocity: Vec3,
    ) -> Option<Correction> {
        if air == 0. {
            *self = Self::default();
            return None;
        }
        let pedal = smooth(0.78, 1., yaw.abs());
        let weight = (g_limit / 9.).clamp(0., 1.);
        let has = [extra != 0., pedal != 0.];
        let target = [extra * weight, -pedal * yaw * 0.84 * weight];
        let mut command = [0.; 2];
        for j in 0..2 {
            let sign = direction([extra, yaw][j]);
            if self.sign[j] != sign || !has[j] {
                self.hold[j] = 0.;
            }
            self.sign[j] = sign;
            if has[j] {
                self.hold[j] = (self.hold[j] + DT).min(2.);
            }
            command[j] = target[j] * smooth(0.18, 1.52, self.hold[j]);
        }
        let magnitude = command[0].hypot(command[1]).max(1.);
        let response = 1. - (-DT * 8.).exp();
        for j in 0..2 {
            self.rate[j] += (command[j] / magnitude - self.rate[j]) * response;
            if (if j == 0 { command[j] == 0. } else { !has[j] }) && self.rate[j].abs() < 0.0001 {
                self.rate[j] = 0.;
            }
        }
        let [rx, ry] = self.rate;
        let t = (rx * rx + ry * ry).sqrt();
        if t == 0. {
            return None;
        }
        let half = 0.5 * DT * air * t;
        let k = half.sin() / t;
        let (a, b, c) = (rx * k, ry * k, half.cos());
        let [x, y, z, w] = q;
        let body = rotate([-x, -y, -z, w], velocity);
        let q = unit([
            x * c + w * a - z * b,
            y * c + w * b + z * a,
            z * c + x * b - y * a,
            w * c - x * a - y * b,
        ]);
        let extra_g = 2. * a * (b * body[0] - a * body[1] - c * body[2]) / (9.80665 * DT);
        Some(Correction {
            q,
            velocity: rotate(q, body),
            extra_g,
            side_g: 2. * b * (a * body[1] - b * body[0] + c * body[2]) / (9.80665 * DT),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn no_assist_on_ground_and_at_stick_center() {
        assert_eq!(pitch_command(0.8, 130., 1.2, 0., true), (0.8, 0.));
        assert_eq!(pitch_command(0.4, 230., 1.225, 1., true), (0.4, 0.));
        assert!(pitch_command(0.4, 460., 1.225, 1., true).0 < 0.15);
        assert!(pitch_command(0.4, 95., 1.225, 1., true).0 < 0.32);
    }
    #[test]
    fn simultaneous_axes_preserve_speed_and_quaternion_length() {
        let mut turn = Turn::default();
        let mut q = [0., 0., 0., 1.];
        let mut v = [3., -2., -245.];
        let start = length(v);
        for _ in 0..1800 {
            if let Some(c) = turn.update(0.95, 1., 1., 9., q, v) {
                q = c.q;
                v = c.velocity;
                assert!((length(v) - start).abs() < 1e-8);
                assert!((q.iter().map(|x| x * x).sum::<f64>() - 1.).abs() < 1e-12);
            }
        }
        assert!(turn.rate[0].hypot(turn.rate[1]) < 1.0000001);
        assert!(turn.update(1., 1., 0., 9., q, v).is_none());
        assert_eq!(turn.rate, [0., 0.]);
    }
}
