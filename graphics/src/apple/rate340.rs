//! Local candidate for Timeline::follow, applied once per admitted simulation update.
//! Feed only a usable target delta. Reset at a real timeline discontinuity.
//! No device API, renderer, wall clock, presentation prediction or control sample.
use std::time::Duration;

const CAP: i64 = 100_000_000;
const BOUND: i64 = 16_666_667; // two 120 Hz physics ticks
const ONE_TICK: i64 = 8_333_334;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Clock {
    rate_ns: i64,
    debt_ns: i64,
    previous_ns: i64,
    change_ns: i64,
}

fn eighth(x: i64) -> i64 {
    // Round away from zero so constant inputs settle exactly to the nanosecond.
    (x + 7 * x.signum()) / 8
}

impl Clock {
    /// Keep the exact phase balance across a same-flight timing gap.
    pub fn forget_rate(&mut self) {
        self.rate_ns = 0;
        self.previous_ns = 0;
        self.change_ns = 0;
    }

    // 30–60 Hz link. Only shorten the estimate on a large step down
    // from a slow, relatively steady cadence. The variation estimate
    // uses earlier accepted intervals only, with no cooldown latch.
    fn release(&mut self, d: i64) {
        let last = self.previous_ns;
        if last > 0 {
            // One tick of taper for each condition. At full weight,
            // the last interval was >= 75 ms, the drop >= 33.33 ms,
            // and the average change <= 12.5 ms (one cap-sized step / 8).
            let weight = (last - (CAP - 2 * BOUND))
                .min(last - d - BOUND - ONE_TICK)
                .min(2 * (BOUND - self.change_ns))
                .clamp(0, ONE_TICK);
            self.rate_ns -= (self.rate_ns - d).max(0) * weight / ONE_TICK;
            self.change_ns += eighth((d - last).abs() - self.change_ns);
        }
        self.previous_ns = d;
    }

    pub fn offset(&self) -> f64 {
        self.debt_ns as f64 * 1e-6
    }

    pub fn step(&mut self, raw: Duration) -> Duration {
        self.step_with_bypass(raw, false)
    }

