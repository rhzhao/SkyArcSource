//! PACE06 · opt-in real-display pacing probe for the macOS flight trial.
//!
//! Off unless the process was started with `--duo` and `SKYARC_PACE_FPS` is
//! set. Nothing here changes what is rendered: scene snapshot, quality,
//! spatial upscaling, hardware ray tracing, mirrors and dynamic invalidation
//! all stay on the original path. The only behavioural change is the host's
//! CPU frame cadence on light (non-city) route segments, which returns to the
//! original cadence on the first city frame. Everything else is logging,
//! streamed to disk about once a second so a 20 minute run keeps a flat
//! memory profile and survives a crash or a closed window.
#![allow(unexpected_cfgs)]

use objc::{class, msg_send, runtime::Object, sel, sel_impl};
use std::{
    fs,
    io::{self, BufWriter, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

type Id = *mut Object;

/// Accepted values of `SKYARC_PACE_FPS`. 0 is the original cadence.
pub(super) const CAPS: [u32; 4] = [0, 40, 45, 48];
/// Real-time trial modes only. Photo, stage and diagnostic modes wait on the GPU.
const MODES: [&str; 3] = ["nora", "timing", "city"];
/// Arguments that change the picture or the trial clock.
const REFUSED: [&str; 5] = ["--mist-test", "--full-mirror", "--photo-weather", "--verify", "--verify-tour"];
const VERSION: &str = "PACE06-1";
/// `host::FRAME`, the original scheduler interval, in milliseconds.
const ORIGINAL_MS: f64 = 16.666667;
/// Copied verbatim from `Trial::write_rows` and `Trial::flush`; self-check compares them.
const FLIGHT_HEADER: &str = "id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather";
const NORA_HEADER: &str = "serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle";
const PACE_HEADER: &str = "serial,lap,cap_fps,capped,target_ms,run_s,frame_media_s,present_s,gpu_start_s,gpu_end_s,input_proxy_ms,input_origin_s,input_kind,input_event_ms,footprint_bytes,footprint_peak_bytes,resident_bytes,uploads31,charged31,mirror31,proved31,library31,event_id,event_origin_s,event_delivered_s,marker,missed";

static QUIT: AtomicBool = AtomicBool::new(false);

#[link(name = "QuartzCore", kind = "framework")]
extern "C" {
    fn CACurrentMediaTime() -> f64;
}
extern "C" {
    static mach_task_self_: u32;
    fn task_info(task: u32, flavor: u32, info: *mut i32, count: *mut u32) -> i32;
    fn sysctl(
        name: *mut i32,
        len: u32,
        old: *mut std::ffi::c_void,
        oldlen: *mut usize,
        new: *mut std::ffi::c_void,
        newlen: usize,
    ) -> i32;
}

/// Host media time: the clock of presentedTime and the GPU timestamps.
pub(super) fn media() -> f64 {
    unsafe { CACurrentMediaTime() }
}

/// The host asks after each frame. Set once the run is saved.
pub(super) fn quit_requested() -> bool {
    QUIT.load(Ordering::Relaxed)
}

/// Physical footprint, its ledger peak and resident size in bytes.
/// task_vm_info: phys_footprint from REV1 (count 38), the peak from REV3 (44).
fn footprint() -> (u64, u64, u64) {
    let mut info = [0u64; 64];
    let mut count = (std::mem::size_of_val(&info) / 4) as u32;
    // SAFETY: TASK_VM_INFO (22) writes at most `count` 32-bit words.
    let r = unsafe { task_info(mach_task_self_, 22, info.as_mut_ptr().cast(), &mut count) };
    if r != 0 {
        return (0, 0, 0);
    }
    let phys = if count >= 38 { info[18] } else { 0 };
    let peak = if count >= 44 { info[21] } else { 0 };
    (phys, peak, info[2])
}

/// Wall-clock process start. kinfo_proc begins with p_starttime (timeval).
fn launched() -> Option<f64> {
    let mut mib = [1i32, 14, 1, std::process::id() as i32];
    let mut buf = [0u64; 128];
    let mut len = std::mem::size_of_val(&buf);
    // SAFETY: CTL_KERN.KERN_PROC.KERN_PROC_PID fills at most `len` bytes.
    let r = unsafe {
        sysctl(mib.as_mut_ptr(), 4, buf.as_mut_ptr().cast(), &mut len, std::ptr::null_mut(), 0)
    };
    if r != 0 || len < 16 {
        return None;
    }
    let (sec, usec) = (buf[0] as i64, (buf[1] & 0xffff_ffff) as i64);
    (sec > 0).then(|| sec as f64 + usec as f64 * 1e-6)
}

fn wall() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0., |d| d.as_secs_f64())
}

