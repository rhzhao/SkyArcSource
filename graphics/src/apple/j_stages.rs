//! Sparse render-stage timestamps for the existing live pilot. A sample owns a
//! fresh shared buffer. Only the cadence writer resolves it, after completion.
use metal::{foreign_types::ForeignType, *};
use objc::{msg_send, runtime::Object, sel, sel_impl};
use std::{
    cell::RefCell,
    fs::{File, OpenOptions},
    io::{self, Write},
    marker::PhantomData,
    path::PathBuf,
    rc::Rc,
    sync::{atomic::{AtomicBool, Ordering}, Arc, OnceLock},
};

const SLOTS: u64 = 48;
const HEADER: &str = concat!(
    "session_ns,segment,attempt,submission,pass,stage,complete,valid,",
    "cpu0_ns,gpu0,cpu1_ns,gpu1,vs,ve,fs,fe,v_ms,f_ms,v_start_ms,f_start_ms\n"
);

pub(super) struct Run {
    label: String,
    dense: bool,
    disabled: AtomicBool,
    file: OnceLock<File>,
}

pub(super) fn sim_bucket(sim: f64) -> u64 {
    // The same full precision interpolated time is emitted as sim_s.
    let hz = if cfg!(skyarc_dusk_stages) { 4. } else { 5. };
    if sim.is_finite() && sim >= 1. { (sim * hz) as u64 } else { 0 }
}

fn sim_due(submits: u64, marker: u8, sim: f64, prior: u64) -> bool {
    // A05 retains Nora's zero marker for the existing daytime canopy receipts.
    let eligible = if cfg!(skyarc_dusk_stages) { marker == 0 } else { matches!(marker, 1..=4) };
    submits != 0 && eligible && sim_bucket(sim) > prior
}

impl Run {
    #[cfg(skyarc_dusk_stages)]
    pub(super) fn dusk(label: &str) -> Option<Arc<Self>> {
        if std::env::var("SKYARC_DUSK_STAGES").as_deref() != Ok("1") { return None; }
        eprintln!("SkyArc dusk-stages diagnostic only run={label} sim_ms=250");
        Some(Arc::new(Self {
            label: label.to_owned(), dense: true, disabled: AtomicBool::new(false), file: OnceLock::new(),
        }))
    }

    #[cfg(feature = "jitter-lab")]
    pub(super) fn new(args: &[String], label: Option<&str>) -> Option<Arc<Self>> {
        let count = |key: &str| args.iter().filter(|a| a.as_str() == key).count();
        if count("--j-stages") == 0 { return None; }
        if count("--townleaf305") != 0 { return None; }
        // Recorder already requires a validated live label and enabled tracing.
        if count("--j-stages") != 1 || count("--j-live") != 1 || count("--j-stages-sim") > 1
            || count("--duo") != 0 || !cfg!(skyarc_t2) || label.is_none() {
            eprintln!("SkyArc j-stages SKIP requires one --j-stages and a T2 --j-live run");
            return None;
        }
        let label = label?.to_owned();
        let dense = count("--j-stages-sim") == 1;
        let schedule = if dense { "sim_ms=200 start_ms=1000" } else { "every=37" };
        eprintln!("SkyArc j-stages diagnostic only run={label} {schedule}");
        Some(Arc::new(Self { label, dense, disabled: AtomicBool::new(false), file: OnceLock::new() }))
    }

    #[cfg(feature = "jitter-lab")]
    pub(super) fn select(self: &Arc<Self>, submits: u64, marker: u8) -> Option<Arc<Probe>> {
        // Legacy mode includes the first submitted frame. The offline audit excludes it.
        (!self.dense && matches!(marker, 1..=4) && submits % 37 == 0 && !self.disabled.load(Ordering::Relaxed))
            .then(|| Arc::new(Probe { run: self.clone(), sample: OnceLock::new() }))
    }

    pub(super) fn select_sim(self: &Arc<Self>, submits: u64, marker: u8, sim: f64, prior: u64) -> Option<Arc<Probe>> {
        (self.dense && sim_due(submits, marker, sim, prior) && !self.disabled.load(Ordering::Relaxed))
            .then(|| Arc::new(Probe { run: self.clone(), sample: OnceLock::new() }))
    }

    fn stop(&self, reason: &str) {
        if !self.disabled.swap(true, Ordering::Relaxed) {
            eprintln!("SkyArc j-stages unavailable run={} {reason}; keeping cadence", self.label);
        }
    }

