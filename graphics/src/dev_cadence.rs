//! Desktop Dev only. A successful SurfaceTexture::present() return is a CPU
//! observation. wgpu does not tell us when this frame reached the screen.
//! No renderer handles, strings to allocate, disk I/O or waits on the hot path.
use std::{
    env, fs,
    io::{self, Write},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicU32, Ordering},
        mpsc::{self, Receiver, RecvTimeoutError, SyncSender, TrySendError},
        Arc,
    },
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const DIR: &str = "SKYARC_CADENCE_DIR";
const QUEUE: usize = 512;
const SLOTS: usize = 4;
const FILE_LIMIT: usize = 8 * 1024 * 1024;
const NS_MILLIHZ: u128 = 1_000_000_000_000;
const FLUSH: Duration = Duration::from_millis(500);
// Any column change requires a NEW version here and a matching exporter.
// Old and unknown slots are never migrated or claimed by a newer schema.
macro_rules! schema {
    () => {
        "v3"
    };
}
const SLOT_PREFIX: &str = concat!("frames-", schema!(), "-");
const HEADER: &str = concat!(
    "skyarc_wgpu_", schema!(), ",version,build,os,run_unix_ns,pid,frame,segment,boundary,queue_dropped,",
    "reference,reference_millihz,budget_ns,present_return_ns,raw_return_gap_ns,submit_gap_ns,",
    "active_interval_ns,cpu_return_fps,jitter_vs_budget_ns,delta_interval_ns,late_ns,missed_slots_est,",
    "before_request_ns,acquire_ns,input_prime_ns,sim_encode_submit_ns,notify_present_ns,",
    "update_elapsed_ns,tick,tick_delta,blend,paused,live,aircraft,preset,route,profile,camera,",
    "period,weather,visibility,rays_requested,hud,msaa,width,height,prime,",
    "reloaded,idle,surface_timeouts,surface_recoveries,discarded_drawables,reconfigure,startup,",
    "gpu_adapter,gpu_backend,present_mode,run_order,exit_ns,stream_stats\n"
);

/// Only this scalar crosses the event/flight thread boundary. Each queued
/// frame owns a snapshot so a later display change cannot relabel old data.
#[derive(Clone, Default)]
pub struct Monitor(Arc<AtomicU32>);

impl Monitor {
    pub fn for_args(args: &[String]) -> Option<Self> {
        Self::configured(args, env::var_os(DIR).as_deref())
    }

    fn configured(args: &[String], dir: Option<&std::ffi::OsStr>) -> Option<Self> {
        if cfg!(any(
            target_os = "ios",
            target_os = "visionos",
            target_os = "android"
        )) || args
            .iter()
            .any(|s| s == "--no-cadence" || s == "--no-frame-log")
        {
            return None;
        }
        match dir {
            // Also rejects empty, "off" and "0" before creating a monitor.
            Some(value) if !valid_root(Path::new(value)) => None,
            None if args.iter().any(|s| s == "--smoke" || s == "--soak") => None,
            _ => Some(Self::default()),
        }
    }

    pub fn update(&self, rate: Option<u32>) {
        self.0.store(rate.unwrap_or(0), Ordering::Relaxed);
    }

    fn rate(&self) -> Option<u32> {
        match self.0.load(Ordering::Relaxed) {
            0 => None,
            value => Some(value),
        }
    }
}

#[derive(Clone, Copy)]
pub struct Scene {
    pub update_elapsed: Option<Duration>,
    pub tick: u32,
    pub blend: f32,
    pub paused: bool,
    pub live: bool,
    pub aircraft: &'static str,
    pub preset: usize,
    pub route: u32,
    pub profile: &'static str,
    pub camera: u8,
    pub period: &'static str,
    pub weather: u8,
    pub visibility: u8,
    pub rays: bool,
    pub hud: bool,
    pub msaa: u8,
    pub dim: [u32; 2],
    pub prime: bool,
}

impl Scene {
    fn same_configuration(&self, old: &Self) -> bool {
        self.aircraft == old.aircraft
            && self.live == old.live
            && self.preset == old.preset
            && self.route == old.route
            && self.profile == old.profile
            && self.camera == old.camera
            && self.period == old.period
            && self.weather == old.weather
            && self.visibility == old.visibility
            && self.rays == old.rays
            && self.hud == old.hud
            && self.msaa == old.msaa
            && self.dim == old.dim
    }
}

#[derive(Default, Clone, Copy)]
pub struct Events {
    pub reloaded: bool,
    pub period_changed: bool,
    pub resized: bool,
    pub primed: bool,
    pub idle: &'static str,
    pub timeouts: u64,
    pub recoveries: u64,
    pub discarded: u64,
    unfocused: bool,
    focus_changed: bool,
    occluded: bool,
}

impl Events {
    pub fn focus(&mut self, focused: bool) {
        self.focus_changed |= self.unfocused == focused;
        self.unfocused = !focused;
    }

    pub fn occlude(&mut self, hidden: bool) {
        if self.occluded != hidden {
            self.idle = "occluded";
            self.occluded = hidden;
        }
    }

    fn idle_reason(&self) -> &'static str {
        if self.occluded {
            "occluded"
        } else if self.unfocused && self.idle.is_empty() {
            "unfocused"
        } else {
            self.idle
        }
    }
}

struct Frame {
    seq: u64,
    monitor_millihz: Option<u32>,
    times: [Instant; 5],
    scene: Scene,
    events: Events,
}

struct Run {
    start: Instant,
    unix_ns: u128,
    version: &'static str,
    build: &'static str,
    device: String,
    order: u128,
}

// Only static device metadata and the final renderer counters need strings.
// Never send arbitrary CSV separators, paths or unbounded adapter labels.
fn field(value: &str) -> String {
    let mut label: String = value
        .chars()
        .take(384)
        .map(|c| match c {
            'a'..='z' | 'A'..='Z' | '0'..='9' | ' ' | '.' | '-' | '_' | '+' | '=' | '(' | ')' => c,
            ',' => '|',
            _ => '_',
        })
        .collect();
    if label.trim_start().starts_with(['=', '+', '-']) {
        label.truncate(383.min(label.len()));
        label.insert(0, '_');
    }
    label
}

fn device_fields(name: &str, mode: &str) -> String {
    let (adapter, backend) = name.rsplit_once(" / ").unwrap_or((name, ""));
    format!("{},{},{}", field(adapter), field(backend), field(mode))
}

// Separate capacity for the final event, even when all frame slots are full.
// It is not a frame, a successful acquisition or a presentation receipt.
struct Exit {
    at: Instant,
    seq: u64,
    reason: &'static str,
    aircraft: &'static str,
    events: Events,
    stats: String,
}

pub struct Recorder {
    monitor: Monitor,
    tx: Option<SyncSender<Frame>>,
    done: Receiver<()>,
    tail: Option<SyncSender<Exit>>,
    seq: u64,
    pub events: Events,
}