fn var(name: &str) -> Option<String> {
    std::env::var(name).ok().map(|s| s.trim().to_owned()).filter(|s| !s.is_empty())
}

/// A pacing run: macOS, `--duo` and `SKYARC_PACE_FPS`. Read by the host too.
pub(super) fn enabled() -> bool {
    cfg!(target_os = "macos")
        && std::env::var_os("SKYARC_PACE_FPS").is_some()
        && std::env::args().any(|a| a == "--duo")
}

#[derive(Clone)]
pub(super) struct Config {
    pub cap: u32,
    pub seconds: Option<f64>,
    pub out: PathBuf,
    pub window: Option<(f64, f64, bool)>,
    pub start: String,
}

/// `SKYARC_PACE_WINDOW`: `WxH` in points or `WxHpx` in drawable pixels.
fn window_size() -> Result<Option<(f64, f64, bool)>, String> {
    let Some(s) = var("SKYARC_PACE_WINDOW") else {
        return Ok(None);
    };
    let (body, px) = match s.strip_suffix("px") {
        Some(b) => (b, true),
        None => (s.as_str(), false),
    };
    let (w, h) = body.split_once('x').ok_or("SKYARC_PACE_WINDOW must be WxH or WxHpx")?;
    let w: f64 = w.parse().map_err(|_| "SKYARC_PACE_WINDOW width")?;
    let h: f64 = h.parse().map_err(|_| "SKYARC_PACE_WINDOW height")?;
    if !(320. ..=8192.).contains(&w) || !(240. ..=8192.).contains(&h) {
        return Err("SKYARC_PACE_WINDOW out of range".into());
    }
    Ok(Some((w, h, px)))
}

/// None without a pacing request. A bad request is an error, never a silent
/// fallback to the normal game.
pub(super) fn config(mode: &str) -> Result<Option<Config>, String> {
    if !enabled() {
        return Ok(None);
    }
    let cap = var("SKYARC_PACE_FPS")
        .and_then(|s| s.parse::<u32>().ok())
        .filter(|c| CAPS.contains(c))
        .ok_or("SKYARC_PACE_FPS must be 0, 40, 45 or 48")?;
    if !MODES.contains(&mode) {
        return Err(format!("--duo {mode} cannot pace; use nora, timing or city"));
    }
    if let Some(a) = std::env::args().find(|a| REFUSED.contains(&a.as_str())) {
        return Err(format!("{a} changes the picture or clock; not allowed while pacing"));
    }
    let seconds = match var("SKYARC_PACE_SECONDS") {
        None => None,
        Some(s) => Some(
            s.parse::<f64>()
                .ok()
                .filter(|x| x.is_finite() && (1. ..=14400.).contains(x))
                .ok_or("SKYARC_PACE_SECONDS must be 1..14400")?,
        ),
    };
    let out = PathBuf::from(var("SKYARC_PACE_OUT").ok_or("SKYARC_PACE_OUT is required")?);
    if !out.is_absolute() {
        return Err("SKYARC_PACE_OUT must be absolute".into());
    }
    if out.exists() {
        let mut entries = fs::read_dir(&out).map_err(|e| format!("SKYARC_PACE_OUT {e}"))?;
        if entries.next().is_some() {
            return Err(format!("{} is not empty; refusing to overwrite", out.display()));
        }
    }
    let start = var("SKYARC_PACE_START").unwrap_or_else(|| "unspecified".into());
    if !matches!(start.as_str(), "cold" | "warm" | "unspecified") {
        return Err("SKYARC_PACE_START must be cold, warm or unspecified".into());
    }
    Ok(Some(Config { cap, seconds, out, window: window_size()?, start }))
}

