//! Explicit Arc07 check using the original timer and presentation path of the A1 host.
use super::{Action, Client};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq)]
enum State {
    Menu,
    Flying,
    Paused,
}
use Action::{Aircraft, Flyout, Home, Pause, Period, Reset, Start};
use State::{Flying, Menu, Paused};

// One action per transition. Leave the host in charge of the timer.
// Static views may draw exactly once. Each flight has its own progress gate.
const PLAN: &[(Action, State, u64)] = &[
    (Aircraft(0), Menu, 650),
    (Start, Flying, 4800),
    (Pause, Paused, 650),
    (Flyout(2), Paused, 550),
    (Reset, Flying, 3200),
    (Pause, Paused, 500),
    (Reset, Flying, 3200),
    (Pause, Paused, 900),
    (Reset, Flying, 3200),
    (Reset, Flying, 3200),
    (Pause, Paused, 800),
    (Pause, Flying, 2500),
    (Home, Menu, 800),
    (Start, Flying, 3200),
    (Home, Menu, 800),
    (Period(3), Menu, 600),
    (Start, Flying, 3500),
    (Pause, Paused, 600),
    (Reset, Flying, 3100),
    (Home, Menu, 700),
    (Period(1), Menu, 600),
    (Start, Flying, 3500),
    (Pause, Paused, 600),
    (Reset, Flying, 3100),
    (Home, Menu, 700),
];

pub(super) struct Check {
    index: usize,
    started: Option<Instant>,
    since: Instant,
    prior: u64,
    shown: u64,
    last_shown: u64,
    last_present: Instant,
    original_period: u8,
    #[cfg(target_os = "ios")]
    thermal_start: Instant,
    #[cfg(target_os = "ios")]
    thermal_next_ms: u128,
}

impl Check {
    pub(super) fn new(args: &[String]) -> Option<Self> {
        if !args.iter().any(|a| a == "--check-reflight") {
            return None;
        }
        // This host accepts the shared display-link label and keeps its timer.
        // The check has no alternate aircraft, route, RT or quality path.
        let mut args = args.iter().skip(1).map(String::as_str);
        let (mut check, mut quality, mut label) = (false, false, false);
        while let Some(arg) = args.next() {
            match arg {
                "--check-reflight" if !check => check = true,
                "--quality" if !quality && args.next() == Some("1") => quality = true,
                "--scene-display-link" if !label => label = true,
                _ => {
                    eprintln!("SkyArc reflight SKIP conflicting launch mode");
                    return None;
                }
            }
        }
        if !check {
            return None;
        }
        let now = Instant::now();
        eprintln!("SkyArc reflight waiting for Arc07 menu");
        Some(Self {
            index: 0,
            started: None,
            since: now,
            prior: 0,
            shown: 0,
            last_shown: 0,
            last_present: now,
            original_period: 0,
            #[cfg(target_os = "ios")]
            thermal_start: now,
            #[cfg(target_os = "ios")]
            thermal_next_ms: 0,
        })
    }

    fn fail(&self, c: &mut Client, reason: &str) -> bool {
        eprintln!(
            "SkyArc reflight FAIL stage={} reason={reason} ms={} completed={} pending={} presented={} errors={}",
            self.index + 1, self.since.elapsed().as_millis(), c.gpu.completed_frames(),
            c.gpu.pending_frames(), c.gpu.presented_frames(), c.gpu.submission_errors()
        );
        c.action(Home);
        if self.started.is_some() {
            c.action(Period(self.original_period));
        }
        false
    }

