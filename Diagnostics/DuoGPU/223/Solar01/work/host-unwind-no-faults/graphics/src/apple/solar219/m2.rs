//! 07/M2 R31 host side of the solar219 certificate. Dev copy only, never the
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
//! R8: S6 `begin_paths` + `PathChoice` (key = P2 selected paths, request only
//! recorded) and `confirm_paths(actual)` before every activation; P2 2×2 page
//! order (`--solar07-quad2`, exclusive with runs); dayproj upper-only; C02
//! typed blocks directions and frozen light ticket (`freeze` on activation /
//! uniform change, `frame_check` per frame); withdrawal only from real
//! triggers in `poll` (ABI fault, refused re-activation, path mismatch).
//!
//! R9: publication always needs the C02 frozen effective light (issue at scene
//! configuration, freeze on activation / uniform change, frame_check every
//! frame; main + mirror passes on one ticket), this frame's ABI and S6
//! route_light; `--solar07-admit` / `--solar07-passes` are gone (no longer
//! optional). P2 `request_bits` is the only request encoding. The MSL gate is
//! C02 `l07_site_open` alone (patch.py embeds C02 `site_block`).
//!
//! R10: first build and re-activation are whole builds only; an S6 local
//! grant (coarse ids, empty set included) is aborted, because P2 disables
//! Whole local rebuilds without the S6/P1 cursor seal and 218 has no stable
//! object IDs. Activation still needs confirm_paths(actual) + Activate::Live.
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
// R20b (N07-R7-01): BlocksDirs is the ONE public type of C02 shadow07 (admit07
// only imports it privately); no copy of its fields anywhere.
use super::shadow07;
use super::light07;
use super::m2core::{self as core, Bound, Config, Control, Env, Lib, Run, Source};
use super::m2core::{CONTROL_SLOT, DAY, DIR_SLOT, DUSK, POOL_SLOT};
use super::upload::{self, Activate, Backend, DirectGrant, GpuMem, Grant, Live, Outcome, PageOrder, Scope, SharedScratch, Solar};
use metal::RenderCommandEncoderRef;
use metal::{Buffer, BufferRef, CommandBuffer, CommandBufferRef, DeviceRef, MTLCommandBufferStatus};
use std::cell::Cell;
use std::collections::VecDeque;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, OnceLock};

/// P1 suggested cap per profile (8.25 MiB); pages beyond it keep coarse bounds only.
const PAGE_CAP: u32 = 16384;
/// Build recipe identity for S6 `Inputs::algorithm` (job 07, recipe 5 in the
/// top 16 bits). R8 (S6 PathChoice::algorithm): assembly options
/// `S07_ASSEMBLY` in bits 16..39, columns in 40..47, P2 selected path bits
/// (`Paths::bits`) in 0..15; changing any of them forces a full rebuild.
/// R20: explicit recipe version per S4 lean_page choice (S4 R20 / S6): 0x0710
/// auto, 0x0711 lean, 0x0712 normal. None of them equals 0x0705 / 0x070A or any
/// R18/R19 key (which used 0x070A plus quality bits), so old tables never match.
const ALGORITHM: u64 = (0x0710 | super::S07_LEAN_PAGE as u64) << 48;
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
static PROBE: OnceLock<(bool,bool)> = OnceLock::new();
static PHOTO_CONTROL: OnceLock<u32> = OnceLock::new();
static PHOTO_TRACE: OnceLock<bool> = OnceLock::new();
pub(crate) fn proof_mode() -> (bool,bool) { PROBE.get().copied().unwrap_or_default() }

/// A diagnostic command owns this array until its GPU completion callback.
/// The first 16 counters are main, the second 16 planar. Witnesses follow.
fn diagnostic(cmd: &CommandBufferRef, buf: &BufferRef, serial: u64) -> Option<Buffer> {
    use block2::RcBlock;
    use objc::{msg_send, runtime::Object, sel, sel_impl};
    const N:usize=64;
    let page = super::super::render::buffer(buf.device(), &[0;N*std::mem::size_of::<u32>()])?;
    if page.length() < (N*std::mem::size_of::<u32>()) as u64 {return None;}
    let readback = page.clone();
    let done = RcBlock::new(move |raw: *mut std::ffi::c_void| {
        let status: usize = unsafe { msg_send![raw.cast::<Object>(),status] };
        if status == MTLCommandBufferStatus::Completed as usize {
            // The callback exclusively owns the CPU read. No subsequent GPU writer.
            let words = unsafe { std::slice::from_raw_parts(readback.contents().cast::<u32>(),N) };
            // Same command times as Trial::observe. This matches an individual
            // capture with no reliance on callback order or warm-up counts.
            let gpu_begin: f64 = unsafe { msg_send![raw.cast::<Object>(), GPUStartTime] };
            let gpu_end: f64 = unsafe { msg_send![raw.cast::<Object>(), GPUEndTime] };
            eprintln!("S07GPU serial={serial} status={status} bins={words:?} gpu={gpu_begin:.8},{gpu_end:.8}");
        } else {
            eprintln!("S07GPU failed serial={serial} status={status}");
        }
    });
    unsafe {
        let p: *mut Object = std::ptr::from_ref(&*done).cast_mut().cast();
        let _: () = msg_send![cmd,addCompletedHandler:p];
    }
    Some(page)
}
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
        "SKYARC_SOLAR07_ROWS",
        "SKYARC_SOLAR07_RUNS",
        "SKYARC_SOLAR07_DAYPROJ",
        "SKYARC_SOLAR07_QUAD2",
        "SKYARC_SOLAR07_BUDGET_MIB",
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
        rows: v[9].as_deref(),
        runs: v[10].as_deref(),
        dayproj: v[11].as_deref(),
        quad2: v[12].as_deref(),
        budget: v[13].as_deref(),
    };
    let proof=args.iter().any(|s|s=="--solar07-proof");
    let negative=args.iter().any(|s|s=="--solar07-negative");
    let photos=args.windows(2).any(|a|a[0]=="--duo" && matches!(&*a[1],"photos"|"nora-photos"));
    let permitted=arm_a && (!proof || photos) && (!negative || proof);
    let _=PROBE.set((permitted && proof,permitted && negative));
    let _=PHOTO_TRACE.set(permitted && photos);
    // Do not alter the real visibility. Manipulate ONLY the extra comparison
    // input, or suppress the entire instrumentation block (same probe library).
    let control=if permitted && proof && !negative && photos {
        if args.iter().any(|a|a=="--solar07-canary") {1}
        else if args.iter().any(|a|a=="--solar07-inert") {2}
        else {0}
    } else {0};
    let _=PHOTO_CONTROL.set(control);
    let cfg = *CONFIG.get_or_init(|| Config::from_args(args, &env, permitted));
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
    // R14: a library whose 07 variant failed to compile once is the A library
    // from then on (every later Scene build), not a retry of the variant.
    if VARIANT_FAILED.load(Ordering::Acquire) & lib_bit(lib) != 0 {
        return original;
    }
    match core::source(config().mode, lib, LOADER.with(Cell::get)) {
        Source::Original => original,
        Source::Variant => variant,
        Source::Split => split,
    }
}
fn lib_bit(lib: Lib) -> u32 {
    match lib {
        Lib::Hardware => 1,
        Lib::Daylight => 2,
        Lib::ClearDusk => 4,
    }
}
/// R11/R14: one bit per library whose 07 variant failed to compile. That
/// library is the A library (original source, no 07 slots); the frame cannot
/// know which of the three libraries the host binds, so while any bit is set no
/// frame claims the table (flags 0): a variant library then runs its original
/// query in-shader, a failed one is the A library itself. Logged distinctly.
static VARIANT_FAILED: AtomicU32 = AtomicU32::new(0);
pub(crate) fn compile_failed(lib: Lib, e: &str) {
    VARIANT_FAILED.fetch_or(lib_bit(lib), Ordering::AcqRel);
    eprintln!("SkyArc 07 {lib:?} variant failed, A library kept for it from now on: {e}");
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
    /// C02 frozen light refused this frame (R9: mandatory frame_check / freeze).
    Admit(light07::Route),
    Refused,
    Gate,
    /// cancel / invalidate_before; re-activation pending, impossible or off.
    Revoked,
    /// R7: P2 Bound.abi differs from the pair ABI or is not assembled.
    Abi,
    /// R11: C02 NoCommit: the command buffer is neither committed nor presented.
    NoCommit,
    /// R11: a 07 variant failed to compile; the original library may be bound.
    Library,
    /// R19: C02 frame_scene OriginalOnly: the pair is not of the current world.
    OtherWorld,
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
    /// C02 issue record from before the ticket (R9: mandatory, scene configuration).
    admitted: admit07::Ticketed,
    /// R7: DIR ABI fixed at construction (P2 `Solar::abi`, S6 `abi_for_columns`);
    /// written to the control block only after every check of the frame passed.
    abi: u32,
    /// R7: S6 versioned-ticket dependencies, reused for every re-issue.
    deps: dirty::Dependencies,
    /// R7: C02 blocks projection directions (218 presets), always Some.
    blocks: shadow07::BlocksDirs,
    /// R7: ladder step this pair was built with (withdrawal targets).
    attempt: core::Attempt,
    /// R8: feature bit to withdraw at the next `poll` (ABI fault or refused
    /// re-activation); taken by poll, never acted on under the Slot lock.
    /// R25 (S6 R24 owns_attempt / abort_fault / take_fault): a fault is bound
    /// to the ticket (attempt) or the live generation that produced it, never
    /// a bare bit, so a late fault of an older ticket cannot hit a new table.
    fault: Option<Fault07>,
    /// R8: S6 PathChoice of the ticket (requested record, P2 selected), reused
    /// verbatim on re-issue; activation needs confirm_paths(actual).
    paths: dirty::PathChoice,
    /// R10: C02 consistent-frame selector (frozen light ticket + refusal
    /// cache with its route); revoked on cancel, withdrawal and re-activation.
    selector: admit07::Selector07,
    /// R13: scene stamps the running re-activation was started for (C02
    /// publish_gate input); None = no rebuild started.
    built_for: Option<admit07::SceneStamps07>,
    /// R16: the canonical light this pair was admitted and issued for (C02).
    canon: admit07::CanonLight07,
    /// R20: a re-activation's publish_gate refusal, consumed by the next frame.
    gate: Option<admit07::PublishGate07>,
    /// R23: S6 drain_revoked returned Reissue for the current revocation.
    drained: bool,
    /// R23: the drain was refused for good (Disabled / Err): stays A.
    drain_dead: bool,
    /// R24 (P2 per-direction gather-free): Some(spec) only when admission
    /// reserved this direction as gather-free (SplitOpts.dusk_indexed); every
    /// later build (re-activation included) re-checks the ACTUAL route with
    /// P2 `gather_free_for(schedule, spec, day)` before its ticket and refuses
    /// when the route would gather. None = conservative admission (no check).
    gather_spec: Option<upload::PeakSpec>,
    /// R26 (N07-R25-03): the split admitted for this pair (None = no budget);
    /// every re-activation receipt is checked against it before activate.
    held: Option<upload::PeakSplit>,
    /// R26 (C02 R25 Backoff07): this direction's backoff; ticks only in the
    /// C02 exit, gates publish (may_publish) and every rebuild (may_rebuild).
    backoff: admit07::Backoff07,
    /// R28 (N07-R27-01): a re-activation receipt was refused with no ladder
    /// step left: no further resume / restart for this pair (A until the next
    /// Scene::build). Not cleared by cancel.
    rebuild_dead: bool,
    /// R29 (N07-R28-04): failed re-activations of this pair in this world;
    /// REBUILD_LIMIT of them set rebuild_dead (no 4th ticket on repeated resume).
    fails: u8,
    /// R18: this pair's clone of the scene's SceneUse; LAST field, so it
    /// drops after the Solar Arc and every other resource of the pair.
    scene_use: Option<dirty::SceneUse>,
}

/// R18: what a background rebuild owns. Resource first, SceneUse last.
struct RebuildCarry {
    solar: Shared,
    scene_use: Option<dirty::SceneUse>,
}

struct Inner {
    pairs: Vec<Pair>,
    /// Registered command buffers, oldest first: (serial, buffer, no_commit).
    /// None = abandoned (never committed). R11: no_commit = C02 NoCommit for
    /// this command buffer; the host must neither commit nor present it.
    inflight: VecDeque<(u64, Option<CommandBuffer>, bool)>,
    serial: u64,
    current: Option<Frame07>,
    counters: Option<Buffer>,
    /// Last logged (reason, stamp): transitions only, never per frame.
    last: Option<(Reason, [u32; 2])>,
    /// R6: stamp of the actual AS this Slot's tables were built from.
    stamp: Option<dirty::AsStamp>,
    /// R6: optional same-source point producer (none in 218).
    source: Option<PointSource>,
    /// R20b: a shared-workspace re-activation was deferred (serial chain).
    deferred: bool,
    /// R21: confirmed world floor (highest accepted invalidate_before snapshot).
    floor: u32,
}

/// One per `Trace`, i.e. per immutable city AS.
pub(crate) struct Slot {
    inner: Mutex<Inner>,
    mask: u32,
    /// R18 (S6 SceneHold): this scene's checked budget reservation; taken and
    /// sealed by Drop, refunded only by S6 after GPU receipts AND the last
    /// SceneUse is gone. None = no budget (switch absent) or nothing held.
    hold: Option<dirty::SceneHold>,
    /// R18: root SceneUse. MUST stay the LAST field: fields drop in declaration
    /// order, so it outlives `inner` (pairs, Solars) and every resource here.
    scene_use: Option<dirty::SceneUse>,
}

