//! Causal, phase-bounded resampling for a back-pressured display link.
//! Do not derive motion from a deadline or retroactively edit a simulated tick.
use std::time::Duration;

pub(super) const MAX_STEP: Duration = Duration::from_millis(100);

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Mode {
    #[default]
    Target = 0,
    Locked = 1,
    Window = 2,
    Host = 3,
    Conserved = 4,
}
#[derive(Default)]
pub(super) struct Filter {
    last: Mode,
    conserved: super::rate340::Clock,
    // exact nanosecond debt; sum(input - output) == debt on a continuous leg
    debt: i64,
    rate: f64,
    samples: [i64; 4],
    count: usize,
}
impl Filter {
    pub fn forget_rate(&mut self) {
        self.conserved.forget_rate();
    }

    pub fn offset(&self) -> f64 {
        if self.last==Mode::Conserved {self.conserved.offset()} else {self.debt as f64 / 1e6}
    }
    pub fn apply(&mut self, raw: Duration, wall: Duration, mode: Mode) -> Duration {
        if mode == Mode::Conserved {
            // The target interval is usable even though the callback was late.
            // Keep the previous long-stall rule for the estimate and phase.
            if wall >= MAX_STEP {
                self.forget_rate();
                return raw;
            }
            if self.last != mode { *self = Self { last: mode, ..Default::default() }; }
            return self.conserved.step(raw);
        }
        let v = raw.as_nanos() as i64;
        if mode == Mode::Target
            || !(8_000_000..=60_000_000).contains(&v)
            || wall > Duration::from_millis(75)
        {
            *self = Self::default();
            return raw;
        }
        if self.last != mode {
            *self = Self {
                last: mode,
                rate: v as f64,
                ..Default::default()
            };
        }
        let observed =
            if mode == Mode::Host && (8_000_000..=60_000_000).contains(&(wall.as_nanos() as i64)) {
                wall.as_nanos() as f64
            } else {
                v as f64
            };
        self.rate += (observed - self.rate) * 0.20;
        self.samples[self.count % 4] = v;
        self.count += 1;
        let estimate = if mode == Mode::Window {
            self.samples.iter().sum::<i64>() as f64 / self.count.min(4) as f64
        } else {
            self.rate
        };
        // At a stable cadence the fractional correction settles at zero.
        // Changing load can never move the clock more than a physics tick.
        let due = v + self.debt;
        let wanted = (estimate + self.debt as f64 * 0.125).round() as i64;
        let bound = 8_333_333;
        self.debt = (due - wanted).clamp(-bound, bound);
        Duration::from_nanos((due - self.debt) as u64)
    }
}
#[derive(Default, Clone, Copy)]
pub(super) struct Options {
    pub mode: Mode,
    pub camera: u8,
    pub input_source: u8,
}
impl Options {
    // Only real iOS hand flight gets the new defaults. Leave sampled
    // routes, scripted inputs, replays and other vehicles on their own clock.
    pub fn for_frame(self, ios: bool, ordinary: bool, live_arc07: bool) -> Self {
        if ios && ordinary && live_arc07 && self.input_source == 0 {
            Self { mode: Mode::Conserved, camera: 1, ..self }
        } else {
            self
        }
    }

