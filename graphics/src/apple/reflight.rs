//! Explicit USB check using the normal menu, flight clock and presentation path.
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

// One action per transition. Leave the host in charge of link stop/start.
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
    #[cfg(all(feature = "moire-dev", target_os = "macos"))]
    (Period(2), Menu, 600),
    #[cfg(all(feature = "moire-dev", target_os = "macos"))]
    (Start, Flying, 3500),
    #[cfg(all(feature = "moire-dev", target_os = "macos"))]
    (Pause, Paused, 600),
    #[cfg(all(feature = "moire-dev", target_os = "macos"))]
    (Reset, Flying, 3100),
    #[cfg(all(feature = "moire-dev", target_os = "macos"))]
    (Home, Menu, 700),
    (Period(1), Menu, 600),
    (Start, Flying, 3500),
    (Pause, Paused, 600),
    (Reset, Flying, 3100),
    (Home, Menu, 700),
];

// Explicit capture only. Change the period in flight, preserve the paused
// session and use the normal same-scene Reset independently in all three.
const DUSK_ARG: &str = "--reflight-dusk";
const DUSK_PLAN: &[(Action, State, u64)] = &[
    (Aircraft(0), Menu, 650),
    (Start, Flying, 3800),
    (Period(1), Flying, 3500),
    (Pause, Paused, 750),
    (Pause, Flying, 3000),
    (Reset, Flying, 3400),
    (Period(2), Flying, 3500),
    (Reset, Flying, 3400),
    (Period(0), Flying, 3700),
    (Reset, Flying, 3500),
    (Home, Menu, 800),
];

// An explicit recorder for the ordinary iOS route. Never make this a
// Trial or a scripted clock. Reject mixed launches before opening a window.
pub(super) fn capture(args: &[String]) -> Result<Option<&str>, ()> {
    if !args.iter().any(|s| s.starts_with("--capture-reflight") || s.starts_with(DUSK_ARG)) {
        return Ok(None);
    }
    if cfg!(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab"))) {
        let args = match args {
            [base @ .., flag] if flag == DUSK_ARG => {
                if option_env!("SKYARC_APPLE_BUILD") != Some("372") || !cfg!(skyarc_autolink) {
                    return Err(());
                }
                base
            },
            _ => args,
        };
        if let [_, q, one, link, check, capture, label] = args {
            if q == "--quality" && one == "1" && link == "--scene-display-link"
                && check == "--check-reflight" && capture == "--capture-reflight"
                && (1..=48).contains(&label.len()) && !label.starts_with('-')
                && label.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            {
                return Ok(Some(label));
            }
        }
    }
    Err(())
}

pub(super) struct Check {
    dusk: bool,
    index: usize,
    started: Option<Instant>,
    since: Instant,
    prior: u64,
    shown: u64,
    last_shown: u64,
    last_present: Instant,
    original_period: u8,
}

