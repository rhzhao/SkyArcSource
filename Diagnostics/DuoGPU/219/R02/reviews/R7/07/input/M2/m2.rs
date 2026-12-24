//! 07/M2 R7 host side of the solar219 certificate. Dev copy only, never the
//! public package. Static source: not compiled, not run.
//!
//! R7: MAGIC_ROWS end to end (`--solar07-rows` -> COL_ROWS in the S6 versioned
//! ticket and P2 `Solar::new*`, P2/S6 ABI cross-checks, `checked_binding_abi` /
//! `checked_binding_header_abi`, control `version = pair ABI`); P2 runs and S1
//! day projection behind their own switches; P2 fallback ladder, one new
//! Tracker + Solar per step; per-feature run-time withdrawal (`Slot::withdraw`);
//! C02 blocks always supplied (218 preset directions), never None; S6
//! `route_light` per frame (actual gain bits against the versioned ticket).
//!
//! M2 only aggregates; every step belongs to its owner:
//!   S6 `new_snapshot` / `Tracker::begin[_with_columns]` (epoch issued by S6,
//!   input 0) -> P2 `Solar::build` (S1/S2/S3 strips, budget, bounded scratch;
//!   whole-pool backend by default, optional mirrorless `new_direct`) -> P2
//!   `activate(verify = S6 publish)` -> per command buffer: P2 `acquire(serial)`
//!   + S6 `route` + `checked_binding` (optional low-cost `checked_binding_header`,
//!   optional three-pass `route_scene`) -> one frozen `Frame07` for every pass
//!   -> P2 `complete(serial)` once the command buffer is done or abandoned.
//! Cancel (background, map switch, GPU error) -> optional re-activation: a
//! background rebuild under a new S6 epoch, activated at a frame boundary.
//! M2 has no stamp counter, never reads GPU memory back and never derives a
//! stamp from the table.
//!
//! Impact boundary: only the single `city_query` inside `town_sun` (city sun
//! direct visibility) of the hardware / daylight / clear_dusk libraries. Tree
//! shadow, sky, ambient, bounce, lamps, fire, explosions, lightning, moving
//! lights and every other ray query keep their own paths. Main view, mirror,
//! reflection probes, off-screen receivers and shadow receivers read one
//! {AS, blocks, DIR, POOL} generation selected once per command buffer.
//!
//! Fallbacks to the original hardware query (same image): mode off, lab218 arm
//! not A, RT unavailable, any S6 / P2 refusal, activation-time binding None
//! (no pair, original library), variant compile failure (original library),
//! per frame: P2 not certified, capacity mismatch, S6 route not UseTable or
//! binding None, pass split, sun not bit-equal, bit gates, revoked.
use super::dirty::{self, Frame, Inputs, Inventory, Key, Projection, Resource, Route, Tracker};
use super::layout::{self, Policy, View, FLAG_LOWER, FLAG_UPPER, V};
use super::admit07;
use super::light07;
use super::m2core::{self as core, Bound, Config, Control, Env, Lib, Run, Source};
use super::m2core::{CONTROL_SLOT, DAY, DIR_SLOT, DUSK, POOL_SLOT};
use super::upload::{self, Activate, Backend, DirectGrant, GpuMem, Grant, Live, Outcome, Scope, SharedScratch, Solar};
use metal::RenderCommandEncoderRef;
use metal::{Buffer, BufferRef, CommandBuffer, CommandBufferRef, DeviceRef, MTLCommandBufferStatus};
use std::cell::Cell;
use std::collections::VecDeque;
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, OnceLock};

/// P1 suggested cap per profile (8.25 MiB); pages beyond it keep coarse bounds only.
const PAGE_CAP: u32 = 16384;
/// Build recipe identity for S6 `Inputs::algorithm` (job 07, recipe 5 in the
/// top 16 bits). Mixed in below: assembly options `S07_ASSEMBLY` (bits 16..39),
/// columns (bits 8..15), backend actually used (bit 1: direct) and fused
/// projection (bit 0); changing any of them forces a full rebuild (S2–S6 R5).
const ALGORITHM: u64 = 0x0705 << 48;
const _: () = assert!(
    core::COL_NEAR == layout::COL_NEAR
        && core::COL_AUX_EMPTY == layout::COL_AUX_EMPTY
        && core::COL_AUX_COVER == layout::COL_AUX_COVER
        && core::COL_SUPER == layout::COL_SUPER
        && core::COL_ROWS == layout::COL_ROWS
        && core::ABI_BASE == layout::MAGIC
        && core::ABI_ROWS == layout::MAGIC_ROWS
        && core::PAGE_WORDS as usize == layout::PAGE_WORDS
        && core::MIN_DIR_WORDS as usize == layout::HEAD_WORDS
);

static CONFIG: OnceLock<Config> = OnceLock::new();
thread_local! {
    // Activated periods for the Scene being built on this loader thread.
    static LOADER: Cell<u32> = const { Cell::new(0) };
}

pub(crate) fn init(args: &[String], arm_a: bool) {
    let get = |n: &str| std::env::var(n).ok();
    let v: Vec<Option<String>> = [
        "SKYARC_SOLAR07",
        "SKYARC_SOLAR07_COLUMNS",
        "SKYARC_SOLAR07_ACTIVE",
        "SKYARC_SOLAR07_SHARE",
        "SKYARC_SOLAR07_FUSED",
        "SKYARC_SOLAR07_ANISO",
        "SKYARC_SOLAR07_DIRECT",
        "SKYARC_SOLAR07_HEADER",
        "SKYARC_SOLAR07_REACTIVATE",
        "SKYARC_SOLAR07_PASSES",
        "SKYARC_SOLAR07_ADMIT",
        "SKYARC_SOLAR07_ROWS",
        "SKYARC_SOLAR07_RUNS",
        "SKYARC_SOLAR07_DAYPROJ",
    ]
    .iter()
    .map(|n| get(n))
    .collect();
    let env = Env {
        mode: v[0].as_deref(),
        columns: v[1].as_deref(),
        active: v[2].as_deref(),
        share: v[3].as_deref(),
        fused: v[4].as_deref(),
        aniso: v[5].as_deref(),
        direct: v[6].as_deref(),
        header: v[7].as_deref(),
        reactivate: v[8].as_deref(),
        passes: v[9].as_deref(),
        admit: v[10].as_deref(),
        rows: v[11].as_deref(),
        runs: v[12].as_deref(),
        dayproj: v[13].as_deref(),
    };
    let cfg = *CONFIG.get_or_init(|| Config::from_args(args, &env, arm_a));
    if cfg != Config::default() {
        eprintln!("SkyArc 07 solar219 {cfg:?}");
    }
}
/// R7: requested configuration minus the features withdrawn so far.
fn config() -> Config {
    CONFIG.get().copied().unwrap_or_default().without(WITHDRAWN.load(Ordering::Acquire))
}

