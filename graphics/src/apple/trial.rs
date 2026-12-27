//! Opt-in phone trial. Timing never reads pixels or waits for the GPU.
//! Pictures are taken on a separate pass, after the stream has settled.
use super::{
    pipeline::COLOR,
    render::{texture, View},
    route::{self, nora, LEGS},
};
use crate::session::Session;
use block2::RcBlock;
use metal::*;
use objc::{class, msg_send, runtime::Object, sel, sel_impl};
use std::{
    fs,
    io::{self, Write},
    path::PathBuf,
    sync::{atomic::{AtomicU64, Ordering}, Arc, Mutex},
    time::{Duration, Instant},
};

// A01–A08 are a separate photo series. Label, period, live demo, physics tick,
// and an airframe-local camera position (None uses the actual cockpit camera).
const AIRFRAME_SHOTS: [(&str, u8, usize, u32, Option<[f32; 3]>); 8] = [
    ("Arc49 front", 0, 13, 90, Some([-16., 8., -18.])),
    ("Arc49 dorsal", 0, 13, 90, Some([12., 14., 16.])),
    ("Arc49 belly", 0, 10, 90, Some([-12., -12., 16.])),
    ("Arc49 runway", 0, 1, 120, Some([-21., 1.1, -6.])),
    ("Arc49 cockpit", 0, 13, 90, None),
    ("Arc49 dusk", 1, 1, 120, Some([16., 4., 13.])),
    ("Arc49 twilight", 2, 11, 180, Some([-10., 6., 17.])),
    ("Arc49 night", 3, 11, 180, Some([7., 3.4, 16.])),
];

