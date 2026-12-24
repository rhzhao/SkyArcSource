//! Low-speed ground hold for interactive flights. The tyre model in sky-aero
//! is viscous near zero speed (tanh friction) and ground idle thrust exceeds
//! rolling resistance, so a stopped aircraft would creep, roll back on a
//! grade or taxi away by itself. This adds the missing static friction and a
//! gentle low-speed stop at closed throttle. Wheel braking above walking pace
//! and fast rollouts stay entirely with sky-aero. Recordings never reach this
//! code.
use crate::assist::{smooth, unit, Quat};
use sky_aero::{Snapshot, DT};

/// Highest lever position that still counts as closed throttle. Leaves room
/// for a touch slider that does not return to exactly zero.
pub const IDLE: f64 = 0.02;
/// Closed throttle without wheel brakes, m/s². Above ground idle thrust
/// (about 0.35) plus the steepest rollable grade (0.07 g).
const COAST: f64 = 1.5;
/// Ground speeds (m/s) between which `COAST` fades out. Idle thrust alone
/// settles near 31 m/s in calm air, so a lower limit would let an aircraft
/// that is rolling slowly speed up again with the throttle closed.
const COASTING: [f64; 2] = [10., 35.];
/// Static hold, m/s². Below the 0.5 to 0.6 g the wheel brakes provide, so
/// high power still drags the aircraft through its brakes as before.
const STATIC: f64 = 4.;
/// Lever arm (m) that converts the friction above to a yaw rate change.
const ARM: f64 = 4.;

#[derive(Clone, Copy)]
struct Spot {
    x: f32,
    z: f32,
    heading: f64,
}
#[derive(Default)]
pub struct Parking(Option<Spot>);

fn nose(q: Quat) -> Option<[f64; 2]> {
    let [x, y, z, w] = q;
    let (fx, fz) = (-2. * (x * z + y * w), 2. * (x * x + y * y) - 1.);
    let n = fx.hypot(fz);
    (n > 1e-4).then(|| [fx / n, fz / n])
}
fn attitude(s: &Snapshot) -> Quat {
    unit(std::array::from_fn(|i| f64::from(s[9 + i])))
}