/// R7 run-time withdrawal (sticky, process-wide, one bit per feature).
static WITHDRAWN: AtomicU32 = AtomicU32::new(0);

/// R7 features a host can withdraw one by one (`Slot::withdraw`).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Feature {
    /// MAGIC_ROWS (COL_ROWS): affected pairs fall back; rebuilt on base ABI.
    Rows,
    /// P2 contiguous pages.
    Runs,
    /// S1 two-stage day projection.
    DayProj,
    /// Direct backend (whole-pool backend next time).
    Direct,
    /// C02 issue/bind (S6 route_scene / route_light only).
    Admit,
}
impl Feature {
    fn bit(self) -> u32 {
        match self {
            Feature::Rows => core::F_ROWS,
            Feature::Runs => core::F_RUNS,
            Feature::DayProj => core::F_DAYPROJ,
            Feature::Direct => core::F_DIRECT,
            Feature::Admit => core::F_ADMIT,
        }
    }
}

/// RAII loader mask (N07-10.3): restored on every exit from `Scene::build`.
pub(crate) struct LoaderMask {
    prev: u32,
}
impl LoaderMask {
    pub(crate) fn set(mask: u32) -> LoaderMask {
        LoaderMask { prev: LOADER.with(|c| c.replace(mask)) }
    }
}
impl Drop for LoaderMask {
    fn drop(&mut self) {
        LOADER.with(|c| c.set(self.prev));
    }
}

/// Library source for this scene: original, 07 variant or 07 split variant.
pub(crate) fn pick(lib: Lib, variant: &'static str, split: &'static str, original: &'static str) -> &'static str {
    match core::source(config().mode, lib, LOADER.with(Cell::get)) {
        Source::Original => original,
        Source::Variant => variant,
        Source::Split => split,
    }
}
pub(crate) fn compile_failed(lib: Lib, e: &str) {
    eprintln!("SkyArc 07 {lib:?} variant failed, original hardware RT kept: {e}");
}

/// Shared Metal buffer for P2 (wiring.md §1). P2 only writes through `ptr`.
pub(crate) struct Mem(Buffer);
// SAFETY: Metal buffers are thread-safe handles; P2 serialises all writes.
unsafe impl Send for Mem {}
unsafe impl Sync for Mem {}
impl GpuMem for Mem {
    fn len(&self) -> usize {
        self.0.length() as usize
    }
    fn ptr(&self) -> *mut u8 {
        self.0.contents().cast()
    }
}


/// Why a frame uses the table or the original query, recorded with the
/// generation (snapshot, epoch) it belongs to (JM-R2-03).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Reason {
    Table,
    NoLivePair,
    NotCertified,
    Capacity,
    Route(Route),
    /// S6 route_scene refused the three passes of this frame (R5, optional).
    Passes(Route),
    /// C02 admit07::bind refused this frame (R6, optional).
    Admit(light07::Route),
    Refused,
    Gate,
    /// cancel / invalidate_before; re-activation pending, impossible or off.
    Revoked,
    /// R7: P2 Bound.abi differs from the pair ABI or is not assembled.
    Abi,
}

/// The frozen per-command-buffer selection; every pass binds this one value.
#[derive(Clone)]
pub(crate) struct Frame07 {
    dir: Buffer,
    pool: Buffer,
    control: Control,
    reason: Reason,
    /// (snapshot, epoch) of the pair this frame is bound to.
    stamp: [u32; 2],
}
impl Frame07 {
    fn bind(&self, enc: &RenderCommandEncoderRef) {
        enc.set_fragment_buffer(DIR_SLOT, Some(&self.dir), 0);
        enc.set_fragment_buffer(POOL_SLOT, Some(&self.pool), 0);
        let c = &self.control;
        enc.set_fragment_bytes(CONTROL_SLOT, std::mem::size_of::<Control>() as u64, (c as *const Control).cast());
    }
}

/// S6 binding memo: valid while the bound ticket and both real lengths are
/// unchanged and the tracker was not touched (reset on cancel / activation).
type Memo = (layout::Ticket, u32, u32, Option<[u32; 4]>);
type Shared = Arc<Mutex<Solar<Mem, Key>>>;
/// R6: same-source producer of the actual AS point stream for a recovery
/// (S6 `with_rebuilt_points`). It must return the REAL stamp of what it
/// rebuilt; the Vec lives only for the duration of the build callback. 218
/// has no such producer, so without one a cancelled table stays on A until
/// the next scene build. Nothing is retained between builds (no 209 MB).
pub(crate) type PointSource = Arc<dyn Fn() -> Result<(dirty::AsStamp, Vec<[f32; 3]>), dirty::Error> + Send + Sync>;

fn lock_solar(s: &Shared) -> MutexGuard<'_, Solar<Mem, Key>> {
    s.lock().unwrap_or_else(|e| e.into_inner())
}

/// Host re-activation state (`--solar07-reactivate`).
enum Rebuild {
    /// Background P2 build under the new S6 plan (new epoch), inside S6
    /// `with_rebuilt_points` (Err: no same-generation point stream).
    Running { plan: Arc<dirty::Plan>, handle: std::thread::JoinHandle<Result<Outcome, dirty::Error>> },
    /// Staged but the ring was full at the last frame boundary: retry.
    Staged { plan: Arc<dirty::Plan> },
}