#[derive(Clone, Copy, Default)]
struct Stamp {
    present: Option<f64>,
    gpu: Option<(f64, f64, isize)>,
}
struct Row {
    rim_actual: &'static str,
    prefix: String,
    sample218: (super::lab218::Stats, (u32,u64,bool)),
    stamp: Arc<Mutex<Stamp>>,
    actual: (&'static str, u8, u8, i64, i64, i64),
}
const UNOBSERVED: (&str, u8, u8, i64, i64, i64) = ("", 0, 0, -1, -1, -1);
const LOST_FOR: Duration = Duration::from_secs(2);

fn valid_label(s: &str) -> bool {
    !s.is_empty() && s.len() <= 48
        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
        && !s.starts_with('-')
}

// The three live routes deliberately accept no photo, stage, aircraft,
// quality, weather or RT overrides. Check the entire argv before creating
// any output. The executable name, if supplied, is not part of the options.
fn live_args(args: &[String]) -> Option<(&str, u8, &str, bool, Option<u8>)> {
    let mut it = args.iter().map(String::as_str).peekable();
    if it.peek().is_some_and(|s| !s.starts_with('-')) {
        it.next();
    }
    let (mut mode, mut period, mut label) = (None, None, None);
    let (mut balanced, mut link, mut control, mut experiment) = (false, false, false, false);
    let mut block = None;
    while let Some(key) = it.next() {
        match key {
            "--duo" if mode.is_none() => {
                mode = Some(match it.next()? {
                    m @ ("timing" | "coast" | "nora") => m,
                    _ => return None,
                });
            }
            "--only-period" if period.is_none() => {
                period = Some(match it.next()? {
                    "0" => 0, "1" => 1, "2" => 2, "3" => 3,
                    _ => return None,
                });
            }
            "--run" if label.is_none() => label = Some(it.next().filter(|s| valid_label(s))?),
            "--quality" if !balanced && it.next()? == "1" => balanced = true,
            "--scene-display-link" if !link => link = true,
            "--v3-block" if block.is_none() => {
                block = Some(match it.next()? {
                    "1" => 1, "2" => 2, "3" => 3, "4" => 4, "5" => 5,
                    _ => return None,
                });
            }
            "--v3-no-t2" if !control => control = true,
            "--experiment218" if !experiment && it.next()? == "A" => experiment = true,
            _ => return None,
        }
    }
    if block.is_some() && (mode? != "timing" || period? > 1 || experiment || control) {
        return None;
    }
    (balanced && link).then_some((mode?, period?, label?, control, block))
}

#[test]
fn live_options_are_explicit_and_unambiguous() {
    let args = |s: &str| s.split_ascii_whitespace().map(str::to_owned).collect::<Vec<_>>();
    for mode in ["timing", "coast", "nora"] {
        for period in 0..=3 {
            let base = format!("SkyArc --quality 1 --duo {mode} --only-period {period} --run T-1 --scene-display-link");
            let valid = args(&base);
            assert_eq!(live_args(&valid), Some((mode, period, "T-1", false, None)));
            for i in 1..valid.len() {
                let mut missing = valid.clone();
                missing.remove(i);
                assert!(live_args(&missing).is_none());
            }
            let forced = args(&format!("{base} --experiment218 A --v3-no-t2"));
            assert_eq!(live_args(&forced), Some((mode, period, "T-1", true, None)));
            for extra in ["--duo timing", "--only-period 0", "--only-shot 2", "--photo-weather 1",
                "--quality 1", "--scene-display-link", "--run T-2", "--experiment218 SEA",
                "--rt-off", "--v3-no-t2 --v3-no-t2", "--unrecognized"] {
                assert!(live_args(&args(&format!("{base} {extra}"))).is_none());
            }
            for invalid in ["--quality 2", "--only-period 4", "--duo stages", "--run ../T"] {
                let key = invalid.split_once(' ').unwrap().0;
                let mut wrong = valid.clone();
                let i = wrong.iter().position(|v| v == key).unwrap();
                wrong[i+1] = invalid.split_once(' ').unwrap().1.into();
                assert!(live_args(&wrong).is_none());
            }
        }
    }
}

struct TimingBlock {
    number: u8,
    line: String,
}

fn survey_warm(block: Option<u8>, cursor: usize, i: usize) -> f32 {
    // Only B1 block 2 starts inside the continuous five-leg sweep.
    // Keep leg 4 at t=-2 (route time 21 s) until the first commit.
    if block == Some(2) && cursor == 0 && i == 3 { 2. } else { route::warm(i) }
}

// Select only from a complete, unfiltered period. Reject a changed route
// instead of issuing a B1 receipt for a different schedule.
fn select_block(order: &mut Vec<usize>, period: u8, block: u8, label: &str) -> Option<TimingBlock> {
    let base = usize::from(period) * LEGS.len();
    if period > 1 || LEGS.len() != 14 || !order.iter().copied().eq(base..base + 14) {
        return None;
    }
    let (range, duration_ms) = match block {
        1 => (0..3, 25_000),
        2 => (3..6, 22_000),
        3 => (6..9, 23_000),
        4 => (9..12, 21_000),
        5 => (12..14, 21_000),
        _ => return None,
    };
    let legs = order.get(range)?;
    let seconds: f32 = legs.iter().enumerate().map(|(cursor, &n)| {
        let i = n % LEGS.len();
        survey_warm(Some(block), cursor, i) + LEGS[i].seconds
    }).sum();
    if seconds * 1000. != duration_ms as f32 { return None; }
    let first = *legs.first()? + 1;
    let last = *legs.last()? + 1;
    let line = format!("V3BLOCK plan=B1 run={label} period={period} block={block} first={first} last={last} duration_ms={duration_ms}");
    *order = legs.to_vec();
    Some(TimingBlock { number: block, line })
}

#[test]
fn b1_requires_one_complete_timing_command() {
    let args = |s: &str| s.split_ascii_whitespace().map(str::to_owned).collect::<Vec<_>>();
    let base = "--quality 1 --scene-display-link --duo timing --only-period 1 --run B1-check";
    let full = format!("{base} --v3-block 2");
    let valid = args(&full);
    assert!(live_args(&valid).is_some());
    for i in 0..valid.len() {
        let mut missing = valid.clone();
        missing.remove(i);
        assert!(live_args(&missing).is_none());
    }
    for extra in ["--experiment218 A", "--v3-no-t2", "--v3-block 1", "--run again",
        "--scene-display-link", "--quality 1", "--duo timing", "--only-period 0",
        "--only-shot 4", "--rt-off", "--arc49", "--unknown"] {
        assert!(live_args(&args(&format!("{full} {extra}"))).is_none());
        assert!(live_args(&args(&format!("{extra} {full}"))).is_none());
    }
    for bad in ["--v3-block", "--v3-block=1", "--v3-block 0", "--v3-block 6",
        "--v3-block +2", "--v3-block 02", "--v3-block 2.0", "--v3-block 1 2"] {
        assert!(live_args(&args(&format!("{base} {bad}"))).is_none());
    }
    for (key, bad) in [("timing", "coast"), ("timing", "nora"), ("timing", "photos"),
        ("period 1", "period 2"), ("period 1", "period 3"), ("B1-check", "../bad")] {
        assert!(live_args(&args(&full.replace(key, bad))).is_none());
    }
}

#[test]
fn b1_keeps_route_numbers_receipts_and_leads() {
    for period in 0..=1u8 {
        let base = usize::from(period) * 14;
        for (block, start, end, ms) in [(1, 1, 3, 25000), (2, 4, 6, 22000),
            (3, 7, 9, 23000), (4, 10, 12, 21000), (5, 13, 14, 21000)] {
            let cmd = format!("SkyArc --v3-block {block} --duo timing --quality 1 --scene-display-link --run check --only-period {period}");
            let args = cmd.split_ascii_whitespace().map(str::to_owned).collect::<Vec<_>>();
            assert_eq!(live_args(&args), Some(("timing", period, "check", false, Some(block))));
            let mut order: Vec<_> = (base..base + 14).collect();
            let plan = select_block(&mut order, period, block, "check").unwrap();
            let (first, last) = (base + start, base + end);
            assert_eq!(plan.number, block);
            assert_eq!(plan.line, format!("V3BLOCK plan=B1 run=check period={period} block={block} first={first} last={last} duration_ms={ms}"));
            assert!(order.iter().copied().eq(first - 1..last));
            for (cursor, &n) in order.iter().enumerate() {
                let i = n % 14;
                assert_eq!(survey_warm(Some(block), cursor, i), if cursor == 0 { 2. } else { route::warm(i) });
            }
        }
    }
    assert_eq!(route::start(3) - survey_warm(Some(2), 0, 3), 21.);
    assert_eq!(survey_warm(None, 0, 3), 0.);
    assert_eq!(survey_warm(Some(2), 1, 3), 0.);
    let mut order: Vec<_> = (0..14).collect();
    assert!(select_block(&mut order, 0, 6, "check").is_none());
    assert!(select_block(&mut order, 1, 2, "check").is_none());
    order.swap(0, 1);
    assert!(select_block(&mut order, 0, 2, "check").is_none());
    order.pop();
    assert!(select_block(&mut order, 0, 2, "check").is_none());
}

pub(super) struct Trial {
    block: Option<TimingBlock>,
    pub(super) rim_actual: &'static str,
    pub(super) actual: (&'static str, u8, u8, i64, i64, i64),
    #[cfg(skyarc_t2)]
    temporal: (usize, usize),
    pub photos: bool,
    nora: Option<u8>,
    coast: bool,
    live: bool,
    pub(super) control: bool,
    mode: String,
    aircraft: &'static str,
    leg_offset: f32,
    started: Option<Instant>,
    last_shown_ns: Arc<AtomicU64>,
    first_rejection: Option<Instant>,
    #[cfg(skyarc_t2)]
    fallback_since: Option<Instant>,
    reason: &'static str,
    sealed: bool,
    heat_log: Vec<(f64, isize, i8)>,
    nora_throttle: f64,
    pub nora_stats: (u32, u64, bool),
    pub sample218: super::lab218::Stats,
    telemetry: Vec<String>,
    airframe: bool,
    photo_weather: u8,
    pub diagnostic: bool,
    pub full_mirror: bool,
    pub mist_test: super::scene::MistTest,
    initialized: bool,
    repeat: usize,
    path: PathBuf,
    order: Vec<usize>,
    cursor: usize,
    epoch: Option<Instant>,
    end: Option<Instant>,
    pub period: u8,
    pub pose: route::Pose,
    frames: Vec<Row>,
    cold_photo: Option<Row>,
    id: usize,
    local: f32,
    pub cpu: Instant,
    pub hud: f64,
    pub enc: f64,
    pub wait: f64,
    rejected: u32,
    interrupted: bool,
    picture: Option<Texture>,
    thermal: (isize, i8),
    checked: Option<Instant>,
}
// Live trials start their wall-clock epoch at the first submitted frame. Stay on
// the timer until then, including after a rejected drawable. The first link
// callback will anchor motion after startup instead of before its expensive
// initialization. Other timed trials do not replace their start time.
fn ready_for_link(live: bool, submitted: bool) -> bool {
    !live || submitted
}

#[cfg(test)]
#[test]
fn live_routes_anchor_after_first_submission_even_after_a_retry() {
    let mut timeline = super::pacing::Timeline::default();
    let start = Instant::now();
    assert!(ready_for_link(false, false));
    // A rejected first attempt, then a 60 ms initialization on the timer.
    for ms in [0, 16] {
        let target = ready_for_link(true, false).then_some(3.0);
        assert_eq!(target, None);
        timeline.step(start + Duration::from_millis(ms), Duration::from_millis(16), target);
    }
    let epoch = start + Duration::from_millis(76);
    let at = epoch + Duration::from_millis(17);
    let target = ready_for_link(true, true).then_some(3.1);
    assert!(target.is_some());
    let (_, first) = timeline.step(at, Duration::from_millis(77), target);
    assert_eq!(first.checked_duration_since(epoch), Some(Duration::from_millis(17)));
    let (_, next) = timeline.step(at + Duration::from_millis(15), Duration::from_millis(15), Some(3.116));
    assert_eq!(next.checked_duration_since(first), Some(Duration::from_millis(16)));
}

impl Trial {
    // Only real-time, non-photographic runs allow the FP16 target.
    // The older photo path copies BGRA without conversion.
    #[cfg(skyarc_t2)]
    pub(super) fn live_timing(&self) -> bool {
        self.live && !self.photos && !self.diagnostic
    }
    #[cfg(skyarc_t2)]
    pub(super) fn record_temporal(&mut self, reset: bool) {
        debug_assert!(self.live_timing());
        self.temporal.0 += 1;
        self.temporal.1 += usize::from(reset);
    }
    pub(super) fn can_link(&self) -> bool {
        !self.photos && !self.diagnostic && self.end.is_none() && !self.interrupted
            && ready_for_link(self.live, self.epoch.is_some())
    }