/// R16/R18: budget held by all live and escrowed scenes. M2 only READS it;
/// the only writer is S6 `SceneHold` (checked reserve / shrink / release).
static LIVE_BYTES: AtomicU64 = AtomicU64::new(0);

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
            // R27 (R16-05, S6 R25): a registered stamp is kept also with no pair
            // (freeze_host then still sees the real AS; no table = A, never Unknown).
            Slot {
                inner: Mutex::new(Inner {
                    pairs,
                    inflight: VecDeque::new(),
                    serial: 0,
                    current: None,
                    counters: None,
                    last: None,
                    stamp,
                    source: None,
                    deferred: false,
                    floor: 0,
                }),
                mask,
                hold: None,
                scene_use: None,
            }
        };
        let cfg = config();
        if cfg.mode == core::Mode::Off {
            return empty(Vec::new(), None);
        }
        // R27 (N07-R26-03 / R16-04): an explicit but invalid budget stops the
        // candidate before any Solar allocation (never silently unlimited).
        if cfg.budget_bad {
            eprintln!("SkyArc 07 invalid --solar07-budget-mib / budget env: original hardware RT");
            return empty(Vec::new(), None);
        }
        // R29 (N07-R28-05): on iOS (Duo) an enabled 07 without an explicit
        // budget is never "no admission": no table, A, before any Solar. The
        // desktop default (unset = no admission) is unchanged.
        if cfg!(target_os = "ios") && cfg.budget_mib == 0 {
            eprintln!("SkyArc 07 iOS requires --solar07-budget-mib: original hardware RT");
            return empty(Vec::new(), None);
        }
        // 223: a single whole-table job on the immutable final AS stream.
        // Reserve 8 MiB inside the user ceiling for two bounded worker stacks,
        // channels, the readback counters and allocator bookkeeping. No retries.
        let simple = Config { mode: cfg.mode, budget_mib: cfg.budget_mib, ..Config::default() };
        if cfg != simple || !matches!(cfg.mode, core::Mode::Day | core::Mode::Dusk)
            || !(9..=768).contains(&cfg.budget_mib)
        {
            eprintln!("SkyArc 07 unsupported experimental scope or budget: original hardware RT");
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
        use crate::period::TimeOfDay;
        if proof_mode().0 || cfg!(test) {
            eprintln!("S07AS tris={total} xyz_crc={:08x}",super::super::gp219::crc(tris));
        }
        let mut pairs = Vec::new();
        // Current direction first (active, else S6 profile order), then the other.
        let dirs: Vec<(u32, V)> = dirty::profile_order(cfg.active.unwrap_or(DAY), cfg.active.is_some())
            .into_iter()
            .filter(|&p| cfg.mode.periods() & p != 0)
            .map(|p| (p, if p == DAY { TimeOfDay::Day } else { TimeOfDay::Dusk }.sun().to_array()))
            .collect();
        // R18 budget: freeze → admit → reserve (S6 SceneHold, the only writer of
        // LIVE_BYTES, checked CAS against the observed value) → only then
        // allocate. Optional; no built-in limit.
        settle_held(); // count only what still lacks a refund proof
        let zero = upload::PeakSplit::default();
        let split_of = |pl: &[Option<(usize, Reserve)>], p: u32| {
            dirs.iter().position(|x| x.0 == p).and_then(|k| pl[k]).map(|(_, r)| r.held()).unwrap_or(zero)
        };
        let mut hold: Option<dirty::SceneHold> = None;
        let mut root_use: Option<dirty::SceneUse> = None;
        let mut plan: Vec<Option<(usize, Reserve)>> = vec![None; dirs.len()];
        // Re-admissions of later rungs stay INSIDE the reservation: limit =
        // reserved bytes, nothing retained (the reservation already counts it).
        let mut budget: Option<Budget> = None;
        let budgeted = cfg.budget_mib != 0;
        if budgeted {
            let limit = u64::from(cfg.budget_mib - 8) << 20;
            for _ in 0..3 {
                let observed = LIVE_BYTES.load(Ordering::Acquire);
                let b = Budget { limit, stream: bytes as u64, share: cfg.share, retained_old: observed };
                let pl = admit_pair(&dirs, &cfg, total, b);
                if pl.iter().all(Option::is_none) {
                    break; // nothing admissible: A
                }
                // Net new peak of this scene: both planned directions, the shared
                // workspace once, the build-time point stream; never `observed`.
                let Ok(want) = upload::pair_total(&split_of(&pl, DAY), &split_of(&pl, DUSK), cfg.share, bytes as u64, 0) else {
                    break;
                };
                if let Some((h, u)) = dirty::SceneHold::reserve(&LIVE_BYTES, observed, want, limit) {
                    eprintln!("S07Budget debit={want} existing={observed} limit={limit} headroom=8388608");
                    hold = Some(h);
                    root_use = Some(u);
                    plan = pl;
                    budget = Some(Budget { limit: want, stream: bytes as u64, share: cfg.share, retained_old: 0 });
                    break;
                }
                // CAS lost: another scene reserved meanwhile; re-admit with the new value.
            }
            if hold.is_none() {
                eprintln!("SkyArc 07 budget not reserved: original hardware RT for this scene");
            }
        }
        // R21 (S6 R20b): the shared workspace is charged even while only this
        // local holds it: take a SceneUse clone BEFORE allocating it, drop the
        // workspace after every direction tried, then that clone. A clone
        // permanently closes shrinking, so a shared scene keeps its full
        // reservation (no shrink_to below).
        let shared_use = if cfg.share { root_use.clone() } else { None };
        let shared = cfg.share.then(|| Arc::new(Mutex::new(SharedScratch::default())));
        // What each direction holds once built (for the other's re-admission).
        let mut held: Vec<Option<Reserve>> = vec![None; dirs.len()];
        for (k, &(period, sun)) in dirs.iter().enumerate() {
            let time = if period == DAY { TimeOfDay::Day } else { TimeOfDay::Dusk };
            let admit = match budget {
                None if budgeted => {
                    eprintln!("SkyArc 07 {time:?} not admitted under the budget: original hardware RT");
                    continue;
                }
                None => None,
                Some(b) => {
                    let Some((start, first)) = plan.get(k).copied().flatten() else {
                        eprintln!("SkyArc 07 {time:?} not admitted under the budget: original hardware RT");
                        continue;
                    };
                    // The other direction: held if already built, else its plan.
                    let j = 1 - k.min(1);
                    let built = held.get(j).copied().flatten();
                    let other = if dirs.len() < 2 { None } else { built.or(plan.get(j).copied().flatten().map(|(_, r)| r)) };
                    Some(Admit { budget: b, other, start, first, need_both: built.is_some() })
                }
            };
            let start = std::time::Instant::now();
            match build_pair(d, tris, period, sun, snapshot, stamp, &cfg, shared.clone(), admit) {
                // R23 (C02 init_world): the CURRENT external world (the AS this
                // Scene::build registers) decides activation, not the pair's own
                // stamps. Activate keeps it; DropOriginal = A for this world;
                // NoCommit = mixed world (frames then isolate via frame_state_world).
                Ok((mut p, reserve)) => {
                    // R25 (S6 R24 first build): S6 freeze_host on the REAL stamp
                    // this Scene::build registers (confirmed 0, no directions
                    // yet), through the C02 adapter; NoCommit never activates.
                    let wf = host_freeze(dirty::freeze_host(Some(stamp), 0, std::iter::empty::<&Tracker>()));
                    // R26: the same token decides activation (C02 WorldFreeze07::init).
                    match wf.init(&scene_stamps(&p.frame)) {
                        admit07::InitWorld07::Activate => {
                            eprintln!(
                                "SkyArc 07 {time:?} active snapshot={snapshot} in {:?} attempt={:?} low={:?}",
                                start.elapsed(),
                                p.attempt,
                                reserve.map(|r| r.low)
                            );
                            held[k] = reserve;
                            pairs.push(p);
                        }
                        other => {
                            p.tracker.cancel();
                            eprintln!("SkyArc 07 {time:?} table dropped by init_world {other:?}: original hardware RT");
                        }
                    }
                }
                // A failed direction only drops itself; the current one keeps its admission.
                Err(e) => eprintln!("SkyArc 07 {time:?} table unavailable, original hardware RT: {e}"),
            }
        }
        drop(shared); // the Solars still hold their own Arc of the workspace
        let shrink_ok = shared_use.is_none();
        drop(shared_use);
        if let Some(mut h) = hold.take() {
            if pairs.is_empty() {
                // Nothing built: release the token first, then seal with no
                // frames; S6 refunds only after every SceneUse is gone.
                drop(root_use.take());
                if !h.seal(0, 0) || !h.release() {
                    lock_held().push(OldScene { hold: h, inflight: VecDeque::new() });
                }
            } else {
                // Build-time temporaries and the point stream are out of this
                // scene's held peak now; one positive shrink, before any
                // SceneUse is cloned out (no frame registered, no job started).
                let held_split = |p: u32| {
                    dirs.iter().position(|x| x.0 == p).and_then(|k| held[k]).map(|r| r.held()).unwrap_or(zero)
                };
                if let (true, Ok(actual)) = (shrink_ok, upload::pair_total(&held_split(DAY), &held_split(DUSK), cfg.share, 0, 0)) {
                    if actual > 0 && actual < h.bytes() && !h.shrink_to(actual) {
                        eprintln!("SkyArc 07 budget shrink refused; full reservation kept");
                    }
                }
                hold = Some(h);
            }
        }
        // Every Pair carries a clone of the scene's SceneUse (synchronous holders
        // are covered by the Slot root; clones cover rebuild jobs).
        for p in &mut pairs {
            p.scene_use = root_use.clone();
        }
        let mut slot = empty(pairs, Some(stamp));
        slot.hold = hold;
        slot.scene_use = root_use;
        slot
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

    /// R8: withdraw one feature bit (core::F_*), sticky for the process. Only
    /// caller: `poll` (real triggers: ABI fault, refused re-activation). Pairs
    /// built with it are revoked now (flags 0, original query) and are never
    /// re-activated with it; the next Scene::build uses the reduced ladder.
    /// Every other feature and every other pair keeps running.
    fn withdraw(&self, bit: u32) {
        let mut s = self.lock();
        withdraw_locked(&mut s, bit);
    }

    /// Map switch, background, device / resource / GPU submission error (S6:
    /// `tracker.cancel()`). Flags drop to 0 from the next frame; the frame
    /// already frozen keeps its value. Any running rebuild is cancelled too.
    pub(crate) fn cancel(&self, why: &str) {
        let mut s = self.lock();
        let mut first = false;
        for p in &mut s.pairs {
            first |= !p.revoked;
            p.revoked = true;
            p.drained = false; // R23: a new revocation must be drained again
            p.tracker.cancel();
            p.backoff.on_revoke_all(); // R26 (C02 R25): every started ticket is dead
            p.memo = None;
            p.selector.revoke();
        }
        s.deferred = false; // R27 (R16-08): a cancel clears every old resume intent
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
        // R21 (S6 R20b): two passes under the Slot lock. First every direction
        // previews (`would_invalidate`): any Err ⇒ nothing changes at all. Then
        // only directions that answered Ok(true) invalidate; the confirmed world
        // floor is recorded for freeze_scene.
        let mut verdict = Vec::with_capacity(s.pairs.len());
        for p in &s.pairs {
            match p.tracker.would_invalidate(snapshot) {
                Ok(v) => verdict.push(v),
                Err(e) => {
                    eprintln!("SkyArc 07 invalidate_before({snapshot}) refused in preview, nothing changed: {e:?}");
                    return;
                }
            }
        }
        let mut changed = false;
        for (p, go) in s.pairs.iter_mut().zip(verdict) {
            if !go {
                continue;
            }
            match p.tracker.invalidate_before(snapshot) {
                Ok(()) => {
                    p.revoked = true;
                    p.drained = false; // R23: a new revocation must be drained again
                    p.backoff.on_revoke_all(); // R26: only after S6 accepted the revoke
                    p.memo = None;
                    p.selector.revoke();
                    changed = true;
                }
                Err(e) => eprintln!("SkyArc 07 invalidate_before({snapshot}) refused after preview: {e:?}"),
            }
        }
        // R27 (R16-05 / N07-R26 旧项, S6 R25): with no pair at all the edit is
        // accepted by nobody's refusal, so the confirmed floor still rises (a
        // later freeze_host then reports NoCommit for an older world, never
        // Unknown).
        if changed || s.pairs.is_empty() {
            s.floor = s.floor.max(snapshot);
        }
        if changed {
            release(&mut s); // in-flight old frames keep retiring by the contiguous watermark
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
        // R24/R25 (S6 freeze_host): resume freezes the world first too; only
        // Known(now) may start a rebuild. NoCommit / Unknown: drain and hand
        // back only (Unknown = A, never a reissue).
        let wf = freeze_world(&s);
        if known(&wf).is_none() {
            let _ = drain_revoked_pairs(&mut s);
            eprintln!("SkyArc 07 re-activation not started: world {wf:?} (drain only)");
            return;
        }
        let withdrawn = WITHDRAWN.load(Ordering::Acquire);
        // R20b (N07-R8-03): with a shared workspace the two directions rebuild
        // one after the other (the lend is exclusive); a Busy is not a failure.
        let serial_only = config().share;
        let mut running = s.pairs.iter().any(|p| p.rebuild.is_some());
        let mut deferred = false;
        for p in &mut s.pairs {
            // A pair built with a withdrawn feature is not rebuilt with it (same
            // Solar / ABI / backend); it waits for the next scene build.
            if !p.revoked || p.drain_dead || p.rebuild_dead || p.rebuild.is_some() || core::uses(p.attempt, withdrawn) {
                continue;
            }
            // R27 (R16-08, N07-R26 旧项): a resume refused only by the C02 backoff
            // (waiting / in flight) keeps a per-direction intent: restart_deferred
            // retries it once per Known frame until may_rebuild; cancel clears it.
            if !wf.may_rebuild(&p.backoff, caps07(p)) {
                deferred = true;
                continue;
            }
            if serial_only && running {
                deferred = true;
                continue;
            }
            // R22: the revoked old live of this pool goes back first (P2
            // release_revoked_live: revoked, drained, no CPU holder).
            if !p.drained {
                match release_old_live(p) {
                    Ok(()) => p.drained = true,
                    Err(retry) => {
                        deferred |= retry;
                        continue;
                    }
                }
            }
            match start_rebuild(p, stamp, source.clone()) {
                Ok(r) => {
                    p.rebuild = Some(r);
                    running = true;
                }
                Err(e) => eprintln!("SkyArc 07 re-activation not started: {e}"),
            }
        }
        s.deferred = deferred;
    }

    /// Completion-side reclamation outside frame begin (every Renderer::poll).
    pub(crate) fn poll(&self) {
        settle_held(); // R17: old-scene refunds need GPU receipts
        {
            let mut s = self.lock();
            release(&mut s);
            // R24: same rule as begin. The world is frozen first; poll never
            // settles, publishes or reissues under ANY world (only begin's Known
            // frame does), so Err / Unknown / Known all reduce to drain and
            // hand back here. The freeze is still taken so a lost stamp or a
            // floor breach is observed before draining (no stale Tracker
            // borrow, nothing cached).
            let wf = freeze_world(&s);
            if wf.world().is_none() {
                eprintln!("SkyArc 07 poll: world not frozen ({wf:?}); drain only");
            }
            // R25/R26 (S6 take_fault; S6 R25: consume BEFORE draining): faults
            // are consumed only under a Known world, each against the ticket
            // that produced it; a stale one (reissued, cancelled, pool changed)
            // is dropped by take_pair_fault. NoCommit / Unknown: pending faults
            // are dropped (S6 R25), never acted on.
            // R28: the same merged consumption as begin (consume_faults, same lock).
            if known(&wf).is_some() {
                consume_faults(&mut s);
            } else {
                for p in &mut s.pairs {
                    p.fault = None;
                }
            }
            let _ = drain_revoked_pairs(&mut s); // R23: keep draining on every poll
        }
    }

    /// Once per command buffer, after `u` is final and before the first pass.
    /// `period` is the frame's actual 218 TimeOfDay index (C02 bind).
    pub(crate) fn begin(&self, sun: &[f32; 4], optics: f32, period: u32, cmd: &CommandBufferRef) {
        settle_held(); // R17
        let mut guard = self.lock();
        let s = &mut *guard;
        // R12 (S6 R12): no inferred abandonment. A command buffer is released
        // only when committed and finished, or when the host explicitly says it
        // will never be committed (no drawable, NoCommit, initialization
        // snapshot NoCommit) through `abandon`; the watermark is the contiguous
        // prefix only.
        release(s);
        // R25: S6 freeze_host on the real stamp + C02 world_freeze (freeze_world).
        // R24 (C02/S6 R24, N07 R23 785–787 vs 839): the ONE S6-checked external
        // world is frozen FIRST, before settle, drain-and-reissue, the deferred
        // restart or any table choice (R23 settled first and froze later: a
        // window where a candidate could publish under a lost stamp, below the
        // withdrawal floor or into a mixed world). Same world for the whole
        // lock section; never cached across frames.
        let frozen = freeze_world(s);
        // R20 (C02 frame_state_world): the WORLD is judged on EVERY command
        // buffer before any pair is chosen — also with no pair at all. World =
        // the actual AS this Slot registered (one Scene::build: publisher,
        // accel, blocks, lights); nothing registered ⇒ World07::Unknown (A only).
        // R21 (S6 R20b freeze_scene): the world is frozen once per command
        // buffer from the registered AS stamp, the confirmed floor and every
        // direction's tracker, BEFORE no-table / revoke / per-direction exits.
        // Ok(None) = untracked world with no table ⇒ Unknown (A); Err = tracked
        // but stamp lost or below the floor ⇒ whole-frame NoCommit (never an
        // invented stamp from an old table).
        s.serial += 1;
        let serial = s.serial;
        s.inflight.push_back((serial, Some(cmd.to_owned()), false));
        if proof_mode().0 && !s.pairs.is_empty() {
            s.counters = diagnostic(cmd, &s.pairs[0].dir, serial);
            if s.counters.is_none() {
                s.inflight.back_mut().unwrap().2 = true;
                eprintln!("S07GPU failed allocation serial={serial}");
            }
        }
        let world = match frozen.world() {
            Some(w) => w, // R25: Known(now) or Unknown (A only)
            None => {
                if let Some(back) = s.inflight.back_mut() {
                    back.2 = true;
                }
                // R24: an error frame only drains and hands back (S6
                // drain_revoked, Waiting retried later): no settle, no
                // publish, no reissue, no deferred restart, no table choice.
                // A finished candidate stays in `p.rebuild` for a Known frame.
                let _ = drain_revoked_pairs(s);
                // R26 (C02): the backoff ticks on NoCommit frames too, once each.
                for p in &mut s.pairs {
                    p.backoff.tick();
                }
                // Real buffers stay bound for variant libraries; the buffer is dropped.
                s.current = s.pairs.first().map(|p| Frame07 {
                    dir: p.dir.clone(),
                    pool: p.pool.clone(),
                    control: Control { version: core::ABI_BASE, ..Control::default() },
                    reason: Reason::NoCommit,
                    stamp: [p.key.snapshot, p.key.epoch],
                });
                eprintln!("SkyArc 07 frame no-commit (previous frame kept): world not frozen ({frozen:?})");
                return;
            }
        };
        // Frame boundary, under the frozen world only: a finished re-activation
        // may become live (Known: publish_world(world, &built_for, &now);
        // Unknown: KeepOld without ever passing candidate stamps as now), then
        // drain, then the deferred serial restart (Known only).
        // R28 (J07-R27-02): phase 1 joins every exited job of BOTH directions;
        // phase 2 (Known world only) merges and consumes their faults and the
        // live ones in this same lock, so a direction depending on a bit the
        // other just lost can never be activated in the same frame; only then
        // phase 3 publishes. Unknown: nothing consumed (A only), as in poll.
        for p in &mut s.pairs {
            collect_finished(p);
        }
        if known(&frozen).is_some() {
            consume_faults(s);
        }
        for p in &mut s.pairs {
            settle(p, &frozen); // R26: the one C02 token
        }
        let _ = drain_revoked_pairs(s); // R23: keep draining revoked pairs every frame
        // R20b (N07-R8-03): under a shared workspace re-activations run one at a
        // time; when none is running, the next deferred direction starts here.
        restart_deferred(s, &frozen); // R26: the same C02 token
        if s.pairs.is_empty() {
            // No table: original library (no 07 slots declared). A mixed world
            // still must not be committed (R19 returned early without asking).
            // R26 (C02 R25 no_table): mixed > no drawable > Original(NoTable).
            if let admit07::Outcome07::NoCommit(why) = frozen.no_table(true) {
                if let Some(e) = s.inflight.back_mut() {
                    e.2 = true;
                }
                eprintln!("SkyArc 07 frame no-commit (previous frame kept), no table: {why:?}");
            }
            s.current = None;
            return;
        }
        let cfg = config();
        // R13: a variant library is bound only while pairs exist (LoaderMask),
        // so a frame must always bind REAL buffers: no match falls back to the
        // first activated pair with flags 0, never to an empty binding.
        let i = core::choose(s.pairs.iter().map(|p| p.sun), *sun).unwrap_or(0);
        // R26: every direction other than the chosen one ticks its backoff once
        // here; the chosen one ticks exactly once in the exit (or its early path).
        for (j, q) in s.pairs.iter_mut().enumerate() {
            if j != i {
                q.backoff.tick();
            }
        }
        let p = &mut s.pairs[i];
        let pair_stamps = scene_stamps(&p.frame);
        // R20b (N07-R7-02): frame routing re-checks the sticky withdrawal too.
        let gone = core::uses(p.attempt, WITHDRAWN.load(Ordering::Acquire));
        if gone && !p.tracker.withdrawn() {
            // R21: a withdrawal seen first here is made physical (S6 withdraw)
            // before memo / table selection; a Running job stays for settle.
            withdraw_pair_tracker_only(p);
        }
        let barred = p.revoked || gone;
        // A publish_gate refusal returned by a re-activation this frame (once).
        let rebuild = p.gate.take().map_or(admit07::Rebuild07::Idle, admit07::Rebuild07::Returned);
        // Pre-check with the table assumed usable: world / rebuild / revoke /
        // foreign pair decide before acquire; the full facts are judged below.
        let pre = admit07::frame_state_world(&admit07::FrameInput07 {
            drawable: true,
            world,
            pair: Some(pair_stamps),
            rebuild,
            revoked: barred,
            encoded: false,
            table_live: true,
            table_current: true,
            dir_ok: true,
        });
        let early = match pre {
            admit07::FrameState07::NoCommit(_) => Some(Reason::NoCommit),
            admit07::FrameState07::Original(_) if barred => Some(Reason::Revoked),
            admit07::FrameState07::Original(_) => Some(Reason::OtherWorld),
            _ => None,
        };
        if let Some(reason) = early {
            p.backoff.tick(); // R26: one tick per direction per frame (no exit reached)
            // Real buffers always; flags 0. NoCommit: the whole buffer is dropped.
            let frame = Frame07 {
                dir: p.dir.clone(),
                pool: p.pool.clone(),
                control: Control { version: core::ABI_BASE, ..Control::default() },
                reason,
                stamp: [p.key.snapshot, p.key.epoch],
            };
            if reason == Reason::NoCommit {
                if let Some(e) = s.inflight.back_mut() {
                    e.2 = true;
                }
            }
            if s.last != Some((frame.reason, frame.stamp)) {
                eprintln!("SkyArc 07 frame early {reason:?} ({pre:?}) snapshot={}", frame.stamp[0]);
                s.last = Some((frame.reason, frame.stamp));
            }
            s.current = Some(frame);
            return;
        }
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
                    // R8: an ABI fault only ever drops the row ABI.
                    if p.attempt.rows {
                        // R26 (S6 R25): a published table is never abort_fault-ed; the fault is
                        // bound to its ORIGINAL authorized ticket (authorized_ticket(p.key)).
                        if let Some(t) = p.tracker.authorized_ticket(p.key).cloned() {
                            p.fault = Some(Fault07::Live(core::F_ROWS, t));
                        }
                    }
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
                // R9/R11 publication (mandatory, no switch): C02 consistent-frame
                // decision (frozen effective light; main + mirror passes on this
                // one ticket) AND this frame's ABI (abi_good above) AND S6
                // route_light. All three bind_rays of this command buffer bind
                // this one Frame07. Table ⇒ flags may be set; Original ⇒ flags 0
                // (A); NoCommit ⇒ the whole command buffer is not committed.
                // R20 (C02 frame_state_world, full order): world → rebuild
                // NoCommit → revoke → no / foreign pair → table live & current →
                // direction → selector. S6 HoldPreviousScene is a whole-frame
                // NoCommit (never committed with flags 0).
                let held_scene = route == Route::HoldPreviousScene;
                // R26 (C02 R25 unified exit): the frozen token's `exit` is the ONE
                // decision for this direction (mixed first, then frame_outcome's
                // full order incl. caps / canon / selector) and the ONLY place its
                // Backoff07 ticks. M2 asks no ticket here (wants_rebuild=false:
                // re-issue stays in resume / restart_deferred behind may_rebuild).
                let canon_ok = admit07::bind_canon(&p.canon, admit07::UniformSun::from_uniform(*sun));
                let facts = admit07::FrameFacts07 {
                    drawable: true, // drawable loss is the host's abandon path
                    pair: Some(pair_stamps),
                    rebuild,
                    revoked: barred,
                    encoded: false,
                    table_live: binding.is_some(),
                    table_current: b.certified && b.key == p.key,
                    dir_ok: canon_ok,
                };
                let extra = admit07::Extra07 { init: None, caps: caps07(p), canon_ok };
                let mut backoff = p.backoff; // Copy: the consult closure borrows p
                let exit = frozen.exit(&facts, &extra, &mut backoff, false, |_| admit_frame(p, b.ticket, sun, optics, period));
                p.backoff = backoff;
                let _ = world; // R26: the token, not a loose World07, decides
                let decision = match exit.outcome {
                    admit07::Outcome07::Table => admit07::Decision07::Table,
                    admit07::Outcome07::Original(_) => admit07::Decision07::Original,
                    admit07::Outcome07::NoCommit(why) => admit07::Decision07::NoCommit(why),
                    admit07::Outcome07::Abandon => admit07::Decision07::NoCommit(light07::Reject::SceneStale),
                };
                let no_commit = held_scene || !decision.committable();
                let admit = (binding.is_some() && !decision.flags_allowed()).then(|| decision.route());
                // R11: once any 07 variant failed to compile the original
                // library may be bound; never claim the table.
                let library = VARIANT_FAILED.load(Ordering::Acquire) != 0;
                let binding = if admit.is_some() || library { None } else { binding };
                let bound = Bound { sun: p.sun, period: p.period, binding, abi: if abi_good { p.abi } else { 0 } };
                let mut control = core::control(cfg.mode, barred, &bound, *sun, optics);
                if proof_mode().1 {control.flags=0;}
                if proof_mode().0 {control.pad[0]=*PHOTO_CONTROL.get().unwrap_or(&0);}
                let reason = match (blocked, admit, binding, control.flags) {
                    _ if no_commit => Reason::NoCommit,
                    // R19 (N07-R4-02): a scene that must hold its previous frame is
                    // reported as such, never hidden behind a revocation.
                    (Some(Reason::Route(Route::HoldPreviousScene)), _, _, _) => Reason::Route(Route::HoldPreviousScene),
                    _ if barred => Reason::Revoked,
                    (Some(r), _, _, _) => r,
                    (None, Some(r), _, _) => Reason::Admit(r),
                    _ if library => Reason::Library,
                    (None, None, None, _) => Reason::Refused,
                    (None, None, Some(_), 0) => Reason::Gate,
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
            None => {
                p.backoff.tick(); // R26: one tick per direction per frame (no exit reached)
                Frame07 {
                dir: p.dir.clone(),
                pool: p.pool.clone(),
                control: Control { version: core::ABI_BASE, ..Control::default() },
                reason: Reason::NoLivePair,
                stamp: [p.key.snapshot, p.key.epoch],
            }},
        };
        drop(sol);
        if frame.reason == Reason::NoCommit {
            if let Some(e) = s.inflight.back_mut() {
                e.2 = true;
            }
        }
        let now = (frame.reason, frame.stamp);
        if s.last != Some(now) {
            // Transition log only (not per frame, not on the timing path). It
            // states what the shader really does: "table" only with flags set.
            let what = match frame.reason {
                Reason::Table if frame.control.flags != 0 => "table",
                Reason::NoCommit => "no-commit (previous frame kept)",
                // R14: distinguish the A library (failed variant) from a variant
                // library whose flags are 0 (original query in-shader).
                Reason::Library => "flags 0: A library for the failed variant(s), original query in the others",
                _ => "flags 0: original query (variant library, no table proof)",
            };
            eprintln!(
                "SkyArc 07 frame {what} reason={:?} flags={} version={:#x} snapshot={} epoch={}",
                now.0, frame.control.flags, frame.control.version, now.1[0], now.1[1]
            );
            s.last = Some(now);
        }
        if *PHOTO_TRACE.get().unwrap_or(&false) {
            eprintln!("S07Bind serial={serial} flags={} variant={} control={} snapshot={} epoch={} dir={} pool={}",
              frame.control.flags, proof_mode().0, frame.control.pad[0],frame.stamp[0],frame.stamp[1],frame.dir.length(),frame.pool.length());
        }
        s.current = Some(frame);
    }

    /// Same encoder, same call as the AS binding (scene.rs `bind_rays`):
    /// binds the frame frozen by `begin`, never a new selection.
    pub(crate) fn bind(&self, enc: &RenderCommandEncoderRef) {
        let s = self.lock();
        if let Some(f) = s.current.as_ref() {
            f.bind(enc);
            if let Some(counters) = &s.counters {enc.set_fragment_buffer(11, Some(counters), 0);}
        }
    }

    /// The command buffer will never be committed (no drawable).
    pub(crate) fn abandon(&self, cmd: &CommandBufferRef) {
        let mut guard = self.lock();
        let s = &mut *guard;
        let target: *const CommandBufferRef = cmd;
        for entry in s.inflight.iter_mut() {
            // R13: identity (same command buffer object) AND provably never
            // committed (status NotEnqueued). A committed buffer is never
            // turned into "done" by an abandon call; it completes normally.
            let same = entry.1.as_ref().is_some_and(|c| std::ptr::eq(&**c as *const CommandBufferRef, target));
            if !same {
                continue;
            }
            if entry.1.as_ref().is_some_and(|c| c.status() == MTLCommandBufferStatus::NotEnqueued) {
                entry.1 = None;
            } else {
                eprintln!("SkyArc 07 abandon ignored: command buffer {} was already committed", entry.0);
            }
        }
        release(s);
    }

    /// R11 (C02 Decision07): false = this command buffer was decided NoCommit
    /// (world / AS / blocks / lights generations disagree); the host must not
    /// commit or present it and keeps the previous complete frame on screen.
    /// A command buffer 07 never saw is committable.
    pub(crate) fn committable(&self, cmd: &CommandBufferRef) -> bool {
        let s = self.lock();
        let target: *const CommandBufferRef = cmd;
        !s.inflight
            .iter()
            .any(|e| e.2 && e.1.as_ref().is_some_and(|c| std::ptr::eq(&**c as *const CommandBufferRef, target)))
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
        // R18 (S6 SceneHold): take the hold, seal it with the frame range still
        // owed, and escrow it with the remaining command buffers. The root
        // SceneUse is NOT taken: it is the Slot's last field and drops after
        // `inner` (pairs, Solars); pair clones and rebuild jobs hold theirs.
        // S6 refunds only when every serial has a GPU receipt AND every
        // SceneUse is gone. Seal refused ⇒ the charge stays (never refunded).
        if let Some(mut hold) = self.hold.take() {
            let last = s.serial;
            let completed = s.inflight.front().map_or(last, |e| e.0.saturating_sub(1));
            if hold.seal(last, completed) {
                let inflight = std::mem::take(&mut s.inflight);
                lock_held().push(OldScene { hold, inflight });
            } else {
                eprintln!("SkyArc 07 scene hold seal refused; budget kept ({} B)", hold.bytes());
                std::mem::forget(hold);
            }
        }
    }
}

/// R17/R18: one dropped Slot's sealed budget hold and its not-yet-retired frames.
struct OldScene {
    hold: dirty::SceneHold,
    /// (serial, buffer, no_commit); None = explicitly abandoned before drop.
    inflight: VecDeque<(u64, Option<CommandBuffer>, bool)>,
}
// SAFETY: CommandBuffer handles are retained Metal objects; status() is a
// thread-safe query; the escrow is only touched under its Mutex.
unsafe impl Send for OldScene {}

static HELD: Mutex<Vec<OldScene>> = Mutex::new(Vec::new());

fn lock_held() -> MutexGuard<'static, Vec<OldScene>> {
    HELD.lock().unwrap_or_else(|e| e.into_inner())
}

