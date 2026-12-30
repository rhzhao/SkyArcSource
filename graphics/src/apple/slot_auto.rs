//! Display-link experiment. All inputs are causal and from this link.
//! A callback interval or an in-flight GPU command's duration alone cannot
//! tell us how regularly completed frames were actually displayed.
use std::collections::VecDeque;

pub(super) trait Receipt {
    // None means not ready. Invalid or cancelled displays return zeroes.
    fn times(&self) -> Option<(f64, f64)>;
}

pub(super) struct Feedback<T> {
    pub epoch: u64,
    pub reset: bool,
    pub power_ok: bool,
    pub receipt: T,
}

const WINDOW: usize = 24;
const PENDING: usize = 8;
const BASE: u8 = 60;
const FINE: u8 = 120;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Mode {
    pub preferred: u8,
    pub changes: u32,
    pub reason: u8,
}
impl Default for Mode {
    fn default() -> Self {
        Self {
            preferred: BASE,
            changes: 0,
            reason: 0,
        }
    }
}

#[cfg(feature = "jitter-lab")]
#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum LoadBand {
    #[default]
    Original,
    Tracking,
    Recovering,
}

#[derive(Default)]
struct Window {
    last: Option<(f64, f64)>,
    intervals: [(f64, f64); WINDOW],
    next: usize,
    count: usize,
    short: u8,
}

impl Window {
    // Returns (displayed, gpu completed) intervals, both in milliseconds.
    fn add(&mut self, present: f64, gpu: f64) -> Result<(), ()> {
        if !(present.is_finite() && gpu.is_finite() && present > 0. && gpu > 0.) {
            return Err(());
        }
        let Some((p, g)) = self.last.replace((present, gpu)) else {
            return Ok(());
        };
        let dt = ((present - p) * 1e3, (gpu - g) * 1e3);
        if !(dt.0 > 0. && dt.0 < 100. && dt.1 > 0. && dt.1 < 100.) {
            return Err(());
        }
        self.short = ((self.short << 1) | u8::from(dt.0 < 14.5)) & 0x3f;
        self.intervals[self.next] = dt;
        self.next = (self.next + 1) % WINDOW;
        self.count = (self.count + 1).min(WINDOW);
        Ok(())
    }

    fn action(&self, fine: bool, guarded: bool, exit_ms: f64, probe_ms: f64) -> u8 {
        // Recurrence three intervals apart catches 2/6/4 and 3/5/4.
        // Also stop dense bursts. An isolated 3/6/3 pair can be transient.
        if fine && ((self.short & 0b1001) == 0b1001 || self.short.count_ones() >= 3) {
            return 3;
        }
        if self.count < WINDOW {
            return 0;
        }
        let mut p = 0.;
        let mut g = 0.;
        let mut jumps = 0;
        let mut prior: Option<f64> = None;
        for i in 0..WINDOW {
            let (a, b) = self.intervals[(self.next + i) % WINDOW];
            p += a.min(42.);
            g += b.min(42.);
            if prior.is_some_and(|x| (a - x).abs() >= 7.5) {
                jumps += 1;
            }
            prior = Some(a);
        }
        let (p, g) = (p / WINDOW as f64, g / WINDOW as f64);
        if fine {
            if p <= 17.25 && g <= 17.45 {
                return 2;
            }
            // Beyond this band, the GPU and frame queue dominate. Do not
            // keep requesting a finer callback just to render a slow stream.
            if p >= exit_ms && g >= exit_ms {
                return 4;
            }
        } else {
            // Confirm both repeated display jumps and sustained pressure.
            // After seeing the short-period failure, require more pressure
            // before another trial. A single stall cannot create four edges.
            let threshold = if guarded { 19.5 } else { 18.35 };
            if p >= threshold && g >= threshold - 0.25 && p < probe_ms && g < probe_ms && jumps >= 4 {
                return 1;
            }
        }
        0
    }
}

// Owned by exactly one Driver link. Holds only the existing per-submission
// atomic records. Do not retain drawable, command buffer or app state.
pub(super) struct Control<T> {
    pub mode: Mode,
    epoch: Option<u64>,
    pending: VecDeque<T>,
    window: Window,
    cooldown: u16,
    guarded: u16,
    refused: u8,
    missed: u16,
    middle: u8,
    settling: u8,
    #[cfg(feature = "jitter-lab")]
    band: LoadBand,
    #[cfg(skyarc_autolink)]
    budget: Budget,
}