    // Both drawable paths call this only AFTER cmd.commit(). A retry must
    // leave the lead at -2 and must not enable the display link early.
    pub(super) fn committed(&mut self) {
        if !self.live || self.frames.is_empty() || self.sealed { return; }
        if self.epoch.is_none() {
            let now = Instant::now();
            self.epoch = Some(now);
            let elapsed = now.duration_since(self.started.unwrap_or(now));
            eprintln!("Duo startup_ms={:.3}", elapsed.as_secs_f64() * 1e3);
        }
        #[cfg(skyarc_t2)]
        if !self.control {
            if self.frames.last().is_some_and(|row| row.actual.0 == "T2") {
                self.fallback_since = None;
            } else {
                self.fallback_since.get_or_insert_with(Instant::now);
            }
        }
    }

    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        let live = matches!(mode, "coast" | "nora" | "timing");
        // iPhoneOS test packages are Arc07-only. Legacy offline diagnostics
        // on macOS stay separate from the real-time submission path.
        if !live && (cfg!(target_os = "ios") || args.iter().any(|a| a.starts_with("--v3-block"))) {
            return None;
        }
        let validated = if live { Some(live_args(args)?) } else { None };
        let coast = mode == "coast";
        let airframe = mode == "airframe" && cfg!(any());
        let nora = if coast || matches!(mode, "nora" | "nora-photos" | "nora-stages") {
            if args.iter().any(|a| matches!(a.as_str(), "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror")) {
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok().filter(|&n| n <= 1 || live && n <= 3)?)
        } else {
            None
        };
        if nora.is_none() && !airframe && !matches!(
            mode,
            "photos" | "timing" | "stages" | "city" | "check" | "shock"
        ) {
            return None;
        }
        let photos = matches!(mode, "photos" | "nora-photos") || airframe;
        let photo_weather = match arg("--photo-weather") {
            None => 0,
            Some(s) if photos => s.parse::<u8>().ok().filter(|&n| n <= 2)?,
            _ => return None,
        };
        let mut order: Vec<_> = (0..4 * LEGS.len())
            .filter(|i| match mode {
                "airframe" => *i < AIRFRAME_SHOTS.len(),
                "city" => matches!(i % LEGS.len(), 5 | 6),
                "check" => *i == 0,
                "shock" => (i + 1) % LEGS.len() == 0,
                _ => true,
            })
            .collect();
        if let Some(p) = arg("--only-period")
            .and_then(|s| s.parse::<usize>().ok())
            .filter(|&p| p < 4)
        {
            order.retain(|&i| {
                if airframe {
                    usize::from(AIRFRAME_SHOTS[i].1) == p
                } else {
                    i / LEGS.len() == p
                }
            });
        }
        if let Some(n) = arg("--only-shot")
            .and_then(|s| s.parse::<usize>().ok())
            .filter(|n| (1..=4 * LEGS.len()).contains(n))
        {
            order.retain(|i| i + 1 == n);
        }
        if nora.is_some() { order = vec![0]; }
        if order.is_empty() {
            return None;
        }
        if live && !coast && nora.is_none() && order.len() != LEGS.len() { return None; }
        let label = validated.map_or_else(|| arg("--run").filter(|s| valid_label(s)).unwrap_or(mode), |v| v.2);
        let block = match validated {
            Some((_, period, _, _, Some(number))) => Some(select_block(&mut order, period, number, label)?),
            _ => None,
        };
        let path = PathBuf::from(std::env::var_os("HOME")?)
            .join("Documents/SkyTrials")
            .join(label);
        let create = if live {
            fs::create_dir_all(path.parent()?).and_then(|_| fs::create_dir(&path))
        } else {
            fs::create_dir_all(&path)
        };
        if let Err(e) = create {
            eprintln!("Duo directory: {e}");
            return None;
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        if let Some(plan) = &block { eprintln!("{}", plan.line); }
        Some(Self {
            block,
            rim_actual: "None",
            actual: UNOBSERVED,
            coast,
            live,
            control: validated.is_some_and(|v| v.3),
            mode: mode.to_owned(),
            aircraft: "unobserved",
            leg_offset: 0.,
            started: None,
            last_shown_ns: Arc::new(AtomicU64::new(0)),
            first_rejection: None,
            #[cfg(skyarc_t2)]
            fallback_since: None,
            reason: "complete",
            sealed: false,
            heat_log: Vec::with_capacity(256),
            #[cfg(skyarc_t2)]
            temporal: (0, 0),
            photos,
            airframe,
            photo_weather,
            nora,
            nora_throttle: 0.,
            nora_stats: (0, 0, false),
            sample218: Default::default(),
            telemetry: vec![],
            diagnostic: matches!(mode, "stages" | "nora-stages"),
            full_mirror: args.iter().any(|a| a == "--full-mirror"),
            mist_test: match arg("--mist-test") {
                Some("clear") => super::scene::MistTest::Clear,
                Some("direct") => super::scene::MistTest::Direct,
                _ => super::scene::MistTest::Normal,
            },
            repeat: 0,
            initialized: false,
            order,
            cursor: 0,
            epoch: None,
            end: None,
            period: validated.map_or(0, |v| v.1),
            pose: route::at(0, 0.),
            path,
            frames: Vec::with_capacity(28000),
            cold_photo: None,
            id: 0,
            local: 0.,
            cpu: Instant::now(),
            hud: 0.,
            enc: 0.,
            wait: 0.,
            rejected: 0,
            interrupted: false,
            picture: None,
            thermal: (-1, -1),
            checked: None,
        })
    }
    pub fn camera(&self, sample: &crate::session::Sample, aspect: f32) -> (glam::Vec3, glam::Mat4, u8) {
        use glam::{Mat4, Vec2, Vec3};
        if self.coast {
            let (eye, vp) = sample.camera_at(0, 0., 0., aspect);
            return (eye, vp, 0);
        }
        if self.nora.is_some() {
            let (eye, vp) = nora::camera(self.pose, aspect);
            return (eye, vp, 0);
        }
        if !self.airframe || self.id == 0 {
            let (eye, vp) = self.pose.camera(aspect);
            return (eye, vp, 0);
        }
        let Some(offset) = AIRFRAME_SHOTS[self.id - 1].4 else {
            let (eye, vp) = super::camera::flight(sample, 7, Vec2::new(0., -0.37), aspect);
            return (eye, vp, 7);
        };
        let eye = sample.q * Vec3::from_array(offset);
        let target = sample.q * Vec3::new(0., -0.1, -1.7);
        let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55)
            * Mat4::look_at_rh(eye, target, sample.q * Vec3::Y);
        (eye, vp, 0)
    }
    pub fn interrupt(&mut self) {
        // Initial layout can run after the first guard but before the first
        // route pose. No trial drawable or clock exists at that point.
        if self.id == 0 && !self.interrupted { return; }
        self.abort("inactive");
    }
    pub(super) fn abort(&mut self, reason: &'static str) {
        if self.sealed { return; }
        self.stop(reason);
        if self.live {
            // iOS may suspend us before the next tick. Persist a small loss
            // marker now and hand off only owned CPU records, never a texture.
            let note = format!("reason={} rows={} thermal={}\n",
                self.reason, self.frames.len(), self.thermal.0);
            if let Err(e) = fs::write(self.path.join("interrupted.txt"), note) {
                eprintln!("Duo interruption note: {e}");
            }
            self.seal(true);
        }
    }
    fn stop(&mut self, reason: &'static str) {
        if !self.interrupted {
            self.interrupted = true;
            self.reason = reason;
            eprintln!("Duo interrupted reason={reason} thermal={}", self.thermal.0);
        }
    }
    // Use real elapsed time even if the display-link timeline is clamped or
    // the renderer has no available slot. Preserve the terminal hot sample
    // separately, since no drawable will be submitted for that sample.
    pub(super) fn guard(&mut self, now: Instant) -> bool {
        if self.sealed || self.interrupted || self.end.is_some() { return false; }
        let start = *self.started.get_or_insert(now);
        if self.checked.is_none_or(|prev| now.duration_since(prev) >= Duration::from_millis(500)) {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                self.thermal = (msg_send![info, thermalState], msg_send![info, isLowPowerModeEnabled]);
            }
            self.checked = Some(now);
            if self.live {
                self.heat_log.push((now.duration_since(start).as_secs_f64(), self.thermal.0, self.thermal.1));
                if self.thermal.0 >= 2 {
                    self.stop("thermal");
                }
            }
        }
        if self.live {
            // A callback with zero/invalid presentedTime is not evidence of
            // delivery. The grace period is one lead-in, in real wall time.
            if let Some(epoch) = self.epoch {
                let shown = Duration::from_nanos(self.last_shown_ns.load(Ordering::Relaxed));
                if now.duration_since(epoch.max(start + shown)) >= LOST_FOR {
                    self.stop("no-presentation");
                }
            } else if self.first_rejection.is_some_and(|t| now.duration_since(t) >= LOST_FOR) {
                self.stop("no-submission");
            }
            #[cfg(skyarc_t2)]
            if self.fallback_since.is_some_and(|t| now.duration_since(t) >= LOST_FOR) {
                self.stop("sustained-fallback");
            }
        }
        !self.interrupted
    }
    pub fn rejected(&mut self) {
        self.rejected = self.rejected.saturating_add(1);
        let now = Instant::now();
        if self.live && self.epoch.is_none() { self.first_rejection.get_or_insert(now); }
        self.guard(now);
    }
    pub fn inspecting_arc49(&self) -> bool { self.airframe }
    pub fn settle(&self) -> bool {
        self.nora.is_none() && (self.photos || self.diagnostic)
    }
    fn capture(&self) -> bool {
        self.photos && (self.nora.is_none() ||
            nora::PHOTOS.contains(&self.frames.len().wrapping_sub((nora::LEAD * 30.) as usize)))
    }
    // Clock, simulation, chase, caches and streaming stay live at all markers.
    // Index deterministic captures by committed frames, retrying a lost drawable.
    fn advance_nora(&mut self, s: &mut Session, now: Instant, period: u8) -> bool {
        if self.interrupted { return false; }
        if self.id == 0 {
            *s = Session::new(10, true);
        }
        self.period = period;
        self.local = if self.photos || self.diagnostic {
            // Keep exact frame boundaries shared with the offline 30 Hz replay.
            nora::frame_time(self.frames.len())
        } else {
            self.elapsed(now) - nora::LEAD
        };
        if self.coast {
            if self.local >= route::coast305::DURATION { return false; }
            self.pose = route::coast305::fly(s, self.local);
            self.nora_throttle = s.cur().extra[0];
            self.id = 1;
            return true;
        }
        if self.local >= nora::DURATION { return false; }
        self.pose = nora::fly(s, self.local);
        self.nora_throttle = s.cur().extra[0];
        let id = nora::marker(self.local);
        if self.id != id {
            self.id = id;
            eprintln!("{} period={period} t={:.4}", nora::LABELS[id - 1], self.local);
        }
        true
    }
    fn elapsed(&self, now: Instant) -> f32 {
        self.epoch.map_or(0., |start| now.duration_since(start).as_secs_f32())
    }
    // The first five legs are a single shot. Each subsequent cut gets its own warmup.
    pub fn advance(&mut self, s: &mut Session, now: Instant) -> bool {
        self.cpu = now;
        self.hud = 0.;
        if !self.guard(Instant::now()) { return false; }
        if !self.live { self.epoch.get_or_insert(now); }
        if let Some(period) = self.nora {
            self.advance_nora(s, now, period)
        } else {
            self.advance_survey(s, now)
        }
    }
    fn advance_survey(&mut self, s: &mut Session, now: Instant) -> bool {
        while self.cursor < self.order.len() {
            let n = self.order[self.cursor];
            let i = n % LEGS.len();
            let l = &LEGS[i];
            self.period = (n / LEGS.len()) as u8;
            let warm = survey_warm(self.block.as_ref().map(|b| b.number), self.cursor, i);
            let elapsed = self.elapsed(now) - self.leg_offset;
            let t = if self.photos || self.diagnostic {
                l.photo
            } else {
                elapsed - warm
            };
            if t >= l.seconds {
                self.cursor += 1;
                self.leg_offset += warm + l.seconds;
                continue;
            }
            let id = route::number(self.period as usize, i);
            if self.airframe {
                // Real Arcade snapshots. Never reuse the 56 survey trajectories
                // or their IDs for an aircraft inspection or its cold repeat.
                let (name, period, demo, ticks, _) = AIRFRAME_SHOTS[i];
                self.period = period;
                self.id = i + 1;
                *s = Session::for_jet(demo, true, sky_sim::Profile::Arcade, true);
                s.set_weather(self.photo_weather);
                while s.cur().tick < ticks && !s.finished() {
                    s.tick(sky_sim::PilotInput { wheel_brake: demo == 1, ..Default::default() });
                }
                let f = s.sample();
                let (heading, pitch, roll) = f.q.to_euler(glam::EulerRot::YXZ);
                self.pose = route::Pose { p: f.p, v: f.v, q: f.q, bank: -roll.to_degrees(),
                    yaw: -heading.to_degrees(), pitch: -pitch.to_degrees() };
                self.local = f.time;
                eprintln!("Arc49 A{:02} {name} period={period} tick={} gear={:.3} ground={} net_n={:.1} gain={} end={:?}",
                    self.id, s.cur().tick, f.act[3], s.cur().state[27], s.cur().state[35],
                    if s.is_arc49() { sky_sim::LIVE_NET_THRUST_GAIN } else { 1.0 }, s.cur().end);
            } else {
                if self.id != id {
                    let cut = self.id + 1 != id || warm > 0. || self.id == 0;
                    if cut || self.photos || self.diagnostic {
                        *s = Session::new(10, true);
                        if self.photos {
                            s.set_weather(self.photo_weather);
                        }
                    }
                    self.id = id;
                    eprintln!(
                        "Duo {id:02} {} period={} thermal={}",
                        l.name, self.period, self.thermal.0
                    );
                }
                route::fly(s, i, t);
                self.pose = route::at(i, t);
                self.local = t;
            }
            return true;
        }
        false
    }
    pub fn observe(
        &mut self,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        d: &DeviceRef,
        v: &View,
        base: &TextureRef,
        fx: bool,
        input: [u32; 2],
        out: [u32; 2],
        stream: bool,
    ) {
        let aircraft = if v.pose.arc49 { "Arc49" } else { "Arc07" };
        self.aircraft = aircraft;
        if self.frames.is_empty() {
            eprintln!("Duo aircraft={aircraft}");
        }
        let rim_actual = std::mem::replace(&mut self.rim_actual, "None");
        let actual = std::mem::replace(&mut self.actual, UNOBSERVED);
        if v.pose.arc49 != self.airframe {
            self.stop("aircraft");
        } else if self.live {
            if v.period != self.period || v.quality != 1 || !v.rays || v.preview || v.map {
                self.stop("configuration");
            } else if !matches!(actual.0, "T2" | "W4" | "Spatial" | "Native")
                || actual.1 > 1 || actual.2 > 1 || (self.control && actual.0 == "T2")
            {
                self.stop("path");
            }
        }
        if self.capture() {
            let size = [base.width() as u32, base.height() as u32];
            let Some(read) = texture(d, size, COLOR, true) else {
                eprintln!("Duo capture allocation failed");
                self.cursor += 1;
                self.interrupted = true;
                return;
            };
            let b = cmd.new_blit_command_encoder();
            let zero = MTLOrigin { x: 0, y: 0, z: 0 };
            b.copy_from_texture(
                base,
                0,
                0,
                zero,
                MTLSize {
                    width: base.width(),
                    height: base.height(),
                    depth: 1,
                },
                &read,
                0,
                0,
                zero,
            );
            b.end_encoding();
            self.picture = Some(read);
        }
        let stamp = Arc::new(Mutex::new(Stamp::default()));
        let shown = stamp.clone();
        let heartbeat = self.last_shown_ns.clone();
        let start = self.started;
        let presented = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj, presentedTime] };
            if let Some(start) = start.filter(|_| t.is_finite() && t > 0.) {
                heartbeat.fetch_max(start.elapsed().as_nanos() as u64, Ordering::Relaxed);
            }
            if let Ok(mut s) = shown.lock() {
                s.present = Some(t);
            }
        });
        let gpu = stamp.clone();
        let complete = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let times = unsafe {
                (
                    msg_send![obj, GPUStartTime],
                    msg_send![obj, GPUEndTime],
                    msg_send![obj, status],
                )
            };
            if let Ok(mut s) = gpu.lock() {
                s.gpu = Some(times);
            }
        });
        // Both Metal methods copy the blocks. Callbacks may arrive on arbitrary threads.
        unsafe {
            let p: *mut Object = std::ptr::from_ref(&*presented).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:p];
            let c: *mut Object = std::ptr::from_ref(&*complete).cast_mut().cast();
            let _: () = msg_send![cmd,addCompletedHandler:c];
        }
        let i = (self.id - 1) % LEGS.len();
        let [x, y, z] = v.pose.p.to_array();
        // The frozen Coast pilot supplies radians, unlike the survey and
        // Nora. Keep the flight.csv attitude columns in degrees for all runs.
        let [bank, yaw, pitch] = [self.pose.bank, self.pose.yaw, -self.pose.pitch]
            .map(|a| if self.coast { a.to_degrees() } else { a });
        let prefix=format!("{:02},{},{},{},{:.5},{x:.3},{y:.3},{z:.3},{:.3},{:.4},{:.2},{:.2},{:.2},{:.3},{:.3},{:.3},{:.3},{},{},{},{},{},{},{},{},{},{},{},{}",
        self.id,v.period,if self.coast { "Coast305" } else if self.nora.is_some() { nora::LABELS[i] } else if self.airframe { AIRFRAME_SHOTS[i].0 } else { LEGS[i].name },
        (self.nora.is_some() || (!self.airframe && LEGS[i].city)) as u8,self.local,v.pose.v.length(),self.pose.mach(),bank,yaw,pitch,
        self.cpu.elapsed().as_secs_f64()*1e3,self.hud,self.enc,self.wait,
        self.thermal.0,self.thermal.1,d.current_allocated_size(),stream as u8,std::mem::take(&mut self.rejected),
        v.quality,v.rays as u8,fx as u8,input[0],input[1],out[0],out[1]);
        let traffic=std::mem::take(&mut self.nora_stats);
        if self.nora.is_some() {
            let (tiles, bytes, planar) = traffic;
            let (serial, shot) = (self.frames.len()+1, self.capture());
            let c = v.pose.p + v.eye;
            self.telemetry.push(format!("{serial},{:02},{:.5},{},{},{},{:.3},{:.3},{:.3},{:.3},{:.4},{},{aircraft},{:.4}",
                self.id,self.local,tiles,bytes,planar as u8,c.x,c.y,c.z,self.pose.agl(),v.pose.act[3],shot as u8,self.nora_throttle));
        }
        self.frames.push(Row { prefix, stamp, actual, rim_actual, sample218: (self.sample218,traffic) });
    }
    pub fn start_diagnostic(&mut self, d: &DeviceRef) {
        if !self.initialized {
            self.initialized = true;
            if let Err(e) = super::stages::begin(d, &self.path) {
                self.interrupted = true;
                eprintln!("Duo counters: {e}");
            }
        }
        super::stages::clear();
    }
    pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {
        cmd.wait_until_completed();
        if self.nora.is_some() {
            if cmd.status() == MTLCommandBufferStatus::Completed {
                super::stages::finish(self.id, self.frames.len());
            }
            return;
        }
        if cmd.status() == MTLCommandBufferStatus::Completed {
            super::stages::finish(self.id, self.repeat);
        }
        self.repeat += 1;
        if self.repeat >= 9 {
            self.repeat = 0;
            self.cursor += 1;
        }
    }
    pub fn save_photo(&mut self, cmd: &CommandBufferRef) -> io::Result<()> {
        let Some(tex) = self.picture.take() else {
            return Ok(());
        };
        cmd.wait_until_completed();
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(io::Error::other("GPU readback failed"));
        }
        let (w, h) = (tex.width(), tex.height());
        let mut bytes = vec![0u8; (w * h * 4) as usize];
        tex.get_bytes(
            bytes.as_mut_ptr().cast(),
            w * 4,
            MTLRegion::new_2d(0, 0, w, h),
            0,
        );
        for c in bytes.chunks_exact_mut(4) {
            c.swap(0, 2)
        }
        // The first render may differ from an identical, settled replay. Keep
        // the cold sample (including its callback) outside the numbered set.
        let cold = self.nora.is_none() && self.cursor == 0 && self.cold_photo.is_none();
        let dir = if cold {
            let dir = self.path.join("warmup");
            fs::create_dir_all(&dir)?;
            dir
        } else {
            self.path.clone()
        };
        let dest = dir.join(format!("{:02}.png", self.id));
        let mut png = png::Encoder::new(
            io::BufWriter::new(fs::File::create(&dest)?),
            w as u32,
            h as u32,
        );
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.set_compression(png::Compression::Fast);
        let mut writer = png.write_header()?;
        writer.write_image_data(&bytes)?;
        writer.finish()?;
        if cold {
            self.cold_photo = Some(
                self.frames
                    .pop()
                    .ok_or_else(|| io::Error::other("missing photo stamp"))?,
            );
        } else if self.nora.is_none() {
            self.cursor += 1;
        }
        Ok(())
    }
    pub fn finished(&mut self, now: Instant) -> bool {
        if self.sealed { return true; }
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return false;
        }
        super::stages::reset();
        #[cfg(skyarc_t2)]
        if self.live_timing() {
            eprintln!("Duo temporal={} resets={} submitted={}",
                self.temporal.0, self.temporal.1, self.frames.len());
        }
        self.seal(false);
        true
    }
    fn seal(&mut self, background: bool) {
        if std::mem::replace(&mut self.sealed, true) { return; }
        let export = Archive {
            block: self.block.take(),
            path: self.path.clone(),
            nora: self.nora,
            telemetry: std::mem::take(&mut self.telemetry),
            frames: std::mem::take(&mut self.frames),
            cold_photo: self.cold_photo.take(),
            heat_log: std::mem::take(&mut self.heat_log),
            thermal: self.thermal,
            mode: self.mode.clone(),
            period: self.period,
            aircraft: self.aircraft,
            interrupted: self.interrupted,
            reason: self.reason,
            live: self.live,
            control: self.control,
            mist_test: self.mist_test as u8,
            full_mirror: self.full_mirror,
            photo_weather: self.photo_weather,
        };
        if background {
            let export = Arc::new(export);
            let job = export.clone();
            if let Err(e) = std::thread::Builder::new().name("Duo export".into())
                .spawn(move || job.save())
            {
                eprintln!("Duo export worker: {e}");
                export.save();
            }
        } else {
            export.save();
        }
    }
}