    pub fn for_run(args: &[String], _test: bool, _valid_arm: bool) -> Self {
        let source = if args.iter().any(|a| a == "--duo") {
            1
        } else {
            0
        };
        #[cfg(feature = "jitter-lab")]
        if _test {
            let input_source = if source==1 {1} else if args.iter().any(|a| a == "--j-stick") {
                3
            } else if args.iter().any(|a| a == "--j-live") {
                2
            } else {
                source
            };
            // A refused rendering experiment is still a scripted run. Losing
            // the input source here would silently enable normal flight timing.
            if !_valid_arm {
                eprintln!("SkyArc cadence invalid arm, retaining script source={input_source}");
                return Self { input_source, ..Self::default() };
            }
            let flag = |x: &str| args.iter().any(|a| a == x);
            let mode = match args
                .windows(2)
                .find(|a| a[0] == "--j-clock")
                .map(|a| a[1].as_str())
            {
                Some("locked") => Mode::Locked,
                Some("conserved") => Mode::Conserved,
                Some("window") => Mode::Window,
                Some("host") => Mode::Host,
                _ => Mode::Target,
            };
            let camera = flag("--j-track") as u8 + 2 * flag("--j-agl") as u8;
            eprintln!("SkyArc cadence mode={mode:?} camera={camera} source={input_source}");
            return Self {
                mode,
                camera,
                input_source,
            };
        }
        Self {
            input_source: source,
            ..Default::default()
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    #[cfg(feature = "jitter-lab")]
    fn invalid_arms_never_fall_into_regular_timing() {
        for arm in ["--townleaf305", "--j-still"] {
            for (run, src) in [("--j-live run", 2), ("--j-live run --j-stick", 3), ("--duo nora", 1)] {
                let flags = format!("{arm} {run} --j-clock conserved --j-track");
                let args: Vec<String> = flags.split_whitespace().map(str::to_owned).collect();
                let o=Options::for_run(&args,true,false).for_frame(true,true,true);
                assert_eq!((o.input_source,o.mode,o.camera),(src,Mode::Target,0));
                let legal=Options::for_run(&args,true,true).for_frame(true,true,true);
                assert_eq!((legal.input_source,legal.mode,legal.camera),(src,Mode::Conserved,1));
            }
        }
    }

    #[test]
    fn conserved_late_wall_keeps_phase_and_restarts_rate() {
        let mut f = Filter::default();
        let mode = Mode::Conserved;
        let seed = Duration::from_nanos(16_666_667);
        let longer = Duration::from_nanos(33_333_333);
        assert_eq!(f.apply(seed, seed, mode), seed);
        assert!(f.apply(longer, longer, mode) < longer);
        let phase = f.offset();
        assert!(phase > 0.);

        // Simulate an already admitted target delta. These calls do not
        // exercise the platform-specific watchdog in Timeline::follow.
        let mut expected = f.conserved;
        expected.forget_rate();
        assert_ne!(f.conserved, expected);
        let raw = Duration::from_nanos(83_333_333);
        for wall in [MAX_STEP, Duration::from_micros(100_500), Duration::from_micros(149_999)] {
            assert_eq!(f.apply(raw, wall, mode), raw);
            assert_eq!(f.offset(), phase);
            assert_eq!(f.conserved, expected);
        }

        let admitted = MAX_STEP - Duration::from_nanos(1);
        let next = expected.step(raw);
        assert_ne!(next, raw);
        assert_eq!(f.apply(raw, admitted, mode), next);
        assert_eq!(f.conserved, expected);
    }

    #[test]
    fn regular_link_unchanged() {
        for rate in [16_666_667, 20_833_333, 25_000_000, 33_333_333, 41_666_667] {
            let mut f = Filter::default();
            let raw = Duration::from_nanos(rate);
            for _ in 0..640 {
                assert_eq!(raw, f.apply(raw, raw, Mode::Locked));
            }
        }
    }
    #[test]
    fn bounded_over_long_inputs_and_drop() {
        for mode in [Mode::Locked, Mode::Window, Mode::Host] {
            let mut f = Filter::default();
            let mut acc = 0i64;
            let mut x = 0x9631u32;
            for i in 0..150000 {
                x = x.wrapping_mul(1664525).wrapping_add(1013904223);
                let v = 8_000_000 + x as u64 % 52_000_001;
                let s = f
                    .apply(
                        Duration::from_nanos(v),
                        Duration::from_nanos(68_000_000 - v),
                        mode,
                    )
                    .as_nanos() as i64;
                assert!(s > 0 && s < 80_000_000, "{i} {s}");
                acc += v as i64 - s;
                assert_eq!(acc, f.debt);
                assert!(acc.abs() <= 8_333_333);
            }
            let gap = Duration::from_millis(100);
            assert_eq!(f.apply(gap, gap, mode), gap);
            assert_eq!(f.offset(), 0.);
        }
    }
    #[test]
    fn held_stick_alternation() {
        let mut f = Filter::default();
        let mut dev = 0.;
        for t in 0..1200 {
            let d = Duration::from_micros(if t % 2 == 0 { 55_140 } else { 28_200 });
            let y = f.apply(d, d, Mode::Locked);
            if t > 40 {
                dev += (y.as_secs_f64() * 1000. - 41.67).abs();
            }
        }
        assert!(dev / 1159. < 3.);
    }
}

#[cfg(test)]
mod defaults {
    use super::*;
    #[test]
    fn only_ordinary_arc07_hand_flight_uses_the_new_defaults() {
        for bits in 0u8..32 {
            let src = bits >> 3;
            let before = Options { input_source: src, ..Options::default() };
            let after = before.for_frame(bits & 1 != 0, bits & 2 != 0, bits & 4 != 0);
            let ordinary = bits == 7;
            assert_eq!(after.mode, if ordinary { Mode::Conserved } else { Mode::Target });
            assert_eq!(after.camera, u8::from(ordinary));
            assert_eq!(after.input_source, src);
        }
        let lab = Options { input_source: 3, mode: Mode::Window, camera: 2 };
        let kept = lab.for_frame(true, true, true);
        assert_eq!((kept.mode, kept.camera), (Mode::Window, 2));
    }
}