impl Recorder {
    pub fn start(
        version: &'static str,
        build: &'static str,
        monitor: Monitor,
        adapter: &str,
        present_mode: &str,
    ) -> Option<Self> {
        let run = Run {
            start: Instant::now(),
            unix_ns: SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .ok()?
                .as_nanos(),
            version,
            build,
            device: device_fields(adapter, present_mode),
            order: 0,
        };
        let (tx, rx) = mpsc::sync_channel(QUEUE);
        let (tail, terminal) = mpsc::sync_channel(1);
        let (finish, done) = mpsc::sync_channel(1);
        std::thread::Builder::new()
            .name("skyarc-wgpu-cadence".into())
            .spawn(move || {
                if let Err(error) = write_frames(rx, terminal, run, output_dir, FILE_LIMIT) {
                    let _ = writeln!(io::stderr(), "Dev wgpu cadence disabled: {error}");
                }
                let _ = finish.send(());
            })
            .ok()?;
        Some(Self {
            monitor,
            tx: Some(tx),
            done,
            tail: Some(tail),
            seq: 0,
            events: Events::default(),
        })
    }

    // First reason wins. A known failure may seal the log before shutdown,
    // even when the renderer must be retained.
    pub fn finish(&mut self, reason: &'static str, aircraft: &'static str, stats: String) {
        if let Some(tx) = self.tail.take() {
            let _ = tx.try_send(Exit {
                at: Instant::now(),
                seq: self.seq,
                reason,
                aircraft,
                events: self.events,
                stats,
            });
        }
        self.seal();
    }

    fn seal(&mut self) {
        drop(self.tail.take());
        drop(self.tx.take());
    }

    pub fn frame(&mut self, times: [Instant; 5], scene: Scene) {
        let Some(tx) = &self.tx else { return };
        self.seq += 1;
        match tx.try_send(Frame {
            seq: self.seq,
            monitor_millihz: self.monitor.rate(),
            times,
            scene,
            events: self.events,
        }) {
            Ok(()) => {
                self.events = Events {
                    unfocused: self.events.unfocused,
                    occluded: self.events.occluded,
                    ..Events::default()
                }
            }
            // Carry pending boundaries to the next recorded sample. Its frame
            // number reveals the exact number of missing observations.
            Err(TrySendError::Full(_)) => {}
            Err(TrySendError::Disconnected(_)) => self.tx = None,
        }
    }
}

impl Drop for Recorder {
    fn drop(&mut self) {
        self.seal();
        // Only after the flight exits. A stalled disk cannot hold up teardown.
        // Explicitly enabled automated runs get the same bounded drain.
        let _ = self.done.recv_timeout(Duration::from_millis(100));
    }
}

#[derive(Default)]
struct History {
    previous: Option<Frame>,
    previous_interval: Option<u128>,
    segment: u64,
}

impl History {
    fn row(&mut self, run: &Run, frame: Frame, row: &mut String) -> std::fmt::Result {
        use std::fmt::Write;
        let prev = self.previous.as_ref();
        // Subtract once from a common origin before differencing. Pairwise
        // Instant conversion can otherwise lose nanoseconds on fractional clocks.
        let ns = |t: Instant| t.duration_since(run.start).as_nanos();
        let [request, acquired, update, submitted, returned] = frame.times.map(ns);
        let s = frame.scene;
        let e = frame.events;
        let lost = frame.seq - prev.map_or(0, |p| p.seq) - 1;
        // Treat the first two successful returns as the layer handshake.
        // Raw time and all five phases remain visible for every transition.
        let startup = frame.seq <= 2;
        let reconfigure = match (e.period_changed, e.resized) {
            (true, true) => "period+size",
            (true, false) => "period",
            (false, true) => "size",
            (false, false) => "",
        };
        let prime = s.prime || e.primed;
        let boundary = match prev {
            _ if lost > 0 => "queue_gap",
            None => "start",
            // Lost/outdated surfaces require a synchronous drain and rebuild.
            // A timeout alone remains a real flight pacing observation.
            _ if e.recoveries > 0 => "surface_recovery",
            _ if e.focus_changed && e.unfocused => "focus_lost",
            _ if e.focus_changed => "focus_regained",
            _ if e.occluded && !e.idle.is_empty() => "occluded",
            _ if e.reloaded => "restart",
            _ if startup => "startup",
            _ if !reconfigure.is_empty() => "reconfigure",
            _ if prime => "prime",
            Some(p) if s.tick < p.scene.tick => "tick_reset",
            Some(p) if returned <= ns(p.times[4]) => "clock_repeat",
            Some(p) if s.paused && !p.scene.paused => "pause",
            Some(p) if !s.paused && (p.scene.paused || !e.idle.is_empty()) => "resume",
            Some(p) if p.monitor_millihz != frame.monitor_millihz => "reference_change",
            Some(p) if !s.same_configuration(&p.scene) => "scene_change",
            _ if s.update_elapsed.is_none() => "no_update",
            _ => "",
        };
        if !boundary.is_empty() {
            self.segment += 1;
        }
        let mhz = frame.monitor_millihz.unwrap_or(60_000);
        let reference = if frame.monitor_millihz.is_some() {
            "visible_monitor"
        } else {
            "fallback"
        };
        let budget = (NS_MILLIHZ + u128::from(mhz / 2)) / u128::from(mhz);
        row.clear();
        write!(row, "cpu_present_return,{},{},{},{},{},{},{},{boundary},{lost},{reference},{mhz},{budget},{},",
            run.version, run.build, env::consts::OS, run.unix_ns, std::process::id(),
            frame.seq, self.segment, returned)?;
        let mut interval = None;
        if let Some(p) = prev {
            let raw = returned.saturating_sub(ns(p.times[4]));
            write!(row, "{raw},{},", submitted.saturating_sub(ns(p.times[3])))?;
            if boundary.is_empty() && !s.paused && !e.unfocused && !e.occluded && raw != 0 {
                interval = Some(raw);
            }
        } else {
            row.push_str(",,");
        }
        if let Some(dt) = interval {
            // Estimates relative to a nominal reference, never display drops.
            // Compare the exact rational period, including 59.94 Hz and ties.
            let elapsed_slots = (dt * u128::from(mhz) + NS_MILLIHZ / 2) / NS_MILLIHZ;
            let missed = elapsed_slots.saturating_sub(1);
            write!(
                row,
                "{dt},{:.3},{},",
                1e9 / dt as f64,
                dt as i128 - budget as i128
            )?;
            if let Some(last) = self.previous_interval {
                write!(row, "{}", dt as i128 - last as i128)?;
            }
            write!(row, ",{},{missed},", dt.saturating_sub(budget))?;
        } else {
            row.push_str(",,,,,,");
        }
        if let Some(p) = prev.filter(|_| lost == 0) {
            write!(row, "{}", request.saturating_sub(ns(p.times[4])))?;
        }
        write!(
            row,
            ",{},{},{},{},",
            acquired.saturating_sub(request),
            update.saturating_sub(acquired),
            submitted.saturating_sub(update),
            returned.saturating_sub(submitted)
        )?;
        if let Some(dt) = s.update_elapsed {
            write!(row, "{}", dt.as_nanos())?;
        }
        write!(row, ",{},", s.tick)?;
        if let Some(p) = prev.filter(|_| interval.is_some()) {
            write!(row, "{}", s.tick - p.scene.tick)?;
        }
        writeln!(
            row,
            ",{:.6},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{reconfigure},{startup},{},{},,",
            s.blend,
            s.paused,
            s.live,
            s.aircraft,
            s.preset,
            s.route,
            s.profile,
            s.camera,
            s.period,
            s.weather,
            s.visibility,
            s.rays,
            s.hud,
            s.msaa,
            s.dim[0],
            s.dim[1],
            prime,
            e.reloaded,
            e.idle_reason(),
            e.timeouts,
            e.recoveries,
            e.discarded,
            run.device,
            run.order,
        )?;
        self.previous = Some(frame);
        self.previous_interval = interval;
        Ok(())
    }
}

