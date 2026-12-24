//! QX03 · ray-queue single-factor ladder over the G02 capture (Mac, metal 0.31).
//!
//! Drop-in replacement for K/Q03/probe.rs (same file role: graphics/src/apple/rqueue.rs).
//! Interface (K/G02/Interface.md), unchanged:
//!   Probe::new(device, [w, h], out_dir, msl, mode) -> Probe
//!   Probe::encode(&self, cmd, [oa, rb, refHit], city_blas)   same command buffer, after primary
//!   Probe::report(&mut self, frame)                          after wait_until_completed
//! `msl` = parent prelude + K/QX03/probe.metal (its first part is K/Q03/probe.metal
//! byte for byte, so every Q03 mode compiles the same q03_* functions).
//!
//! Additive only. Reads the three same-frame capture textures and the city
//! primitive acceleration structure (native hardware BLAS) of that frame, writes
//! private/shared probe buffers and CSV text in `out`. Never touches drawables,
//! primary passes, caches or images, never reads a previous frame: every encode
//! rewrites the queue and counts it reads, overflow stamps are unique per encode,
//! the verification arm and the sentinel frames clear the output first.
//!
//! Variants (one per Probe unless the item is `all` / `selftest` / `ladder`):
//!   A     q03_direct: one thread per pixel, 8x8 groups, writes its pixel        (Q03, unchanged)
//!   A16   qx_a16: one T-thread group per 16x16 batch, row-major loop, idle lanes (new)
//!   Ac    qx_ac: A16 + threadgroup-memory compaction in original order           (new)
//!   A'    q03_enqueue(key 0) + q03_drain: device queue, original order           (Q03, unchanged)
//!   B     same queue, stable partition by use class inside each batch           (Q03, unchanged)
//!   C     B plus octahedral 4x4 direction cell (144 keys)                       (Q03, unchanged)
//!   empty one timed compute encoder with no dispatch                            (Q03, unchanged)
//!   null  one timed compute encoder with a one-thread dispatch (valid stamps)  (new)
//! Ladder (O03 F1), adjacent differences only: A16-A (shape + loop), Ac-A16
//! (compaction), A'-Ac (device round trip + 2 passes), B-A' (use grouping),
//! C-B (direction grouping).
//!
//! Mode grammar: `<item>[<sep>opt]*`, sep = `,` or `_` (`_` keeps G02_MODE a \w+ tag).
//! Extra options may come from env `Q03_OPTS` (same grammar, appended; nora.py
//! records Q03_* variables in run.json).
//!   item: A | A16 | Ac | A' | A′ | Ap | B | C | empty | null | all | selftest | ladder
//!   opt:  verify
//!         cap=N | capN       (0..=256 queue slots per batch, default 256)
//!         tg=N | tgN         (drain / A16 / Ac threads: 32, 64, 128 or 256, default 64)
//!         split=0|1 | split0|split1  (1 default: enqueue and drain in separate timed encoders)
//!         tol=F              (verification distance tolerance in metres, default 0 = bit exact)
//!         inject=dup|lost|oob | dup|lost|oob   (verification arm, queued: detector self-test)
//!         sent=N | sentN     (performance arm: every N-th encode, starting with the first,
//!                             fill out with 0xEE before the timed encoders and check it after
//!                             them with qx_compare; queued variants also get qx_audit)
//!         census             (performance arm: untimed qx_compare census on every encode)
//!         spoil | neg=spoil  (negative control for sent: corrupt out before qx_compare)
//!         swap | neg=swap    (negative control for the audit: swap queue slots before qx_audit)
//!   `all` = A, A', B, C with verify (Q03). `selftest` = all with cap=3 (Q03).
//!   `ladder` = A, A16, Ac, A', B, C with verify; queued arms also audited every encode.
//!
//! Performance arm: no atomics, no logs, no clears; only stage-boundary GPU
//! timestamps per timed compute encoder. Sentinel / census / audit / negative
//! control passes are separate untimed encoders after the timed ones and never
//! appear in q03_timing.csv; the sentinel fill is a blit before them.
//! Verification arm: as Q03 (atomics, full-frame comparison), plus qx_audit.
//! Runs with spoil/swap are labelled arm=negctl everywhere.
//!
//! Files (created with create_new, never overwritten):
//!   q03_config.txt  one block at new()                                  (Q03 layout + qx03 lines)
//!   q03_timing.csv  one row per timed encoder per report + totals        (Q03 layout)
//!   q03_verify.csv  verification arm only                                (Q03 layout)
//!   q03_error.txt   only when the probe disabled itself
//!   qx03_check.csv  sentinel / census rows (sent or census)
//!   qx03_audit.csv  order audit rows (queued variant with verify or sent)

use foreign_types::ForeignType;
use metal::{
    AccelerationStructureRef, Buffer, CommandBufferRef, CompileOptions, ComputeCommandEncoderRef,
    ComputePassDescriptor, ComputePipelineState, CounterSampleBuffer,
    CounterSampleBufferDescriptor, Device, DeviceRef, FunctionConstantValues,
    MTLCounterSamplingPoint, MTLDataType, MTLDispatchType, MTLPixelFormat, MTLResourceOptions,
    MTLSize, MTLStorageMode, NSRange, TextureRef,
};
use objc::{msg_send, sel, sel_impl};
use std::{
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering},
        Mutex,
    },
    time::Instant,
};

const SIDE: u32 = 16;
const BATCH: u32 = 256;
const SIMDS: u64 = 8;
const USES: usize = 9;
const STATS: usize = 64;
const SLOTS: usize = 8;
const SAMPLES: u64 = 64;
const COUNTER_ERROR: u64 = u64::MAX;

// Stats slot indices, must match probe.metal.
const S_VALID: usize = 0;
const S_LOST: usize = 1;
const S_DUP: usize = 2;
const S_SPURIOUS: usize = 3;
const S_OOB: usize = 4;
const S_DIST_BITS: usize = 5;
const S_DIST_TOL: usize = 6;
const S_MAX_DIFF: usize = 7;
const S_HITMISS: usize = 8;
const S_ID_TIE: usize = 9;
const S_ID_OTHER: usize = 10;
const S_NARROW: usize = 11;
const S_NARROW_ID: usize = 12;
const S_QUEUED: usize = 13;
const S_OVERFLOW: usize = 14;
const S_OVF_BATCH: usize = 15;
const S_MAX_BATCH: usize = 16;
const S_SIG0: usize = 17;
const S_SIG1: usize = 18;
const S_REF_HITS: usize = 19;
const S_USE_VALID: usize = 20;
const S_USE_BAD: usize = 29;
const S_WRITTEN: usize = 38;

// qx_compare per-batch slot, must match probe.metal QC_*.
const QC_VALID: usize = 0;
const QC_LOST: usize = 1;
const QC_DBITS: usize = 2;
const QC_ID: usize = 3;
const QC_HITMISS: usize = 4;
const QC_SPUR: usize = 5;
const QC_WATER: usize = 6;
const QC_USE: usize = 7;
const QC_SLOT: usize = 16;

// qx_audit per-batch slot, must match probe.metal QA_*.
const QA_VALID: usize = 0;
const QA_COUNT: usize = 1;
const QA_BADSLOT: usize = 2;
const QA_BADOVF: usize = 3;
const QA_REPREV: usize = 4;
const QA_REORIG: usize = 5;
const QA_SIG: usize = 6;
const QA_SLOT: usize = 8;

/// probe.metal QX_FLAG_SENTINEL (Params.pad[0]).
const FLAG_SENTINEL: u32 = 1;

const USE_NAMES: [&str; USES] = [
    "facade", "kovik", "lake", "river", "tower", "windows", "glazing", "sea", "other",
];