/// P2 activation for the backend actually in use. Whole: S6 `tracker.publish`
/// inside P2's verify. Direct: P2 `activate_direct`, whose last step is S6
/// `ledger.publish` (never combined with `tracker.publish`).
fn activate(sol: &mut Solar<Mem, Key>, tracker: &mut Tracker, plan: &dirty::Plan, frame: &Frame) -> Activate {
    match sol.backend() {
        Backend::Whole => sol.activate(plan.layout_ticket(), |dir, words| tracker.publish(plan, frame, dir, words).is_ok()),
        Backend::Direct => sol.activate_direct(tracker, frame),
    }
}

struct Pair {
    period: u32,
    sun: [u32; 3],
    key: Key,
    frame: Frame,
    solar: Shared,
    tracker: Tracker,
    /// Activation-time real pair: bound with flags 0 if acquire ever fails.
    dir: Buffer,
    pool: Buffer,
    memo: Option<Memo>,
    /// Per pair: cancelled or invalidated and not re-activated yet.
    revoked: bool,
    // Inputs needed to issue a new S6 plan for the same scene (re-activation).
    request: Key,
    view: View,
    columns: u32,
    schedule: upload::Plan,
    rebuild: Option<Rebuild>,
    /// R6: C02 admit07 record from before the ticket (`--solar07-admit`).
    admitted: Option<admit07::Ticketed>,
    /// R7: DIR ABI fixed at construction (P2 `Solar::abi`, S6 `abi_for_columns`);
    /// written to the control block only after every check of the frame passed.
    abi: u32,
    /// R7: S6 versioned-ticket dependencies, reused for every re-issue.
    deps: dirty::Dependencies,
    /// R7: C02 blocks projection directions (218 presets), always Some.
    blocks: admit07::BlocksDirs,
    /// R7: ladder step this pair was built with (withdrawal targets).
    attempt: core::Attempt,
}

struct Inner {
    pairs: Vec<Pair>,
    /// Registered command buffers, oldest first; None = abandoned (no drawable).
    inflight: VecDeque<(u64, Option<CommandBuffer>)>,
    serial: u64,
    current: Option<Frame07>,
    /// Last logged (reason, stamp): transitions only, never per frame.
    last: Option<(Reason, [u32; 2])>,
    /// R6: stamp of the actual AS this Slot's tables were built from.
    stamp: Option<dirty::AsStamp>,
    /// R6: optional same-source point producer (none in 218).
    source: Option<PointSource>,
}

/// One per `Trace`, i.e. per immutable city AS.
pub(crate) struct Slot {
    inner: Mutex<Inner>,
    mask: u32,
}

/// 218 preset gain and TimeOfDay index for a table period (use_daylight).
fn preset(period: u32) -> (f32, u32) {
    if period == DAY {
        (1.0, crate::period::TimeOfDay::Day as u32)
    } else {
        (0.24, crate::period::TimeOfDay::Dusk as u32)
    }
}

impl Slot {
    fn lock(&self) -> MutexGuard<'_, Inner> {
        // A poisoned lock still holds consistent bookkeeping; never drop a binding.
        self.inner.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// `points` is the freshly concatenated shared vertex buffer that the city
    /// AS is built from next, `total` triangles in AS primitive order. The
    /// points are only borrowed for this call (S6 `with_as_points` when the
    /// recovery family is on); nothing is retained.
    pub(crate) fn build(d: &DeviceRef, points: &BufferRef, total: usize) -> Slot {
        let empty = |pairs: Vec<Pair>, stamp: Option<dirty::AsStamp>| {
            let mask = pairs.iter().fold(0, |a, p| a | p.period);
            let stamp = if pairs.is_empty() { None } else { stamp };
            Slot {
                inner: Mutex::new(Inner {
                    pairs,
                    inflight: VecDeque::new(),
                    serial: 0,
                    current: None,
                    last: None,
                    stamp,
                    source: None,
                }),
                mask,
            }
        };
        let cfg = config();
        if cfg.mode == core::Mode::Off {
            return empty(Vec::new(), None);
        }
        let Some(bytes) = total.checked_mul(36) else {
            return empty(Vec::new(), None);
        };
        if total == 0 || points.length() != bytes as u64 || points.contents().is_null() {
            eprintln!("SkyArc 07 table skipped: point buffer does not match the AS input");
            return empty(Vec::new(), None);
        }
        // One scene snapshot from S6 for this Scene::build, shared by day/dusk.
        let snapshot = match dirty::new_snapshot() {
            Ok(s) => s,
            Err(e) => {
                eprintln!("SkyArc 07 no snapshot ({e:?}), original hardware RT");
                return empty(Vec::new(), None);
            }
        };
        // S6 R6: the actual AS producer registers what it built; for 218 that is
        // this snapshot, the city stream version (= snapshot), the 07 resource
        // and the triangle count.
        let stamp = dirty::AsStamp {
            snapshot,
            city: u64::from(snapshot),
            resource: Resource { id: 0x07, version: 1 },
            triangles: total,
        };
        // SAFETY. Shared storage, written once by `concatenate`, no GPU user yet;
        // the AS build that follows reads the same immutable bytes.
        let tris = unsafe { std::slice::from_raw_parts(points.contents().cast::<V>(), total * 3) };
        let shared = cfg.share.then(|| Arc::new(Mutex::new(SharedScratch::default())));
        use crate::period::TimeOfDay;
        let mut pairs = Vec::new();
        for period in dirty::profile_order(cfg.active.unwrap_or(DAY), cfg.active.is_some()) {
            if cfg.mode.periods() & period == 0 {
                continue;
            }
            let time = if period == DAY { TimeOfDay::Day } else { TimeOfDay::Dusk };
            let start = std::time::Instant::now();
            match build_pair(d, tris, period, time.sun().to_array(), snapshot, stamp, &cfg, shared.clone()) {
                Ok(p) => {
                    eprintln!("SkyArc 07 {time:?} active snapshot={snapshot} in {:?}", start.elapsed());
                    pairs.push(p);
                }
                Err(e) => eprintln!("SkyArc 07 {time:?} table unavailable, original hardware RT: {e}"),
            }
        }
        empty(pairs, Some(stamp))
    }