impl Parking {
    /// Stationary with position and heading fixed.
    pub fn parked(&self) -> bool {
        self.0.is_some()
    }
    pub fn release(&mut self) {
        self.0 = None;
    }
    /// Apply one tick of friction to a grounded state. `idle` means no usable
    /// thrust is requested, `brake` that the pilot holds the wheel brakes.
    /// Suspension motion (height, pitch, roll) is left to the solver.
    /// Returns whether the state changed.
    pub fn settle(&mut self, s: &mut Snapshot, idle: bool, brake: bool) -> bool {
        let q = attitude(s);
        let Some([fx, fz]) = nose(q) else {
            self.release();
            return false;
        };
        let before = *s;
        let (mut vx, mut vz) = (f64::from(s[3]), f64::from(s[5]));
        // Nothing can drive the wheels backwards on purpose. Stop a rollback
        // even with some power set, without touching forward motion.
        let along = vx * fx + vz * fz;
        if along < 0. {
            let stop = (-along).min(STATIC * DT);
            vx += stop * fx;
            vz += stop * fz;
        }
        let speed = vx.hypot(vz);
        let slow = 1. - smooth(0.1, 0.6, speed);
        let mut grip = 0.;
        if idle || brake {
            grip = STATIC * slow;
        }
        if idle && !brake {
            // Never on top of the wheel brakes: stopping distance is theirs.
            grip = grip.max(COAST * (1. - smooth(COASTING[0], COASTING[1], speed)));
        }
        if grip > 0. {
            let left = (speed - grip * DT).max(0.);
            let scale = if speed > 0. { left / speed } else { 0. };
            vx *= scale;
            vz *= scale;
            let rate = f64::from(s[7]);
            let turn = grip * slow / ARM * DT;
            s[7] = (rate - rate.clamp(-turn, turn)) as f32;
        }
        s[3] = vx as f32;
        s[5] = vz as f32;
        if grip > 0. && s[3] == 0. && s[5] == 0. && s[7] == 0. {
            let spot = *self.0.get_or_insert(Spot {
                x: s[0],
                z: s[2],
                heading: fx.atan2(-fz),
            });
            // Undo the sub-millimetre travel inside the tick. Always measured
            // from the original spot, so rounding cannot accumulate.
            s[0] = spot.x;
            s[2] = spot.z;
            let (sin, cos) = spot.heading.sin_cos();
            let error = (-sin * fz - cos * fx).atan2(sin * fx - cos * fz);
            if error.abs() > 1e-6 {
                let (b, w) = (-0.5 * error).sin_cos();
                let [x, y, z, r] = q;
                let q = unit([w * x + b * z, w * y + b * r, w * z - b * x, w * r - b * y]);
                s[9..13].copy_from_slice(&q.map(|v| v as f32));
            }
        } else {
            self.release();
        }
        *s != before
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn state(heading: f64, v: [f32; 2], yaw_rate: f32) -> Snapshot {
        let mut s = [0.; 76];
        s[0] = 1160.;
        s[2] = 6200.;
        s[3] = v[0];
        s[5] = v[1];
        s[7] = yaw_rate;
        s[10] = (-0.5 * heading).sin() as f32;
        s[12] = (0.5 * heading).cos() as f32;
        s
    }
    fn heading(s: &Snapshot) -> f64 {
        let [x, z] = nose(attitude(s)).unwrap();
        x.atan2(-z)
    }
    #[test]
    fn parked_pose_returns_to_the_first_spot() {
        for h in [0., 0.7, 1.57, -2.4, 3.1] {
            let mut p = Parking::default();
            let mut s = state(h, [0.; 2], 0.);
            p.settle(&mut s, true, false);
            assert!(p.parked());
            for i in 0..2000 {
                // A tick of idle thrust, wind and solver travel.
                let drift = if i % 2 == 0 { 1e-3 } else { -4e-4 };
                let mut moved = state(h + drift, [0.004, -0.003], 0.001);
                moved[0] += 0.002;
                moved[2] -= 0.003;
                assert!(p.settle(&mut moved, true, false) && p.parked());
                assert_eq!((moved[0], moved[2]), (1160., 6200.));
                assert_eq!((moved[3], moved[5], moved[7]), (0., 0., 0.));
                assert!(
                    (heading(&moved) - h).abs() < 2e-6,
                    "{h} {}",
                    heading(&moved)
                );
            }
            // Power releases the hold without a kick.
            let mut go = state(h, [0.; 2], 0.);
            assert!(!p.settle(&mut go, false, false) && !p.parked());
        }
    }
    #[test]
    fn only_rollback_is_removed_under_power() {
        let mut p = Parking::default();
        let mut forward = state(0., [0.2, -8.], 0.05);
        assert!(!p.settle(&mut forward, false, false));
        let mut back = state(0., [0., 0.02], 0.);
        assert!(p.settle(&mut back, false, false));
        assert_eq!(back[5], 0.);
        // A faster slide loses at most the static friction per tick.
        let mut back = state(0., [0., 5.], 0.);
        p.settle(&mut back, false, false);
        assert!((f64::from(back[5]) - 5. + STATIC * DT).abs() < 1e-5);
        assert!(!p.parked());
    }
    #[test]
    fn closed_throttle_only_helps_a_slow_unbraked_roll() {
        let mut p = Parking::default();
        for v in [35., 49., 75., 104.] {
            assert!(!p.settle(&mut state(0., [0., -v], 0.1), true, false));
        }
        // Wheel brakes own the whole rollout, whatever the lever position.
        for v in [0.6, 1.5, 8., 20., 34., 49., 104.] {
            for idle in [true, false] {
                let mut s = state(0., [0., -v], 0.1);
                assert!(!p.settle(&mut s, idle, true), "{v} {idle}");
            }
        }
        let mut s = state(0., [0., -8.], 0.1);
        assert!(p.settle(&mut s, true, false));
        assert!((f64::from(s[5]) + 8. - COAST * DT).abs() < 1e-5);
        assert_eq!(s[7], 0.1);
        // More push than static friction breaks away.
        let mut s = state(0., [0., -0.08], 0.);
        p.settle(&mut s, false, true);
        assert!(s[5] < 0. && !p.parked());
    }
}