/// R18: retire escrowed old scenes. Front entries only, in order: a GPU
/// receipt (Completed / Error) or an explicit pre-drop abandon (None) lets
/// `complete_next(serial)` advance; a never-committed, never-abandoned entry
/// stops that scene (charge kept). When the queue is empty and S6 says
/// `ready()` (sealed, contiguous to `last`, every SceneUse gone) `release()`
/// — the ONLY refund — runs; a refusal keeps the entry.
fn settle_held() {
    let mut held = lock_held();
    held.retain_mut(|o| {
        while let Some(front) = o.inflight.front() {
            let done = match front.1.as_ref().map(|c| c.status()) {
                None | Some(MTLCommandBufferStatus::Completed) | Some(MTLCommandBufferStatus::Error) => true,
                _ => false,
            };
            if !done || !o.hold.complete_next(front.0) {
                break;
            }
            o.inflight.pop_front();
        }
        !(o.inflight.is_empty() && o.hold.ready() && o.hold.release())
    });
}

/// R25 (S6 R24 freeze_host, C02 R24 world_freeze): the ONE S6-checked external
/// world of this lock section, taken FIRST (before settle, drain-and-reissue,
/// deferred restart, fault consumption or table choice) by begin, poll,
/// resume and the first build alike. S6 `freeze_host` gets the REAL
/// registered AS stamp (`Inner.stamp`), the confirmed floor and every
/// direction's tracker; no Tracker borrow survives the call. M2 never builds
/// a world of its own (the R23 `world_of` is gone). World07::Known(now) is
/// the only world that may settle/publish, (re)start a rebuild, consume a
/// fault or choose a table; Unknown = A only; NoCommit (stamp lost, below a
/// confirmed floor, mixed generations, invalid stamp) = whole-frame NoCommit:
/// drain and hand back only, never publish or reissue.
fn freeze_world(s: &Inner) -> admit07::WorldFreeze07 {
    host_freeze(dirty::freeze_host(s.stamp, s.floor, s.pairs.iter().map(|p| &p.tracker)))
}

