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
    stamp: Arc<Mutex<Stamp>>,
    pace: super::pace::Cols,
}
pub(super) struct Trial {
    pub photos: bool,
    nora: Option<u8>,
    nora_throttle: f64,
    pub nora_stats: (u32, u64, bool),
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
    pace: Option<super::pace::Pace>,
    /// Rows already streamed to disk by a pacing run (always 0 otherwise).
    drained: usize,
}
impl Trial {
    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        let pace = super::pace::config(mode).unwrap_or_else(|e| {
            eprintln!("PACE06 {e}");
            std::process::exit(2)
        });
        let airframe = mode == "airframe" && cfg!(feature = "arc49");
        let nora = if matches!(mode, "nora" | "nora-photos" | "nora-stages") {
            if args.iter().any(|a| matches!(a.as_str(), "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror")) {
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok().filter(|&n| n <= 1)?)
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
        let path = match pace.as_ref() {
            Some(p) => p.out.clone(),
            None => PathBuf::from(std::env::var_os("HOME")?)
                .join("Documents/SkyTrials")
                .join(label),
        };
        if let Err(e) = fs::create_dir_all(&path) {
            eprintln!("Duo directory: {e}");
            if pace.is_some() {
                std::process::exit(2);
            }
            return None;
        }
        let pace = pace
            .map(|c| super::pace::Pace::open(c, &path, nora.is_some(), mode))
            .transpose()
            .unwrap_or_else(|e| {
                eprintln!("PACE06 output: {e}");
                std::process::exit(2)
            });
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        Some(Self {
            pace,
            drained: 0,
            photos,
            airframe,
            photo_weather,
            nora,
            nora_throttle: 0.,
            nora_stats: (0, 0, false),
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
        // PACE06: lifecycle pauses are logged by pace_active, not ended.
        if self.pace.is_some() {
            return;
        }
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }
    pub fn rejected(&mut self) {
        self.rejected += 1
    }
    pub fn inspecting_arc49(&self) -> bool { self.airframe }
    pub fn settle(&self) -> bool {
        self.nora.is_none() && (self.photos || self.diagnostic)
    }
    fn capture(&self) -> bool {
        self.photos && (self.nora.is_none() ||
            nora::PHOTOS.contains(&self.count().wrapping_sub((nora::LEAD * 30.) as usize)))
    }
    // Clock, simulation, chase, caches and streaming stay live at all markers.
    // Index deterministic captures by committed frames, retrying a lost drawable.
    fn advance_nora(&mut self, s: &mut Session, now: Instant, period: u8) -> bool {
        if self.interrupted { return false; }
        if self.epoch.is_none() {
            *s = Session::new(10, true);
            self.epoch = Some(now);
        }
        self.period = period;
        self.local = if self.count() == 0 || self.photos || self.diagnostic {
            // Keep exact frame boundaries shared with the offline 30 Hz replay.
            nora::frame_time(self.count())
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
        let ready = self.pace_step(s, now, ready);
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
        if self.count() == 0 {
            eprintln!("Duo aircraft={aircraft}");
        }
        if v.pose.arc49 != self.airframe {
            self.interrupted = true;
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
        if self.nora.is_some() {
            if self.count() == 0 {
                // Anchor real time at the first successful submission. Exclude
                // pipeline creation, first-city initialization and retry waits.
                let now = Instant::now();
                let start = self.epoch.replace(now).unwrap();
                eprintln!("Nora startup_ms={:.3}", now.duration_since(start).as_secs_f64() * 1000.);
            }
            let (tiles, bytes, planar) = std::mem::take(&mut self.nora_stats);
            let (serial, shot) = (self.count()+1, self.capture());
            let c = v.pose.p + v.eye;
            self.telemetry.push(format!("{serial},{:02},{:.5},{},{},{},{:.3},{:.3},{:.3},{:.3},{:.4},{},{aircraft},{:.4}",
                self.id,self.local,tiles,bytes,planar as u8,c.x,c.y,c.z,self.pose.agl(),v.pose.act[3],shot as u8,self.nora_throttle));
        }
        let pace = match self.pace.as_mut() {
            Some(p) => p.cols(),
            None => Default::default(),
        };
        self.frames.push(Row { prefix, stamp, pace });
        self.pace_drain(false);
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
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return false;
        }
        super::stages::reset();
        let saved = if self.pace.is_some() { self.pace_close() } else { self.flush() };
        match saved {
            Ok(()) => eprintln!(
                "Duo done rows={} interrupted={}",
                self.count(),
                self.interrupted
            ),
            Err(e) => eprintln!("Duo save error {e}"),
        }
        true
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

// PACE06 · opt-in pacing probe. Every method is inert without SKYARC_PACE_FPS
// (pace is None and drained stays 0, so count() == frames.len()).
impl Trial {
    fn count(&self) -> usize {
        self.drained + self.frames.len()
    }
    pub fn pace_interval(&self, frame: Duration) -> Option<Duration> {
        self.pace.as_ref().map(|p| p.interval(frame))
    }
    pub fn pace_input(&mut self, event: f64) {
        if let Some(p) = self.pace.as_mut() {
            p.input(event)
        }
    }
    pub fn pace_note(&mut self, what: &str, detail: &str) {
        let serial = self.drained + self.frames.len() + 1;
        if let Some(p) = self.pace.as_mut() {
            p.event(serial, what, detail)
        }
    }
    pub fn pace_active(&mut self, on: bool) {
        let serial = self.drained + self.frames.len() + 1;
        if let Some(p) = self.pace.as_mut() {
            p.active(on, serial, &mut self.epoch)
        }
    }
    /// Stop at the requested run time, or start the next lap of the same
    /// route (fixed 01–56 / Nora numbering) until it is reached. Light legs
    /// are paced, city legs (the route's own city flag; all of Nora) are not.
    fn pace_step(&mut self, s: &mut Session, now: Instant, ready: bool) -> bool {
        let Some(p) = self.pace.as_mut() else {
            return ready;
        };
        if p.done {
            return false;
        }
        if p.expired(now) {
            p.done = true;
            p.reason = "seconds";
            return false;
        }
        let mut ready = ready;
        if !ready && !self.interrupted && p.more(now) {
            p.lap += 1;
            let serial = self.drained + self.frames.len() + 1;
            p.event(serial, "lap", "");
            if self.nora.is_some() {
                self.epoch = None;
            } else {
                self.cursor = 0;
            }
            ready = match self.nora {
                Some(period) => self.advance_nora(s, now, period),
                None => self.advance_survey(s, now),
            };
        }
        let city = self.nora.is_some() || (self.id > 0 && LEGS[(self.id - 1) % LEGS.len()].city);
        let (thermal, serial, interrupted) =
            (self.thermal.0, self.drained + self.frames.len() + 1, self.interrupted);
        let Some(p) = self.pace.as_mut() else {
            return ready;
        };
        if !ready {
            p.done = true;
            p.reason = if interrupted { "interrupted" } else { "route" };
            return false;
        }
        p.begin(city, now, thermal, serial);
        true
    }
    /// Stream settled rows (presented and completed, or older than 4 s) in
    /// batches of about a second. `all` writes everything that is left.
    fn pace_drain(&mut self, all: bool) {
        let Some(p) = self.pace.as_mut() else {
            return;
        };
        let now = super::pace::media();
        let settled = |r: &Row| {
            let s = *r.stamp.lock().unwrap();
            (s.present.is_some() && s.gpu.is_some()) || r.pace.age(now) > 4.
        };
        let n = if all {
            self.frames.len()
        } else {
            self.frames.iter().take_while(|&r| settled(r)).count()
        };
        if n == 0 || (!all && n < 60) {
            return;
        }
        let (interrupted, mist, full, weather) = (
            self.interrupted as u8,
            self.mist_test as u8,
            self.full_mirror as u8,
            self.photo_weather,
        );
        let mut result = Ok(());
        for (k, r) in self.frames.drain(..n).enumerate() {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            // Same columns and format as write_rows.
            let line = format!(
                "{},{:.8},{a:.8},{b:.8},{code},{interrupted},{mist},{full},{weather}",
                r.prefix,
                s.present.unwrap_or(-1.)
            );
            if result.is_ok() {
                result = p.write(self.drained + k + 1, &line, s.present, s.gpu, &r.pace);
            }
        }
        if self.nora.is_some() {
            let k = n.min(self.telemetry.len());
            for line in self.telemetry.drain(..k) {
                if result.is_ok() {
                    result = p.write_nora(&line);
                }
            }
        }
        self.drained += n;
        if let Err(e) = result.and_then(|_| p.flush_files()) {
            eprintln!("PACE06 write error {e}");
            self.interrupted = true;
        }
    }
    fn pace_close(&mut self) -> io::Result<()> {
        self.pace_drain(true);
        let (interrupted, rows) = (self.interrupted, self.drained);
        match self.pace.as_mut() {
            Some(p) => p.close(interrupted, rows),
            None => Ok(()),
        }
    }
    /// The window closed or the app quit before the route finished.
    pub fn pace_exit(&mut self) {
        let open = self.pace.as_mut().is_some_and(|p| {
            if !p.closed() && !p.done {
                p.reason = "closed";
            }
            !p.closed()
        });
        if open {
            if let Err(e) = self.pace_close() {
                eprintln!("PACE06 save error {e}");
            }
        }
    }
}

// Wall-clock control with the actual flight clock and real Metal command buffers.
// No CAMetalDrawable, HUD, input latency or display FPS in this independent test.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore]
fn pace_submission31(){
    use super::{fx,pace,scene::{Scene,Targets}};
    use std::{env,collections::VecDeque};
    let folder=PathBuf::from(env::var_os("PACE_OFF_DIR").unwrap());
    assert!(!super::mobile_profile());
    let seconds:f64=env::var("SKYARC_PACE_SECONDS").unwrap().parse().unwrap();
    let cap:u32=env::var("SKYARC_PACE_FPS").unwrap().parse().unwrap();
    let mk=Instant::now();
    let start=pace::media();
    let args=vec!["--duo".into(),"timing".into()];
    let mut log=io::BufWriter::new(fs::File::create_new(folder.join("off.csv")).unwrap());
    writeln!(log,"serial,lap,id,period,city,t,clock,elapsed_s,media_s,cap,target_ms,encode_ms,submitted_s,gpu_start_s,gpu_end_s,gpu_ms,thermal,low_power,allocated_bytes,streaming,uploads,bytes,planar,rejected,footprint,peak_footprint").unwrap();
    struct Pending { msg:String,extra:String,cmd:CommandBuffer }
    let mut pending=VecDeque::<Pending>::new();
    let mut last=0.;
    let mut collect=|p:Pending|{
        p.cmd.wait_until_completed();
        assert_eq!(p.cmd.status(),MTLCommandBufferStatus::Completed);
        let c=&*p.cmd;
        let a:f64=unsafe{msg_send![c,GPUStartTime]};
        let b:f64=unsafe{msg_send![c,GPUEndTime]};
        assert!(a>0.&&b>a&&b>=last);
        last=b;
        writeln!(log,"{},{:.8},{:.8},{:.6},{}",p.msg,a,b,(b-a)*1000.,p.extra).unwrap();
    };
    objc::rc::autoreleasepool(||{
        let mut trial=Trial::new(&args).unwrap();
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt());
        let sz=[1536,1081];let ts=Targets::new(&d,sz).unwrap();
        let fx=fx::Scaler::new(&d,sz,[2853,2007]).unwrap();
        let mut sess=Session::new(10,true);
        let frame=Duration::from_nanos(16_666_667);
        let mut next=Instant::now();
        let epoch=next;
        let mut index=0usize;
        let mut rejected=0usize;
        let mut mem=(0u64,0u64,0u64);let mut check=next;
        eprintln!("PACE31 Mac 1536x1081 -> 2853x2007 original spatial, Arc07, no display. start={start:.6} ready={:.4}",mk.elapsed().as_secs_f64());
        loop{
            let clock=Instant::now();
            if next>clock {std::thread::sleep(next-clock);}
            let now=Instant::now();
            let limit0=trial.pace_interval(frame).unwrap();
            let fired=next;
            next=(next+limit0).max(now);
            while pending.front().is_some_and(|r|matches!(r.cmd.status(),MTLCommandBufferStatus::Completed|MTLCommandBufferStatus::Error)){
                collect(pending.pop_front().unwrap());
            }
            if !trial.advance(&mut sess,now){break;}
            assert!(!sess.is_arc49());
            let interval=trial.pace_interval(frame).unwrap();
            next=next.min((fired+interval).max(now));
            if pending.len()>=3 {rejected+=1;continue;}
            if now>=check { mem=pace::footprint();check=now+Duration::from_millis(500);}
            let id=trial.id;let city=LEGS[(id-1)%LEGS.len()].city;
            assert_eq!(interval,if city||cap==0 {frame}else{Duration::from_secs_f64(1./cap as f64)});
            let lap=trial.pace.as_ref().unwrap().lap;
            let time=now.duration_since(epoch).as_secs_f64();
            objc::rc::autoreleasepool(||{
                let pose=sess.sample();let (eye,vp,camera)=trial.camera(&pose,sz[0] as f32/sz[1] as f32);
                let view=View{eye,vp,pose,camera,period:trial.period,quality:1,preview:false,map:false,rays:true};
                let before=Instant::now();let media=pace::media();
                let cmd=q.new_command_buffer();
                scene.encode(&d,cmd,&ts,&view,Some(&sess),trial.settle());
                let image=fx.encode(cmd,&ts.color);
                assert_eq!([image.width(),image.height()],[2853,2007]);
                let cpu=before.elapsed().as_secs_f64()*1000.;
                cmd.commit();
                let submitted=pace::media();
                let (uploads,bytes)=scene.uploaded();
                index+=1;
                trial.drained=index;
                let msg=format!("{index},{lap},{id:02},{},{},{:.6},{:.6},{time:.6},{media:.8},{cap},{:.6},{cpu:.6},{submitted:.8}",trial.period,city as u8,trial.local,now.duration_since(mk).as_secs_f64(),interval.as_secs_f64()*1000.);
                let extra=format!("{},{},{},{},{uploads},{bytes},{},{rejected},{},{}",trial.thermal.0,trial.thermal.1,d.current_allocated_size(),scene.streaming() as u8,scene.planar_encoded as u8,mem.0,mem.1);
                pending.push_back(Pending {msg,extra,cmd:cmd.to_owned()});
                rejected=0;
            });
        }
        while let Some(p)=pending.pop_front(){collect(p);}
        assert!(index>0 && epoch.elapsed().as_secs_f64()>=seconds-0.05);
        eprintln!("PACE31 offscreen submitted {index}, elapsed {:.6}",epoch.elapsed().as_secs_f64());
    });
    log.flush().unwrap();
}