/// Windowed, unfocused, fixed size. Never fullscreen.
pub(super) fn window(attrs: winit::window::WindowAttributes) -> winit::window::WindowAttributes {
    if !enabled() {
        return attrs;
    }
    let attrs = attrs.with_active(false).with_resizable(false).with_fullscreen(None);
    match window_size() {
        Ok(Some((w, h, true))) => {
            attrs.with_inner_size(winit::dpi::PhysicalSize::new(w.round() as u32, h.round() as u32))
        }
        Ok(Some((w, h, false))) => attrs.with_inner_size(winit::dpi::LogicalSize::new(w, h)),
        _ => attrs,
    }
}

/// Keep the unfocused window visible above other apps, without taking key focus.
pub(super) fn order_front(view: Id) {
    #[cfg(target_os = "macos")]
    if enabled() {
        // SAFETY: main thread, live view owned by the window.
        unsafe {
            let window: Id = msg_send![view, window];
            if !window.is_null() {
                let _: () = msg_send![window, orderFrontRegardless];
            }
        }
    }
    let _ = view;
}

/// Per-row pacing columns, captured when the frame is submitted.
#[derive(Clone, Copy, Default)]
pub(super) struct Cols {
    evt31:(u32,f64,f64,u32,u32),
    pub(super) traffic31:(u32,u64,bool,bool,u8),
    lap: u32,
    capped: bool,
    target_ms: f64,
    frame_media: f64,
    run_s: f64,
    input: Option<(f64, u8)>,
    memory: (u64, u64, u64),
}
impl Cols {
    pub fn age(&self, now: f64) -> f64 {
        now - self.frame_media
    }
}

pub(super) struct Pace {
    evt31:(u32,f64,f64,u32,u32),
    pub cfg: Config,
    dir: PathBuf,
    mode: String,
    flight: BufWriter<fs::File>,
    pace: BufWriter<fs::File>,
    events: BufWriter<fs::File>,
    nora: Option<BufWriter<fs::File>>,
    pub lap: u32,
    pub done: bool,
    pub reason: &'static str,
    closed: bool,
    city: Option<bool>,
    capped: bool,
    frame_media: f64,
    input: Option<(f64, u8)>,
    inputs: (u32, u32),
    memory: (u64, u64, u64),
    memory_at: Option<Instant>,
    memory_max: u64,
    thermal: isize,
    thermal_max: isize,
    run_start: Option<Instant>,
    gap: Duration,
    paused: Option<Instant>,
    rows: usize,
    created: (f64, f64),
    launched: Option<f64>,
    clock: f64,
    first: [Option<f64>; 2],
    errors: u32,
}

impl Pace {
    pub fn open(cfg: Config, dir: &Path, nora: bool, mode: &str) -> io::Result<Self> {
        let file = |name: &str| -> io::Result<BufWriter<fs::File>> {
            Ok(BufWriter::new(fs::File::create_new(dir.join(name))?))
        };
        let mut flight = file("flight.csv")?;
        writeln!(flight, "{FLIGHT_HEADER}")?;
        let mut pace = file("pace.csv")?;
        writeln!(pace, "{PACE_HEADER}")?;
        let mut events = file("events.csv")?;
        writeln!(events, "media_s,run_s,serial,event,detail")?;
        let nora = if nora {
            let mut f = file("nora.csv")?;
            writeln!(f, "{NORA_HEADER}")?;
            Some(f)
        } else {
            None
        };
        // NSEvent timestamps use system uptime. Record its offset to media time.
        // SAFETY: Foundation class method, no ownership transfer.
        let uptime: f64 = unsafe {
            let info: Id = msg_send![class!(NSProcessInfo), processInfo];
            msg_send![info, systemUptime]
        };
        let now = media();
        let mut p=Self {
            evt31:Default::default(),
            cfg,
            dir: dir.to_owned(),
            mode: mode.to_owned(),
            flight,
            pace,
            events,
            nora,
            lap: 0,
            done: false,
            reason: "route",
            closed: false,
            city: None,
            capped: false,
            frame_media: now,
            input: None,
            inputs: (0, 0),
            memory: footprint(),
            memory_at: None,
            memory_max: 0,
            thermal: -1,
            thermal_max: -1,
            run_start: None,
            gap: Duration::ZERO,
            paused: None,
            rows: 0,
            created: (now, wall()),
            launched: launched(),
            clock: uptime - now,
            first: [None; 2],
            errors: 0,
        };
        p.memory_max = p.memory.0;
        let detail = format!(
            "{VERSION} cap={} seconds={:?} start={} clock_offset_s={:.6}",
            p.cfg.cap, p.cfg.seconds, p.cfg.start, p.clock
        );
        p.event(0, "open", &detail);
        p.flush_files()?;
        eprintln!("PACE06 open {} cap={} out={}", p.mode, p.cfg.cap, p.dir.display());
        Ok(p)
    }