/// R26 (N07-R25-07, S6 R25): the withdrawal itself, under the SAME Slot lock
/// in which the fault was checked against its original ticket: sticky bit,
/// every pair built with it withdrawn, then the contiguous release. No
/// unlock between judging the fault and acting on it, so a ticket reissued
/// in between can never be withdrawn by an older ticket's fault.
fn withdraw_locked(s: &mut Inner, bit: u32) {
    let before = WITHDRAWN.fetch_or(bit, Ordering::AcqRel);
    let mut hit = false;
    for p in &mut s.pairs {
        if core::uses(p.attempt, bit) {
            withdraw_pair(p);
            hit = true;
        }
    }
    if hit {
        release(s);
    }
    if before & bit == 0 {
        eprintln!("SkyArc 07 withdrawn feature {bit:#x}; affected pairs on original hardware RT until the next scene build");
    }
}

/// R26: C02 R25 `world_host` is the ONE adapter over S6 `freeze_host`
/// (priority exactly S6's; no stamp built or copied). M2's own R25 re-wrap
/// into `world_freeze` is gone; this name stays only as the single call site.
fn host_freeze<E>(r: Result<admit07::World07, E>) -> admit07::WorldFreeze07 {
    admit07::world_host(r)
}

/// R25: Known(now) only (settle/publish, rebuild, fault consumption, table).
fn known(wf: &admit07::WorldFreeze07) -> Option<admit07::World07> {
    wf.stamps().map(admit07::World07::Known)
}

/// R26: capabilities handed to C02 (may_rebuild / exit): hardware RT is a
/// precondition of every Slot (city AS present), budget admission already
/// passed for a built pair, ABI = the pair's checked binding ABI.
fn caps07(p: &Pair) -> admit07::Caps07 {
    admit07::Caps07 { rt: true, budget: true, abi: core::abi_ok(p.abi, p.columns, super::S07_ROW_MASK) }
}

/// R24: drain-and-reissue of deferred serial re-activations, only under a
/// Known world (the caller passes the frozen world; Unknown / Err never
/// restart a rebuild). Unchanged R20b/R22 body otherwise.
/// R26: each pair additionally needs C02 `may_rebuild` (Known, RT, ABI,
/// backoff over, nothing in flight) — M2 no longer decides reissue alone.
fn restart_deferred(s: &mut Inner, wf: &admit07::WorldFreeze07) {
    if known(wf).is_none() {
        return;
    }
    if !(s.deferred && !s.pairs.iter().any(|p| p.rebuild.is_some())) {
        return;
    }
    s.deferred = false;
    let (Some(stamp), Some(source)) = (s.stamp, s.source.clone()) else {
        return;
    };
    let withdrawn = WITHDRAWN.load(Ordering::Acquire);
    let mut started = false;
    let mut more = false;
    for p in &mut s.pairs {
        if !p.revoked || p.drain_dead || p.rebuild_dead || p.rebuild.is_some() || core::uses(p.attempt, withdrawn) {
            continue;
        }
        // R27 (R16-08): still in backoff: keep the intent (retried next Known frame).
        if !wf.may_rebuild(&p.backoff, caps07(p)) {
            more = true;
            continue;
        }
        if started {
            more = true;
            continue;
        }
        // R22: the revoked old live of this pool goes back first.
        if !p.drained {
            match release_old_live(p) {
                Ok(()) => p.drained = true,
                Err(retry) => {
                    more |= retry;
                    continue;
                }
            }
        }
        match start_rebuild(p, stamp, source.clone()) {
            Ok(r) => {
                p.rebuild = Some(r);
                started = true;
            }
            Err(e) => eprintln!("SkyArc 07 deferred re-activation not started: {e}"),
        }
    }
    s.deferred = more;
}