/// Matches `struct Q03Params` in probe.metal (12 x 4 bytes).
/// pad[0] = QX flags (qx_compare), pad[1] = audit keymode (qx_audit).
#[repr(C)]
#[derive(Clone, Copy)]
struct Params {
    width: u32,
    height: u32,
    batches_x: u32,
    batches_y: u32,
    cap: u32,
    stamp: u32,
    queued: u32,
    keys: u32,
    tol: f32,
    pad: [u32; 3],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Variant {
    Direct,
    A16,
    Ac,
    /// 0 = A', 1 = B, 2 = C
    Queue(u32),
    Empty,
    Null,
}

impl Variant {
    fn name(self) -> &'static str {
        match self {
            Variant::Direct => "A",
            Variant::A16 => "A16",
            Variant::Ac => "Ac",
            Variant::Queue(0) => "A'",
            Variant::Queue(1) => "B",
            Variant::Queue(_) => "C",
            Variant::Empty => "empty",
            Variant::Null => "null",
        }
    }
    fn keys(self) -> u32 {
        match self {
            Variant::Queue(0) => 1,
            Variant::Queue(1) => USES as u32,
            Variant::Queue(_) => USES as u32 * 16,
            _ => 0,
        }
    }
    fn queued(self) -> bool {
        matches!(self, Variant::Queue(_))
    }
    /// Writes ray results into `out`.
    fn output(self) -> bool {
        !matches!(self, Variant::Empty | Variant::Null)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Neg {
    None,
    Spoil,
    Swap,
}

impl Neg {
    fn name(self) -> &'static str {
        match self {
            Neg::None => "none",
            Neg::Spoil => "spoil",
            Neg::Swap => "swap",
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
struct Mode {
    variants: Vec<Variant>,
    verify: bool,
    cap: u32,
    tg: u32,
    split: bool,
    tol: f32,
    inject: u32,
    sent: u32,
    census: bool,
    neg: Neg,
}

impl Mode {
    fn arm(&self) -> &'static str {
        if self.neg != Neg::None {
            "negctl"
        } else if self.verify {
            "verify"
        } else {
            "performance"
        }
    }
    fn queued(&self) -> bool {
        self.variants.iter().any(|v| v.queued())
    }
}

/// `key=value`, or the path-safe `keyN` for the numeric keys, or a bare word.
fn split_opt(opt: &str) -> (&str, &str) {
    if let Some(kv) = opt.split_once('=') {
        return kv;
    }
    if let Some(i) = opt.find(|c: char| c.is_ascii_digit()) {
        let k = &opt[..i];
        if matches!(k, "cap" | "tg" | "split" | "sent") {
            return (k, &opt[i..]);
        }
    }
    (opt, "")
}

fn parse_inject(v: &str) -> Result<u32, String> {
    match v {
        "dup" => Ok(1),
        "lost" => Ok(2),
        "oob" => Ok(3),
        _ => Err(format!("Q03: bad inject {v:?}")),
    }
}

fn parse_mode(text: &str) -> Result<Mode, String> {
    let mut parts = text
        .split(|c: char| c == ',' || c == '_')
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let item = parts.next().unwrap_or("");
    let mut m = Mode {
        variants: Vec::new(),
        verify: false,
        cap: BATCH,
        tg: 64,
        split: true,
        tol: 0.0,
        inject: 0,
        sent: 0,
        census: false,
        neg: Neg::None,
    };
    let all = [Variant::Direct, Variant::Queue(0), Variant::Queue(1), Variant::Queue(2)];
    let ladder = [
        Variant::Direct,
        Variant::A16,
        Variant::Ac,
        Variant::Queue(0),
        Variant::Queue(1),
        Variant::Queue(2),
    ];
    match item {
        "A" => m.variants.push(Variant::Direct),
        "A16" => m.variants.push(Variant::A16),
        "Ac" => m.variants.push(Variant::Ac),
        "A'" | "A′" | "Ap" => m.variants.push(Variant::Queue(0)),
        "B" => m.variants.push(Variant::Queue(1)),
        "C" => m.variants.push(Variant::Queue(2)),
        "empty" => m.variants.push(Variant::Empty),
        "null" => m.variants.push(Variant::Null),
        "all" => {
            m.variants.extend(all);
            m.verify = true;
        }
        "selftest" => {
            m.variants.extend(all);
            m.verify = true;
            m.cap = 3;
        }
        "ladder" => {
            m.variants.extend(ladder);
            m.verify = true;
        }
        other => return Err(format!("Q03: unknown mode item {other:?}")),
    }
    for opt in parts {
        let (k, v) = split_opt(opt);
        match k {
            "verify" if v.is_empty() => m.verify = true,
            "cap" => {
                m.cap = v.parse().map_err(|_| format!("Q03: bad cap {v:?}"))?;
                if m.cap > BATCH {
                    return Err(format!("Q03: cap {} > {BATCH}", m.cap));
                }
            }
            "tg" => {
                m.tg = v.parse().map_err(|_| format!("Q03: bad tg {v:?}"))?;
                if ![32, 64, 128, 256].contains(&m.tg) {
                    return Err(format!("Q03: tg {} not in 32/64/128/256", m.tg));
                }
            }
            "split" => {
                m.split = match v {
                    "0" => false,
                    "1" => true,
                    _ => return Err(format!("Q03: bad split {v:?}")),
                }
            }
            "tol" => {
                m.tol = v.parse().map_err(|_| format!("Q03: bad tol {v:?}"))?;
                if !(m.tol >= 0.0) || !m.tol.is_finite() {
                    return Err(format!("Q03: bad tol {v:?}"));
                }
            }
            "inject" => m.inject = parse_inject(v)?,
            "dup" | "lost" | "oob" if v.is_empty() => m.inject = parse_inject(k)?,
            "sent" => {
                m.sent = v.parse().map_err(|_| format!("QX03: bad sent {v:?}"))?;
                if m.sent == 0 {
                    return Err("QX03: sent must be >= 1".into());
                }
            }
            "census" if v.is_empty() => m.census = true,
            "spoil" if v.is_empty() => m.neg = Neg::Spoil,
            "swap" if v.is_empty() => m.neg = Neg::Swap,
            "neg" => {
                m.neg = match v {
                    "spoil" => Neg::Spoil,
                    "swap" => Neg::Swap,
                    _ => return Err(format!("QX03: bad neg {v:?}")),
                }
            }
            _ => return Err(format!("Q03: unknown option {opt:?}")),
        }
    }
    // Q03 rules, unchanged.
    if m.inject != 0 && !m.verify {
        return Err("Q03: inject needs the verification arm (verify)".into());
    }
    if m.inject != 0 && !m.queued() {
        return Err("Q03: inject applies to queued variants only".into());
    }
    if m.verify && m.variants.contains(&Variant::Empty) {
        return Err("Q03: empty has nothing to verify".into());
    }
    // QX03 rules.
    if m.verify && m.variants.contains(&Variant::Null) {
        return Err("QX03: null has nothing to verify".into());
    }
    if m.verify && (m.sent > 0 || m.census) {
        return Err("QX03: sent/census belong to the performance arm; verify checks every encode".into());
    }
    if m.sent > 0 && !m.variants.iter().all(|v| v.output()) {
        return Err("QX03: sent needs a variant with output (not empty/null)".into());
    }
    match m.neg {
        Neg::None => {}
        _ if m.inject != 0 => return Err("QX03: one negative control at a time (inject or neg)".into()),
        Neg::Spoil if m.sent == 0 => return Err("QX03: spoil needs sent=N".into()),
        Neg::Swap if !m.queued() => return Err("QX03: swap needs a queued variant (A', B, C)".into()),
        Neg::Swap if !m.verify && m.sent == 0 => return Err("QX03: swap needs verify or sent=N".into()),
        _ => {}
    }
    Ok(m)
}

fn alloc(d: &DeviceRef, len: u64, opts: MTLResourceOptions, what: &str) -> Result<Buffer, String> {
    let len = len.max(16);
    let raw: *mut objc::runtime::Object =
        unsafe { msg_send![d, newBufferWithLength: len options: opts.bits()] };
    if raw.is_null() {
        Err(format!("Q03: {what} allocation of {len} bytes failed"))
    } else {
        Ok(unsafe { Buffer::from_ptr(raw.cast()) })
    }
}

fn create(dir: &Path, name: &str) -> Result<BufWriter<File>, String> {
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))
        .map(BufWriter::new)
        .map_err(|e| format!("Q03: {}: {e}", dir.join(name).display()))
}

fn fnv(text: &str) -> u64 {
    text.bytes()
        .fold(0xcbf2_9ce4_8422_2325, |h, b| (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3))
}

fn fit(p: &ComputePipelineState, name: &str, threads: u32, simd32: bool) -> Result<(), String> {
    if simd32 && p.thread_execution_width() != 32 {
        return Err(format!("QX03: {name} needs SIMD width 32, got {}", p.thread_execution_width()));
    }
    if p.max_total_threads_per_threadgroup() < u64::from(threads) {
        return Err(format!("QX03: {name} needs {threads} threads, max {}", p.max_total_threads_per_threadgroup()));
    }
    Ok(())
}

/// Untimed side encoder: no sample attachment, never labelled for timing.
fn side_encoder<'a>(cmd: &'a CommandBufferRef, label: &str) -> &'a ComputeCommandEncoderRef {
    let e = cmd.compute_command_encoder_with_dispatch_type(MTLDispatchType::Serial);
    e.set_label(label);
    e
}

struct Label {
    slot: usize,
    variant: &'static str,
    phase: &'static str,
    /// Index of the start sample, None when not timed.
    sample: Option<u64>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum SideKind {
    Census,
    Sentinel,
    Audit,
}

struct Side {
    slot: usize,
    variant: Variant,
    kind: SideKind,
}

struct Pipes {
    direct: Option<ComputePipelineState>,
    a16: Option<ComputePipelineState>,
    ac: Option<ComputePipelineState>,
    null: Option<ComputePipelineState>,
    enqueue: [Option<ComputePipelineState>; 3],
    drain: Option<ComputePipelineState>,
    check: Option<ComputePipelineState>,
    compare: Option<ComputePipelineState>,
    audit: Option<ComputePipelineState>,
    spoil: Option<ComputePipelineState>,
    swap: Option<ComputePipelineState>,
}

struct Inner {
    device: Device,
    mode: Mode,
    mode_text: String,
    size: [u32; 2],
    bx: u32,
    by: u32,
    batches: usize,
    pipes: Pipes,
    out: Buffer,
    visits: Option<Buffer>,
    queue: Option<Buffer>,
    counts: Buffer,
    stamps: Option<Buffer>,
    stats: Buffer,
    cmp: Option<Buffer>,
    aud: Option<Buffer>,
    samples: Option<CounterSampleBuffer>,
    timing: BufWriter<File>,
    verify: Option<BufWriter<File>>,
    check_csv: Option<BufWriter<File>>,
    audit_csv: Option<BufWriter<File>>,
    calib: (Instant, u64),
    stamp: AtomicU32,
    clear_stamps: AtomicBool,
    encodes: AtomicU64,
    reported: u64,
    labels: Mutex<Vec<Label>>,
    side: Mutex<Vec<Side>>,
    skipped: Mutex<Option<String>>,
}

/// One probe per mode. `encode` takes `&self`; interior state is atomic or
/// behind a mutex so the probe stays Send + Sync.
pub(super) struct Probe {
    inner: Option<Inner>,
    out: PathBuf,
}

impl Probe {
    pub(super) fn new(
        d: &DeviceRef,
        size: [u32; 2],
        out: &std::path::Path,
        msl: &str,
        mode: &str,
    ) -> Self {
        let inner = objc::rc::autoreleasepool(|| Inner::new(d, size, out, msl, mode));
        match inner {
            Ok(inner) => {
                eprintln!("Q03 probe on: {} {}x{} -> {}", inner.mode_text, size[0], size[1], out.display());
                Probe { inner: Some(inner), out: out.to_path_buf() }
            }
            Err(e) => {
                eprintln!("Q03 probe off: {e}");
                if let Ok(mut f) = create(out, "q03_error.txt") {
                    let _ = writeln!(f, "mode={mode}\nsize={}x{}\nerror={e}", size[0], size[1]);
                    let _ = f.flush();
                }
                Probe { inner: None, out: out.to_path_buf() }
            }
        }
    }