    /// R6: register a same-source producer of the actual AS point stream for
    /// recoveries (C03 / C05 / scene owner). No caller in 218.
    #[allow(dead_code)]
    pub(crate) fn set_point_source(&self, source: PointSource) {
        self.lock().source = Some(source);
    }


    /// Periods with an activated pair accepted by S6 (variant libraries gate).
    pub(crate) fn mask(&self) -> u32 {
        self.mask
    }

    /// Map switch, background, device / resource / GPU submission error (S6:
    /// `tracker.cancel()`). Flags drop to 0 from the next frame; the frame
    /// already frozen keeps its value. Any running rebuild is cancelled too.
    /// R7: withdraw one feature, sticky for the process. Pairs built with it
    /// are revoked now (flags 0, original query) and are never re-activated
    /// with it; the next Scene::build uses the reduced ladder. Every other
    /// feature and every other pair keeps running.
    pub(crate) fn withdraw(&self, f: Feature) {
        let bit = f.bit();
        let before = WITHDRAWN.fetch_or(bit, Ordering::AcqRel);
        let mut s = self.lock();
        let mut hit = false;
        for p in &mut s.pairs {
            if core::uses(p.attempt, bit) && !p.revoked {
                p.revoked = true;
                p.tracker.cancel();
                p.memo = None;
                hit = true;
            }
        }
        if hit {
            release(&mut s);
        }
        if before & bit == 0 {
            eprintln!("SkyArc 07 withdrawn {f:?}; affected pairs on original hardware RT until the next scene build");
        }
    }
    /// Features still requested after withdrawal (diagnostics).
    pub(crate) fn features(&self) -> u32 {
        config().features()
    }

    pub(crate) fn cancel(&self, why: &str) {
        let mut s = self.lock();
        let mut first = false;
        for p in &mut s.pairs {
            first |= !p.revoked;
            p.revoked = true;
            p.tracker.cancel();
            p.memo = None;
        }
        release(&mut s);
        if first {
            let next = if config().reactivate { "re-activation on resume" } else { "until the next scene build" };
            eprintln!("SkyArc 07 cancelled ({why}); original hardware RT, {next}");
        }
    }

    /// Inter-frame edit: a confirmed new scene number whose inputs are not
    /// complete yet (S6 `invalidate_before`). No caller in 218 (no editor).
    #[allow(dead_code)]
    pub(crate) fn invalidate_before(&self, snapshot: u32) {
        let mut s = self.lock();
        for p in &mut s.pairs {
            if let Err(e) = p.tracker.invalidate_before(snapshot) {
                eprintln!("SkyArc 07 invalidate_before({snapshot}) refused: {e:?}");
            }
            p.revoked = true;
            p.memo = None;
        }
    }

    /// Host re-activation after a cancel (default off): a full rebuild of the
    /// same scene under a new S6 epoch on a background thread, fed ONLY by the
    /// same-generation AS point stream obtained through S6 `with_rebuilt_points`
    /// from a registered producer. Without a producer (218), stay on A until
    /// the next scene build. Nothing is bound until a frame boundary activates
    /// it through S6 publish.
    pub(crate) fn resume(&self) {
        if !config().reactivate {
            return;
        }
        let mut s = self.lock();
        let (Some(stamp), Some(source)) = (s.stamp, s.source.clone()) else {
            if s.pairs.iter().any(|p| p.revoked) {
                eprintln!("SkyArc 07 no same-generation AS point stream; original hardware RT until scene rebuild");
            }
            return;
        };
        let withdrawn = WITHDRAWN.load(Ordering::Acquire);
        for p in &mut s.pairs {
            // A pair built with a withdrawn feature is not rebuilt with it (same
            // Solar / ABI / backend); it waits for the next scene build.
            if !p.revoked || p.rebuild.is_some() || core::uses(p.attempt, withdrawn) {
                continue;
            }
            match start_rebuild(p, stamp, source.clone()) {
                Ok(r) => p.rebuild = Some(r),
                Err(e) => eprintln!("SkyArc 07 re-activation not started: {e}"),
            }
        }
    }

    /// Completion-side reclamation outside frame begin (every Renderer::poll).
    pub(crate) fn poll(&self) {
        let mut s = self.lock();
        release(&mut s);
    }