/// R13: the four scene stamps of a pair's frame (218: one Scene snapshot;
/// beacons, car lights, fire, lightning come from uniforms / static geometry).
fn scene_stamps(f: &Frame) -> admit07::SceneStamps07 {
    admit07::SceneStamps07 { publisher: f.key.snapshot, accel: f.acceleration, blocks: f.blocks, lights: f.key.snapshot }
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

/// C02 R11 consistent-frame decision (mandatory since R9), called once per
/// command buffer; the result is frozen for all three passes. `Selector07`
/// owns the frozen light ticket and the refusal cache (key AND route).
/// `Selector07::decide` -> Decision07: Table (flags may be set), Original
/// (flags 0, A over the current world), NoCommit (world / AS / blocks /
/// lights generations disagree: the whole command buffer is isolated, the
/// host keeps the previous complete frame; never "flags 0" over mixed data).
/// Passes: survey / flight and aircraft sunlight are main-view passes, the
/// planar reflection is the mirror pass; all three bind this one Frame07.
fn admit_frame(p: &mut Pair, ticket: layout::Ticket, sun: &[f32; 4], optics: f32, period: u32) -> admit07::Decision07 {
    let pass = light07::PassBind { snapshot: ticket.snapshot, epoch: ticket.epoch };
    let stamps = admit07::Stamps07 {
        publisher: p.frame.key.snapshot,
        accel: p.frame.acceleration,
        blocks: p.frame.blocks,
        // 218: beacons, car lights, fire, lightning come from this frame's
        // uniforms or static geometry; no separately uploaded light buffer.
        lights: p.frame.key.snapshot,
        dir_snapshot: ticket.snapshot,
        dir_epoch: ticket.epoch,
        ticket_snapshot: p.key.snapshot,
        ticket_epoch: p.key.epoch,
        binding_ok: true,
        pass,
    };
    let passes = [
        (light07::PassKind::Main, pass),
        (light07::PassKind::Mirror, pass),
        (light07::PassKind::Main, pass),
    ];
    let uniform = admit07::UniformSun::from_uniform(*sun);
    // R16 C02: after binding, the frame uniform must still be the canonical
    // light the ticket was admitted for; otherwise the original query.
    if !admit07::bind_canon(&p.canon, uniform) {
        return admit07::Decision07::Original;
    }
    p.selector.decide(&p.admitted, uniform, optics, period, &p.blocks, &stamps, &passes)
}

/// R23 (S6 R22 `Tracker::drain_revoked`): the ONE path that drains a revoked
/// old live generation of this pair's pool (ordinary cancel and permanent
/// withdrawal alike). Called under the Slot lock only when this pair's writer
/// has really exited (no Running / Staged re-activation: joined, workspace
/// returned, P2 end done). S6 checks P2 health and pool_release (need over the
/// whole ring and retiring leases), the revoked terminal state of the live
/// ticket, discards only a same-ticket revoked stage, and releases the old live
/// once. Ok(()) = Reissue (a new admission may start); Err(true) = Waiting
/// (keep the old ticket, retry next frame / poll); Err(false) = Disabled or
/// refused (stays A; an independent pool surrender is the only way on).
fn release_old_live(p: &mut Pair) -> Result<(), bool> {
    if p.rebuild.is_some() {
        return Err(true);
    }
    let solar = p.solar.clone();
    let mut sol = lock_solar(&solar);
    match p.tracker.drain_revoked(&mut *sol, true) {
        Ok(dirty::Drain::Reissue) => Ok(()),
        Ok(dirty::Drain::Waiting) => Err(true),
        Ok(dirty::Drain::Disabled) => Err(false),
        Err(e) => {
            eprintln!("SkyArc 07 revoked live not drained ({e:?}); pair stays on original hardware RT");
            Err(false)
        }
    }
}

/// R23: keep draining every revoked pair (not only on resume), so a Waiting
/// drain is retried as completions arrive. Returns true if any is still
/// waiting. Pairs whose drain was refused for good are marked `drain_dead`.
fn drain_revoked_pairs(s: &mut Inner) -> bool {
    let mut waiting = false;
    for p in &mut s.pairs {
        if !p.revoked || p.drained || p.drain_dead || p.rebuild.is_some() {
            continue;
        }
        match release_old_live(p) {
            Ok(()) => p.drained = true,
            Err(true) => waiting = true,
            Err(false) => p.drain_dead = true,
        }
    }
    waiting
}

/// Start a re-activation: new S6 plan (same world / snapshot, new epoch) on
/// this thread, full P2 build on a background thread inside S6
/// `with_rebuilt_points` (the producer's Vec lives only for that callback).
fn start_rebuild(p: &mut Pair, stamp: dirty::AsStamp, source: PointSource) -> Result<Rebuild, String> {
    // R29 (N07-R28-04): a budgeted re-activation needs its own reservation for
    // the recovery point stream (capacity + producer scratch) BEFORE dispatch;
    // that reservation is not wired (and 218 has no producer), so it stays A.
    // No ticket is issued. The R28 per-ticket arming below is kept for when
    // the reservation lands (then it must go through arm_ticket_limits).
    if p.held.is_some() {
        return Err("budgeted re-activation: recovery point-stream reservation not wired; original hardware RT".into());
    }
    if p.rebuild_dead {
        return Err("re-activation retry limit reached for this world; original hardware RT".into());
    }
    // S6 R8: start and re-issue go through the same begin_paths with the same
    // dependencies, the same PathChoice and the real stamp (new epoch, same
    // ABI, backend and paths); activation again needs confirm_paths(actual).
    // R24: the same actual-route re-check as the first build, before the
    // ticket (a gather-free admission never re-issues onto a gathering route).
    recheck_route(&lock_solar(&p.solar), &p.schedule, p.gather_spec.as_ref(), p.period)?;
    let plan = Arc::new(
        p.tracker
            .begin_paths(p.request, p.view, Inventory::default(), &[], p.deps, Some(stamp), p.paths)
            .map_err(|e| format!("S6 begin_paths {e:?}"))?,
    );
    if plan.abi() != p.abi || !plan.matches_backend(p.columns, p.deps.direct, p.deps.runs) {
        let _ = p.tracker.abort(plan.ticket());
        return Err("S6 re-issue ABI / backend changed".into());
    }
    // R26 (C02 Backoff07): the ticket S6 just issued must be accepted by this
    // direction's backoff (not waiting, nothing in flight, above the revoke
    // floor and the last started epoch), else it is aborted unused.
    if !p.backoff.on_rebuild_started(plan.key().epoch) {
        let _ = p.tracker.abort(plan.ticket());
        return Err("C02 backoff refused the re-issued ticket".into());
    }
    let (resident, backend) = {
        let sol = lock_solar(&p.solar);
        (sol.resident(), sol.backend())
    };
    let req = match plan.upload(resident) {
        Ok(r) => r,
        Err(e) => {
            let _ = p.tracker.abort(plan.ticket());
            rebuild_failed(p, plan.key().epoch); // R26/R29
            return Err(format!("S6 upload {e:?}"));
        }
    };
    // R10: 218 has no stable object IDs, so a re-activation is a whole build
    // only. A local grant (Some ids, empty set included) would send P2 down its
    // local path, which without the S6/P1 cursor seal is disabled for Whole;
    // never mix a local scope with a full point stream. Abort: pair stays A.
    // (S6 upload already checked matches_scope for this resident.)
    if req.coarse().is_some() {
        let _ = p.tracker.abort(plan.ticket());
        rebuild_failed(p, plan.key().epoch); // R26/R29
        return Err("S6 issued a local grant; 218 re-activation is whole-build only".into());
    }
    // R18 (S6): the job carries ONE struct, resource first and the SceneUse
    // last, so the scene's use token is the last thing this thread drops
    // (also on failure / panic unwinding).
    // R28 (N07-R27-01/02): a budgeted re-activation arms the SAME per-ticket
    // proof as the first build, before any checkout allocation. Dusk: the
    // approved limits for this ticket, here under the Solar lock. Day: S1
    // freeze_day needs the borrowed points, so it runs inside the
    // with_rebuilt_points callback, before the build, under the same Solar
    // mutex, locked just before the build; a refusal returns Rejected (no
    // build, no receipt).
    // A RingBusy re-entry re-uses the staged ticket: nothing is re-frozen.
    let day_freeze = match p.held {
        Some(_) if p.period == DAY => {
            let flags = if p.attempt.dayproj_mib != 0 { FLAG_UPPER } else { FLAG_UPPER | FLAG_LOWER };
            Some((flags, (p.attempt.dayproj_mib as usize) << 20))
        }
        Some(h) => {
            lock_solar(&p.solar).arm_dusk_limit(plan.ticket(), h.items.dusk, h.items.bins);
            None
        }
        None => None,
    };
    let carry = RebuildCarry { solar: p.solar.clone(), scene_use: p.scene_use.clone() };
    let schedule = p.schedule;
    let job_plan = plan.clone();
    let spawned = std::thread::Builder::new().name("solar07-rebuild".into()).spawn(move || {
        let carry = carry; // capture the struct whole (edition-2021 closures split fields)
        // R23 (S6/P2): the plan itself is the Guard (credentialed, gives
        // Whole its local_plan); no anonymous liveness closure.
        let live: Live = job_plan.clone();
        let scope = req.coarse().map_or(Scope::All, Scope::Coarse);
        let cell: &Mutex<Solar<Mem, Key>> = &carry.solar;
        let direct_plan = job_plan.clone();
        job_plan.with_rebuilt_points(stamp, || source(), |tris| {
            if let Some((flags, scratch)) = day_freeze {
                match super::upper::freeze_day(&job_plan, &req, stamp, tris, &schedule, flags, scratch) {
                    Ok(frozen) => cell.lock().unwrap_or_else(|e| e.into_inner()).arm_frozen_day(frozen),
                    Err(e) => return Outcome::Rejected(e),
                }
            }
            match backend {
            Backend::Whole => {
                let grant = Grant { key: req.key(), ticket: req.layout_ticket(), base: resident, scope, live };
                Solar::build_shared(cell, req.view(), tris, &grant, &schedule, &Policy::default())
            }
            Backend::Direct => {
                let grant = DirectGrant { plan: direct_plan, base: resident, scope, live };
                Solar::build_direct_shared(cell, req.view(), tris, &grant, &schedule, &Policy::default())
            }
            }
        })
    });
    match spawned {
        Ok(handle) => {
            p.built_for = Some(scene_stamps(&p.frame));
            Ok(Rebuild::Running { plan, handle })
        }
        Err(e) => {
            let _ = p.tracker.abort(plan.ticket());
            rebuild_failed(p, plan.key().epoch); // R26/R29
            Err(format!("spawn {e}"))
        }
    }
}


/// R21 (S6 R20b): physical, permanent withdrawal of one pair: S6
/// `Tracker::withdraw` (current, previous, every ticket of this Tracker; no
/// further begin / publish / old-table loan), selector and memo cleared, a
/// Staged candidate's ticket aborted. A Running re-activation is NOT dropped:
/// its JoinHandle stays in `p.rebuild` until `settle` sees it finished and
/// joins it (proof of exit); it can never be published. Idempotent.
fn withdraw_pair(p: &mut Pair) {
    p.tracker.withdraw();
    if matches!(p.rebuild, Some(Rebuild::Staged { .. })) {
        if let Some(Rebuild::Staged { plan }) = p.rebuild.take() {
            let _ = p.tracker.abort(plan.ticket());
            rebuild_failed(p, plan.key().epoch); // R26/R29
        }
    }
    p.revoked = true;
    p.drained = false; // R23: a new revocation must be drained again
    p.memo = None;
    p.selector.revoke();
}

/// R21: the tracker / selector / memo half of `withdraw_pair`, for callers that
/// already own the rebuild state.
fn withdraw_pair_tracker_only(p: &mut Pair) {
    p.tracker.withdraw();
    p.revoked = true;
    p.drained = false; // R23: a new revocation must be drained again
    p.memo = None;
    p.selector.revoke();
}

/// R20b (N07-R8-02): which withdrawable feature a P2 PathMismatch is about
/// (P2 Paths bit order: 0 direct, 1 rows, 2 runs, 3 day_projection, 11 cluster).
/// A feature the attempt did not request is never blamed; R30: anything else
/// blames nothing (no ladder guess).
fn mismatch_feature(requested: u32, actual: u32, a: core::Attempt) -> Option<u32> {
    // R31 (N07-R30-01): ALL lost monitored features of THIS attempt are
    // collected (union), not just the first; anything the attempt did not
    // request, a superset path (lost == 0) or only non-withdrawable bits
    // blame nothing (None ⇒ plain abort of this ticket). Never the ladder.
    let lost = requested & !actual;
    let mut bits = 0u32;
    for (path, used, feature) in [
        (1u32 << 3, a.dayproj_mib != 0, core::F_DAYPROJ),
        (1 << 11, a.quad2, core::F_QUAD2),
        (1 << 2, a.runs, core::F_RUNS),
        (1, a.direct, core::F_DIRECT),
        (1 << 1, a.rows, core::F_ROWS),
    ] {
        if lost & path != 0 && used {
            bits |= feature;
        }
    }
    (bits != 0).then_some(bits)
}

/// R28 (J07-R27-02): phase 1 of the frame boundary. Only a Running job that
/// has really exited is joined (proof of exit); an unfinished one stays.
/// Success with the confirmed path becomes Staged (published only later, in
/// settle, after the faults of BOTH directions were merged); a failure is
/// recorded against THIS ticket (abort_with_fault, no guessed bit for a
/// generic refusal) so consume_faults can act on it in the same lock before
/// anything is published or re-issued. A withdrawn recipe is left to settle.
fn collect_finished(p: &mut Pair) {
    if !matches!(&p.rebuild, Some(Rebuild::Running { handle, .. }) if handle.is_finished()) {
        return;
    }
    if core::uses(p.attempt, WITHDRAWN.load(Ordering::Acquire)) || p.tracker.withdrawn() {
        return;
    }
    let Some(Rebuild::Running { plan, handle }) = p.rebuild.take() else {
        return;
    };
    match handle.join() {
        // S6 R8: the path that really ran must equal the ticket's.
        Ok(Ok(Outcome::Staged { actual, .. })) => match plan.confirm_paths(actual) {
            Ok(()) => p.rebuild = Some(Rebuild::Staged { plan }),
            Err(e) => {
                // R29 (N07-R28-03): a path not confirmed by S6 names no lost
                // feature: plain abort of this ticket, no guessed bit.
                let _ = p.tracker.abort(plan.ticket());
                rebuild_failed(p, plan.key().epoch); // R26/R29
                eprintln!("SkyArc 07 re-activation path not confirmed ({e:?}), actual={actual:#x}");
            }
        },
        other => {
            // P2 R8 / R20b (N07-R8-02): withdraw the feature that ACTUALLY
            // failed to run (requested vs actual Paths bits), not the ladder head.
            let mut bit = None;
            if let Ok(Ok(Outcome::PathMismatch { requested, actual })) = &other {
                bit = mismatch_feature(*requested, *actual, p.attempt);
            }
            // R30 (N07-R29-01): P2 Rejected(Pool) is also the pool-level surrender
            // state; it does not prove that Direct itself was lost (S6
            // collect_path_fault, not wired). No bit: only this ticket is aborted
            // (the pair stays A; a short mapping or bad slot is never a Direct fault).
            // R25: only a genuine fault of the attempt this Tracker still owns
            // is recorded (with its ticket); otherwise a plain abort.
            abort_with_fault(p, plan.ticket(), bit);
            rebuild_failed(p, plan.key().epoch); // R26/R29
            eprintln!("SkyArc 07 re-activation build failed: {other:?}");
        }
    }
}

/// R28 (J07-R27-02): phase 2, in the same Slot lock and under a Known world
/// only: every recorded fault is checked against its own ticket / published
/// generation (take_pair_fault) and the merged bits are withdrawn at once
/// (withdraw_locked per merged bit: sticky update, every dependent pair, intent and
/// candidate dropped) BEFORE any publish or re-issue. Two same-bit faults
/// withdraw once; a direction that does not use the bit is untouched.
fn consume_faults(s: &mut Inner) {
    let mut bits = 0u32;
    for p in &mut s.pairs {
        if let Some(bit) = take_pair_fault(p) {
            bits |= bit;
        }
    }
    let mut rest = bits;
    while rest != 0 {
        let bit = rest & rest.wrapping_neg();
        withdraw_locked(s, bit);
        rest &= rest - 1;
    }
}

/// Frame boundary, phase 3: activate a finished re-activation through S6 publish.
fn settle(p: &mut Pair, wf: &admit07::WorldFreeze07) {
    let Some(state) = p.rebuild.take() else {
        return;
    };
    // R20b/R21 (N07-R7-02, S6 R20b): a withdrawn recipe is never activated. A
    // Running job is consumed only when it has really finished (joined: the
    // proof of exit); until then it stays here. Staged is aborted at once.
    if core::uses(p.attempt, WITHDRAWN.load(Ordering::Acquire)) || p.tracker.withdrawn() {
        withdraw_pair_tracker_only(p);
        match state {
            Rebuild::Running { plan, handle } => {
                if !handle.is_finished() {
                    p.rebuild = Some(Rebuild::Running { plan, handle });
                    return;
                }
                let _ = handle.join();
                let _ = p.tracker.abort(plan.ticket());
                rebuild_failed(p, plan.key().epoch); // R26/R29
            }
            Rebuild::Staged { plan } => {
                let _ = p.tracker.abort(plan.ticket());
                rebuild_failed(p, plan.key().epoch); // R26/R29
            }
        }
        eprintln!("SkyArc 07 re-activation dropped: its recipe was withdrawn (job exited)");
        return;
    }
    // R29 (N07-R28-03): ONE collection cut per frame — begin phase 1. A job
    // still Running at that cut (even if it finished since) stays for the next
    // frame; settle never joins, so no fault can appear after the merge.
    let plan = match state {
        Rebuild::Running { plan, handle } => {
            p.rebuild = Some(Rebuild::Running { plan, handle });
            return;
        }
        Rebuild::Staged { plan } => plan,
    };
    let frame = Frame { key: plan.key(), ..p.frame };
    // R21 (S6 R20b): under the Slot lock, the candidate's ticket must still be
    // this Tracker's current one (no later cancel / withdraw / re-issue).
    if !p.tracker.current(plan.ticket()) {
        let _ = p.tracker.abort(plan.ticket());
        rebuild_failed(p, plan.key().epoch); // R26/R29
        eprintln!("SkyArc 07 re-activation dropped: ticket no longer current");
        return;
    }
    // R13 C02 publish_gate: the candidate was built for `p.built_for` (stamps
    // captured when the rebuild started); only Publish may swap the live pair.
    // KeepOld / NoCommit: drop the candidate (S6 abort), keep the old pair and
    // its in-flight pages untouched; the frame decision stays at frame start.
    // R23 (C02 publish_world): `now` is the CURRENT external world, never the
    // candidate's own stamps; built_for is what the rebuild started for.
    // R24 (C02 R24 §2 ②): an Unknown world never reaches publish_world: the
    // candidate's own stamps are never passed as `now`; KeepOld directly.
    // R26 (C02 R25 unified token): every forbidden-publish branch is C02's,
    // in C02's order (NoCommit world, Unknown, withdrawn, not current, no
    // built_for, mixed / not the frozen world, revoked or superseded in
    // flight per this direction's Backoff07). The result is reported back to
    // the backoff exactly once.
    let epoch = plan.key().epoch;
    let verdict = wf.publish(
        &p.backoff,
        &admit07::PublishIn07 {
            built_for: p.built_for,
            ticket_epoch: epoch,
            ticket_current: p.tracker.current(plan.ticket()),
            withdrawn: p.tracker.withdrawn() || core::uses(p.attempt, WITHDRAWN.load(Ordering::Acquire)),
        },
    );
    if verdict != admit07::Publish07::Publish {
        let _ = p.tracker.abort(plan.ticket());
        rebuild_failed(p, epoch); // R29
        // R20: hand the refusal to the next frame decision (Rebuild07).
        p.gate = Some(verdict.as_gate());
        eprintln!("SkyArc 07 re-activation not published: {verdict:?}");
        return;
    }
    // R26 (N07-R25-03, J07 prerequisite): a re-activation passes the same
    // item-by-item receipt check as the first build, on every entry
    // (RingBusy re-entry included), before activate; refused ⇒ this ticket is
    // aborted and nothing of it goes live.
    if let Some(held) = p.held {
        let receipt = lock_solar(&p.solar).last_charge();
        if let Err(e) = charge_fits(receipt.as_ref(), &held, p.period == DAY) {
            // R28 (N07-R27-01, J07-R27-02): a refused receipt names no feature,
            // so no bit is guessed (a generic refusal must not withdraw an
            // unrelated feature of the other direction). This ticket is aborted
            // and the pair is marked non-retriable (rebuild_dead: A until the
            // next Scene::build) — never an unbounded same-config retry.
            let _ = p.tracker.abort(plan.ticket());
            p.rebuild_dead = true;
            rebuild_failed(p, epoch); // R29
            eprintln!("SkyArc 07 re-activation receipt refused: {e}");
            return;
        }
    }
    let solar = p.solar.clone();
    let mut sol = lock_solar(&solar);
    let outcome = activate(&mut sol, &mut p.tracker, &plan, &frame);
    drop(sol);
    match outcome {
        Activate::Live { .. } => {
            p.backoff.on_rebuild_finished(epoch, true); // R26
            p.fails = 0; // R29: a published re-activation resets the retry count
            p.key = plan.key();
            p.drained = false; // R23: a new live generation; drain state resets
            p.frame = frame;
            p.memo = None;
            // R21 (S6 R20b): Live alone does not restore the pair: the ticket
            // must still be authorized and the recipe not withdrawn meanwhile.
            p.revoked = !(plan.ticket().authorized()
                && !p.tracker.withdrawn()
                && !core::uses(p.attempt, WITHDRAWN.load(Ordering::Acquire)));
            // New ticket: the C02 frozen light ticket is re-made next frame.
            p.selector.revoke();
            eprintln!("SkyArc 07 re-activated snapshot={} epoch={}", p.key.snapshot, p.key.epoch);
        }
        Activate::RingBusy => p.rebuild = Some(Rebuild::Staged { plan }),
        other => {
            // R8: refused (NoMemory / Refused / ...): drop the next ladder feature.
            // R25: bound to this ticket through S6 abort_fault.
            // R29 (N07-R28-03): an activation refusal names no feature: only
            // this ticket is aborted, no guessed bit (never withdraws a healthy
            // feature of the other direction).
            let _ = p.tracker.abort(plan.ticket());
            rebuild_failed(p, epoch); // R29 // R26
            eprintln!("SkyArc 07 re-activation refused: {other:?}");
        }
    }
}

/// R25 (S6 R24): a fault and what produced it. `Attempt` = a re-activation
/// ticket that S6 `abort_fault` accepted; consumed only by `take_fault` on
/// the same ticket. `Live` (R26) = a frame-time ABI fault of the published
/// table, bound to its authorized ticket; consumed only while still `same`.
#[derive(Clone, Debug)]
enum Fault07 {
    Attempt(u32, dirty::Ticket),
    Live(u32, dirty::Ticket),
}

/// R25: genuine attempt failure. `abort_fault` succeeds only for the attempt
/// this Tracker still owns (owns_attempt) and then aborts it; only then is the
/// (bit, ticket) kept. No bit, not owned, or already superseded ⇒ ordinary
/// abort and no fault (cancel / stale / exit / disabled / Busy never fault).
fn abort_with_fault(p: &mut Pair, t: &dirty::Ticket, bit: Option<u32>) {
    match bit {
        Some(bit) if p.tracker.owns_attempt(t) && p.tracker.abort_fault(t) => p.fault = Some(Fault07::Attempt(bit, t.clone())),
        _ => {
            let _ = p.tracker.abort(t);
        }
    }
}

/// R25: consume a pair's fault under the Slot lock and a Known world. An
/// attempt fault needs S6 `take_fault(&ticket)` (fails once a reissue, cancel,
/// invalidation, drain or pool change made it stale); a live fault needs the
/// same live generation. Anything else is dropped, never carried to a new table.
fn take_pair_fault(p: &mut Pair) -> Option<u32> {
    match p.fault.take()? {
        Fault07::Attempt(bit, t) => p.tracker.take_fault(&t).then_some(bit),
        Fault07::Live(bit, t) => p.tracker.authorized_ticket(p.key).is_some_and(|a| a.same(&t)).then_some(bit),
    }
}

/// Release finished frames oldest first; P2 needs an in-order watermark.
fn release(s: &mut Inner) {
    let runs: Vec<Run> = s
        .inflight
        .iter()
        .map(|(_, c, _)| match c.as_ref().map(|c| c.status()) {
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

/// SS07 tier "1" views: day 2048² @ 2 m, low sun 3072×1024 @ 1 m (or S2
/// dusk_view), Kovik centroid. Shared by admission and build (same grid).
fn period_view(period: u32, sun: V, cfg: &Config) -> Result<(View, u64), String> {
    use sky_world::kovik::{H, W, X, Z};
    let centre = [X as f64 + 8. * (W - 1) as f64, 96., Z as f64 + 8. * (H - 1) as f64];
    if period == DAY {
        Ok((View::new(sun, centre, [2048, 2048], 2.0, 2.0).map_err(|e| format!("view {e:?}"))?, 1))
    } else if cfg.aniso {
        Ok((super::lower::dusk_view(sun, centre).ok_or("S2 dusk_view")?, 3))
    } else {
        Ok((View::new(sun, centre, [3072, 1024], 1.0, 1.0).map_err(|e| format!("view {e:?}"))?, 2))
    }
}

/// R15/R16 budget of one Slot::build (`--solar07-budget-mib`; never defaulted).
#[derive(Clone, Copy, Debug)]
struct Budget {
    limit: u64,
    /// The final AS point stream, owned by the host, charged once by P2.
    stream: u64,
    share: bool,
    /// R16: bytes still held by older live Slots (their pools are not freed
    /// until their last reference ends) — charged in full, never as zero.
    retained_old: u64,
}
/// R16: one direction's admitted split for one ladder attempt (P2 PeakSplit,
/// normal and low-memory), and which of the two P2 admitted.
#[derive(Clone, Copy, Debug)]
struct Reserve {
    normal: upload::PeakSplit,
    low_split: upload::PeakSplit,
    /// P2 low_memory_plan + Solar::low_memory(true) were admitted.
    low: bool,
    /// R24: both splits were computed with SplitOpts.dusk_indexed = true
    /// (this direction admitted as gather-free); try_pair / start_rebuild
    /// must then confirm the actual route (`gather_free_for`) or refuse.
    gather_free: bool,
}
impl Reserve {
    fn held(&self) -> upload::PeakSplit {
        if self.low { self.low_split } else { self.normal }
    }
}
/// R16: what Slot::build hands build_pair for one direction under a budget.
#[derive(Clone, Copy, Debug)]
struct Admit {
    budget: Budget,
    /// The other direction: its held split if built, its planned split if not
    /// yet built, None if it runs A.
    other: Option<Reserve>,
    /// First admitted rung and P2's admission for it.
    start: usize,
    first: Reserve,
    /// The other direction is already built: a recipe change must fit BOTH.
    need_both: bool,
}

/// R16 conservative allocation overheads handed to P2: every GPU and CPU
/// allocation is rounded up to, and charged one extra, 16 KiB VM page (the
/// Apple-silicon page size). This is an upper bound by construction, not a
/// measurement; P2 rejects a non-power-of-two alignment itself.
const OVERHEADS: upload::Overheads = upload::Overheads { gpu_align: 16 * 1024, per_alloc_meta: 16 * 1024 };

/// R15: PeakSpec of one attempt from the owners' own no-allocation bounds;
/// any bound an owner cannot give makes the attempt unprovable (refused while
/// a budget is set, never estimated by M2). R16: the Direct ledger uses S6
/// `direct_bound` with P2's exported RING_CAPACITY (no guessed ring size).
fn attempt_spec(
    period: u32,
    view: &View,
    a: core::Attempt,
    cfg: &Config,
    triangles: usize,
    plan: &upload::Plan,
) -> Result<upload::PeakSpec, String> {
    let columns = core::attempt_columns(*cfg, period, a);
    let columns_words = layout::tail_words(view.grid, columns).ok_or("P1 tail_words refused the grid")?;
    let projection_bytes = if a.dayproj_mib != 0 {
        Some(
            super::upper::projection_bound(view.grid, triangles, None, (a.dayproj_mib as usize) << 20)
                .map_err(|e| format!("S1 projection_bound {e:?}"))?,
        )
    } else {
        None // P2 counts a disabled projection as zero
    };
    let dusk = super::lower::dusk_bytes_per_thread(view.grid, plan.strip_rows)
        .map_err(|e| format!("S2 dusk_bytes_per_thread {e:?}"))?;
    let s3 = super::index::s3_staging_bytes(PAGE_CAP, a.direct, a.runs || a.quad2, false)
        .map_err(|e| format!("S3 s3_staging_bytes {e:?}"))?;
    let ledger = if a.direct {
        dirty::direct_bound(PAGE_CAP, upload::RING_CAPACITY, 0).ok_or("S6 direct_bound refused (no bound)")?
    } else {
        0
    };
    let rows = plan.strip_rows.max(1);
    Ok(upload::PeakSpec {
        base: upload::PeakInput {
            grid: view.grid,
            columns_words,
            triangles,
            bands_per_tri: view.grid[1].div_ceil(rows).max(1) as usize,
        },
        authorised_cells: None,
        projection_bytes,
        dusk_bytes_per_thread: Some(dusk),
        s3_staging_bytes: s3,
        ledger_bytes: ledger,
    })
}

/// R16: P2 `candidate_split` (no Solar, no allocation; P2 holds the ring
/// capacity and the P1 bound items) for one attempt, normal and low-memory.
fn attempt_splits(period: u32, sun: V, a: core::Attempt, cfg: &Config, triangles: usize, force_gather: bool) -> Result<Reserve, String> {
    let (view, _) = period_view(period, sun, cfg)?;
    let shape = upload::Shape {
        page_cap: PAGE_CAP,
        flags: if a.dayproj_mib != 0 { FLAG_UPPER } else { FLAG_UPPER | FLAG_LOWER },
        columns: core::attempt_columns(*cfg, period, a),
        direct: a.direct,
        slim: false,
    };
    let normal = upload::Plan { strip_rows: 128, threads: 2, window: 3, fused: cfg.fused, ..upload::Plan::default() };
    let low = upload::low_memory_plan(&normal);
    let batched = a.runs || a.quad2;
    // R25 (P2 R24 gather_free_route, wired): the route this direction will
    // REALLY take, per schedule (normal, low), for this attempt's actual
    // recipe, from the same pre-plan Job::run and S3 borrow_for use — no
    // Solar, no blanket day/dusk switch (P2 decides per direction: Day needs
    // flags 3 + full + unfused + Quad::Off + no projection; Dusk PAGE_DUSK +
    // STRIP_REUSE + unfused + Quad::Off + no projection). When the two
    // schedules disagree, the HIGHER (gathering) peak is kept for both, since
    // the low-memory fallback re-checks inside the same reservation.
    // `force_gather` = a re-admission after the actual route gathered.
    let day = period == DAY;
    let route = |plan: &upload::Plan| {
        let ask = upload::RouteAsk {
            flags: shape.flags,
            full: true,     // 218: whole builds only (no authorised cells)
            fused: plan.fused,
            quad_off: true, // try_pair never sets a P2 Quad (quad2 is PageOrder only)
            projection: a.dayproj_mib != 0, // configured projection forbids it
        };
        upload::gather_free_route(&ask, day)
    };
    let (free_normal, free_low) = (route(&normal), route(&low));
    let gather_free = !force_gather && free_normal && free_low;
    if free_normal != free_low {
        eprintln!("SkyArc 07 gather-free routes differ (normal={free_normal} low={free_low}): higher peak kept");
    }
    let split = |plan: &upload::Plan, low_memory: bool| -> Result<upload::PeakSplit, String> {
        let spec = attempt_spec(period, &view, a, cfg, triangles, plan)?;
        let opts = upload::SplitOpts { low_memory, batched, dusk_indexed: gather_free };
        upload::candidate_split(&shape, plan, &spec, &OVERHEADS, &opts).map_err(|e| format!("P2 candidate_split {e:?}"))
    };
    Ok(Reserve { normal: split(&normal, false)?, low_split: split(&low, true)?, low: false, gather_free })
}

/// R26/R27 (N07-R25-03, N07-R26-02/06; P2 R26 BuildCharge): the build's
/// ACTUAL receipt against the split admitted for THIS ticket. Refused (the
/// caller aborts the ticket, never activates) when: no receipt; `over`;
/// day direction without a FROZEN and COMPLETE receipt (S1 FrozenDay judged
/// ticket, recipe, workers, scatter proof and frozen bounds); any item above
/// its admitted bound — CSR peak ≤ bins, day peak ≤ exclusive, dusk workers'
/// summed peak ≤ dusk, projection actual ≤ the ADMITTED projection item (not
/// only the receipt's own reservation), scratch actual ≤ workspace + build,
/// total actual peak ≤ resident + workspace + exclusive + build (each held
/// amount counted once, as admitted). A zero bound with a non-zero peak
/// refuses; no estimate is accepted as a receipt.
fn charge_fits(c: Option<&upload::BuildCharge>, held: &upload::PeakSplit, day: bool) -> Result<(), String> {
    let c = c.ok_or("no P2 build receipt")?;
    if c.over {
        return Err(format!("P2 receipt over: {c:?}"));
    }
    // R28 (N07-R27-02): BOTH directions need a complete receipt for THIS
    // direction (day: S1 FrozenDay; dusk: P2 arm_dusk_limit, ticket-checked).
    if !c.complete || c.direction_day != Some(day) {
        return Err(format!("receipt not complete for this direction (complete={} direction_day={:?} want_day={day})", c.complete, c.direction_day));
    }
    if day && !c.frozen {
        return Err("day receipt not judged by S1 FrozenDay".into());
    }
    let sum = |xs: &[u64]| xs.iter().try_fold(0u64, |a, &x| a.checked_add(x)).unwrap_or(u64::MAX);
    let checks = [
        ("csr_peak", c.csr_peak, held.items.bins),
        ("day_peak", c.day_peak, held.exclusive),
        ("dusk_peak", c.dusk_peak, held.items.dusk),
        ("projection_actual", c.projection_actual, c.projection_reserved.min(held.items.projection)),
        // R28 (N07-R27-03): planes and gather each against their own item.
        ("planes_actual", c.planes_actual, held.items.planes),
        ("gather_actual", c.gather_actual, held.items.gather),
        // R29 (N07-R28-01): scratch includes the CSR columns, which are charged
        // to exclusive; a legal CSR must not eat the plane / build allowance.
        ("scratch_actual", c.scratch_actual, sum(&[held.workspace, held.exclusive, held.build])),
        // R29 (N07-R28-01): the transient total may not borrow resident slack.
        // R30 (N07-R29-04): only the items total_peak really measures (day peak,
        // dusk peak, planes, gather); unmeasured build items (claimed, work,
        // local, plain workers) can no longer absorb an overrun.
        ("total_peak", c.total_peak, sum(&[held.exclusive, held.items.dusk, held.items.planes, held.items.gather])),
    ];
    for (name, got, bound) in checks {
        if got > bound {
            return Err(format!("{name} {got} > admitted {bound}"));
        }
    }
    Ok(())
}

/// R29 (N07-R28-04): hard retry cap per pair and world (C02 RETRY_LIMIT is 3;
/// M2 keeps its own count because may_rebuild does not consult `exhausted`).
const REBUILD_LIMIT: u8 = 3;

/// R29: every failed / dropped re-activation goes through here: the C02
/// backoff learns it (on_rebuild_finished(false)) and the pair's count grows;
/// at REBUILD_LIMIT the pair stops (rebuild_dead) until the next Scene::build,
/// whatever later resume calls say. A deterministic freeze refusal is one such
/// failure, so it can no longer loop.
fn rebuild_failed(p: &mut Pair, epoch: u32) {
    p.backoff.on_rebuild_finished(epoch, false);
    p.fails = p.fails.saturating_add(1);
    if p.fails >= REBUILD_LIMIT {
        p.rebuild_dead = true;
    }
}

/// R25: marker of a refused actual route; build_pair re-admits the same rung
/// with the gathering peak and retries it under a new Solar and a new ticket.
const ROUTE_GATHERS: &str = "P2 gather_free_for: admitted gather-free, actual route gathers";

/// R24/R25: the actual-route re-check (P2 `Solar::gather_free_for`, the same
/// pre-plan as Job::run, on the configured Solar and the schedule really
/// used). Admitted gather-free but the real route gathers ⇒ refused BEFORE
/// any ticket (never issued under a gather-free reservation). Admitted
/// conservatively ⇒ always allowed (the reservation covers both).
fn recheck_route(sol: &Solar<Mem, Key>, schedule: &upload::Plan, spec: Option<&upload::PeakSpec>, period: u32) -> Result<(), String> {
    match spec {
        Some(spec) if !sol.gather_free_for(schedule, spec, period == DAY) => Err(ROUTE_GATHERS.into()),
        _ => Ok(()),
    }
}

fn direction(period: u32) -> upload::Direction {
    if period == DAY { upload::Direction::Day } else { upload::Direction::Dusk }
}

/// R16: P2 `admit_pair_pools` for `cur` (this direction) against `oth` (the
/// other direction's held or planned split; None = the other runs A). No pool
/// exists yet inside this Slot (pools None); older Slots are `retained_old`.
fn admit_with(cur_period: u32, cur: &Reserve, oth: Option<&Reserve>, b: Budget) -> Result<upload::PairAdmit, String> {
    let zero = upload::PeakSplit::default();
    let (o_n, o_l) = oth.map_or((zero, zero), |o| (o.held(), o.held()));
    let (day, day_low, dusk, dusk_low) = if cur_period == DAY {
        (cur.normal, cur.low_split, o_n, o_l)
    } else {
        (o_n, o_l, cur.normal, cur.low_split)
    };
    let p = upload::PairInput {
        day,
        dusk,
        day_low,
        dusk_low,
        shared_scratch: b.share,
        stream_bytes: b.stream,
        retained_old: b.retained_old,
    };
    upload::admit_pair_pools(&p, None, None, direction(cur_period), b.limit).map_err(|e| format!("P2 admit_pair_pools {e:?}"))
}

/// The low flag P2 chose for direction `period` in an admission.
fn low_of(adm: &upload::PairAdmit, period: u32) -> Option<bool> {
    match *adm {
        upload::PairAdmit::Both { day_low, dusk_low, .. } => Some(if period == DAY { day_low } else { dusk_low }),
        upload::PairAdmit::Only { dir, low, .. } if dir == direction(period) => Some(low),
        _ => None,
    }
}

/// R16 joint admission, before any allocation or ticket, through P2 only.
/// `dirs[0]` = current direction (active, else S6 profile order). Current at
/// its best rung while the other walks down; P2 `Only{current}` is kept as the
/// fallback while looking for `Both`; then the current walks down alone.
/// Returns per direction the admitted (rung, Reserve with P2's low choice).
fn admit_pair(dirs: &[(u32, V)], cfg: &Config, triangles: usize, b: Budget) -> Vec<Option<(usize, Reserve)>> {
    let ladders: Vec<Vec<core::Attempt>> = dirs
        .iter()
        .map(|&(p, _)| core::ladder(*cfg, p, super::S07_ROW_MASK, !super::S07_SCORE_CAP))
        .collect();
    let res = |k: usize, i: usize| -> Option<Reserve> {
        let (p, sun) = dirs[k];
        attempt_splits(p, sun, ladders[k][i], cfg, triangles, false)
            .map_err(|e| eprintln!("SkyArc 07 budget: attempt {:?} not provable: {e}", ladders[k][i]))
            .ok()
    };
    let mut out = vec![None; dirs.len()];
    if dirs.is_empty() {
        return out;
    }
    let cur_p = dirs[0].0;
    let mut fallback: Option<(usize, Reserve)> = None;
    if dirs.len() > 1 {
        if let Some(c0) = res(0, 0) {
            for oi in 0..ladders[1].len() {
                let Some(o) = res(1, oi) else { continue };
                let oth_p = dirs[1].0;
                // Evaluate with the other's normal split; P2 itself tries its low split.
                let p = upload::PairInput {
                    day: if cur_p == DAY { c0.normal } else { o.normal },
                    dusk: if cur_p == DAY { o.normal } else { c0.normal },
                    day_low: if cur_p == DAY { c0.low_split } else { o.low_split },
                    dusk_low: if cur_p == DAY { o.low_split } else { c0.low_split },
                    shared_scratch: b.share,
                    stream_bytes: b.stream,
                    retained_old: b.retained_old,
                };
                match upload::admit_pair_pools(&p, None, None, direction(cur_p), b.limit) {
                    Ok(adm @ upload::PairAdmit::Both { .. }) => {
                        out[0] = Some((0, Reserve { low: low_of(&adm, cur_p).unwrap_or(false), ..c0 }));
                        out[1] = Some((oi, Reserve { low: low_of(&adm, oth_p).unwrap_or(false), ..o }));
                        return out;
                    }
                    Ok(adm @ upload::PairAdmit::Only { .. }) => {
                        if fallback.is_none() {
                            if let Some(l) = low_of(&adm, cur_p) {
                                fallback = Some((0, Reserve { low: l, ..c0 }));
                            }
                        }
                    }
                    Ok(upload::PairAdmit::Original { .. }) => {}
                    Err(e) => eprintln!("SkyArc 07 budget: P2 admit_pair_pools {e:?}"),
                }
            }
        }
    }
    if fallback.is_some() {
        out[0] = fallback;
        return out;
    }
    for ci in 0..ladders[0].len() {
        let Some(c) = res(0, ci) else { continue };
        match admit_with(cur_p, &c, None, b) {
            Ok(adm) => {
                if let Some(l) = low_of(&adm, cur_p) {
                    out[0] = Some((ci, Reserve { low: l, ..c }));
                    return out;
                }
            }
            Err(e) => eprintln!("SkyArc 07 budget: {e}"),
        }
    }
    out
}

/// SS07 tier "1": day 2048² @ 2 m, low sun 3072×1024 @ 1 m (or S2 dusk_view),
/// Kovik centroid.
///
/// One pair = the first attempt of the fallback ladder that builds, confirms,
/// activates and binds (R8: quad2 off, Direct→Whole, dayproj off = original
/// full projection, runs off, rows off; then A). Every attempt has its own new
/// Tracker, new Solar and a new S6 ticket (a downgrade never reuses the failed
/// candidate or a previous generation).
fn build_pair(
    d: &DeviceRef,
    tris: &[V],
    period: u32,
    sun: V,
    snapshot: u32,
    stamp: dirty::AsStamp,
    cfg: &Config,
    shared: Option<Arc<Mutex<SharedScratch>>>,
    admit: Option<Admit>,
) -> Result<(Pair, Option<Reserve>), String> {
    if core::period_of(sun) != Some(period) {
        return Err("preset sun disagrees with the shader period selector".into());
    }
    // C02 R8 typed blocks directions: the ONLY directions not taken from the
    // frame uniform are the two 218 sun_bounds inputs (block header .z), copied
    // bit for bit, day and dusk as distinct types. Invalid: pair not built (A).
    use crate::period::TimeOfDay;
    let blocks = admit07::blocks_dirs_typed(
        admit07::BlocksDayDir::from_sun_bounds_input(TimeOfDay::Day.sun().to_array())
            .ok_or("C02 BlocksDayDir: preset direction invalid")?,
        admit07::BlocksDuskDir::from_sun_bounds_input(TimeOfDay::Dusk.sun().to_array())
            .ok_or("C02 BlocksDuskDir: preset direction invalid")?,
    );
    // S3: score_cap reads freshly written pages; runs and clusters are
    // whole-build unscored only, so such a copy never asks for Direct / runs / quad2.
    let capped = super::S07_SCORE_CAP;
    if capped && (cfg.direct || cfg.runs || cfg.quad2) {
        eprintln!("SkyArc 07 direct/runs/quad2 refused: assembled with S3 score_cap");
    }
    if cfg.rows && !super::S07_ROW_MASK {
        eprintln!("SkyArc 07 rows refused: assembled without s4_row_mask (base ABI)");
    }
    let mut last = String::from("no attempt");
    for (i, a) in core::ladder(*cfg, period, super::S07_ROW_MASK, !capped).into_iter().enumerate() {
        // R16: with a budget, the admitted rung uses P2's admission as made;
        // ANY other rung (a recipe change) is re-admitted through P2 against the
        // other direction's held / planned split, and gets a new Solar and a new
        // ticket. `need_both`: the other direction is already built and must stay.
        let reserve = match admit {
            None => None,
            Some(ad) if i < ad.start => continue,
            // R27 (N07-R26-04 / R16-03): the planned first rung is used as is
            // ONLY while the other direction is not built yet. Once it is built
            // (need_both), its ACTUAL held split replaces the old joint plan:
            // even the first rung is re-judged below and needs Both (an Only
            // or a downgraded first direction voids the old Both approval).
            Some(ad) if i == ad.start && !ad.need_both => Some(ad.first),
            Some(ad) => {
                let cand = match attempt_splits(period, sun, a, cfg, tris.len() / 3, false) {
                    Ok(c) => c,
                    Err(e) => {
                        eprintln!("SkyArc 07 attempt {a:?} not provable under budget: {e}");
                        continue;
                    }
                };
                match admit_with(period, &cand, ad.other.as_ref(), ad.budget) {
                    Ok(adm @ upload::PairAdmit::Both { .. }) => Some(Reserve { low: low_of(&adm, period).unwrap_or(false), ..cand }),
                    Ok(adm @ upload::PairAdmit::Only { .. }) if !ad.need_both => match low_of(&adm, period) {
                        Some(l) => Some(Reserve { low: l, ..cand }),
                        None => continue,
                    },
                    other => {
                        eprintln!("SkyArc 07 attempt {a:?} not admitted with the other direction: {other:?}");
                        continue;
                    }
                }
            }
        };
        match try_pair(d, tris, period, sun, snapshot, stamp, cfg, shared.clone(), a, blocks, reserve) {
            Ok(p) => return Ok((p, reserve)),
            // R25: admitted gather-free, but the configured Solar's actual route
            // gathers (refused before any ticket). Re-admit THIS rung with the
            // gathering peak (force_gather) against the other direction, then
            // retry once under a new Solar and a new ticket. Never issued under
            // the gather-free reservation; not admitted ⇒ next rung.
            Err(e) if e == ROUTE_GATHERS && reserve.is_some_and(|r| r.gather_free) => {
                let Some(ad) = admit else {
                    last = e;
                    continue;
                };
                let readmit = attempt_splits(period, sun, a, cfg, tris.len() / 3, true).and_then(|cand| {
                    match admit_with(period, &cand, ad.other.as_ref(), ad.budget)? {
                        adm @ upload::PairAdmit::Both { .. } => Ok(Some(Reserve { low: low_of(&adm, period).unwrap_or(false), ..cand })),
                        adm @ upload::PairAdmit::Only { .. } if !ad.need_both => {
                            Ok(low_of(&adm, period).map(|l| Reserve { low: l, ..cand }))
                        }
                        _ => Ok(None),
                    }
                });
                match readmit {
                    Ok(Some(r)) => match try_pair(d, tris, period, sun, snapshot, stamp, cfg, shared.clone(), a, blocks, Some(r)) {
                        Ok(p) => return Ok((p, Some(r))),
                        Err(e2) => {
                            eprintln!("SkyArc 07 attempt {a:?} failed after gathering re-admission: {e2}");
                            last = e2;
                        }
                    },
                    other => {
                        eprintln!("SkyArc 07 attempt {a:?} actual route gathers; re-admission refused: {other:?}");
                        last = e;
                    }
                }
            }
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
    blocks: shadow07::BlocksDirs,
    reserve: Option<Reserve>,
) -> Result<Pair, String> {
    let (view, quality) = period_view(period, sun, cfg)?;
    let (gain, time) = preset(period);
    // R8 decision: dayproj is an upper-bound-only proof (flags == FLAG_UPPER,
    // LIT only; DARK takes the original query). Needing the lower bound means
    // the original full projection: the next ladder step, both bounds.
    let flags = if a.dayproj_mib != 0 { FLAG_UPPER } else { FLAG_UPPER | FLAG_LOWER };
    // MAGIC_ROWS: COL_ROWS in the columns given to S6 (ticket, DIR creation)
    // and to P2 (DirBuf::with_columns, validate_abi), one value for both.
    let columns = core::attempt_columns(*cfg, period, a);
    let abi = core::expect_abi(columns);
    if dirty::abi_for_columns(columns) != abi {
        return Err(format!("ABI disagreement columns={columns:#x}"));
    }
    // R16 C02 canonical light, built ONCE from the uploaded uniform of this
    // direction (preset sun + real gain), BEFORE the big allocation and any S6
    // ticket. The budget grant carries the same canonical key (c.grant) and
    // the real period; prebuild_canon accepts it only for that same sun /
    // direction / AS generation, then issues from c.uniform(). Build(t) only
    // continues; Original = no table for this direction (A: original library
    // with no pair at all, flags 0 original query otherwise) — never "keep the
    // previous frame"; NoCommit = generations disagree, nothing is built.
    let c = admit07::canon(admit07::UniformSun::from_uniform([sun[0], sun[1], sun[2], gain]))
        .map_err(|why| format!("C02 canon: original path ({why:?})"))?;
    if c.day() != (period == DAY) {
        return Err("C02 canon direction disagrees with the real period".into());
    }
    let grant = c.grant(snapshot, cfg.budget_mib == 0 || reserve.is_some());
    let scene = admit07::SceneStamps07 { publisher: snapshot, accel: snapshot, blocks: snapshot, lights: snapshot };
    let admitted = match admit07::prebuild_canon(
        &c,
        time,
        admit07::MIN_STABLE,
        (view.s, view.uf, view.vf),
        &blocks,
        &scene,
        true, // Slot::build only runs for a trace with a city AS (hardware RT)
        core::abi_ok(abi, columns, super::S07_ROW_MASK),
        &grant,
    ) {
        admit07::Prebuild07::Build(t) => t,
        admit07::Prebuild07::Original(why) => return Err(format!("C02 prebuild_canon: original path ({why:?})")),
        admit07::Prebuild07::NoCommit(why) => return Err(format!("C02 prebuild_canon: NoCommit, mixed generations ({why:?})")),
    };
    let mut solar: Solar<Mem, Key> = if a.direct {
        Solar::new_direct(allocator(d), PAGE_CAP, flags, columns).map_err(|e| format!("P2 new_direct {e:?}"))?
    } else {
        Solar::new(allocator(d), PAGE_CAP, flags, columns).map_err(|e| format!("P2 new {e:?}"))?
    };
    if solar.abi() != abi {
        return Err(format!("P2 abi {:#x} != expected {abi:#x}", solar.abi()));
    }
    // Independent P2 switches; P2 applies its own constraints and reports the
    // combination in force through `paths` (selected) and `actual` after build.
    solar.contiguous_pages(a.runs);
    solar.page_order(if a.quad2 { PageOrder::Cluster2x2 } else { PageOrder::Row });
    solar.day_projection(a.dayproj_mib != 0, (a.dayproj_mib as usize) << 20);
    let share = shared.is_some();
    if let Some(s) = shared {
        solar.share_scratch(s);
    }
    let schedule = upload::Plan { strip_rows: 128, threads: 2, window: 3, fused: cfg.fused, ..upload::Plan::default() };
    // R15: the R14 single-direction peak_two_generations admission is gone.
    // Admission happens in Slot::build BEFORE any Solar (big allocation) or S6
    // ticket exists (both directions together, P2 candidate_split + admit_pair_pools);
    // here the admitted reservation only selects P2's low-memory plan.
    let schedule = match reserve {
        Some(r) if r.low => {
            solar.low_memory(true);
            upload::low_memory_plan(&schedule)
        }
        _ => schedule,
    };
    // R24 (P2 per-direction gather-free): admission reserved this direction
    // as gather-free ⇒ the configured Solar must really take the Indexed
    // route for the schedule actually used; checked before any S6 ticket.
    let gather_spec = match reserve {
        Some(r) if r.gather_free => Some(attempt_spec(period, &view, a, cfg, tris.len() / 3, &schedule)?),
        _ => None,
    };
    recheck_route(&solar, &schedule, gather_spec.as_ref(), period)?;
    // S6 R8 PathChoice: requested = this attempt (record only), selected = P2
    // after its constraints; the key carries `selected`, never the request.
    let selected = solar.paths(&schedule);
    // P2 R9 request_bits is the ONE encoding of the request (record only).
    let want = upload::Paths {
        direct: a.direct,
        rows: a.rows,
        runs: a.runs,
        day_projection: a.dayproj_mib != 0,
        quad: upload::Quad::Off,
        fused: cfg.fused,
        merge_gap: schedule.merge_gap.is_some(),
        share,
        reuse_bins: false,
        slim: false,
        cluster: a.quad2,
    };
    let pc = dirty::PathChoice { requested: upload::request_bits(&want), selected: selected.bits() };
    if selected.rows != a.rows || selected.direct != a.direct {
        return Err(format!("P2 paths disagree with the attempt: {selected:?}"));
    }
    if pc.requested != pc.selected {
        eprintln!("SkyArc 07 P2 constrained paths requested={:#x} selected={:#x}", pc.requested, pc.selected);
    }
    solar.register_paths(Some(pc.selected));
    // R21: S6 algorithm_r20_code — same layout as ALGORITHM (0x0710 + lean code,
    // assembly << 16), rejecting an over-wide assembly or unknown code.
    debug_assert_eq!(ALGORITHM >> 48, 0x0710 + u64::from(super::S07_LEAN_PAGE));
    // R25: S4 reader head (lazy_head / no_tail) is an INDEPENDENT recipe
    // version key; S6 has registered none, and a head never borrows a lean
    // code (0710-0712). Second lock behind patch.py preflight: no table.
    if super::S07_HEADER != 0 {
        return Err(format!("S4 head {} has no S6-registered recipe version: original path", super::S07_HEADER));
    }
    let algorithm = pc
        .algorithm_r20_code(super::S07_ASSEMBLY, columns, super::S07_LEAN_PAGE)
        .map_err(|e| format!("S6 PathChoice::algorithm_r20_code {e:?}"))?;
    let bits = sun.map(f32::to_bits);
    let request = Key {
        inputs: Inputs {
            // id = period, version = real light generation (standalone 218: the
            // scene snapshot). The full three-component sun is in projection.sun.
            light: dirty::solar_light(period, sun, u64::from(snapshot)).map_err(|e| format!("S6 light {e:?}"))?,
            projection: Projection::of(&view).map_err(|e| format!("projection {e:?}"))?,
            resource: Resource { id: 0x07, version: 1 },
            algorithm,
            // R20: base quality only; the lean_page choice is in the recipe version.
            quality,
            selection: u64::from(PAGE_CAP) | u64::from(flags) << 32,
        },
        world: u64::from(snapshot),
        city: u64::from(snapshot),
        snapshot,
        epoch: 0, // S6 issues the epoch
    };
    // S6 versioned dependencies: directions / casters / receivers are the one
    // frozen 218 Scene (all non-zero), the real uniform gain, the columns
    // (ROWS included) and P2's configured direct / runs (selected, not request).
    let deps = dirty::Dependencies {
        directions: u64::from(snapshot),
        casters: request.city,
        receivers: u64::from(snapshot),
        sun_w: gain.to_bits(),
        columns,
        direct: selected.direct,
        runs: selected.runs,
    };
    let mut tracker = Tracker::default();
    // R21 (S6 R20b): register the sticky-withdrawal source ONCE, before the
    // first ticket: every later ticket of this Tracker (re-activation included)
    // observes the same only-growing atomic and the recipe's feature mask
    // (P2 selected paths plus what the attempt itself depends on).
    let mut mask = pc.withdrawal_mask();
    for bit in [core::F_ROWS, core::F_RUNS, core::F_DAYPROJ, core::F_DIRECT, core::F_QUAD2] {
        if core::uses(a, bit) {
            mask |= bit;
        }
    }
    tracker.watch_withdrawal(&WITHDRAWN, mask).map_err(|e| format!("S6 watch_withdrawal {e:?}"))?;
    // 218 has no stable object IDs: always a full build of the final stream.
    let held_split = reserve.ok_or("missing 07 budget")?.held();
    eprintln!("SkyArc 07 admitted {period} triangles={} {held_split:?}", tris.len()/3);
    let plan = Arc::new(tracker.begin_host_paths(request, view, deps, stamp, pc, &c, &grant, &admitted)
        .map_err(|e| format!("S6 begin_host_paths {e:?}"))?);
    if plan.abi() != abi || !plan.matches_backend(columns, selected.direct, selected.runs) {
        let _ = tracker.abort(plan.ticket());
        return Err("S6 plan ABI / backend disagrees with the attempt".into());
    }
    let key = plan.key();
    let mut intake = admit07::Backoff07::new();
    if !intake.on_rebuild_started(key.epoch) {
        let _ = tracker.abort(plan.ticket());
        return Err("C02 initial ticket rejected".into());
    }
    let resident = solar.resident();
    let req = match plan.upload(resident) {
        Ok(r) => r,
        Err(e) => {
            let _ = tracker.abort(plan.ticket());
            return Err(format!("S6 upload {e:?}"));
        }
    };
    // R10: first build is a whole build (new Tracker, no resident): a local
    // grant here is an S6/P2 disagreement, never built (S6 upload already
    // checked matches_scope).
    if req.coarse().is_some() {
        let _ = tracker.abort(plan.ticket());
        return Err("S6 issued a local grant for a first build".into());
    }
    // R27 (N07-R26-02; S1 freeze_day, P2 arm_frozen_day): a budgeted day build
    // freezes its admission-time plan AFTER the ticket and BEFORE any checkout
    // allocation, bound to this plan / upload / actual AS stamp / points /
    // schedule / flags; P2 then judges the exit through FrozenDay::finish and
    // only that yields a frozen, complete receipt. Failure: this ticket is
    // aborted, nothing is built (no armed plan survives into another ticket).
    // R29 (N07-R28-01/02, J07-R28-01): ONE arming of every per-ticket limit,
    // after the ticket and before any checkout allocation (arm_ticket_limits).
    if let Some(r) = reserve {
        let day_frozen = if period == DAY {
            match super::upper::freeze_day(&plan, &req, stamp, tris, &schedule, flags, (a.dayproj_mib as usize) << 20) {
                Ok(f) => Some(f),
                Err(e) => {
                    let _ = tracker.abort(plan.ticket());
                    return Err(format!("S1 freeze_day {e:?}"));
                }
            }
        } else {
            None
        };
        if let Err(e) = plan.arm_stage_budget(&mut solar, &r.held(), day_frozen).map_err(|e| format!("S6 arm {e:?}")) {
            let _ = tracker.abort(plan.ticket());
            return Err(e);
        }
    }
    // R23 (S6/P2): the plan itself is the Guard (credentialed, gives Whole its
    // local_plan); no anonymous liveness closure.
    let live: Live = plan.clone();
    let scope = req.coarse().map_or(Scope::All, Scope::Coarse);
    let direct = a.direct;
    let mut run = |pts: &[V]| {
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
    } else if direct {
        run(tris)
    } else {
        // Only the private whole build: no published pair or earlier epoch
        // references this Solar. Abort and discard the entire build on unwind.
        // Never reuse the provisional job or solar after a panic.
        match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run(tris))) {
            Ok(result) => result,
            Err(_) => {
                let _ = tracker.abort(plan.ticket());
                return Err("07 isolated whole build unwound".into());
            }
        }
    };
    match built {
        // S6 R8: activation only after the path that really ran is confirmed.
        Outcome::Staged { strips, pages, visits, actual, .. } => {
            if let Err(e) = plan.confirm_paths(actual) {
                let _ = tracker.abort(plan.ticket());
                return Err(format!("S6 confirm_paths {e:?} actual={actual:#x} selected={:#x}", pc.selected));
            }
            // R16 post-build accounting through P2's own record of this build
            // (`last_charge`: reserved vs actual projection / scratch, `over`).
            // No record, or over the admission, and the candidate never activates.
            // R26 (N07-R25-03, M2 backstop): `!over` alone is not enough; the
            // ACTUAL high-waters are checked item by item against this ticket's
            // admitted split (charge_fits).
            if let Some(r) = reserve {
                eprintln!("SkyArc 07 receipt {:?}", solar.last_charge());
                if let Err(e) = tracker.check_stage_charge(&plan, &solar, &r.held()) {
                    let _ = tracker.abort(plan.ticket());
                    return Err(format!("budget post-build accounting refused: {e:?}"));
                }
                let charge = solar.last_charge().ok_or("missing checked charge")?;
                let rt = charge.ticket.ok_or("missing charge identity")?;
                let input = admit07::Receipt07 {
                    snapshot: rt.snapshot, epoch: rt.epoch, day: charge.direction_day.ok_or("missing charge direction")?,
                    complete: charge.complete, within: !charge.over && charge.unmeasured==0,
                };
                // Receipt is only for this synchronous first build. No current
                // rendered frame, worker refresh or cross-scene reuse exists yet.
                let wf=host_freeze(dirty::freeze_host(Some(stamp),0,std::iter::empty::<&Tracker>()));
                let cred=admit07::frame_cred(wf, u64::from(key.epoch));
                if admit07::intake(&cred,&intake,period==DAY,&input)!=admit07::Intake07::Accept {
                    let _=tracker.abort(plan.ticket());
                    return Err("C02 refused initial receipt".into());
                }
            }
            eprintln!("SkyArc 07 staged strips={strips} pages={pages} visits={visits:?} paths={actual:#x}")
        }
        other => {
            // PathMismatch (e.g. DayProjection fell back to binning) included:
            // never published under the dayproj key; next ladder step.
            let _ = tracker.abort(plan.ticket());
            return Err(format!("P2 build {other:?} charge {:?}", solar.last_charge()));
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
    intake.on_rebuild_finished(key.epoch,true);
    let route = tracker.route(&frame);
    let (dir, pool, memo) = {
        // R20 (P2 R20): read-only build-time inspection — no pin, no last_use,
        // no prev, no watermark; real frames always use acquire(serial >= 1).
        let b = solar.inspect(frame.acceleration).ok_or("P2 inspect: no live pair")?;
        let capacity =
            core::capacity_ok(PAGE_CAP, b.pool_logical_words, b.pool_words, b.cpu.words.len(), b.dir_words);
        let abi_good = core::abi_ok(b.abi, columns, super::S07_ROW_MASK) && b.abi == abi;
        if !(b.certified && b.key == key && capacity && abi_good && route == Route::UseTable) {
            return Err(format!(
                "not bindable: certified={} capacity={capacity} abi={:#x} route={route:?}",
                b.certified, b.abi
            ));
        }
        // S6 checked_binding_abi ends in P1 frame_fits_abi(dir, frame, abi).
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
        fault: None,
        paths: pc,
        selector: admit07::Selector07::new(),
        built_for: None,
        canon: c,
        gate: None,
        drained: false,
        drain_dead: false,
        gather_spec,
        held: reserve.map(|r| r.held()),
        backoff: intake,
        rebuild_dead: false,
        fails: 0,
        scene_use: None, // set by Slot::build after the reservation is final
    })
}
// Host-only replay. Same f32x3 stream and library-facing binding as the device.
// No drawable, GPU submission, shader execution, or timing claim.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore]
fn phone_s07_smoke() {
    objc::rc::autoreleasepool(|| {
        let args = std::env::var("S07_ARGS").unwrap().split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        let expected = std::env::var("S07_WANT").unwrap().parse::<u32>().unwrap();
        init(&args,true);
        let d = metal::Device::system_default().unwrap();
        let bytes = std::fs::read(std::env::var_os("S07_POINTS").unwrap()).unwrap();
        assert_eq!(bytes.len(), 3720158 * 36);
        let points = super::super::render::buffer(&d, &bytes).unwrap();
        let slot = Slot::build(&d, &points, bytes.len()/36);
        assert_eq!(slot.mask(), expected);
        if expected == 0 {
            drop(slot);
            settle_held();
            assert_eq!(LIVE_BYTES.load(Ordering::Acquire),0);
            return;
        }
        use crate::period::TimeOfDay;
        let time = if expected == DAY {TimeOfDay::Day} else {TimeOfDay::Dusk};
        let (gain, period) = preset(expected);
        let [x,y,z]=time.sun().to_array();
        let sun=[x,y,z,gain];
        let q=d.new_command_queue();
        let one=|s:&[f32;4], optics:f32, p:u32| {
            let cmd = q.new_command_buffer();
            slot.begin(s,optics,p,cmd);
            let flags = slot.lock().current.as_ref().map_or(0,|f|f.control.flags);
            slot.abandon(cmd);
            flags
        };
        let _=one(&sun,1.0,period);
        assert_ne!(one(&sun,1.0,period),0);
        assert_eq!(one(&sun,0.0,period),0);
        assert_eq!(one(&sun,1.0,1-period),0);
        assert_eq!(one(&[-x,y,z,gain],1.0,period),0);
        let _=one(&sun,1.0,period);
        assert_ne!(one(&sun,1.0,period),0);
        slot.cancel("smoke-test");
        assert_eq!(one(&sun,1.0,period),0);
        slot.resume();
        assert_eq!(one(&sun,1.0,period),0);
        drop(slot);
        settle_held();
        assert_eq!(LIVE_BYTES.load(Ordering::Acquire),0);
    })
}