    fn run_seconds(&self, now: Instant) -> f64 {
        let Some(start) = self.run_start else { return 0. };
        let paused = self.paused.map_or(Duration::ZERO, |p| now.saturating_duration_since(p));
        now.saturating_duration_since(start)
            .saturating_sub(self.gap)
            .saturating_sub(paused)
            .as_secs_f64()
    }

    pub fn event(&mut self, serial: usize, what: &str, detail: &str) {
        let run = self.run_seconds(Instant::now());
        let detail = detail.replace([',', '\n'], ";");
        if writeln!(self.events, "{:.6},{run:.4},{serial},{what},{detail}", media()).is_err() {
            self.errors += 1;
        }
    }

    /// Every frame about to be submitted, after the route has advanced.
    pub fn begin(&mut self, city: bool, now: Instant, thermal: isize, serial: usize) {
        self.frame_media = media();
        if self.run_start.is_none() {
            self.run_start = Some(now);
        }
        if self.first[0].is_none() {
            self.first[0] = Some(self.frame_media);
            self.event(serial, "first_frame", "");
        }
        if self.city != Some(city) {
            let was = self.city.replace(city);
            let what = if city { "city_enter" } else { "city_leave" };
            self.event(serial, what, &format!("cap={} was={was:?}", self.cfg.cap));
        }
        self.capped = self.cfg.cap > 0 && !city;
        if thermal != self.thermal {
            self.event(serial, "thermal", &format!("{}->{thermal}", self.thermal));
            self.thermal = thermal;
            self.thermal_max = self.thermal_max.max(thermal);
        }
        if self.memory_at.is_none_or(|m| now.duration_since(m) >= Duration::from_millis(500)) {
            self.memory = footprint();
            self.memory_max = self.memory_max.max(self.memory.0);
            self.memory_at = Some(now);
        }
    }

    /// Host cadence. The original interval in city segments and with cap 0.
    pub fn interval(&self, frame: Duration) -> Duration {
        if self.capped && !self.done {
            Duration::from_secs_f64(1. / f64::from(self.cfg.cap))
        } else {
            frame
        }
    }

    /// A discrete input arrived. `event` is the NSEvent timestamp (uptime clock).
    /// The oldest unanswered input is kept; the next submitted frame answers it.
    pub fn input(&mut self, event: f64) {
        let now = media();
        let at = event - self.clock;
        let real = event > 0. && at <= now + 0.001 && now - at < 1.;
        if real {
            self.inputs.0 += 1;
        } else {
            self.inputs.1 += 1;
        }
        if self.input.is_none() {
            self.input = Some(if real { (at, 1) } else { (now, 0) });
        }
    }