    /// Once per command buffer, after `u` is final and before the first pass.
    /// `period` is the frame's actual 218 TimeOfDay index (C02 bind).
    pub(crate) fn begin(&self, sun: &[f32; 4], optics: f32, period: u32, cmd: &CommandBufferRef) {
        let mut guard = self.lock();
        let s = &mut *guard;
        release(s);
        // Frame boundary: a finished re-activation may become live here.
        for p in &mut s.pairs {
            settle(p);
        }
        if s.pairs.is_empty() {
            s.current = None;
            return;
        }
        s.serial += 1;
        let serial = s.serial;
        s.inflight.push_back((serial, Some(cmd.to_owned())));
        let cfg = config();
        let Some(i) = core::choose(s.pairs.iter().map(|p| p.sun), *sun) else {
            s.current = None;
            return;
        };
        let p = &mut s.pairs[i];
        let solar = p.solar.clone();
        let mut sol = lock_solar(&solar);
        let frame = match sol.acquire(serial, p.frame.acceleration) {
            Some(b) => {
                // S6 R7: the light route also checks the actual gain bits
                // against the versioned ticket (sun_w), AS and blocks generation.
                let route = p.tracker.route_light(&p.frame, &frame_gen(p, b.ticket, sun, optics));
                // R7: the ABI the shader will be told must be the pair ABI and
                // assembled; never taken from the DIR.
                let abi_good = b.abi == p.abi && core::abi_ok(b.abi, p.columns, super::S07_ROW_MASK);
                let real_dir = u32::try_from(b.dir.len() / 4).unwrap_or(0);
                let real_pool = u32::try_from(b.pool.len() / 4).unwrap_or(0);
                let capacity = real_dir >= b.dir_words
                    && real_pool >= b.pool_words
                    && core::capacity_ok(PAGE_CAP, b.pool_logical_words, b.pool_words, b.cpu.words.len(), b.dir_words);
                let blocked = if !(b.certified && b.key == p.key) {
                    Some(Reason::NotCertified)
                } else if !capacity {
                    Some(Reason::Capacity)
                } else if !abi_good {
                    Some(Reason::Abi)
                } else if route != Route::UseTable {
                    Some(Reason::Route(route))
                } else {
                    None
                };
                let cached: Option<Memo> =
                    p.memo.filter(|m| m.0 == b.ticket && m.1 == b.dir_words && m.2 == b.pool_words);
                let binding = if blocked.is_some() {
                    None
                } else if let Some(m) = cached {
                    m.3
                } else {
                    let r = if cfg.header {
                        // Low-cost entry: the 32-word header of the CPU copy
                        // (capacity_ok guarantees at least HEAD_WORDS words).
                        let head = &b.cpu.words[..layout::HEAD_WORDS];
                        p.tracker.checked_binding_header_abi(&p.frame, b.key, head, b.dir_words, b.pool_words, p.abi)
                    } else {
                        p.tracker.checked_binding_abi(&p.frame, b.key, b.cpu, b.dir_words, b.pool_words, p.abi)
                    };
                    let r = r.filter(|f| core::valid_frame(*f));
                    p.memo = Some((b.ticket, b.dir_words, b.pool_words, r));
                    r
                };
                // Three passes, one ticket: every bind_rays of this command
                // buffer binds this frozen value; S6 route_scene re-checks it.
                let split = if cfg.passes && binding.is_some() {
                    let r = passes(p, b.ticket, sun, optics);
                    (r != Route::UseTable).then_some(r)
                } else {
                    None
                };
                let binding = if split.is_some() { None } else { binding };
                // R6: C02 binding checkpoint (period, continuous direction,
                // intensity, horizon, main + mirror passes), only Table may set flags.
                let admit = match (&p.admitted, binding) {
                    (Some(t), Some(_)) if cfg.admit => {
                        let r = admit_bind(p, t, b.ticket, sun, optics, period);
                        (r != light07::Route::Table).then_some(r)
                    }
                    _ => None,
                };
                let binding = if admit.is_some() { None } else { binding };
                let bound = Bound { sun: p.sun, period: p.period, binding, abi: if abi_good { p.abi } else { 0 } };
                let control = core::control(cfg.mode, p.revoked, &bound, *sun, optics);
                let reason = match (blocked, split, admit, binding, control.flags) {
                    _ if p.revoked => Reason::Revoked,
                    (Some(r), _, _, _, _) => r,
                    (None, Some(r), _, _, _) => Reason::Passes(r),
                    (None, None, Some(r), _, _) => Reason::Admit(r),
                    (None, None, None, None, _) => Reason::Refused,
                    (None, None, None, Some(_), 0) => Reason::Gate,
                    _ => Reason::Table,
                };
                Frame07 {
                    dir: b.dir.0.clone(),
                    pool: b.pool.0.clone(),
                    control,
                    reason,
                    stamp: [b.ticket.snapshot, b.ticket.epoch],
                }
            }
            None => Frame07 {
                dir: p.dir.clone(),
                pool: p.pool.clone(),
                control: Control { version: core::ABI_BASE, ..Control::default() },
                reason: Reason::NoLivePair,
                stamp: [p.key.snapshot, p.key.epoch],
            },
        };
        drop(sol);
        let now = (frame.reason, frame.stamp);
        if s.last != Some(now) {
            // Transition log only (not per frame, not on the timing path).
            eprintln!("SkyArc 07 frame route {:?} snapshot={} epoch={}", now.0, now.1[0], now.1[1]);
            s.last = Some(now);
        }
        s.current = Some(frame);
    }

    /// Same encoder, same call as the AS binding (scene.rs `bind_rays`):
    /// binds the frame frozen by `begin`, never a new selection.
    pub(crate) fn bind(&self, enc: &RenderCommandEncoderRef) {
        if let Some(f) = self.lock().current.as_ref() {
            f.bind(enc);
        }
    }

    /// The command buffer will never be committed (no drawable).
    pub(crate) fn abandon(&self, cmd: &CommandBufferRef) {
        let mut guard = self.lock();
        let s = &mut *guard;
        let target: *const CommandBufferRef = cmd;
        for entry in s.inflight.iter_mut() {
            if entry.1.as_ref().is_some_and(|c| std::ptr::eq(&**c as *const CommandBufferRef, target)) {
                entry.1 = None;
            }
        }
        release(s);
    }
}

/// Map switch / scene rebuild drops the old Trace and its Slot: cancel the S6
/// tickets (a running rebuild then stops at its next live check; its thread
/// owns an Arc of the Solar, so nothing is freed under it) and retire what
/// already finished. Frames in flight keep DIR/POOL alive through Metal's
/// retained command-buffer references.
impl Drop for Slot {
    fn drop(&mut self) {
        let s = self.inner.get_mut().unwrap_or_else(|e| e.into_inner());
        for p in &mut s.pairs {
            p.tracker.cancel();
        }
        release(s);
        s.current = None;
    }
}

/// What this frame actually uploads and binds (never read back, never taken
/// from the table header): the input of S6 route_scene and C02 bind.
fn frame_gen(p: &Pair, ticket: layout::Ticket, sun: &[f32; 4], optics: f32) -> light07::FrameGen {
    light07::FrameGen {
        sun: [sun[0], sun[1], sun[2]],
        sun_w: sun[3],
        optics_x: optics,
        publisher: p.frame.key.snapshot,
        accel: p.frame.acceleration,
        blocks: p.frame.blocks,
        dir_snapshot: ticket.snapshot,
        dir_epoch: ticket.epoch,
        ticket_snapshot: p.key.snapshot,
        ticket_epoch: p.key.epoch,
        binding_ok: true,
    }
}