    // Single writer, after the matching cadence.csv row has been flushed.
    fn append(&self, home: fn() -> io::Result<PathBuf>, rows: &str) -> io::Result<()> {
        if self.file.get().is_none() {
            let dir = home()?.join("Documents/SkyTrials").join(&self.label);
            if !dir.symlink_metadata()?.is_dir() { return Err(io::Error::other("run directory")); }
            let mut out = OpenOptions::new().create_new(true).write(true).open(dir.join("stages.csv"))?;
            out.write_all(HEADER.as_bytes())?;
            self.file.set(out).map_err(|_| io::Error::other("duplicate stage writer"))?;
        }
        let mut out = self.file.get().ok_or_else(|| io::Error::other("stage writer"))?;
        out.write_all(rows.as_bytes())
    }
}

pub(super) struct Probe {
    run: Arc<Run>,
    sample: OnceLock<Sample>,
}

struct Sample {
    device: Device,
    counters: CounterSampleBuffer,
    start: [u64; 2],
    names: Vec<String>,
    failed: bool,
}

fn clocks(d: &DeviceRef) -> [u64; 2] {
    let (mut cpu, mut gpu) = (0, 0);
    d.sample_timestamps(&mut cpu, &mut gpu);
    [cpu, gpu]
}

impl Sample {
    fn new(d: &DeviceRef) -> Result<Self, &'static str> {
        if !d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary) {
            return Err("no stage-boundary counter support");
        }
        let sets = d.counter_sets();
        let set = sets.iter().find(|c| c.name().eq_ignore_ascii_case("timestamp"))
            .ok_or("no timestamp counter")?;
        let desc = CounterSampleBufferDescriptor::new();
        desc.set_counter_set(set);
        desc.set_sample_count(SLOTS);
        desc.set_storage_mode(MTLStorageMode::Shared);
        // metal 0.31 asserts on a nil return with no NSError. Accept neither.
        let counters = unsafe {
            let mut error: *mut Object = std::ptr::null_mut();
            let ptr: *mut MTLCounterSampleBuffer =
                msg_send![d, newCounterSampleBufferWithDescriptor: &*desc error: &mut error];
            if ptr.is_null() { return Err("counter allocation denied"); }
            CounterSampleBuffer::from_ptr(ptr)
        };
        if counters.sample_count() != SLOTS { return Err("counter capacity"); }
        let start = clocks(d);
        if !valid_pair(start) { return Err("initial clock"); }
        Ok(Self { device: d.to_owned(), counters, start, names: Vec::new(), failed: false })
    }

    fn read(&self, key: [u64; 4], planar: bool) -> Result<String, &'static str> {
        let end = clocks(&self.device);
        if self.failed || !coverage(&self.names, planar) { return Err("incomplete attachments"); }
        let count = self.names.len() * 4;
        let mut stamps = vec![0u64; count];
        let size = (count * std::mem::size_of::<u64>()) as u64;
        // metal 0.31's resolve_counter_range assumes NSData is long enough.
        // The SDK explicitly permits nil. Never call getBytes: on short data.
        unsafe {
            let range = NSRange::new(0, count as u64);
            let data: *mut Object = msg_send![&*self.counters, resolveCounterRange: range];
            if data.is_null() { return Err("nil resolve"); }
            let bytes: u64 = msg_send![data, length];
            if bytes != size { return Err("wrong resolve length"); }
            let _: () = msg_send![data, getBytes: stamps.as_mut_ptr() length: size];
        }
        rows(key, &self.names, self.start, end, &stamps)
    }
}

fn coverage(names: &[String], planar: bool) -> bool {
    let once = |s: &str| names.iter().filter(|n| n.as_str() == s).count() == 1;
    ["Cloud volume", "Survey and flight", "T2 prep", "Composite"].into_iter().all(once)
        && names.iter().filter(|n| n.as_str() == "Planar reflection").count() == usize::from(planar)
        && names.last().is_some_and(|n| n == "Composite")
}

fn valid_pair(t: [u64; 2]) -> bool {
    t.iter().all(|&v| v != 0 && v != u64::MAX)
}