impl<T: Receipt> Control<T> {
    pub fn new() -> Self {
        Self {
            mode: Mode::default(),
            epoch: None,
            pending: VecDeque::with_capacity(PENDING),
            window: Window::default(),
            cooldown: 0,
            guarded: 0,
            refused: 0,
            missed: 0,
            middle: 0,
            settling: 0,
            #[cfg(feature = "jitter-lab")]
            band: LoadBand::Original,
            #[cfg(skyarc_autolink)]
            budget: Budget::default(),
        }
    }

    #[cfg(feature = "jitter-lab")]
    pub(super) fn lab(arm: super::slot305::Arm) -> Self {
        let mut ctl = Self::new();
        if arm == super::slot305::Arm::AutoLoad {
            ctl.band = LoadBand::Tracking;
        }
        ctl
    }

    fn clear_samples(&mut self) {
        self.window = Window::default();
        self.pending.clear();
    }

    // reason is the current action, including a low-rate safety state.
    // changes counts actual preference changes only, never metadata changes.
    fn change(&mut self, reason: u8) {
        let preferred = if reason == 1 { FINE } else { BASE };
        let switched = self.mode.preferred != preferred;
        self.clear_samples();
        self.middle = 0;
        self.missed = 0;
        if switched {
            self.settling = if preferred == BASE { 6 } else { 0 };
        }
        // A denied rate, a history cut or a transient power override cannot
        // turn off the stricter re-entry criterion on this same link.
        #[cfg(feature = "jitter-lab")]
        if self.band != LoadBand::Original {
            match reason {
                4 => self.band = LoadBand::Recovering,
                1 => self.band = LoadBand::Tracking,
                _ => {}
            }
        }
        if reason == 3 {
            self.guarded = 240;
        }
        let rest = match reason {
            1 => 0,
            3 => 72,
            5 => {
                // Only a denied *request* increases the retry backoff.
                // A transient 80 Hz ramp at 60 must not poison this flight.
                if switched {
                    self.refused = (self.refused + 1).min(4);
                }
                if self.refused == 4 { 1800 } else { 48 << self.refused.saturating_sub(1) }
            }
            6 => 96,
            #[cfg(skyarc_autolink)]
            8 => 360,
            _ => 36,
        };
        self.cooldown = self.cooldown.max(rest);
        self.mode = Mode {
            preferred,
            changes: self.mode.changes.saturating_add(u32::from(switched)),
            reason,
        };
    }

    // Invoked after submission, never from a display or GPU callback.
    // A change affects the next ticket, never the one being recorded.
    pub fn update(&mut self, tick_ms: f64, frame: Option<Feedback<T>>) {
        let fine = self.mode.preferred == FINE;
        let Some(frame) = frame else {
            return self.change(7);
        };
        let changed = self
            .epoch
            .replace(frame.epoch)
            .is_some_and(|v| v != frame.epoch);
        if !frame.power_ok {
            return self.change(6);
        }
        if changed || frame.reset {
            return self.change(7);
        }
        if !tick_ms.is_finite() || tick_ms <= 0. {
            self.settling = 0;
            return self.change(5);
        }
        let regular = (14.667..=18.667).contains(&tick_ms);
        let received = super::slot305::fine_tick(tick_ms);
        if fine {
            // Allow a brief 60 -> 80 -> 120 ramp. Reject persistent 80
            // and repeated denial, even with isolated fine grants interleaved.
            self.middle = ((self.middle << 1) | u8::from((10.0..14.667).contains(&tick_ms))) & 0x3f;
            self.missed = ((self.missed << 1) | u16::from(!received)) & 0xfff;
            if self.middle.count_ones() >= 3 || self.missed.count_ones() >= 9 {
                return self.change(5);
            }
            if !received {
                // Never attribute in-flight baseline receipts to fine cadence.
                self.clear_samples();
                return;
            }
        } else if !regular {
            // A finite in-flight high/intermediate tail after a downshift
            // is neither a fresh refusal nor a valid baseline receipt.
            if self.settling > 0 && tick_ms > 7. && tick_ms < 14.667 {
                self.settling -= 1;
                self.clear_samples();
                return;
            }
            self.settling = 0;
            return self.change(5);
        } else {
            self.settling = 0;
        }
        while let Some(stamp) = self.pending.front() {
            let Some((p, g)) = stamp.times() else { break };
            self.pending.pop_front();
            if self.window.add(p, g).is_err() {
                return self.change(7);
            }
            if fine {
                if self.window.count >= WINDOW {
                    self.refused = 0;
                }
            } else {
                self.guarded = self.guarded.saturating_sub(1);
                if self.cooldown != 0 {
                    self.cooldown -= 1;
                    if self.cooldown == 0 {
                        self.mode.reason = 0;
                    }
                    continue;
                }
            }
            // Only AutoLoad narrows the previous heavy-load margin. Both
            // clocks must independently qualify, using the same 24 pairs.
            #[cfg(feature = "jitter-lab")]
            let (exit_ms, probe_ms) = match self.band {
                LoadBand::Original => (29., 26.),
                LoadBand::Tracking => (26., 26.),
                LoadBand::Recovering => (26., 24.),
            };
            #[cfg(not(feature = "jitter-lab"))]
            let (exit_ms, probe_ms) = (29., 26.);
            let action = self.window.action(fine, self.guarded != 0, exit_ms, probe_ms);
            if action != 0 {
                return self.change(action);
            }
        }
        if self.pending.len() >= PENDING {
            return self.change(7);
        }
        self.pending.push_back(frame.receipt);
    }
}

