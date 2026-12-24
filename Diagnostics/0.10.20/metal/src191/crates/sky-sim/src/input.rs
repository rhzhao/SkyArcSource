use sky_aero::DT;
#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub enum Event {
    #[default]
    None,
    GearUp,
    GearDown,
    GearAuto,
    ToggleSas,
    ToggleHold,
    ToggleBoost,
    Fuel(u8),
    Temperature(i8),
}
#[derive(Clone, Copy, Debug, Default)]
pub struct PilotInput {
    /// Analog pitch (positive = pull), roll (positive = right), yaw.
    pub axes: [f64; 3],
    /// Keyboard targets on the same axes, smoothed at the simulation rate.
    pub keys: [i8; 3],
    pub throttle_rate: f64,
    pub air_brake: bool,
    pub wheel_brake: bool,
    pub event: Event,
}
#[derive(Default)]
pub struct Keyboard([f64; 3]);
impl Keyboard {
    pub fn sample(&mut self, input: PilotInput) -> [f64; 3] {
        std::array::from_fn(|i| {
            self.0[i] += (f64::from(input.keys[i]) - self.0[i]) * (DT * 8.5);
            (self.0[i] + input.axes[i]).clamp(-1., 1.)
        })
    }
}
#[derive(Default)]
pub struct Throttle {
    pub lever: f64,
    notch: f64,
    direction: f64,
}
impl Throttle {
    pub fn set(&mut self, v: f64) {
        self.lever = v.clamp(0., 1.2);
        self.notch = 0.;
    }
    pub fn advance(&mut self, rate: f64) {
        if rate == 0. {
            self.notch = 0.;
            return;
        }
        if self.notch > 0. && self.lever == 1. && rate.signum() == self.direction {
            self.notch = (self.notch - DT).max(0.);
            return;
        }
        let next = (self.lever + rate * DT).clamp(0., 1.2);
        if (self.lever < 1. && next >= 1.) || (self.lever > 1. && next <= 1.) {
            self.lever = 1.;
            self.notch = 0.18;
            self.direction = rate.signum();
        } else {
            self.set(next)
        }
    }
    pub fn command(&self) -> f32 {
        let x = self.lever;
        let v = if x <= 0.6 {
            x.max(0.)
        } else if x <= 1. {
            let t = (x - 0.6) * 2.5;
            0.6 + 0.2 * t * (2. - t)
        } else {
            (0.805 + 0.195 * (x - 1.) * 5.).min(1.)
        };
        v as f32
    }
    pub fn follow(&mut self, x: f64) {
        self.lever = if x <= 0.6 {
            x.max(0.)
        } else if (0.8 - 1e-7..=0.805).contains(&x) {
            1.
        } else if x < 0.8 {
            1. - 0.4 * ((0.8 - x) / 0.2).sqrt()
        } else {
            1. + 0.2 * ((x - 0.805) / 0.195).min(1.)
        };
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn throttle_has_a_dry_stop_in_both_directions() {
        let mut t = Throttle::default();
        t.set(0.999);
        t.advance(0.45);
        assert_eq!(t.lever, 1.);
        for _ in 0..21 {
            t.advance(0.45);
            assert_eq!(t.command(), 0.8);
        }
        t.advance(0.);
        t.advance(0.45);
        assert!(t.command() > 0.805);
        for _ in 0..85 {
            t.advance(0.45);
        }
        assert_eq!(t.lever, 1.2);
        assert_eq!(t.command(), 1.);
        for _ in 0..58 {
            t.advance(-0.45);
        }
        assert_eq!(t.lever, 1.);
    }
    #[test]
    fn keyboard_releases_smoothly() {
        let mut k = Keyboard::default();
        let a = k.sample(PilotInput {
            keys: [1, -1, 1],
            ..Default::default()
        });
        assert_eq!(a, [DT * 8.5, -DT * 8.5, DT * 8.5]);
        let b = k.sample(PilotInput::default());
        assert!(b[0] > 0. && b[0] < a[0]);
    }
}