fn exit_row(run: &Run, history: &History, end: Exit) -> String {
    use std::fmt::Write;
    let mut row = String::with_capacity(768);
    let e = end.events;
    let lost = end
        .seq
        .saturating_sub(history.previous.as_ref().map_or(0, |p| p.seq));
    // Leave every CPU return, stage, tick and timing field empty. The frame
    // number identifies the last attempted log, not a new successful return.
    for (i, key) in HEADER.trim_end().split(',').enumerate() {
        if i == 0 {
            row.push_str("recorder_end");
            continue;
        }
        row.push(',');
        match key {
            "version" => row.push_str(run.version),
            "build" => row.push_str(run.build),
            "os" => row.push_str(env::consts::OS),
            "run_unix_ns" => write!(row, "{}", run.unix_ns).unwrap(),
            "pid" => write!(row, "{}", std::process::id()).unwrap(),
            "frame" => write!(row, "{}", end.seq).unwrap(),
            "segment" => write!(row, "{}", history.segment + 1).unwrap(),
            "boundary" => row.push_str(end.reason),
            "queue_dropped" => write!(row, "{lost}").unwrap(),
            "aircraft" => row.push_str(end.aircraft),
            "idle" => row.push_str(e.idle_reason()),
            "surface_timeouts" => write!(row, "{}", e.timeouts).unwrap(),
            "surface_recoveries" => write!(row, "{}", e.recoveries).unwrap(),
            "discarded_drawables" => write!(row, "{}", e.discarded).unwrap(),
            "gpu_adapter" => row.push_str(run.device.split(',').next().unwrap_or("")),
            "gpu_backend" => row.push_str(run.device.split(',').nth(1).unwrap_or("")),
            "present_mode" => row.push_str(run.device.split(',').nth(2).unwrap_or("")),
            "run_order" => write!(row, "{}", run.order).unwrap(),
            "exit_ns" => write!(row, "{}", end.at.duration_since(run.start).as_nanos()).unwrap(),
            "stream_stats" => row.push_str(&field(&end.stats)),
            _ => {}
        }
    }
    row.push('\n');
    row
}

fn default_root() -> io::Result<PathBuf> {
    let required = |key| {
        env::var_os(key)
            .map(PathBuf::from)
            .ok_or_else(|| io::Error::other("missing application state directory"))
    };
    if cfg!(target_os = "macos") {
        #[cfg(target_os = "macos")]
        if mounted(Path::new("/Volumes/SkyArcStorage")) {
            return Ok(PathBuf::from(
                "/Volumes/SkyArcStorage/Diagnostics/FrameCadence",
            ));
        }
        if env::current_exe()?.starts_with("/Volumes") {
            return Err(io::Error::other("SkyArc project storage unavailable"));
        }
        return Ok(required("HOME")?.join("Library/Caches/org.skyarc.dev/FrameCadence"));
    }
    if cfg!(windows) {
        return Ok(required("LOCALAPPDATA")?.join("SkyArc/FrameCadence"));
    }
    let state = match env::var_os("XDG_STATE_HOME").map(PathBuf::from) {
        Some(path) if path.is_absolute() => path,
        _ => required("HOME")?.join(".local/state"),
    };
    Ok(state.join("SkyArc/FrameCadence"))
}

#[cfg(target_os = "macos")]
fn mounted(volume: &Path) -> bool {
    use std::os::unix::fs::MetadataExt;
    let (Ok(dir), Ok(parent)) = (
        volume.symlink_metadata(),
        Path::new("/Volumes").symlink_metadata(),
    ) else {
        return false;
    };
    parent.is_dir() && dir.is_dir() && dir.dev() != parent.dev()
}

fn output_dir() -> io::Result<PathBuf> {
    let root = match env::var_os(DIR) {
        Some(root) => PathBuf::from(root),
        None => default_root()?,
    };
    recording_dir(root)
}

fn valid_root(root: &Path) -> bool {
    root.is_absolute()
        && !root
            .components()
            .any(|c| matches!(c, std::path::Component::ParentDir))
}

#[cfg(target_os = "macos")]
fn physical_root(root: PathBuf) -> io::Result<PathBuf> {
    use std::os::unix::fs::MetadataExt;
    let project = env::var_os("HOME")
        .map(PathBuf::from)
        .filter(|p| p.parent() == Some(Path::new("/Users")))
        .map(|p| p.join("Documents/Me Projects/SkyArcEngine"));
    let (alias, target, system) = if root.starts_with("/tmp") {
        (Path::new("/tmp"), Path::new("/private/tmp"), true)
    } else if root.starts_with("/var/folders") {
        (Path::new("/var"), Path::new("/private/var"), true)
    } else if let Some(alias) = project.as_deref().filter(|p| root.starts_with(p)) {
        (
            alias,
            Path::new("/Volumes/SkyArcStorage/Workspace/SkyArcEngine"),
            false,
        )
    } else {
        return Ok(root);
    };
    // Only these existing links are aliases. Never follow arbitrary parents
    // in the logical prefix or below the physical mount.
    let device = Path::new("/").metadata()?.dev();
    for parent in alias.ancestors().skip(1) {
        let info = parent.symlink_metadata()?;
        if !info.is_dir() || info.dev() != device {
            return Err(io::Error::other("invalid cadence alias parent"));
        }
    }
    let info = alias.symlink_metadata()?;
    if !info.is_symlink() {
        return Ok(root);
    }
    let link = fs::read_link(alias)?;
    if (system && info.uid() != 0)
        || !(link == target || system && link == target.strip_prefix("/").unwrap())
        || !target.symlink_metadata()?.is_dir()
    {
        return Err(io::Error::other("invalid cadence alias"));
    }
    Ok(target.join(root.strip_prefix(alias).unwrap()))
}