    pub(super) fn step(&mut self, c: &mut Client) -> bool {
        let now = Instant::now();
        // The explicit iOS diagnostic runs outside Trial, including while
        // loading or paused. Check real elapsed time before advancing its plan.
        #[cfg(target_os = "ios")]
        {
            let elapsed_ms = now.duration_since(self.thermal_start).as_millis();
            if elapsed_ms >= self.thermal_next_ms {
                use objc::{
                    class, msg_send,
                    runtime::{Object, BOOL, NO},
                    sel, sel_impl,
                };
                // Never fabricate samples for missed slots on a blocked UI thread.
                self.thermal_next_ms = (elapsed_ms / 500 + 1) * 500;
                let (thermal, low_power): (isize, i8) = unsafe {
                    let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                    if info.is_null() {
                        (-1, -1)
                    } else {
                        let state: isize = msg_send![info, thermalState];
                        let low: BOOL = msg_send![info, isLowPowerModeEnabled];
                        (state, (low != NO) as i8)
                    }
                };
                eprintln!("V3 reflight sample stage={} elapsed_ms={elapsed_ms} thermal={thermal} low_power={low_power}", self.index + 1);
                if !(0..=1).contains(&thermal) {
                    // The caller parks the timer on every terminal result.
                    return self.fail(
                        c,
                        if thermal >= 2 {
                            "thermal"
                        } else {
                            "thermal-invalid"
                        },
                    );
                }
            }
        }
        if c.gpu.failed || c.gpu.submission_errors() != 0 {
            return self.fail(c, "gpu");
        }
        if c.gpu.ready() && (!c.rt || !c.gpu.supports_rt() || c.ui.quality != 1) {
            return self.fail(c, "hardware-rt-or-quality");
        }
        if c.ui.arc49
            || c.ui.drone
            || c.session
                .as_ref()
                .is_some_and(|s| s.is_arc49() || s.is_quad())
        {
            return self.fail(c, "aircraft");
        }
        let completed = c.gpu.completed_frames();
        let shown = c.gpu.presented_frames();
        let elapsed = now - self.since;
        if let Some(start) = self.started {
            let (action, expected, ms) = PLAN[self.index];
            let state_ok = match expected {
                Menu => c.ui.mode == 0 && c.session.is_none(),
                Flying | Paused => {
                    c.ui.mode == 2 && c.session.is_some() && c.ui.paused == (expected == Paused)
                }
            };
            if !state_ok {
                return self.fail(c, "unexpected-state");
            }
            if now - start > Duration::from_secs(55) || elapsed > Duration::from_millis(ms + 4000) {
                return self.fail(c, "timeout");
            }
            if shown != self.last_shown {
                self.last_shown = shown;
                self.last_present = now;
            }
            let done = completed.saturating_sub(self.prior);
            let presented = shown.saturating_sub(self.shown);
            let progress = if expected == Flying {
                done >= 24 && presented >= 20 && now - self.last_present < Duration::from_secs(1)
            } else {
                done >= 1 && presented >= 1 && !c.dirty && !c.redraw
            };
            if elapsed < Duration::from_millis(ms) || !progress {
                return true;
            }
            eprintln!(
                "SkyArc reflight end stage={} action={action:?} period={} ms={} completed={done} presented={presented} clock=timer",
                self.index + 1, c.ui.period, elapsed.as_millis()
            );
            self.index += 1;
            if self.index == PLAN.len() {
                eprintln!("SkyArc reflight PASS aircraft=Arc07 stages={} ms={} completed={completed} presented={shown} errors=0",
                    PLAN.len(), (now - start).as_millis());
                return false;
            }
        } else {
            if elapsed > Duration::from_secs(55) {
                return self.fail(c, "loading");
            }
            if !c.gpu.ready() || c.ui.loading || c.dirty || c.redraw {
                return true;
            }
            if c.ui.mode != 0 || c.session.is_some() {
                return self.fail(c, "missing-menu");
            }
            self.original_period = c.ui.period;
            self.started = Some(now);
        }

        // Retire all earlier submissions before crediting this action. No CPU wait.
        self.prior = completed + c.gpu.pending_frames();
        self.shown = c.gpu.begin_reflight_stage();
        self.last_shown = self.shown;
        self.since = now;
        self.last_present = now;
        let action = PLAN[self.index].0;
        eprintln!(
            "SkyArc reflight begin stage={} action={action:?} completed={completed} presented={}",
            self.index + 1,
            self.shown
        );
        c.action(action);
        if self.index + 1 == PLAN.len() {
            c.action(Period(self.original_period));
        }
        true
    }
}