    /// Encodes after the primary render encoder of the same command buffer.
    /// `tex` = [oa RGBA32Uint, rb RGBA32Uint, refHit RG32Uint], all W x H.
    pub(super) fn encode(&self, cmd: &CommandBufferRef, tex: [&TextureRef; 3], city: &AccelerationStructureRef) {
        if let Some(inner) = &self.inner {
            inner.encode(cmd, tex, city);
        }
    }

    /// Call once per selected frame, after `wait_until_completed` on the
    /// command buffer that carried the last `encode`.
    pub(super) fn report(&mut self, frame: i32) {
        let Some(inner) = &mut self.inner else {
            return;
        };
        if let Err(e) = inner.report(frame) {
            eprintln!("Q03 report failed, probe off: {e}");
            if let Ok(mut f) = create(&self.out, "q03_error.txt") {
                let _ = writeln!(f, "frame={frame}\nerror={e}");
            }
            self.inner = None;
        }
    }

    #[cfg(test)]
    fn stats(&self) -> Vec<(&'static str, [u32; STATS])> {
        let inner = self.inner.as_ref().expect("probe disabled");
        inner
            .mode
            .variants
            .iter()
            .enumerate()
            .map(|(slot, v)| (v.name(), inner.slot(slot)))
            .collect()
    }
}

impl Inner {
    fn new(d: &DeviceRef, size: [u32; 2], out: &Path, msl: &str, text: &str) -> Result<Self, String> {
        let env_opts = std::env::var("Q03_OPTS").unwrap_or_default();
        let env_opts = env_opts.trim();
        let full = if env_opts.is_empty() { text.to_string() } else { format!("{text},{env_opts}") };
        let mode = parse_mode(&full)?;
        let [w, h] = size;
        if w == 0 || h == 0 {
            return Err(format!("Q03: empty size {w}x{h}"));
        }
        if !out.is_dir() {
            return Err(format!("Q03: {} is not a directory", out.display()));
        }
        let (bx, by) = (w.div_ceil(SIDE), h.div_ceil(SIDE));
        let batches = u64::from(bx) * u64::from(by);
        let pixels = u64::from(w) * u64::from(h);
        let queued = mode.queued();
        let nvar = mode.variants.len() as u64;
        let need_compare = !mode.verify && (mode.sent > 0 || mode.census);
        let need_audit = queued && (mode.verify || mode.sent > 0);

        let lib = d.new_library_with_source(msl, &CompileOptions::new())?;
        let pso = |name: &str, keymode: u32, verify: bool, inject: u32| -> Result<ComputePipelineState, String> {
            let fcv = FunctionConstantValues::new();
            fcv.set_constant_value_at_index((&keymode as *const u32).cast(), MTLDataType::UInt, 0);
            fcv.set_constant_value_at_index((&verify as *const bool).cast(), MTLDataType::Bool, 1);
            fcv.set_constant_value_at_index((&inject as *const u32).cast(), MTLDataType::UInt, 2);
            let f = lib.get_function(name, Some(fcv)).map_err(|e| format!("Q03: {name}: {e}"))?;
            d.new_compute_pipeline_state_with_function(&f).map_err(|e| format!("Q03: {name} PSO: {e}"))
        };
        let v = mode.verify;
        let mut pipes = Pipes {
            direct: None,
            a16: None,
            ac: None,
            null: None,
            enqueue: [None, None, None],
            drain: None,
            check: None,
            compare: None,
            audit: None,
            spoil: None,
            swap: None,
        };
        for var in &mode.variants {
            match *var {
                Variant::Direct => pipes.direct = Some(pso("q03_direct", 0, v, 0)?),
                Variant::A16 => {
                    let p = pso("qx_a16", 0, v, 0)?;
                    fit(&p, "qx_a16", mode.tg, false)?;
                    pipes.a16 = Some(p);
                }
                Variant::Ac => {
                    let p = pso("qx_ac", 0, v, 0)?;
                    fit(&p, "qx_ac", mode.tg, true)?;
                    pipes.ac = Some(p);
                }
                Variant::Null => pipes.null = Some(pso("qx_null", 0, false, 0)?),
                Variant::Queue(k) => {
                    let p = pso("q03_enqueue", k, v, 0)?;
                    if p.thread_execution_width() != 32 {
                        return Err(format!("Q03: enqueue needs SIMD width 32, got {}", p.thread_execution_width()));
                    }
                    if p.max_total_threads_per_threadgroup() < u64::from(BATCH) {
                        return Err(format!("Q03: enqueue needs {BATCH} threads, max {}", p.max_total_threads_per_threadgroup()));
                    }
                    pipes.enqueue[k as usize] = Some(p);
                }
                Variant::Empty => {}
            }
        }
        if queued {
            let p = pso("q03_drain", 0, v, mode.inject)?;
            if p.max_total_threads_per_threadgroup() < u64::from(mode.tg) {
                return Err(format!("Q03: drain tg {} > max {}", mode.tg, p.max_total_threads_per_threadgroup()));
            }
            pipes.drain = Some(p);
        }
        if v {
            pipes.check = Some(pso("q03_check", 0, true, 0)?);
        }
        if need_compare {
            let p = pso("qx_compare", 0, false, 0)?;
            fit(&p, "qx_compare", BATCH, true)?;
            pipes.compare = Some(p);
        }
        if need_audit {
            let p = pso("qx_audit", 0, false, 0)?;
            fit(&p, "qx_audit", BATCH, true)?;
            pipes.audit = Some(p);
        }
        match mode.neg {
            Neg::Spoil => pipes.spoil = Some(pso("qx_spoil", 0, false, 0)?),
            Neg::Swap => pipes.swap = Some(pso("qx_swap", 0, false, 0)?),
            Neg::None => {}
        }

        let private = MTLResourceOptions::StorageModePrivate;
        let shared = MTLResourceOptions::StorageModeShared;
        let out_buf = alloc(d, pixels * 8, private, "output")?;
        let visits = v.then(|| alloc(d, pixels * 4, private, "visits")).transpose()?;
        let queue_bytes = batches * u64::from(mode.cap) * 32;
        let queue = queued.then(|| alloc(d, queue_bytes, private, "queue")).transpose()?;
        let counts = alloc(d, batches * 4, private, "counts")?;
        let stamps = queued.then(|| alloc(d, pixels * 4, private, "stamps")).transpose()?;
        let stats = alloc(d, (SLOTS * STATS * 4) as u64, shared, "stats")?;
        let cmp_bytes = batches * QC_SLOT as u64 * 4 * nvar;
        let aud_bytes = batches * QA_SLOT as u64 * 4 * nvar;
        let cmp = need_compare.then(|| alloc(d, cmp_bytes, shared, "compare")).transpose()?;
        let aud = need_audit.then(|| alloc(d, aud_bytes, shared, "audit")).transpose()?;
        if mode.variants.len() > SLOTS {
            return Err(format!("QX03: {} variants > {SLOTS} slots", mode.variants.len()));
        }

        let mut why_untimed = String::new();
        let samples = if !d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary) {
            why_untimed = "no stage-boundary sampling".into();
            None
        } else if let Some(set) = d.counter_sets().into_iter().find(|s| s.name() == "timestamp") {
            let desc = CounterSampleBufferDescriptor::new();
            desc.set_counter_set(&set);
            desc.set_sample_count(SAMPLES);
            desc.set_storage_mode(MTLStorageMode::Shared);
            match d.new_counter_sample_buffer_with_descriptor(&desc) {
                Ok(b) => Some(b),
                Err(e) => {
                    why_untimed = format!("sample buffer: {e}");
                    None
                }
            }
        } else {
            why_untimed = "no timestamp counter set".into();
            None
        };

        let mut cfg = create(out, "q03_config.txt")?;
        let mut timing = create(out, "q03_timing.csv")?;
        let mut verify = v.then(|| create(out, "q03_verify.csv")).transpose()?;
        let mut check_csv = need_compare.then(|| create(out, "qx03_check.csv")).transpose()?;
        let mut audit_csv = need_audit.then(|| create(out, "qx03_audit.csv")).transpose()?;
        let width = |p: &Option<ComputePipelineState>| {
            p.as_ref().map(|p| format!("{}/{}", p.thread_execution_width(), p.max_total_threads_per_threadgroup()))
                .unwrap_or_else(|| "-".into())
        };
        let io = |e: std::io::Error| format!("Q03: write: {e}");
        writeln!(
            cfg,
            "task=QX03 (Q03 interface)\nmode={full}\nparsed={:?}\ndevice={}\nsize={w}x{h}\nbatch={SIDE}x{SIDE}\nbatches={bx}x{by}\n\
arm={}\ncap={}\ndrain_tg={}\nsplit={}\ntol={}\ninject={}\n\
pso_simd/max: direct={} enqueue_A'={} enqueue_B={} enqueue_C={} drain={} check={}\n\
bytes: out={} visits={} queue={} counts={} stamps={}\n\
timestamps={}\nmsl_bytes={} msl_fnv={:016x}\n\
bias=0.11 function=reflectedHit (verbatim, parent-prepended)\n",
            mode.variants.iter().map(|v| v.name()).collect::<Vec<_>>(),
            d.name(),
            mode.arm(),
            mode.cap,
            mode.tg,
            u8::from(mode.split),
            mode.tol,
            ["none", "dup", "lost", "oob"][mode.inject as usize],
            width(&pipes.direct),
            width(&pipes.enqueue[0]),
            width(&pipes.enqueue[1]),
            width(&pipes.enqueue[2]),
            width(&pipes.drain),
            width(&pipes.check),
            pixels * 8,
            if v { pixels * 4 } else { 0 },
            if queued { queue_bytes } else { 0 },
            batches * 4,
            if queued { pixels * 4 } else { 0 },
            if samples.is_some() { "stage-boundary".to_string() } else { format!("off ({why_untimed})") },
            msl.len(),
            fnv(msl),
        )
        .map_err(io)?;
        writeln!(
            cfg,
            "qx03: item_text={text} env_Q03_OPTS={env_opts:?} sent={} census={} neg={} ladder_tg={}\n\
qx03 pso_simd/max: a16={} ac={} null={} compare={} audit={} spoil={} swap={}\n\
qx03 bytes: compare={} audit={} (shared, untimed passes only)\n\
qx03 sentinel=0xEEEEEEEE fill outside timing; compare/audit atomic-free per-batch partial sums\n",
            mode.sent,
            u8::from(mode.census),
            mode.neg.name(),
            mode.tg,
            width(&pipes.a16),
            width(&pipes.ac),
            width(&pipes.null),
            width(&pipes.compare),
            width(&pipes.audit),
            width(&pipes.spoil),
            width(&pipes.swap),
            if need_compare { cmp_bytes } else { 0 },
            if need_audit { aud_bytes } else { 0 },
        )
        .map_err(io)?;
        cfg.flush().map_err(io)?;
        writeln!(
            timing,
            "frame,encode,mode,arm,variant,phase,start_tick,end_tick,ticks,ns_per_tick,ms,status"
        )
        .map_err(io)?;
        if let Some(f) = verify.as_mut() {
            let mut head = String::from(
                "frame,encode,mode,variant,cap,tol,inject,valid,ref_hits,written,lost,dup,spurious,oob,\
dist_bits,dist_tol,max_diff_m,hitmiss,id_tie,id_other,narrow,narrow_id,queued,overflow,overflow_batches,\
max_batch,sig0,sig1",
            );
            for n in USE_NAMES {
                head.push_str(&format!(",valid_{n}"));
            }
            for n in USE_NAMES {
                head.push_str(&format!(",bad_{n}"));
            }
            head.push_str(",overflow_exercised,detected,pass");
            writeln!(f, "{head}").map_err(io)?;
        }
        if let Some(f) = check_csv.as_mut() {
            let mut head = String::from(
                "frame,encode,mode,arm,variant,kind,valid,water,lost,dist_bits,id_other,hitmiss,spurious,nonempty_batches",
            );
            for n in USE_NAMES {
                head.push_str(&format!(",use_{n}"));
            }
            head.push_str(",neg,expected_lost,expected_dist_bits,detected,pass");
            writeln!(f, "{head}").map_err(io)?;
            f.flush().map_err(io)?;
        }
        if let Some(f) = audit_csv.as_mut() {
            writeln!(
                f,
                "frame,encode,mode,arm,variant,cap,valid,counts,queued,overflow,count_mismatch_batches,bad_slot,\
bad_overflow,reordered_prev_batches,reordered_prev_rays,reordered_orig_batches,reordered_orig_rays,order_sig,\
neg,expected_bad_slot,order_exercised,detected,pass"
            )
            .map_err(io)?;
            f.flush().map_err(io)?;
        }
        timing.flush().map_err(io)?;