/// Three-pass same-ticket check through S6 `route_scene` (R5, optional).
fn passes(p: &Pair, ticket: layout::Ticket, sun: &[f32; 4], optics: f32) -> Route {
    let gen = frame_gen(p, ticket, sun, optics);
    // Aircraft sunlight, planar reflection, survey / flight: one frozen Frame07.
    let one = light07::PassBind { snapshot: ticket.snapshot, epoch: ticket.epoch };
    let all = [one, one, one];
    let extra = light07::SceneExtra { lights: p.frame.key.snapshot, passes: &all };
    p.tracker.route_scene(&p.frame, &gen, &extra)
}

/// C02 binding checkpoint (R6, optional): the frozen frame against the record
/// made before the ticket. Passes: survey / flight and aircraft sunlight are
/// main-view passes, the planar reflection is the mirror pass; all three bind
/// this one Frame07. Lights / blocks generation: the 218 scene snapshot (one
/// Scene::build); no BlocksDirs is supplied (C02 then skips that check).
fn admit_bind(
    p: &Pair,
    t: &admit07::Ticketed,
    ticket: layout::Ticket,
    sun: &[f32; 4],
    optics: f32,
    period: u32,
) -> light07::Route {
    let one = light07::PassBind { snapshot: ticket.snapshot, epoch: ticket.epoch };
    let passes = [
        (light07::PassKind::Main, one),
        (light07::PassKind::Mirror, one),
        (light07::PassKind::Main, one),
    ];
    let facts = admit07::BindFacts {
        frame: frame_gen(p, ticket, sun, optics),
        period,
        lights: p.frame.key.snapshot,
        blocks: Some(&p.blocks),
        passes: &passes,
    };
    admit07::bind(t, &facts)
}

/// Start a re-activation: new S6 plan (same world / snapshot, new epoch) on
/// this thread, full P2 build on a background thread inside S6
/// `with_rebuilt_points` (the producer's Vec lives only for that callback).
fn start_rebuild(p: &mut Pair, stamp: dirty::AsStamp, source: PointSource) -> Result<Rebuild, String> {
    // S6 R7: start and re-issue go through the same versioned entry with the
    // same dependencies and the real stamp (new epoch, same ABI and backend).
    let plan = Arc::new(
        p.tracker
            .begin_versioned(p.request, p.view, Inventory::default(), &[], p.deps, Some(stamp))
            .map_err(|e| format!("S6 begin_versioned {e:?}"))?,
    );
    if plan.abi() != p.abi || !plan.matches_backend(p.columns, p.attempt.direct, p.attempt.runs) {
        let _ = p.tracker.abort(plan.ticket());
        return Err("S6 re-issue ABI / backend changed".into());
    }
    let (resident, backend) = {
        let sol = lock_solar(&p.solar);
        (sol.resident(), sol.backend())
    };
    let req = match plan.upload(resident) {
        Ok(r) => r,
        Err(e) => {
            let _ = p.tracker.abort(plan.ticket());
            return Err(format!("S6 upload {e:?}"));
        }
    };
    let solar = p.solar.clone();
    let schedule = p.schedule;
    let job_plan = plan.clone();
    let spawned = std::thread::Builder::new().name("solar07-rebuild".into()).spawn(move || {
        let ticket = req.ticket().clone();
        let live: Live = Arc::new(move || ticket.live());
        let scope = req.coarse().map_or(Scope::All, Scope::Coarse);
        let cell: &Mutex<Solar<Mem, Key>> = &solar;
        let direct_plan = job_plan.clone();
        job_plan.with_rebuilt_points(stamp, || source(), |tris| match backend {
            Backend::Whole => {
                let grant = Grant { key: req.key(), ticket: req.layout_ticket(), base: resident, scope, live };
                Solar::build_shared(cell, req.view(), tris, &grant, &schedule, &Policy::default())
            }
            Backend::Direct => {
                let grant = DirectGrant { plan: direct_plan, base: resident, scope, live };
                Solar::build_direct_shared(cell, req.view(), tris, &grant, &schedule, &Policy::default())
            }
        })
    });
    match spawned {
        Ok(handle) => Ok(Rebuild::Running { plan, handle }),
        Err(e) => {
            let _ = p.tracker.abort(plan.ticket());
            Err(format!("spawn {e}"))
        }
    }
}


/// Frame boundary: activate a finished re-activation through S6 publish.
fn settle(p: &mut Pair) {
    let Some(state) = p.rebuild.take() else {
        return;
    };
    let plan = match state {
        Rebuild::Running { plan, handle } => {
            if !handle.is_finished() {
                p.rebuild = Some(Rebuild::Running { plan, handle });
                return;
            }
            match handle.join() {
                Ok(Ok(Outcome::Staged { .. })) => plan,
                other => {
                    let _ = p.tracker.abort(plan.ticket());
                    eprintln!("SkyArc 07 re-activation build failed: {other:?}");
                    return;
                }
            }
        }
        Rebuild::Staged { plan } => plan,
    };
    let frame = Frame { key: plan.key(), ..p.frame };
    let solar = p.solar.clone();
    let mut sol = lock_solar(&solar);
    let outcome = activate(&mut sol, &mut p.tracker, &plan, &frame);
    drop(sol);
    match outcome {
        Activate::Live { .. } => {
            p.key = plan.key();
            p.frame = frame;
            p.memo = None;
            p.revoked = false;
            eprintln!("SkyArc 07 re-activated snapshot={} epoch={}", p.key.snapshot, p.key.epoch);
        }
        Activate::RingBusy => p.rebuild = Some(Rebuild::Staged { plan }),
        other => {
            let _ = p.tracker.abort(plan.ticket());
            eprintln!("SkyArc 07 re-activation refused: {other:?}");
        }
    }
}

/// Release finished frames oldest first; P2 needs an in-order watermark.
fn release(s: &mut Inner) {
    let runs: Vec<Run> = s
        .inflight
        .iter()
        .map(|(_, c)| match c.as_ref().map(|c| c.status()) {
            None | Some(MTLCommandBufferStatus::Completed) | Some(MTLCommandBufferStatus::Error) => Run::Done,
            Some(MTLCommandBufferStatus::NotEnqueued) => Run::Unsent,
            Some(_) => Run::Busy,
        })
        .collect();
    let n = core::releasable(&runs);
    let mut last = None;
    for _ in 0..n {
        last = s.inflight.pop_front().map(|e| e.0);
    }
    if let Some(serial) = last {
        for p in &mut s.pairs {
            lock_solar(&p.solar).complete(serial);
        }
    }
}