// Bound a prolonged fine request by real callback time, including rejected
// frames. There is no timer, per-flight script clock or input heuristic.
// A full bucket permits 24 seconds. Coarse time refills at one second per
// second and a depleted bucket must see 360 valid coarse receipts first.
#[cfg(skyarc_autolink)]
#[derive(Default)]
struct Budget {
    used: f64,
    recovering: bool,
    callback: Option<f64>,
    submitted: Option<f64>,
}

#[cfg(skyarc_autolink)]
impl<T: Receipt> Control<T> {
    pub(super) fn resume((used, remaining): (f64, u16)) -> Self {
        let mut fresh = Self::new();
        fresh.budget.used = used;
        // A link restart must not turn a depleted bucket into short probes.
        if remaining > 0 {
            fresh.cooldown = remaining;
            fresh.budget.recovering = true;
            eprintln!("SkyArc A1 AutoLink recovery remaining={remaining}");
        }
        fresh
    }

    pub(super) fn debt(&self) -> (f64, u16) {
        (self.budget.used, if self.budget.recovering { self.cooldown } else { 0 })
    }

    pub(super) fn flight(
        &mut self,
        at: f64,
        submitted: bool,
        tick_ms: f64,
        frame: Option<Feedback<T>>,
    ) {
        if !(at.is_finite() && at > 0.) {
            self.budget.callback = None;
            self.budget.submitted = None;
            return self.change(7);
        }
        let elapsed = self.budget.callback.replace(at).map_or(0., |p| at - p);
        if elapsed < 0. {
            self.budget.submitted = None;
            return self.change(7);
        }
        let stalled = self.budget.submitted.is_some_and(|t| at - t >= 0.5);
        if submitted {
            self.budget.submitted = Some(at);
        }
        if self.mode.preferred == FINE {
            self.budget.used = (self.budget.used + elapsed).min(24.);
            if stalled || self.budget.used >= 24. {
                self.budget.recovering = true;
                return self.change(8);
            }
        } else {
            self.budget.used = (self.budget.used - elapsed).max(0.);
        }
        if submitted {
            self.update(tick_ms, frame);
            self.budget.recovering &= self.cooldown > 0;
        }
    }
}