        let mut cpu = 0;
        let mut gpu = 0;
        d.sample_timestamps(&mut cpu, &mut gpu);
        Ok(Inner {
            device: d.to_owned(),
            mode,
            mode_text: full.replace(',', ";"),
            size,
            bx,
            by,
            batches: batches as usize,
            pipes,
            out: out_buf,
            visits,
            queue,
            counts,
            stamps,
            stats,
            cmp,
            aud,
            samples,
            timing,
            verify,
            check_csv,
            audit_csv,
            calib: (Instant::now(), gpu),
            stamp: AtomicU32::new(0),
            clear_stamps: AtomicBool::new(true),
            encodes: AtomicU64::new(0),
            reported: 0,
            labels: Mutex::new(Vec::new()),
            side: Mutex::new(Vec::new()),
            skipped: Mutex::new(None),
        })
    }

    fn slot(&self, slot: usize) -> [u32; STATS] {
        let mut s = [0u32; STATS];
        let src = unsafe { std::slice::from_raw_parts(self.stats.contents().cast::<u32>(), SLOTS * STATS) };
        s.copy_from_slice(&src[slot * STATS..(slot + 1) * STATS]);
        s
    }

    fn cmp_off(&self, slot: usize) -> u64 {
        (slot * self.batches * QC_SLOT * 4) as u64
    }

    fn aud_off(&self, slot: usize) -> u64 {
        (slot * self.batches * QA_SLOT * 4) as u64
    }

    /// Per-batch partial sums of one slot of a shared result buffer.
    fn rows(&self, buf: &Buffer, slot: usize, width: usize) -> Vec<u32> {
        let n = self.batches * width;
        let all = unsafe {
            std::slice::from_raw_parts(buf.contents().cast::<u32>(), self.mode.variants.len() * n)
        };
        all[slot * n..(slot + 1) * n].to_vec()
    }

