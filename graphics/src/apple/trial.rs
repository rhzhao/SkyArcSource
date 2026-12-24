//! Opt-in phone trial. Timing never reads pixels or waits for the GPU.
//! Pictures are taken on a separate pass, after the stream has settled.
use super::{
    pipeline::COLOR,
    render::{texture, View},
    route::{self, LEGS},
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

#[derive(Clone, Copy, Default)]
struct Stamp {
    present: Option<f64>,
    gpu: Option<(f64, f64, isize)>,
}
struct Row {
    prefix: String,
    stamp: Arc<Mutex<Stamp>>,
}
pub(super) struct Trial {
    pub photos: bool,
    pub iso: u8,
    pub fixed: bool,
    pub moving: bool,
    pub sweep: bool,
    segment: f32,
    seconds: f32,
    samples: usize,
    plan: Vec<(u8, u8, u8, usize)>, // pipeline, block, slot, sample pose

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
        if !matches!(
            mode,
            "photos" | "timing" | "stages" | "city" | "check" | "shock"
        ) {
            return None;
        }
        let photos = mode == "photos";
        let sweep=arg("--moving-counters").is_some() && mode=="stages";
        let mut order: Vec<_> = (0..4 * LEGS.len())
            .filter(|i| match mode {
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
            order.retain(|i| i / LEGS.len() == p);
        }
        if let Some(n) = arg("--only-shot")
            .and_then(|s| s.parse::<usize>().ok())
            .filter(|n| (1..=4 * LEGS.len()).contains(n))
        {
            order.retain(|i| i + 1 == n);
        }
        let mut plan = Vec::new();
        let mut seconds = 2.15;
        let mut samples = 11;
        if let Some(arms) = arg("--isolate") {
            let ids = arg("--shots")?
                .split(',')
                .map(|x| x.parse::<usize>().ok())
                .collect::<Option<Vec<_>>>()?;
            seconds = arg("--seconds")
                .and_then(|s| s.parse::<f32>().ok())
                .unwrap_or(seconds)
                .clamp(1.8, 10.);
            samples = arg("--samples")
                .and_then(|s| s.parse::<usize>().ok())
                .unwrap_or(samples)
                .clamp(6, 60);
            let series = arg("--series")
                .and_then(|s| s.parse::<usize>().ok())
                .unwrap_or(1)
                .clamp(1, 61);
            if !matches!(mode, "stages" | "photos" | "timing")
                || !arms.bytes().all(|v| b"ASGWIHBDFCVPUOZJLMQRTKYEX".contains(&v))
                || arms.len() > 24
                || (!photos && series != 1)
            {
                return None;
            }
            order.clear();
            for id in ids {
                if !(1..=LEGS.len() * 4).contains(&id) {
                    return None;
                }
                if photos {
                    for (slot, x) in arms.bytes().enumerate() {
                        for k in 0..series {
                            order.push(id - 1);
                            plan.push((x, x, slot as u8, k));
                        }
                    }
                } else {
                    for x in arms.bytes() {
                        let abba = if arg("--reverse").is_some() {[x,b'A',b'A',x]} else {[b'A',x,x,b'A']};
                        for (slot, v) in abba.into_iter().enumerate() {
                            order.push(id - 1);
                            plan.push((v, x, slot as u8, 0));
                        }
                    }
                }
            }
        }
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
            photos, sweep, moving:arg("--traverse").is_some(),
            fixed: !plan.is_empty(),
            plan,
            iso: arg("--flight-arm").and_then(|s|s.bytes().next()).unwrap_or(b'A'),
            seconds,
            samples,
            segment: 0.,
            diagnostic: mode == "stages",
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
    pub fn interrupt(&mut self) {
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }
    pub fn rejected(&mut self) {
        self.rejected += 1
    }
    // The first five legs are a single shot. Each subsequent cut gets its own warmup.
    pub fn advance(&mut self, s: &mut Session, now: Instant) -> bool {
        self.cpu = now;
        self.hud = 0.;
        while self.cursor < self.order.len() {
            let n = self.order[self.cursor];
            let i = n % LEGS.len();
            let l = &LEGS[i];
            self.period = (n / LEGS.len()) as u8;
            let warm = route::warm(i);
            let elapsed = now
                .duration_since(*self.epoch.get_or_insert(now))
                .as_secs_f32();
            self.segment = elapsed;
            if self.fixed && !self.photos && !self.diagnostic && elapsed >= self.seconds {
                self.cursor += 1;
                self.epoch = None;
                continue;
            }
            let t = if self.fixed {
                let (v, arm, slot, index) = self.plan[self.cursor];
                self.iso = v;
                if self.repeat == 0
                    && (self.photos || self.diagnostic || elapsed == 0.)
                    && slot == 0
                    && index == 0
                {
                    eprintln!(
                        "ISO {:02} {} thermal={}",
                        n + 1,
                        arm as char,
                        self.thermal.0
                    );
                }
                if self.moving { l.photo - self.seconds*0.5 + elapsed } else {l.photo + (index as f32) / 45.}
            } else if self.sweep { elapsed - warm } else if self.photos || self.diagnostic {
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
            if (self.moving && elapsed == 0.) || self.id != id || (self.fixed && self.photos && self.plan[self.cursor].3 == 0) {
                let cut = self.id + 1 != id || warm > 0. || self.id == 0;
                if cut || self.photos || self.diagnostic || self.fixed {
                    *s = Session::new(10, true);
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
            if self.checked.is_none_or(|prev| {
                now.duration_since(prev).as_secs_f32() >= if self.fixed { 0.1 } else { 0.5 }
            }) {
                unsafe {
                    let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                    self.thermal = (
                        msg_send![info, thermalState],
                        msg_send![info, isLowPowerModeEnabled],
                    );
                }
                self.checked = Some(now);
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
        if self.photos {
            let size = [base.width() as u32, base.height() as u32];
            let Some(read) = texture(d, size, COLOR, true) else {
                eprintln!("Duo capture allocation failed");
                self.cursor += 1;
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
        self.id,v.period,LEGS[i].name,LEGS[i].city as u8,self.local,v.pose.v.length(),self.pose.mach(),self.pose.bank,self.pose.yaw,-self.pose.pitch,
        self.cpu.elapsed().as_secs_f64()*1e3,self.hud,self.enc,self.wait,
        self.thermal.0,self.thermal.1,d.current_allocated_size(),stream as u8,std::mem::take(&mut self.rejected),
        v.quality,v.rays as u8,fx as u8,input[0],input[1],out[0],out[1]);
        if self.fixed && !self.diagnostic && !self.photos && self.segment == 0. {
            self.epoch = Some(Instant::now());
        }
        let (arm, block, slot, k) = self
            .plan
            .get(self.cursor)
            .copied()
            .unwrap_or((self.iso, self.iso, 0, 0));
        let prefix = format!(
            "{prefix},{},{},{},{},{},{},{:.6}",
            self.cursor, arm as char, block as char, slot, self.repeat, k, self.segment
        );
        self.frames.push(Row { prefix, stamp });
    }
    pub fn start_diagnostic(&mut self, d: &DeviceRef) {
        if !self.initialized {
            self.initialized = true;
            if let Err(e) = super::stages::begin(d, &self.path) {
                eprintln!("Duo counters: {e}");
            }
        }
        super::stages::clear();
    }
    pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {
        cmd.wait_until_completed();
        if cmd.status() == MTLCommandBufferStatus::Completed {
            super::stages::finish(if self.fixed { self.cursor } else { self.id }, self.repeat);
        }
        self.repeat += 1;
        if self.sweep{return}
        if self.repeat >= if self.fixed { self.samples } else { 9 } {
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
        let dest = self.path.join(if self.fixed {
            let (arm, _, slot, k) = self.plan[self.cursor];
            format!("{:02}-{:02}-{}-{:02}.png", self.id, slot, arm as char, k)
        } else {
            format!("{:02}.png", self.id)
        });
        let mut png = png::Encoder::new(
            io::BufWriter::new(fs::File::create(&dest)?),
            w as u32,
            h as u32,
        );
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.set_compression(png::Compression::Fast);
        png.write_header()?.write_image_data(&bytes)?;
        self.cursor += 1;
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
        let mut out = io::BufWriter::new(fs::File::create(self.path.join("flight.csv"))?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,step,variant,block,slot,rep,pose,segment_s,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror")?;
        for r in &self.frames {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{}",
                r.prefix,
                s.present.unwrap_or(-1.),
                self.interrupted as u8,
                self.mist_test as u8,
                self.full_mirror as u8
            )?;
        }
        out.flush()
    }
}