#[cfg(test)]
mod auto_tests {
    use super::*;
    use std::{cell::Cell, rc::Rc};
    struct Sample(Option<(f64, f64)>);
    impl Receipt for Sample {
        fn times(&self) -> Option<(f64, f64)> {
            self.0
        }
    }
    struct Rig {
        ctl: Control<Sample>,
        p: f64,
        g: f64,
        epoch: u64,
    }
    impl Rig {
        fn new() -> Self {
            Self {
                ctl: Control::new(),
                p: 1.,
                g: 1.,
                epoch: 1,
            }
        }
        fn tick(&mut self, p: f64, g: f64, tick: f64, ok: bool, reset: bool) {
            self.p += p / 1000.;
            self.g += g / 1000.;
            self.ctl.update(
                tick,
                Some(Feedback {
                    power_ok: ok,
                    epoch: self.epoch,
                    reset,
                    receipt: Sample(Some((self.p, self.g))),
                }),
            );
        }
        fn push(&mut self, p: f64, g: f64) {
            self.tick(p, g, 1000. / self.ctl.mode.preferred as f64, true, false);
        }
        fn load(&mut self) {
            for i in 0..40 {
                self.push([16.668, 20.835, 29.169][i % 3], 22.224);
                if self.ctl.mode.preferred == 120 {
                    return;
                }
            }
            panic!("never raised");
        }
    }
    #[cfg(feature = "jitter-lab")]
    #[test]
    fn only_load_exits_after_a_full_window_of_moderately_heavy_pairs() {
        use super::super::slot305::Arm;
        for arm in [Arm::Auto, Arm::AutoLink, Arm::AutoLoad] {
            let mut r = Rig::new();
            r.ctl = Control::lab(arm);
            r.load();
            for _ in 0..25 {
                r.push(27., 27.);
                assert_eq!(r.ctl.mode.preferred, 120);
            }
            r.push(27., 27.);
            if arm == Arm::AutoLoad {
                assert_eq!(r.ctl.mode, Mode { preferred: 60, changes: 2, reason: 4 });
            } else {
                assert_eq!(r.ctl.mode, Mode { preferred: 120, changes: 1, reason: 1 });
            }
        }
    }

    #[cfg(feature = "jitter-lab")]
    #[test]
    fn load_needs_both_clocks_and_keeps_reentry_margin_after_a_tail() {
        use super::super::slot305::Arm;
        for (p, g) in [(25., 27.), (27., 25.)] {
            let mut r = Rig::new();
            r.ctl = Control::lab(Arm::AutoLoad);
            r.load();
            for _ in 0..60 {
                r.push(p, g);
                assert_eq!(r.ctl.mode.preferred, 120);
            }
            for _ in 0..30 {
                r.push(27., 27.);
                if r.ctl.mode.preferred == 60 { break; }
            }
            for delay in [8.334, 12.501] {
                r.tick(21., 21., delay, true, false);
                assert_eq!(r.ctl.mode, Mode { preferred: 60, reason: 4, changes: 2 });
            }
            // Repeated edges meet the original probe criterion. Either
            // clock above the recovery ceiling keeps this arm at 60 Hz.
            for i in 0..360 {
                let mid = if p < g { 25. } else { 23. };
                let gpu = if p < g { 23. } else { 25. };
                r.push(mid + if i % 2 == 0 { 4. } else { -4. }, gpu);
                assert_eq!(r.ctl.mode.preferred, 60);
            }
            r.load();
            assert_eq!(r.ctl.mode.changes, 3);
            // An error does not turn a prior successful re-entry into a new heavy exit.
            r.tick(20., 20., 8.334, true, true);
            for i in 0..80 {
                r.push(if i % 2 == 0 { 21. } else { 29. }, 25.);
                if r.ctl.mode.preferred == 120 { break; }
            }
            assert_eq!(r.ctl.mode, Mode { preferred: 120, reason: 1, changes: 5 });
        }
    }

    #[cfg(feature = "jitter-lab")]
    #[test]
    fn load_recovery_survives_refusal_power_and_lost_receipts() {
        use super::super::slot305::Arm;
        for (event, reason) in [
            ("grant", 5),
            ("power", 6),
            ("history", 7),
            ("epoch", 7),
            ("missing", 7),
        ] {
            let mut r = Rig::new();
            r.ctl = Control::lab(Arm::AutoLoad);
            r.load();
            for _ in 0..26 {
                r.push(26.25, 26.25);
            }
            assert_eq!(r.ctl.mode, Mode { preferred: 60, changes: 2, reason: 4 });
            // A regular grant ends downshift grace. The next intermediate
            // grant must actually reach reason 5, not the grace branch.
            r.push(25., 25.);
            match event {
                "grant" => r.tick(25., 25., 12.5, true, false),
                "power" => r.tick(25., 25., 16.668, false, false),
                "history" => r.tick(25., 25., 16.668, true, true),
                "epoch" => {
                    r.epoch += 1;
                    r.push(25., 25.);
                }
                "missing" => r.ctl.update(16.668, None),
                _ => unreachable!(),
            }
            assert_eq!(r.ctl.mode, Mode { preferred: 60, changes: 2, reason }, "{event}");
            assert!(r.ctl.pending.is_empty());
            // Satisfies the usual pressure and edge checks beyond even
            // the power cooldown. Recovery must still require <24 ms.
            for i in 0..144 {
                r.push(if i % 2 == 0 { 21. } else { 29. }, 25.);
                assert_eq!(r.ctl.mode.preferred, 60, "{event} after {i}");
            }
            assert_eq!(r.ctl.mode.reason, 0);
            assert!(matches!(r.ctl.band, LoadBand::Recovering));
            r.load();
            assert_eq!(r.ctl.mode, Mode { preferred: 120, changes: 3, reason: 1 });
            assert!(matches!(r.ctl.band, LoadBand::Tracking));
        }
    }