fn recording_dir(root: PathBuf) -> io::Result<PathBuf> {
    if !valid_root(&root) {
        return Err(io::Error::other(
            "cadence root must be an absolute path without '..'",
        ));
    }
    #[cfg(target_os = "macos")]
    let root = physical_root(root)?;
    let dir = root.join("Dev-wgpu");
    // Validate each existing parent before creating its child. Never
    // create a missing volume or follow a pre-existing symbolic link.
    let mut path = dir.ancestors().last().unwrap().to_path_buf();
    #[cfg(target_os = "macos")]
    if root
        .iter()
        .nth(1)
        .is_some_and(|v| v.eq_ignore_ascii_case("volumes") && v != "Volumes")
    {
        return Err(io::Error::other("invalid volume prefix"));
    }
    #[cfg(target_os = "macos")]
    if let Ok(relative) = root.strip_prefix("/Volumes") {
        path = Path::new("/Volumes").join(
            relative
                .iter()
                .next()
                .ok_or_else(|| io::Error::other("missing volume"))?,
        );
        if !mounted(&path) {
            return Err(io::Error::other("cadence volume unavailable"));
        }
    }
    #[cfg(target_os = "macos")]
    use std::os::unix::fs::MetadataExt;
    #[cfg(target_os = "macos")]
    let device = path.symlink_metadata()?.dev();
    for child in dir.strip_prefix(&path).unwrap().iter() {
        path.push(child);
        let info = match path.symlink_metadata() {
            Ok(info) => info,
            Err(e) if e.kind() == io::ErrorKind::NotFound => {
                match fs::create_dir(&path) {
                    Ok(()) => {}
                    Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
                    Err(e) => return Err(e),
                }
                path.symlink_metadata()?
            }
            Err(e) => return Err(e),
        };
        if !info.is_dir() {
            return Err(io::Error::other("invalid cadence directory"));
        }
        #[cfg(target_os = "macos")]
        if info.dev() != device {
            return Err(io::Error::other("unexpected cadence mount"));
        }
    }
    Ok(dir)
}

#[path = "cadence_slots.rs"]
mod slots;
#[cfg(test)]
use slots::publish_new;
use slots::{open_slot, rotate};
#[cfg(test)]
use std::fs::File;

fn rank_row(first: &str) -> Option<(u128, u64)> {
    if !first.ends_with('\n') {
        return (first.len() < 2048
            && ["cpu_present_return,", "recorder_end,"]
                .iter()
                .any(|tag| tag.starts_with(first) || first.starts_with(tag)))
        .then_some((0, 0));
    }
    let fields = first.trim_end().split(',').collect::<Vec<_>>();
    if fields.len() != HEADER.split(',').count() {
        return None;
    }
    let time = match fields[0] {
        "cpu_present_return" => fields[13],
        "recorder_end" => fields[58],
        _ => return None,
    };
    time.parse::<u128>().ok()?;
    fields[4].parse::<u128>().ok()?;
    Some((fields[57].parse().ok()?, fields[6].parse().ok()?))
}

// A wall clock that moves backwards must not make the active writer
// overwrite its own new slots before previously retained sessions.
fn next_order(dir: &Path, now: u128) -> io::Result<u128> {
    use std::io::{BufRead, BufReader, Read};
    let mut order = now;
    for i in 0..SLOTS {
        let path = dir.join(format!("{SLOT_PREFIX}{i}.csv"));
        if !path.symlink_metadata().is_ok_and(|m| m.is_file()) {
            continue;
        }
        let Ok(file) = fs::File::open(path) else {
            continue;
        };
        let mut reader = BufReader::new(file.take((HEADER.len() + 2048) as u64));
        let mut header = String::new();
        let mut row = String::new();
        if reader.read_line(&mut header).is_ok()
            && header == HEADER
            && reader.read_line(&mut row).is_ok()
        {
            if let Some((age, _)) = rank_row(&row) {
                order = order.max(
                    age.checked_add(1)
                        .ok_or_else(|| io::Error::other("cadence order overflow"))?,
                );
            }
        }
    }
    Ok(order)
}