fn allocator(d: &DeviceRef) -> Box<dyn Fn(usize) -> Option<Mem> + Send + Sync> {
    let device = d.to_owned();
    Box::new(move |n: usize| super::super::render::shared(&device, n as u64).ok().map(Mem))
}

/// SS07 tier "1": day 2048² @ 2 m, low sun 3072×1024 @ 1 m (or S2 dusk_view),
/// Kovik centroid.
///
/// R7: one pair = the first attempt of the P2 fallback ladder that builds,
/// activates and binds (Direct→Whole, dayproj off, runs off, rows off; then A).
/// Every attempt has its own new Tracker, new Solar and a new S6 ticket (S6 R7:
/// a configuration downgrade never reuses the failed candidate).
fn build_pair(
    d: &DeviceRef,
    tris: &[V],
    period: u32,
    sun: V,
    snapshot: u32,
    stamp: dirty::AsStamp,
    cfg: &Config,
    shared: Option<Arc<Mutex<SharedScratch>>>,
) -> Result<Pair, String> {
    if core::period_of(sun) != Some(period) {
        return Err("preset sun disagrees with the shader period selector".into());
    }
    // C02 R7: blocks direction never assumed. 218 writes the block header .z
    // (sun_bounds) along exactly TimeOfDay::Day.sun() / Dusk.sun(); the raw
    // bits are copied. None: this pair is not built (A), with or without admit.
    use crate::period::TimeOfDay;
    let blocks = admit07::blocks_dirs(TimeOfDay::Day.sun().to_array(), TimeOfDay::Dusk.sun().to_array())
        .ok_or("C02 blocks_dirs: preset directions invalid")?;
    // S3 R5/R7: score_cap reads freshly written pages and runs are whole-build
    // unscored only, so a copy assembled with it never asks for Direct / runs.
    let capped = super::S07_SCORE_CAP;
    if capped && (cfg.direct || cfg.runs) {
        eprintln!("SkyArc 07 direct/runs refused: assembled with S3 score_cap");
    }
    if cfg.rows && !super::S07_ROW_MASK {
        eprintln!("SkyArc 07 rows refused: assembled without s4_row_mask (base ABI)");
    }
    let mut last = String::from("no attempt");
    for a in core::ladder(*cfg, period, super::S07_ROW_MASK, !capped, !capped) {
        match try_pair(d, tris, period, sun, snapshot, stamp, cfg, shared.clone(), a, blocks) {
            Ok(p) => return Ok(p),
            Err(e) => {
                eprintln!("SkyArc 07 attempt {a:?} failed: {e}");
                last = e;
            }
        }
    }
    Err(last)
}