    /// Optional receiver evidence may suppress smoothing. Never feed an observed
    /// presentation interval into the rate estimate or retroactively edit a tick.
    pub fn step_with_bypass(&mut self, raw: Duration, bypass: bool) -> Duration {
        if raw.is_zero() {
            return raw;
        }
        if raw > Duration::from_nanos(CAP as u64) {
            // Only a defensive entry for a discontinuity. Timeline caps and
            // reanchors outside this method on wall fallback or invalid targets.
            *self = Self::default();
            return Duration::from_nanos(CAP as u64);
        }
        let d = raw.as_nanos() as i64;
        if self.rate_ns == 0 {
            self.rate_ns = d;
        }
        self.rate_ns += eighth(d - self.rate_ns);
        self.release(d);
        let correction = eighth(self.debt_ns);
        let wanted = if bypass {
            d + correction.clamp(-1_000_000, 1_000_000)
        } else {
            self.rate_ns + correction
        };
        let due = d + self.debt_ns;
        // The unmodified d is always feasible. Never deprive an input of its
        // only possible physics tick, never exceed the host's simulation cap.
        let low = (due - BOUND).max(d.min(ONE_TICK));
        // Reserve at most a tick and at most half the remaining space.
        // One nanosecond of headroom can still pay down phase.
        let reserve = ((CAP - d) / 2).min(ONE_TICK);
        let high = (due + BOUND).min(CAP - reserve);
        let output = wanted.clamp(low, high);
        self.debt_ns = due - output;
        Duration::from_nanos(output as u64)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn ns(x: u64) -> Duration {
        Duration::from_nanos(x)
    }

    #[test]
    fn exact_on_flat_and_after_load_steps() {
        let mut c = Clock::default();
        let mut sum = 0;
        for d in [
            16_666_667, 33_333_333, 29_166_667, 41_666_667, 66_666_667, 83_333_333, 16_666_667,
        ] {
            let mut flat = Clock::default();
            for _ in 0..384 {
                assert_eq!(flat.step(ns(d)), ns(d));
                let dt = c.step(ns(d)).as_nanos() as i64;
                sum += d as i64 - dt;
                assert_eq!(sum, c.debt_ns);
                assert!(sum.abs() <= BOUND);
            }
            assert_eq!(sum, 0);
            assert_eq!(c.rate_ns, d as i64);
        }
    }

    #[test]
    fn exact_even_when_thermal_load_crosses_60ms_repeatedly() {
        let mut c = Clock::default();
        let mut acc = 0_i64;
        let mut x = 457u32;
        for i in 0..200_000 {
            x = x.wrapping_mul(1664525).wrapping_add(1013904223);
            let n = match i % 17 {
                0 => 1,
                1 => 100_000_000,
                2 => 60_000_001,
                3 => 83_333_333,
                _ => 1 + x as u64 % 100_000_000,
            };
            let out = c.step_with_bypass(ns(n), i % 41 < 4).as_nanos() as i64;
            acc += n as i64 - out;
            assert_eq!(acc, c.debt_ns);
            assert!(out >= ONE_TICK.min(n as i64) && out <= CAP);
            assert!(acc.abs() <= BOUND);
        }
        for _ in 0..384 {
            acc += 16_666_667 - c.step(ns(16_666_667)).as_nanos() as i64;
        }
        assert_eq!(acc, 0);
    }

    #[test]
    fn pre_admission_skip_post_sim_cancel_and_resume() {
        let mut c = Clock::default();
        c.step(ns(16_666_667));
        let copy = c;
        // Rejected before admission. No update. The next raw spans the gap.
        assert_eq!(c.step(Duration::ZERO), Duration::ZERO);
        assert_eq!(copy, c);
        let mut expected = copy;
        let cancelled = c.step(ns(33_333_333));
        assert_eq!(cancelled, expected.step(ns(33_333_333)));
        // Cancellation after simulation: do not replay its elapsed time.
        assert_eq!(c.step(ns(16_666_667)), expected.step(ns(16_666_667)));
        assert_ne!(c.offset(), 0.);
        assert_eq!(c.step(Duration::from_secs(2)), Duration::from_millis(100));
        assert_eq!(c, Clock::default());
        assert_eq!(c.step(ns(16_666_667)), ns(16_666_667));
    }

    #[test]
    fn cap_release_uses_a_fresh_rate_and_keeps_headroom() {
        let mut c = Clock::default();
        c.step(ns(16_666_667));
        c.step(ns(50_000_000));
        assert_eq!(c.debt_ns, BOUND);
        assert_eq!(c.step(ns(99_000_000)), ns(99_000_000));
        let e = c.debt_ns;
        assert_eq!(c.step(ns(100_000_000)), ns(100_000_000));
        assert_eq!(c.debt_ns, e);
        assert_eq!(c.step(ns(16_666_667)), ns(16_666_667 + eighth(e) as u64));
    }

    #[test]
    fn no_rate_poisoning_on_one_slow_callback() {
        for ms in 50..=100 {
            let mut c = Clock::default();
            for _ in 0..30 {
                c.step(ns(16_666_667));
            }
            c.step(ns(ms * 1_000_000));
            let first = c.step(ns(16_666_667));
            assert!(first <= ns(28_000_000));
        }
    }

    #[test]
    fn short_and_sustained_caps_exit_without_erasing_phase() {
        for n in [2, 4, 10, 30, 300] {
            for target in [16_666_667, 33_333_333] {
                let mut c = Clock::default();
                c.step(ns(16_666_667));
                for _ in 0..n {
                    c.step(ns(100_000_000));
                }
                let e = c.debt_ns;
                assert_eq!(e, BOUND);
                assert_eq!(c.step(ns(target)), ns(target + eighth(e) as u64));
                assert_eq!(c.debt_ns, e - eighth(e));
                for _ in 0..256 {
                    c.step(ns(target));
                }
                assert_eq!(c.debt_ns, 0);
            }
        }
    }

    #[test]
    fn alternating_backpressure_does_not_repeatedly_reseed_rate() {
        for (a, b) in [(84, 66), (88, 80), (99, 66), (100, 65), (95, 25)] {
            let mut c = Clock::default();
            let expected = (a + b) * 500_000;
            for k in 0..160 {
                let d = if k % 2 == 0 { a } else { b };
                let y = c.step(ns(d * 1_000_000)).as_nanos() as u64;
                if k >= 80 {
                    assert!(y.abs_diff(expected) < 2_000_000);
                }
            }
        }
        let mut c = Clock::default();
        for _ in 0..128 {
            for d in [95, 95, 25] {
                c.step(ns(d * 1_000_000));
            }
        }
        assert!(c.rate_ns > 60_000_000);
    }

    #[test]
    fn retained_debt_can_use_half_the_remaining_cap_headroom() {
        let mut c = Clock {
            rate_ns: 99_000_000,
            debt_ns: BOUND,
            ..Default::default()
        };
        assert_eq!(c.step(ns(99_000_000)), ns(99_500_000));
        assert_eq!(c.debt_ns, BOUND - 500_000);
        c.forget_rate();
        assert_eq!(
            (c.rate_ns, c.previous_ns, c.change_ns, c.debt_ns),
            (0, 0, 0, BOUND - 500_000)
        );
    }

    #[test]
    fn no_delayed_release_cliff_or_latched_retry() {
        let mut hot = Clock::default();
        hot.step(ns(16_666_667));
        for _ in 0..30 {
            hot.step(ns(100_000_000));
        }
        for d in [66_666_664, 74_999_999, 83_333_332] {
            for n in 0..=16 {
                let mut a = hot;
                let mut b = hot;
                let x = a.step(ns(d));
                let y = b.step(ns(d + 2));
                assert!(x <= y && y - x < ns(32));
                for _ in 0..n {
                    a.step(ns(100_000_000));
                    b.step(ns(100_000_000));
                }
                let first = a.step(ns(16_666_667));
                assert!(first.abs_diff(b.step(ns(16_666_667))) < ns(128));
            }
        }
        for (slow, n) in [(99_000_000, 8), (80_000_000, 16)] {
            let mut c = Clock::default();
            c.step(ns(16_666_667));
            for k in [3, n, n, n, n, n] {
                for _ in 0..k {
                    c.step(ns(slow));
                }
                assert!(c.step(ns(16_666_667)) <= ns(18_750_001));
            }
        }
    }

    #[test]
    fn variable_slow_intervals_do_not_force_a_new_cadence() {
        let mut c = Clock::default();
        for _ in 0..64 {
            for d in [98, 58, 72, 58, 98, 58, 58, 72, 58] {
                c.step(ns(d * 1_000_000));
            }
        }
        assert!(c.change_ns > BOUND);
        let expected = c.rate_ns + eighth(98_000_000 - c.rate_ns);
        c.step(ns(98_000_000));
        c.step(ns(58_000_000));
        assert_eq!(c.rate_ns, expected + eighth(58_000_000 - expected));
    }

    #[test]
    fn boundaries_do_not_silently_forgive_an_unpayable_balance() {
        let mut c = Clock::default();
        c.step(ns(16_666_667));
        c.step(ns(33_333_333));
        let inherited = c.debt_ns;
        let y = c.step(ns(100_000_000)).as_nanos() as i64;
        assert_eq!(c.debt_ns, inherited + CAP - y);
        assert_eq!(c.debt_ns, BOUND);
        for _ in 0..350 {
            c.step(ns(100_000_000));
        }
        // At the cap there is no output headroom for positive debt.
        assert!(c.debt_ns > 0);
        for _ in 0..350 {
            c.step(ns(66_666_667));
        }
        assert_eq!(c.debt_ns, 0);
    }
}