    #[cfg(feature = "jitter-lab")]
    #[test]
    fn load_comparisons_are_inclusive_on_exit_and_strict_on_reentry() {
        // Use exact binary fractions in milliseconds, avoiding subtraction
        // of two large absolute timestamps right at a comparison boundary.
        let mut w = Window { count: WINDOW, ..Default::default() };
        for (p, g, expected) in [(26., 26., 4), (25.875, 26., 0), (26., 25.875, 0)] {
            w.intervals.fill((p, g));
            assert_eq!(w.action(true, false, 26., 26.), expected);
            assert_eq!(w.action(true, false, 29., 26.), 0);
        }
        for (p, g, expected) in [(24., 23., 0), (23., 24., 0), (23.875, 23.875, 1)] {
            for (i, pair) in w.intervals.iter_mut().enumerate() {
                *pair = (p + if i % 2 == 0 { 4. } else { -4. }, g);
            }
            assert_eq!(w.action(false, false, 26., 24.), expected);
            assert_eq!(w.action(false, false, 26., 26.), 1);
        }
    }

    #[cfg(feature = "jitter-lab")]
    #[test]
    fn load_recovery_blocks_a_single_bounce_but_allows_new_pressure() {
        // Characterize feedback from each requested rate. Do not infer
        // real-device exposure from this synthetic closed-loop stream.
        for (low, high, expected) in [(25.5, 26.1, 2), (23.8, 26.2, 4)] {
            let mut r = Rig::new();
            r.ctl = Control::lab(super::super::slot305::Arm::AutoLoad);
            let mut changed = Vec::new();
            for n in 1..=120 {
                let before = r.ctl.mode.preferred;
                let mean = if before == 60 { low } else { high };
                r.push(mean + if n % 2 == 1 { 4.2 } else { -4.2 }, mean);
                if before != r.ctl.mode.preferred {
                    changed.push((n, r.ctl.mode.reason));
                }
            }
            assert_eq!(changed, [(26, 1), (52, 4), (90, 1), (116, 4)][..expected]);
        }
    }

