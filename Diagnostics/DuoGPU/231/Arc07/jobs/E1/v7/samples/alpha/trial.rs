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
// Arc07 Build 232. The route uses committed, zero-based formal frames only.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Capture232 {
    Two60,
    Fixed,
}

impl Capture232 {
    fn parse(args: &[String]) -> Result<Option<Self>, ()> {
        // Client::new passes std::env::args(), including the executable.
        let tail = args.get(1..).ok_or(())?;
        // Nonempty test argv must match a complete vector. No legacy modes,
        // duplicate selectors or equals syntax may fall through to Trial.
        if tail.is_empty() { return Ok(None); }
        let values = tail.iter().map(String::as_str).collect::<Vec<_>>();
        match values.as_slice() {
            ["--quality", "1", "--duo", "nora-photos", "--run", label,
             "--only-period", period, "--experiment219", arm @ ("F" | "FN"),
             "--settle-photos225", "--capture232", profile] if Self::label(label, arm) => {
                match (*period, *profile) {
                    ("0", "two60") => Ok(Some(Self::Two60)),
                    ("1", "fixed") => Ok(Some(Self::Fixed)),
                    _ => Err(()),
                }
            }
            ["--quality", "1", "--duo", "nora", "--run", label,
             "--only-period", "0", "--experiment219", arm @ ("F" | "FN")]
                if Self::label(label, arm) => Ok(None),
            _ => Err(()),
        }
    }

    fn label(s: &str, arm: &str) -> bool {
        s.strip_prefix("ArcF232-").and_then(|s| s.strip_prefix(arm))
            .and_then(|s| s.strip_prefix('-')).is_some_and(|tail| !tail.is_empty())
            && s.len() <= 48
            && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
    }

    fn name(self) -> &'static str {
        match self { Self::Two60 => "two60", Self::Fixed => "fixed" }
    }

    fn motion(self, i: usize) -> bool {
        self == Self::Two60 && matches!(i, 228..=287 | 459..=518)
    }

    fn count(self) -> usize {
        match self { Self::Two60 => 123, Self::Fixed => 5 }
    }

    fn names(self, i: usize) -> Vec<String> {
        let mut out = Vec::new();
        if let Some(k) = nora::PHOTOS.iter().position(|&j| i == j) {
            out.push(format!("Nora-{:02}.png", k + 1));
        }
        if self.motion(i) { out.push(format!("Motion/frame-{i:04}.png")); }
        out
    }
}

// I2 motion219: inclusive, zero-based, excluding the fixed lead.
fn parse_motion219(args: &[String], mode: &str) -> Result<Option<(usize, usize)>, ()> {
    let mut flags = args.iter().enumerate().filter(|(_, a)|
        matches!(a.as_str(),"--motion219"|"--motion") || a.starts_with("--motion219=") || a.starts_with("--motion="));
    let Some((pos, key)) = flags.next() else { return Ok(None) };
    if !matches!(key.as_str(),"--motion219"|"--motion") || flags.next().is_some() || mode != "nora-photos"
        || args.iter().any(|a| a.starts_with("--gp219") || matches!(a.as_str(),
            "--meter-recover" | "--v3-proof" | "--v3-hiz" | "--map-cut219"))
        || args.windows(2).any(|p| p[0] == "--experiment219" &&
            !matches!(p[1].as_str(), "A" | "VS" | "VO" | "V" | "G" | "GS" | "FS" | "F" | "F2"))
    {
        return Err(());
    }
    let (lo, hi) = args.get(pos + 1).ok_or(())?.split_once('-').ok_or(())?;
    let index = |s: &str| -> Result<usize, ()> {
        if !s.bytes().all(|b| b.is_ascii_digit()) { return Err(()) }
        s.parse::<usize>().map_err(|_| ())
    };
    let (lo, hi) = (index(lo)?, index(hi)?);
    if lo > hi || hi >= 630 || hi - lo >= 32 { return Err(()) }
    Ok(Some((lo, hi)))
}