    fn begin<'a>(
        &self,
        cmd: &'a CommandBufferRef,
        labels: &mut Vec<Label>,
        slot: usize,
        variant: &'static str,
        phase: &'static str,
    ) -> &'a ComputeCommandEncoderRef {
        let next = labels.iter().filter(|l| l.sample.is_some()).count() as u64 * 2;
        let enc = match &self.samples {
            Some(sb) if next + 2 <= SAMPLES => {
                let desc = ComputePassDescriptor::new();
                desc.set_dispatch_type(MTLDispatchType::Serial);
                let att = desc.sample_buffer_attachments().object_at(0);
                match att {
                    Some(att) => {
                        att.set_sample_buffer(sb);
                        att.set_start_of_encoder_sample_index(next);
                        att.set_end_of_encoder_sample_index(next + 1);
                        labels.push(Label { slot, variant, phase, sample: Some(next) });
                    }
                    None => labels.push(Label { slot, variant, phase, sample: None }),
                }
                cmd.compute_command_encoder_with_descriptor(desc)
            }
            _ => {
                labels.push(Label { slot, variant, phase, sample: None });
                cmd.compute_command_encoder_with_dispatch_type(MTLDispatchType::Serial)
            }
        };
        enc.set_label(&format!("Q03 {variant} {phase}"));
        enc
    }

    fn encode(&self, cmd: &CommandBufferRef, tex: [&TextureRef; 3], city: &AccelerationStructureRef) {
        let [w, h] = self.size;
        let formats = [MTLPixelFormat::RGBA32Uint, MTLPixelFormat::RGBA32Uint, MTLPixelFormat::RG32Uint];
        for (i, t) in tex.iter().enumerate() {
            if t.width() != u64::from(w) || t.height() != u64::from(h) || t.pixel_format() != formats[i] {
                let msg = format!(
                    "texture {i} is {}x{} {:?}, expected {w}x{h} {:?}",
                    t.width(),
                    t.height(),
                    t.pixel_format(),
                    formats[i]
                );
                *self.skipped.lock().unwrap_or_else(|p| p.into_inner()) = Some(msg);
                self.encodes.fetch_add(1, Ordering::Relaxed);
                self.labels.lock().unwrap_or_else(|p| p.into_inner()).clear();
                self.side.lock().unwrap_or_else(|p| p.into_inner()).clear();
                return;
            }
        }
        *self.skipped.lock().unwrap_or_else(|p| p.into_inner()) = None;
        let seq = self.encodes.fetch_add(1, Ordering::Relaxed) + 1;
        let mut labels = self.labels.lock().unwrap_or_else(|p| p.into_inner());
        labels.clear();
        let mut side = self.side.lock().unwrap_or_else(|p| p.into_inner());
        side.clear();
        let mode = &self.mode;
        let pixels = u64::from(w) * u64::from(h);

        // One overflow stamp per queued variant, unique across encodes, so a
        // fallback never picks up a pixel stamped by another variant or frame.
        let nq = mode.variants.iter().filter(|v| matches!(v, Variant::Queue(_))).count() as u32;
        let mut first = self.stamp.fetch_add(nq.max(1), Ordering::Relaxed).wrapping_add(1);
        if first == 0 || first.checked_add(nq).is_none() {
            self.stamp.store(nq.max(1), Ordering::Relaxed);
            first = 1;
            self.clear_stamps.store(true, Ordering::Relaxed);
        }
        let mut queued_index = 0u32;
        // GPU-side clears, outside every timed encoder.
        let need_stamps = self.stamps.is_some() && self.clear_stamps.swap(false, Ordering::Relaxed);
        if need_stamps || mode.verify {
            let blit = cmd.new_blit_command_encoder();
            blit.set_label("Q03 clear");
            if need_stamps {
                if let Some(s) = &self.stamps {
                    blit.fill_buffer(s, NSRange::new(0, pixels * 4), 0);
                }
            }
            if mode.verify {
                blit.fill_buffer(&self.stats, NSRange::new(0, (SLOTS * STATS * 4) as u64), 0);
            }
            blit.end_encoding();
        }

        let base = Params {
            width: w,
            height: h,
            batches_x: self.bx,
            batches_y: self.by,
            cap: mode.cap,
            stamp: first,
            queued: 0,
            keys: 0,
            tol: mode.tol,
            pad: [0; 3],
        };
        let px8 = MTLSize::new(u64::from(w.div_ceil(8)), u64::from(h.div_ceil(8)), 1);
        let t8 = MTLSize::new(8, 8, 1);
        let grid = MTLSize::new(u64::from(self.bx), u64::from(self.by), 1);
        let loop_t = MTLSize::new(u64::from(mode.tg), 1, 1);
        let batch_t = MTLSize::new(u64::from(BATCH), 1, 1);
        let per_batch = MTLSize::new(u64::from(self.bx.div_ceil(8)), u64::from(self.by.div_ceil(8)), 1);
        let stats_off = |slot: usize| (slot * STATS * 4) as u64;
        let set_params = |enc: &ComputeCommandEncoderRef, p: &Params| {
            enc.set_bytes(1, std::mem::size_of::<Params>() as u64, (p as *const Params).cast());
        };
        // Sentinel frames: the first encode, then every `sent`-th.
        let sample_now = !mode.verify && mode.sent > 0 && (seq - 1) % u64::from(mode.sent) == 0;

        for (slot, var) in mode.variants.iter().copied().enumerate() {
            let name = var.name();
            let sent_now = sample_now && var.output();
            if mode.verify {
                let blit = cmd.new_blit_command_encoder();
                blit.set_label("Q03 verify clear");
                // 0xEE.. is never a result: distance -3.7e28, id 0xeeeeeeee.
                blit.fill_buffer(&self.out, NSRange::new(0, pixels * 8), 0xEE);
                if let Some(vb) = &self.visits {
                    blit.fill_buffer(vb, NSRange::new(0, pixels * 4), 0);
                }
                blit.end_encoding();
            } else if sent_now {
                // Outside timing: a blit before the timed encoders of this frame.
                let blit = cmd.new_blit_command_encoder();
                blit.set_label("QX03 sentinel fill");
                blit.fill_buffer(&self.out, NSRange::new(0, pixels * 8), 0xEE);
                blit.end_encoding();
            }
            let bind_verify = |enc: &ComputeCommandEncoderRef| {
                if mode.verify {
                    enc.set_buffer(3, self.visits.as_deref(), 0);
                    enc.set_buffer(4, Some(&self.stats), stats_off(slot));
                }
            };
            let mut params = base;
            match var {
                Variant::Empty => {
                    let enc = self.begin(cmd, &mut labels, slot, name, "empty");
                    enc.end_encoding();
                }
                Variant::Null => {
                    let Some(p) = &self.pipes.null else { continue };
                    let enc = self.begin(cmd, &mut labels, slot, name, "null");
                    enc.set_compute_pipeline_state(p);
                    enc.set_buffer(0, Some(&self.out), 0);
                    set_params(enc, &params);
                    enc.dispatch_thread_groups(MTLSize::new(1, 1, 1), MTLSize::new(1, 1, 1));
                    enc.end_encoding();
                }
                Variant::Direct => {
                    let Some(p) = &self.pipes.direct else { continue };
                    let enc = self.begin(cmd, &mut labels, slot, name, "direct");
                    enc.set_compute_pipeline_state(p);
                    enc.set_texture(0, Some(tex[0]));
                    enc.set_texture(1, Some(tex[1]));
                    enc.set_buffer(0, Some(&self.out), 0);
                    set_params(enc, &params);
                    enc.set_acceleration_structure(2, Some(city));
                    bind_verify(enc);
                    enc.dispatch_thread_groups(px8, t8);
                    enc.end_encoding();
                }
                Variant::A16 | Variant::Ac => {
                    let (pipe, phase) = if var == Variant::A16 {
                        (&self.pipes.a16, "a16")
                    } else {
                        (&self.pipes.ac, "ac")
                    };
                    let Some(p) = pipe else { continue };
                    let enc = self.begin(cmd, &mut labels, slot, name, phase);
                    enc.set_compute_pipeline_state(p);
                    enc.set_texture(0, Some(tex[0]));
                    enc.set_texture(1, Some(tex[1]));
                    enc.set_buffer(0, Some(&self.out), 0);
                    set_params(enc, &params);
                    enc.set_acceleration_structure(2, Some(city));
                    bind_verify(enc);
                    enc.dispatch_thread_groups(grid, loop_t);
                    enc.end_encoding();
                }
                Variant::Queue(k) => {
                    let (Some(pe), Some(pd), Some(queue), Some(stamps)) =
                        (&self.pipes.enqueue[k as usize], &self.pipes.drain, &self.queue, &self.stamps)
                    else {
                        continue;
                    };
                    params.keys = var.keys();
                    params.queued = 1;
                    params.stamp = first + queued_index;
                    queued_index += 1;
                    let scratch = ((SIMDS * u64::from(params.keys) + 2 * u64::from(params.keys) + 1) * 4).div_ceil(16) * 16;
                    let enc = self.begin(cmd, &mut labels, slot, name, if mode.split { "enqueue" } else { "queue" });
                    enc.set_compute_pipeline_state(pe);
                    enc.set_texture(0, Some(tex[0]));
                    enc.set_texture(1, Some(tex[1]));
                    set_params(enc, &params);
                    enc.set_buffer(5, Some(queue), 0);
                    enc.set_buffer(6, Some(&self.counts), 0);
                    enc.set_buffer(7, Some(stamps), 0);
                    enc.set_threadgroup_memory_length(0, scratch);
                    enc.dispatch_thread_groups(grid, MTLSize::new(u64::from(BATCH), 1, 1));
                    let enc = if mode.split {
                        enc.end_encoding();
                        let e = self.begin(cmd, &mut labels, slot, name, "drain");
                        e.set_texture(0, Some(tex[0]));
                        e.set_texture(1, Some(tex[1]));
                        set_params(e, &params);
                        e.set_buffer(5, Some(queue), 0);
                        e.set_buffer(6, Some(&self.counts), 0);
                        e.set_buffer(7, Some(stamps), 0);
                        e
                    } else {
                        // Serial dispatch: the drain starts after the enqueue
                        // finished and sees its writes (tracked resources).
                        enc
                    };
                    enc.set_compute_pipeline_state(pd);
                    enc.set_buffer(0, Some(&self.out), 0);
                    enc.set_acceleration_structure(2, Some(city));
                    bind_verify(enc);
                    enc.dispatch_thread_groups(grid, MTLSize::new(u64::from(mode.tg), 1, 1));
                    enc.end_encoding();
                }
            }
            if mode.verify {
                if let Some(pc) = &self.pipes.check {
                    let enc = self.begin(cmd, &mut labels, slot, name, "check");
                    enc.set_compute_pipeline_state(pc);
                    enc.set_texture(0, Some(tex[0]));
                    enc.set_texture(1, Some(tex[1]));
                    enc.set_texture(2, Some(tex[2]));
                    enc.set_buffer(0, Some(&self.out), 0);
                    set_params(enc, &params);
                    enc.set_buffer(3, self.visits.as_deref(), 0);
                    enc.set_buffer(4, Some(&self.stats), stats_off(slot));
                    enc.set_buffer(6, Some(&self.counts), 0);
                    enc.dispatch_thread_groups(px8, t8);
                    enc.end_encoding();
                }
            }

            // ---- untimed side passes (never sampled, never in q03_timing.csv)
            if sent_now && mode.neg == Neg::Spoil {
                if let Some(p) = &self.pipes.spoil {
                    let e = side_encoder(cmd, "QX03 negctl spoil");
                    e.set_compute_pipeline_state(p);
                    e.set_texture(1, Some(tex[1]));
                    e.set_buffer(0, Some(&self.out), 0);
                    set_params(e, &params);
                    e.dispatch_thread_groups(per_batch, t8);
                    e.end_encoding();
                }
            }
            if sent_now || (mode.census && !mode.verify) {
                if let (Some(p), Some(res)) = (&self.pipes.compare, &self.cmp) {
                    let mut cp = params;
                    cp.pad[0] = if sent_now { FLAG_SENTINEL } else { 0 };
                    let e = side_encoder(cmd, "QX03 compare");
                    e.set_compute_pipeline_state(p);
                    e.set_texture(1, Some(tex[1]));
                    e.set_texture(2, Some(tex[2]));
                    e.set_buffer(0, Some(&self.out), 0);
                    set_params(e, &cp);
                    e.set_buffer(9, Some(res), self.cmp_off(slot));
                    e.dispatch_thread_groups(grid, batch_t);
                    e.end_encoding();
                    side.push(Side {
                        slot,
                        variant: var,
                        kind: if sent_now { SideKind::Sentinel } else { SideKind::Census },
                    });
                }
            }
            if let Variant::Queue(k) = var {
                if mode.verify || sent_now {
                    if let (Some(pa), Some(res), Some(queue), Some(stamps)) =
                        (&self.pipes.audit, &self.aud, &self.queue, &self.stamps)
                    {
                        if mode.neg == Neg::Swap {
                            if let Some(ps) = &self.pipes.swap {
                                let e = side_encoder(cmd, "QX03 negctl swap");
                                e.set_compute_pipeline_state(ps);
                                set_params(e, &params);
                                e.set_buffer(5, Some(queue), 0);
                                e.set_buffer(6, Some(&self.counts), 0);
                                e.dispatch_thread_groups(per_batch, t8);
                                e.end_encoding();
                            }
                        }
                        let mut ap = params;
                        ap.pad[1] = k;
                        let e = side_encoder(cmd, "QX03 audit");
                        e.set_compute_pipeline_state(pa);
                        e.set_texture(0, Some(tex[0]));
                        e.set_texture(1, Some(tex[1]));
                        set_params(e, &ap);
                        e.set_buffer(5, Some(queue), 0);
                        e.set_buffer(6, Some(&self.counts), 0);
                        e.set_buffer(7, Some(stamps), 0);
                        e.set_buffer(9, Some(res), self.aud_off(slot));
                        e.dispatch_thread_groups(grid, batch_t);
                        e.end_encoding();
                        side.push(Side { slot, variant: var, kind: SideKind::Audit });
                    }
                }
            }
        }
    }

    fn report(&mut self, frame: i32) -> Result<(), String> {
        let io = |e: std::io::Error| format!("Q03: write: {e}");
        let seq = self.encodes.load(Ordering::Relaxed);
        let arm = self.mode.arm();
        let mode_text = self.mode_text.clone();
        if seq == self.reported {
            writeln!(self.timing, "{frame},{seq},{mode_text},{arm},-,-,,,,,,no_encode_since_last_report").map_err(io)?;
            return self.timing.flush().map_err(io);
        }
        self.reported = seq;
        if let Some(msg) = self.skipped.lock().unwrap_or_else(|p| p.into_inner()).clone() {
            writeln!(self.timing, "{frame},{seq},{mode_text},{arm},-,-,,,,,,skipped: {}", msg.replace(',', ";")).map_err(io)?;
            return self.timing.flush().map_err(io);
        }

        // GPU tick length from wall time between two (CPU, GPU) samples, so
        // no assumption on the CPU timestamp domain is needed.
        let mut cpu = 0;
        let mut gpu = 0;
        self.device.sample_timestamps(&mut cpu, &mut gpu);
        let wall = self.calib.0.elapsed().as_nanos() as f64;
        let ns_per_tick = if gpu > self.calib.1 { wall / (gpu - self.calib.1) as f64 } else { f64::NAN };

        let labels = std::mem::take(&mut *self.labels.lock().unwrap_or_else(|p| p.into_inner()));
        let used = labels.iter().filter(|l| l.sample.is_some()).count() as u64 * 2;
        let values = match (&self.samples, used) {
            (Some(sb), n) if n > 0 => sb.resolve_counter_range(NSRange::new(0, n)),
            _ => Vec::new(),
        };
        let tick = |i: u64| values.get(i as usize).copied().filter(|&v| v != COUNTER_ERROR && v != 0);
        // Per-variant total over its non-check encoders.
        let mut totals: Vec<(usize, &'static str, Option<u64>, Option<u64>, bool)> = Vec::new();
        for l in &labels {
            let (s, e) = match l.sample {
                Some(i) => (tick(i), tick(i + 1)),
                None => (None, None),
            };
            let (status, ticks, ms) = match (s, e) {
                (Some(s), Some(e)) if e >= s => {
                    let t = e - s;
                    ("ok", t.to_string(), format!("{:.6}", t as f64 * ns_per_tick * 1e-6))
                }
                _ if l.sample.is_none() => ("untimed", String::new(), String::new()),
                _ => ("invalid_sample", String::new(), String::new()),
            };
            writeln!(
                self.timing,
                "{frame},{seq},{mode_text},{arm},{},{},{},{},{ticks},{ns_per_tick:.6},{ms},{status}",
                l.variant,
                l.phase,
                s.map(|v| v.to_string()).unwrap_or_default(),
                e.map(|v| v.to_string()).unwrap_or_default(),
            )
            .map_err(io)?;
            if l.phase != "check" {
                match totals.iter_mut().find(|t| t.0 == l.slot) {
                    Some(t) => {
                        t.3 = e;
                        t.4 &= s.is_some() && e.is_some();
                    }
                    None => totals.push((l.slot, l.variant, s, e, s.is_some() && e.is_some())),
                }
            }
        }
        for (_, variant, s, e, ok) in totals {
            let line = match (s, e, ok) {
                (Some(s), Some(e), true) if e >= s => {
                    let t = e - s;
                    format!("{s},{e},{t},{ns_per_tick:.6},{:.6},ok", t as f64 * ns_per_tick * 1e-6)
                }
                _ => format!(",,,{ns_per_tick:.6},,incomplete"),
            };
            writeln!(self.timing, "{frame},{seq},{mode_text},{arm},{variant},total,{line}").map_err(io)?;
        }
        self.timing.flush().map_err(io)?;

        if self.verify.is_some() {
            self.report_verify(frame, seq, &mode_text)?;
        }
        self.report_side(frame, seq, arm, &mode_text)
    }

    /// Q03 verification rows, unchanged layout (A16 and Ac rows added when present).
    fn report_verify(&mut self, frame: i32, seq: u64, mode_text: &str) -> Result<(), String> {
        let io = |e: std::io::Error| format!("Q03: write: {e}");
        let mode = self.mode.clone();
        let rows: Vec<(Variant, [u32; STATS])> =
            mode.variants.iter().enumerate().map(|(i, v)| (*v, self.slot(i))).collect();
        let Some(f) = self.verify.as_mut() else {
            return Ok(());
        };
        let mut all_pass = true;
        let sig = rows.first().map(|r| (r.1[S_SIG0], r.1[S_SIG1]));
        let mut sig_equal = true;
        for (var, s) in &rows {
            let queued = var.queued();
            let exact = mode.tol == 0.0;
            let pass = s[S_LOST] == 0
                && s[S_DUP] == 0
                && s[S_SPURIOUS] == 0
                && s[S_OOB] == 0
                && s[S_HITMISS] == 0
                && s[S_ID_TIE] == 0
                && s[S_ID_OTHER] == 0
                && if exact { s[S_DIST_BITS] == 0 } else { s[S_DIST_TOL] == 0 }
                && s[S_WRITTEN] == s[S_VALID];
            let exercised = if !queued {
                "n/a"
            } else if s[S_MAX_BATCH] > mode.cap {
                if s[S_OVERFLOW] > 0 { "yes" } else { "MISSING" }
            } else {
                "no"
            };
            let detected = match (queued, mode.inject) {
                (_, 0) => "n/a",
                (false, _) => "n/a",
                (true, 1) => if s[S_DUP] > 0 { "yes" } else { "NO" },
                (true, 2) => if s[S_LOST] > 0 { "yes" } else { "NO" },
                (true, _) => if s[S_OOB] > 0 { "yes" } else { "NO" },
            };
            all_pass &= pass && exercised != "MISSING";
            if sig != Some((s[S_SIG0], s[S_SIG1])) {
                sig_equal = false;
            }
            let mut line = format!(
                "{frame},{seq},{mode_text},{},{},{},{},{},{},{},{},{},{},{},{},{},{:e},{},{},{},{},{},{},{},{},{},{:08x},{:08x}",
                var.name(),
                mode.cap,
                mode.tol,
                ["none", "dup", "lost", "oob"][mode.inject as usize],
                s[S_VALID],
                s[S_REF_HITS],
                s[S_WRITTEN],
                s[S_LOST],
                s[S_DUP],
                s[S_SPURIOUS],
                s[S_OOB],
                s[S_DIST_BITS],
                s[S_DIST_TOL],
                f32::from_bits(s[S_MAX_DIFF]),
                s[S_HITMISS],
                s[S_ID_TIE],
                s[S_ID_OTHER],
                s[S_NARROW],
                s[S_NARROW_ID],
                s[S_QUEUED],
                s[S_OVERFLOW],
                s[S_OVF_BATCH],
                s[S_MAX_BATCH],
                s[S_SIG0],
                s[S_SIG1],
            );
            for u in 0..USES {
                line.push_str(&format!(",{}", s[S_USE_VALID + u]));
            }
            for u in 0..USES {
                line.push_str(&format!(",{}", s[S_USE_BAD + u]));
            }
            line.push_str(&format!(",{exercised},{detected},{}", u8::from(pass)));
            writeln!(f, "{line}").map_err(io)?;
        }
        if rows.len() > 1 {
            // Same column count as the header (28 + 2 * USES + 3).
            let mut cols = vec![String::new(); 28 + 2 * USES + 3];
            cols[0] = frame.to_string();
            cols[1] = seq.to_string();
            cols[2] = mode_text.to_string();
            cols[3] = "ALL".into();
            cols[4] = mode.cap.to_string();
            cols[5] = mode.tol.to_string();
            cols[6] = ["none", "dup", "lost", "oob"][mode.inject as usize].into();
            cols[26] = if sig_equal { "equal".into() } else { "DIFFER".into() };
            cols[27] = cols[26].clone();
            let last = cols.len() - 1;
            cols[last] = u8::from(all_pass && sig_equal).to_string();
            writeln!(f, "{}", cols.join(",")).map_err(io)?;
        }
        f.flush().map_err(io)
    }

    /// qx03_check.csv (sentinel / census) and qx03_audit.csv rows.
    fn report_side(&mut self, frame: i32, seq: u64, arm: &str, mode_text: &str) -> Result<(), String> {
        let io = |e: std::io::Error| format!("QX03: write: {e}");
        let side = std::mem::take(&mut *self.side.lock().unwrap_or_else(|p| p.into_inner()));
        let neg = self.mode.neg;
        let cap = u64::from(self.mode.cap);
        let mut check_lines = Vec::new();
        let mut audit_lines = Vec::new();
        for s in side {
            match s.kind {
                SideKind::Census | SideKind::Sentinel => {
                    let Some(buf) = &self.cmp else { continue };
                    let r = self.rows(buf, s.slot, QC_SLOT);
                    let mut t = [0u64; QC_SLOT];
                    let (mut nonempty, mut two) = (0u64, 0u64);
                    for b in r.chunks_exact(QC_SLOT) {
                        for (k, v) in b.iter().enumerate() {
                            t[k] += u64::from(*v);
                        }
                        nonempty += u64::from(b[QC_VALID] >= 1);
                        two += u64::from(b[QC_VALID] >= 2);
                    }
                    let sentinel = s.kind == SideKind::Sentinel;
                    let clean = t[QC_LOST] == 0 && t[QC_DBITS] == 0 && t[QC_ID] == 0 && t[QC_HITMISS] == 0 && t[QC_SPUR] == 0;
                    let spoil = sentinel && neg == Neg::Spoil;
                    let (exp_lost, exp_dbits) =
                        if spoil { (nonempty.to_string(), two.to_string()) } else { (String::new(), String::new()) };
                    let detected = if !spoil {
                        "n/a"
                    } else if t[QC_VALID] == 0 {
                        "untested"
                    } else if t[QC_LOST] == nonempty
                        && t[QC_DBITS] == two
                        && t[QC_ID] == 0
                        && t[QC_HITMISS] == 0
                        && t[QC_SPUR] == 0
                    {
                        "yes"
                    } else {
                        "NO"
                    };
                    let pass = if sentinel { u8::from(clean).to_string() } else { "n/a".to_string() };
                    let mut line = format!(
                        "{frame},{seq},{mode_text},{arm},{},{},{},{},{},{},{},{},{},{nonempty}",
                        s.variant.name(),
                        if sentinel { "sentinel" } else { "census" },
                        t[QC_VALID],
                        t[QC_WATER],
                        t[QC_LOST],
                        t[QC_DBITS],
                        t[QC_ID],
                        t[QC_HITMISS],
                        t[QC_SPUR],
                    );
                    for u in 0..USES {
                        line.push_str(&format!(",{}", t[QC_USE + u]));
                    }
                    line.push_str(&format!(",{},{exp_lost},{exp_dbits},{detected},{pass}", neg.name()));
                    check_lines.push(line);
                }
                SideKind::Audit => {
                    let Variant::Queue(k) = s.variant else { continue };
                    let Some(buf) = &self.aud else { continue };
                    let r = self.rows(buf, s.slot, QA_SLOT);
                    let (mut valid, mut counts, mut queued, mut overflow) = (0u64, 0u64, 0u64, 0u64);
                    let (mut mismatch, mut badslot, mut badovf) = (0u64, 0u64, 0u64);
                    let (mut rp_b, mut rp_px, mut ro_b, mut ro_px) = (0u64, 0u64, 0u64, 0u64);
                    let mut sig = 0u32;
                    let mut swappable = 0u64;
                    for b in r.chunks_exact(QA_SLOT) {
                        let n = u64::from(b[QA_COUNT]);
                        valid += u64::from(b[QA_VALID]);
                        counts += n;
                        queued += n.min(cap);
                        overflow += n.saturating_sub(cap);
                        mismatch += u64::from(b[QA_VALID] != b[QA_COUNT]);
                        badslot += u64::from(b[QA_BADSLOT]);
                        badovf += u64::from(b[QA_BADOVF]);
                        rp_b += u64::from(b[QA_REPREV] > 0);
                        rp_px += u64::from(b[QA_REPREV]);
                        ro_b += u64::from(b[QA_REORIG] > 0);
                        ro_px += u64::from(b[QA_REORIG]);
                        sig = sig.wrapping_add(b[QA_SIG]);
                        swappable += u64::from(n.min(cap) >= 2);
                    }
                    let swap = neg == Neg::Swap;
                    let expected = if swap { (2 * swappable).to_string() } else { String::new() };
                    let clean = mismatch == 0 && badslot == 0 && badovf == 0 && valid == counts && (k != 0 || ro_b == 0);
                    let detected = if !swap {
                        "n/a"
                    } else if swappable == 0 {
                        "untested"
                    } else if badslot == 2 * swappable && badovf == 0 && mismatch == 0 {
                        "yes"
                    } else {
                        "NO"
                    };
                    let exercised = if k == 0 {
                        "n/a"
                    } else if rp_b > 0 {
                        "yes"
                    } else if valid == 0 {
                        "untested"
                    } else {
                        "no"
                    };
                    audit_lines.push(format!(
                        "{frame},{seq},{mode_text},{arm},{},{cap},{valid},{counts},{queued},{overflow},{mismatch},{badslot},\
{badovf},{rp_b},{rp_px},{ro_b},{ro_px},{sig:08x},{},{expected},{exercised},{detected},{}",
                        s.variant.name(),
                        neg.name(),
                        u8::from(clean),
                    ));
                }
            }
        }
        if let Some(f) = self.check_csv.as_mut() {
            for l in &check_lines {
                writeln!(f, "{l}").map_err(io)?;
            }
            f.flush().map_err(io)?;
        }
        if let Some(f) = self.audit_csv.as_mut() {
            for l in &audit_lines {
                writeln!(f, "{l}").map_err(io)?;
            }
            f.flush().map_err(io)?;
        }
        Ok(())
    }
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;
    const MISS: u32 = u32::MAX;
    use metal::{
        AccelerationStructure, AccelerationStructureGeometryDescriptor,
        AccelerationStructureTriangleGeometryDescriptor, Array, CommandQueueRef,
        MTLAttributeFormat, MTLCommandBufferStatus, MTLRegion, MTLTextureUsage,
        PrimitiveAccelerationStructureDescriptor, Texture, TextureDescriptor,
    };
    use std::collections::HashMap;

    #[test]
    fn modes() {
        let m = parse_mode("A").unwrap();
        assert_eq!(m.variants, vec![Variant::Direct]);
        assert!(!m.verify && m.cap == 256 && m.tg == 64 && m.split);
        assert_eq!(parse_mode("A′").unwrap().variants, vec![Variant::Queue(0)]);
        assert_eq!(parse_mode("A'").unwrap().variants, vec![Variant::Queue(0)]);
        let m = parse_mode("C,verify,cap=0,tg=128,split=0,tol=0.001").unwrap();
        assert!(m.verify && m.cap == 0 && m.tg == 128 && !m.split && m.tol == 0.001);
        let s = parse_mode("selftest").unwrap();
        assert!(s.verify && s.cap == 3 && s.variants.len() == 4);
        assert!(parse_mode("B,inject=dup").is_err());
        assert!(parse_mode("A,verify,inject=dup").is_err());
        assert!(parse_mode("B,cap=257").is_err());
        assert!(parse_mode("empty,verify").is_err());
        assert!(parse_mode("D").is_err());
        assert_eq!(std::mem::size_of::<Params>(), 48);
        assert_eq!(Variant::Queue(2).keys(), 144);
        // QX03
        assert_eq!(parse_mode("all").unwrap().variants.len(), 4);
        let l = parse_mode("ladder").unwrap();
        assert!(l.verify && l.variants.len() == 6 && l.variants[1] == Variant::A16 && l.variants[2] == Variant::Ac);
        assert_eq!(parse_mode("A16").unwrap().variants, vec![Variant::A16]);
        assert_eq!(parse_mode("Ac_tg128").unwrap().tg, 128);
        let m = parse_mode("B_cap32_split0_tg256").unwrap();
        assert!(m.cap == 32 && !m.split && m.tg == 256);
        let m = parse_mode("B_sent30_census").unwrap();
        assert!(m.sent == 30 && m.census && !m.verify && m.arm() == "performance");
        assert_eq!(parse_mode("B,sent=7").unwrap().sent, 7);
        assert_eq!(parse_mode("B_verify_dup").unwrap().inject, 1);
        assert_eq!(parse_mode("Ac_sent30_spoil").unwrap().arm(), "negctl");
        assert!(parse_mode("B_verify_swap").is_ok());
        assert!(parse_mode("C_sent5_swap").is_ok());
        assert!(parse_mode("A_spoil").is_err());
        assert!(parse_mode("A_sent1_swap").is_err());
        assert!(parse_mode("B_swap").is_err());
        assert!(parse_mode("B_verify_sent3").is_err());
        assert!(parse_mode("B_verify_census").is_err());
        assert!(parse_mode("B_verify_dup_swap").is_err());
        assert!(parse_mode("null,verify").is_err());
        assert!(parse_mode("null_sent3").is_err());
        assert!(parse_mode("empty_sent3").is_err());
        assert!(parse_mode("null_census").is_ok());
        assert!(parse_mode("A_sent0").is_err());
        assert!(parse_mode("Ac_tg48").is_err());
    }

    fn blas(d: &DeviceRef, q: &CommandQueueRef, tris: &[[f32; 3]]) -> AccelerationStructure {
        let vb = d.new_buffer_with_data(tris.as_ptr().cast(), (tris.len() * 12) as u64, MTLResourceOptions::StorageModeShared);
        let g = AccelerationStructureTriangleGeometryDescriptor::descriptor();
        g.set_vertex_buffer(Some(&vb));
        g.set_vertex_buffer_offset(0);
        g.set_vertex_stride(12);
        g.set_vertex_format(MTLAttributeFormat::Float3);
        g.set_triangle_count((tris.len() / 3) as u64);
        g.set_opaque(true);
        let g: AccelerationStructureGeometryDescriptor = g.into();
        let p = PrimitiveAccelerationStructureDescriptor::descriptor();
        p.set_geometry_descriptors(Array::from_slice(&[&*g]));
        let sizes = d.acceleration_structure_sizes_with_descriptor(&p);
        let a = d.new_acceleration_structure_with_size(sizes.acceleration_structure_size);
        let scratch = d.new_buffer(sizes.build_scratch_buffer_size.max(16), MTLResourceOptions::StorageModePrivate);
        let cb = q.new_command_buffer();
        let e = cb.new_acceleration_structure_command_encoder();
        e.build_acceleration_structure(&a, &p, &scratch, 0);
        e.end_encoding();
        cb.commit();
        cb.wait_until_completed();
        assert_eq!(cb.status(), MTLCommandBufferStatus::Completed);
        a
    }

    fn texture(d: &DeviceRef, w: u32, h: u32, f: MTLPixelFormat, data: &[u32], per_pixel: u64) -> Texture {
        let td = TextureDescriptor::new();
        td.set_width(u64::from(w));
        td.set_height(u64::from(h));
        td.set_pixel_format(f);
        td.set_usage(MTLTextureUsage::ShaderRead);
        td.set_storage_mode(MTLStorageMode::Shared);
        let t = d.new_texture(&td);
        t.replace_region(MTLRegion::new_2d(0, 0, u64::from(w), u64::from(h)), 0, data.as_ptr().cast(), u64::from(w) * per_pixel * 4);
        t
    }

    fn hash(i: u32) -> u32 {
        let mut h = i.wrapping_mul(0x9e37_79b1) ^ 0x3abc_91;
        h ^= h >> 15;
        h = h.wrapping_mul(0x85eb_ca6b);
        h ^= h >> 13;
        h
    }

    fn csv(path: &Path) -> Vec<HashMap<String, String>> {
        let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        let mut lines = text.lines();
        let head: Vec<String> = lines.next().unwrap().split(',').map(str::to_string).collect();
        lines
            .map(|l| head.iter().cloned().zip(l.split(',').map(str::to_string)).collect())
            .collect()
    }

    /// Standalone GPU self-test (no flight, no scene). Needs:
    ///   Q03_MSL  full MSL = parent prelude + K/QX03/probe.metal (see K/QX03/prepare.py)
    ///   Q03_OUT  existing empty directory; one fresh subdirectory per run
    ///   Q03_OPTS must be unset.
    /// Run: <test-bin> apple::...::rqueue::tests::standalone --ignored --exact --nocapture --test-threads=1
    #[test]
    #[ignore]
    fn standalone() {
        assert!(std::env::var_os("Q03_OPTS").is_none(), "unset Q03_OPTS for the self-test");
        let msl = std::fs::read_to_string(std::env::var("Q03_MSL").expect("Q03_MSL")).unwrap();
        let root = PathBuf::from(std::env::var_os("Q03_OUT").expect("Q03_OUT"));
        objc::rc::autoreleasepool(|| {
            let d = Device::system_default().unwrap();
            let q = d.new_command_queue();
            // 64 x 64 cells on z = 0, every other cell present, each triangle
            // twice (coplanar pair) so the narrow tie-break is exercised.
            let mut tris = Vec::new();
            for z in 0..64 {
                for x in 0..64 {
                    if (x + z) % 2 == 1 {
                        continue;
                    }
                    let (u, v) = (x as f32, z as f32);
                    for _ in 0..2 {
                        tris.extend([[u + 0.02, v + 0.02, 0.], [u + 0.98, v + 0.02, 0.], [u + 0.5, v + 0.98, 0.]]);
                    }
                }
            }
            let city = blas(&d, &q, &tris);
            let (w, h) = (333u32, 257u32);
            let tags = [32u32, 37, 63, 59, 7, 31, 1, 3, 5, 100, 108, 118, 200];
            let n = (w * h) as usize;
            let (mut oa, mut rb, mut rf) = (vec![0u32; n * 4], vec![0u32; n * 4], vec![0u32; n * 2]);
            for y in 0..h {
                for x in 0..w {
                    let i = y * w + x;
                    let k = i as usize;
                    let hs = hash(i);
                    let valid = x < 160 || hs % 5 != 0;
                    let c = (hs >> 3) % 4096;
                    let (cx, cz) = (c % 64, c / 64);
                    let present = (cx + cz) % 2 == 0;
                    let jx = ((hs >> 15) & 15) as f32 / 15.0 * 0.16 - 0.08;
                    let jz = ((hs >> 19) & 15) as f32 / 15.0 * 0.16 - 0.08;
                    let target = [cx as f32 + 0.5 + jx, cz as f32 + 0.4 + jz];
                    let off = [(((hs >> 23) & 15) as f32 - 7.) * 0.089, (((hs >> 27) & 15) as f32 - 7.) * 0.089];
                    let len = (off[0] * off[0] + off[1] * off[1] + 4.0f32).sqrt();
                    let kind = i % 11;
                    let mut dir = [off[0] / len, off[1] / len, -2.0 / len];
                    if kind == 0 {
                        dir[2] = -dir[2]; // upward: miss
                    }
                    let limit = match kind {
                        1 => 0.05,       // below bias + 0.001: clamped inside reflectedHit
                        2 => len * 0.5,  // ends before the plane
                        _ => len * 1.5 + 1.0,
                    };
                    let hit = present && kind >= 3;
                    let tag = tags[((x / 16) + (y / 16) * 3 + i) as usize % tags.len()];
                    let org = [target[0] - off[0], target[1] - off[1], 2.0f32];
                    oa[k * 4..k * 4 + 4].copy_from_slice(&[org[0].to_bits(), org[1].to_bits(), org[2].to_bits(), (limit as f32).to_bits()]);
                    let t = if valid {
                        tag | (1 << 13) | if hit { 1 << 8 } else { 0 }
                    } else if i % 2 == 0 {
                        0
                    } else {
                        tag | (1 << 8) // query flags without bit 13: must be ignored
                    };
                    rb[k * 4..k * 4 + 4].copy_from_slice(&[dir[0].to_bits(), dir[1].to_bits(), dir[2].to_bits(), t]);
                    if valid {
                        rf[k * 2] = if hit { len.to_bits() } else { (limit as f32).to_bits() };
                        rf[k * 2 + 1] = if hit { (c / 2) * 2 } else { MISS };
                    } else {
                        rf[k * 2] = 0xdead_beef;
                        rf[k * 2 + 1] = 7;
                    }
                }
            }
            let t_oa = texture(&d, w, h, MTLPixelFormat::RGBA32Uint, &oa, 4);
            let t_rb = texture(&d, w, h, MTLPixelFormat::RGBA32Uint, &rb, 4);
            let t_rf = texture(&d, w, h, MTLPixelFormat::RG32Uint, &rf, 2);
            let run = |label: &str, mode: &str| -> Probe {
                let dir = root.join(label);
                std::fs::create_dir(&dir).unwrap();
                let mut p = Probe::new(&d, [w, h], &dir, &msl, mode);
                assert!(p.inner.is_some(), "{label}: probe disabled, see q03_error.txt");
                let cb = q.new_command_buffer();
                p.encode(cb, [&t_oa, &t_rb, &t_rf], &city);
                cb.commit();
                cb.wait_until_completed();
                assert_eq!(cb.status(), MTLCommandBufferStatus::Completed, "{label}");
                p.report(0);
                p
            };
            let tol = "tol=0.0001";
            let mut sigs = Vec::new();
            // Q03 runs (unchanged) plus the QX03 ladder (A16, Ac in the same comparison).
            for (label, mode, overflow) in [
                ("selftest", format!("selftest,{tol}"), true),
                ("full", format!("all,cap=256,{tol}"), false),
                ("fallback", format!("all,cap=0,{tol}"), true),
                ("nosplit", format!("all,cap=17,split=0,tg=32,{tol}"), true),
                ("ladder", format!("ladder,{tol}"), false),
                ("ladder-cap3", format!("ladder,cap=3,{tol}"), true),
                ("ladder-tg256", format!("ladder,cap=40,tg=256,{tol}"), true),
                ("ladder-tg32", format!("ladder,tg=32,{tol}"), false),
            ] {
                let p = run(label, &mode);
                for (name, s) in p.stats() {
                    eprintln!("{label} {name}: valid={} lost={} dup={} oob={} dist={} id={} queued={} overflow={} maxb={}",
                        s[S_VALID], s[S_LOST], s[S_DUP], s[S_OOB], s[S_DIST_TOL], s[S_ID_TIE] + s[S_ID_OTHER], s[S_QUEUED], s[S_OVERFLOW], s[S_MAX_BATCH]);
                    assert!(s[S_VALID] > 0);
                    assert_eq!(s[S_WRITTEN], s[S_VALID], "{label} {name}");
                    for idx in [S_LOST, S_DUP, S_SPURIOUS, S_OOB, S_DIST_TOL, S_HITMISS, S_ID_TIE, S_ID_OTHER] {
                        assert_eq!(s[idx], 0, "{label} {name} stat {idx}");
                    }
                    assert!(s[S_REF_HITS] > 0 && s[S_NARROW] > 0);
                    if matches!(name, "A'" | "B" | "C") {
                        assert_eq!(s[S_QUEUED] + s[S_OVERFLOW], s[S_VALID], "{label} {name}");
                        assert_eq!(s[S_OVERFLOW] > 0, overflow, "{label} {name}");
                    }
                    sigs.push((s[S_SIG0], s[S_SIG1]));
                }
                if label.starts_with("ladder") {
                    let audit = csv(&root.join(label).join("qx03_audit.csv"));
                    assert_eq!(audit.len(), 3, "{label}: A', B, C audited");
                    for row in &audit {
                        assert_eq!(row["pass"], "1", "{label} audit {}", row["variant"]);
                        assert_eq!(row["bad_slot"], "0");
                        assert_eq!(row["count_mismatch_batches"], "0");
                        match row["variant"].as_str() {
                            "A'" => assert_eq!(row["reordered_orig_batches"], "0"),
                            _ => assert_eq!(row["order_exercised"], "yes", "{label} {}", row["variant"]),
                        }
                        if overflow {
                            assert_ne!(row["overflow"], "0", "{label}: overflow audited");
                        }
                    }
                }
            }
            assert!(sigs.windows(2).all(|p| p[0] == p[1]), "variants disagree");
            for (inject, idx) in [("dup", S_DUP), ("lost", S_LOST), ("oob", S_OOB)] {
                let p = run(&format!("inject-{inject}"), &format!("B,verify,cap=64,inject={inject},{tol}"));
                let s = p.stats()[0].1;
                assert!(s[idx] > 0, "inject {inject} not detected");
            }
            // Performance arms: every timed row ok (empty may be invalid by design).
            for (label, mode) in [
                ("perf-A", "A"),
                ("perf-A16", "A16"),
                ("perf-Ac", "Ac"),
                ("perf-Ac-tg256", "Ac_tg256"),
                ("perf-Ap", "A'"),
                ("perf-B", "B"),
                ("perf-C", "C"),
                ("perf-empty", "empty"),
                ("perf-null", "null"),
                ("perf-C-cap32", "C,cap=32"),
            ] {
                let _ = run(label, mode);
                let rows = csv(&root.join(label).join("q03_timing.csv"));
                assert!(!rows.is_empty(), "{label} has no timing rows");
                if mode != "empty" {
                    assert!(rows.iter().all(|r| r["status"] == "ok"), "{label}: timing not ok");
                }
            }
            // Sentinel and audit on the performance PSO (outside timing).
            for (label, mode, queued) in [
                ("sent-A", "A_sent1", false),
                ("sent-A16", "A16_sent1_census", false),
                ("sent-Ac", "Ac_sent1", false),
                ("sent-Ap", "Ap_sent1", true),
                ("sent-B", "B_sent1", true),
                ("sent-C", "C_sent1_cap32", true),
            ] {
                let _ = run(label, mode);
                let timing = csv(&root.join(label).join("q03_timing.csv"));
                assert!(timing.iter().all(|r| r["status"] == "ok" && r["arm"] == "performance"), "{label}");
                let check = csv(&root.join(label).join("qx03_check.csv"));
                assert_eq!(check.len(), 1, "{label}");
                assert_eq!(check[0]["kind"], "sentinel");
                assert_eq!(check[0]["pass"], "1", "{label}: sentinel");
                assert_ne!(check[0]["valid"], "0");
                if queued {
                    let audit = csv(&root.join(label).join("qx03_audit.csv"));
                    assert_eq!(audit.len(), 1, "{label}");
                    assert_eq!(audit[0]["pass"], "1", "{label}: audit");
                }
            }
            let _ = run("census-B", "B_census");
            let census = csv(&root.join("census-B").join("qx03_check.csv"));
            assert!(census.len() == 1 && census[0]["kind"] == "census" && census[0]["pass"] == "n/a");
            // Negative controls: the detectors must count exactly what was injected.
            let _ = run("neg-spoil", "Ac_sent1_spoil");
            let c = csv(&root.join("neg-spoil").join("qx03_check.csv"));
            assert!(c[0]["detected"] == "yes" && c[0]["pass"] == "0" && c[0]["arm"] == "negctl", "spoil");
            for (label, mode) in [("neg-swap", "B_sent1_swap"), ("neg-swap-verify", "C_verify_swap")] {
                let _ = run(label, mode);
                let a = csv(&root.join(label).join("qx03_audit.csv"));
                assert!(a[0]["detected"] == "yes" && a[0]["pass"] == "0", "{label}");
            }
            let c = csv(&root.join("neg-swap").join("qx03_check.csv"));
            assert_eq!(c[0]["pass"], "1", "swap after the drain must not change results");
        });
    }
}