    #[test]
    fn steady_stream_and_isolated_miss_stay_coarse() {
        for fps in [60., 55., 48., 30., 24.] {
            let mut r = Rig::new();
            for i in 0..1200 {
                r.push(if i % 53 == 0 { 46. } else { 1000. / fps }, 1000. / fps);
            }
            assert_eq!(r.ctl.mode, Mode::default());
        }
    }
    #[test]
    fn rise_then_recovery_and_heavy_exit() {
        for (d, reason) in [(16.668, 2), (36.8, 4)] {
            let mut r = Rig::new();
            r.load();
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 120,
                    reason: 1,
                    changes: 1
                }
            );
            for _ in 0..100 {
                r.push(20.835, 20.835);
            }
            assert_eq!(r.ctl.mode.preferred, 120);
            for _ in 0..78 {
                r.push(d, d);
                if r.ctl.mode.preferred == 60 {
                    break;
                }
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    reason,
                    changes: 2
                }
            );
            for _ in 0..40 {
                r.push(d, d);
            }
            assert_eq!(r.ctl.mode.reason, 0);
            r.load();
            assert_eq!(r.ctl.mode.changes, 3);
        }
    }
    #[test]
    fn both_short_motifs_exit_and_raise_the_reentry_floor() {
        for pattern in [[2., 6., 4.], [3., 5., 4.]] {
            let mut r = Rig::new();
            r.load();
            for i in 0..8 {
                r.push(pattern[i % 3] * 4.167, 16.668);
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    reason: 3,
                    changes: 2
                }
            );
            for _ in 0..72 {
                r.push(16.668, 16.668);
            }
            for i in 0..160 {
                r.push([4., 5., 7., 4., 4., 4., 4., 4.][i % 8] * 4.167, 18.75);
            }
            assert_eq!(r.ctl.mode.preferred, 60);
            r.load();
            assert_eq!(r.ctl.mode.preferred, 120);
        }
    }
    #[test]
    fn isolated_pair_can_clear_but_dense_short_cluster_cannot() {
        let mut r = Rig::new();
        r.load();
        for d in [4., 3., 6., 3., 6., 4., 4., 5., 4., 5.] {
            r.push(d * 4.167, 18.8);
        }
        assert_eq!(r.ctl.mode.preferred, 120);
        for d in [3., 6., 3., 6., 3., 6.] {
            r.push(d * 4.167, 18.8);
        }
        assert_eq!((r.ctl.mode.preferred, r.ctl.mode.reason), (60, 3));
    }
    #[test]
    fn monitor_intermediate_grants_thermal_and_low_power() {
        for (tick, ok, reason, n) in [
            (12.501, true, 5, 3),
            (f64::NAN, true, 5, 1),
            (16.668, true, 5, 9),
            (8.334, false, 6, 1),
        ] {
            let mut r = Rig::new();
            r.load();
            for i in 0..n {
                r.tick(24., 24., tick, ok, false);
                if i + 1 < n {
                    assert_eq!(r.ctl.mode.preferred, 120);
                    assert!(r.ctl.pending.is_empty());
                }
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    reason,
                    changes: 2
                }
            );
            for _ in 0..98 {
                r.push(16.668, 16.668);
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    reason: 0,
                    changes: 2
                }
            );
            r.load();
            assert_eq!(r.ctl.mode.changes, 3);
        }
    }
    #[test]
    fn ramp_skips_ungranted_samples_and_allows_six_legacy_ticks() {
        let mut r = Rig::new();
        r.load();
        for tick in [16.668, 16.668, 16.668, 16.668, 16.668, 16.668, 12.501] {
            r.tick(8.334, 8.334, tick, true, false);
            assert!(r.ctl.pending.is_empty());
        }
        for _ in 0..40 {
            r.push(20., 20.);
        }
        assert_eq!((r.ctl.mode.preferred, r.ctl.mode.changes), (120, 1));
        for tick in [12.501, 8.334, 12.501, 8.334, 12.501] {
            r.tick(22., 22., tick, true, false);
        }
        assert_eq!(
            r.ctl.mode,
            Mode {
                preferred: 60,
                changes: 2,
                reason: 5
            }
        );
    }
    #[test]
    fn same_rate_reset_heat_or_nonsteady_grant_are_visible_and_recoverable() {
        let mut r = Rig::new();
        for (tick, power, reset, reason) in [
            (12.501, true, false, 5),
            (16.668, false, false, 6),
            (16.668, true, true, 7),
        ] {
            for _ in 0..4 {
                r.tick(22., 22., tick, power, reset);
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    changes: 0,
                    reason
                }
            );
        }
        for _ in 0..100 {
            r.push(16.668, 16.668);
        }
        assert_eq!(r.ctl.mode, Mode::default());
        r.load();
        assert_eq!(r.ctl.mode.changes, 1);
    }
    #[test]
    fn persistent_denial_increases_backoff_without_permanent_disable() {
        let mut r = Rig::new();
        for wait in [48, 96, 192, 1800, 1800] {
            r.load();
            for _ in 0..9 {
                r.tick(20., 20., 16.668, true, false);
            }
            assert_eq!(r.ctl.cooldown, wait);
            for _ in 0..=wait {
                r.push(16.668, 16.668);
            }
            assert_eq!(r.ctl.mode.reason, 0);
        }
        r.load();
        for _ in 0..30 {
            r.push(20., 20.);
        }
        assert_eq!(r.ctl.refused, 0);
    }
    #[test]
    fn reentry_floor_decays_on_clean_coarse_receipts() {
        let mut r = Rig::new();
        r.load();
        for d in [4., 3., 5., 4., 3., 5.] {
            r.push(d * 4.167, 18.8);
        }
        assert_eq!(r.ctl.mode.reason, 3);
        for i in 0..280 {
            r.push([4., 5., 7., 4., 4., 4.][i % 6] * 4.167, 19.3);
            if i < 230 {
                assert_eq!(r.ctl.mode.preferred, 60);
            }
        }
        assert_eq!(
            r.ctl.mode,
            Mode {
                preferred: 120,
                changes: 3,
                reason: 1
            }
        );
    }
    #[test]
    fn no_artificial_halving_of_80_and_no_extra_hold_during_transition() {
        use super::super::slot305::{Arm, Sample};
        for pref_hz in [60, 120] {
            for (hz, admitted) in [(120, 60), (80, 80), (60, 60), (48, 48), (40, 40), (30, 30)] {
                let mut last = None;
                let mut n = 0;
                let s = Sample {
                    arm: Arm::Auto,
                    pref_hz,
                    tick_ms: 1000. / hz as f64,
                    ..Default::default()
                };
                for i in 0..100 * hz {
                    let now = 960234.
                        + i as f64 / hz as f64
                        + if i % 2 == 0 { 0.00001 } else { -0.00001 };
                    if !s.skip(last, now) {
                        n += 1;
                        last = Some(now);
                    }
                }
                assert_eq!(n, admitted * 100);
                assert_eq!(s.hold(), pref_hz == 120 && hz == 120);
            }
        }
    }
    #[test]
    fn missing_or_old_receipt_releases_state() {
        for why in 0..5 {
            let mut r = Rig::new();
            r.load();
            match why {
                0 => r.ctl.update(8.334, None),
                1 => {
                    r.epoch = 2;
                    r.push(20., 20.);
                }
                2 => r.tick(20., 20., 8.334, true, true),
                3 => {
                    r.push(0., 25.);
                    r.push(0., 25.);
                    r.push(25., 25.);
                }
                _ => {
                    for _ in 0..=PENDING {
                        r.ctl.update(
                            8.334,
                            Some(Feedback {
                                epoch: 1,
                                power_ok: true,
                                reset: false,
                                receipt: Sample(None),
                            }),
                        )
                    }
                }
            }
            assert_eq!(
                r.ctl.mode,
                Mode {
                    preferred: 60,
                    reason: 7,
                    changes: 2
                }
            );
            assert!(r.ctl.pending.is_empty());
        }
    }
    #[test]
    fn no_out_of_order_or_future_receipts() {
        struct Stamp(Rc<Cell<Option<(f64, f64)>>>);
        impl Receipt for Stamp {
            fn times(&self) -> Option<(f64, f64)> {
                self.0.get()
            }
        }
        let mut ctl = Control::<Stamp>::new();
        let first = Rc::new(Cell::new(None));
        for receipt in [
            Stamp(first.clone()),
            Stamp(Rc::new(Cell::new(Some((1.1, 1.1))))),
            Stamp(Rc::new(Cell::new(Some((1.2, 1.2))))),
        ] {
            ctl.update(
                16.668,
                Some(Feedback {
                    epoch: 7,
                    reset: false,
                    power_ok: true,
                    receipt,
                }),
            );
        }
        assert!(ctl.window.last.is_none());
        assert_eq!(ctl.pending.len(), 3);
        ctl.update(
            16.668,
            Some(Feedback {
                epoch: 8,
                reset: false,
                power_ok: true,
                receipt: Stamp(first.clone()),
            }),
        );
        first.set(Some((1., 1.)));
        assert!(ctl.pending.is_empty());
        assert!(ctl.window.last.is_none());
    }
    #[test]
    fn downshift_tails_do_not_erase_a_valid_exit_or_multiply_backoff() {
        for (code, rest) in [(2,36),(3,72),(4,36),(6,96),(7,36)] {
            let mut r = Rig::new();
            r.load();
            r.ctl.refused = 4;
            r.ctl.change(code);
            for tick in [8.334,8.334,12.501,8.334,12.501,12.501] {
                r.tick(22.,22.,tick,true,false);
                assert_eq!(r.ctl.mode,Mode{preferred:60,changes:2,reason:code});
                assert_eq!(r.ctl.cooldown,rest);
                assert!(r.ctl.pending.is_empty());
            }
            r.tick(22.,22.,12.501,true,false);
            assert_eq!(r.ctl.mode.reason,5);
            assert_eq!(r.ctl.cooldown,1800);
        }
    }

    #[test]
    fn baseline_ends_tail_grace_and_an_invalid_grant_is_never_excused() {
        for end in [16.668,6.99,30.,f64::NAN] {
            let mut r = Rig::new();
            r.load();
            r.ctl.change(3);
            r.tick(22.,22.,8.334,true,false);
            assert_eq!(r.ctl.mode.reason,3);
            r.tick(22.,22.,end,true,false);
            assert_eq!(r.ctl.mode.reason,if end==16.668 {3} else {5});
            r.tick(22.,22.,12.501,true,false);
            assert_eq!(r.ctl.mode.reason,5);
        }
    }
}