#[allow(clippy::too_many_arguments)]
fn try_pair(
    d: &DeviceRef,
    tris: &[V],
    period: u32,
    sun: V,
    snapshot: u32,
    stamp: dirty::AsStamp,
    cfg: &Config,
    shared: Option<Arc<Mutex<SharedScratch>>>,
    a: core::Attempt,
    blocks: admit07::BlocksDirs,
) -> Result<Pair, String> {
    let (gain, time) = preset(period);
    use sky_world::kovik::{H, W, X, Z};
    let centre = [X as f64 + 8. * (W - 1) as f64, 96., Z as f64 + 8. * (H - 1) as f64];
    let aniso = cfg.aniso && period == DUSK;
    let (view, quality) = if period == DAY {
        (View::new(sun, centre, [2048, 2048], 2.0, 2.0).map_err(|e| format!("view {e:?}"))?, 1u64)
    } else if aniso {
        (super::lower::dusk_view(sun, centre).ok_or("S2 dusk_view")?, 3u64)
    } else {
        (View::new(sun, centre, [3072, 1024], 1.0, 1.0).map_err(|e| format!("view {e:?}"))?, 2u64)
    };
    // P2 R7 runs the S1 projection only for an upper-only table (flags == 2):
    // that attempt proves LIT only (DARK falls to the original query); the next
    // ladder step restores FLAG_LOWER. Otherwise both bounds as in R6.
    let flags = if a.dayproj_mib != 0 { FLAG_UPPER } else { FLAG_UPPER | FLAG_LOWER };
    // MAGIC_ROWS: COL_ROWS in the columns given to S6 (ticket, DIR creation)
    // and to P2 (DirBuf::with_columns, validate_abi), one value for both.
    let columns = core::attempt_columns(*cfg, period, a);
    let abi = core::expect_abi(columns);
    if dirty::abi_for_columns(columns) != abi || (abi == core::ABI_ROWS && layout::MAGIC_ROWS != abi) {
        return Err(format!("ABI disagreement columns={columns:#x}"));
    }
    let mut solar: Solar<Mem, Key> = if a.direct {
        Solar::new_direct(allocator(d), PAGE_CAP, flags, columns).map_err(|e| format!("P2 new_direct {e:?}"))?
    } else {
        Solar::new(allocator(d), PAGE_CAP, flags, columns).map_err(|e| format!("P2 new {e:?}"))?
    };
    if solar.abi() != abi {
        return Err(format!("P2 abi {:#x} != expected {abi:#x}", solar.abi()));
    }
    // Independent P2 switches (P2 R7 §2/§3); P2 itself degrades a request it
    // cannot honour (projection: flags/NEAR/Quad/fused), never refuses the build.
    solar.contiguous_pages(a.runs);
    solar.day_projection(a.dayproj_mib != 0, (a.dayproj_mib as usize) << 20);
    if let Some(s) = shared {
        solar.share_scratch(s);
    }
    let bits = sun.map(f32::to_bits);
    let request = Key {
        inputs: Inputs {
            // id = period, version = real light generation (standalone 218: the
            // scene snapshot). The full three-component sun is in projection.sun.
            light: dirty::solar_light(period, sun, u64::from(snapshot)).map_err(|e| format!("S6 light {e:?}"))?,
            projection: Projection::of(&view).map_err(|e| format!("projection {e:?}"))?,
            resource: Resource { id: 0x07, version: 1 },
            algorithm: ALGORITHM
                | (super::S07_ASSEMBLY & 0xff_ffff) << 16
                | u64::from(columns & 0xff) << 8
                | core::path_bits(cfg.fused, a),
            quality,
            selection: u64::from(PAGE_CAP) | u64::from(flags) << 32,
        },
        world: u64::from(snapshot),
        city: u64::from(snapshot),
        snapshot,
        epoch: 0, // S6 issues the epoch
    };
    // C02 pre-ticket check (`--solar07-admit`), once, before S6 issues a
    // ticket. R7: blocks always Some (C02 R7 rejects None as BlocksUnknown).
    let admitted = if cfg.admit {
        let pre = admit07::Preflight {
            sun,
            sun_w: gain,
            period: time,
            stable_frames: admit07::MIN_STABLE,
            view: Some((view.s, view.uf, view.vf)),
            blocks: Some(&blocks),
        };
        Some(admit07::issue(&pre).map_err(|e| format!("C02 admit {e:?}"))?)
    } else {
        None
    };
    // S6 R7 versioned ticket: directions / casters / receivers are the one
    // frozen 218 Scene (all non-zero), the real uniform gain, the columns
    // (ROWS included), the backend actually used and the runs request.
    let deps = dirty::Dependencies {
        directions: u64::from(snapshot),
        casters: request.city,
        receivers: u64::from(snapshot),
        sun_w: gain.to_bits(),
        columns,
        direct: a.direct,
        runs: a.runs,
    };
    let mut tracker = Tracker::default();
    // 218 has no stable object IDs: always a full build of the final stream.
    let plan = Arc::new(
        tracker
            .begin_versioned(request, view, Inventory::default(), &[], deps, Some(stamp))
            .map_err(|e| format!("S6 begin_versioned {e:?}"))?,
    );
    if plan.abi() != abi || !plan.matches_backend(columns, a.direct, a.runs) {
        let _ = tracker.abort(plan.ticket());
        return Err("S6 plan ABI / backend disagrees with the attempt".into());
    }
    let key = plan.key();
    let resident = solar.resident();
    let req = match plan.upload(resident) {
        Ok(r) => r,
        Err(e) => {
            let _ = tracker.abort(plan.ticket());
            return Err(format!("S6 upload {e:?}"));
        }
    };
    let ticket = req.ticket().clone();
    let live: Live = Arc::new(move || ticket.live());
    let scope = req.coarse().map_or(Scope::All, Scope::Coarse);
    let schedule = upload::Plan { fused: cfg.fused, ..upload::Plan::default() };
    let direct = a.direct;
    let run = |pts: &[V]| {
        if direct {
            let grant = DirectGrant { plan: plan.clone(), base: resident, scope, live };
            solar.build_direct(req.view(), pts, &grant, &schedule, &Policy::default())
        } else {
            let grant = Grant { key: req.key(), ticket: req.layout_ticket(), base: resident, scope, live };
            solar.build(req.view(), pts, &grant, &schedule, &Policy::default())
        }
    };
    // Recovery family on: the same build, but through S6 `with_as_points`, which
    // checks the registered actual AS stamp against the plan key before lending
    // the points to the callback (nothing retained afterwards).
    let built = if cfg.reactivate {
        match plan.with_as_points(stamp, tris, |pts| run(pts)) {
            Ok(o) => o,
            Err(e) => {
                let _ = tracker.abort(plan.ticket());
                return Err(format!("S6 with_as_points {e:?}"));
            }
        }
    } else {
        run(tris)
    };
    match built {
        Outcome::Staged { strips, pages, visits } => {
            eprintln!("SkyArc 07 staged strips={strips} pages={pages} visits={visits:?} attempt={a:?}")
        }
        other => {
            let _ = tracker.abort(plan.ticket());
            return Err(format!("P2 build {other:?}"));
        }
    }
    // 218: AS, geometry, instances, materials, hit table, main, shadow, mirror
    // and the town_sun `blocks` limits all come from this Scene::build.
    let frame = Frame {
        key,
        main: snapshot,
        shadow: snapshot,
        mirror: snapshot,
        geometry: snapshot,
        instances: snapshot,
        materials: snapshot,
        hits: snapshot,
        acceleration: snapshot,
        blocks: snapshot,
    };
    match activate(&mut solar, &mut tracker, &plan, &frame) {
        Activate::Live { .. } => {}
        other => {
            let _ = tracker.abort(plan.ticket());
            return Err(format!("P2 activate {other:?}"));
        }
    }
    let route = tracker.route(&frame);
    let (dir, pool, memo) = {
        let b = solar.acquire(0, frame.acceleration).ok_or("P2 acquire: no live pair")?;
        let capacity =
            core::capacity_ok(PAGE_CAP, b.pool_logical_words, b.pool_words, b.cpu.words.len(), b.dir_words);
        let abi_good = core::abi_ok(b.abi, columns, super::S07_ROW_MASK) && b.abi == abi;
        if !(b.certified && b.key == key && capacity && abi_good && route == Route::UseTable) {
            return Err(format!(
                "not bindable: certified={} capacity={capacity} abi={:#x} route={route:?}",
                b.certified, b.abi
            ));
        }
        let r = tracker
            .checked_binding_abi(&frame, b.key, b.cpu, b.dir_words, b.pool_words, abi)
            .filter(|f| core::valid_frame(*f));
        // N07-R2-01: a pair S6 refuses is never kept, so it never gates a library.
        let Some(f) = r else {
            return Err("S6 checked_binding_abi refused".into());
        };
        (b.dir.0.clone(), b.pool.0.clone(), (b.ticket, b.dir_words, b.pool_words, Some(f)))
    };
    Ok(Pair {
        period,
        sun: bits,
        key,
        frame,
        solar: Arc::new(Mutex::new(solar)),
        tracker,
        dir,
        pool,
        memo: Some(memo),
        revoked: false,
        request,
        view,
        columns,
        schedule,
        rebuild: None,
        admitted,
        abi,
        deps,
        blocks,
        attempt: a,
    })
}
