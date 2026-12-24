//! Exact wall-time accounting. Inputs and physics advance only at 120 Hz.
use crate::HZ;
use std::time::Duration;
#[derive(Debug, Default, Clone, Copy)]
pub struct StepClock {
    remainder: u64,
}
#[derive(Debug, Clone, Copy)]
pub struct Advance {
    pub steps: u32,
    pub blend: f32,
}
impl StepClock {
    /// The window host handles sleep and pause. Normal frames never drop simulation ticks.
    pub fn advance(&mut self, elapsed: Duration) -> Advance {
        let scaled = elapsed.as_nanos() * u128::from(HZ) + u128::from(self.remainder);
        self.remainder = (scaled % 1_000_000_000) as u64;
        Advance {
            steps: (scaled / 1_000_000_000).min(u128::from(u32::MAX)) as u32,
            blend: self.remainder as f32 * 1e-9,
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_for_fractional_display_periods() {
        for fps in [24, 30, 59, 60, 90, 120, 144, 165, 240] {
            let mut timer = StepClock::default();
            let mut total = 0;
            for k in 0..fps * 30 {
                let ns = (k + 1) * 1_000_000_000_u64 / fps - k * 1_000_000_000_u64 / fps;
                total += timer.advance(Duration::from_nanos(ns)).steps;
            }
            assert_eq!((total, timer.remainder), (3600, 0));
        }
    }
    #[test]
    fn pauses_do_not_discard_substep_time() {
        let mut timer = StepClock::default();
        let first = timer.advance(Duration::from_millis(6));
        let paused = timer.advance(Duration::ZERO);
        assert_eq!(first.blend, paused.blend);
        assert_eq!(paused.steps, 0);
        assert_eq!(timer.advance(Duration::from_millis(94)).steps, 12);
    }
}