pub(super) struct Trial {
    capture232: Option<Box<Run232>>,
    motion219: Option<(usize, usize)>,
    pub photos: bool,
    settled_photos225: bool,
    nora: Option<u8>,
    nora_throttle: f64,
    pub nora_stats: (u32, u64, bool),
    pub sample218: super::lab218::Stats,
    telemetry: Vec<String>,
    probe219: Option<Probe219>,
    expected_quality219: u8,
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
    gp219_east: bool,
    thermal: (isize, i8),
    checked: Option<Instant>,
}
impl Trial {
    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        let Ok(capture232) = Capture232::parse(args) else {
            eprintln!("Duo save error capture232 arguments");
            return None;
        };
        let Ok(motion219) = parse_motion219(args, mode) else {
            eprintln!("Duo save error --motion219 requires non-GP nora-photos and 0..629 LO-HI (1..32 frames)");
            return None;
        };
        // GP219 is never an arm for timing, stages, meters or gameplay.
        let gp219 = arg("--experiment219") == Some("GP")
            && args.iter().filter(|a| a.as_str() == "--experiment219").count() == 1;
        if !super::gp219::configure(args, mode, gp219) {
            eprintln!("Duo save error GP219 invalid or unavailable diagnostic plane");
            return None;
        }
        if gp219 && (!matches!(mode, "photos" | "nora-photos")
            || args.iter().filter(|a| a.as_str() == "--duo").count() != 1
            || args.iter().any(|a| matches!(a.as_str(), "--rt-off" | "--meter" | "--verify" | "--verify-tour" |
                "--map" | "--drone" | "--arc49" | "--full-mirror" | "--mist-test" | "--photo-weather" |
                "--experiment218" | "--meter-recover" | "--diag219" | "--v3-proof" | "--v3-hiz" | "--dynamic219"))) {
            eprintln!("Duo save error GP219 requires an RT photo trial");
            return None;
        }
        let airframe = mode == "airframe" && cfg!(feature = "arc49");
        let nora = if matches!(mode, "nora" | "nora-photos" | "nora-stages") {
            let unique = |key: &str| {
                let n = args.iter().filter(|v| v.as_str() == key).count();
                n == 0 || (n == 1 && arg(key).is_some_and(|v| !v.starts_with("--")))
            };
            if !["--duo", "--quality", "--only-period", "--run", "--experiment219"].iter().all(|k| unique(k))
                || !matches!(arg("--quality").unwrap_or("1"), "1" | "2")
                || !matches!(arg("--only-period").unwrap_or("1"), "0" | "1")
                || args.iter().any(|a| matches!(a.as_str(),
                    "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror" |
                    "--period" | "--rt-off" | "--verify" | "--verify-tour" | "--meter" |
                    "--arc49" | "--drone" | "--map" | "--experiment218" | "--cold"))
                || (mode == "nora" && arg("--experiment219") == Some("GP"))
            {
                eprintln!("Duo save error invalid Nora arguments");
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok()?)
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
        let label = arg("--run")
            .filter(|s| {
                !s.is_empty()
                    && s.len() <= 48
                    && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            })
            .unwrap_or(mode);
        let auto;
        let label = if nora.is_some() && arg("--run").is_none() {
            auto = format!("nora-{}", std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH).ok()?.as_nanos());
            auto.as_str()
        } else {
            if nora.is_some() && arg("--run") != Some(label) {
                eprintln!("Duo save error invalid run label");
                return None;
            }
            label
        };
        let mut probe219 = nora.map(|_| Probe219::new(args, label, mode));
        let probe = probe219.as_mut()?;
        if !cfg!(target_os = "ios") || probe.meta["build"] != "232" || probe.meta["recovery"] != false {
            eprintln!("Duo save error capture232 requires iOS 232");
            return None;
        }
        if let Some(profile) = capture232 {
            probe.meta["capture232"] = profile.name().into();
        }
        let path = PathBuf::from(std::env::var_os("HOME")?)
            .join("Documents/SkyTrials")
            .join(label);
        // Never let a failed or late capture reuse another run's files.
        if gp219 || nora.is_some() {
            if let Err(e) = fs::create_dir_all(path.parent()?).and_then(|_|fs::create_dir(&path)) {
                eprintln!("Duo save error Nora directory: {e}");
                return None;
            }
        } else if let Err(e) = fs::create_dir_all(&path) {
            eprintln!("Duo directory: {e}");
            return None;
        }
        if motion219.is_some() || capture232 == Some(Capture232::Two60) {
            if let Err(e) = fs::create_dir(path.join("Motion")) {
                eprintln!("Duo save error Motion directory: {e}");
                return None;
            }
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        Some(Self {
            motion219,
            photos,
            settled_photos225: mode=="nora-photos" && args.iter().any(|a|a=="--settle-photos225"),
            airframe,
            photo_weather,
            nora,
            nora_throttle: 0.,
            nora_stats: (0, 0, false),
            sample218: Default::default(),
            telemetry: vec![],
            probe219,
            capture232: capture232.map(|m| Box::new(Run232::new(m))),
            expected_quality219: arg("--quality").and_then(|q| q.parse().ok()).unwrap_or(1),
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
            gp219_east: gp219 && mode == "nora-photos"
                && args.iter().any(|a| a == "--gp219-east-window"),
            thermal: (-1, -1),
            checked: None,
        })
    }
    pub fn camera(&self, sample: &crate::session::Sample, aspect: f32) -> (glam::Vec3, glam::Mat4, u8) {
        use glam::{Mat4, Vec2, Vec3};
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
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }
    pub fn rejected(&mut self) {
        self.rejected += 1
    }
    pub fn inspecting_arc49(&self) -> bool { self.airframe }
    pub fn settle(&self) -> bool {
        self.settled_photos225 || (self.nora.is_none() && (self.photos || self.diagnostic))
    }
    pub(super) fn record_tiles225(&mut self, scene: &super::scene::Scene) {
        if self.photos && (self.capture() || self.motion_index219(self.frames.len()).is_some()) {
            let cold=self.nora.is_none() && self.cursor==0 && self.cold_photo.is_none();
            // Match nora.csv accumulated uploads, including canceled attempts.
            let (n,b) = if self.capture232.is_some() {
                (self.nora_stats.0, self.nora_stats.1)
            } else { scene.uploaded() };
            if let Some(p) = self.capture232.as_mut().and_then(|r| r.pending.as_mut()) {
                p.active = scene.photo_tiles225();
            }
            eprintln!("S07Tiles shot={:02} cold={cold} t={:.5} settled={} pending={} uploads={n} charged={b} active={:?}",
                self.id, self.local, self.settle(), scene.streaming(), scene.photo_tiles225());
        }
    }
    pub(super) fn wants_gp219(&self) -> bool {
        !self.interrupted && (self.capture() ||
            (self.gp219_east && (550..580).contains(&(self.frames.len()+1))))
    }
    fn motion_index219(&self, frame: usize) -> Option<usize> {
        if let Some(run) = &self.capture232 {
            let index = frame.checked_sub(60)?;
            return run.mode.motion(index).then_some(index);
        }
        let (lo, hi) = self.motion219?;
        let index = frame.checked_sub((nora::LEAD * 30.) as usize)?;
        (lo..=hi).contains(&index).then_some(index)
    }
    fn capture(&self) -> bool {
        self.photos && (self.nora.is_none() ||
            nora::PHOTOS.contains(&self.frames.len().wrapping_sub((nora::LEAD * 30.) as usize)))
    }
    // Clock, simulation, chase, caches and streaming stay live at all markers.
    // Index deterministic captures by committed frames, retrying a lost drawable.
    fn advance_nora(&mut self, s: &mut Session, now: Instant, period: u8) -> bool {
        if self.interrupted { return false; }
        if self.epoch.is_none() {
            *s = Session::new(10, true);
            self.epoch = Some(now);
        }
        if s.weather != 0 || s.visibility != 0 || s.is_arc49() || s.is_quad() {
            self.interrupted = true;
            return false;
        }
        self.period = period;
        self.local = if self.frames.is_empty() || self.photos || self.diagnostic {
            // Keep exact frame boundaries shared with the offline 30 Hz replay.
            nora::frame_time(self.frames.len())
        } else {
            now.duration_since(self.epoch.unwrap()).as_secs_f32() - nora::LEAD
        };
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
        let ready = if let Some(period) = self.nora {
            self.advance_nora(s, now, period)
        } else {
            self.advance_survey(s, now)
        };
        if ready && self.nora.is_none() && self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                let low:objc::runtime::BOOL=msg_send![info, isLowPowerModeEnabled];
                self.thermal = (msg_send![info, thermalState], (low!=objc::runtime::NO) as i8);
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
        if self.frames.is_empty() {
            eprintln!("Duo aircraft={aircraft}");
        }
        if let Some(period) = self.nora {
            let q=self.expected_quality219;
            let size=if q==1 {[1536,1081]} else {[2853,2007]};
            let lib=if q==1 {2+period} else {1};
            if v.quality!=q || v.period!=period || v.preview || v.map || !v.rays || fx!=(q==1)
                || self.sample218.library!=lib || input!=size || out!=[2853,2007]
                || [base.width() as u32,base.height() as u32]!=out
                || [drawable.texture().width() as u32,drawable.texture().height() as u32]!=out
            {
                eprintln!("Duo Nora mismatch q={} period={} rt={} fx={} lib={} {:?} -> {:?}",
                    v.quality,v.period,v.rays,fx,self.sample218.library,input,out);
                self.interrupted=true;
            }
        }
        if v.pose.arc49 != self.airframe {
            self.interrupted = true;
        }
        if self.capture232.is_some() {
            let lib = self.sample218.library;
            let requested = super::lab218::requested();
            if self.interrupted || v.camera != 0 || v.map || v.preview || !v.rays || !fx
                || !matches!(requested, "F" | "FN")
                || super::lab218::actual_for(lib) != requested
                || super::lab218::actual() != requested || !super::lab218::partial().is_empty()
                || super::lab218::content() != "9000037dfb342b05"
                || super::lab218::resources() != "b7223c8befd5f07a"
                || base.pixel_format() != COLOR
            {
                self.interrupted = true;
                eprintln!("Duo save error capture232 wrong source or view");
                return;
            }
        }
        // Only the readback gate expands. capture() still defines shot and GP identity.
        if self.capture() || (!self.interrupted && self.motion_index219(self.frames.len()).is_some()) {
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
        self.id,v.period,if self.nora.is_some() { nora::LABELS[i] } else if self.airframe { AIRFRAME_SHOTS[i].0 } else { LEGS[i].name },
        (self.nora.is_some() || (!self.airframe && LEGS[i].city)) as u8,self.local,v.pose.v.length(),self.pose.mach(),self.pose.bank,self.pose.yaw,-self.pose.pitch,
        self.cpu.elapsed().as_secs_f64()*1e3,self.hud,self.enc,self.wait,
        self.thermal.0,self.thermal.1,d.current_allocated_size(),stream as u8,std::mem::take(&mut self.rejected),
        v.quality,v.rays as u8,fx as u8,input[0],input[1],out[0],out[1]);
        let traffic=std::mem::take(&mut self.nora_stats);
        if self.nora.is_some() {
            if self.frames.is_empty() {
                // Anchor real time at the first successful submission. Exclude
                // pipeline creation, first-city initialization and retry waits.
                let now = Instant::now();
                let start = self.epoch.replace(now).unwrap();
                let startup=now.duration_since(start).as_secs_f64()*1000.;
                if let Some(probe)=&mut self.probe219 {
                    probe.meta["startup_ms"]=startup.into();
                    probe.meta["gpu"]=d.name().to_string().into();
                    probe.meta["period"]=v.period.into();
                    probe.meta["quality"]=v.quality.into();
                }
                eprintln!("Nora startup_ms={startup:.3}");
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
    pub fn save_photo(&mut self, cmd: &CommandBufferRef,
        gp219: Option<&super::gp219::Targets>) -> io::Result<()> {
        // The existing Nora-04 pair occupies serial 565. Optional raw-only
        // rows cover the other 29 east-bank poses, never change photo IDs.
        if self.gp219_east && self.picture.is_none() && !self.interrupted
            && (550..580).contains(&self.frames.len())
        {
            let targets = gp219.ok_or_else(|| io::Error::other("GP219 missing target"))?;
            cmd.wait_until_completed();
            let folder = self.path.join("GP-East");
            fs::create_dir_all(&folder)?;
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: true, cold: false,
                run: &self.path,
            };
            frame.write(cmd, targets, &folder.join(format!("frame-{:04}.gp219", frame.serial)))?;
        }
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
        // observe has appended the committed row. Reuse its one readback.
        let motion = self.frames.len().checked_sub(1).and_then(|frame| self.motion_index219(frame));
        let motion_path = |i: usize| dir.join("Motion").join(format!("frame-{i:04}.png"));
        let dest = if let Some(i) = motion.filter(|i| !nora::PHOTOS.contains(i)) {
            motion_path(i)
        } else if self.nora.is_some() {
            dir.join(format!("Nora-{:02}.png",self.id))
        } else {
            dir.join(format!("{:02}.png",self.id))
        };
        let file = if self.capture232.is_some() {
            fs::File::create_new(&dest)?
        } else { fs::File::create(&dest)? };
        let mut buffer219 = io::BufWriter::new(file);
        let mut png = png::Encoder::new(
            &mut buffer219,
            w as u32,
            h as u32,
        );
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.set_compression(png::Compression::Fast);
        let mut writer = png.write_header()?;
        writer.write_image_data(&bytes)?;
        writer.finish()?;
        buffer219.flush()?;
        drop(buffer219);
        if let Some(i) = motion.filter(|i| nora::PHOTOS.contains(i)) {
            // The numbered PNG is final. Copy encoded bytes, never the texture again.
            if self.capture232.is_some() {
                let mut from = fs::File::open(&dest)?;
                let mut to = fs::File::create_new(motion_path(i))?;
                if io::copy(&mut from, &mut to)? != from.metadata()?.len() {
                    return Err(io::Error::other("capture232 overlap copy"));
                }
                to.flush()?;
                to.sync_data()?;
            } else { fs::copy(&dest, motion_path(i))?; }
        }
        if self.capture232.is_some() { self.record232(&dest, &bytes, cmd)?; }
        if let Some(targets) = gp219 {
            if self.interrupted {
                return Err(io::Error::other("GP219 interrupted capture"));
            }
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: self.nora.is_some(),
                cold, run: &self.path,
            };
            frame.write(cmd, targets, &dest.with_extension("gp219"))?;
        }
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
        if self.end.is_none() {
            if let Some(probe) = &mut self.probe219 { probe.finish_power(); }
        }
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return false;
        }
        super::stages::reset();
        match self.flush() {
            Ok(()) => eprintln!(
                "Duo done rows={} interrupted={}",
                self.frames.len(),
                self.interrupted
            ),
            Err(e) => eprintln!("Duo save error {e}"),
        }
        true
    }
    fn flush(&self) -> io::Result<()> {
        // Snapshot each row once. No lock survives the collection.
        let stamps: Vec<Stamp> = self.frames.iter().map(|r| *r.stamp.lock().unwrap()).collect();
        if self.nora.is_some() {
            if self.telemetry.len() != self.frames.len() { return Err(io::Error::other("Nora telemetry mismatch")); }
            let mut out = io::BufWriter::new(fs::File::create(self.path.join("nora.csv"))?);
            let probe=self.probe219.as_ref().ok_or_else(||io::Error::other("missing Nora probe"))?;
            if probe.submissions.len()!=self.frames.len() {
                return Err(io::Error::other("Nora submission count mismatch"));
            }
            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed")?;
            for ((line,sub),stamp) in self.telemetry.iter().zip(&probe.submissions).zip(&stamps) {
                let seen=stamp.present.is_some();
                let displayed=stamp.present.is_some_and(|t| t>0.);
                writeln!(out,"{line},{:.8},{},{},{},{},{:.3},{},{}",sub.time,sub.in_flight,
                    sub.battery,sub.footprint,sub.peak,sub.age_ms,seen as u8,displayed as u8)?;
            }
            out.flush()?;
        }
        if let Some(row) = &self.cold_photo {
            self.write_rows(
                self.path.join("warmup/flight.csv"),
                std::slice::from_ref(row),
                &[*row.stamp.lock().unwrap()],
            )?;
        }
        if let Some(row) = &self.cold_photo {
            let mut ext = io::BufWriter::new(fs::File::create(self.path.join("warmup/route218.csv"))?);
            writeln!(ext,"serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin")?;
            let arm=super::lab218::arm();
            let requested=super::lab218::requested();
            let requested=if requested.bytes().all(|b|b.is_ascii_alphanumeric()) {requested} else {"INVALID"};
            let actual=super::lab218::actual();
            let resources=super::lab218::resources();
            for (i,r) in std::iter::once(row).enumerate() {
                let (s,(n,b,m))=r.sample218;
                let sha=super::lab218::lib_sha(s.library);
                let origin=super::lab218::lib_origin(s.library);
                writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{},{requested},{actual},{sha},{resources},{origin}",i+1,s.library,m as u8,
                    s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;
            }
            ext.flush()?;
        }
        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);
        writeln!(ext,"serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin")?;
        let arm=super::lab218::arm();
        let requested=super::lab218::requested();
        let requested=if requested.bytes().all(|b|b.is_ascii_alphanumeric()) {requested} else {"INVALID"};
        let actual=super::lab218::actual();
        let resources=super::lab218::resources();
        for (i,r) in self.frames.iter().enumerate() {
            let (s,(n,b,m))=r.sample218;
            let sha=super::lab218::lib_sha(s.library);
            let origin=super::lab218::lib_origin(s.library);
            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{},{requested},{actual},{sha},{resources},{origin}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;
        }
        ext.flush()?;
        self.write_rows(self.path.join("flight.csv"), &self.frames, &stamps)?;
        if let Some(run) = &self.capture232 {
            run.finish(&self.path, self.interrupted)?;
        }
        if let Some(probe)=&self.probe219 {
            probe.save(&self.path, self.interrupted)?;
        }
        Ok(())
    }
    fn write_rows(&self, file: PathBuf, rows: &[Row], stamps: &[Stamp]) -> io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather")?;
        for (i,(r,s)) in rows.iter().zip(stamps).enumerate() {
            let adjusted;
            let prefix = if let Some(probe) = &self.probe219 {
                // Prefix contains the 218 survey fields. Nora samples come
                // from this row's post-commit observation.
                let sub = &probe.submissions[i];
                let mut fields: Vec<_> = r.prefix.split(',').collect();
                let heat = sub.thermal.to_string();
                let low = sub.low_power.to_string();
                fields[17] = &heat;
                fields[18] = &low;
                adjusted = fields.join(",");
                adjusted.as_str()
            } else { r.prefix.as_str() };
            let (a, b, code) = s.gpu.unwrap_or_default();
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{},{}",
                prefix,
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

// I2-219. CPU-only observation. No new Metal command, resource or wait.
#[link(name = "QuartzCore", kind = "framework")]
extern "C" {
    fn CACurrentMediaTime() -> f64;
}

#[derive(Default)]
struct Submission219 {
    time: f64,
    in_flight: usize,
    battery: isize,
    thermal: isize,
    low_power: i8,
    footprint: u64,
    peak: u64,
    age_ms: f64,
}

// task_info takes a count in natural_t units. The SDK's TASK_VM_INFO rev3
// ends after 21 ledger fields. Request exactly that prefix (84 32-bit words).
// u64 slots 18 and 21 are phys_footprint and ledger_phys_footprint_peak.
// Return zero on failure; the validator cannot mistake it for a measurement.
fn memory219() -> (u64, u64) {
    extern "C" {
        static mach_task_self_: u32;
        fn task_info(task: u32, flavor: u32, out: *mut i32, count: *mut u32) -> i32;
    }
    let mut words = [0u64; 42];
    let mut count = (words.len() * 2) as u32;
    let rc = unsafe { task_info(mach_task_self_, 22, words.as_mut_ptr().cast(), &mut count) };
    if rc == 0 && count >= 44 {
        (words[18], words[21])
    } else {
        (0, 0)
    }
}

struct Probe219 {
    meta: serde_json::Value,
    #[cfg(target_os = "ios")]
    restore: bool,
    vm: (u64, u64),
    power: (isize, isize, i8),
    pending: Option<(f64, usize)>,
    checked: Option<Instant>,
    submissions: Vec<Submission219>,
}

#[cfg(target_os = "ios")]
impl Drop for Probe219 {
    fn drop(&mut self) {
        if self.restore {
            unsafe {
                let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
                let _: () = msg_send![device, setBatteryMonitoringEnabled: objc::runtime::NO];
            }
        }
    }
}

impl Probe219 {
    fn new(args: &[String], run: &str, mode: &str) -> Self {
        #[allow(unused_mut)]
        let mut meta = serde_json::json!({
            "schema": 1, "run":run, "mode":mode,
            "selectors": args.iter().filter(|arg| arg.as_str()=="--experiment219").count(),
            "startup_ms": null,
            "recovery":std::env::args().any(|arg|arg=="--meter-recover"),
        });
        #[cfg(target_os = "ios")]
        let restore = unsafe {
            use objc::runtime::{BOOL, NO, YES};
            use std::ffi::{c_char, c_void, CStr};
            extern "C" {
                fn sysctlbyname(
                    name: *const c_char,
                    old: *mut c_void,
                    len: *mut usize,
                    new: *mut c_void,
                    newlen: usize,
                ) -> i32;
            }
            let mut model = [0u8; 128];
            let mut len = model.len();
            if sysctlbyname(
                c"hw.machine".as_ptr(),
                model.as_mut_ptr().cast(),
                &mut len,
                std::ptr::null_mut(),
                0,
            ) == 0
            {
                if let Ok(s) = CStr::from_bytes_until_nul(&model) {
                    meta["model"] = s.to_string_lossy().into_owned().into();
                }
            }
            let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
            let enabled: BOOL = msg_send![device, isBatteryMonitoringEnabled];
            if enabled == NO {
                let _: () = msg_send![device,setBatteryMonitoringEnabled:YES];
            }
            let bundle: *mut Object = msg_send![class!(NSBundle), mainBundle];
            let key: *mut Object =
                msg_send![class!(NSString),stringWithUTF8String:c"CFBundleVersion".as_ptr()];
            let version: *mut Object = msg_send![bundle,objectForInfoDictionaryKey:key];
            let os: *mut Object = msg_send![device, systemVersion];
            for (name, obj) in [("build", version), ("os", os)] {
                if !obj.is_null() {
                    let bytes: *const c_char = msg_send![obj, UTF8String];
                    if !bytes.is_null() {
                        meta[name] = CStr::from_ptr(bytes).to_string_lossy().into_owned().into();
                    }
                }
            }
            enabled == NO
        };
        Self {
            meta,
            #[cfg(target_os = "ios")]
            restore,
            vm: (0, 0),
            power: (0, -1, -1),
            pending: None,
            checked: None,
            submissions: Vec::with_capacity(3000),
        }
    }

    // Main thread only, after commit or at the end of a run.
    fn read_power() -> (isize, isize, i8) {
        #[cfg(target_os = "ios")]
        unsafe {
            let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
            let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
            let low: objc::runtime::BOOL = msg_send![info, isLowPowerModeEnabled];
            (
                msg_send![device, batteryState],
                msg_send![info, thermalState],
                (low != objc::runtime::NO) as i8,
            )
        }
        #[cfg(not(target_os = "ios"))]
        {
            (0, -1, -1)
        }
    }

    fn committed(&mut self) {
        let Some((time, in_flight)) = self.pending.take() else {
            return;
        };
        let now = Instant::now();
        if self
            .checked
            .is_none_or(|prev| now.duration_since(prev) >= Duration::from_millis(500))
        {
            self.vm = memory219();
            self.power = Self::read_power();
            self.checked = Some(now);
        }
        let (battery, thermal, low_power) = self.power;
        self.submissions.push(Submission219 {
            time,
            in_flight,
            battery,
            thermal,
            low_power,
            footprint: self.vm.0,
            peak: self.vm.1,
            age_ms: now.duration_since(self.checked.unwrap()).as_secs_f64() * 1000.,
        });
    }

    fn finish_power(&mut self) {
        let (battery, thermal, low_power) = Self::read_power();
        self.meta["end_battery_state"] = battery.into();
        self.meta["end_thermal"] = thermal.into();
        self.meta["end_low_power"] = low_power.into();
    }

    // Recovery evidence is read only after flight. Keep malformed or absent
    // records out of success paths without dropping the interrupted CSVs.
    fn handoff(&self, path: &std::path::Path) -> Option<serde_json::Value> {
        let label = self.meta["run"].as_str()?.strip_suffix("-nora")?;
        let dir = path.parent()?.join(label);
        let load = |name: &str| -> Option<serde_json::Value> {
            serde_json::from_slice(&fs::read(dir.join(name)).ok()?).ok()
        };
        let checks = load("checks.json")?;
        let device = load("device.json")?;
        if !["run", "build", "mode", "status", "library_sha256"]
            .iter()
            .all(|k| checks[*k] == device[*k])
        {
            return None;
        }
        let mut handoff = serde_json::json!({
            "live": checks["resources"]["live"],
            "app_libraries": device["app_libraries"],
        });
        for k in [
            "run",
            "build",
            "mode",
            "status",
            "reason",
            "errors",
            "injected",
            "submitted",
            "completed",
            "retired",
            "seal_before",
            "seal_after",
            "recovery_safe",
            "drift_version",
            "dvfs_guard",
            "content_bound",
            "backgrounded",
            "missing_callback",
            "metal_error",
            "metadata_stable",
            "recovery_requested",
        ] {
            handoff[k] = checks[k].clone();
        }
        Some(handoff)
    }

    fn save(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        let mut meta = self.meta.clone();
        meta["lab"] =
            serde_json::from_str(&super::lab218::meta_json()).map_err(io::Error::other)?;
        meta["interrupted"] = interrupted.into();
        if meta["recovery"] == true {
            meta["meter_handoff"] = self.handoff(path).unwrap_or_default();
        }
        meta["rows"] = self.submissions.len().into();
        let (current, peak) = memory219();
        meta["end_footprint_bytes"] = current.into();
        meta["process_peak_bytes"] = peak.into();
        // After flight and all BufWriters have flushed. Bind each ordered
        // output to this run before writing the final metadata marker.
        let mut files: Vec<String> = vec![
            "flight.csv".into(),
            "nora.csv".into(),
            "route218.csv".into(),
        ];
        if meta["mode"] == "nora-stages" {
            files.push("stages.csv".into());
        }
        if meta["mode"] == "nora-photos" {
            files.extend((1..=nora::PHOTOS.len()).map(|i| format!("Nora-{i:02}.png")));
        }
        let recording = meta.get("capture232").is_some();
        if recording {
            files.push("capture232.jsonl".into());
            if meta["capture232"] == "two60" {
                for i in (228..=287).chain(459..=518) {
                    files.push(format!("Motion/frame-{i:04}.png"));
                }
            }
        }
        let mut hashes = serde_json::Map::new();
        let mut sums = serde_json::Map::new();
        for name in files {
            let mut crc = flate2::Crc::new();
            if recording {
                let file = match fs::File::open(path.join(&name)) {
                    Ok(file) => file,
                    Err(e) if interrupted && e.kind() == io::ErrorKind::NotFound => continue,
                    Err(e) => return Err(e),
                };
                let digest = sha232::digest_reader(file, |part| crc.update(part))?;
                hashes.insert(name.clone(), digest.into());
                sums.insert(name, format!("{:08x}", crc.sum()).into());
                continue;
            }
            match fs::read(path.join(&name)) {
                Ok(bytes) => crc.update(&bytes),
                Err(e) if interrupted && e.kind() == io::ErrorKind::NotFound => continue,
                Err(e) => return Err(e),
            }
            sums.insert(name, format!("{:08x}", crc.sum()).into());
        }
        meta["files_crc32"] = sums.into();
        if recording { meta["files_sha256"] = hashes.into(); }
        let bytes = serde_json::to_vec_pretty(&meta).map_err(io::Error::other)?;
        let tmp = path.join("nora219.json.part");
        fs::File::create_new(&tmp)?.write_all(&bytes)?;
        fs::rename(tmp, path.join("nora219.json"))?;
        if recording {
            eprintln!("Duo232 manifest run={} sha256={}", meta["run"].as_str().unwrap_or(""), sha232::sha256_hex(&bytes));
        }
        Ok(())
    }
}

impl Trial {
    pub(super) fn submitting(&mut self, pending: &std::collections::VecDeque<CommandBuffer>) {
        if let Some(probe) = &mut self.probe219 {
            // An allocation failure exits observe before creating a row or handler.
            if self.frames.len() == probe.submissions.len() + 1 && probe.pending.is_none() {
                // The renderer retires this queue in order before checking IN_FLIGHT.
                // Callback scheduling is independent of command retirement.
                probe.pending = Some((unsafe { CACurrentMediaTime() }, pending.len() + 1));
            }
        }
    }

    pub(super) fn committed219(&mut self) {
        if let Some(probe) = &mut self.probe219 {
            probe.committed();
        }
    }
}

// Observations of existing CPU submissions only. Neither object nor hit IDs.
#[derive(Default, serde::Serialize)]
pub(super) struct Bindings232 {
    serial: usize,
    main: Option<serde_json::Value>,
    mirror: Option<serde_json::Value>,
    draws_main: Vec<(usize, String, u32, u32, u32, u32)>,
    draws_mirror: Vec<(usize, String, u32, u32, u32, u32)>,
    pub(super) vehicles: Option<Vec<[u32; 11]>>,
    pub(super) fine: Vec<usize>,
    active: Vec<usize>,
    // Object addresses only serve same-process equality checks. Never serialized.
    #[serde(skip)]
    handles: Option<Vec<[usize; 2]>>,
    #[serde(skip)]
    invalid: bool,
}

impl Bindings232 {
    fn buffers(m: &super::geometry::Geometry) -> Option<[usize; 2]> {
        // On the frozen source only VO can have a witness buffer. It always
        // widens UInt16 to UInt32. Fail closed if either condition changes.
        if m.generation219() != 0 || m.index_bytes219() != m.main_index_bytes219() {
            return None;
        }
        let (_, i) = m.witness_indices219();
        use foreign_types::ForeignTypeRef;
        let vertex = ForeignTypeRef::as_ptr(&*m.v) as usize;
        let index = ForeignTypeRef::as_ptr(&**i) as usize;
        (vertex != 0 && index != 0 && vertex != index).then_some([vertex, index])
    }

    pub(super) fn bind(
        &mut self, mirror: bool, epoch: u64, u: &super::frame::Uniforms, v: &View,
        dimensions: [u32; 2], library: u8, sizes20: [u32; 3], hardware: bool,
        city: &[super::geometry::Geometry],
    ) {
        let globals: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        let slot = if mirror { &mut self.mirror } else { &mut self.main };
        // Duplicate encodes are not silently replaced.
        if slot.is_some() || globals.len() != 192 || epoch == 0 {
            *slot = Some(serde_json::Value::Null);
            return;
        }
        let Some(handles) = city.iter().map(Self::buffers).collect::<Option<Vec<_>>>() else {
            self.invalid = true;
            return;
        };
        if self.handles.as_ref().is_some_and(|prior| prior != &handles) {
            self.invalid = true;
            return;
        }
        self.handles = Some(handles);
        let pages: Vec<_> = city.iter().enumerate().map(|(page, m)| {
            let (_, index) = m.witness_indices219();
            (page, m.v.length(), index.length(), m.main_index_bytes219(), m.facade)
        }).collect();
        *slot = Some(serde_json::json!({
            "pages":pages,
            "epoch":epoch, "lib":library, "origin":super::lab218::lib_origin(library),
            "sha":super::lab218::lib_sha(library), "sizes20":sizes20, "hw":hardware,
            "view":if mirror { "mirror" } else { "main" }, "size":dimensions,
            "camera":v.camera, "map":v.map, "preview":v.preview,
            "period":v.period, "quality":v.quality, "arc49":v.pose.arc49,
            "globals":globals
        }));
    }

    pub(super) fn draw(
        &mut self, mirror: bool, page: usize, pipe: &RenderPipelineStateRef,
        m: &super::geometry::Geometry, start: u32, end: u32,
    ) {
        if start >= end { return; }
        if self.handles.as_ref().and_then(|h| h.get(page)).copied() != Self::buffers(m)
            || self.handles.as_ref().is_none_or(|h| page >= h.len()) {
            self.invalid = true;
            return;
        }
        let draws = if mirror { &mut self.draws_mirror } else { &mut self.draws_main };
        draws.push((page, pipe.label().to_owned(), m.main_index_bytes219(), start, end, m.len));
    }
}

struct Run232 {
    mode: Capture232,
    pending: Option<Box<Bindings232>>,
    rows: usize,
    bytes: u64,
    out: Option<io::BufWriter<fs::File>>,
    handles: Option<Vec<[usize; 2]>>,
}

impl Run232 {
    fn new(mode: Capture232) -> Self {
        Self { mode, pending: None, handles: None, rows: 0, bytes: 0, out: None }
    }

    // One synchronous readback, one encoded PNG and one observation at a time.
    // A terminated flight leaves only a partial file and no successful marker.
    fn append(&mut self, path: &std::path::Path, row: serde_json::Value) -> io::Result<()> {
        let mut line = serde_json::to_vec(&row).map_err(io::Error::other)?;
        line.push(b'\n');
        let total = self.bytes.saturating_add(line.len() as u64);
        if self.rows >= self.mode.count() || total > 128 * 1024 * 1024 {
            return Err(io::Error::other("capture232 record limit"));
        }
        if self.out.is_none() {
            let file = fs::File::create_new(path.join("capture232.jsonl"))?;
            self.out = Some(io::BufWriter::new(file));
        }
        let out = self.out.as_mut().ok_or_else(|| io::Error::other("capture232 no writer"))?;
        out.write_all(&line)?;
        out.flush()?;
        self.rows += 1;
        self.bytes = total;
        Ok(())
    }

    fn abandon(&mut self) {
        self.pending = None;
    }

    fn finish(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        if !interrupted && (self.rows != self.mode.count() || self.pending.is_some() ||
            self.out.is_none() || fs::metadata(path.join("capture232.jsonl"))?.len() != self.bytes) {
            return Err(io::Error::other("capture232 record count or size"));
        }
        Ok(())
    }
}

impl Trial {
    pub(super) fn abandon232(&mut self) {
        if let Some(run) = &mut self.capture232 { run.abandon(); }
    }

    pub(super) fn snapshot232(&self) -> Option<Box<Bindings232>> {
        self.capture232.as_ref()?;
        if self.interrupted || !self.photos || (!self.capture()
            && self.motion_index219(self.frames.len()).is_none()) { return None; }
        Some(Box::new(Bindings232 { serial: self.frames.len()+1, ..Default::default() }))
    }

    pub(super) fn encoded232(&mut self, frame: Box<Bindings232>) {
        if let Some(run) = self.capture232.as_mut() {
            // A failed drawable has no row. Retrying the same index starts fresh.
            run.pending = Some(frame);
        }
    }

    fn record232(&mut self, dest: &std::path::Path, rgba: &[u8],
                 cmd: &CommandBufferRef) -> io::Result<()> {
        let Some(run) = self.capture232.as_mut() else { return Ok(()) };
        let fail = || io::Error::other("capture232 missing or inconsistent proof");
        let frame = run.pending.take().ok_or_else(fail)?;
        let serial = self.frames.len();
        let i = serial.checked_sub(61).ok_or_else(fail)?;
        let names = run.mode.names(i);
        let label = self.path.file_name().and_then(|s| s.to_str()).ok_or_else(fail)?;
        let scope = self.frames.last().ok_or_else(fail)?.sample218;
        let handles = frame.handles.as_ref().ok_or_else(fail)?;
        if frame.invalid || handles.len() != 23 || run.handles.as_ref().is_some_and(|prior| prior != handles)
            || self.interrupted || frame.serial != serial || i >= 630 || names.is_empty()
            || self.path.join(&names[0]) != dest || self.id != nora::marker(nora::frame_time(serial-1))
            || self.local.to_bits() != nora::frame_time(serial-1).to_bits()
            || frame.main.as_ref().is_none_or(|v| v.is_null())
            || !scope.1.2 || frame.mirror.as_ref().is_none_or(|v| v.is_null())
            || frame.vehicles.is_none() || rgba.len() != 2853*2007*4
            || cmd.status() != MTLCommandBufferStatus::Completed
        { return Err(fail()); }
        if run.handles.is_none() { run.handles = Some(handles.clone()); }
        let checksum = super::gp219::crc(rgba);
        run.append(&self.path, serde_json::json!({
            "same_city_buffers":true, "run":label, "index":i, "id":self.id, "clock_bits":self.local.to_bits(),
            "files":names, "rgba_crc32":format!("{checksum:08x}"), "gpu":cmd.status() as u64,
            "content":super::lab218::content(), "resources":super::lab218::resources(),
            "seal":super::lab218::seal(), "arm":super::lab218::actual(), "binding":frame
        }))
    }
}

// Streamed file digests, f230 SHA compression. Photo receipts only.
mod sha232 {
// --- SHA-256 (FIPS 180-4), no dependency --------------------------------
const K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

// The FIPS 180-4 block operation from f230 is unchanged. Stream file bytes
// through one buffer, with only the final block(s) padded in place.
pub fn sha256_hex(data: &[u8]) -> String {
    digest_reader(data, |_| {}).expect("infallible slice reader")
}

pub fn digest_reader(mut input: impl std::io::Read, mut observe: impl FnMut(&[u8])) -> std::io::Result<String> {
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let mut buf=vec![0u8;65536];
    let mut used=0;
    let mut length=0u64;
    loop {
        match input.read(&mut buf[used..]) {
            Err(e) if e.kind()==std::io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e),
            Ok(0) => break,
            Ok(n) => {
                observe(&buf[used..used+n]);
                length=length.checked_add(n as u64).ok_or_else(|| std::io::Error::other("digest length"))?;
                used+=n;
                if used==buf.len() {
                    h=compress(h,&buf);
                    used=0;
                }
            }
        }
    }
    let full=used/64*64;
    h=compress(h,&buf[..full]);
    let mut end=[0u8;128];
    let tail=used-full;
    end[..tail].copy_from_slice(&buf[full..used]);
    end[tail]=0x80;
    let size=if tail<56 {64} else {128};
    end[size-8..size].copy_from_slice(&length.wrapping_mul(8).to_be_bytes());
    h=compress(h,&end[..size]);
    Ok(h.iter().map(|x| format!("{x:08x}")).collect())
}

fn compress(mut h:[u32;8],msg:&[u8])->[u32;8] {
    let mut w = [0u32; 64];
    for block in msg.chunks_exact(64) {
        for (i, c) in block.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([c[0], c[1], c[2], c[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (x, y) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *x = x.wrapping_add(y);
        }
    }
    h
}
}
