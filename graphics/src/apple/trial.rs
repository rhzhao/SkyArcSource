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
    stat240:super::rt240::Sample,
    prefix: String,
    sample218: (super::lab218::Stats, (u32,u64,bool)),
    stamp: Arc<Mutex<Stamp>>,
}
pub(super) struct Trial {
    pub photos: bool,
    nora: Option<u8>,
    fixed240: bool,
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
impl Trial {
    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        let airframe = mode == "airframe" && cfg!(any());
        let nora = if matches!(mode, "nora" | "nora-photos" | "nora-stages" | "nora-fixed") {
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
        let path = PathBuf::from(std::env::var_os("HOME")?)
            .join("Documents/SkyTrials")
            .join(label);
        if let Err(e) = fs::create_dir_all(&path) {
            eprintln!("Duo directory: {e}");
            return None;
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        Some(Self {
            photos,
            airframe,
            photo_weather,
            nora,
            fixed240:mode=="nora-fixed",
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
            nora::PHOTOS.iter().any(|&f|self.frames.len().wrapping_sub((nora::LEAD*30.) as usize+f)<super::rt240::burst().max(1)))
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
        self.local = if self.frames.is_empty() || self.photos || self.diagnostic || self.fixed240 {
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
            eprintln!("{} period={period} t={:.4}", super::rt240::label(id - 1), self.local);
        }
        true
    }
    // The first five legs are a single shot. Each subsequent cut gets its own warmup.
    pub fn advance(&mut self, s: &mut Session, now: Instant) -> bool {
        if self.interrupted || self.end.is_some(){return false;}
        self.cpu = now;
        self.hud = 0.;
        if self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                self.thermal = (msg_send![info, thermalState], msg_send![info, isLowPowerModeEnabled]);
            }
            self.checked = Some(now);
            if self.thermal.0>=2 {
                eprintln!("Duo thermal stop {}",self.thermal.0);
                self.interrupted=true;return false;
            }
        }
        // Counts committed frames, so a lost drawable repeats its index and its library.
        super::rt240::frame(self.frames.len());
        let ready = if let Some(period) = self.nora {
            self.advance_nora(s, now, period)
        } else {
            self.advance_survey(s, now)
        };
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
        self.id,v.period,if self.nora.is_some() { super::rt240::label(i) } else if self.airframe { AIRFRAME_SHOTS[i].0 } else { LEGS[i].name },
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
                eprintln!("Nora startup_ms={:.3}", now.duration_since(start).as_secs_f64() * 1000.);
            }
            let (tiles, bytes, planar) = traffic;
            let (serial, shot) = (self.frames.len()+1, self.capture());
            let c = v.pose.p + v.eye;
            self.telemetry.push(format!("{serial},{:02},{:.5},{},{},{},{:.3},{:.3},{:.3},{:.3},{:.4},{},{aircraft},{:.4}",
                self.id,self.local,tiles,bytes,planar as u8,c.x,c.y,c.z,self.pose.agl(),v.pose.act[3],shot as u8,self.nora_throttle));
        }
        self.frames.push(Row {stat240:super::rt240::sample(), prefix, stamp, sample218: (self.sample218,traffic) });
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
        let dest=if self.nora.is_some() && super::rt240::burst()>0 {
            dir.join(format!("{:02}-{:04}.png",self.id,self.frames.len()))
        }else{dir.join(format!("{:02}.png",self.id))};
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
        writeln!(ext,"serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,phase242,asked242,candidate242,refused242")?;
        let arm=super::lab218::arm();
        // -1: no alternation in this run.
        let phase=super::rt240::phase().map_or(-1,i32::from);
        for (i,r) in self.frames.iter().enumerate() {
            let (s,(n,b,m))=r.sample218;
            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{},{phase},{},{},{}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles,
                s.use242.asked,s.use242.candidate as u8,s.use242.refused as u8)?;
        }
        if super::rt240::enabled() {
            let count=|f:fn(&super::phase242::Use)->bool|self.frames.iter().filter(|r|f(&r.sample218.0.use242)).count();
            let refused=count(|u|u.refused);
            eprintln!("Duo242 rows={} phase={phase} candidate={} refused={refused} {}",self.frames.len(),count(|u|u.candidate),
                if refused==0 {"OK"} else {"REJECTED"});
            let shared_k=self.frames.iter().filter(|r|r.stat240.shared_k).count();
            let mirror_m=self.frames.iter().filter(|r|r.stat240.mirror_m).count();
            let cut:u64=self.frames.iter().map(|r|r.stat240.skipped).sum();
            let redraw:u32=self.frames.iter().map(|r|r.stat240.redraw).sum();
            let arm_name=self.frames.first().map_or("A",|r|r.stat240.arm);
            eprintln!("Duo246 arm={arm_name} shared_k={shared_k} mirror_m={mirror_m} cut={cut} redraw={redraw} refused={refused}");
            let z_used=self.frames.iter().filter(|r|r.stat240.z_used).count();
            let z_count=|m:super::rt240::ZMode|self.frames.iter().filter(|r|r.stat240.z_mode==m).count();
            let (z_noop,z_hit,z_clip,z_full)=(z_count(super::rt240::ZMode::NoUpdate),z_count(super::rt240::ZMode::CacheHit),z_count(super::rt240::ZMode::Clipped),z_count(super::rt240::ZMode::FullFallback));
            let z_area_sum:u64=self.frames.iter().map(|r|u64::from(r.stat240.z_area)).sum();
            let z_area_max:u32=self.frames.iter().map(|r|r.stat240.z_area).max().unwrap_or(0);
            let z_bad=self.frames.iter().filter(|r|r.stat240.z_bad).count();
            let z_status=if z_bad==0 && refused==0 {"OK"} else {"REJECTED"};
            eprintln!("Duo248Z arm={arm_name} rows={} used={z_used} noop={z_noop} hit={z_hit} clip={z_clip} full={z_full} area_sum={z_area_sum} area_max={z_area_max} bad={z_bad} refused={refused} status={z_status}",self.frames.len());
        }
        ext.flush()?;
        self.write_rows(self.path.join("flight.csv"), &self.frames)
    }
    fn write_rows(&self, file: PathBuf, rows: &[Row]) -> io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather,arm240,route240,redraw240,mirror240,cut240,main240,shared246,mirror246,z_used248,z_mode248,z_area248,z_bad248")?;
        for r in rows {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                r.prefix,
                s.present.unwrap_or(-1.),
                self.interrupted as u8,
                self.mist_test as u8,
                self.full_mirror as u8,
                self.photo_weather,r.stat240.arm,r.stat240.route,r.stat240.redraw,
                r.stat240.reflected,r.stat240.skipped,r.stat240.main,
                r.stat240.shared_k as u8,r.stat240.mirror_m as u8,
                r.stat240.z_used as u8,r.stat240.z_mode as u8,r.stat240.z_area,r.stat240.z_bad as u8
            )?;
        }
        out.flush()
    }
}
