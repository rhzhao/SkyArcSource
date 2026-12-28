//! Desktop Dev only. A successful SurfaceTexture::present() return is a CPU
//! observation. wgpu does not tell us when this frame reached the screen.
//! No renderer handles, strings to allocate, disk I/O or waits on the hot path.
use std::{
    env,
    fs::{self, File, OpenOptions},
    io::{self, BufWriter, Read, Seek, Write},
    path::{Path, PathBuf},
    sync::mpsc::{self, Receiver, RecvTimeoutError, SyncSender, TrySendError},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const DIR: &str = "SKYARC_CADENCE_DIR";
const QUEUE: usize = 512;
const SLOTS: usize = 4;
const FILE_LIMIT: usize = 8 * 1024 * 1024;
const NS_MILLIHZ: u128 = 1_000_000_000_000;
const FLUSH: Duration = Duration::from_millis(500);
const HEADER: &str = concat!(
    "skyarc_wgpu_v1,version,build,os,run_unix_ns,pid,frame,segment,boundary,queue_dropped,",
    "reference,reference_millihz,budget_ns,present_return_ns,raw_return_gap_ns,submit_gap_ns,",
    "active_interval_ns,cpu_return_fps,jitter_vs_budget_ns,delta_interval_ns,late_ns,missed_slots_est,",
    "before_request_ns,acquire_ns,input_prime_ns,sim_encode_submit_ns,notify_present_ns,",
    "update_elapsed_ns,tick,tick_delta,blend,paused,live,aircraft,preset,route,profile,camera,",
    "period,weather,visibility,rays_requested,hud,msaa,width,height,prime,",
    "reloaded,idle,surface_timeouts,surface_recoveries,discarded_drawables\n"
);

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

#[derive(Default, Clone, Copy)]
pub struct Events {
    pub reloaded: bool,
    pub idle: &'static str,
    pub timeouts: u64,
    pub recoveries: u64,
    pub discarded: u64,
}

struct Frame {
    seq: u64,
    times: [Instant; 5],
    scene: Scene,
    events: Events,
}

struct Run {
    start: Instant,
    unix_ns: u128,
    version: &'static str,
    build: &'static str,
    monitor_millihz: Option<u32>,
}

pub struct Recorder {
    tx: Option<SyncSender<Frame>>,
    done: Receiver<()>,
    wait_for_tail: bool,
    seq: u64,
    pub events: Events,
}

impl Recorder {
    // Keep the measurement harness unchanged by default. Explicitly providing
    // a scratch directory enables testing this logger there.
    pub fn enabled(automated: bool) -> bool {
        !cfg!(any(
            target_os = "ios",
            target_os = "visionos",
            target_os = "android"
        )) && (!automated || env::var_os(DIR).is_some())
    }

    pub fn start(
        version: &'static str,
        build: &'static str,
        monitor_millihz: Option<u32>,
        automated: bool,
    ) -> Option<Self> {
        if !Self::enabled(automated) {
            return None;
        }
        let run = Run {
            start: Instant::now(),
            unix_ns: SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .ok()?
                .as_nanos(),
            version,
            build,
            monitor_millihz: monitor_millihz.filter(|v| *v > 0),
        };
        let (tx, rx) = mpsc::sync_channel(QUEUE);
        let (finish, done) = mpsc::sync_channel(1);
        std::thread::Builder::new()
            .name("skyarc-wgpu-cadence".into())
            .spawn(move || {
                if let Err(error) = write_frames(rx, run, output_dir, FILE_LIMIT) {
                    let _ = writeln!(io::stderr(), "Dev wgpu cadence disabled: {error}");
                }
                let _ = finish.send(());
            })
            .ok()?;
        Some(Self {
            tx: Some(tx),
            done,
            wait_for_tail: !automated,
            seq: 0,
            events: Events::default(),
        })
    }

    // Let the tail drain concurrently with normal GPU retirement. Even an
    // abandoned renderer can then leave its last samples to the writer.
    pub fn seal(&mut self) {
        drop(self.tx.take());
    }

    pub fn frame(&mut self, times: [Instant; 5], scene: Scene) {
        let Some(tx) = &self.tx else { return };
        self.seq += 1;
        match tx.try_send(Frame {
            seq: self.seq,
            times,
            scene,
            events: self.events,
        }) {
            Ok(()) => self.events = Events::default(),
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
        if self.wait_for_tail && !std::thread::panicking() {
            let _ = self.done.recv_timeout(Duration::from_millis(100));
        }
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
        let [request, acquired, update, submitted, returned] = frame.times;
        let s = frame.scene;
        let e = frame.events;
        let lost = frame.seq - prev.map_or(0, |p| p.seq) - 1;
        let boundary = match prev {
            _ if lost > 0 => "queue_gap",
            None => "start",
            _ if e.reloaded => "restart",
            Some(p) if s.tick < p.scene.tick => "tick_reset",
            Some(p) if returned <= p.times[4] => "clock_repeat",
            Some(p) if s.paused && !p.scene.paused => "pause",
            Some(p) if !s.paused && (p.scene.paused || !e.idle.is_empty()) => "resume",
            _ => "",
        };
        if !boundary.is_empty() {
            self.segment += 1;
        }
        let mhz = run.monitor_millihz.unwrap_or(60_000);
        let reference = if run.monitor_millihz.is_some() {
            "initial_monitor"
        } else {
            "fallback"
        };
        let budget = (NS_MILLIHZ + u128::from(mhz / 2)) / u128::from(mhz);
        row.clear();
        write!(row, "cpu_present_return,{},{},{},{},{},{},{},{boundary},{lost},{reference},{mhz},{budget},{},",
            run.version, run.build, env::consts::OS, run.unix_ns, std::process::id(),
            frame.seq, self.segment, (returned - run.start).as_nanos())?;
        let mut interval = None;
        if let Some(p) = prev {
            let raw = (returned - p.times[4]).as_nanos();
            write!(row, "{raw},{},", (submitted - p.times[3]).as_nanos())?;
            if boundary.is_empty() && !s.paused && raw != 0 {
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
            write!(row, "{}", (request - p.times[4]).as_nanos())?;
        }
        write!(
            row,
            ",{},{},{},{},",
            (acquired - request).as_nanos(),
            (update - acquired).as_nanos(),
            (submitted - update).as_nanos(),
            (returned - submitted).as_nanos()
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
            ",{:.6},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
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
            s.prime,
            e.reloaded,
            e.idle,
            e.timeouts,
            e.recoveries,
            e.discarded
        )?;
        self.previous = Some(frame);
        self.previous_interval = interval;
        Ok(())
    }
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
    let (Ok(dir), Ok(parent)) = (volume.symlink_metadata(), Path::new("/Volumes").metadata())
    else {
        return false;
    };
    dir.is_dir() && dir.dev() != parent.dev()
}

fn output_dir() -> io::Result<PathBuf> {
    let root = match env::var_os(DIR) {
        Some(root) => PathBuf::from(root),
        None => default_root()?,
    };
    recording_dir(root)
}

fn recording_dir(root: PathBuf) -> io::Result<PathBuf> {
    if !root.is_absolute()
        || root
            .components()
            .any(|c| matches!(c, std::path::Component::ParentDir))
    {
        return Err(io::Error::other(
            "cadence root must be an absolute path without '..'",
        ));
    }
    let dir = root.join("Dev-wgpu");
    #[cfg(target_os = "macos")]
    if let Ok(relative) = root.strip_prefix("/Volumes") {
        let mount = Path::new("/Volumes").join(
            relative
                .iter()
                .next()
                .ok_or_else(|| io::Error::other("missing volume"))?,
        );
        if !mounted(&mount) {
            return Err(io::Error::other("cadence volume unavailable"));
        }
        // Do not recreate the mount point, even if it disappears mid-open.
        let mut path = mount.clone();
        for child in dir.strip_prefix(&mount).unwrap().iter() {
            path.push(child);
            match fs::create_dir(&path) {
                Ok(()) => {}
                Err(e)
                    if e.kind() == io::ErrorKind::AlreadyExists
                        && path.symlink_metadata()?.is_dir() => {}
                Err(e) => return Err(e),
            }
        }
        return Ok(dir);
    }
    fs::create_dir_all(&dir)?;
    if !dir.symlink_metadata()?.is_dir() {
        return Err(io::Error::other("invalid cadence directory"));
    }
    Ok(dir)
}

// Reuse only recognized, inactive slots in the recorder's own namespace.
// No directory traversal, removal of logs or replacement of exported copies.
fn open_slot(dir: &Path) -> io::Result<BufWriter<File>> {
    let mut paths = (0..SLOTS)
        .map(|i| {
            let path = dir.join(format!("frames-v1-{i}.csv"));
            let time = path.symlink_metadata().and_then(|m| m.modified()).ok();
            (time, path)
        })
        .collect::<Vec<_>>();
    paths.sort_by_key(|p| p.0);
    for (_, path) in paths {
        let (mut file, created) = match OpenOptions::new()
            .read(true)
            .write(true)
            .create_new(true)
            .open(&path)
        {
            Ok(file) => (file, true),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
                if !path.symlink_metadata().is_ok_and(|m| m.is_file()) {
                    continue;
                }
                let Ok(file) = OpenOptions::new().read(true).write(true).open(&path) else {
                    continue;
                };
                (file, false)
            }
            Err(e) => return Err(e),
        };
        if file.try_lock().is_err() {
            continue;
        }
        #[cfg(unix)]
        if std::os::unix::fs::MetadataExt::nlink(&file.metadata()?) != 1 {
            continue;
        }
        if !created {
            let mut check = [0; HEADER.len()];
            if file.read_exact(&mut check).is_err() || check != HEADER.as_bytes() {
                continue;
            }
            file.rewind()?;
            file.set_len(0)?;
        }
        file.write_all(HEADER.as_bytes())?;
        return Ok(BufWriter::with_capacity(64 * 1024, file));
    }
    Err(io::Error::other("all cadence slots busy or unrecognized"))
}

fn write_frames(
    rx: Receiver<Frame>,
    run: Run,
    output: impl FnOnce() -> io::Result<PathBuf>,
    file_limit: usize,
) -> io::Result<()> {
    let Ok(first) = rx.recv() else { return Ok(()) };
    let dir = output()?;
    let mut writer = open_slot(&dir)?;
    let mut bytes = HEADER.len();
    let mut history = History::default();
    let mut row = String::with_capacity(512);
    let mut last_flush = Instant::now();
    let mut frame = first;
    loop {
        let paused = frame.scene.paused;
        history
            .row(&run, frame, &mut row)
            .map_err(io::Error::other)?;
        if bytes + row.len() > file_limit {
            writer.flush()?;
            writer = open_slot(&dir)?;
            bytes = HEADER.len();
        }
        writer.write_all(row.as_bytes())?;
        bytes += row.len();
        if paused || last_flush.elapsed() >= FLUSH {
            writer.flush()?;
            last_flush = Instant::now();
        }
        frame = match rx.recv_timeout(FLUSH) {
            Ok(next) => next,
            Err(RecvTimeoutError::Disconnected) => return writer.flush(),
            Err(RecvTimeoutError::Timeout) => {
                writer.flush()?;
                // Do not periodically wake a paused or occluded flight.
                let Ok(next) = rx.recv() else { return Ok(()) };
                next
            }
        };
    }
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
            monitor_millihz: Some(60_000),
        }
    }

    fn sample(run: &Run, seq: u64, at_us: u64) -> Frame {
        let times =
            [4000, 3000, 2000, 1000, 0].map(|back| run.start + Duration::from_micros(at_us - back));
        Frame {
            seq,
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
        assert_eq!(a["skyarc_wgpu_v1"], "cpu_present_return");
        assert_eq!(a["boundary"], "start");
        assert_eq!(a["active_interval_ns"], "");
        assert_eq!(a["tick_delta"], "");
        let b = record(&mut h, &r, sample(&r, 2, 35_000));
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
        let mut stalled = sample(&r, 3, 535_000);
        stalled.scene.tick = 4;
        stalled.scene.update_elapsed = Some(Duration::from_millis(500));
        stalled.events.timeouts = 2;
        let c = record(&mut h, &r, stalled);
        assert_eq!(c["active_interval_ns"], "500000000");
        assert_eq!(c["delta_interval_ns"], "475000000");
        assert_eq!(c["missed_slots_est"], "29");
        assert_eq!(c["tick_delta"], "0");
        assert_eq!(c["surface_timeouts"], "2");
        let d = record(&mut h, &r, sample(&r, 4, 545_000));
        assert_eq!(d["jitter_vs_budget_ns"], "-6666667");
        assert_eq!(d["missed_slots_est"], "0");
        assert_eq!(d["late_ns"], "0");
    }

    #[test]
    fn pause_occlusion_restart_and_loop_are_not_flight_hitches() {
        let mut r = run();
        r.monitor_millihz = None;
        let mut h = History::default();
        let first = record(&mut h, &r, sample(&r, 1, 10_000));
        assert_eq!(first["reference"], "fallback");
        for (i, expected) in ["pause", "", "resume", "restart", "tick_reset", "resume"]
            .iter()
            .enumerate()
        {
            let seq = i as u64 + 2;
            let mut f = sample(&r, seq, seq * 1_000_000);
            f.scene.paused = seq == 2 || seq == 3;
            f.events.reloaded = seq == 5;
            if seq == 6 {
                f.scene.tick = 1;
            }
            if seq == 7 {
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
        let next = record(&mut h, &r, sample(&r, 8, 7_010_000));
        assert_eq!(next["cpu_return_fps"], "100.000");
        assert_eq!(next["delta_interval_ns"], "");
    }

    #[test]
    fn bounded_queue_does_not_block_or_turn_missing_samples_into_hitches() {
        let (tx, rx) = mpsc::sync_channel(1);
        let mut recorder = Recorder {
            tx: Some(tx),
            done: mpsc::channel().1,
            wait_for_tail: false,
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
        let root =
            env::temp_dir().join(format!("dev-cadence-{name}-{nonce}-{}", std::process::id()));
        recording_dir(root).unwrap()
    }

    #[test]
    fn slots_are_bounded_parseable_and_preserve_other_files() {
        let dir = scratch("rotate");
        let original = dir.join("frames-v1-0.csv");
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
        write_frames(rx, r, || Ok(dir.clone()), cap).unwrap();
        assert_eq!(fs::read(&original).unwrap(), b"unrelated\n");
        assert_eq!(fs::read_to_string(&saved).unwrap(), HEADER);
        assert_eq!(fs::read_dir(&dir).unwrap().count(), SLOTS + 1);
        let mut frames = Vec::new();
        for i in 1..SLOTS {
            let content = fs::read_to_string(dir.join(format!("frames-v1-{i}.csv"))).unwrap();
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
        let zero = dir.join("frames-v1-1.csv");
        fs::write(&zero, "").unwrap();
        let manual = dir.join("archive.csv");
        fs::write(&manual, format!("{HEADER}saved\n")).unwrap();
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&manual, dir.join("frames-v1-2.csv")).unwrap();
            fs::hard_link(&manual, dir.join("frames-v1-3.csv")).unwrap();
            assert!(open_slot(&dir).is_err());
        }
        assert_eq!(
            fs::read_to_string(&manual).unwrap(),
            format!("{HEADER}saved\n")
        );
        assert_eq!(fs::read_to_string(&zero).unwrap(), "");
        assert!(fs::read_to_string(dir.join("frames-v1-0.csv"))
            .unwrap()
            .ends_with("active\n"));
    }

    #[test]
    fn no_early_writes_no_relative_or_missing_volume_targets() {
        let (tx, rx) = mpsc::sync_channel(1);
        drop(tx);
        write_frames(rx, run(), || panic!("no samples"), FILE_LIMIT).unwrap();
        assert!(recording_dir(PathBuf::from("missing/relative")).is_err());
        assert!(recording_dir(env::temp_dir().join("../escape")).is_err());
        #[cfg(target_os = "macos")]
        assert!(
            recording_dir(PathBuf::from("/Volumes/SkyArc-NoSuchMount-for-tests/logs")).is_err()
        );
    }
}