    pub(super) fn record31(&mut self,id:u32,at:f64,got:f64){
        let (_,_,_,code,drops)=self.evt31;
        // Keep the earliest request for this frame. The visible state only
        // toggles on the first accepted request and persists until the next.
        if self.evt31.0!=0{self.evt31.4+=1;}else{self.evt31=(id,at,got,if code==1{2}else{1},drops);}
    }
    pub(super) fn marker31(&self)->u32{self.evt31.3}
    pub fn cols(&mut self) -> Cols {
        let evt31=self.evt31;
        self.evt31=(0,0.,0.,evt31.3,0);
        if self.first[1].is_none() {
            self.first[1] = Some(media());
        }
        Cols {
            traffic31:Default::default(),
            evt31,
            lap: self.lap,
            capped: self.capped,
            target_ms: if self.capped { 1000. / f64::from(self.cfg.cap) } else { ORIGINAL_MS },
            frame_media: self.frame_media,
            run_s: self.run_seconds(Instant::now()),
            input: self.input.take(),
            memory: self.memory,
        }
    }

    pub fn write(
        &mut self,
        serial: usize,
        flight: &str,
        present: Option<f64>,
        gpu: Option<(f64, f64, isize)>,
        c: &Cols,
    ) -> io::Result<()> {
        writeln!(self.flight, "{flight}")?;
        let p = present.unwrap_or(-1.);
        let (a, b, _) = gpu.unwrap_or((-1., -1., 0));
        // presentedTime is 0 for a drawable that never reached the screen.
        let shown = p > 0.;
        let proxy = if shown { format!("{:.3}", (p - c.frame_media) * 1e3) } else { String::new() };
        let (origin, kind, latency) = match c.input {
            Some((t, k)) => (
                format!("{t:.6}"),
                if k == 1 { "nsevent" } else { "receipt" },
                if shown { format!("{:.3}", (p - t) * 1e3) } else { String::new() },
            ),
            None => (String::new(), "", String::new()),
        };
        writeln!(
            self.pace,
            "{serial},{},{},{},{:.3},{:.4},{:.6},{p:.6},{a:.6},{b:.6},{proxy},{origin},{kind},{latency},{},{},{},{},{},{},{},{},{},{:.8},{:.8},{},{}",
            c.lap,
            self.cfg.cap,
            c.capped as u8,
            c.target_ms,
            c.run_s,
            c.frame_media,
            c.memory.0,
            c.memory.1,
            c.memory.2,
            c.traffic31.0,c.traffic31.1,c.traffic31.2 as u8,c.traffic31.3 as u8,c.traffic31.4,
            c.evt31.0,c.evt31.1,c.evt31.2,c.evt31.3,c.evt31.4
        )?;
        self.rows = serial;
        Ok(())
    }

    pub fn write_nora(&mut self, line: &str) -> io::Result<()> {
        match self.nora.as_mut() {
            Some(f) => writeln!(f, "{line}"),
            None => Ok(()),
        }
    }

    pub fn flush_files(&mut self) -> io::Result<()> {
        self.flight.flush()?;
        self.pace.flush()?;
        self.events.flush()?;
        if let Some(f) = self.nora.as_mut() {
            f.flush()?;
        }
        Ok(())
    }

    /// Window hidden, app suspended or quitting. The route clock pauses with it.
    pub fn active(&mut self, on: bool, serial: usize, epoch: &mut Option<Instant>) {
        let now = Instant::now();
        match (on, self.paused) {
            (false, None) => {
                self.paused = Some(now);
                self.event(serial, "pause", "");
            }
            (true, Some(at)) => {
                let gap = now.saturating_duration_since(at);
                self.gap += gap;
                if let Some(e) = epoch.as_mut() {
                    *e += gap;
                }
                self.paused = None;
                self.event(serial, "resume", &format!("gap_s={:.3}", gap.as_secs_f64()));
            }
            _ => {}
        }
    }

    pub fn expired(&self, now: Instant) -> bool {
        self.cfg.seconds.is_some_and(|s| self.run_seconds(now) >= s)
    }

    pub fn more(&self, now: Instant) -> bool {
        self.cfg.seconds.is_some_and(|s| self.run_seconds(now) < s)
    }

    pub fn closed(&self) -> bool {
        self.closed
    }