fn write_frames(
    rx: Receiver<Frame>,
    terminal: Receiver<Exit>,
    mut run: Run,
    output: impl FnOnce() -> io::Result<PathBuf>,
    file_limit: usize,
) -> io::Result<()> {
    let mut next_frame = rx.recv().ok();
    let early_exit = if next_frame.is_none() {
        let Ok(end) = terminal.try_recv() else {
            return Ok(());
        };
        if end.seq == 0
            && end.reason == "loop_end"
            && end.events.timeouts == 0
            && end.events.recoveries == 0
            && end.events.discarded == 0
        {
            // A clean close before the first return has no cadence evidence.
            // Do not evict a historical slot just to record it.
            return Ok(());
        }
        Some(end)
    } else {
        None
    };
    let dir = output()?;
    run.order = next_order(&dir, run.unix_ns)?;
    let mut writer = open_slot(&dir)?;
    let mut bytes = HEADER.len();
    let mut history = History::default();
    let mut row = String::with_capacity(512);
    let mut last_flush = Instant::now();
    while let Some(frame) = next_frame {
        let paused = frame.scene.paused;
        history
            .row(&run, frame, &mut row)
            .map_err(io::Error::other)?;
        if bytes + row.len() > file_limit {
            rotate(&dir, &mut writer)?;
            bytes = HEADER.len();
        }
        writer.write_all(row.as_bytes())?;
        bytes += row.len();
        if paused || last_flush.elapsed() >= FLUSH {
            writer.flush()?;
            last_flush = Instant::now();
        }
        next_frame = match rx.recv_timeout(FLUSH) {
            Ok(next) => Some(next),
            Err(RecvTimeoutError::Disconnected) => None,
            Err(RecvTimeoutError::Timeout) => {
                writer.flush()?;
                // Do not periodically wake a paused or occluded flight.
                rx.recv().ok()
            }
        };
    }
    if let Some(end) = early_exit.or_else(|| terminal.try_recv().ok()) {
        let row = exit_row(&run, &history, end);
        if bytes + row.len() > file_limit {
            rotate(&dir, &mut writer)?;
        }
        writer.write_all(row.as_bytes())?;
    }
    writer.flush()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    fn run() -> Run {
        Run {
            start: Instant::now(),
            unix_ns: 42,
            version: "fixture",
            build: "0",
            device: device_fields("Test / Metal", "AutoVsync"),
            order: 42,
        }
    }

    fn sample(run: &Run, seq: u64, at_us: u64) -> Frame {
        let times =
            [4000, 3000, 2000, 1000, 0].map(|back| run.start + Duration::from_micros(at_us - back));
        Frame {
            seq,
            monitor_millihz: Some(60_000),
            times,
            events: Events::default(),
            scene: Scene {
                update_elapsed: Some(Duration::from_millis(16)),
                tick: seq as u32 * 2,
                blend: 0.25,
                paused: false,
                live: true,
                aircraft: "Arc07",
                preset: 1,
                route: 0,
                profile: "Arcade",
                camera: 0,
                period: "dusk",
                weather: 0,
                visibility: 0,
                rays: true,
                hud: true,
                msaa: 1,
                dim: [1120, 660],
                prime: false,
            },
        }
    }

    fn parse(row: &str) -> HashMap<&str, &str> {
        let columns = HEADER.trim_end().split(',');
        let values = row.trim_end().split(',');
        assert_eq!(columns.clone().count(), values.clone().count(), "{row}");
        columns.zip(values).collect()
    }

    fn record(h: &mut History, r: &Run, f: Frame) -> HashMap<String, String> {
        let mut row = String::new();
        h.row(r, f, &mut row).unwrap();
        parse(&row)
            .into_iter()
            .map(|(k, v)| (k.to_owned(), v.to_owned()))
            .collect()
    }

    #[test]
    fn raw_phases_sum_to_cpu_interval_and_keep_real_hitches() {
        let r = run();
        let mut h = History::default();
        let a = record(&mut h, &r, sample(&r, 1, 10_000));
        assert_eq!(a["skyarc_wgpu_v3"], "cpu_present_return");
        assert_eq!(a["boundary"], "start");
        assert_eq!(a["active_interval_ns"], "");
        assert_eq!(a["tick_delta"], "");
        let startup = record(&mut h, &r, sample(&r, 2, 15_000));
        assert_eq!(startup["boundary"], "startup");
        assert_eq!(startup["active_interval_ns"], "");
        let b = record(&mut h, &r, sample(&r, 3, 40_000));
        assert_eq!(b["missed_slots_est"], "1"); // Exactly 1.5 slots.
        assert_eq!(b["late_ns"], "8333333");
        assert_eq!(b["cpu_return_fps"], "40.000");
        assert_eq!(b["tick_delta"], "2");
        let phases: u64 = [
            "before_request_ns",
            "acquire_ns",
            "input_prime_ns",
            "sim_encode_submit_ns",
            "notify_present_ns",
        ]
        .map(|name| b[name].parse::<u64>().unwrap())
        .iter()
        .sum();
        assert_eq!(phases, 25_000_000);
        let mut stalled = sample(&r, 4, 540_000);
        stalled.scene.tick = 6;
        stalled.scene.update_elapsed = Some(Duration::from_millis(500));
        stalled.events.timeouts = 2;
        let c = record(&mut h, &r, stalled);
        assert_eq!(c["active_interval_ns"], "500000000");
        assert_eq!(c["delta_interval_ns"], "475000000");
        assert_eq!(c["missed_slots_est"], "29");
        assert_eq!(c["tick_delta"], "0");
        assert_eq!(c["surface_timeouts"], "2");
        let d = record(&mut h, &r, sample(&r, 5, 550_000));
        assert_eq!(d["jitter_vs_budget_ns"], "-6666667");
        assert_eq!(d["missed_slots_est"], "0");
        assert_eq!(d["late_ns"], "0");
    }

    #[test]
    fn pause_occlusion_restart_and_loop_are_not_flight_hitches() {
        let r = run();
        let mut h = History::default();
        let mut initial = sample(&r, 1, 10_000);
        initial.monitor_millihz = None;
        let first = record(&mut h, &r, initial);
        record(&mut h, &r, sample(&r, 2, 20_000));
        assert_eq!(first["reference"], "fallback");
        for (i, expected) in ["pause", "", "resume", "restart", "tick_reset", "resume"]
            .iter()
            .enumerate()
        {
            let seq = i as u64 + 3;
            let mut f = sample(&r, seq, seq * 1_000_000);
            f.scene.paused = seq == 3 || seq == 4;
            f.events.reloaded = seq == 6;
            if seq == 7 {
                f.scene.tick = 1;
            }
            if seq == 8 {
                f.events.idle = "occluded";
            }
            let row = record(&mut h, &r, f);
            assert_eq!(&row["boundary"], expected);
            assert!(!row["raw_return_gap_ns"].is_empty());
            for name in [
                "cpu_return_fps",
                "active_interval_ns",
                "delta_interval_ns",
                "missed_slots_est",
                "tick_delta",
            ] {
                assert_eq!(row[name], "");
            }
        }
        let next = record(&mut h, &r, sample(&r, 9, 8_010_000));
        assert_eq!(next["cpu_return_fps"], "100.000");
        assert_eq!(next["delta_interval_ns"], "");
    }

    #[test]
    fn bounded_queue_does_not_block_or_turn_missing_samples_into_hitches() {
        let (tx, rx) = mpsc::sync_channel(1);
        let mut recorder = Recorder {
            monitor: Monitor::default(),
            tx: Some(tx),
            done: mpsc::channel().1,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        let r = run();
        let mut h = History::default();
        for seq in 1..=4 {
            let f = sample(&r, seq, seq * 10_000);
            if seq == 2 {
                recorder.events.reloaded = true;
            }
            recorder.frame(f.times, f.scene);
            if seq == 3 {
                record(&mut h, &r, rx.try_recv().unwrap());
            }
        }
        let row = record(&mut h, &r, rx.try_recv().unwrap());
        assert_eq!(row["frame"], "4");
        assert_eq!(row["boundary"], "queue_gap");
        assert_eq!(row["queue_dropped"], "2");
        assert_eq!(row["reloaded"], "true");
        assert_eq!(row["active_interval_ns"], "");
        assert_eq!(row["before_request_ns"], "");
        drop(rx);
        let f = sample(&r, 5, 50_000);
        recorder.frame(f.times, f.scene);
        assert!(recorder.tx.is_none());
    }

    fn scratch(name: &str) -> PathBuf {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir()
            .canonicalize()
            .unwrap()
            .join(format!("dev-cadence-{name}-{nonce}-{}", std::process::id()));
        recording_dir(root).unwrap()
    }

    #[test]
    fn slots_are_bounded_parseable_and_preserve_other_files() {
        let dir = scratch("rotate");
        let original = dir.join("frames-v3-0.csv");
        fs::write(&original, b"unrelated\n").unwrap();
        let saved = dir.join("my-export.csv");
        fs::write(&saved, HEADER).unwrap();
        let (tx, rx) = mpsc::sync_channel(80);
        let r = run();
        for seq in 1..=80 {
            tx.send(sample(&r, seq, seq * 10_000)).unwrap();
        }
        drop(tx);
        let cap = HEADER.len() + 1024;
        write_frames(rx, mpsc::channel().1, r, || Ok(dir.clone()), cap).unwrap();
        assert_eq!(fs::read(&original).unwrap(), b"unrelated\n");
        assert_eq!(fs::read_to_string(&saved).unwrap(), HEADER);
        assert_eq!(fs::read_dir(&dir).unwrap().count(), SLOTS + 1);
        let mut frames = Vec::new();
        for i in 1..SLOTS {
            let content = fs::read_to_string(dir.join(format!("frames-v3-{i}.csv"))).unwrap();
            assert!(content.len() <= cap);
            assert!(content.starts_with(HEADER));
            for row in content.lines().skip(1) {
                let fields = parse(row);
                assert_eq!(fields["aircraft"], "Arc07");
                frames.push(fields["frame"].parse::<u64>().unwrap());
            }
        }
        assert_eq!(frames.iter().max(), Some(&80));
        assert!(frames.len() < 80);
    }

    #[test]
    fn locked_unknown_and_linked_slots_are_left_intact() {
        let dir = scratch("locks");
        let mut owned = open_slot(&dir).unwrap();
        owned.write_all(b"active\n").unwrap();
        owned.flush().unwrap();
        let zero = dir.join("frames-v3-1.csv");
        fs::write(&zero, "").unwrap();
        let manual = dir.join("archive.csv");
        fs::write(&manual, format!("{HEADER}saved\n")).unwrap();
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&manual, dir.join("frames-v3-2.csv")).unwrap();
            fs::hard_link(&manual, dir.join("frames-v3-3.csv")).unwrap();
            assert!(open_slot(&dir).is_err());
        }
        assert_eq!(
            fs::read_to_string(&manual).unwrap(),
            format!("{HEADER}saved\n")
        );
        assert_eq!(fs::read_to_string(&zero).unwrap(), "");
        assert!(fs::read_to_string(dir.join("frames-v3-0.csv"))
            .unwrap()
            .ends_with("active\n"));
    }

    #[test]
    fn no_early_writes_no_relative_or_missing_volume_targets() {
        let (tx, rx) = mpsc::sync_channel(1);
        drop(tx);
        write_frames(
            rx,
            mpsc::channel().1,
            run(),
            || panic!("no samples"),
            FILE_LIMIT,
        )
        .unwrap();
        assert!(recording_dir(PathBuf::from("missing/relative")).is_err());
        assert!(recording_dir(env::temp_dir().join("../escape")).is_err());
        #[cfg(target_os = "macos")]
        assert!(
            recording_dir(PathBuf::from("/Volumes/SkyArc-NoSuchMount-for-tests/logs")).is_err()
        );
    }
    #[test]
    fn synchronous_transitions_keep_raw_time_and_reset_jitter_history() {
        let r = run();
        let mut h = History::default();
        let cases = [
            "start",
            "startup",
            "",
            "reconfigure",
            "reconfigure",
            "prime",
            "reconfigure",
            "prime",
            "no_update",
            "",
        ];
        for (i, boundary) in cases.iter().enumerate() {
            let n = i as u64 + 1;
            let mut f = sample(&r, n, n * 400_000);
            f.events.period_changed = matches!(n, 4 | 7);
            f.events.resized = matches!(n, 5 | 7);
            f.events.primed = n == 8;
            f.scene.prime = matches!(n, 4 | 6 | 7);
            if n <= 2 || f.scene.prime || n == 9 {
                f.scene.update_elapsed = None;
            }
            let a = record(&mut h, &r, f);
            assert_eq!(&a["boundary"], boundary);
            assert_eq!(a["startup"], (n <= 2).to_string());
            assert_eq!(
                a["reconfigure"],
                match n {
                    4 => "period",
                    5 => "size",
                    7 => "period+size",
                    _ => "",
                }
            );
            if n == 8 {
                assert_eq!(a["prime"], "true");
            }
            if n > 1 {
                assert_eq!(a["raw_return_gap_ns"], "400000000");
                let phases: u64 = [
                    "before_request_ns",
                    "acquire_ns",
                    "input_prime_ns",
                    "sim_encode_submit_ns",
                    "notify_present_ns",
                ]
                .map(|k| a[k].parse::<u64>().unwrap())
                .iter()
                .sum();
                assert_eq!(phases, 400_000_000);
            }
            if !boundary.is_empty() {
                for key in [
                    "active_interval_ns",
                    "missed_slots_est",
                    "late_ns",
                    "cpu_return_fps",
                    "delta_interval_ns",
                    "tick_delta",
                ] {
                    assert_eq!(a[key], "");
                }
            } else {
                assert_eq!(a["active_interval_ns"], "400000000");
                assert_eq!(a["delta_interval_ns"], "");
            }
        }
    }

    #[test]
    fn monitor_changes_are_snapshotted_before_queueing() {
        let reference = Monitor::default();
        let (tx, rx) = mpsc::sync_channel(6);
        let mut recorder = Recorder {
            monitor: reference.clone(),
            tx: Some(tx),
            done: mpsc::channel().1,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        let r = run();
        for (i, rate) in [
            None,
            Some(59_940),
            Some(59_940),
            Some(120_000),
            Some(120_000),
            Some(0),
        ]
        .into_iter()
        .enumerate()
        {
            reference.update(rate);
            let n = i as u64 + 1;
            let f = sample(&r, n, n * 10_000);
            recorder.frame(f.times, f.scene);
        }
        recorder.seal();
        let mut h = History::default();
        let rows: Vec<_> = rx.iter().map(|f| record(&mut h, &r, f)).collect();
        assert_eq!(rows[0]["reference"], "fallback");
        assert_eq!(rows[2]["reference"], "visible_monitor");
        assert_eq!(rows[2]["reference_millihz"], "59940");
        assert_eq!(rows[2]["budget_ns"], "16683350");
        assert_eq!(rows[3]["boundary"], "reference_change");
        assert_eq!(rows[3]["missed_slots_est"], "");
        assert_eq!(rows[4]["budget_ns"], "8333333");
        assert_eq!(rows[4]["delta_interval_ns"], "");
        assert_eq!(rows[5]["reference"], "fallback");
        assert_eq!(rows[5]["boundary"], "reference_change");
    }

    #[test]
    fn disabling_precedes_all_automation_overrides() {
        let explicit = Some(std::ffi::OsStr::new("/scratch"));
        assert!(Monitor::configured(&[], None).is_some());
        for value in ["", "0", "off", "OFF"] {
            let dir = Some(std::ffi::OsStr::new(value));
            assert!(Monitor::configured(&[], dir).is_none());
            assert!(Monitor::configured(&["--smoke".into()], dir).is_none());
        }
        for mode in ["--soak", "--smoke"] {
            assert!(Monitor::configured(&[mode.into()], None).is_none());
            assert!(Monitor::configured(&[mode.into()], explicit).is_some());
            assert!(Monitor::configured(&[mode.into(), "--no-cadence".into()], explicit).is_none());
        }
        assert!(Monitor::configured(&["--no-cadence".into()], None).is_none());
    }

    #[test]
    fn only_one_free_slot_rotates_and_never_loses_its_header() {
        let dir = scratch("single");
        let mut held = Vec::new();
        for _ in 0..3 {
            held.push(open_slot(&dir).unwrap());
        }
        let r = run();
        let (tx, rx) = mpsc::sync_channel(25);
        for n in 1..=25 {
            tx.send(sample(&r, n, n * 10_000)).unwrap();
        }
        drop(tx);
        write_frames(
            rx,
            mpsc::channel().1,
            r,
            || Ok(dir.clone()),
            HEADER.len() + 405,
        )
        .unwrap();
        let sole = dir.join(format!("{SLOT_PREFIX}3.csv"));
        let raw = fs::read_to_string(&sole).unwrap();
        assert!(raw.starts_with(HEADER));
        assert_eq!(parse(raw.lines().last().unwrap())["frame"], "25");
        let leased = open_slot(&dir).unwrap();
        assert_eq!(fs::read_to_string(&sole).unwrap(), HEADER);
        assert!(open_slot(&dir).is_err());
        drop(leased);
        drop(held);
    }

    #[test]
    fn tie_on_filesystem_mtime_cannot_discard_newest_chunk() {
        let dir = scratch("age");
        let r = run();
        for (i, seq) in [400, 300, 200, 100].iter().copied().enumerate() {
            let mut file = File::create(dir.join(format!("{SLOT_PREFIX}{i}.csv"))).unwrap();
            let mut row = String::new();
            History::default()
                .row(&r, sample(&r, seq, seq * 10_000), &mut row)
                .unwrap();
            file.write_all(format!("{HEADER}{row}").as_bytes()).unwrap();
            file.set_modified(UNIX_EPOCH + Duration::from_secs(1_700_000_000))
                .unwrap();
        }
        drop(open_slot(&dir).unwrap());
        let retained = fs::read_to_string(dir.join(format!("{SLOT_PREFIX}0.csv"))).unwrap();
        assert_eq!(parse(retained.lines().last().unwrap())["frame"], "400");
        assert_eq!(
            fs::read_to_string(dir.join(format!("{SLOT_PREFIX}3.csv"))).unwrap(),
            HEADER
        );
    }

    #[test]
    fn generation_upgrade_preserves_unknown_and_legacy_slots() {
        let dir = scratch("schema");
        for i in 0..4 {
            fs::write(dir.join(format!("frames-v1-{i}.csv")), []).unwrap();
        }
        let occupied = dir.join("frames-v3-0.csv");
        fs::write(&occupied, b"unrelated").unwrap();
        assert_eq!(
            publish_new(&occupied).unwrap_err().kind(),
            io::ErrorKind::AlreadyExists
        );
        let lease = open_slot(&dir).unwrap();
        assert_eq!(fs::read(&occupied).unwrap(), b"unrelated");
        assert_eq!(
            fs::read_to_string(dir.join("frames-v3-1.csv")).unwrap(),
            HEADER
        );
        drop(lease);
        for i in 0..4 {
            assert_eq!(
                fs::metadata(dir.join(format!("frames-v1-{i}.csv")))
                    .unwrap()
                    .len(),
                0
            );
        }
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 6);
    }

    #[test]
    fn concurrent_creators_publish_only_initialized_exclusive_files() {
        let dir = scratch("publish");
        let barrier = Arc::new(std::sync::Barrier::new(4));
        let mut workers = Vec::new();
        for _ in 0..4 {
            let barrier = barrier.clone();
            let dir = dir.clone();
            workers.push(std::thread::spawn(move || {
                barrier.wait();
                open_slot(&dir).unwrap()
            }));
        }
        let leases: Vec<_> = workers.into_iter().map(|t| t.join().unwrap()).collect();
        assert_eq!(leases.len(), 4);
        assert!(open_slot(&dir).is_err());
        drop(leases);
        for i in 0..4 {
            assert_eq!(
                fs::read_to_string(dir.join(format!("{SLOT_PREFIX}{i}.csv"))).unwrap(),
                HEADER
            );
        }
        assert_eq!(fs::read_dir(&dir).unwrap().count(), SLOTS);
    }

    #[test]
    fn recovery_drain_breaks_cadence_but_timeout_alone_counts() {
        let (r, mut h) = (run(), History::default());
        for n in 1..=3 {
            record(&mut h, &r, sample(&r, n, n * 10_000));
        }
        let mut recovery = sample(&r, 4, 430_000);
        recovery.events.recoveries = 2;
        let a = record(&mut h, &r, recovery);
        assert_eq!(a["boundary"], "surface_recovery");
        assert_eq!(a["raw_return_gap_ns"], "400000000");
        assert_eq!(a["surface_recoveries"], "2");
        assert_eq!(a["active_interval_ns"], "");
        assert_eq!(a["missed_slots_est"], "");
        let mut timeout = sample(&r, 5, 830_000);
        timeout.events.timeouts = 1;
        let b = record(&mut h, &r, timeout);
        assert_eq!(b["active_interval_ns"], "400000000");
        assert_eq!(b["missed_slots_est"], "23");
        assert_eq!(b["delta_interval_ns"], "");
    }

    #[test]
    fn replay_losing_focus_preserves_raw_gaps_until_focus_returns() {
        let (tx, rx) = mpsc::sync_channel(1);
        let mut log = Recorder {
            monitor: Monitor::default(),
            tx: Some(tx),
            done: mpsc::channel().1,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        let (r, mut h) = (run(), History::default());
        for n in 1..=7 {
            let mut f = sample(&r, n, n * 20_000);
            f.scene.live = false;
            if n == 4 || n == 6 {
                log.events.focus(n == 6);
            }
            log.frame(f.times, f.scene);
            let row = record(&mut h, &r, rx.try_recv().unwrap());
            if (4..=6).contains(&n) {
                assert_eq!(row["raw_return_gap_ns"], "20000000");
                assert_eq!(row["active_interval_ns"], "");
                assert_eq!(
                    row["boundary"],
                    match n {
                        4 => "focus_lost",
                        6 => "focus_regained",
                        _ => "",
                    }
                );
            }
            if n == 5 {
                assert_eq!(row["idle"], "unfocused");
            }
            if n == 7 {
                assert_eq!(row["active_interval_ns"], "20000000");
            }
        }
    }
    #[test]
    fn v3_scene_changes_keep_raw_time_but_cut_history() {
        for change in 0..13 {
            let (r, mut history) = (run(), History::default());
            for n in 1..=3 {
                record(&mut history, &r, sample(&r, n, n * 10_000));
            }
            let mut f = sample(&r, 4, 40_000);
            let s = &mut f.scene;
            match change {
                0 => s.hud = false,
                1 => s.rays = false,
                2 => s.preset = 2,
                3 => s.weather = 1,
                4 => s.visibility = 2,
                5 => s.period = "night",
                6 => s.route = 2,
                7 => s.camera = 4,
                8 => s.msaa = 4,
                9 => s.profile = "Legacy",
                10 => s.dim[0] += 10,
                11 => s.live = false,
                _ => s.aircraft = "Other",
            }
            let mut next = sample(&r, 5, 50_000);
            next.scene = f.scene;
            let a = record(&mut history, &r, f);
            assert_eq!(a["boundary"], "scene_change");
            assert_eq!(a["segment"], "3");
            assert_eq!(a["raw_return_gap_ns"], "10000000");
            assert_eq!(a["active_interval_ns"], "");
            let b = record(&mut history, &r, next);
            assert_eq!(b["active_interval_ns"], "10000000");
            assert_eq!(b["delta_interval_ns"], "");
        }
    }

    #[test]
    fn zero_frame_close_only_claims_a_slot_for_an_error() {
        for (reason, timeouts, save) in [
            ("loop_end", 0, false),
            ("loop_end", 1, true),
            ("shutdown_incomplete", 0, true),
            ("shutdown_panic", 0, true),
        ] {
            let dir = scratch("early");
            let (tx, terminal) = mpsc::sync_channel(1);
            tx.send(Exit {
                at: Instant::now(),
                seq: 0,
                reason,
                aircraft: "Arc07",
                events: Events {
                    timeouts,
                    ..Events::default()
                },
                stats: String::new(),
            })
            .unwrap();
            let (frames, rx) = mpsc::channel();
            drop(frames);
            write_frames(
                rx,
                terminal,
                run(),
                || {
                    assert!(save);
                    Ok(dir.clone())
                },
                FILE_LIMIT,
            )
            .unwrap();
            assert_eq!(fs::read_dir(dir).unwrap().count(), usize::from(save));
        }
    }

    #[test]
    fn occlusion_excludes_automated_returns_until_resume() {
        let (tx, rx) = mpsc::sync_channel(1);
        let mut log = Recorder {
            monitor: Monitor::default(),
            tx: Some(tx),
            done: mpsc::channel().1,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        let (r, mut h) = (run(), History::default());
        for n in 1..=7 {
            let f = sample(&r, n, n * 20_000);
            log.events.occlude(n == 4 || n == 5);
            log.frame(f.times, f.scene);
            let row = record(&mut h, &r, rx.try_recv().unwrap());
            if (4..=6).contains(&n) {
                assert_eq!(row["raw_return_gap_ns"], "20000000");
                assert_eq!(row["idle"], "occluded");
                assert!(row["active_interval_ns"].is_empty());
                assert_eq!(row["boundary"], ["occluded", "", "resume"][n as usize - 4]);
            } else if n >= 3 {
                assert_eq!(row["active_interval_ns"], "20000000");
            }
        }
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn only_fixed_macos_aliases_expand_before_child_checks() {
        for path in ["/tmp", "/var/folders"] {
            let dir = PathBuf::from(path);
            assert_eq!(
                physical_root(dir.clone()).unwrap(),
                dir.canonicalize().unwrap()
            );
        }
        assert!(recording_dir(PathBuf::from("/volumes/SkyArc-NoSuchMount-for-tests")).is_err());
    }

    #[test]
    fn terminal_channel_survives_frame_backpressure_or_no_successful_frame() {
        for sent in [0, 4] {
            let dir = scratch("terminal");
            let (tx, rx) = mpsc::sync_channel(1);
            let (tail, terminal) = mpsc::sync_channel(1);
            let mut recorder = Recorder {
                monitor: Monitor::default(),
                tx: Some(tx),
                done: mpsc::channel().1,
                tail: Some(tail),
                seq: 0,
                events: Events::default(),
            };
            let mut r = run();
            r.start -= Duration::from_secs(1);
            for seq in 1..=sent {
                let f = sample(&r, seq, seq * 10_000);
                recorder.frame(f.times, f.scene);
            }
            recorder.events.timeouts = 1;
            recorder.events.recoveries = 2;
            recorder.finish("gpu_stalled", "Arc07", String::new());
            recorder.finish("shutdown_incomplete", "Arc07", String::new());
            write_frames(rx, terminal, r, || Ok(dir.clone()), FILE_LIMIT).unwrap();
            let raw = fs::read_to_string(dir.join(format!("{SLOT_PREFIX}0.csv"))).unwrap();
            assert_eq!(raw.lines().count(), if sent > 0 { 3 } else { 2 });
            let line = raw.lines().last().unwrap();
            let fields = parse(line);
            assert_eq!(fields["skyarc_wgpu_v3"], "recorder_end");
            assert_eq!(fields["frame"], sent.to_string());
            assert_eq!(fields["queue_dropped"], sent.saturating_sub(1).to_string());
            assert_eq!(fields["boundary"], "gpu_stalled");
            assert_eq!(fields["surface_timeouts"], "1");
            assert_eq!(fields["surface_recoveries"], "2");
            assert!(fields["exit_ns"].parse::<u128>().unwrap() >= 1_000_000_000);
            for k in [
                "present_return_ns",
                "raw_return_gap_ns",
                "active_interval_ns",
                "tick",
                "acquire_ns",
            ] {
                assert!(fields[k].is_empty());
            }
            assert!(rank_row(&format!("{line}\n")).is_some());
        }
    }

    #[test]
    fn rollback_orders_current_run_after_retained_older_sessions() {
        let dir = scratch("rollback");
        for i in 0..SLOTS {
            let mut r = run();
            r.order = 1_000 + i as u128;
            let mut row = String::new();
            History::default()
                .row(&r, sample(&r, 1, 10_000), &mut row)
                .unwrap();
            fs::write(
                dir.join(format!("{SLOT_PREFIX}{i}.csv")),
                format!("{HEADER}{row}"),
            )
            .unwrap();
        }
        let r = run();
        assert_eq!(next_order(&dir, 10).unwrap(), 1004);
        let (tx, rx) = mpsc::sync_channel(30);
        for seq in 1..=30 {
            tx.send(sample(&r, seq, seq * 10_000)).unwrap();
        }
        drop(tx);
        write_frames(
            rx,
            mpsc::channel().1,
            r,
            || Ok(dir.clone()),
            HEADER.len() + 405,
        )
        .unwrap();
        let mut retained = Vec::new();
        for i in 0..SLOTS {
            let text = fs::read_to_string(dir.join(format!("{SLOT_PREFIX}{i}.csv"))).unwrap();
            let f = parse(text.lines().nth(1).unwrap());
            assert_eq!(f["run_order"], "1004");
            retained.push(f["frame"].parse::<u64>().unwrap());
        }
        retained.sort();
        assert_eq!(retained, [27, 28, 29, 30]);
    }

    #[cfg(unix)]
    #[test]
    fn parent_links_are_rejected_even_with_missing_children() {
        let dir = scratch("links");
        let target = dir.join("real");
        fs::create_dir(&target).unwrap();
        let alias = dir.join("alias");
        std::os::unix::fs::symlink(&target, &alias).unwrap();
        assert!(recording_dir(alias.join("missing")).is_err());
        assert!(!target.join("missing").exists());
    }

    #[test]
    fn bounded_shutdown_waits_for_writer_independent_of_retained_renderer() {
        let (finish, done) = mpsc::channel();
        let worker = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(5));
            finish.send(()).is_ok()
        });
        let log = Recorder {
            monitor: Monitor::default(),
            tx: None,
            done,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        drop(log);
        assert!(worker.join().unwrap());
        let (_stalled, done) = mpsc::channel();
        let log = Recorder {
            monitor: Monitor::default(),
            tx: None,
            done,
            tail: None,
            seq: 0,
            events: Events::default(),
        };
        let start = Instant::now();
        drop(log);
        assert!(start.elapsed() < Duration::from_secs(2));
    }
}
