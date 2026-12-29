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
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

#[path = "route/dusk364.rs"]
mod dusk364;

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
    prefix: String,
    sample218: (super::lab218::Stats, (u32,u64,bool)),
    stamp: Arc<Mutex<Stamp>>,
}
pub(super) struct Trial {
    #[cfg(skyarc_t2)]
    temporal: (usize, usize),
    pub photos: bool,
    continuous: Option<u8>,
    tour258: bool,
    dusk: Option<dusk364::Replay>,
    #[cfg(skyarc_dusk_study)]
    day_change: Option<(usize, f32)>,
    saved: usize,
    coast: bool,
    nora_throttle: f64,
    pub nora_stats: (u32, u64, bool),
    pub sample218: super::lab218::Stats,
    telemetry: Vec<String>,
    #[cfg(skyarc_dusk_study)]
    pub(super) pages: Vec<super::scene::VisualPages>,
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
// Nora starts its wall-clock epoch at the first submitted frame. Stay on
// the timer until then, including after a rejected drawable. The first link
// callback will anchor motion after startup instead of before its expensive
// initialization. Other timed trials do not replace their start time.
fn ready_for_link(nora: Option<u8>, submitted: usize) -> bool {
    nora.is_none() || submitted != 0
}

#[cfg(test)]
#[test]
fn nora_anchors_after_first_submission_even_after_a_retry() {
    let mut timeline = super::pacing::Timeline::default();
    let start = Instant::now();
    let nora = Some(1);
    assert!(ready_for_link(None, 0));
    // A rejected first attempt, then a 60 ms initialization on the timer.
    for ms in [0, 16] {
        let target = ready_for_link(nora, 0).then_some(3.0);
        assert_eq!(target, None);
        timeline.step(start + Duration::from_millis(ms), Duration::from_millis(16), target);
    }
    let epoch = start + Duration::from_millis(76);
    let at = epoch + Duration::from_millis(17);
    let target = ready_for_link(nora, 1).then_some(3.1);
    assert!(target.is_some());
    let (_, first) = timeline.step(at, Duration::from_millis(77), target);
    assert_eq!(first.checked_duration_since(epoch), Some(Duration::from_millis(17)));
    let (_, next) = timeline.step(at + Duration::from_millis(15), Duration::from_millis(15), Some(3.116));
    assert_eq!(next.checked_duration_since(first), Some(Duration::from_millis(16)));
}

// A dedicated continuous replay. Keep the survey, photos and all lab modes separate.
fn tour258_args(args: &[String]) -> bool {
    let Some((program, args)) = args.split_first() else { return false };
    if program.is_empty() || program.starts_with('-') { return false; }
    let mut required = vec!["--duo", "--quality", "--only-period", "--scene-display-link", "--run"];
    let mut args = args.iter().map(String::as_str);
    while let Some(flag) = args.next() {
        let Some(i) = required.iter().position(|&s| s == flag) else { return false };
        required.swap_remove(i);
        let ok = match flag {
            "--duo" => args.next() == Some("tour258"),
            "--quality" => args.next() == Some("1"),
            "--only-period" => matches!(args.next(), Some("0" | "1" | "2")),
            "--scene-display-link" => true,
            "--run" => args.next().is_some_and(|s| !s.is_empty() && s.len() <= 48
                && !s.starts_with('-') && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')),
            _ => false,
        };
        if !ok { return false; }
    }
    required.is_empty()
}

impl Trial {
    #[cfg(skyarc_dusk_study)]
    pub(super) fn begin_dusk_change(&mut self, current: u8) -> bool {
        if current != 0 || self.period != 1 || !self.dusk.is_some_and(|d| d.track.from_day()) {
            return false;
        }
        if self.day_change.is_some() || self.frames.is_empty() {
            self.interrupted = true;
            return false;
        }
        // Publish a single receipt after timing ends. Attempts after the action
        // can be rejected before the first successful Dusk submission.
        self.day_change = Some((self.frames.len(), self.local));
        true
    }

    pub(super) fn tour258_timing(&self) -> bool { self.tour258 }
    // Only the timer-to-link handoff of the explicit 113 s replay. At this
    // point Timeline::follow would anchor motion to this tick's Instant.
    #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
    pub(super) fn tour258_lead_early(&self, now: Instant) -> bool {
        use super::route::tour258::LEAD;
        if !self.tour258 || self.frames.len() != 1 || self.local != -LEAD
            || self.interrupted || self.end.is_some()
        {
            return false;
        }
        let Some(epoch) = self.epoch else { return false };
        let local = now.duration_since(epoch).as_secs_f32() - LEAD;
        ((local + LEAD) * 120.).round() == 0.
    }
    pub(super) fn tour258_marker(&self) -> Option<u8> {
        self.tour258.then_some(self.id as u8)
    }
    fn timing_name(&self) -> &'static str {
        if self.dusk.is_some() { "Dusk364" } else if self.tour258 { "Tour258" } else { "Nora" }
    }
    fn scene_name(&self, i: usize) -> &'static str {
        #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
        if self.tour258 { return route::tour258::LABELS[self.id - 1]; }
        if let Some(d) = self.dusk { d.track.name } else if self.coast { "Coast305" } else if self.continuous.is_some() { nora::LABELS[i] }
        else if self.airframe { AIRFRAME_SHOTS[i].0 } else { LEGS[i].name }
    }
    // Dusk photographs get a separate FP16 -> BGRA pass, never used in timing.
    #[cfg(skyarc_t2)]
    pub(super) fn wants_temporal(&self) -> bool {
        self.dusk.is_some() || self.live_timing()
    }
    #[cfg(skyarc_t2)]
    pub(super) fn live_timing(&self) -> bool {
        self.continuous.is_some() && !self.photos && !self.diagnostic
    }
    #[cfg(skyarc_t2)]
    pub(super) fn record_temporal(&mut self, reset: bool) {
        debug_assert!(self.wants_temporal());
        self.temporal.0 += 1;
        self.temporal.1 += usize::from(reset);
    }
    // Only an accepted Dusk364 timing replay has both properties. Its parser
    // rejects mixed modes, unknown flags, bad labels and repeated arguments.
    #[cfg(skyarc_dusk_stages)]
    pub(super) fn dusk_stage_label(&self) -> Option<&str> {
        if self.dusk.is_some() && self.live_timing() { self.sample_label() } else { None }
    }
    pub(super) fn sample_label(&self)->Option<&str>{
        (self.dusk.is_some() || (!self.photos&&!self.diagnostic)).then(||self.path.file_name()?.to_str()).flatten()
    }
    pub(super) fn recording(&self)->bool{self.end.is_none()}
    pub(super) fn can_link(&self) -> bool {
        !self.photos && !self.diagnostic && self.end.is_none()
            && ready_for_link(self.continuous, self.frames.len())
    }

    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        let dusk = if args.iter().any(|s| s.starts_with("--dusk-")) {
            if !cfg!(all(target_os="ios", feature="a1-flight", skyarc_t2, not(feature="jitter-lab"))) {
                return None;
            }
            Some(dusk364::parse(args)?)
        } else { None };
        let tour258 = args.windows(2).any(|a| a[0] == "--duo" && a[1] == "tour258");
        if tour258 && (!cfg!(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab"))) || !tour258_args(args)) {
            eprintln!("Tour258 rejected launch");
            return None;
        }
        let airframe = mode == "airframe" && cfg!(any());
        let coast = mode == "coast" && cfg!(all(feature = "moire-dev", target_os = "macos"));
        let continuous = if tour258 || dusk.is_some() {
            Some(arg("--only-period")?.parse::<u8>().ok()?)
        } else if coast || matches!(mode, "nora" | "nora-photos" | "nora-stages") {
            if args.iter().any(|a| matches!(a.as_str(), "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror")) {
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok().filter(|&n| n <= 1 || (coast && n <= 3))?)
        } else {
            None
        };
        if continuous.is_none() && !airframe && !matches!(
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
        if continuous.is_some() { order = vec![0]; }
        if order.is_empty() {
            return None;
        }
        let label = arg("--run")
            .filter(|s| {
                !s.is_empty()
                    && s.len() <= 48
                    && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            })
            .unwrap_or(mode);
        let path = PathBuf::from(std::env::var_os("HOME")?)
            .join("Documents/SkyTrials")
            .join(label);
        // A reused tag must never replace an older flight or its picture series.
        let directory = if tour258 || dusk.is_some() {
            fs::create_dir_all(path.parent()?).and_then(|_| fs::create_dir(&path))
        } else {
            fs::create_dir_all(&path)
        };
        if let Err(e) = directory {
            eprintln!("Duo directory: {e}");
            return None;
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        if let Some(d) = dusk {
            eprintln!("Dusk364 route={} period={} photos={photos} clip={}", d.track.name, continuous?, d.clip);
        }
        Some(Self {
            #[cfg(skyarc_t2)]
            temporal: (0, 0),
            photos,
            airframe,
            photo_weather,
            continuous,
            tour258,
            dusk,
            #[cfg(skyarc_dusk_study)]
            day_change: None,
            saved: 0,
            coast,
            nora_throttle: 0.,
            nora_stats: (0, 0, false),
            sample218: Default::default(),
            telemetry: vec![],
            #[cfg(skyarc_dusk_study)]
            pages: vec![],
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
            period: 0,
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
        if let Some(d) = self.dusk { return d.track.camera(self.local, aspect); }
        #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
        if self.tour258 {
            let (eye, vp) = route::tour258::camera(sample, aspect);
            return (eye, vp, 0);
        }
        if self.coast {
            let (eye, vp) = sample.camera_at(0, 0., 0., aspect);
            return (eye, vp, 0);
        }
        if self.continuous.is_some() {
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
    #[cfg(skyarc_t2)]
    pub(super) fn interrupted_timing(&self) -> bool {
        self.live_timing() && self.interrupted
    }
    pub fn interrupt(&mut self) {
        // A paused diagnostic cannot restart after its arms were retired,
        // even if the first scene had not yet established an epoch.
        #[cfg(skyarc_t2)]
        if self.wants_temporal() { self.interrupted = true; }
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }
    pub fn rejected(&mut self) {
        self.rejected += 1
    }
    pub fn inspecting_arc49(&self) -> bool { self.airframe }
    #[cfg(skyarc_dusk_study)]
    pub(super) fn collect_pages(&self) -> bool { self.dusk.is_some() && self.photos }
    pub fn settle(&self) -> bool {
        // Start both fixed-rate A05 photo histories from a populated terrain set.
        // Continuous streaming resumes immediately. Timing runs never enter here.
        #[cfg(skyarc_dusk_study)]
        if self.dusk.is_some() && self.photos && self.frames.is_empty() { return true; }
        self.continuous.is_none() && (self.photos || self.diagnostic)
    }
    fn capture(&self) -> bool {
        if let Some(d) = self.dusk {
            return self.photos && d.photo(self.frames.len()).is_some();
        }
        self.photos && (self.continuous.is_none() ||
            nora::PHOTOS.contains(&self.frames.len().wrapping_sub((nora::LEAD * 30.) as usize)))
    }
    // Clock, simulation, chase, caches and streaming stay live at all markers.
    // Index deterministic captures by committed frames, retrying a lost drawable.
    fn advance_continuous(&mut self, s: &mut Session, now: Instant, period: u8) -> bool {
        if self.interrupted { return false; }
        if self.epoch.is_none() {
            *s = Session::new(10, true);
            self.epoch = Some(now);
        }
        self.period = period;
        #[cfg(all(target_os="ios", feature="a1-flight", skyarc_t2, not(feature="jitter-lab")))]
        if let Some(d) = self.dusk {
            if self.end.is_some() { return false; }
            let elapsed = now.duration_since(self.epoch.unwrap()).as_secs_f32();
            self.local = d.seconds(self.frames.len(), elapsed, self.photos);
            if self.local >= d.end() { return false; }
            #[cfg(skyarc_dusk_study)]
            if let Some(p) = d.track.day_period(self.local) {
                self.period = p;
                self.continuous = Some(p); // preserve the per-submission period assertion
            }
            self.pose = d.track.fly(s, self.local);
            self.nora_throttle = s.cur().extra[0];
            self.id = d.track.marker(self.local);
            return true;
        }
        #[cfg(all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab")))]
        if self.tour258 {
            use super::route::tour258 as tour;
            if self.end.is_some() { return false; }
            self.local = if self.frames.is_empty() { -tour::LEAD } else {
                now.duration_since(self.epoch.unwrap()).as_secs_f32() - tour::LEAD
            };
            if self.local >= tour::DURATION {
                eprintln!("Tour258 end t={:.6} marker={} submitted={}", self.local, self.id, self.frames.len());
                return false;
            }
            self.pose = tour::fly(s, self.local);
            self.nora_throttle = s.cur().extra[0];
            let id = tour::marker(self.local);
            if self.id != id {
                self.id = id;
                eprintln!("{} period={period} t={:.4}", tour::LABELS[id - 1], self.local);
            }
            return true;
        }
        self.local = if self.frames.is_empty() || self.photos || self.diagnostic {
            // Keep exact frame boundaries shared with the offline 30 Hz replay.
            nora::frame_time(self.frames.len())
        } else {
            now.duration_since(self.epoch.unwrap()).as_secs_f32() - nora::LEAD
        };
        // The Mac-only approach uses the same wall clock, controller,
        // submission and presented-time records as the original Nora route.
        #[cfg(all(feature = "moire-dev", target_os = "macos"))]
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
    // The first five legs are a single shot. Each subsequent cut gets its own warmup.
    pub fn advance(&mut self, s: &mut Session, now: Instant) -> bool {
        self.cpu = now;
        self.hud = 0.;
        let ready = if let Some(period) = self.continuous {
            self.advance_continuous(s, now, period)
        } else {
            self.advance_survey(s, now)
        };
        if ready && self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                self.thermal = (msg_send![info, thermalState], msg_send![info, isLowPowerModeEnabled]);
            }
            self.checked = Some(now);
        }
        ready
    }
    fn advance_survey(&mut self, s: &mut Session, now: Instant) -> bool {
        while self.cursor < self.order.len() {
            let n = self.order[self.cursor];
            let i = n % LEGS.len();
            let l = &LEGS[i];
            self.period = (n / LEGS.len()) as u8;
            let warm = route::warm(i);
            let elapsed = now
                .duration_since(*self.epoch.get_or_insert(now))
                .as_secs_f32();
            let t = if self.photos || self.diagnostic {
                l.photo
            } else {
                elapsed - warm
            };
            if t >= l.seconds {
                self.cursor += 1;
                self.epoch = Some(now - Duration::from_secs_f32(t - l.seconds));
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
    // Reuse the active T2 compositor, sRGB destination and full output extent.
    // A transparent HUD avoids burning run-local telemetry into the blind set.
    fn dusk_photo(cmd: &CommandBufferRef, d: &DeviceRef, base: &TextureRef,
                  overlay: &RenderPipelineStateRef) -> Option<Texture> {
        let desc = TextureDescriptor::new();
        desc.set_pixel_format(COLOR);
        desc.set_width(base.width());
        desc.set_height(base.height());
        desc.set_storage_mode(MTLStorageMode::Shared);
        desc.set_usage(MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead);
        let dst = super::render::allocate_texture(d, &desc)?;
        let clear = texture(d, [1,1], MTLPixelFormat::BGRA8Unorm, true)?;
        clear.replace_region(MTLRegion::new_2d(0,0,1,1), 0, [0u8;4].as_ptr().cast(), 4);
        let pass = RenderPassDescriptor::new();
        let color = pass.color_attachments().object_at(0)?;
        color.set_texture(Some(&dst));
        color.set_load_action(MTLLoadAction::DontCare);
        color.set_store_action(MTLStoreAction::Store);
        let enc = cmd.new_render_command_encoder(pass);
        enc.set_render_pipeline_state(overlay);
        enc.set_fragment_texture(0, Some(base));
        enc.set_fragment_texture(1, Some(&clear));
        enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        enc.end_encoding();
        Some(dst)
    }
    pub fn observe(
        &mut self,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        d: &DeviceRef,
        v: &View,
        base: &TextureRef,
        overlay: &RenderPipelineStateRef,
        fx: bool,
        input: [u32; 2],
        out: [u32; 2],
        stream: bool,
    ) {
        let aircraft = if v.pose.arc49 { "Arc49" } else { "Arc07" };
        if self.frames.is_empty() {
            eprintln!("Duo aircraft={aircraft}");
        }
        #[cfg(skyarc_t2)]
        if self.tour258 && (!v.rays || !fx || self.temporal.0 != self.frames.len() + 1) {
            eprintln!("Tour258 invalid RT or T2 submission={}", self.frames.len() + 1);
            self.interrupted = true;
        }
        if v.pose.arc49 != self.airframe {
            self.interrupted = true;
        }
        if self.dusk.is_some() {
            #[cfg(skyarc_t2)]
            if !v.rays || !fx || v.quality != 1 || v.camera != 0 || Some(v.period) != self.continuous
                || self.temporal.0 != self.frames.len() + 1
                || base.pixel_format() != MTLPixelFormat::RGBA16Float
                || [base.width() as u32, base.height() as u32] != out {
                self.interrupted = true;
                eprintln!("Dusk364 invalid Arc07 RT/T2 submission={}", self.frames.len()+1);
            }
            if !self.interrupted && self.capture() {
                self.picture = Self::dusk_photo(cmd, d, base, overlay);
                if self.picture.is_none() {
                    self.interrupted = true;
                    eprintln!("Dusk364 photo allocation failed");
                }
            }
        } else if self.capture() {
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
        let presented = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj, presentedTime] };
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
        let prefix=format!("{:02},{},{},{},{:.5},{x:.3},{y:.3},{z:.3},{:.3},{:.4},{:.2},{:.2},{:.2},{:.3},{:.3},{:.3},{:.3},{},{},{},{},{},{},{},{},{},{},{},{}",
        self.id,v.period,self.scene_name(i),
        (self.continuous.is_some() || (!self.airframe && LEGS[i].city)) as u8,self.local,v.pose.v.length(),self.pose.mach(),self.pose.bank,self.pose.yaw,-self.pose.pitch,
        self.cpu.elapsed().as_secs_f64()*1e3,self.hud,self.enc,self.wait,
        self.thermal.0,self.thermal.1,d.current_allocated_size(),stream as u8,std::mem::take(&mut self.rejected),
        v.quality,v.rays as u8,fx as u8,input[0],input[1],out[0],out[1]);
        let traffic=std::mem::take(&mut self.nora_stats);
        if self.continuous.is_some() {
            if self.frames.is_empty() {
                // Anchor real time at the first successful submission. Exclude
                // pipeline creation, first-city initialization and retry waits.
                let now = Instant::now();
                let start = self.epoch.replace(now).unwrap();
                eprintln!("{} startup_ms={:.3}", self.timing_name(), now.duration_since(start).as_secs_f64() * 1000.);
            }
            let (tiles, bytes, planar) = traffic;
            let (serial, shot) = (self.frames.len()+1, self.capture());
            let c = v.pose.p + v.eye;
            self.telemetry.push(format!("{serial},{:02},{:.5},{},{},{},{:.3},{:.3},{:.3},{:.3},{:.4},{},{aircraft},{:.4}",
                self.id,self.local,tiles,bytes,planar as u8,c.x,c.y,c.z,self.pose.agl(),v.pose.act[3],shot as u8,self.nora_throttle));
        }
        self.frames.push(Row { prefix, stamp, sample218: (self.sample218,traffic) });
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
        if self.continuous.is_some() {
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
        let cold = self.continuous.is_none() && self.cursor == 0 && self.cold_photo.is_none();
        let dir = if cold {
            let dir = self.path.join("warmup");
            fs::create_dir_all(&dir)?;
            dir
        } else {
            self.path.clone()
        };
        let dest = if let Some(d) = self.dusk {
            // observe() appended the row for this exact committed frame.
            let id = d.photo(self.frames.len()-1).filter(|&id| id == self.saved+1)
                .ok_or_else(|| io::Error::other("Dusk364 out-of-order capture"))?;
            dir.join(if d.clip { format!("{id:03}.png") } else { format!("{id:02}.png") })
        } else {
            dir.join(format!("{:02}.png", self.id))
        };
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
        if self.dusk.is_some() { self.saved += 1; }
        if cold {
            self.cold_photo = Some(
                self.frames
                    .pop()
                    .ok_or_else(|| io::Error::other("missing photo stamp"))?,
            );
        } else if self.continuous.is_none() {
            self.cursor += 1;
        }
        Ok(())
    }
    pub fn finished(&mut self, now: Instant) -> Option<io::Result<String>> {
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return None;
        }
        super::stages::reset();
        #[cfg(skyarc_t2)]
        if self.wants_temporal() {
            if let Some(d) = self.dusk {
                #[cfg(skyarc_dusk_study)]
                if d.track.from_day() {
                    if let Some((prior, at)) = self.day_change {
                        eprintln!("Dusk364 change route=dayhomes from=0 to=1 prior={prior} t={at:.8}");
                    } else {
                        self.interrupted = true;
                    }
                }
                let expected = if !self.photos { 0 } else if d.clip { 90 } else { 4 };
                self.interrupted |= self.saved != expected || self.frames.is_empty();
                eprintln!("Dusk364 route={} saved={} expected={expected}", d.track.name, self.saved);
            }
            eprintln!("{} temporal={} resets={} submitted={}", self.timing_name(),
                self.temporal.0, self.temporal.1, self.frames.len());
        }
        // The cadence writer publishes this line only after the named
        // stream has also flushed. Preserve the existing done/sealed order.
        Some(self.flush().map(|()| format!(
            "Duo done rows={} interrupted={}",
            self.frames.len(), self.interrupted
        )))
    }
    fn flush(&self) -> io::Result<()> {
        if self.continuous.is_some() {
            if self.telemetry.len() != self.frames.len() { return Err(io::Error::other("continuous telemetry mismatch")); }
            let mut out = io::BufWriter::new(fs::File::create(self.path.join("nora.csv"))?);
            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle")?;
            for line in &self.telemetry { writeln!(out,"{line}")?; }
            out.flush()?;
        }
        #[cfg(skyarc_dusk_study)]
        if self.collect_pages() {
            if self.pages.len() != self.frames.len() {
                return Err(io::Error::other("A07 page receipt count mismatch"));
            }
            let mut out = io::BufWriter::new(fs::File::create(self.path.join("pages.tsv"))?);
            writeln!(out,"serial\twant\tshade\tmask\tavenue\tshadow")?;
            for (i, p) in self.pages.iter().enumerate() {
                writeln!(out,"{}\t{:?}\t{:?}\t{:?}\t{}\t{:?}",
                    i+1, p.want, p.shade, p.mask, p.avenue, p.shadow)?;
            }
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
        #[cfg(skyarc_dusk_study)]
        if self.dusk.is_some() {
            let mut log=io::BufWriter::new(fs::File::create(self.path.join("dusk.csv"))?);
            writeln!(log,"serial,library,ready,active,pre,shaded,mask_tiles,shade_tiles,mask_instances,shade_instances,shade_id,grid_id")?;
            for (i,r) in self.frames.iter().enumerate() {
                let (s,_) = r.sample218;
                let a=s.dusk_crowns.unwrap_or_default();
                writeln!(log,"{},{},{},{},{},{},{},{},{},{},{},{}",i+1,s.library,s.clear_pair as u8,
                    s.dusk_crowns.is_some() as u8,a.pre,a.shaded,a.mask_tiles,a.shade_tiles,a.mask_instances,a.shade_instances,s.dusk_shade_id,s.dusk_grid_id)?;
            }
            log.flush()?;
        }
        self.write_rows(self.path.join("flight.csv"), &self.frames)
    }
    fn write_rows(&self, file: PathBuf, rows: &[Row]) -> io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather")?;
        for r in rows {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{},{}",
                r.prefix,
                s.present.unwrap_or(-1.),
                self.interrupted as u8,
                self.mist_test as u8,
                self.full_mirror as u8,
                self.photo_weather
            )?;
        }
        out.flush()
    }
}