    pub fn close(&mut self, interrupted: bool, rows: usize) -> io::Result<()> {
        if self.closed {
            return Ok(());
        }
        self.closed = true;
        self.done = true;
        let now = Instant::now();
        let run = self.run_seconds(now);
        let reason = self.reason;
        self.event(rows, "close", reason);
        let ms = |t: Option<f64>| t.map(|t| (t - self.created.0) * 1e3);
        let env: serde_json::Map<String, serde_json::Value> = std::env::vars_os()
            .filter_map(|(k, v)| Some((k.into_string().ok()?, v.into_string().ok()?)))
            .filter(|(k, _)| k.starts_with("SKYARC_") || k == "TMPDIR")
            .map(|(k, v)| (k, serde_json::Value::String(v)))
            .collect();
        let window = match self.cfg.window {
            Some((w, h, px)) => {
                let unit = if px { "px" } else { "pt" };
                serde_json::json!({"w": w, "h": h, "unit": unit})
            }
            None => serde_json::Value::Null,
        };
        let long_run = self.cfg.seconds.is_some_and(|s| s >= 600.);
        let process_to_trial = self.launched.map(|l| (self.created.1 - l) * 1e3);
        let (first_frame, first_submit) = (ms(self.first[0]), ms(self.first[1]));
        let ledger_peak = footprint().1;
        let args: Vec<String> = std::env::args().collect();
        let summary = serde_json::json!({
            "version": VERSION,
            "mode": self.mode,
            "cap_fps": self.cfg.cap,
            "original_interval_ms": ORIGINAL_MS,
            "seconds_requested": self.cfg.seconds,
            "long_run": long_run,
            "start": self.cfg.start,
            "window_requested": window,
            "laps_completed": self.lap,
            "rows": rows,
            "run_s": run,
            "gap_s": self.gap.as_secs_f64(),
            "reason": reason,
            "interrupted": interrupted,
            "write_errors": self.errors,
            "clock_uptime_minus_media_s": self.clock,
            "inputs": {"nsevent": self.inputs.0, "receipt_only": self.inputs.1},
            "startup": {
                "process_start_wall_s": self.launched,
                "trial_created_wall_s": self.created.1,
                "process_to_trial_ms": process_to_trial,
                "trial_to_first_frame_ms": first_frame,
                "trial_to_first_submit_ms": first_submit
            },
            "memory": {"footprint_max_sampled_bytes": self.memory_max, "footprint_ledger_peak_bytes": ledger_peak},
            "thermal_max": self.thermal_max,
            "pid": std::process::id(),
            "args": args,
            "env": env,
            "measures": {
                "present": "real: CAMetalDrawable presentedTime (0 = not shown)",
                "gpu": "real: MTLCommandBuffer GPUStartTime/GPUEndTime",
                "input_proxy_ms": "proxy: frame begin (route/sim sample) to presentedTime; excludes the OS input queue",
                "input_event_ms": "real only when input_kind=nsevent: NSEvent timestamp to presentedTime of the next submitted frame; the trial does not apply the input",
                "memory": "task_vm_info phys_footprint / ledger peak / resident, sampled every 0.5 s; allocated_bytes = MTLDevice currentAllocatedSize per frame",
                "thermal": "NSProcessInfo thermalState, sampled every 0.5 s"
            }
        });
        self.flush_files()?;
        let mut f = fs::File::create_new(self.dir.join("pace.json"))?;
        f.write_all(serde_json::to_string_pretty(&summary).unwrap_or_default().as_bytes())?;
        f.write_all(b"\n")?;
        eprintln!("PACE06 saved rows={rows} run_s={run:.1} reason={reason}");
        QUIT.store(true, Ordering::Relaxed);
        Ok(())
    }
}

pub(super) fn arm()->&'static str {
    static ARM:std::sync::OnceLock<String>=std::sync::OnceLock::new();
    ARM.get_or_init(||{
        let x=std::env::var("PACE_ARM31").unwrap_or("A".into());
        assert!(matches!(x.as_str(),"A"|"M03"|"SEA"|"B"));
        x
    }).as_str()
}