impl Check {
    pub(super) fn new(args: &[String]) -> Option<Self> {
        if !args.iter().any(|a| a == "--check-reflight") {
            return None;
        }
        if args.iter().any(|a| {
            matches!(
                a.as_str(),
                "--duo"
                    | "--verify"
                    | "--verify-tour"
                    | "--map"
                    | "--fly"
                    | "--drone"
                    | "--arc49"
                    | "--cold"
            )
        }) {
            eprintln!("SkyArc reflight SKIP conflicting launch mode");
            return None;
        }
        let dusk = args.last().is_some_and(|a| a == DUSK_ARG);
        if dusk && !matches!(capture(args), Ok(Some(_))) { return None; }
        let now = Instant::now();
        eprintln!("SkyArc reflight waiting for Arc07 menu");
        Some(Self {
            dusk,
            index: 0,
            started: None,
            since: now,
            prior: 0,
            shown: 0,
            last_shown: 0,
            last_present: now,
            original_period: 0,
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
        c.cadence.finish_reflight(false);
        false
    }

    #[cfg(skyarc_autolink)]
    pub(super) fn dusk_capture(&self) -> bool { self.dusk }

    pub(super) fn step(&mut self, c: &mut Client) -> bool {
        let plan = if self.dusk { DUSK_PLAN } else { PLAN };
        let now = Instant::now();
        if c.gpu.failed || c.gpu.submission_errors() != 0 {
            return self.fail(c, "gpu");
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
            let (action, expected, ms) = plan[self.index];
            let state_ok = match expected {
                Menu => c.ui.mode == 0 && c.session.is_none(),
                Flying | Paused => {
                    c.ui.mode == 2 && c.session.is_some() && c.ui.paused == (expected == Paused)
                }
            };
            if !state_ok {
                return self.fail(c, "unexpected-state");
            }
            let budget = if cfg!(all(feature = "moire-dev", target_os = "macos")) {
                plan.iter().map(|&(_, _, ms)| ms).sum::<u64>() + 9000
            } else { 55_000 };
            if now - start > Duration::from_millis(budget) || elapsed > Duration::from_millis(ms + 4000) {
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
                done >= 1 && !c.dirty && !c.redraw
            };
            if elapsed < Duration::from_millis(ms) || !progress {
                return true;
            }
            eprintln!(
                "SkyArc reflight end stage={} action={action:?} period={} ms={} completed={done} presented={presented} can_link={}",
                self.index + 1, c.ui.period, elapsed.as_millis(), c.can_link()
            );
            #[cfg(skyarc_t2)]
            {
                let (submitted, resets) = std::mem::take(&mut c.gpu.reflight_temporal);
                eprintln!("SkyArc T2 check stage={} period={} temporal={submitted} resets={resets}",
                    self.index + 1, c.ui.period);
            }
            self.index += 1;
            if self.index == plan.len() {
                eprintln!("SkyArc reflight PASS aircraft=Arc07 stages={} ms={} completed={completed} presented={shown} errors=0",
                    plan.len(), (now - start).as_millis());
                c.cadence.finish_reflight(true);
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
            if self.dusk && (c.ui.period != 0 || !c.cadence.capturing_reflight()) {
                return self.fail(c, "dusk-capture");
            }
            self.original_period = c.ui.period;
            self.started = Some(now);
        }

        // Retire all earlier submissions before crediting this action. No CPU wait.
        self.prior = completed + c.gpu.pending_frames();
        self.shown = shown;
        self.last_shown = shown;
        self.since = now;
        self.last_present = now;
        let (action, state, _) = plan[self.index];
        c.cadence.reflight_stage(if state == Flying { (self.index + 1) as u8 } else { 0 });
        eprintln!("SkyArc reflight begin stage={} action={action:?} completed={completed} presented={shown}", self.index + 1);
        c.action(action);
        if self.index + 1 == plan.len() {
            c.action(Period(self.original_period));
        }
        true
    }
}

// Standalone layer exercises the same client actions and GPU work without
// a window. Count completed submissions, never infer onscreen presentation.
#[cfg(all(test, feature = "moire-dev", target_os = "macos", skyarc_t2))]
#[test]
#[ignore = "Mac Arc07 hardware RT, MetalFX Temporal, isolated HOME"]
fn detached_reflight_305() {
    use objc::rc::autoreleasepool;
    assert!(super::t2::configured());
    autoreleasepool(|| {
        let layer = metal::MetalLayer::new();
        layer.set_opaque(true);
        let mut c = Client::new(layer, 2.);
        assert!(c.trial.is_none() && c.session.is_none());
        let tick = |c: &mut Client| autoreleasepool(|| c.tick(1426.5, 1003.5, 2., None));
        let loading = Instant::now();
        while !c.gpu.ready() || c.ui.loading || c.dirty || c.redraw {
            assert!(!c.gpu.failed && loading.elapsed().as_secs() < 80);
            tick(&mut c);
            c.gpu.drain();
            std::thread::park_timeout(Duration::from_millis(5));
        }
        c.gpu.poll();
        assert!(c.gpu.supports_rt() && c.rt && c.ui.quality == 1);
        let mut legs = 0;
        let mut restarts = 0;
        let mut periods = [false; 4];
        for (stage, &(action, state, _)) in PLAN.iter().enumerate() {
            let before = c.gpu.completed_frames();
            c.action(action);
            assert!(!c.ui.arc49 && !c.ui.drone);
            assert_eq!(c.session.is_some(), state != Menu);
            assert_eq!(c.ui.paused, state == Paused);
            let flight = state == Flying;
            let count = if flight { 36 } else { 1 };
            let mut resets = 0;
            let mut first = 0;
            let mut last = 0;
            for k in 0..count {
                if k % 3 == 0 { c.gpu.drain(); }
                assert!(tick(&mut c), "stage {stage} frame {k}");
                assert_eq!(c.can_link(), flight);
                let temporal = c.gpu.checked_temporal();
                assert_eq!(temporal.is_some(), flight, "stage {stage} frame {k}");
                if let Some(reset) = temporal {
                    let session = c.session.as_ref().unwrap();
                    assert!(session.live && !session.is_arc49() && !session.is_quad());
                    last = session.cur().tick;
                    if k == 0 {
                        assert!(reset, "stale history at stage {stage}");
                        first = last;
                    }
                    resets += usize::from(reset);
                }
            }
            c.gpu.drain();
            c.gpu.poll();
            assert_eq!(c.gpu.pending_frames(), 0);
            assert_eq!(c.gpu.submission_errors(), 0);
            assert_eq!(c.gpu.presented_frames(), 0);
            let completed = c.gpu.completed_frames() - before;
            assert_eq!(completed, count);
            if flight {
                assert!(last > first && resets <= 3, "no sustained motion at stage {stage}");
                periods[c.ui.period as usize] = true;
                legs += 1;
                restarts += usize::from(action == Reset);
            }
            eprintln!("305 detached stage={} action={action:?} period={} completed={completed} resets={resets} from={first} to={last}",stage+1,c.ui.period);
        }
        assert_eq!((legs, restarts, periods), (13, 7, [true; 4]));
        assert!(c.session.is_none() && c.ui.mode == 0);
    });
}

// The flight clock and HUD run normally. This test only exercises submission
// and completion. An unhosted CAMetalLayer cannot measure display cadence.
#[cfg(all(test, feature = "moire-dev", target_os = "macos", skyarc_t2))]
#[test]
#[ignore = "Mac Arc07 hardware RT, MetalFX Temporal, isolated HOME"]
fn detached_coast_305() {
    use objc::rc::autoreleasepool;
    let period = std::env::var("SKYARC_COAST_PERIOD").unwrap();
    let args = ["--duo", "coast", "--only-period", &period, "--run", "native305"]
        .map(str::to_owned);
    assert!(super::t2::configured());
    autoreleasepool(|| {
        let layer = metal::MetalLayer::new();
        layer.set_opaque(true);
        let mut c = Client::new(layer, 2.);
        assert!(c.session.is_none() && c.trial.is_none());
        c.trial = Some(super::trial::Trial::new(&args).unwrap());
        c.action(Start);
        let start = Instant::now();
        let interval = Duration::from_secs_f64(1. / 60.);
        let mut deadline = start;
        let mut temporal = 0;
        let mut resets = 0;
        while c.trial.is_some() {
            assert!(start.elapsed().as_secs() < 110 && !c.gpu.failed);
            let ok = autoreleasepool(|| c.tick(1426.5, 1003.5, 2., None));
            if ok && c.gpu.ready() {
                if let Some(reset) = c.gpu.checked_temporal() {
                    assert!(c.rt && c.ui.quality == 1 && c.gpu.supports_rt());
                    let s = c.session.as_ref().unwrap();
                    assert!(s.live && !s.is_arc49() && !s.is_quad());
                    if reset {
                        eprintln!("305 temporal reset at frame={temporal} tick={}", s.cur().tick);
                    }
                    temporal += 1;
                    resets += usize::from(reset);
                }
            }
            // Keep the base RT path active through entry into the measured
            // leg. A late pair may replace it without invalidating T2 history.
            if ok && temporal == 180 && std::env::var_os("SKYARC_HOLD_CLEAR").is_some() {
                c.gpu.foreground(true);
                eprintln!("305 released clear worker after {temporal} submissions");
            }
            // Trial::observe anchors its clock on first submission. Wait one
            // display period from that anchor to avoid replaying the same
            // 120 Hz simulation tick after a slow first frame. Never burst.
            let now = Instant::now();
            if ok && temporal == 1 { deadline = now; }
            deadline += interval;
            while deadline <= now { deadline += interval; }
            std::thread::park_timeout(deadline.saturating_duration_since(Instant::now()));
        }
        c.gpu.drain();
        c.gpu.poll();
        assert_eq!(c.gpu.pending_frames(), 0);
        assert_eq!(c.gpu.submission_errors(), 0);
        assert_eq!(c.gpu.presented_frames(), 0);
        assert!(c.session.is_none() && c.ui.mode == 0);
        assert!(temporal > 120 && resets == 1);
        eprintln!("305 detached coast period={period} temporal={temporal} resets={resets} completed={}", c.gpu.completed_frames());
    });
}