// The writer owns this run's records. A late callback can only finish its
// own Stamp, never update an exported file or reach a later run.
struct Archive {
    block: Option<TimingBlock>,
    path: PathBuf,
    nora: Option<u8>,
    telemetry: Vec<String>,
    frames: Vec<Row>,
    cold_photo: Option<Row>,
    heat_log: Vec<(f64, isize, i8)>,
    thermal: (isize, i8),
    mode: String,
    period: u8,
    aircraft: &'static str,
    interrupted: bool,
    reason: &'static str,
    live: bool,
    control: bool,
    mist_test: u8,
    full_mirror: bool,
    photo_weather: u8,
}
impl Archive {
    fn save(&self) {
        match self.flush() {
            Ok(()) => eprintln!(
                "Duo done rows={} interrupted={}",
                self.frames.len(),
                self.interrupted
            ),
            Err(e) => eprintln!("Duo save error {e}"),
        }
    }
    fn flush(&self) -> io::Result<()> {
        if self.nora.is_some() {
            if self.telemetry.len() != self.frames.len() { return Err(io::Error::other("Nora telemetry mismatch")); }
            let mut out = io::BufWriter::new(fs::File::create(self.path.join("nora.csv"))?);
            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle")?;
            for line in &self.telemetry { writeln!(out,"{line}")?; }
            out.flush()?;
        }
        if let Some(row) = &self.cold_photo {
            self.write_rows(
                self.path.join("warmup/flight.csv"),
                std::slice::from_ref(row),
            )?;
        }
        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);
        writeln!(ext,"serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,clear_pair")?;
        let arm=super::lab218::arm();
        for (i,r) in self.frames.iter().enumerate() {
            let (s,(n,b,m))=r.sample218;
            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{},{}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles,s.clear_pair as u8)?;
        }
        ext.flush()?;
        self.write_rows(self.path.join("flight.csv"), &self.frames)?;
        if self.live {
            // The serial joins flight.csv in submission order, including
            // warmup, interruptions and rows missing a presentation stamp.
            // Paired denotes the selected mode. res_paired is the emitted count.
            let mut rim = io::BufWriter::new(fs::File::create(self.path.join("rim305.csv"))?);
            writeln!(rim, "serial,rim_actual")?;
            for (i, row) in self.frames.iter().enumerate() {
                writeln!(rim, "{},{}", i + 1, row.rim_actual)?;
            }
            rim.flush()?;
            let mut heat = io::BufWriter::new(fs::File::create(self.path.join("thermal.csv"))?);
            writeln!(heat, "elapsed_s,thermal,low_power")?;
            for &(elapsed, thermal, low_power) in &self.heat_log {
                writeln!(heat, "{elapsed:.6},{thermal},{low_power}")?;
            }
            heat.flush()?;
            if let Some(plan) = &self.block {
                fs::write(self.path.join("block.txt"), format!("{}\n", plan.line))?;
            }
            // A complete marker refers only to files already flushed. A
            // partial export or a suspended process cannot masquerade as done.
            let temp = self.path.join("done.tmp");
            fs::write(&temp, format!(
                "mode={}\nperiod={}\naircraft={}\nrows={}\ninterrupted={}\nthermal_stop={}\nthermal={}\nlow_power={}\nreason={}\ncontrol={}\n",
                self.mode, self.period, self.aircraft, self.frames.len(), self.interrupted as u8,
                (self.reason == "thermal") as u8, self.thermal.0, self.thermal.1, self.reason,
                self.control as u8,
            ))?;
            fs::rename(temp, self.path.join("done.txt"))?;
        }
        Ok(())
    }
    fn write_rows(&self, file: PathBuf, rows: &[Row]) -> io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather,path_actual,reset_actual,clear_actual,res_visible,res_drawn,res_paired")?;
        for r in rows {
            let s = *r.stamp.lock().unwrap_or_else(|e| e.into_inner());
            let (a, b, code) = s.gpu.unwrap_or_default();
            let (path, reset, clear, visible, drawn, paired) = r.actual;
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{},{},{path},{reset},{clear},{visible},{drawn},{paired}",
                r.prefix,
                s.present.unwrap_or(-1.),
                self.interrupted as u8,
                self.mist_test,
                self.full_mirror as u8,
                self.photo_weather
            )?;
        }
        out.flush()
    }
}