fn rows([session, segment, attempt, submit]: [u64; 4], names: &[String],
        start: [u64; 2], end: [u64; 2], stamps: &[u64]) -> Result<String, &'static str> {
    use std::fmt::Write;
    if names.is_empty() || stamps.len() != 4 * names.len() { return Err("empty or short sample"); }
    let [c0, g0] = start;
    let [c1, g1] = end;
    if !valid_pair(start) || !valid_pair(end) || c1 <= c0 || g1 <= g0 {
        return Err("clock calibration");
    }
    let ms = (c1 - c0) as f64 / (g1 - g0) as f64 / 1e6;
    // Passes may overlap. Check each interval independently. Never sum them.
    let valid = |t: &[u64]| t.iter().all(|&v| v >= g0 && v <= g1)
        && t[1] > t[0] && t[3] > t[2];
    let complete = stamps.chunks_exact(4).all(valid) as u8;
    let base = stamps.chunks_exact(4).filter(|t| valid(t)).flatten().min().copied()
        .ok_or("no valid stage timestamps")?;
    let mut out = String::new();
    for (i, (name, t)) in names.iter().zip(stamps.chunks_exact(4)).enumerate() {
        let ok = valid(t);
        let values = if ok {
            [t[1]-t[0], t[3]-t[2], t[0]-base, t[2]-base].map(|x| x as f64 * ms)
        } else { [f64::NAN; 4] };
        let [v, f, vs, fs] = values;
        writeln!(out, "{session},{segment},{attempt},{submit},{i},{name},{complete},{},{c0},{g0},{c1},{g1},{},{},{},{},{v:.8},{f:.8},{vs:.8},{fs:.8}",
            ok as u8, t[0], t[1], t[2], t[3]).map_err(|_| "row format")?;
    }
    Ok(out)
}

thread_local! {
    static ACTIVE: RefCell<Option<(usize, Sample)>> = const { RefCell::new(None) };
}

// The guard is confined to the encoding thread. It clears the slot even on
// failed acquisition. No frame-local pointer or drawable reaches the writer.
pub(super) struct Guard(Arc<Probe>, PhantomData<Rc<()>>);
impl Drop for Guard {
    fn drop(&mut self) {
        if let Some((_, s)) = ACTIVE.take() {
            let _ = self.0.sample.set(s);
        }
    }
}

impl Probe {
    pub(super) fn begin(self: &Arc<Self>, d: &DeviceRef, cmd: &CommandBufferRef) -> Option<Guard> {
        if self.run.disabled.load(Ordering::Relaxed) { return None; }
        let sample = match Sample::new(d) {
            Ok(s) => s,
            Err(e) => { self.run.stop(e); return None; }
        };
        if ACTIVE.with_borrow(|s| s.is_some()) {
            self.run.stop("nested capture");
            return None;
        }
        ACTIVE.set(Some((cmd as *const _ as usize, sample)));
        Some(Guard(self.clone(), PhantomData))
    }

    pub(super) fn record(&self, home: fn() -> io::Result<PathBuf>, key: [u64; 4], status: u64,
                          target: bool, planar: bool) {
        if self.run.disabled.load(Ordering::Relaxed) { return; }
        if status != MTLCommandBufferStatus::Completed as u64 || !target {
            eprintln!("SkyArc j-stages SKIP key={key:?} status={status} eligible={target}");
            return;
        }
        let Some(s) = self.sample.get() else { self.run.stop("missing capture"); return; };
        match objc::rc::autoreleasepool(|| s.read(key, planar)) {
            Err(e) => self.run.stop(e),
            Ok(rows) => {
                if let Err(e) = self.run.append(home, &rows) { self.run.stop(&e.to_string()); }
            }
        }
    }
}

pub(super) fn attach(cmd: &CommandBufferRef, pass: &RenderPassDescriptorRef, name: &str) {
    ACTIVE.with_borrow_mut(|active| {
        let Some((owner, s)) = active else { return; };
        if *owner != cmd as *const _ as usize || s.failed { return; }
        let n = (s.names.len() * 4) as u64;
        if n + 4 > SLOTS || name.contains([',', '\n', '\r']) { s.failed = true; return; }
        unsafe {
            let slots: *mut Object = msg_send![pass, sampleBufferAttachments];
            if slots.is_null() { s.failed = true; return; }
            let a: *mut Object = msg_send![slots, objectAtIndexedSubscript: 0u64];
            if a.is_null() { s.failed = true; return; }
            let _: () = msg_send![a, setSampleBuffer: &*s.counters];
            let _: () = msg_send![a, setStartOfVertexSampleIndex: n];
            let _: () = msg_send![a, setEndOfVertexSampleIndex: (n + 1)];
            let _: () = msg_send![a, setStartOfFragmentSampleIndex: (n + 2)];
            let _: () = msg_send![a, setEndOfFragmentSampleIndex: (n + 3)];
        }
        s.names.push(name.to_owned());
    });
}
