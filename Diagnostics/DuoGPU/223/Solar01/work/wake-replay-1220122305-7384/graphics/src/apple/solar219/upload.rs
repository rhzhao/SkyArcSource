//! 07 / P2 · R30 · solar219 staged build, S6-verified activation, reclaim.
//!
//! R30 (R29 N07-01/02/04, closing round): `BuildCharge` carries the real
//! original ticket and backend (M2 accepts only its own), measured plain
//! workers and exported map, and an `unmeasured` mask (S3 writer-internal,
//! S6 Local) that must never absorb other items; `total_peak` holds only
//! measured items; the plain-worker fee is always reserved (day workers
//! were reported 0 with the dusk page path on).
//!
//! R29 (R28 N07-01/02, J07-01): `arm_budget` arms every limit of a ticket
//! at once; `begin` refuses a budgeted ticket missing any of its direction's
//! limits and checks the frozen day with S1 `matches_job`; columns the job
//! may not inherit are released before seeding; plane / gather growth frees
//! the old block first and reserves the net increase atomically (separate
//! high-water); CSR columns and fill are admitted before allocation; plain
//! idle workers are charged (`PeakItems.plain_workers`).
//!
//! R28 (R27 N07-03/04): every plane / gather growth is gated BEFORE it
//! allocates against the same-ticket approved split (`arm_work_limits`)
//! and recorded after (`BuildCharge.planes_peak / gather_peak`, also in
//! `complete`); gather counts first and reserves exactly; dusk metering
//! no longer requires STRIP_REUSE and the page path always uses the
//! worker's metered scratch (`raster_dusk_with_scratch`).
//!
//! R27 (R26 N07-01/02/05/06 + R16 replies): metered dusk workers only on
//! the dusk page path; armed FrozenDay / dusk limits consumed at `begin`
//! (same S6 ticket only, dropped on any refusal) and a per-direction
//! `complete`; CSR account from the borrow, fallible start / fill growth
//! with an immediate stop over the approved bound; plane / gather actuals
//! and a total peak without double-counted CSR.
//!
//! R26 (R25 N07-01/02/03/05/06, J07-02): CSR sampled with S1 `capture` as
//! the FIRST statement of `run` (before every early return) and after every
//! single-column growth / release inside `bin` (fill copy observed while it
//! lives); the CSR actually held at projection start is the concurrent
//! term; an armed S1 `FrozenDay` (`arm_frozen_day`) judges the day receipt
//! (`BuildCharge.frozen / total_peak / complete`); S2 tiered dusk unit
//! price in `peer_spec`; read-only frame preselection `preview`.
//!
//! R25 (D/reviews/R24/07/development.md): full second seal relies on S3
//! `validate_into` (P1 `verify_claims` inside) — P2's extra map scan is
//! gone; S1 `DayCsrCharge` observed at every CSR growth / release in `run`
//! and `ProjectionCharge::receipt` read on every exit into `BuildCharge`
//! (csr / day peak & held); S2 `DuskScratch::tracked` workers sum their
//! high-water on drop (`BuildCharge.dusk_peak`); dusk route also needs a
//! legal flags value; `split_opts_for` for M2 (dusk_indexed only if proven).
//!
//! R24 (D/reviews/R23/07/development.md): S3 `bind_target` on all four
//! production paths (Writer / Exact × Whole / Direct, incl. explicit-empty
//! Exact) with the job's real plan, frozen source and ticket; full builds
//! export the writer's real occupancy (`finish_into`, pre-allocated) and
//! validate with it (`validate_into`) plus a count cross-check; Solar-free
//! `gather_free_route(RouteAsk, day)` for M2; the kept map is budgeted.
//!
//! R23 (D/reviews/R22/07/development.md + R15 N07/J07/decision): the large
//! binning leaves `begin` (Solar lock) and is built in `run`, only after
//! re-proving ticket, frozen source tag and budget; one gather-free
//! pre-plan `indexed_route` for budget and run, with S3 `borrow_for`
//! re-checking the recipe; `release_revoked_live` keeps draining the
//! retiring queue / cleanup when no live is left (S6 `drain_revoked`);
//! slots beyond the real mapping are quarantined under their own revoked
//! ticket (S6 `quarantine_private`), short mappings keep retrying.
//!
//! R22 (D/reviews/R21/07/development.md + R11–R14 N07/J07/decision):
//! partial second seal via S6 `finish_checked` (validated before SEALED);
//! failed / dropped Whole builds end their grant (`Plan::reject_build`);
//! `release_revoked_live` needs `revoked()`, a proven prev (`can_unpin`;
//! Whole keeps its S6 grant per ring entry) and waits for every in-flight
//! ring entry and retiring lease (`release_need`); a projection fallback
//! against a dayproj registration refuses at once (`PathMismatch`) after
//! releasing the cache; `gather_free_for` per direction.
//!
//! R21 (D/reviews/R20/07/development.md + R7–R10 N07/J07/decision): a
//! real frame clears `prev` only after a successful certification;
//! `release_revoked_live` frees a revoked, drained live in the same pool
//! (Whole orphans its pages, Direct retires its leases; quarantine stays);
//! runs + 2×2 together are refused at `begin`.
//!
//! R20 (D/reviews/R19/07/development.md + R5/R6 N07/J07/decision):
//! `acquire(0)` / new `inspect` strictly read-only (no pin, last_use, prev
//! or watermark change); public `gather_free` hard condition for dropping
//! the gather reservation; `page_run` refuses a null / misaligned mapping;
//! slim drops the ring CPU copy also when `publish_checked` refuses; Direct
//! `Staged.pages` from the S6 ledger's staged count.
//!
//! R19 (D/reviews/R18/07/development.md + R4 N07/J07/decision): no
//! double reservation across a recipe switch (`low_memory(true)` frees the
//! old workspace now; `workspace_bytes`); N07-R4-03 Quad without host
//! evidence is refused (`try_quad_cover`, `quad_pass` never calls the bare
//! S2 geometry); N07-R4-06 slim discard drops the stage's ring CPU copy;
//! same-ticket proof (Direct plan == job ticket) before the full Writer.
//!
//! R18 (D/reviews/R17/07/development.md): full builds commit through ONE
//! S3 R18 `Writer` (exclusive DIR + occupancy map held for the whole
//! build, no per-band table scan), sealed by `finish` → `FullSeal`, which
//! `end` validates instead of seal_header + validate_abi; unsealed exits
//! drop it (DIR private, slots returned by the R17 cleanup, in-flight pages
//! untouched). `peak_split` drops the gather reservation only when both
//! directions certainly take S3 Indexed (verified against S3 R17 code);
//! `PoolCharge.ledger_from_owner`; one fee meter (LIVE_BYTES ⇒ pools None).
//!
//! R17 (D/reviews/R16/07/development.md): one pair entry
//! (`admit_pair_pools`) with the shared workspace charged once also on
//! the single-direction branch; S1/S3 R17 indexed seam — dusk and the
//! ordinary full day build with both bounds (flags 3) share ONE gate:
//! BinTag by P2, `index::Indexed::borrow` (one whole-table check by S3/S2),
//! `raster_strip` for every band, failure refuses the job; S1
//! `build_recorded` feeds `BuildCharge` (held / transient split).
//!
//! R16 (D/reviews/R15/07/development.md): P2-owned ring capacity
//! (`RING_CAPACITY`, `cpu_dir_copies`); Solar-free candidates
//! (`candidate_split` with P1 `budget_items_aligned`, `candidate_for` that
//! gathers S1/S2/S3/S6/P1 items itself); existing-pool `pool_charge`
//! (current / old / staged / own and shared workspace; lent ledger via S6
//! `retained_direct` owner bound, never zero) and `pair_total_pools` /
//! `admit_pair_pools`; the S2/S3 `raster_dusk_indexed` zero-copy dusk path
//! (BinTag + `check_dusk_csr` gate, retained gather freed). R15 kept.
//!
//! R15 (D/reviews/R14/07/development.md): `peer_spec` fills PeakSpec from
//! the owners' checked items (S1 cap, S2 dusk_bytes_per_thread, S3
//! s3_staging_bytes, S6 direct_bytes, P1 dir/column bytes); `peak_split`
//! classes one direction (resident incl. alignment + metadata / retained
//! workspace / exclusive bins-or-projection / build-only); `pair_total` and
//! `admit_pair` charge both directions against ONE budget (residents,
//! point stream and retained old pool add; only mutually exclusive classes
//! take a max under an exclusive lend), current direction first, else A;
//! `retained_bytes` and `last_charge` (post-build accounting). R14 entries
//! kept.
//!
//! R14 (D/reviews/R13/07/development.md, separate low-memory copy):
//! checked per-owner peak `peak_items(plan, PeakSpec) -> PeakItems` (DIR
//! CPU/GPU, staged DIR, POOL, Whole mirror / Direct ledger, planes,
//! bins-or-projection, dusk, gather, claimed, S3 staging, partial local)
//! and `peak_pair` (shared workspace / point stream counted once); the
//! binning is released before a projection build and an over-budget
//! projection before fallback binning (never both); optional
//! `low_memory_plan` + `Solar::low_memory` and revocable `admit` →
//! Normal / LowMemory / Whole / Original. R13 entries unchanged.
//!
//! R13 (D/reviews/R12/07/development.md): Direct leases retire through
//! S6 R12 `retire_after(lease, ring_last_use, contiguous watermark)`;
//! `health()` no longer lets a lent ledger look idle (`ledger_known`,
//! `pool_idle`); a whole-pool surrender protocol for M2 (default off):
//! `stop_borrowing` → `abandon_direct_pool(tracker)` → `release_pins` →
//! `pool_release().can_destroy`, refusing (and keeping every pin) unless
//! borrowing stopped, no writer holds the ledger, S6 abandoned the pool
//! and the contiguous watermark covers the pinned uses. Rebuild (new pool,
//! whole build) and destroy (S6 `drained`, ring quiet) are reported apart.
//!
//! R12 (D/reviews/R11/07/development.md): one read-only report entry
//! `Solar::health()` (live generation kept on every failure, prev pin,
//! staged, ledger lent, quarantine / S6 cleanup_pending / abandoned,
//! retiring leases, direct_blocked) plus `Stats` counters ring_busy,
//! pool_rejects, late_revoked, verify_refused; `peak_two_generations` adds
//! the partial S6 id list + exact slice list bound. Payload installer:
//! patch.py `apply(root, *, work=None, src=None, d=None)`, no baked path.
//!
//! R11 (D/reviews/R10/07/development.md): no empty early success — a full
//! build with no strips is rejected; a partial build may be empty only for
//! an S6-issued explicitly empty closure (`Local::is_empty`). Empty or not,
//! `run` begins ONE S3 `Exact` and hands it to the same-ticket S6 R11
//! `Local::finish_exact` (first seal, EXACT_DONE); `end` then calls
//! `Local::finish` (second seal, SEALED) before `seal_header`.
//! Private-page clears return bool and go through S6 `discard_checked`; a
//! failed clear (short mapping) keeps the plan quarantined and retried
//! (`flush_direct`), and `begin_direct` refuses until it is clean.
//!
//! R10 (D/reviews/R9/07/development.md): partial builds call S6
//! `prepare_local(plan, resident, dir, ids, direct)` once — exact slices
//! and the single invalidation — and carry its `Local`; S3 R10
//! `Exact::begin` + `index_strip[_direct]_exact(exact, local, …)` submit
//! each slice (S3 alone registers); `exact.finish()` ends `run`, and
//! `local.finish(&dir)` gates staging in `end`. Busy before prepare_local.
//! Whole gets the plan via `Guard::local_plan` (`impl Guard for Plan`).
//!
//! R9 (D/reviews/R8/07/development.md): partial builds use S6 exact dirty
//! slices (no widening; failure rejects) and S3 exact commits (Whole and
//! Direct) with one `index::Exact` per job; S1 `build_for_strips` for
//! partial day projections; S2 per-worker `DuskScratch`; `request_bits` /
//! `Paths::from_bits` as the single M2 encoder; shared-scratch lend guard
//! resets on drop; peak bound adds dusk scratch and gather.
//!
//! R8 (D/reviews/R7/07/development.md): optional 2×2 local page order
//! (`page_order`, S3 `index_strip[_direct]_clusters`, full builds; then runs,
//! then single pages); shared scratch lent exclusively (Busy instead of a
//! second temporary copy); requested vs actual Paths recorded, a candidate
//! whose actual path differs from the registered one is never staged
//! (`PathMismatch`), Direct confirms via S6 `confirm_paths`; DayProjection
//! falls back only on Budget (S1 R8); `peak_two_generations` for M2.
//!
//! R7 (D/reviews/R6/07/development.md): row-mask ABI carried end to end —
//! ABI fixed by `columns & COL_ROWS`, private DIR checked `dir.abi() ==
//! abi()`, `validate_abi` before staging, `frame_fits_abi` before
//! certifying, `Bound.abi` for the control block, row-mask bits stripped
//! (`PAGE_MASK`) wherever raw entry words are read. Optional S1
//! DayProjection built in `Job::run` (outside the lock) with binning
//! fallback; `Paths` / `bits()` selection key for M2 and S6;
//! `complete_out_of_order` for non-contiguous completion.
//!
//! R6 (D/reviews/R5/07/development.md): Direct keeps `dirty.pages/retired`
//! empty (S6 ledger is the only page account; violation rejects the
//! direction); GPU page views are bounded by the LOGICAL capacity (no
//! cross-slot writes); optional S3 contiguous fine-page runs
//! (`contiguous_pages`, Whole full builds / Direct via S6 `reserve_run`);
//! SlotLease.key cross-checked (mismatch → never certified); Direct → Whole
//! constructor fallback; explicit `Capacity`; `acquire` mutates nothing
//! before every fallible step; queued plan discards de-duplicated.
//!
//! R5 (D/reviews/R4/07/development.md): optional Direct backend
//! (`Solar::new_direct`, Whole stays default) wires mirror-free page writes
//! into the real chain. commit: S3 `index_strip_direct` → S6
//! `SlotLedger::write` → one 132-word GPU POOL page of a FREE→STAGING slot
//! (single committer thread; no bindable DIR names it). activate: gates,
//! ring reservation and DIR upload first, then S6 `ledger.publish` as the
//! last step (approval + infallible flip, lease kept with the ring slot).
//! retire: `ledger.retire(lease, completed)` once the generation's last GPU
//! use completed. Cancel / short allocation / any failure: the ledger
//! clears and returns this job's STAGING pages; in-flight HELD pages and
//! live / prev pairs are never written. Memory failure keeps arm A.
//!
//! R4 (D/reviews/R3/07/decision.md): `activate` separates a cancelled grant
//! (Refused, discarded), an allocation failure (NoMemory, discarded) and a
//! genuinely full ring (RingBusy, kept) — N07-R3-04; optional slim ring that
//! drops CPU DIR copies of retired slots (JC-R3-01, default off); optional
//! S2 shared-edge cover pass per strip (J07-R3-01, `Quad`, default Off). The
//! patch script works from any frozen copy of this directory (N07-R3-01).
//!
//! Scope: only the town_sun city query table (P1 DIR + POOL). Casters are the
//! final city AS point stream of the granted snapshot, off-camera included
//! (cross-block buildings and off-screen receivers alike); moving lights,
//! fire, lightning stay outside 07 and are evaluated independently (C02).
//!
//! R3 (D/reviews/R2/07/decision.md): the grant's cancellation handle lives
//! in the stage and is checked before any ring slot or copy (N07-R2-03);
//! `begin` discards an existing stage only after full validation and every
//! allocation is length-checked (N07-R2-04); `Bound` reports logical POOL
//! capacity and real buffer words separately, page_cap 0 legal (N07-R2-01);
//! optional shared scratch across profiles (JC-R2-02, default off).
//!
//! R2 contract (D/reviews/R1/07/decision.md, N07-01/02/03/08/09, JC-02):
//! * No private epoch. Every build carries the S6 grant: `layout_ticket()`
//!   (snapshot, epoch, both non-zero), the opaque S6 `Key` and its live check.
//! * A build only *stages*: private DIR, pages written into free POOL slots,
//!   an unbound DIR ring slot. Nothing becomes bindable except through
//!   `activate(ticket, verify)`, where `verify` is S6 `Tracker::publish`;
//!   only `true` flips the live pair. `acquire` never publishes.
//! * Retirement is O(dirty): rebuilt coarse entries are recorded in `retired`
//!   and cleared to `Coarse::UNKNOWN` (page 0). A partial activation orphans
//!   exactly `retired`; a full one orphans the previous live generation.
//!   Failure or cancellation never releases `retired`.
//! * Direction budget: S1/S2 visits summed over strips; either sum above
//!   350,000,000 rejects the build (original query, arm A).
//! * No GPU readback: each bindable generation keeps its own CPU DIR.
//!
//! Quality: banding only selects which triangles reach S1/S2 per strip. The
//! selection is a conservative superset (PAD + one cell), S1/S2 merge with
//! order-free `max`, strips commit in a fixed order: DIR/POOL bytes equal a
//! serial full-input build for any thread count (R1 CPU proof; R2 unchanged
//! in this path).
//!
//! Lifetime (P1 §6): a DIR is immutable once bindable. POOL slots are written
//! only while FREE, so one GPU POOL serves every generation. A slot is
//! released only after every generation naming it retired: not live, not the
//! pinned previous-snapshot pair, and its last bound command buffer completed.
use super::dirty;
use super::index;
use super::lower;
use super::upper;
use super::layout::{
    self, Coarse, DirBuf, Dirty, Fault, Policy, PoolBuf, Rect, Ticket, View, EMPTY, PAGE_SIDE, V,
};
use std::collections::{BTreeMap, VecDeque};
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{mpsc, Arc, Condvar, Mutex};

/// C02 PAD in metres; binning adds one more whole cell on every side.
const BIN_PAD: f64 = 0.05;
/// C02 DOMAIN. Anything outside or non-finite rejects the whole build.
const DOMAIN: f32 = 32768.0;
/// DIR generations kept resident: live, pinned previous, staged, one spare.
const RING_MAX: usize = 4;
/// Per light direction, per face (S1 upper, S2 lower), as SS07.
pub const DIRECTION_BUDGET: u64 = 350_000_000;

/// Device memory. Metal: StorageModeShared buffer, `length()` / `contents()`.
/// P2 only ever writes through `ptr`; it never reads GPU memory back.
pub trait GpuMem: Send + Sync {
    fn len(&self) -> usize;
    fn ptr(&self) -> *mut u8;
}

/// Cooperative cancellation: S6 `upload.live()` / `!ticket.cancelled()`.
pub trait Guard: Sync {
    fn live(&self) -> bool;
    /// R10 (S6 R10): the S6 plan behind this guard, when the guard IS the
    /// plan. Whole partial builds need it for `dirty::prepare_local`.
    fn local_plan(&self) -> Option<&dirty::Plan> {
        None
    }
}
impl<F: Fn() -> bool + Sync> Guard for F {
    fn live(&self) -> bool {
        self()
    }
}
/// R10 (S6 R10): `let live: Live = plan.clone();` turns an `Arc<dirty::Plan>`
/// into the grant's guard, so Whole grants carry the plan for local builds.
impl Guard for dirty::Plan {
    fn live(&self) -> bool {
        self.ticket().live()
    }
    fn local_plan(&self) -> Option<&dirty::Plan> {
        Some(self)
    }
}

/// R10: the S6 key behind a generic resident key, if any (Whole is generic
/// over K; S6 `prepare_local` needs the real resident `dirty::Key`).
pub trait AsKey {
    fn as_key(&self) -> Option<dirty::Key>;
}
impl AsKey for dirty::Key {
    fn as_key(&self) -> Option<dirty::Key> {
        Some(*self)
    }
}
impl AsKey for Ticket {
    fn as_key(&self) -> Option<dirty::Key> {
        None
    }
}

/// What to rebuild. `Coarse` takes S6 `upload.coarse()` linear coarse ids;
/// an empty list is a validated restamp (no strip rebuilt).
pub enum Scope<'a> {
    All,
    Coarse(&'a [u32]),
}

/// One S6 authorisation. P2 never invents any of these values.
pub struct Grant<'a, K> {
    /// S6 `plan.key()`; returned with the bound pair for `checked_binding`.
    pub key: K,
    /// S6 `plan.layout_ticket()`; written into DIR[16..18] and checked by S3.
    pub ticket: Ticket,
    /// The resident key S6 based `scope` on (`plan.upload(resident)`).
    /// `Scope::Coarse` requires `base == Some(resident())`.
    pub base: Option<K>,
    pub scope: Scope<'a>,
    /// Owned cancellation handle (N07-R2-03): kept by the staged candidate
    /// so `activate` / `complete` can refuse a cancelled grant before any
    /// ring slot is taken or any byte is copied.
    pub live: Live,
}

/// Direct backend authorisation: the S6 plan itself (its ledger job owns
/// the STAGING pages), plus the same base / scope / live as `Grant`.
pub struct DirectGrant<'a> {
    pub plan: Arc<dirty::Plan>,
    pub base: Option<dirty::Key>,
    pub scope: Scope<'a>,
    pub live: Live,
}

/// S6 cancellation check that a staged candidate can hold, e.g.
/// `Arc::new(move || req.live())` with `req: dirty::Upload` (Clone).
pub type Live = Arc<dyn Guard + Send>;

/// JC-R2-02 trial (independent, default off): one binning / plane
/// workspace shared by the day and dusk profiles. Never changes table bytes.
/// R8: lent exclusively — while one profile's job holds it, the other
/// profile's `begin` returns `Busy` instead of allocating a second copy
/// (no doubled temporary tables when day and dusk build together).
#[derive(Default)]
pub struct SharedScratch {
    ws: Scratch,
    lent: bool,
}

/// R9: guard of one exclusive lend of a shared workspace, carried by the
/// Job. `end` disarms it before returning the workspace (so a late drop can
/// never clear another profile's lend). If the Job is dropped without
/// `end` (caller gave up, poisoned owner lock), the guard only clears the
/// `lent` flag: the workspace contents are lost and re-grown next time,
/// but the other profile is never left Busy forever.
struct Lend(Option<Arc<Mutex<SharedScratch>>>);
impl Lend {
    fn disarm(&mut self) {
        self.0 = None;
    }
}
impl Drop for Lend {
    fn drop(&mut self) {
        if let Some(s) = self.0.take() {
            if let Ok(mut g) = s.lock() {
                g.lent = false;
            }
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Plan {
    /// Strip height in fine rows, multiple of 8.
    pub strip_rows: u32,
    pub threads: usize,
    /// Rasterised strips allowed ahead of the committer (bounds scratch).
    pub window: usize,
    /// Fine row nearest the camera; its strips are built first (order only).
    pub focus_row: Option<u32>,
    /// JC-01 trial, independent switch. None: one x span per band (R1).
    /// Some(g): runs of dirty coarse columns, merged across gaps <= g.
    pub merge_gap: Option<u32>,
    /// JC-01 trial, independent switch: S3 `raster_strip_fused*` (one
    /// projection for both faces). Off: S3 `raster_strip*` (R1 path).
    pub fused: bool,
}
impl Default for Plan {
    fn default() -> Self {
        Self {
            strip_rows: 64,
            threads: 4,
            window: 6,
            focus_row: None,
            merge_gap: None,
            fused: false,
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    /// Private candidate ready for S6 (every strip committed; any raster
    /// error rejects the whole direction, S3 R2).
    /// R8: `requested` = Paths bits in force at `begin`; `actual` = the
    /// path that really ran (equal here, otherwise `PathMismatch`).
    Staged {
        strips: usize,
        pages: usize,
        visits: [u64; 2],
        requested: u32,
        actual: u32,
    },
    /// Grant died. No bindable byte changed; new slots returned.
    Cancelled,
    /// Another job of this profile still owns the POOL mirror (or the
    /// shared scratch, R8).
    Busy,
    Rejected(Fault),
    /// R8: the path that actually ran (e.g. DayProjection fell back to
    /// binning) differs from the registered one. The candidate was dropped
    /// and never staged; M2 re-registers `actual` in the S6 key and rebuilds.
    PathMismatch {
        requested: u32,
        actual: u32,
    },
}

/// R8: physical page order inside the POOL (S3 / P1 2×2 local order).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum PageOrder {
    /// Original strip order (default, the reference).
    #[default]
    Row,
    /// Adjacent ambiguous pages of a 2×2 coarse cluster in consecutive
    /// slots, only for pages the original policy would allocate anyway.
    Cluster2x2,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Activate {
    Live {
        gen: u64,
    },
    /// Ticket mismatch (stage kept), or grant cancelled, base moved, stage
    /// inconsistent, S6 verification failed (stage discarded, slots back).
    Refused,
    NotStaged,
    /// Grant still live and the ring is genuinely full (RING_MAX, all slots
    /// pinned or in flight). Stage kept; verify NOT called; retry later.
    RingBusy,
    /// A ring buffer allocation failed or came back short. Stage discarded,
    /// slots returned, verify NOT called, live untouched (N07-R3-04).
    NoMemory,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Stats {
    pub uploaded_bytes: u64,
    pub uploaded_pages: u64,
    pub dir_bytes: u64,
    pub released_slots: u64,
    pub cancelled: u64,
    pub discarded: u64,
    pub budget_rejects: u64,
    pub scratch_bytes: u64,
    /// JC-R2-02: builds that reused the previous binning.
    pub bins_reused: u64,
    /// N07-R3-04: stages discarded because a ring buffer allocation failed.
    pub no_memory: u64,
    /// R6 Direct: S6 `free_count` at the last ledger flush (S6's own count).
    pub direct_ledger_free: u64,
    /// R6 Direct: published leases whose S6 key differed from the stage.
    pub key_mismatch: u64,
    /// R7 S1 DayProjection: builds that used it / fell back to binning.
    pub projection_used: u64,
    pub projection_fallbacks: u64,
    /// R12: `Activate::RingBusy` returns (stage kept, live untouched).
    pub ring_busy: u64,
    /// R12: `Outcome::Rejected(Fault::Pool)` returns from `begin*`.
    pub pool_rejects: u64,
    /// R12: staged candidates found revoked at activation (late revoke):
    /// discarded, never activated, live untouched.
    pub late_revoked: u64,
    /// R12: S6 verification refused (Whole `verify` / Direct
    /// `publish_checked`): discarded, live untouched.
    pub verify_refused: u64,
}

/// R12: read-only report for M2 / S6 (no state change). Every failure path
/// of P2 leaves `live_generation` — the last complete table that `acquire`
/// keeps serving — unchanged; M2 decides HoldPrevious / Whole / new pool.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Health {
    pub backend: Backend,
    pub live_generation: Option<u64>,
    pub live_ticket: Option<Ticket>,
    /// The previous AS snapshot's generation is still pinned (hot switch).
    pub prev_pinned: bool,
    /// A verified, not yet activated candidate (kept across RingBusy).
    pub staged: bool,
    /// Direct: the S6 ledger is lent to a running job.
    pub ledger_lent: bool,
    /// Direct: plans whose private pages are not all cleared yet (incl.
    /// the S6 ledger's own pending cleanup).
    pub quarantined_plans: usize,
    pub cleanup_pending: bool,
    /// S6 `abandon_pool` ran: build a new pool + ledger and do a whole build.
    pub abandoned: bool,
    /// Direct: S6 leases waiting for the contiguous completion watermark.
    pub retiring_leases: usize,
    /// `begin_direct` would return `Rejected(Pool)` right now.
    pub direct_blocked: bool,
    /// R13: false while a Direct ledger is lent — `cleanup_pending` and
    /// `abandoned` are then unknown, not "false".
    pub ledger_known: bool,
    /// R13: definitely idle (Direct, ledger in hand, no candidate, no
    /// quarantine, no pending cleanup, not abandoned, not surrendering).
    pub pool_idle: bool,
    /// R13: whole-pool surrender protocol (see `PoolRelease`).
    pub surrendering: bool,
    pub can_rebuild: bool,
    pub can_destroy: bool,
    /// R13: releasing live / prev pins needs `completed >= pinned_until`.
    pub pinned_until: u64,
    /// R13: P2's contiguous completion watermark.
    pub completed: u64,
}

/// R13: refusal of a surrender step. Nothing was released; everything
/// stays pinned / owned as before.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refuse {
    /// Whole backend: use the ordinary `trim`; no S6 ledger involved.
    NotDirect,
    /// `stop_borrowing` has not run.
    NotStopped,
    /// A Job (writer) holds the ledger: cancel it and `end` it first.
    LedgerLent,
    /// The contiguous watermark does not cover the pinned entries yet.
    InFlight { need: u64, completed: u64 },
    /// S6 refused (e.g. `abandon_pool` → Stale, or not abandoned yet).
    Ledger(dirty::Error),
}

/// R13: rebuild vs destroy, kept apart (see `Solar::pool_release`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PoolRelease {
    pub can_rebuild: bool,
    pub can_destroy: bool,
    pub outstanding_leases: usize,
    pub retiring_leases: usize,
    pub need: u64,
    pub completed: u64,
}

/// R6: explicit CPU / GPU capacities of one profile (bytes unless noted).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Capacity {
    pub backend: Backend,
    /// Logical slots (0 = coarse only).
    pub page_cap: u32,
    /// Real GPU POOL (>= max(page_cap × 528, 16)).
    pub gpu_pool_bytes: usize,
    /// Whole: page_cap × 528 CPU mirror; Direct: 0.
    pub cpu_pool_bytes: usize,
    pub ring_gpu_bytes: usize,
    pub ring_cpu_bytes: usize,
    pub staged_cpu_bytes: usize,
    /// Own scratch (0 when shared; the sharer accounts it once).
    pub scratch_bytes: usize,
    /// Direct: S6 `free_count` (None while a Job holds the ledger, or Whole).
    pub ledger_free: Option<usize>,
}

/// R8: inputs of the two-generation peak bound (no GPU access).
#[derive(Clone, Copy, Debug)]
pub struct PeakInput {
    /// Fine grid [W, H] of this profile.
    pub grid: [u32; 2],
    /// P1 tail-column words (near / aux / summary), 0 without columns.
    pub columns_words: usize,
    /// Final city AS triangles fed to the build.
    pub triangles: usize,
    /// Upper bound of strip bands one triangle can touch (>= 1).
    pub bands_per_tri: usize,
}

/// R8: upper bound in bytes while two generations stay resident and one
/// build runs (GPU / CPU resident, build-time transient).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Peak {
    pub gpu: u64,
    pub cpu: u64,
    pub transient: u64,
    pub total: u64,
}

/// R14: the owners' real items (bytes) for `peak_items`. `None` / 0 means
/// P2's own conservative bound is used for that item.
#[derive(Clone, Copy, Debug)]
pub struct PeakSpec {
    pub base: PeakInput,
    /// S6: authorised coarse cells of a partial build (None: whole grid).
    pub authorised_cells: Option<u64>,
    /// S1: real DayProjection allocation (None: this Solar's cap).
    pub projection_bytes: Option<u64>,
    /// S2: dusk scratch per worker thread (None: lower::DUSK_PAGE_BUDGET).
    pub dusk_bytes_per_thread: Option<u64>,
    /// S3: staging beyond the claimed bitmap (0: none).
    pub s3_staging_bytes: u64,
    /// S6: SlotLedger resident bytes (Direct; 0 for Whole).
    pub ledger_bytes: u64,
}

/// R14: peak by actual allocation owner, one direction, two generations
/// resident and one build. Mutually exclusive items are not added twice
/// (`bins_or_projection` = max); the in-flight generation shares `pool_gpu`
/// (live ∪ prev ∪ new ≤ page_cap) and the DIR ring. `total` excludes the
/// host's point stream (`peak_pair` adds it once).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PeakItems {
    pub dir_gpu: u64,
    pub dir_cpu: u64,
    pub staged_dir: u64,
    pub pool_gpu: u64,
    pub pool_mirror: u64,
    pub ledger: u64,
    pub planes: u64,
    pub bins: u64,
    pub projection: u64,
    pub bins_or_projection: u64,
    pub dusk: u64,
    pub gather: u64,
    pub claimed: u64,
    pub s3_staging: u64,
    pub local: u64,
    /// R29: plain idle DuskScratch storage of workers off the page path.
    pub plain_workers: u64,
    pub resident: u64,
    pub transient: u64,
    pub total: u64,
}

/// R14: budget admission (M2 supplies a real budget; never invented).
/// (No PartialEq: `Plan` has none; match on the variant.)
#[derive(Clone, Copy, Debug)]
pub enum Admit {
    Normal { total: u64 },
    /// Use this plan (`low_memory_plan`), plus `Solar::low_memory(true)`.
    LowMemory { plan: Plan, total: u64 },
    /// Direct is blocked (surrender / quarantine / abandoned) and a Whole
    /// build of the same profile fits: new Whole Solar + whole build.
    Whole { total: u64 },
    /// Nothing fits: original query (A); no ticket is issued.
    Original { need: u64, budget: u64 },
}

/// R14: checked sum / product; overflow is a refusal, never a clamp.
fn ck_add(a: u64, b: u64) -> Result<u64, Fault> {
    a.checked_add(b).ok_or(Fault::Size)
}
fn ck_mul(a: u64, b: u64) -> Result<u64, Fault> {
    a.checked_mul(b).ok_or(Fault::Size)
}
fn ck_sub(a: u64, b: u64) -> Result<u64, Fault> {
    a.checked_sub(b).ok_or(Fault::Size)
}

/// R14: the low-memory recipe: one worker, window of one. No Paths bit
/// changes (no new ticket); output identical, build slower.
pub fn low_memory_plan(plan: &Plan) -> Plan {
    Plan {
        threads: 1,
        window: 1,
        ..*plan
    }
}

/// R14: both directions. With a shared workspace only the larger transient
/// is live at a time (the lend is exclusive); the host's point stream is
/// counted once for the pair.
pub fn peak_pair(
    a: &PeakItems,
    b: &PeakItems,
    shared_scratch: bool,
    stream_bytes: u64,
) -> Result<u64, Fault> {
    let transient = if shared_scratch {
        a.transient.max(b.transient)
    } else {
        ck_add(a.transient, b.transient)?
    };
    ck_add(ck_add(ck_add(a.resident, b.resident)?, transient)?, stream_bytes)
}

/// R15 (M2): profile shape known before any Solar exists.
#[derive(Clone, Copy, Debug)]
pub struct Shape {
    pub page_cap: u32,
    pub flags: u32,
    pub columns: u32,
    pub direct: bool,
    pub slim: bool,
}

/// R15 (M2): the R14 per-owner peak, computed from a `Shape` before any
/// large allocation (no Solar, no allocation). The projection term is
/// `spec.projection_bytes` as given (M2 passes S1 `projection_bound` only
/// for an eligible day build, else None). `Solar::peak_items` resolves
/// eligibility and its cap, then calls this — one formula for both.
pub fn peak_items_for(shape: &Shape, plan: &Plan, spec: &PeakSpec) -> Result<PeakItems, Fault> {
    let [w, h] = spec.base.grid;
    // R22 (N07-R14-05): a grid / strip height P1 would refuse is refused
    // here too, and a Direct profile must carry a real S6 ledger charge.
    if w == 0 || h == 0 || w % PAGE_SIDE != 0 || h % PAGE_SIDE != 0
        || plan.strip_rows == 0 || plan.strip_rows % PAGE_SIDE != 0
    {
        return Err(Fault::Grid);
    }
    if shape.direct && spec.ledger_bytes == 0 {
        return Err(Fault::Size);
    }
    let (w, h) = (w as u64, h as u64);
    let cells = ck_mul(w / 8, h / 8)?;
    let dir = ck_add(
        ck_add(128, ck_mul(cells, 16)?)?,
        ck_mul(spec.base.columns_words as u64, 4)?,
    )?;
    let cap = shape.page_cap as u64;
    let pool = ck_mul(cap, layout::PAGE_BYTES as u64)?.max(16);
    let ring = RING_MAX as u64;
    let cpu_dirs = if shape.slim { 3 } else { ring };
    let dir_gpu = ck_mul(ring, dir)?;
    let dir_cpu = ck_mul(cpu_dirs, dir)?;
    let staged_dir = dir;
    let pool_mirror = if shape.direct { 0 } else { pool };
    let ledger = if shape.direct { spec.ledger_bytes } else { 0 };
    let threads = plan.threads.clamp(1, 64) as u64;
    let window = (plan.window as u64).max(threads);
    let rows = plan.strip_rows as u64;
    let lanes = ck_add(threads, window)?;
    let mut planes = ck_mul(ck_mul(ck_mul(lanes, w)?, rows)?, 8)?;
    if shape.columns & layout::COL_NEAR != 0 {
        planes = ck_add(planes, ck_mul(ck_mul(ck_mul(lanes, w / 8)?, rows / 8)?, 4)?)?;
    }
    let tris = spec.base.triangles as u64;
    let bands = spec.base.bands_per_tri.max(1) as u64;
    // R22 (N07-R14-05): + the CSR start column (one u32 per band + 1).
    let band_rows = (h).div_ceil(plan.strip_rows as u64);
    let bins = ck_add(
        ck_add(ck_mul(tris, 4)?, ck_mul(ck_mul(tris, 4)?, bands)?)?,
        // R27 (N07-R26-05): + the live fill cursor copy (4 B per band).
        ck_add(ck_mul(ck_add(band_rows, 1)?, 4)?, ck_mul(band_rows, 4)?)?,
    )?;
    let projection = spec.projection_bytes.unwrap_or(0);
    let dusk = if lower::PAGE_DUSK && !plan.fused {
        let per = spec
            .dusk_bytes_per_thread
            .unwrap_or(lower::DUSK_PAGE_BUDGET as u64);
        ck_mul(threads, per)?
    } else {
        0
    };
    let gather = ck_mul(ck_mul(threads, tris)?, 36)?;
    // R29 (N07-R28-02): workers off the dusk page path still instantiate a
    // plain, idle DuskScratch — ordinary worker storage (S2
    // `dusk_plain_worker_base`), charged here, outside the dusk receipt.
    // R30 (N07-R29-04): always reserved — day workers are plain even when
    // the dusk page path is on (R29 reported 0 there); a dusk page worker
    // that is metered instead is over-reserved here (conservative).
    let plain_workers = ck_mul(threads, lower::dusk_plain_worker_base())?;
    let claimed = ck_mul(cap.div_ceil(64), 8)?;
    let local = ck_mul(spec.authorised_cells.unwrap_or(cells).min(cells), 20)?;
    let bins_or_projection = bins.max(projection);
    let resident = [dir_gpu, dir_cpu, staged_dir, pool, pool_mirror, ledger]
        .into_iter()
        .try_fold(0u64, ck_add)?;
    let transient = [
        planes,
        bins_or_projection,
        dusk,
        gather,
        claimed,
        spec.s3_staging_bytes,
        local,
        plain_workers,
    ]
    .into_iter()
    .try_fold(0u64, ck_add)?;
    Ok(PeakItems {
        dir_gpu,
        dir_cpu,
        staged_dir,
        pool_gpu: pool,
        pool_mirror,
        ledger,
        planes,
        bins,
        projection,
        bins_or_projection,
        dusk,
        gather,
        claimed,
        s3_staging: spec.s3_staging_bytes,
        local,
        plain_workers,
        resident,
        transient,
        total: ck_add(resident, transient)?,
    })
}

/// R15: allocation granularity and per-allocation metadata (M2 supplies;
/// 0 = none). Each GPU buffer is rounded up to `gpu_align` separately.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Overheads {
    pub gpu_align: u64,
    pub per_alloc_meta: u64,
}

/// R15: one direction's peak by lifetime class.
/// resident  — held for the whole life of the profile (rounded, + meta);
/// workspace — retained capacity of planes + gather (0 with low_memory);
/// exclusive — max(binning, projection): never both (R14 order);
/// build     — exists only while this direction builds.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PeakSplit {
    pub resident: u64,
    pub workspace: u64,
    pub exclusive: u64,
    pub build: u64,
    pub items: PeakItems,
}

impl PeakSplit {
    fn alone(&self) -> Result<u64, Fault> {
        ck_add(ck_add(ck_add(self.resident, self.workspace)?, self.exclusive)?, self.build)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Direction {
    Day,
    Dusk,
}

/// R15: both directions against ONE budget (no per-direction share of the
/// total). Residents always add; the point stream and any retained old
/// pool (pinned / surrendering, `retained_bytes`) are charged once. With a
/// shared workspace the lend is exclusive and builds are serial, so only
/// the mutually exclusive classes take a max; otherwise everything adds.
pub fn pair_total(
    day: &PeakSplit,
    dusk: &PeakSplit,
    shared_scratch: bool,
    stream_bytes: u64,
    retained_old: u64,
) -> Result<u64, Fault> {
    let fixed = ck_add(ck_add(ck_add(day.resident, dusk.resident)?, stream_bytes)?, retained_old)?;
    let moving = if shared_scratch {
        ck_add(
            ck_add(day.workspace.max(dusk.workspace), day.exclusive.max(dusk.exclusive))?,
            day.build.max(dusk.build),
        )?
    } else {
        ck_add(
            ck_add(ck_add(day.workspace, dusk.workspace)?, ck_add(day.exclusive, dusk.exclusive)?)?,
            ck_add(day.build, dusk.build)?,
        )?
    };
    ck_add(fixed, moving)
}

/// R15: inputs of the pair admission (all computed without allocation).
#[derive(Clone, Copy, Debug)]
pub struct PairInput {
    pub day: PeakSplit,
    pub dusk: PeakSplit,
    pub day_low: PeakSplit,
    pub dusk_low: PeakSplit,
    pub shared_scratch: bool,
    pub stream_bytes: u64,
    pub retained_old: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PairAdmit {
    Both { day_low: bool, dusk_low: bool, total: u64 },
    /// The other direction runs the original query (A). If its Solar still
    /// holds memory, the caller must have charged it in `retained_old`.
    Only { dir: Direction, low: bool, total: u64 },
    Original { need: u64, budget: u64 },
}

/// R15: revocable pair admission, current direction first. Order: both
/// normal → current normal + other low → both low → current alone normal →
/// current alone low → Original (A). Nothing is reserved or allocated.
pub fn admit_pair(p: &PairInput, current: Direction, budget: u64) -> Result<PairAdmit, Fault> {
    let (cur, cur_low, oth, oth_low) = match current {
        Direction::Day => (&p.day, &p.day_low, &p.dusk, &p.dusk_low),
        Direction::Dusk => (&p.dusk, &p.dusk_low, &p.day, &p.day_low),
    };
    let both = |c: &PeakSplit, o: &PeakSplit| -> Result<u64, Fault> {
        match current {
            Direction::Day => pair_total(c, o, p.shared_scratch, p.stream_bytes, p.retained_old),
            Direction::Dusk => pair_total(o, c, p.shared_scratch, p.stream_bytes, p.retained_old),
        }
    };
    let pick = |cl: bool, ol: bool, total: u64| match current {
        Direction::Day => PairAdmit::Both { day_low: cl, dusk_low: ol, total },
        Direction::Dusk => PairAdmit::Both { day_low: ol, dusk_low: cl, total },
    };
    for (c, o, cl, ol) in [(cur, oth, false, false), (cur, oth_low, false, true), (cur_low, oth_low, true, true)] {
        let total = both(c, o)?;
        if total <= budget {
            return Ok(pick(cl, ol, total));
        }
    }
    let fixed = ck_add(p.stream_bytes, p.retained_old)?;
    let mut need = u64::MAX;
    for (c, low) in [(cur, false), (cur_low, true)] {
        let total = ck_add(c.alone()?, fixed)?;
        if total <= budget {
            return Ok(PairAdmit::Only { dir: current, low, total });
        }
        need = need.min(total);
    }
    Ok(PairAdmit::Original { need, budget })
}

/// R16: what an existing Solar already holds, by owner class (see
/// `Solar::pool_charge`). Unknown items are charged at an upper bound and
/// flagged `conservative`; nothing unknown is charged as zero.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PoolCharge {
    /// live / prev ring entries + GPU POOL + Whole mirror + S6 ledger.
    pub current: u64,
    /// other ring entries still held + retiring leases + a surrendering pool.
    pub old: u64,
    /// staged DIR + its written / retired lists.
    pub staged: u64,
    /// this Solar's own workspace (real capacity).
    pub workspace: u64,
    /// the workspace shared by both directions (charge ONCE per pair).
    pub shared_workspace: u64,
    pub conservative: bool,
    /// R18: the Direct ledger part came from the owner credential bound
    /// (ledger lent to a Job) — for M2 / S6 reconciliation, never zero.
    pub ledger_from_owner: bool,
}

/// R16: one direction with its existing pool (if any): the candidate's
/// residents overlap the pool's current + staged (same POOL, same ring) —
/// take the larger; `old` is held in addition; workspaces are one object.
fn with_pool(c: &PeakSplit, pool: Option<&PoolCharge>) -> Result<PeakSplit, Fault> {
    let Some(p) = pool else {
        return Ok(*c);
    };
    Ok(PeakSplit {
        resident: ck_add(c.resident.max(ck_add(p.current, p.staged)?), p.old)?,
        workspace: c.workspace.max(p.workspace),
        ..*c
    })
}

fn pool_held(pool: Option<&PoolCharge>) -> Result<u64, Fault> {
    match pool {
        Some(p) => [p.current, p.old, p.staged, p.workspace]
            .into_iter()
            .try_fold(0u64, ck_add),
        None => Ok(0),
    }
}

/// R16: `pair_total` with the existing pools. The shared workspace object
/// is charged once (the larger of the pools' report and the candidates'
/// workspace), point stream and `retained_old` once.
pub fn pair_total_pools(
    day: &PeakSplit,
    day_pool: Option<&PoolCharge>,
    dusk: &PeakSplit,
    dusk_pool: Option<&PoolCharge>,
    shared_scratch: bool,
    stream_bytes: u64,
    retained_old: u64,
) -> Result<u64, Fault> {
    let d = with_pool(day, day_pool)?;
    let k = with_pool(dusk, dusk_pool)?;
    let shared = day_pool
        .map_or(0, |p| p.shared_workspace)
        .max(dusk_pool.map_or(0, |p| p.shared_workspace));
    let base = pair_total(&d, &k, shared_scratch, stream_bytes, retained_old)?;
    if shared_scratch {
        // pair_total charged max(workspace); the shared object may be larger.
        let ws = d.workspace.max(k.workspace);
        ck_add(base, shared.saturating_sub(ws))
    } else {
        ck_add(base, shared)
    }
}

/// R16: `admit_pair` with the existing pools; same order (current first).
/// `Only`: the other direction's pool is still held and charged in full.
pub fn admit_pair_pools(
    p: &PairInput,
    day_pool: Option<&PoolCharge>,
    dusk_pool: Option<&PoolCharge>,
    current: Direction,
    budget: u64,
) -> Result<PairAdmit, Fault> {
    let (cur, cur_low, oth, oth_low, cur_pool, oth_pool) = match current {
        Direction::Day => (&p.day, &p.day_low, &p.dusk, &p.dusk_low, day_pool, dusk_pool),
        Direction::Dusk => (&p.dusk, &p.dusk_low, &p.day, &p.day_low, dusk_pool, day_pool),
    };
    let both = |c: &PeakSplit, o: &PeakSplit| -> Result<u64, Fault> {
        match current {
            Direction::Day => pair_total_pools(
                c, cur_pool, o, oth_pool, p.shared_scratch, p.stream_bytes, p.retained_old,
            ),
            Direction::Dusk => pair_total_pools(
                o, oth_pool, c, cur_pool, p.shared_scratch, p.stream_bytes, p.retained_old,
            ),
        }
    };
    let pick = |cl: bool, ol: bool, total: u64| match current {
        Direction::Day => PairAdmit::Both { day_low: cl, dusk_low: ol, total },
        Direction::Dusk => PairAdmit::Both { day_low: ol, dusk_low: cl, total },
    };
    for (c, o, cl, ol) in [(cur, oth, false, false), (cur, oth_low, false, true), (cur_low, oth_low, true, true)] {
        let total = both(c, o)?;
        if total <= budget {
            return Ok(pick(cl, ol, total));
        }
    }
    let shared = cur_pool
        .map_or(0, |q| q.shared_workspace)
        .max(oth_pool.map_or(0, |q| q.shared_workspace));
    let fixed = [p.stream_bytes, p.retained_old, pool_held(oth_pool)?]
        .into_iter()
        .try_fold(0u64, ck_add)?;
    let mut need = u64::MAX;
    for (c, low) in [(cur, false), (cur_low, true)] {
        let mine = with_pool(c, cur_pool)?;
        // R17: the shared workspace is ONE object. Shared: it and this
        // direction's workspace overlap — charge the larger once (R16 added
        // both). Not shared: the reported shared figure is 0 anyway.
        let ws = if p.shared_scratch {
            mine.workspace.max(shared)
        } else {
            ck_add(mine.workspace, shared)?
        };
        let alone = [mine.resident, ws, mine.exclusive, mine.build]
            .into_iter()
            .try_fold(0u64, ck_add)?;
        let total = ck_add(alone, fixed)?;
        if total <= budget {
            return Ok(PairAdmit::Only { dir: current, low, total });
        }
        need = need.min(total);
    }
    Ok(PairAdmit::Original { need, budget })
}

/// R15: post-build accounting (S1 actual projection vs reservation, real
/// workspace size at return). `over` = actual above reservation: M2 must
/// re-admit with the actual figure before the next build.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BuildCharge {
    pub projection_reserved: u64,
    pub projection_actual: u64,
    pub scratch_actual: u64,
    pub over: bool,
    /// R17 (S1 `ProjectionCharge::split`): still held by the workers, and
    /// the short high-water excess over it (held + transient = peak; after
    /// a fallback to binning held is 0, the projection peak stays here).
    pub projection_held: u64,
    pub projection_transient: u64,
    /// R25 (S1 `DayReceipt`): CSR (binning) high-water and still-held
    /// bytes, and the combined day peak / held of the whole job (every
    /// exit, incl. cancel, error, allocation failure).
    pub csr_peak: u64,
    pub csr_held: u64,
    pub day_peak: u64,
    pub day_held: u64,
    /// R25 (S2 `DuskScratch::tracked`): sum of every dusk worker's own
    /// high-water, accumulated on drop (normal, cancelled, early, unwind).
    pub dusk_peak: u64,
    /// R26: judged by S1 `FrozenDay::finish` (admission-time frozen plan).
    pub frozen: bool,
    /// R26: day + dusk + workspace actual peak (checked; MAX on overflow).
    pub total_peak: u64,
    /// R26: full-item receipt — frozen, not over, dusk finite. M2 with a
    /// budget accepts ONLY a complete receipt.
    pub complete: bool,
    /// R27 (N07-R26-06): real plane / gather capacities at return (they
    /// only grow during a run, so these are the job high-waters).
    pub planes_actual: u64,
    pub gather_actual: u64,
    /// R27 (N07-R26-02): which direction this receipt is for.
    pub direction_day: Option<bool>,
    /// R28 (N07-R27-03): gated workspace high-waters (planes / gather).
    pub planes_peak: u64,
    pub gather_peak: u64,
    /// R30 (N07-R29-01/02): the real layout ticket of the job that produced
    /// this receipt (M2 accepts it only for its own ticket) and its backend.
    pub ticket: Option<Ticket>,
    pub direct: bool,
    /// R30 (N07-R29-04): measured plain-worker storage and exported
    /// occupancy map; `unmeasured` bits = items P2 cannot measure (1: S3
    /// writer-internal claimed / work, 2: S6 Local ids) — reserved only.
    pub plain_actual: u64,
    pub claims_actual: u64,
    // Kept separate from total_peak. The split already charges these in work
    // (inline bitmap) and resident (written list). Exact fixed recipe only.
    pub writer_inline_bytes: Option<u64>,
    pub writer_list_bytes: Option<u64>,
    pub unmeasured: u32,
}

fn round_up(n: u64, align: u64) -> Result<u64, Fault> {
    if align <= 1 {
        return Ok(n);
    }
    ck_mul(n.div_ceil(align), align)
}

/// R15 (M2, Solar-free): one direction by lifetime class. Grid is checked
/// before P1's `dir_bytes` / `column_bytes` (their plain arithmetic is safe
/// only for legal grids). Every GPU buffer is rounded to `oh.gpu_align` and
/// every allocation carries `oh.per_alloc_meta` (S6 `direct_allocations`
/// for the ledger's own count). S3 R15 `writer_peak_parts`: `keep` (Whole
/// written / retired / named lists, held while a stage waits — e.g. across
/// RingBusy) is RESIDENT, `work` replaces the R14 `s3_staging` scalar in
/// `build`; the claimed bitmap stays P2's item. `low_memory`: the
/// workspace is not retained between builds and moves into `build`.
pub fn peak_split_for(
    shape: &Shape,
    plan: &Plan,
    spec: &PeakSpec,
    oh: &Overheads,
    low_memory: bool,
    batched: bool,
) -> Result<PeakSplit, Fault> {
    // R16: kept for R15 callers; same lifetime classes, P1-bound residents.
    candidate_split(
        shape,
        plan,
        spec,
        oh,
        &SplitOpts {
            low_memory,
            batched,
            dusk_indexed: false,
        },
    )
}

/// R16: ring capacity owned by P2 (M2 never guesses RING_MAX).
pub const RING_CAPACITY: usize = RING_MAX;

/// R16: CPU DIR copies kept by the ring (slim keeps 3), staged copy apart.
pub fn cpu_dir_copies(slim: bool) -> u64 {
    if slim {
        3
    } else {
        RING_CAPACITY as u64
    }
}

/// R16: options of one candidate direction.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct SplitOpts {
    pub low_memory: bool,
    /// runs ‖ Cluster2x2 (S3 batched writer).
    pub batched: bool,
    /// This direction takes the S2 `raster_dusk_indexed` zero-copy path
    /// (no gathered vertex copies; the retained gather is freed first).
    pub dusk_indexed: bool,
}

/// R16 (M2, Solar-free candidate): one direction by lifetime class with
/// P1 R15 `budget_items` for the residents — GPU DIR = RING_CAPACITY ×
/// `dir_bound_bytes`, POOL = `pool_bound_bytes` (placeholder + alignment),
/// CPU DIR = `cpu_dir_copies` + staged × logical `dir_bytes()`, Whole
/// mirror = `mirror_bytes + mirror_free_bytes` (metadata charged). Align =
/// `oh.gpu_align` (0 → 4; P1 refuses a non power of two). S3
/// `writer_peak_parts` keep → resident, work → build; S6 ledger from the
/// spec; per-allocation metadata incl. S6 `direct_allocations`.
pub fn candidate_split(
    shape: &Shape,
    plan: &Plan,
    spec: &PeakSpec,
    oh: &Overheads,
    opts: &SplitOpts,
) -> Result<PeakSplit, Fault> {
    let abi = if shape.columns & layout::COL_ROWS != 0 {
        layout::MAGIC_ROWS
    } else {
        layout::MAGIC
    };
    // P1 R16 `budget_items_aligned`: P2's rounding (align <= 1: none).
    let b = layout::budget_items_aligned(
        &layout::BudgetAsk {
            grid: spec.base.grid,
            flags: shape.flags,
            columns: shape.columns,
            abi,
            page_cap: shape.page_cap,
            align: 4,
            mirrored: !shape.direct,
        },
        oh.gpu_align,
    )?;
    let mut items = peak_items_for(shape, plan, spec)?;
    if opts.dusk_indexed {
        // No vertex copies on this path (S2 indexed; gather freed first).
        items.gather = 0;
    }
    let dir = b.dir_bytes().ok_or(Fault::Size)?;
    let ring = RING_CAPACITY as u64;
    let cpu_dirs = cpu_dir_copies(shape.slim);
    let dir_gpu = ck_mul(ring, b.dir_bound_bytes)?;
    let pool_gpu = b.pool_bound_bytes;
    let dir_cpu = ck_mul(cpu_dirs, dir)?;
    let mirror = ck_add(b.mirror_bytes, b.mirror_free_bytes)?;
    let ledger_allocs = if shape.direct {
        // S6 R16 `direct_charge` (new pool: ring + candidate, no retiring).
        dirty::direct_charge(shape.page_cap, RING_CAPACITY, 0)
            .ok_or(Fault::Size)?
            .allocations
    } else {
        0
    };
    // GPU DIR ring + POOL + CPU DIR copies + staged DIR + [Whole mirror,
    // its free list] + S6 ledger allocations.
    let allocs = ck_add(ring + 1 + cpu_dirs + 1 + 2 * u64::from(!shape.direct), ledger_allocs)?;
    let meta = ck_mul(allocs, oh.per_alloc_meta)?;
    let (keep, work) = index::writer_peak_parts(
        shape.page_cap,
        shape.direct,
        opts.batched,
        spec.authorised_cells,
    )?;
    // R24: a full build keeps its exported real occupancy (finish_into)
    // with the candidate until activation / discard — one more map.
    let held_map = if spec.authorised_cells.is_none() { items.claimed } else { 0 };
    let resident = [dir_gpu, pool_gpu, dir_cpu, dir, mirror, items.ledger, meta, keep, held_map]
        .into_iter()
        .try_fold(0u64, ck_add)?;
    let ws = ck_add(items.planes, items.gather)?;
    let rest = [items.dusk, items.claimed, work, items.local, items.plain_workers]
        .into_iter()
        .try_fold(0u64, ck_add)?;
    let (workspace, build) = if opts.low_memory {
        (0, ck_add(rest, ws)?)
    } else {
        (ws, rest)
    };
    Ok(PeakSplit {
        resident,
        workspace,
        exclusive: items.bins_or_projection,
        build,
        items,
    })
}

/// R16 (M2): overheads P2 applies when M2 has none of its own. 16 KiB is
/// the Apple-silicon VM page that shared MTLBuffers are rounded to; 64 B
/// per allocation covers a Vec header plus an allocator header. Both are
/// stated assumptions, not measurements; M2 may pass its own `Overheads`
/// to `candidate_split` instead.
pub const CONSERVATIVE_OVERHEADS: Overheads = Overheads {
    gpu_align: 16 * 1024,
    per_alloc_meta: 64,
};

/// R16 (M2's requested shape): a Solar-free candidate where P2 gathers the
/// owners' checked items itself — S1 `projection_bound` (only when a day
/// projection is possible and `day_scratch` is given), S2
/// `dusk_bytes_per_thread` (non-fused dusk page path), S3 staging through
/// `writer_peak_parts` (both batched choices, the larger kept), S6
/// `direct_charge` (new pool), P1 `budget_items_aligned`, overheads
/// `CONSERVATIVE_OVERHEADS`. Integer-wise conservative: no indexed dusk
/// saving, whole-grid local bound. Any unknown item → Err (M2: level not
/// provable, no estimate).
pub fn candidate_for(
    shape: &Shape,
    plan: &Plan,
    base: PeakInput,
    low_memory: bool,
    day_scratch: Option<usize>,
) -> Result<PeakSplit, Fault> {
    let day_possible = shape.flags == 2 && shape.columns & layout::COL_NEAR == 0 && !plan.fused;
    let projection_bytes = match (day_possible, day_scratch) {
        (true, Some(cap)) => Some(upper::projection_bound(base.grid, base.triangles, None, cap)?),
        _ => None,
    };
    let dusk_bytes_per_thread = if lower::PAGE_DUSK && !plan.fused {
        Some(lower::dusk_bytes_per_thread(base.grid, plan.strip_rows)?)
    } else {
        None
    };
    let ledger_bytes = if shape.direct {
        dirty::direct_charge(shape.page_cap, RING_CAPACITY, 0)
            .ok_or(Fault::Size)?
            .total_bytes
    } else {
        0
    };
    let spec = PeakSpec {
        base,
        authorised_cells: None,
        projection_bytes,
        dusk_bytes_per_thread,
        // Replaced by `writer_peak_parts` inside `candidate_split`.
        s3_staging_bytes: 0,
        ledger_bytes,
    };
    let oh = CONSERVATIVE_OVERHEADS;
    let mut best: Option<PeakSplit> = None;
    for batched in [false, true] {
        let opts = SplitOpts {
            low_memory,
            batched,
            dusk_indexed: false,
        };
        let s = candidate_split(shape, plan, &spec, &oh, &opts)?;
        best = match best {
            Some(b) if b.alone()? >= s.alone()? => Some(b),
            _ => Some(s),
        };
    }
    best.ok_or(Fault::Size)
}

/// Outcome of moving a stage into a ring slot (N07-R3-04).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Up {
    /// DIR + pages are in an unbound ring slot.
    Ready,
    /// Ring at RING_MAX, all slots pinned or in flight; retry next frame.
    Busy,
    /// Grant cancelled before any slot was taken.
    Dead,
    /// Allocator returned None or a short buffer.
    NoMemory,
    /// Stage inconsistent with slot bookkeeping or POOL range.
    Invalid,
    /// No stage.
    Missing,
}

/// One immutable {DIR, POOL} pair for one frame. Lengths are the real
/// buffer lengths (M2 `PairKey`), never fields read back from the table.
pub struct Bound<'a, M, K> {
    pub dir: &'a M,
    pub pool: &'a M,
    /// CPU copy of this DIR for S6 `checked_binding` (no GPU readback).
    pub cpu: &'a DirBuf,
    pub key: K,
    pub ticket: Ticket,
    /// Real DIR buffer words (may include an aligned tail).
    pub dir_words: u32,
    /// Real POOL buffer words (page_cap 0: placeholder of >= 4 words).
    pub pool_words: u32,
    /// Logical POOL capacity, page_cap × 132 (0 is legal: coarse only).
    /// N07-R2-01: hosts check capacity <= real words, never words % 132.
    pub pool_logical_words: u32,
    /// R7: the configured DIR ABI (`layout::MAGIC` or `MAGIC_ROWS`); M2
    /// writes it to k07.version, the shader requires it == DIR[20].
    pub abi: u32,
    /// False → bind with flags 0 (the frame's AS is another snapshot).
    pub certified: bool,
}
impl<M, K> Bound<'_, M, K> {
    /// S4 `sun219_checked` / M2Control07.frame. `acceleration` is the AS
    /// snapshot actually bound this frame (S6 Frame), not the table's.
    pub fn frame(&self, acceleration: u32) -> [u32; 4] {
        [
            acceleration,
            self.ticket.epoch,
            self.dir_words,
            self.pool_words,
        ]
    }
}

struct Ring<M, K> {
    mem: M,
    /// CPU copy of exactly the bytes in `mem` (bindable generations only).
    cpu: DirBuf,
    key: Option<K>,
    ticket: Ticket,
    gen: u64,
    last_use: u64,
    /// Direct backend: the unique S6 lease of this published generation.
    lease: Option<dirty::SlotLease>,
    /// Direct: the lease S6 issued names this slot's key (R6 check).
    lease_ok: bool,
    /// R22 (S6 R21): Whole only — the S6 grant this generation was built
    /// under (from the build guard's Plan); proves `can_unpin` for prev.
    s6: Option<dirty::Ticket>,
}

struct Stage<K> {
    dir: DirBuf,
    /// New slots written by this build (all FREE until activation).
    written: Vec<u32>,
    /// Slots named by rebuilt entries of the base DIR (partial only).
    retired: Vec<u32>,
    full: bool,
    view: View,
    key: K,
    ticket: Ticket,
    base_gen: Option<u64>,
    /// DIR ring slot already holding `dir` (unbound until activation).
    ring: Option<usize>,
    /// The grant's cancellation handle (N07-R2-03).
    live: Live,
    /// Direct backend: the S6 plan whose ledger job owns the STAGING pages.
    plan: Option<Arc<dirty::Plan>>,
    /// R8: Paths bits of the path that actually produced this candidate.
    actual: u32,
    /// R24: the validated real occupancy of a full build (empty for
    /// partial builds); kept with the candidate only, never across tickets.
    claims: Vec<u64>,
}

#[derive(Default)]
struct Scratch {
    band: Vec<[u16; 2]>,
    start: Vec<u32>,
    list: Vec<u32>,
    gather: Vec<Vec<V>>,
    /// Reused (hi, lo, all_min) strip planes; same type as `Planes`.
    planes: Vec<Planes>,
    /// Inputs the current `band/start/list` were built from (JC-R2-02).
    bins: Option<BinTag>,
}

/// Exact inputs of one binning: projection, band height, the read-only
/// point stream (address, length) and the S6 snapshot that fixes its
/// content. Any difference rebins.
#[derive(Clone, Copy)]
struct BinTag {
    view: View,
    rows: u32,
    ptr: usize,
    len: usize,
    snapshot: u32,
}
impl BinTag {
    fn same(&self, o: &BinTag) -> bool {
        same_view(&self.view, &o.view)
            && self.rows == o.rows
            && self.ptr == o.ptr
            && self.len == o.len
            && self.snapshot == o.snapshot
    }
}

impl Scratch {
    /// R27 (N07-R26-06): strip planes alone (real capacities, bytes).
    fn planes_bytes(&self) -> u64 {
        self.planes
            .iter()
            .map(|(a, b, c)| (a.capacity() + b.capacity() + c.capacity()) as u64 * 4)
            .sum()
    }

    /// R27 (N07-R26-06): gathered vertex copies alone (real capacities).
    fn gather_bytes(&self) -> u64 {
        self.gather.iter().map(|v| v.capacity() as u64 * 12).sum()
    }

    fn bytes(&self) -> u64 {
        let p: usize = self
            .planes
            .iter()
            .map(|(a, b, c)| (a.capacity() + b.capacity() + c.capacity()) * 4)
            .sum();
        let g: usize = self.gather.iter().map(|v| v.capacity() * 12).sum();
        (self.band.capacity() * 4 + self.start.capacity() * 4 + self.list.capacity() * 4 + p + g)
            as u64
    }
}

const FREE: u8 = 0;
const HELD: u8 = 1;
const ORPHAN: u8 = 2;

/// One light-direction profile (day or dusk): DIR ring + one POOL. P2 is
/// the only manager of this POOL (S6 `directory()` mode is not combined).
pub struct Solar<M: GpuMem, K: Copy + PartialEq + Send + Sync + AsKey> {
    alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
    page_cap: u32,
    flags: u32,
    /// P1 v2 tail columns (COL_NEAR / COL_AUX_*), fixed per profile; a
    /// change is a new Solar (S6 forces a full rebuild via inputs).
    columns: u32,
    /// CPU POOL mirror; None while a `Job` owns it (releases are deferred).
    pool: Option<PoolBuf>,
    deferred: Vec<u32>,
    /// Shared with a running Direct job (it writes STAGING pages only).
    gpu_pool: Arc<M>,
    /// Backend fixed at construction (never switched while alive).
    direct: bool,
    /// Direct backend: the single S6 page ledger of this POOL; None while a
    /// Job holds it (discards and retires are then queued).
    ledger: Option<dirty::SlotLedger>,
    /// R16 (S6 R16): this pool's owner credential, taken once from the
    /// ledger at construction (no write right); lets `pool_charge` charge a
    /// lent ledger via `retained_direct` instead of guessing.
    ledger_owner: Option<dirty::DirectOwner>,
    /// Direct: leases of retired generations awaiting `ledger.retire`.
    /// R13: with the ring entry's last submitted use (S6 R12 `retire_after`
    /// floor; the physical binding can outlive its last certified sample).
    retiring: Vec<(dirty::SlotLease, u64)>,
    /// Direct: stages discarded while the ledger was checked out.
    dead_plans: Vec<Arc<dirty::Plan>>,
    /// R13: `stop_borrowing` ran (irreversible): no begin, no acquire, no
    /// staging on this pool; only the whole-pool surrender protocol.
    surrender: bool,
    ring: Vec<Ring<M, K>>,
    live: Option<usize>,
    /// Newest generation of the previous AS snapshot, pinned until a frame
    /// binds `live`, so a rebuild never strips the old AS of its table.
    prev: Option<usize>,
    live_view: Option<View>,
    next_gen: u64,
    slot_state: Vec<u8>,
    orphans: VecDeque<(u64, u32)>,
    gens: VecDeque<(u64, usize)>,
    completed: u64,
    retired_upto: u64,
    staged: Option<Stage<K>>,
    scratch: Scratch,
    /// JC-R2-02 trial: when set, `scratch` stays empty and jobs borrow this.
    shared: Option<Arc<Mutex<SharedScratch>>>,
    /// JC-R2-02 trial: skip rebinning on identical inputs (default off).
    reuse_bins: bool,
    /// JC-R3-01 trial: retired ring slots drop their CPU DIR (default off).
    slim: bool,
    /// J07-R3-01 shared-edge full-cover pass (S2), default Off.
    quad: Quad,
    /// R6 S3 contiguous fine-page runs (default off).
    runs: bool,
    /// R7 S1 DayProjection request and its scratch budget (default off).
    day: bool,
    day_scratch: usize,
    /// R14 optional low-memory switch (default off; no Paths bit).
    low_memory: bool,
    /// R26: S1 `FrozenDay` armed by M2 for the next build (moved into it).
    frozen_day: Option<upper::FrozenDay>,
    /// R27: same-ticket dusk limits armed by M2 for the next build.
    dusk_limit: Option<(dirty::Ticket, u64, u64)>,
    /// R28: same-ticket planes / gather limits armed by M2 for the next build.
    work_limit: Option<(dirty::Ticket, u64, u64)>,
    /// R15: post-build accounting of the last `end` (see `BuildCharge`).
    last_charge: Option<BuildCharge>,
    /// R7: serials completed out of order, above the contiguous watermark.
    done_ahead: std::collections::BTreeSet<u64>,
    /// R8: 2×2 local page order request (default Row).
    order: PageOrder,
    /// R8: Paths bits M2 registered in the S6 key (None = paths(plan)).
    registered: Option<u32>,
    pub stats: Stats,
}

/// J07-R3-01 (S2 `quad_cover*`), parallel trial, default Off. Choosing
/// Exact or Guarded is the host's declaration that the granted point stream
/// is the final opaque city AS at full precision with no culling or alpha
/// test (and, for Exact, watertight shared-edge intersection). A user switch
/// alone is not that evidence; M2 also records the mode in the S6 key.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Quad {
    #[default]
    Off,
    Exact,
    Guarded,
}

/// R7: the effective path combination of one profile, for M2's switches and
/// the S6 algorithm key (`bits`). Any bit change requires a new S6 grant
/// and a full rebuild. `paths()` reports what is actually in force after
/// P2's own constraints (e.g. DayProjection off when not eligible).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Paths {
    pub direct: bool,
    pub rows: bool,
    pub runs: bool,
    pub day_projection: bool,
    pub quad: Quad,
    pub fused: bool,
    pub merge_gap: bool,
    pub share: bool,
    pub reuse_bins: bool,
    pub slim: bool,
    /// R8: 2×2 local page order.
    pub cluster: bool,
}
impl Paths {
    /// Stable bit order (append-only across rounds).
    pub fn bits(&self) -> u32 {
        let q = match self.quad {
            Quad::Off => 0u32,
            Quad::Exact => 1,
            Quad::Guarded => 2,
        };
        (self.direct as u32)
            | (self.rows as u32) << 1
            | (self.runs as u32) << 2
            | (self.day_projection as u32) << 3
            | q << 4
            | (self.fused as u32) << 6
            | (self.merge_gap as u32) << 7
            | (self.share as u32) << 8
            | (self.reuse_bins as u32) << 9
            | (self.slim as u32) << 10
            | (self.cluster as u32) << 11
    }

    /// R9: inverse of `bits`. None for undefined bits (12..) or quad == 3,
    /// so a key carrying a path this P2 does not know is never accepted.
    pub fn from_bits(bits: u32) -> Option<Paths> {
        if bits >> 12 != 0 {
            return None;
        }
        let quad = match (bits >> 4) & 3 {
            0 => Quad::Off,
            1 => Quad::Exact,
            2 => Quad::Guarded,
            _ => return None,
        };
        let b = |i: u32| bits >> i & 1 == 1;
        Some(Paths {
            direct: b(0),
            rows: b(1),
            runs: b(2),
            day_projection: b(3),
            quad,
            fused: b(6),
            merge_gap: b(7),
            share: b(8),
            reuse_bins: b(9),
            slim: b(10),
            cluster: b(11),
        })
    }
}

/// R9: the single request-bit encoder for M2 — the same bits for the
/// intention ("requested") and, via `Solar::paths(plan)`, the selection.
pub fn request_bits(req: &Paths) -> u32 {
    req.bits()
}

/// POOL backend, fixed at construction. Whole is the default (R4 path).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Backend {
    Whole,
    Direct,
}

/// `n` consecutive pages starting at `first` as one writable `n × 132` word
/// slice of the GPU POOL, or None. The only place a mutable view of GPU
/// memory is created. R6 (no cross-slot writes): the run must lie inside the
/// LOGICAL capacity (`first + n <= cap`), not merely inside the real buffer
/// (which may be longer because of alignment), and inside the real buffer.
/// Callers pass slots the S6 ledger has just handed to this job (FREE →
/// STAGING) or that this job owns as STAGING: no bindable DIR (live, prev,
/// in flight, old ticket) names them, and only the single committer thread
/// writes, so the slice aliases nothing the GPU or another thread reads.
fn page_run<'a, G: GpuMem + ?Sized>(gpu: &'a G, cap: u32, first: u32, n: u32) -> Option<&'a mut [u32]> {
    if n == 0 || first.checked_add(n)? > cap {
        return None;
    }
    let off = (first as usize).checked_mul(layout::PAGE_BYTES)?;
    let len = (n as usize).checked_mul(layout::PAGE_BYTES)?;
    let end = off.checked_add(len)?;
    if end > gpu.len() {
        return None;
    }
    // R20 (N07-R5-04): a null or misaligned mapping is a refusal, never a
    // write (callers then report the page as NOT cleared to S6).
    let base = gpu.ptr() as usize;
    if base == 0 || base % std::mem::align_of::<u32>() != 0 {
        return None;
    }
    // SAFETY: range checked against logical capacity and the real
    // allocation; 4-byte aligned (Metal contents are page aligned,
    // PAGE_BYTES is a multiple of 4); exclusivity per the contract above.
    Some(unsafe {
        std::slice::from_raw_parts_mut(
            gpu.ptr().add(off) as *mut u32,
            n as usize * layout::PAGE_WORDS,
        )
    })
}

/// Exactly one page (`slot < cap`), see `page_run`.
fn page_slice<'a, G: GpuMem + ?Sized>(gpu: &'a G, cap: u32, slot: u32) -> Option<&'a mut [u32]> {
    page_run(gpu, cap, slot, 1)
}

/// Clear the code word of a private (STAGING) page before it returns to
/// FREE, as the S6 ledger requests on discard / failed publish.
/// R11: `false` when the slot is out of range or the mapping is short —
/// the page was NOT cleared and S6 keeps it private (`discard_checked`).
/// Writing 0 again on a retry is idempotent.
fn clear_page<G: GpuMem + ?Sized>(gpu: &G, cap: u32, slot: u32) -> bool {
    match page_slice(gpu, cap, slot) {
        Some(p) if !p.is_empty() => {
            p[0] = 0;
            true
        }
        _ => false,
    }
}

/// R11: one S6 `discard_checked` attempt for `plan`. `true` = nothing of
/// this plan is private any more (all cleared, or `Stale`: not / no longer
/// this ledger's job). `false` = a clear failed (short mapping →
/// `Allocation`); S6 kept the uncleared suffix and the revoked job, so the
/// caller must keep the plan quarantined and retry. Never reports a page
/// as cleared that `clear_page` refused.
fn discard_once<G: GpuMem + ?Sized>(
    l: &mut dirty::SlotLedger,
    plan: &dirty::Plan,
    gpu: &G,
    cap: u32,
) -> bool {
    match l.discard_checked(plan, |s| clear_page(gpu, cap, s)) {
        Ok(()) | Err(dirty::Error::Stale) => true,
        Err(_) => false,
    }
}

fn same_view(a: &View, b: &View) -> bool {
    let f = |x: f64| x.to_bits();
    a.grid == b.grid
        && f(a.dx) == f(b.dx)
        && f(a.dy) == f(b.dy)
        && a.u.map(f) == b.u.map(f)
        && a.v.map(f) == b.v.map(f)
        && a.d.map(f) == b.d.map(f)
        && f(a.u0) == f(b.u0)
        && f(a.v0) == f(b.v0)
        && a.s.map(f32::to_bits) == b.s.map(f32::to_bits)
}

fn copy_words(dst: &mut DirBuf, src: &DirBuf) {
    dst.words.clear();
    dst.words.extend_from_slice(&src.words);
}

impl<M: GpuMem, K: Copy + PartialEq + Send + Sync + AsKey> Solar<M, K> {
    /// `alloc(bytes)` returns shared device memory or None. Failure here
    /// means "no table": the caller keeps the original RT path (arm A).
    pub fn new(
        alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<Self, Fault> {
        Self::make(alloc, page_cap, flags, columns, false)
    }

    pub fn backend(&self) -> Backend {
        if self.direct {
            Backend::Direct
        } else {
            Backend::Whole
        }
    }

    /// Whole: CPU PoolBuf mirror + dirty-page copy (R4). Direct: no CPU POOL
    /// at all; the S6 SlotLedger owns slot state and pages go straight to
    /// the GPU POOL. Either way any allocation failure means "no table" (A).
    fn make(
        alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
        page_cap: u32,
        flags: u32,
        columns: u32,
        direct: bool,
    ) -> Result<Self, Fault> {
        // P1 v2: flags 2 (upper only) or 3 (upper + lower), nothing else.
        if flags != 2 && flags != 3 {
            return Err(Fault::Size);
        }
        let (pool, ledger) = if direct {
            let l = dirty::SlotLedger::new(page_cap).map_err(|_| Fault::Budget)?;
            (None, Some(l))
        } else {
            (Some(PoolBuf::new(page_cap)?), None)
        };
        // page_cap 0 (coarse only) still binds a real, never-read buffer.
        let need = (page_cap as usize)
            .checked_mul(layout::PAGE_BYTES)
            .ok_or(Fault::Budget)?
            .max(16);
        let gpu_pool = alloc(need).ok_or(Fault::Budget)?;
        // N07-R2-04: an allocator returning less than asked is a failure.
        if gpu_pool.len() < need || gpu_pool.len() / 4 > u32::MAX as usize {
            return Err(Fault::Budget);
        }
        let ledger_owner = ledger.as_ref().map(|l| l.owner());
        Ok(Self {
            alloc,
            page_cap,
            flags,
            columns,
            pool,
            deferred: Vec::new(),
            gpu_pool: Arc::new(gpu_pool),
            direct,
            ledger,
            ledger_owner,
            retiring: Vec::new(),
            dead_plans: Vec::new(),
            surrender: false,
            ring: Vec::new(),
            live: None,
            prev: None,
            live_view: None,
            next_gen: 1,
            slot_state: vec![FREE; page_cap as usize],
            orphans: VecDeque::new(),
            gens: VecDeque::new(),
            completed: 0,
            retired_upto: 0,
            staged: None,
            scratch: Scratch::default(),
            shared: None,
            reuse_bins: false,
            slim: false,
            quad: Quad::Off,
            runs: false,
            day: false,
            day_scratch: 0,
            low_memory: false,
            frozen_day: None,
            dusk_limit: None,
            work_limit: None,
            last_charge: None,
            done_ahead: std::collections::BTreeSet::new(),
            order: PageOrder::Row,
            registered: None,
            stats: Stats::default(),
        })
    }

    /// J07-R3-01 switch (see `Quad`). Takes effect for the next `begin`; a
    /// mode change must come with a new S6 grant (full rebuild).
    /// R6 switch: S3 contiguous runs of adjacent fine pages (2–4 per coarse
    /// row). Whole: full builds only (`index_strip_runs`); Direct:
    /// `index_strip_direct_runs` with S6 `reserve_run` (S3 falls back to
    /// single pages for partial plans). Takes effect at the next `begin`; a
    /// mode change must come with a new S6 grant (full rebuild).
    pub fn contiguous_pages(&mut self, on: bool) {
        self.runs = on;
    }

    /// R7 switch: S1 `DayProjection` replaces binning + gather + raster for
    /// day, upper-only tables. Effective only when flags == 2, no COL_NEAR
    /// (all_min None), `Quad::Off` and the plan is not fused; otherwise the
    /// original binning runs. `scratch_bytes` caps S1's temporary tables;
    /// exceeding it (or any build failure) falls back to binning for that
    /// build. A change must come with a new S6 grant (full rebuild).
    /// R8 switch: physical page order (S3 2×2 local order). Takes effect at
    /// the next `begin`; part of `Paths::bits` → a change needs a new grant.
    pub fn page_order(&mut self, order: PageOrder) {
        self.order = order;
    }

    /// R8: the Paths bits M2 wrote into the S6 algorithm key for the next
    /// grants. A build whose actual path differs is never staged
    /// (`Outcome::PathMismatch`). None: compare against `paths(plan)`.
    pub fn register_paths(&mut self, bits: Option<u32>) {
        self.registered = bits;
    }

    pub fn day_projection(&mut self, on: bool, scratch_bytes: usize) {
        self.day = on;
        self.day_scratch = scratch_bytes;
    }

    /// R7: the combination actually in force for builds with `plan`.
    pub fn paths(&self, plan: &Plan) -> Paths {
        Paths {
            direct: self.direct,
            rows: self.columns & layout::COL_ROWS != 0,
            runs: self.runs,
            day_projection: self.day_eligible(plan),
            quad: self.quad,
            fused: plan.fused,
            merge_gap: plan.merge_gap.is_some(),
            share: self.shared.is_some(),
            reuse_bins: self.reuse_bins,
            slim: self.slim,
            cluster: self.order == PageOrder::Cluster2x2,
        }
    }

    fn day_eligible(&self, plan: &Plan) -> bool {
        self.day
            && self.flags == 2
            && self.columns & layout::COL_NEAR == 0
            && self.quad == Quad::Off
            && !plan.fused
    }

    /// R19 (N07-R4-03): a shared-edge cover needs host evidence (material,
    /// watertightness, same generation, FLAG_LOWER) that P2 cannot attest
    /// — S2 R18 `quad_cover_for_upload` refuses every non-Off mode. So a
    /// non-Off request has NO effect: the switch stays Off (the actual path
    /// reports Off; a key registered with quad bits gets PathMismatch).
    pub fn quad_cover(&mut self, mode: Quad) {
        let _ = self.try_quad_cover(mode);
    }

    /// R19: the same with the refusal visible: non-Off → `Err(Check)`.
    pub fn try_quad_cover(&mut self, mode: Quad) -> Result<(), Fault> {
        if mode != Quad::Off {
            self.quad = Quad::Off;
            return Err(Fault::Check);
        }
        self.quad = Quad::Off;
        Ok(())
    }

    /// JC-R3-01 trial switch (P2 part): retired ring slots (not live, not
    /// prev, not staged, last use completed) release their CPU DIR copy.
    /// Live / prev / staged keep theirs for S6 `checked_binding` and forks.
    /// Off (default) keeps every copy, as in R3. GPU bytes never change.
    pub fn slim_ring(&mut self, on: bool) {
        self.slim = on;
    }

    /// R14 optional low-memory recipe switch (default off). When on, the
    /// workspace keeps no strip planes / gather lists between builds (and
    /// no binning unless `reuse_bins`). Same output, same Paths bits, no
    /// new ticket; pair with `low_memory_plan` for a lower build peak.
    pub fn low_memory(&mut self, on: bool) {
        let switching_on = on && !self.low_memory;
        self.low_memory = on;
        // R19: no double reservation across a recipe switch — the old
        // (normal) workspace capacity goes NOW, not at the next return, so
        // the new low recipe is never admitted on top of it. A shared
        // workspace lent to the other direction is left alone; it is
        // released when it comes back (`return_scratch`).
        if switching_on {
            let keep_bins = self.reuse_bins;
            match &self.shared {
                Some(s) => {
                    if let Ok(mut g) = s.lock() {
                        if !g.lent {
                            release_transient(&mut g.ws, keep_bins);
                        }
                    }
                }
                None => release_transient(&mut self.scratch, keep_bins),
            }
        }
    }

    /// R19: the workspace capacity this Solar can see right now (own, or
    /// the shared one when not lent); None while the shared one is lent.
    /// M2 checks it after a recipe switch before re-admitting.
    pub fn workspace_bytes(&self) -> Option<u64> {
        match &self.shared {
            Some(s) => match s.lock() {
                Ok(g) if !g.lent => Some(g.ws.bytes()),
                _ => None,
            },
            None => Some(self.scratch.bytes()),
        }
    }

    /// JC-R2-02 trial switch: reuse the previous strip binning when view,
    /// strip height, point stream (address, length) and S6 snapshot are all
    /// identical. Off (default) rebins on every build, as in R2.
    pub fn reuse_bins(&mut self, on: bool) {
        self.reuse_bins = on;
    }

    /// JC-R2-02 trial switch: borrow binning / plane scratch from `s`
    /// (shared with the other profile). Not calling it keeps R2 behaviour.
    pub fn share_scratch(&mut self, s: Arc<Mutex<SharedScratch>>) {
        self.scratch = Scratch::default();
        self.shared = Some(s);
    }

    /// Own scratch, or the shared one lent exclusively (R8). None: the
    /// shared workspace is already lent to the other profile (or its lock
    /// is poisoned) — the caller reports `Busy` and allocates nothing.
    fn borrow_scratch(&mut self) -> Option<Scratch> {
        match &self.shared {
            Some(s) => match s.lock() {
                Ok(mut g) if !g.lent => {
                    g.lent = true;
                    Some(std::mem::take(&mut g.ws))
                }
                _ => None,
            },
            None => Some(std::mem::take(&mut self.scratch)),
        }
    }

    /// Return scratch and end the exclusive lend (R8).
    fn return_scratch(&mut self, mut mine: Scratch) {
        self.stats.scratch_bytes = self.stats.scratch_bytes.max(mine.bytes());
        // R14 (optional, default off): between builds keep no transient
        // storage; output and Paths bits unchanged (next build regrows).
        if self.low_memory {
            release_transient(&mut mine, self.reuse_bins);
        }
        match &self.shared {
            Some(s) => {
                if let Ok(mut g) = s.lock() {
                    g.ws = mine;
                    g.lent = false;
                }
            }
            None => self.scratch = mine,
        }
    }

    /// R7: DIR ABI fixed by configuration (`columns & COL_ROWS`), never read
    /// back from a header. MAGIC_ROWS tables are rejected by plain
    /// `validate`, so every P2 check uses `validate_abi(.., abi())`.
    pub fn abi(&self) -> u32 {
        if self.columns & layout::COL_ROWS != 0 {
            layout::MAGIC_ROWS
        } else {
            layout::MAGIC
        }
    }

    fn pool_words(&self) -> usize {
        self.page_cap as usize * layout::PAGE_WORDS
    }

    /// S6 key of the activated generation, for `plan.upload(resident)`.
    pub fn resident(&self) -> Option<K> {
        self.live.and_then(|i| self.ring[i].key)
    }

    pub fn live_generation(&self) -> Option<u64> {
        self.live.map(|i| self.ring[i].gen)
    }

    pub fn free_slots(&self) -> usize {
        if self.direct {
            return self.ledger.as_ref().map_or(0, |l| l.free_count());
        }
        self.pool.as_ref().map_or(0, |p| p.free.len())
    }

    /// The private candidate for S6 verification: (DIR, ticket, pool words).
    pub fn staged(&self) -> Option<(&DirBuf, Ticket, usize)> {
        self.staged
            .as_ref()
            .map(|s| (&s.dir, s.ticket, self.pool_words()))
    }

    // ---------------------------------------------------------------- frame

    /// Frame boundary, once per frame; share the result with main, shadow,
    /// mirror and reflection passes. `serial` = the frame's last command
    /// buffer that reads the table; `as_snapshot` = AS bound in that frame.
    ///
    /// * certified: the live pair of this AS snapshot, or the pinned
    ///   previous pair while the AS has not swapped yet.
    /// * not certified: a real resident pair; bind it with flags 0.
    /// * None: no activated table → arm A / original library.
    pub fn acquire(&mut self, serial: u64, as_snapshot: u32) -> Option<Bound<'_, M, K>> {
        // R13: a surrendering pool takes no new frame use (its pins must be
        // able to drain): arm A, never a flags-0 bind of this pool.
        if self.surrender {
            return None;
        }
        // R20 (N07-R5-01 / N07-R6-01): serial 0 is M2's CPU-only first-build
        // precheck — strictly read-only: no pin, no `last_use`, no `prev`
        // change, no watermark. A real frame must use serial >= 1.
        if serial == 0 {
            return self.inspect(as_snapshot);
        }
        let live = self.live?;
        // R6: decide everything (and every fallible conversion) before any
        // state changes, so an early `None` leaves no pin, no use record and
        // no lost `prev`.
        let (i, certified, swapped) = if as_snapshot == 0 {
            (live, false, false)
        } else if self.ring[live].ticket.snapshot == as_snapshot {
            // The AS has swapped to the live snapshot: the old pair retires.
            (live, true, true)
        } else if let Some(p) = self
            .prev
            .filter(|&p| self.ring[p].ticket.snapshot == as_snapshot)
        {
            (p, true, false)
        } else {
            (live, false, false)
        };
        let dir_words = u32::try_from(self.ring[i].mem.len() / 4).ok()?;
        let pool_words = u32::try_from(self.gpu_pool.len() / 4).ok()?;
        let pool_logical_words = u32::try_from(self.pool_words()).ok()?;
        let key = self.ring[i].key?;
        let direct = self.direct;
        let abi = self.abi();
        // R7: the CPU copy must be the table the shader will see, under the
        // configured ABI, with the real bound lengths (P1 frame_fits). Pure
        // CPU check, no readback; computed before any state changes.
        let fits = {
            let r = &self.ring[i];
            let frame = [r.ticket.snapshot, r.ticket.epoch, dir_words, pool_words];
            // P1 R7: the bare frame_fits rejects MAGIC_ROWS; the ABI form
            // also requires DIR[20] == abi (configured, not read back).
            layout::frame_fits_abi(&r.cpu.words, frame, abi)
        };
        // R21 (N07-R7-04 / R9-03 / R10-04): `prev` is NOT touched here any
        // more — only after a successful certification below.
        let r = &mut self.ring[i];
        r.last_use = r.last_use.max(serial);
        // Direct: pin the S6 lease once for this frame, only if the lease S6
        // issued names the same key (R6 SlotLease.key check). An old ticket
        // that lost authorisation is still bound for in-flight safety but
        // never certified (S6: no new pin after revocation).
        let lease_ok = r.lease_ok;
        let ticket = r.ticket;
        // S6 R7: pin under the configured ABI. Serial 0 is M2's CPU-only
        // first-build precheck: never pinned or encoded, only checked.
        let certified = certified
            && fits
            && match r.lease.as_mut() {
                Some(lease) if serial == 0 => {
                    lease_ok
                        && lease.last_use() == 0
                        && lease.matches_abi(lease.key(), ticket, abi)
                }
                Some(lease) => lease_ok && lease.pin_abi(serial, abi).is_ok(),
                None => !direct,
            };
        // R21: the old pair retires only when the new live pair really
        // certified for this frame; a refused frame keeps `prev` intact.
        if swapped && certified {
            self.prev = None;
        }
        let r = &self.ring[i];
        Some(Bound {
            dir: &r.mem,
            pool: &*self.gpu_pool,
            cpu: &r.cpu,
            key,
            ticket: r.ticket,
            dir_words,
            pool_words,
            pool_logical_words,
            abi,
            certified,
        })
    }

    /// R26 (J07-R25-02): frame-time read-only preselection — the same pair
    /// choice as `acquire`, no pin, no `last_use`, no `prev`, no watermark.
    /// Unlike `inspect` (first-build precheck), a Direct lease that is
    /// already pinned by earlier frames is fine here (only `lease_ok` and
    /// `matches_abi`); the real `acquire(serial >= 1)` still pins and can
    /// still refuse. M2 binds only after the final selection (flags != 0).
    pub fn preview(&self, as_snapshot: u32) -> Option<Bound<'_, M, K>> {
        if self.surrender {
            return None;
        }
        let live = self.live?;
        let (i, certified) = if as_snapshot == 0 {
            (live, false)
        } else if self.ring[live].ticket.snapshot == as_snapshot {
            (live, true)
        } else if let Some(p) = self
            .prev
            .filter(|&p| self.ring[p].ticket.snapshot == as_snapshot)
        {
            (p, true)
        } else {
            (live, false)
        };
        let r = &self.ring[i];
        let dir_words = u32::try_from(r.mem.len() / 4).ok()?;
        let pool_words = u32::try_from(self.gpu_pool.len() / 4).ok()?;
        let pool_logical_words = u32::try_from(self.pool_words()).ok()?;
        let key = r.key?;
        let abi = self.abi();
        let frame = [r.ticket.snapshot, r.ticket.epoch, dir_words, pool_words];
        let fits = layout::frame_fits_abi(&r.cpu.words, frame, abi);
        let certified = certified
            && fits
            && match r.lease.as_ref() {
                Some(lease) => r.lease_ok && lease.matches_abi(lease.key(), r.ticket, abi),
                None => !self.direct,
            };
        Some(Bound {
            dir: &r.mem,
            pool: &*self.gpu_pool,
            cpu: &r.cpu,
            key,
            ticket: r.ticket,
            dir_words,
            pool_words,
            pool_logical_words,
            abi,
            certified,
        })
    }

    /// R20: read-only view of the pair `acquire` would bind for this AS —
    /// no pin, no use record, no `prev` change, no watermark. For M2's
    /// build-time check (and `acquire(0)`). Certified only when the CPU
    /// copy fits the configured ABI with the real bound lengths and, for
    /// Direct, the S6 lease names this slot's key / ticket / ABI and has
    /// never been pinned (`last_use() == 0` is S6's own count, unchanged).
    pub fn inspect(&self, as_snapshot: u32) -> Option<Bound<'_, M, K>> {
        if self.surrender {
            return None;
        }
        let live = self.live?;
        let (i, certified) = if as_snapshot == 0 {
            (live, false)
        } else if self.ring[live].ticket.snapshot == as_snapshot {
            (live, true)
        } else if let Some(p) = self
            .prev
            .filter(|&p| self.ring[p].ticket.snapshot == as_snapshot)
        {
            (p, true)
        } else {
            (live, false)
        };
        let r = &self.ring[i];
        let dir_words = u32::try_from(r.mem.len() / 4).ok()?;
        let pool_words = u32::try_from(self.gpu_pool.len() / 4).ok()?;
        let pool_logical_words = u32::try_from(self.pool_words()).ok()?;
        let key = r.key?;
        let abi = self.abi();
        let frame = [r.ticket.snapshot, r.ticket.epoch, dir_words, pool_words];
        let fits = layout::frame_fits_abi(&r.cpu.words, frame, abi);
        let certified = certified
            && fits
            && match r.lease.as_ref() {
                Some(lease) => {
                    r.lease_ok
                        && lease.last_use() == 0
                        && lease.matches_abi(lease.key(), r.ticket, abi)
                }
                None => !self.direct,
            };
        Some(Bound {
            dir: &r.mem,
            pool: &*self.gpu_pool,
            cpu: &r.cpu,
            key,
            ticket: r.ticket,
            dir_words,
            pool_words,
            pool_logical_words,
            abi,
            certified,
        })
    }

    /// Completed handler of command buffer `serial` (any status). Requires
    /// in-order completion on one queue, or pass the minimum watermark.
    /// Also drops a staged candidate whose grant was cancelled, returning
    /// its slots at once instead of holding them until the next build.
    pub fn complete(&mut self, serial: u64) {
        self.completed = self.completed.max(serial);
        // Anything recorded out of order now contiguous with the watermark.
        while self.done_ahead.remove(&(self.completed + 1)) {
            self.completed += 1;
        }
        let watermark = self.completed;
        self.done_ahead.retain(|&s| s > watermark);
        if self.staged.as_ref().is_some_and(|s| !s.live.live()) {
            // R12: late revoke of a waiting candidate (e.g. kept across
            // RingBusy); live untouched, Direct pages via checked discard.
            self.stats.late_revoked += 1;
            self.discard();
        }
        self.reclaim();
    }

    /// R7: one command buffer `serial` completed, in any order. The
    /// watermark (used for ring retirement and S6 `retire`, which needs a
    /// contiguous value) only advances over a gap-free run, so a later
    /// buffer finishing first never frees memory an earlier one still reads.
    /// Serials must be the full contiguous sequence of registered
    /// submissions (S6: every registered serial is completed, including
    /// abandoned frames), starting at 1.
    pub fn complete_out_of_order(&mut self, serial: u64) {
        if serial == 0 || serial <= self.completed {
            return;
        }
        if serial == self.completed + 1 {
            self.complete(serial);
        } else {
            self.done_ahead.insert(serial);
        }
    }

    /// The only path to a bindable table. Frame thread, frame boundary.
    /// `verify(dir, pool_words)` must be S6 `tracker.publish(..).is_ok()`;
    /// it is called only once the staged DIR already sits in a ring slot,
    /// so `true` always flips and `false` always discards.
    pub fn activate(
        &mut self,
        ticket: Ticket,
        verify: impl FnOnce(&DirBuf, usize) -> bool,
    ) -> Activate {
        if self.direct {
            // Direct pages are owned by the S6 ledger: only `activate_direct`
            // (ledger.publish) may approve them. Never mix the two paths.
            return Activate::Refused;
        }
        let Some(st) = self.staged.as_ref() else {
            return Activate::NotStaged;
        };
        if st.ticket != ticket {
            // Caller's ticket is not this candidate's: refuse, keep the stage.
            return Activate::Refused;
        }
        if !st.live.live() {
            // N07-R2-03: cancelled grant → no ring slot, no copy, no verify.
            self.stats.late_revoked += 1;
            self.discard();
            return Activate::Refused;
        }
        if st.base_gen != self.live_generation() {
            // Partial bookkeeping was taken against another live DIR.
            self.discard();
            return Activate::Refused;
        }
        // N07-R3-04: only a genuinely full ring is RingBusy; a grant that died
        // meanwhile, an allocation failure or inconsistent stage all discard
        // (slots returned at once) and never call verify.
        match self.stage_upload() {
            Up::Ready => {}
            Up::Busy => {
                self.stats.ring_busy += 1;
                return Activate::RingBusy;
            }
            Up::NoMemory => {
                self.discard();
                self.stats.no_memory += 1;
                return Activate::NoMemory;
            }
            Up::Dead | Up::Invalid | Up::Missing => {
                if self.staged.as_ref().is_some_and(|s| !s.live.live()) {
                    self.stats.late_revoked += 1;
                }
                self.discard();
                return Activate::Refused;
            }
        }
        let pool_words = self.pool_words();
        let Some(st) = self.staged.take() else {
            return Activate::NotStaged;
        };
        if !verify(&st.dir, pool_words) {
            self.stats.verify_refused += 1;
            self.staged = Some(st);
            self.discard();
            return Activate::Refused;
        }
        let Some(i) = st.ring else {
            self.staged = Some(st);
            self.discard();
            return Activate::Refused;
        };
        let gen = self.next_gen;
        self.next_gen += 1;
        let old = self.live;
        let old_gen = old.map(|l| self.ring[l].gen);
        if let Some(l) = old {
            if self.ring[l].ticket.snapshot != st.ticket.snapshot {
                self.prev = Some(l);
            }
        }
        // Retire what the new DIR no longer names (COW: one slot per DIR).
        if let (Some(l), Some(g0)) = (old, old_gen) {
            if st.full {
                let named: Vec<u32> = coarse_words(&self.ring[l].cpu)
                    .chunks_exact(layout::COARSE_WORDS)
                    // R7: MAGIC_ROWS keeps the row mask in the top 8 bits.
                    .map(|e| e[2] & layout::PAGE_MASK)
                    .filter(|&p| p != 0 && p <= self.page_cap)
                    .map(|p| p - 1)
                    .collect();
                self.orphan(&named, g0);
            } else {
                self.orphan(&st.retired, g0);
            }
        }
        for &s in &st.written {
            if let Some(x) = self.slot_state.get_mut(s as usize) {
                *x = HELD;
            }
        }
        let r = &mut self.ring[i];
        r.gen = gen;
        r.last_use = 0;
        r.key = Some(st.key);
        r.ticket = st.ticket;
        // R22: keep the S6 grant of this Whole generation (if the guard is a
        // Plan) as the later unpin proof; none → prev never released early.
        r.s6 = st.live.local_plan().map(|p| p.ticket().clone());
        self.gens.push_back((gen, i));
        self.live = Some(i);
        self.live_view = Some(st.view);
        self.reclaim();
        Activate::Live { gen }
    }

    fn orphan(&mut self, slots: &[u32], held_by: u64) {
        for &s in slots {
            if self.slot_state.get(s as usize) == Some(&HELD) {
                self.slot_state[s as usize] = ORPHAN;
                self.orphans.push_back((held_by, s));
            }
        }
    }

    /// Drop the staged candidate: its new pages and ring slot were never
    /// bindable. `retired` stays with the live DIR (never released here).
    pub fn discard(&mut self) {
        if let Some(st) = self.staged.take() {
            // R22 (S6 R21): a dropped Whole stage ends its production grant
            // (no-op if already revoked; never a published grant).
            if !self.direct {
                if let Some(pl) = st.live.local_plan() {
                    let _ = pl.reject_build();
                }
            }
            // R19 (N07-R4-06): with slim on, a discarded candidate that had
            // already been copied into an (unpinned) ring slot leaves no
            // CPU DIR behind — that slot is not in `gens`, so `reclaim`
            // would not drop it before the next rewrite.
            if self.slim {
                if let Some(i) = st.ring {
                    if self.live != Some(i) && self.prev != Some(i) {
                        if let Some(r) = self.ring.get_mut(i) {
                            r.cpu.words = Vec::new();
                        }
                    }
                }
            }
            for &s in &st.written {
                if self.slot_state.get(s as usize) == Some(&FREE) {
                    self.release_slot(s);
                    self.stats.released_slots += 1;
                }
            }
            if let Some(plan) = st.plan {
                self.discard_plan(plan);
            }
            self.stats.discarded += 1;
        }
    }

    /// Direct: return this plan's STAGING pages to the S6 ledger, clearing
    /// each page's code word first. Never touches HELD (in-flight) pages.
    /// Queued if a Job holds the ledger; flushed when it comes back.
    /// R11: S6 `discard_checked`; returns `true` only when nothing of the
    /// plan stays private. On a failed clear (or ledger lent out) the plan
    /// stays quarantined in `dead_plans` — once (R6) — and is retried by
    /// `flush_direct`; `begin_direct` refuses new Direct work meanwhile.
    fn discard_plan(&mut self, plan: Arc<dirty::Plan>) -> bool {
        let gpu = self.gpu_pool.clone();
        let cap = self.page_cap;
        let done = match self.ledger.as_mut() {
            Some(l) => discard_once(l, &plan, &*gpu, cap),
            None => false,
        };
        if done {
            self.dead_plans.retain(|p| !Arc::ptr_eq(p, &plan));
        } else if !self.dead_plans.iter().any(|p| Arc::ptr_eq(p, &plan)) {
            self.dead_plans.push(plan);
        }
        done
    }

    /// R11: Direct plans whose private pages are not yet all cleared
    /// (short mapping) or whose discard waits for the lent ledger. While
    /// non-zero, `begin_direct` refuses (`Rejected(Pool)`); M2 keeps the
    /// previous complete scene or builds on Whole.
    pub fn quarantined_plans(&self) -> usize {
        // R22 (N07-R11-12): a quarantined plan IS the ledger's pending
        // cleanup — count it once, not twice (abandon is `health().abandoned`).
        self.dead_plans
            .len()
            .max(usize::from(self.ledger.as_ref().is_some_and(|l| l.cleanup_pending())))
    }

    /// R12: the single read-only report entry for M2 / S6 (see `Health`).
    /// While the ledger is lent, `cleanup_pending` / `abandoned` reflect
    /// the last state P2 can see (false) and `ledger_lent` is set.
    /// R13: while the ledger is lent, `ledger_known` is false — then
    /// `cleanup_pending` / `abandoned` say nothing and `pool_idle` is false
    /// (S6 R12: never infer an idle pool from the other booleans).
    pub fn health(&self) -> Health {
        let release = self.pool_release();
        let pending = self.ledger.as_ref().is_some_and(|l| l.cleanup_pending());
        let abandoned = self.ledger.as_ref().is_some_and(|l| l.abandoned());
        let quarantined = self.quarantined_plans();
        Health {
            backend: self.backend(),
            live_generation: self.live_generation(),
            live_ticket: self.live.map(|i| self.ring[i].ticket),
            prev_pinned: self.prev.is_some(),
            staged: self.staged.is_some(),
            ledger_lent: self.direct && self.ledger.is_none(),
            quarantined_plans: quarantined,
            cleanup_pending: pending,
            abandoned,
            retiring_leases: self.retiring.len(),
            direct_blocked: self.direct && (self.surrender || quarantined > 0 || abandoned),
            ledger_known: !(self.direct && self.ledger.is_none()),
            pool_idle: self.direct
                && self.ledger.is_some()
                && !self.surrender
                && self.staged.is_none()
                && quarantined == 0
                && !pending
                && !abandoned,
            surrendering: self.surrender,
            can_rebuild: release.can_rebuild,
            can_destroy: release.can_destroy,
            pinned_until: release.need,
            completed: self.completed,
        }
    }

    /// R13: largest last submitted use of the pinned live / prev entries.
    fn pinned_until(&self) -> u64 {
        [self.live, self.prev]
            .into_iter()
            .flatten()
            .map(|i| self.ring[i].last_use)
            .max()
            .unwrap_or(0)
    }

    /// R22: the watermark a capacity release must wait for — every ring
    /// entry still held (including in-flight old rings, not only live /
    /// prev) and every lease waiting in the retiring queue.
    fn release_need(&self) -> u64 {
        let ring = self.ring.iter().map(|r| r.last_use).max().unwrap_or(0);
        let retiring = self.retiring.iter().map(|(_, last)| *last).max().unwrap_or(0);
        ring.max(retiring).max(self.pinned_until())
    }

    /// R13: read-only state of the whole-pool surrender protocol.
    /// `can_rebuild`: this Direct pool will never be written again (borrow
    /// stopped + S6 `abandoned`), so M2 may build a NEW pool / ledger /
    /// Solar with a new resource version and a whole build — this Solar
    /// must stay alive. `can_destroy`: additionally no pin, no candidate,
    /// no lease left (S6 `drained`), every ring entry's last use within the
    /// contiguous watermark; the host still waits for its own command
    /// references before freeing the buffers.
    pub fn pool_release(&self) -> PoolRelease {
        let abandoned = self.ledger.as_ref().is_some_and(|l| l.abandoned());
        let can_rebuild = self.direct && self.surrender && abandoned;
        let quiet = self.ring.iter().all(|r| r.last_use <= self.completed);
        let can_destroy = can_rebuild
            && self.live.is_none()
            && self.prev.is_none()
            && self.staged.is_none()
            && self.retiring.is_empty()
            && quiet
            && self.ledger.as_ref().is_some_and(|l| l.drained());
        PoolRelease {
            can_rebuild,
            can_destroy,
            outstanding_leases: self.ledger.as_ref().map_or(0, |l| l.outstanding_leases()),
            retiring_leases: self.retiring.len(),
            need: self.release_need(),
            completed: self.completed,
        }
    }

    /// R13 step 1 (Direct, irreversible): stop borrowing this pool. From
    /// now on `begin*` → `Rejected(Pool)`, `acquire` → None (arm A, never
    /// a flags-0 bind of an empty table), `end` never stages. The waiting
    /// candidate is dropped by its own ticket (checked discard). A running
    /// Job keeps the ledger until M2 cancels it and calls `end`. Whole: no-op.
    pub fn stop_borrowing(&mut self) {
        if !self.direct {
            return;
        }
        self.surrender = true;
        if self.staged.is_some() {
            self.discard();
        }
    }

    /// R13 step 2: with the ledger back (no writer), revoke this pool's
    /// tracker authority (`tracker.cancel()`) and make S6 abandon the pool
    /// (taking over revoked writers / uncleared private pages, which die
    /// with the allocation). Refusal changes no ring, lease or pool state.
    /// Idempotent once abandoned.
    pub fn abandon_direct_pool(&mut self, tracker: &mut dirty::Tracker) -> Result<PoolRelease, Refuse> {
        if !self.direct {
            return Err(Refuse::NotDirect);
        }
        if !self.surrender {
            return Err(Refuse::NotStopped);
        }
        if self.ledger.is_none() {
            return Err(Refuse::LedgerLent);
        }
        if self.staged.is_some() {
            self.discard();
        }
        if !self.ledger.as_ref().is_some_and(|l| l.abandoned()) {
            tracker.cancel();
            match self.ledger.as_mut().map(|l| l.abandon_pool()) {
                Some(Ok(())) => {}
                Some(Err(e)) => return Err(Refuse::Ledger(e)),
                None => return Err(Refuse::LedgerLent),
            }
        }
        // Queued plans now report Stale (nothing of theirs is clearable on
        // an abandoned pool) and leave the queue; leases keep retiring.
        self.flush_direct();
        Ok(self.pool_release())
    }

    /// R21 (N07-R5-02 / R6-04 / R10-05): serial recovery in the SAME pool
    /// after the live ticket was revoked and drained. All must hold, else
    /// `Refuse` and nothing changes: `live_ticket` is the live entry's
    /// ticket and is revoked (`!live() && !authorized()`; Direct: also the
    /// lease's own ticket); no writer (ledger / CPU pool in hand); the
    /// contiguous watermark covers live / prev last uses. Then: Whole
    /// orphans every page the live DIR names at the live generation (freed
    /// by the ordinary watermark walk); Direct leases go to the retiring
    /// queue via `reclaim` (S6 `retire_after`). Quarantined clears stay
    /// quarantined (no new Direct grant until clean). Afterwards `acquire`
    /// is None (arm A) and only a full build can follow.
    pub fn release_revoked_live(&mut self, live_ticket: &dirty::Ticket) -> Result<PoolRelease, Refuse> {
        let Some(l) = self.live else {
            // R23 (S6 R22): no live left does not mean nothing in flight —
            // keep driving the retiring queue and private cleanup on every
            // call (the ordinary watermark walk; no invented serial).
            self.reclaim();
            return Ok(self.pool_release());
        };
        if self.ring[l].ticket != live_ticket.layout_ticket() {
            return Err(Refuse::Ledger(dirty::Error::Mismatch));
        }
        // R22 (S6 R21): only the terminal REVOKED state counts — FINALIZING
        // also satisfies `!live && !authorized`.
        if !live_ticket.revoked() {
            return Err(Refuse::Ledger(dirty::Error::Stale));
        }
        if self.direct {
            if self.ledger.is_none() {
                return Err(Refuse::LedgerLent);
            }
            let same = self.ring[l].lease.as_ref().is_some_and(|x| x.ticket().same(live_ticket));
            if !same {
                return Err(Refuse::Ledger(dirty::Error::Mismatch));
            }
        } else {
            if self.pool.is_none() {
                return Err(Refuse::LedgerLent);
            }
            // The saved S6 grant of the live Whole generation, when any,
            // must be this very ticket.
            if self.ring[l].s6.as_ref().is_some_and(|t| !t.same(live_ticket)) {
                return Err(Refuse::Ledger(dirty::Error::Mismatch));
            }
        }
        // R22: a pinned prev is released only with its own proof — revoked
        // and covered (Direct: its lease; Whole: its saved S6 grant).
        if let Some(p) = self.prev.filter(|&p| p != l) {
            let r = &self.ring[p];
            let proven = match (&r.lease, &r.s6) {
                (Some(lease), _) => lease.can_unpin(r.last_use, self.completed),
                (None, Some(t)) => t.can_unpin(r.ticket, r.last_use, self.completed),
                (None, None) => false,
            };
            if !proven {
                return Err(Refuse::Ledger(dirty::Error::Stale));
            }
        }
        // R22: wait for every in-flight ring entry and retiring lease too.
        let need = self.release_need();
        if self.completed < need {
            return Err(Refuse::InFlight {
                need,
                completed: self.completed,
            });
        }
        if self.staged.is_some() {
            self.discard();
        }
        if !self.direct {
            let g = self.ring[l].gen;
            let named: Vec<u32> = coarse_words(&self.ring[l].cpu)
                .chunks_exact(layout::COARSE_WORDS)
                .map(|e| e[2] & layout::PAGE_MASK)
                .filter(|&p| p != 0 && p <= self.page_cap)
                .map(|p| p - 1)
                .collect();
            self.orphan(&named, g);
        }
        self.live = None;
        self.prev = None;
        self.live_view = None;
        self.reclaim();
        Ok(self.pool_release())
    }

    /// R13 step 3: release the live / prev pins of an abandoned pool — only
    /// when borrowing stopped, the ledger is back (no writer), S6 reports
    /// `abandoned`, and the contiguous watermark covers every pinned
    /// entry's last submitted use. Otherwise refuse and keep both pinned.
    /// On success their leases move to the retiring queue (with their last
    /// use as floor) through the ordinary `reclaim`; `acquire` stays None.
    pub fn release_pins(&mut self) -> Result<PoolRelease, Refuse> {
        if !self.direct {
            return Err(Refuse::NotDirect);
        }
        if !self.surrender {
            return Err(Refuse::NotStopped);
        }
        let Some(l) = self.ledger.as_ref() else {
            return Err(Refuse::LedgerLent);
        };
        if !l.abandoned() {
            return Err(Refuse::Ledger(dirty::Error::Stale));
        }
        let need = self.release_need(); // R22: all in-flight entries
        if self.completed < need {
            return Err(Refuse::InFlight {
                need,
                completed: self.completed,
            });
        }
        if self.staged.is_some() {
            self.discard();
        }
        self.live = None;
        self.prev = None;
        self.live_view = None;
        self.reclaim();
        Ok(self.pool_release())
    }

    /// Direct: flush queued discards and retire leases whose generations
    /// retired (S6 decides when shared pages actually return to FREE).
    fn flush_direct(&mut self) {
        let done = self.completed;
        let gpu = self.gpu_pool.clone();
        let cap = self.page_cap;
        let Some(l) = self.ledger.as_mut() else {
            return;
        };
        // R11: retry each quarantined plan; keep it while a clear fails.
        // S6 resumes from the first uncleared page (its ticket is already
        // revoked, so the second revoke is a no-op, not a refusal).
        self.dead_plans.retain(|plan| !discard_once(l, plan, &*gpu, cap));
        // S6 R11: a cleanup whose plan P2 no longer holds (e.g. S6's own
        // discard inside a failed publish) is retried owner-side; idempotent
        // Ok when nothing is pending. A false clear leaves it pending.
        if l.cleanup_pending() {
            let _ = l.retry_cleanup(|s| clear_page(&*gpu, cap, s));
        }
        // R23 (S6 R22): a page the physical mapping can NEVER reach (its
        // slot lies beyond the bytes actually mapped) is permanently bad —
        // quarantine it under its own revoked ticket (never back to FREE),
        // then finish the cleanup. A merely short / temporarily missing
        // mapping is NOT guessed permanent: it stays for the next retry.
        let mapped = (gpu.len() / layout::PAGE_BYTES).min(cap as usize);
        if let Some((t, slot)) = l.blocked_private() {
            if slot as usize >= mapped {
                let t = t.clone();
                if l.quarantine_private(&t, slot).is_ok() {
                    let _ = l.retry_cleanup(|s| clear_page(&*gpu, cap, s));
                }
            }
        }
        // Refused (ticket still authorised, watermark short) → keep, retry.
        // R13 (S6 R12): `retire_after` with the ring's last submitted use;
        // `done` is P2's contiguous watermark, never an out-of-order max.
        self.retiring
            .retain_mut(|(lease, last)| l.retire_after(lease, *last, done).is_err());
        // R6: free / held counts come from S6, never from a P2 copy.
        self.stats.direct_ledger_free = l.free_count() as u64;
    }

    /// Copy staged pages + DIR into a retired ring slot (unbound). Pages go
    /// to FREE slots only, so no in-flight frame reads any written byte.
    fn stage_upload(&mut self) -> Up {
        let Some(mut st) = self.staged.take() else {
            return Up::Missing;
        };
        // N07-R2-03 / N07-R3-04: the live check sits right before the slot is
        // taken; a cancelled grant never takes a ring slot or copies.
        let up = if st.ring.is_some() {
            Up::Ready
        } else if !st.live.live() {
            Up::Dead
        } else {
            match self.upload_stage(&st) {
                Ok(i) => {
                    st.ring = Some(i);
                    Up::Ready
                }
                Err(e) => e,
            }
        };
        self.staged = Some(st);
        up
    }

    fn upload_stage(&mut self, st: &Stage<K>) -> Result<usize, Up> {
        if st
            .written
            .iter()
            .any(|&s| self.slot_state.get(s as usize) != Some(&FREE))
        {
            return Err(Up::Invalid);
        }
        let bytes = st.dir.bytes();
        let i = self.take_ring(bytes.len())?;
        let mut moved = 0u64;
        // Whole backend only: copy dirty pages from the CPU mirror. Direct
        // pages are already in the GPU POOL (`written` is empty there).
        if !st.written.is_empty() {
            // POOL checked out only while a Job runs (no stage then).
            let src = self.pool.as_ref().ok_or(Up::Busy)?.bytes();
            let (gpu, gpu_len) = (self.gpu_pool.ptr(), self.gpu_pool.len());
            for &s in &st.written {
                let r = PoolBuf::page_bytes(s);
                if r.end > src.len() || r.end > gpu_len {
                    return Err(Up::Invalid);
                }
                // SAFETY: range checked; slot FREE, named by no bindable DIR.
                unsafe {
                    std::ptr::copy_nonoverlapping(
                        src.as_ptr().add(r.start),
                        gpu.add(r.start),
                        r.len(),
                    )
                };
                moved += r.len() as u64;
            }
        }
        let ring = &mut self.ring[i];
        let cap = ring.mem.len();
        if cap < bytes.len() {
            return Err(Up::NoMemory);
        }
        // SAFETY: slot retired (not pinned, last use completed); cap checked.
        // The aligned tail past the DIR is zeroed so no stale words remain.
        unsafe {
            std::ptr::copy_nonoverlapping(bytes.as_ptr(), ring.mem.ptr(), bytes.len());
            std::ptr::write_bytes(ring.mem.ptr().add(bytes.len()), 0, cap - bytes.len());
        }
        copy_words(&mut ring.cpu, &st.dir);
        ring.key = None;
        self.stats.uploaded_pages += st.written.len() as u64;
        self.stats.uploaded_bytes += moved + bytes.len() as u64;
        self.stats.dir_bytes += bytes.len() as u64;
        Ok(i)
    }

    // ------------------------------------------------------------ lifetime

    fn pinned(&self, i: usize) -> bool {
        self.live == Some(i)
            || self.prev == Some(i)
            || self.staged.as_ref().is_some_and(|s| s.ring == Some(i))
    }

    fn ring_free(&self, i: usize) -> bool {
        !self.pinned(i) && self.ring[i].gen <= self.retired_upto
    }

    fn release_slot(&mut self, s: u32) {
        if let Some(x) = self.slot_state.get_mut(s as usize) {
            *x = FREE;
        }
        match &mut self.pool {
            Some(p) => p.release(s),
            None => self.deferred.push(s),
        }
    }

    fn flush_deferred(&mut self) {
        if let Some(p) = &mut self.pool {
            for s in self.deferred.drain(..) {
                p.release(s);
            }
        }
        if self.direct {
            self.flush_direct();
        }
    }

    fn reclaim(&mut self) {
        while let Some(&(g, i)) = self.gens.front() {
            if self.ring[i].gen == g && (self.pinned(i) || self.ring[i].last_use > self.completed) {
                break;
            }
            self.gens.pop_front();
            self.retired_upto = g;
            // JC-R3-01 slim ring (switch): a retired, unpinned slot never
            // binds again before being rewritten, so its CPU DIR is dropped.
            if self.slim && self.ring[i].gen == g && !self.pinned(i) {
                self.ring[i].cpu.words = Vec::new();
            }
            // Direct: the generation's last GPU use completed; hand its lease
            // to the S6 ledger (pages free once no newer lease shares them).
            if self.ring[i].gen == g && !self.pinned(i) {
                if let Some(lease) = self.ring[i].lease.take() {
                    let last = self.ring[i].last_use;
                    self.retiring.push((lease, last));
                }
            }
        }
        while let Some(&(g, s)) = self.orphans.front() {
            if g > self.retired_upto {
                break;
            }
            self.orphans.pop_front();
            self.release_slot(s);
            self.stats.released_slots += 1;
        }
        if self.direct {
            self.flush_direct();
        }
    }

    /// Err(Busy): every slot pinned or in flight and the ring is at RING_MAX.
    /// Err(NoMemory): a new buffer was needed and the allocator failed or
    /// returned less than asked (N07-R2-04 / N07-R3-04).
    fn take_ring(&mut self, bytes: usize) -> Result<usize, Up> {
        self.reclaim();
        let free = (0..self.ring.len()).find(|&i| self.ring_free(i));
        // N07-R2-04: aligned allocators may round up; reuse within 2x, and
        // treat any buffer shorter than asked as an allocation failure.
        let fits = |len: usize| len >= bytes && len <= bytes.saturating_mul(2);
        match free {
            Some(i) if fits(self.ring[i].mem.len()) => Ok(i),
            Some(i) => {
                // Retired, so no GPU user: safe to replace (grid changed).
                let mem = (self.alloc)(bytes).ok_or(Up::NoMemory)?;
                if mem.len() < bytes {
                    return Err(Up::NoMemory);
                }
                self.ring[i].mem = mem;
                Ok(i)
            }
            None if self.ring.len() < RING_MAX => {
                let mem = (self.alloc)(bytes).ok_or(Up::NoMemory)?;
                if mem.len() < bytes {
                    return Err(Up::NoMemory);
                }
                self.ring.push(Ring {
                    mem,
                    cpu: DirBuf { words: Vec::new() },
                    key: None,
                    ticket: Ticket {
                        snapshot: 0,
                        epoch: 0,
                    },
                    gen: 0,
                    last_use: 0,
                    lease: None,
                    lease_ok: false,
                    s6: None,
                });
                Ok(self.ring.len() - 1)
            }
            // Ring at RING_MAX and every slot pinned or still in flight.
            None => Err(Up::Busy),
        }
    }

    /// Release the last free ring slot(s) and spare scratch. Never touches
    /// pinned, staged or in-flight memory; no reindexing.
    pub fn trim(&mut self, keep: usize) {
        self.reclaim();
        while self.ring.len() > keep.max(1) {
            let i = self.ring.len() - 1;
            if !self.ring_free(i) || self.gens.iter().any(|g| g.1 == i) {
                break;
            }
            self.ring.pop();
        }
        let shrink = |s: &mut Scratch| {
            s.planes.truncate(1);
            s.gather.truncate(1);
        };
        match &self.shared {
            Some(s) => {
                if let Ok(mut g) = s.lock() {
                    if !g.lent {
                        shrink(&mut g.ws);
                    }
                }
            }
            None => shrink(&mut self.scratch),
        }
    }

    /// R8: worst-case bytes for this profile with two generations resident
    /// (old pages held by in-flight frames + new pages) and one build.
    /// GPU: RING_MAX DIR ring slots + the real POOL (pages of both
    /// generations share it; their sum is capped by page_cap — beyond that
    /// S6 / S3 drop pages, never overwrite in-flight ones).
    /// CPU: RING_MAX CPU DIR copies (3 with slim) + staged DIR + [Whole:
    /// CPU POOL mirror]. Transient: strip planes, max(binning, S1
    /// DayProjection cap), S3 claimed bitmap. Saturating arithmetic.
    pub fn peak_two_generations(&self, plan: &Plan, input: &PeakInput) -> Peak {
        let [w, h] = input.grid;
        let (w, h) = (w as u64, h as u64);
        let dir_bytes = 128u64
            .saturating_add((w / 8).saturating_mul(h / 8).saturating_mul(16))
            .saturating_add((input.columns_words as u64).saturating_mul(4));
        let cap = self.page_cap as u64;
        let pool = cap.saturating_mul(layout::PAGE_BYTES as u64).max(16);
        let ring = RING_MAX as u64;
        let cpu_dirs = if self.slim { 3 } else { ring };
        let gpu = ring.saturating_mul(dir_bytes).saturating_add(pool);
        let cpu = cpu_dirs
            .saturating_mul(dir_bytes)
            .saturating_add(dir_bytes)
            .saturating_add(if self.direct { 0 } else { pool });
        let threads = plan.threads.clamp(1, 64) as u64;
        let window = (plan.window as u64).max(threads);
        let rows = plan.strip_rows as u64;
        let mut planes = (threads + window).saturating_mul(w).saturating_mul(rows).saturating_mul(8);
        if self.columns & layout::COL_NEAR != 0 {
            planes = planes.saturating_add(
                (threads + window).saturating_mul(w / 8).saturating_mul(rows / 8).saturating_mul(4),
            );
        }
        let tris = input.triangles as u64;
        let binning = tris
            .saturating_mul(4)
            .saturating_add(tris.saturating_mul(4).saturating_mul(input.bands_per_tri.max(1) as u64));
        let projection = if self.day_eligible(plan) { self.day_scratch as u64 } else { 0 };
        let claimed = cap.div_ceil(64).saturating_mul(8);
        // R9 (S2 R9): each worker thread's private dusk page scratch (not
        // shareable, not offset by gather / planes / bins), and the worst
        // case gather (every triangle in one strip: 3 vertices × 12 B).
        let dusk = if lower::PAGE_DUSK && !plan.fused {
            threads.saturating_mul(lower::DUSK_PAGE_BUDGET as u64)
        } else {
            0
        };
        let gather = threads.saturating_mul(tris).saturating_mul(36);
        // R12: a partial build's S6 Local id list (4 B per authorised coarse
        // cell) and the exact slice list (16 B per Rect, ≤ one per cell).
        // Upper bound over the whole grid; zero-cost for full builds in
        // practice but kept in the bound (one formula for both paths).
        let local = (w / 8).saturating_mul(h / 8).saturating_mul(4 + 16);
        let transient = planes
            .saturating_add(binning.max(projection))
            .saturating_add(claimed)
            .saturating_add(dusk)
            .saturating_add(gather)
            .saturating_add(local);
        Peak {
            gpu,
            cpu,
            transient,
            total: gpu.saturating_add(cpu).saturating_add(transient),
        }
    }

    /// R14: checked peak by actual allocation owner (one direction). Same
    /// terms as `peak_two_generations` (kept unchanged for R13 callers) but
    /// every product / sum is checked (overflow → `Fault::Size`, never a
    /// clamp), peers' real items replace P2's bounds when given, the
    /// binning and the projection are exclusive (R14 frees one before the
    /// other), and partial builds count the S6 id list + exact slices of
    /// the authorised cells only.
    pub fn peak_items(&self, plan: &Plan, spec: &PeakSpec) -> Result<PeakItems, Fault> {
        // R15: resolve day eligibility and the projection reservation here,
        // then the shared Solar-free formula (`peak_items_for`).
        let mut s = *spec;
        s.projection_bytes = if self.day_eligible(plan) {
            Some(spec.projection_bytes.unwrap_or(self.day_scratch as u64))
        } else {
            None
        };
        peak_items_for(&self.shape(), plan, &s)
    }

    /// R15 (M2): this Solar's shape for the Solar-free entries.
    pub fn shape(&self) -> Shape {
        Shape {
            page_cap: self.page_cap,
            flags: self.flags,
            columns: self.columns,
            direct: self.direct,
            slim: self.slim,
        }
    }

    /// R20: the hard condition under which a build of this configuration
    /// makes NO gather copy (both directions take the S3 Indexed path).
    /// M2 may drop the gather reservation (`SplitOpts.dusk_indexed`) only
    /// for a locked real recipe for which this is true; after any downgrade
    /// or recipe change: `low_memory(true)` (frees the old workspace),
    /// confirm with `workspace_bytes()`, then re-admit.
    pub fn gather_free(&self, plan: &Plan, spec: &PeakSpec) -> bool {
        self.indexed_certain(plan, spec)
    }

    /// R22: the exact per-direction condition `Job::run` uses to take the
    /// S3 Indexed path (no gather copy). Day: flags 3, full build, non-
    /// fused, Quad::Off, no projection (none can start, so none can fall
    /// back). Dusk: PAGE_DUSK + STRIP_REUSE, non-fused, Quad::Off, no
    /// projection. The run-time BinTag / Indexed::borrow gate can still
    /// refuse a job — then the job is rejected, never re-gathered.
    pub fn gather_free_for(&self, plan: &Plan, spec: &PeakSpec, day: bool) -> bool {
        // R23: the same pre-plan `Job::run` uses (`indexed_route`).
        indexed_route(
            day,
            self.flags,
            spec.authorised_cells.is_none(),
            plan.fused,
            self.quad == Quad::Off,
            self.day_eligible(plan),
        )
    }

    /// R18: both directions of this configuration certainly take the S3
    /// R17 `Indexed` path in `Job::run` (day: full build, flags 3, no
    /// projection; dusk: PAGE_DUSK + STRIP_REUSE; both: non-fused,
    /// Quad::Off). Only then is no gather copy ever made. Conservative:
    /// any doubt (partial, flags 2, projection on) keeps the reservation.
    fn indexed_certain(&self, plan: &Plan, spec: &PeakSpec) -> bool {
        // R23: both directions by the same pre-plan as `Job::run`.
        self.gather_free_for(plan, spec, true) && self.gather_free_for(plan, spec, false)
    }

    /// R14: revocable budget admission for M2 (call again on any change;
    /// nothing is reserved). Order: normal plan → low-memory plan → Whole
    /// (only if this Direct pool is blocked) → original query (A).
    pub fn admit(&self, plan: &Plan, spec: &PeakSpec, budget: u64) -> Result<Admit, Fault> {
        let normal = self.peak_items(plan, spec)?.total;
        if normal <= budget {
            return Ok(Admit::Normal { total: normal });
        }
        let low = low_memory_plan(plan);
        let lean = self.peak_items(&low, spec)?.total;
        if lean <= budget {
            return Ok(Admit::LowMemory { plan: low, total: lean });
        }
        if self.direct && self.health().direct_blocked {
            // A Whole profile of the same size: mirror added, no ledger.
            let p = self.peak_items(&low, spec)?;
            let whole = ck_add(ck_sub(p.total, p.ledger)?, p.pool_gpu)?;
            if whole <= budget {
                return Ok(Admit::Whole { total: whole });
            }
        }
        Ok(Admit::Original {
            need: lean,
            budget,
        })
    }

    /// R15: fill `PeakSpec` from the owners' checked items (R14 frozen peer
    /// code; no allocation). Any refusal propagates — never a silent
    /// fallback to P2's own bound. Projection: the configured cap before
    /// the first allocation (S1); the actual figure arrives in `last_charge`.
    pub fn peer_spec(
        &self,
        plan: &Plan,
        base: PeakInput,
        authorised_cells: Option<u64>,
        explicit_empty: bool,
    ) -> Result<PeakSpec, Fault> {
        // S1 R15: no-allocation bound of this build's own projection heap
        // (rows, segments, coarse / two-level dirs, narrow conversion, ...).
        let projection_bytes = if self.day_eligible(plan) {
            Some(upper::projection_bound(
                base.grid,
                base.triangles,
                authorised_cells,
                self.day_scratch,
            )?)
        } else {
            None
        };
        let dusk_bytes_per_thread = if lower::PAGE_DUSK && !plan.fused {
            // R26 (S2 R26): the tiered unit price — indexed only when this
            // recipe, met at dusk, certainly takes the Indexed path (the same
            // pre-plan as run); it never licenses dropping the gather term.
            let dusk_indexed = indexed_route(
                false,
                self.flags,
                authorised_cells.is_none(),
                plan.fused,
                self.quad == Quad::Off,
                self.day_eligible(plan),
            );
            Some(lower::dusk_tier_bytes_per_thread(
                base.grid,
                plan.strip_rows,
                base.triangles,
                dusk_indexed,
            )?)
        } else {
            None
        };
        let batched = self.runs || self.order == PageOrder::Cluster2x2;
        // S3: staging + Whole page list; the claimed bitmap is P2's item.
        let s3_staging_bytes =
            index::s3_staging_bytes(self.page_cap, self.direct, batched, explicit_empty)?;
        // S6: ring leases + one publishing candidate + leases already moved
        // to the retiring queue (each lease counted once).
        // S6 R15 `direct_bound`: checked lease sum (ledger + inline leases).
        let ledger_bytes = if self.direct {
            dirty::direct_charge(self.page_cap, RING_CAPACITY, self.retiring.len())
                .ok_or(Fault::Size)?
                .total_bytes
        } else {
            0
        };
        Ok(PeakSpec {
            base,
            authorised_cells,
            projection_bytes,
            dusk_bytes_per_thread,
            s3_staging_bytes,
            ledger_bytes,
        })
    }

    /// R15: one direction by lifetime class. DIR bytes come from P1
    /// (`dir_bytes` + `column_bytes`, grid checked first); every GPU buffer
    /// is rounded to `oh.gpu_align`, every allocation carries
    /// `oh.per_alloc_meta`. With `low_memory` the workspace is not retained
    /// between builds and moves into `build`.
    pub fn peak_split(&self, plan: &Plan, spec: &PeakSpec, oh: &Overheads) -> Result<PeakSplit, Fault> {
        let mut s = *spec;
        s.projection_bytes = if self.day_eligible(plan) {
            Some(spec.projection_bytes.unwrap_or(self.day_scratch as u64))
        } else {
            None
        };
        let batched = self.runs || self.order == PageOrder::Cluster2x2;
        // R18: drop the gather reservation only when BOTH directions of
        // this configuration certainly take the S3 Indexed path (verified
        // against S3 R17 `Indexed` code); otherwise keep it.
        let opts = SplitOpts {
            low_memory: self.low_memory,
            batched,
            dusk_indexed: self.indexed_certain(plan, &s),
        };
        candidate_split(&self.shape(), plan, &s, oh, &opts)
    }

    /// R16: what this Solar already holds, by owner class, for the pair
    /// admission (`admit_pair_pools`). No allocation. Real lengths /
    /// capacities where P2 can see them; where it cannot — ledger lent to a
    /// Job, `heap_bytes` without information, shared workspace lent to the
    /// other direction — an upper bound is charged and `conservative` set.
    /// Ring buffers are checked against P1 `budget_bound` (a buffer shorter
    /// than the logical DIR / POOL is refused, never charged smaller).
    pub fn pool_charge(&self, plan: &Plan, spec: &PeakSpec, oh: &Overheads) -> Result<PoolCharge, Fault> {
        // P1 R16: P2's own rounding (align <= 1 rounds nothing).
        let b = layout::budget_items_aligned(
            &layout::BudgetAsk {
                grid: spec.base.grid,
                flags: self.flags,
                columns: self.columns,
                abi: self.abi(),
                page_cap: self.page_cap,
                align: 4,
                mirrored: !self.direct,
            },
            oh.gpu_align,
        )?;
        let mut conservative = false;
        let (mut current, mut old, mut staged) = (0u64, 0u64, 0u64);
        let staged_ring = self.staged.as_ref().and_then(|s| s.ring);
        // The POOL (grid-independent) against P1: shorter than the logical
        // pool / placeholder or not word-sized → refuse. Ring buffers are
        // charged by real length (an older, smaller grid's DIR is legal).
        layout::budget_bound(&b, b.dir_bound_bytes, self.gpu_pool.len() as u64)?;
        let mut allocs = 1u64; // the GPU POOL
        for (i, r) in self.ring.iter().enumerate() {
            // Direct leases are charged once, inside the S6 pool charge
            // below (S6 R16: `heap_bytes` already holds ring + retiring
            // bitmaps) — never per lease here as well.
            let n = ck_add(r.mem.len() as u64, ck_mul(r.cpu.words.capacity() as u64, 4)?)?;
            allocs = ck_add(allocs, 2)?;
            if self.live == Some(i) || self.prev == Some(i) {
                current = ck_add(current, n)?;
            } else if staged_ring == Some(i) {
                staged = ck_add(staged, n)?;
            } else {
                old = ck_add(old, n)?;
            }
        }
        current = ck_add(current, self.gpu_pool.len() as u64)?;
        if !self.direct {
            // Whole mirror + free list: real capacity when in hand, else
            // (lent to a Job) P1's logical figure, flagged.
            let logical = ck_add(b.mirror_bytes, b.mirror_free_bytes)?;
            let n = match &self.pool {
                Some(p) => ck_mul((p.words.capacity() + p.free.capacity()) as u64, 4)?.max(logical),
                None => {
                    conservative = true;
                    logical
                }
            };
            current = ck_add(current, n)?;
            allocs = ck_add(allocs, 2)?;
        } else {
            // S6 R16 `retained_direct`: the ledger in hand, or — lent to a
            // Job — this pool's own owner credential (conservative bound).
            // Neither (or a wrong pool / lost ledger): refuse, never zero.
            if self.ledger.is_none() {
                conservative = true;
            }
            let c = dirty::retained_direct(
                self.ledger.as_ref(),
                self.ledger_owner.as_ref(),
                self.page_cap,
                RING_CAPACITY,
                self.retiring.len(),
            )
            .ok_or(Fault::Size)?;
            current = ck_add(current, c.total_bytes)?;
            allocs = ck_add(allocs, c.allocations)?;
        }
        if let Some(s) = &self.staged {
            staged = ck_add(staged, ck_mul(s.dir.words.capacity() as u64, 4)?)?;
            staged = ck_add(staged, index::stage_list_bytes(&s.written, &s.retired)?)?;
            staged = ck_add(staged, ck_mul(s.claims.capacity() as u64, 8)?)?; // R24 map
            allocs = ck_add(allocs, 3)?;
        }
        current = ck_add(current, ck_mul(allocs, oh.per_alloc_meta)?)?;
        if self.surrender {
            // A surrendering pool is held in full until `can_destroy`.
            old = ck_add(old, current)?;
            current = 0;
        }
        let (workspace, shared_workspace) = match &self.shared {
            None => (self.scratch.bytes(), 0),
            Some(s) => {
                let known = match s.lock() {
                    Ok(g) if !g.lent => Some(g.ws.bytes()),
                    _ => None,
                };
                match known {
                    Some(n) => (0, n),
                    None => {
                        // Lent to the other direction (or poisoned): its
                        // contents are out of sight — charge this plan's
                        // candidate workspace + exclusive class as bound.
                        conservative = true;
                        let c = self.peak_split(plan, spec, oh)?;
                        (0, ck_add(c.workspace, c.exclusive)?)
                    }
                }
            }
        };
        Ok(PoolCharge {
            current,
            old,
            staged,
            workspace,
            shared_workspace,
            conservative,
            ledger_from_owner: self.direct && self.ledger.is_none(),
        })
    }

    /// R15: bytes this Solar really holds now (ring buffers by length, CPU
    /// copies and workspace by capacity, Whole mirror, staged DIR) — for an
    /// old pool still pinned or surrendering. Checked; no allocation.
    pub fn retained_bytes(&self) -> Result<u64, Fault> {
        let mut total = 0u64;
        for r in &self.ring {
            total = ck_add(total, r.mem.len() as u64)?;
            total = ck_add(total, ck_mul(r.cpu.words.capacity() as u64, 4)?)?;
        }
        if let Some(s) = &self.staged {
            total = ck_add(total, ck_mul(s.dir.words.capacity() as u64, 4)?)?;
            // S3 R15: the stage's written / retired lists (real capacity).
            total = ck_add(total, index::stage_list_bytes(&s.written, &s.retired)?)?;
            total = ck_add(total, ck_mul(s.claims.capacity() as u64, 8)?)?; // R24 map
        }
        // R16 (S6 R16): a Direct pool's ledger — in hand, or lent (owner
        // credential bound); never skipped as zero, refused if unknowable.
        if self.direct {
            let c = dirty::retained_direct(
                self.ledger.as_ref(),
                self.ledger_owner.as_ref(),
                self.page_cap,
                RING_CAPACITY,
                self.retiring.len(),
            )
            .ok_or(Fault::Size)?;
            total = ck_add(total, c.total_bytes)?;
        }
        if !self.direct {
            total = ck_add(total, ck_mul(self.page_cap as u64, layout::PAGE_BYTES as u64)?)?;
        }
        total = ck_add(total, self.gpu_pool.len() as u64)?;
        ck_add(total, self.scratch.bytes())
    }

    /// R26 (N07-R25-03): M2 arms the admission-time S1 `freeze_day(...)`
    /// result for the NEXT build; `begin` moves it into the job and `end`
    /// judges the day receipt with `FrozenDay::finish`. Replacing an armed
    /// plan drops the old one (it was never used).
    pub fn arm_frozen_day(&mut self, frozen: upper::FrozenDay) {
        self.frozen_day = Some(frozen);
    }

    /// R27 (N07-R26-02): M2 arms, for the NEXT build of THIS S6 ticket, the
    /// dusk direction's approved limits — dusk worker peak and CSR bytes.
    /// Consumed (and ticket-checked) at `begin`; dropped on any refusal.
    pub fn arm_dusk_limit(&mut self, ticket: &dirty::Ticket, dusk: u64, csr: u64) {
        self.dusk_limit = Some((ticket.clone(), dusk, csr));
    }

    /// R28 (N07-R27-03): M2 arms, for the NEXT build of THIS S6 ticket, the
    /// approved planes / gather split; workers gate every growth against it
    /// before allocating. Consumed and ticket-checked at `begin`.
    pub fn arm_work_limits(&mut self, ticket: &dirty::Ticket, planes: u64, gather: u64) {
        self.work_limit = Some((ticket.clone(), planes, gather));
    }

    /// R29 (J07-R28-01): arm ALL limits of this ticket in one call, under
    /// the same Solar lock, right after issuance. Same slots as the single
    /// arms; `begin` refuses a budgeted ticket missing any of its direction's
    /// limits (day: frozen plan, dusk: dusk limits; both: workspace).
    pub fn arm_budget(&mut self, ticket: &dirty::Ticket, arm: BudgetArm) {
        self.frozen_day = arm.frozen_day;
        self.dusk_limit = arm.dusk.map(|(d, c)| (ticket.clone(), d, c));
        self.work_limit = Some((ticket.clone(), arm.planes, arm.gather));
    }

    /// R15: accounting of the last finished build (None before the first).
    pub fn last_charge(&self) -> Option<BuildCharge> {
        self.last_charge
    }

    /// R6: CPU / GPU capacities right now (no GPU readback).
    pub fn capacity(&self) -> Capacity {
        Capacity {
            backend: self.backend(),
            page_cap: self.page_cap,
            gpu_pool_bytes: self.gpu_pool.len(),
            cpu_pool_bytes: if self.direct {
                0
            } else {
                self.page_cap as usize * layout::PAGE_BYTES
            },
            ring_gpu_bytes: self.ring.iter().map(|r| r.mem.len()).sum(),
            ring_cpu_bytes: self.ring.iter().map(|r| r.cpu.words.capacity() * 4).sum(),
            staged_cpu_bytes: self
                .staged
                .as_ref()
                .map_or(0, |s| s.dir.words.capacity() * 4),
            scratch_bytes: self.scratch.bytes() as usize,
            ledger_free: if self.direct {
                self.ledger.as_ref().map(|l| l.free_count())
            } else {
                None
            },
        }
    }

    /// Own resident bytes; a shared scratch is accounted once by its owner.
    pub fn resident_bytes(&self) -> u64 {
        let ring: usize = self
            .ring
            .iter()
            .map(|r| r.mem.len() + r.cpu.words.capacity() * 4)
            .sum();
        let st = self
            .staged
            .as_ref()
            .map_or(0, |s| s.dir.words.capacity() * 4);
        // Whole keeps a CPU POOL mirror of the same size; Direct has none
        // (its S6 ledger is ~16 B per slot, not counted here).
        let mirror = if self.direct {
            0
        } else {
            self.page_cap as usize * layout::PAGE_BYTES
        };
        (ring + self.gpu_pool.len() + mirror + st) as u64 + self.scratch.bytes()
    }

    /// CPU-only bookkeeping audit (no GPU readback): every page named by a
    /// bindable or staged DIR is not FREE (staged: or written by it) and not
    /// on the POOL free list.
    pub fn audit(&self) -> Result<(), &'static str> {
        if self.direct {
            // Slot ownership lives in the S6 ledger (which validates named
            // pages, owners, codes and refs at publish); P2 checks only that
            // every bindable generation still carries its lease.
            for i in [self.live, self.prev].into_iter().flatten() {
                if self.ring[i].lease.is_none() {
                    return Err("direct generation without its S6 lease");
                }
            }
            return Ok(());
        }
        let free = |s: u32| self.pool.as_ref().is_some_and(|p| p.free.contains(&s));
        let check = |d: &DirBuf, allow: &[u32]| -> Result<(), &'static str> {
            for e in coarse_words(d).chunks_exact(layout::COARSE_WORDS) {
                // R7: strip the MAGIC_ROWS row mask (top 8 bits) first.
                let page = e[2] & layout::PAGE_MASK;
                if page == 0 {
                    continue;
                }
                if e[3] & 3 == 0 {
                    return Err("UNKNOWN entry still names a page");
                }
                let s = page - 1;
                if s >= self.page_cap || free(s) {
                    return Err("DIR names a free slot");
                }
                if self.slot_state[s as usize] == FREE && !allow.contains(&s) {
                    return Err("DIR names an unaccounted slot");
                }
            }
            Ok(())
        };
        for i in [self.live, self.prev].into_iter().flatten() {
            check(&self.ring[i].cpu, &[])?;
        }
        if let Some(st) = &self.staged {
            check(&st.dir, &st.written)?;
        }
        Ok(())
    }

    // --------------------------------------------------------------- build

    /// Single owner: begin + run + end (startup, tests).
    pub fn build(
        &mut self,
        view: &View,
        tris: &[V],
        grant: &Grant<K>,
        plan: &Plan,
        policy: &Policy,
    ) -> Outcome {
        let mut job = match self.begin(view, tris, grant, plan) {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, &*grant.live);
        self.end(job, r, &*grant.live)
    }

    /// Shared owner: the frame thread keeps calling acquire/complete/activate
    /// on the same Mutex; the lock is held only in `begin` and `end`.
    pub fn build_shared(
        cell: &Mutex<Self>,
        view: &View,
        tris: &[V],
        grant: &Grant<K>,
        plan: &Plan,
        policy: &Policy,
    ) -> Outcome {
        let begun = match cell.lock() {
            Ok(mut s) => s.begin(view, tris, grant, plan),
            Err(_) => return Outcome::Rejected(Fault::Budget),
        };
        let mut job = match begun {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, &*grant.live);
        match cell.lock() {
            Ok(mut s) => s.end(job, r, &*grant.live),
            // Poisoned owner: the job (and its POOL mirror) is dropped; the
            // table owner is unusable anyway and the caller falls back to A.
            Err(_) => Outcome::Rejected(Fault::Budget),
        }
    }

    /// Short critical section: validate the grant, fork/new the private DIR,
    /// plan and clear strips (recording `retired`), bin, check out POOL.
    pub fn begin(
        &mut self,
        view: &View,
        tris: &[V],
        grant: &Grant<K>,
        plan: &Plan,
    ) -> Result<Job<K>, Outcome> {
        // R10: Whole partial builds get the S6 plan from the grant's guard
        // (M2 passes `Arc<dirty::Plan>` as `live`); None → partial rejected.
        let local_plan = grant.live.local_plan();
        self.begin_inner(view, tris, grant, plan, local_plan)
    }

    fn begin_inner(
        &mut self,
        view: &View,
        tris: &[V],
        grant: &Grant<K>,
        plan: &Plan,
        local_plan: Option<&dirty::Plan>,
    ) -> Result<Job<K>, Outcome> {
        // R27 (N07-R26-02): consume the armed admission plans FIRST — any
        // early return below (Busy included) drops them, so a plan can never
        // be left for the next ticket — and accept them only for THIS
        // ticket's own S6 plan.
        let armed_day = self.frozen_day.take();
        let armed_dusk = self.dusk_limit.take();
        let armed_work = self.work_limit.take();
        if armed_day.is_some() || armed_dusk.is_some() || armed_work.is_some() {
            let Some(pl) = local_plan else {
                return Err(Outcome::Rejected(Fault::Snapshot));
            };
            // R29 (N07-R28-02): the frozen day plan must be the ADMITTED one
            // for this very job (ticket, schedule, flags), not just the ticket.
            if armed_day.as_ref().is_some_and(|f| !f.matches_job(pl.ticket(), plan, self.flags))
                || armed_dusk.as_ref().is_some_and(|(t, _, _)| !t.same(pl.ticket()))
                || armed_work.as_ref().is_some_and(|(t, _, _)| !t.same(pl.ticket()))
            {
                return Err(Outcome::Rejected(Fault::Snapshot));
            }
            // R29 (N07-R28-01, J07-R28-01): a budgeted ticket must carry ALL
            // of its direction's limits — day: frozen plan + workspace;
            // dusk: dusk limits + workspace. Missing any → refuse now, before
            // any allocation (never "unmetered").
            let day = super::light07::day_of(view.s);
            let complete_arm = armed_work.is_some()
                && match day {
                    Some(true) => armed_day.is_some(),
                    Some(false) => armed_dusk.is_some(),
                    None => false,
                };
            if !complete_arm {
                return Err(Outcome::Rejected(Fault::Budget));
            }
        }
        let armed_dusk = armed_dusk.map(|(_, d, c)| (d, c));
        let armed_work = armed_work.map(|(_, p, g)| (p, g));
        // R13: surrendering pool (both entry points).
        if self.surrender {
            self.stats.pool_rejects += 1;
            return Err(Outcome::Rejected(Fault::Pool));
        }
        // R21 (N07-R8-07 / R10-10): runs and 2×2 clusters together is a
        // contradictory request (only one could run, both would be
        // registered) — refuse before anything is borrowed.
        if self.runs && self.order == PageOrder::Cluster2x2 {
            return Err(Outcome::Rejected(Fault::Check));
        }
        self.reclaim();
        let held = if self.direct {
            self.ledger.is_none()
        } else {
            self.pool.is_none()
        };
        if held {
            // One job per profile: cancel the old grant and await its `end`.
            return Err(Outcome::Busy);
        }
        let [w, h] = view.grid;
        if plan.strip_rows == 0
            || plan.strip_rows % PAGE_SIDE != 0
            || w == 0
            || h == 0
            || w % PAGE_SIDE != 0
            || h % PAGE_SIDE != 0
        {
            return Err(Outcome::Rejected(Fault::Grid));
        }
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Outcome::Rejected(Fault::Size));
        }
        let t = grant.ticket;
        if t.snapshot == 0 || t.epoch == 0 {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        if !grant.live.live() {
            return Err(Outcome::Cancelled);
        }
        // R8: the path P2 would run must be the one registered in the S6
        // key; a known mismatch costs no build and stages nothing.
        let requested = self.paths(plan).bits();
        let registered = self.registered.unwrap_or(requested);
        if requested != registered {
            return Err(Outcome::PathMismatch {
                requested: registered,
                actual: requested,
            });
        }
        // N07-R2-04: the staged candidate is discarded only after every
        // check below has passed (just before the POOL is checked out).
        let (cw, ch) = (w / PAGE_SIDE, h / PAGE_SIDE);
        let partial = matches!(grant.scope, Scope::Coarse(_));
        let base_ok = self.live.is_some()
            && grant.base.is_some()
            && grant.base == self.resident()
            && self.live_view.is_some_and(|v| same_view(&v, view));
        if partial && !base_ok {
            // S6 assumed a base this POOL does not hold: never guess.
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        let dir = match (self.live, partial) {
            (Some(l), true) => self.ring[l].cpu.fork(t.snapshot, t.epoch),
            _ if self.columns == 0 => {
                DirBuf::new(view, t.snapshot, t.epoch, self.page_cap, self.flags)
            }
            _ => DirBuf::with_columns(view, t, self.page_cap, self.flags, self.columns),
        };
        let mut dir = dir.map_err(Outcome::Rejected)?;
        // R7 (S3 / P1): the private DIR's ABI must be exactly the configured
        // one before any commit (a fork inherits the live header; a new DIR
        // takes it from `columns`). Mismatch → never build on it.
        if dir.abi() != self.abi() {
            return Err(Outcome::Rejected(Fault::Magic));
        }
        // R10 (S6 R10): a partial build needs the S6 plan (Whole: from the
        // grant's guard; Direct: grant.plan) and the real resident key; a
        // numeric ticket cannot prove the closure. Checked before anything
        // is borrowed or invalidated.
        let local_in = match &grant.scope {
            Scope::Coarse(ids) => {
                let Some(pl) = local_plan else {
                    return Err(Outcome::Rejected(Fault::Snapshot));
                };
                if pl.layout_ticket() != t {
                    return Err(Outcome::Rejected(Fault::Snapshot));
                }
                let resident = self.resident().and_then(|k| k.as_key());
                Some((pl, resident, *ids))
            }
            Scope::All => None,
        };
        // R8/R10: a shared workspace lent to the other profile → Busy, and
        // BEFORE prepare_local (a started Local dropped later revokes the
        // grant). Every early return below gives the workspace back.
        let Some(mut scratch) = self.borrow_scratch() else {
            return Err(Outcome::Busy);
        };
        // R27 (N07-R26-05): the CSR account starts at the BORROW — before
        // any release or early return — and travels with the job (a Direct
        // job refused before `run` still ends with an observed account).
        let mut begin_csr = upper::DayCsrCharge::default();
        let _ = begin_csr.capture(&scratch.band, &scratch.start, &scratch.list);
        // R10: partial builds take slicing AND invalidation from one S6 call
        // (`prepare_local`: exact slices of the authorised closure + P1
        // invalidate, once, on this private fork) and get the S6 `Local`
        // that S3 submits through. No exact_dirty_strips, no clear_rect, no
        // prioritise for partial builds: never invalidate twice, keep S6's
        // order. Only full builds are reordered and cleared as before.
        let (strips, mut retired, local) = match local_in {
            Some((pl, resident, ids)) => {
                match dirty::prepare_local(pl, resident, &mut dir, ids, self.direct) {
                    Ok((lc, s, r)) => (s, r, Some(lc)),
                    Err(e) => {
                        self.return_scratch(scratch);
                        return Err(match e {
                            dirty::Error::Stale => Outcome::Cancelled,
                            dirty::Error::InvalidInput => Outcome::Rejected(Fault::Grid),
                            dirty::Error::Allocation => Outcome::Rejected(Fault::Budget),
                            _ => Outcome::Rejected(Fault::Snapshot),
                        });
                    }
                }
            }
            None => {
                let all: Vec<Rect> = (0..h)
                    .step_by(plan.strip_rows as usize)
                    .map(|y| Rect {
                        x0: 0,
                        y0: y,
                        x1: w,
                        y1: (y + plan.strip_rows).min(h),
                    })
                    .collect();
                let all = prioritise(all, plan.focus_row);
                // Full build on a new DIR: P1 invalidate per strip (no-op on
                // fresh entries, clears any tail columns), as before.
                let mut gone = Vec::new();
                for r in &all {
                    clear_rect(&mut dir, *r, cw, ch, &mut gone);
                }
                (all, gone, None)
            }
        };
        if self.direct && !retired.is_empty() {
            // S6: Direct returns no retired slots (the ledger owns them).
            // `local` is dropped here, which revokes the grant (S6 R10).
            self.return_scratch(scratch);
            self.stats.pool_rejects += 1;
            return Err(Outcome::Rejected(Fault::Pool));
        }
        // R11 (R10/07 development: no empty early success). A full build
        // with no strips proves nothing → reject. A partial build may be
        // empty ONLY when S6 issued an explicitly empty closure (grant ids
        // empty and prepare_local accepted it); any mismatch between the
        // authorised ids and the returned slices is refused, not widened.
        let ids_empty = matches!(&grant.scope, Scope::Coarse(ids) if ids.is_empty());
        let explicit_empty = match (&local, strips.is_empty()) {
            (None, true) => {
                self.return_scratch(scratch);
                return Err(Outcome::Rejected(Fault::Grid));
            }
            (None, false) => false,
            (Some(_), empty) if empty == ids_empty => empty,
            (Some(_), _) => {
                // `local` dropped on return → S6 revokes the grant.
                self.return_scratch(scratch);
                return Err(Outcome::Rejected(Fault::Snapshot));
            }
        };
        if self.direct {
            // R6: Direct slot lifetimes belong to the S6 ledger (refcounted
            // leases). P2 keeps no retired list there — no second ledger.
            retired.clear();
        }
        let tag = BinTag {
            view: *view,
            rows: plan.strip_rows,
            ptr: tris.as_ptr() as usize,
            len: tris.len(),
            snapshot: t.snapshot,
        };
        // R7: optional S1 DayProjection. Only the decision and its byte cap
        // are frozen here; the projection itself is built in `Job::run`,
        // outside the Solar lock (S1 R7; no frame-thread wait on it). Binning
        // is skipped now and done in `run` only if that build fails.
        let day_bytes = if !strips.is_empty() && self.day_eligible(plan) {
            Some(self.day_scratch)
        } else {
            None
        };
        // R14: the projection and an old binning never coexist. When this
        // build uses the S1 projection, release the cached CSR first (the
        // next binning rebuilds it; `run`'s fallback bins from scratch).
        if day_bytes.is_some() {
            release_bins(&mut scratch);
            // R27: sample the release (proves the columns went back).
            let _ = begin_csr.capture(&scratch.band, &scratch.start, &scratch.list);
        }
        let reuse = self.reuse_bins && scratch.bins.as_ref().is_some_and(|b| b.same(&tag));
        if reuse && !strips.is_empty() && day_bytes.is_none() {
            self.stats.bins_reused += 1;
        }
        // R23: the (large) binning no longer runs here under the Solar lock.
        // `begin` only freezes what it must be built from — the tag (view,
        // band height, point stream address / length, snapshot) — and `run`
        // builds it lock-free, and only after re-proving ticket, source and
        // budget (`Job::run` → `bin_frozen`).
        let need_bin = !strips.is_empty() && !reuse && day_bytes.is_none();
        if need_bin {
            scratch.bins = None;
        }
        if !grant.live.live() {
            self.return_scratch(scratch);
            return Err(Outcome::Cancelled);
        }
        // A fully validated new grant supersedes any staged candidate (never
        // bindable): its new slots return to the POOL before the checkout.
        self.discard();
        // Check out the backend's page owner: the CPU POOL mirror (Whole) or
        // the S6 ledger (Direct). Releases / discards queue meanwhile.
        let (pool, ledger) = if self.direct {
            match self.ledger.take() {
                Some(l) => (None, Some(l)),
                None => {
                    self.return_scratch(scratch);
                    return Err(Outcome::Busy);
                }
            }
        } else {
            match self.pool.take() {
                Some(p) => (Some(p), None),
                None => {
                    self.return_scratch(scratch);
                    return Err(Outcome::Busy);
                }
            }
        };
        let pool_words = self.pool_words();
        Ok(Job {
            dir,
            pool,
            ledger,
            plan: None,
            gpu: None,
            pool_words,
            scratch,
            strips,
            ticket: t,
            key: grant.key,
            view: *view,
            dirty: Dirty::default(),
            retired,
            visits: [0, 0],
            day: None,
            day_bytes,
            day_fell_back: false,
            min: self.columns & layout::COL_NEAR != 0,
            full: !partial,
            base_gen: self.live_generation(),
            live: grant.live.clone(),
            quad: self.quad,
            runs: self.runs,
            requested,
            registered,
            cluster: self.order == PageOrder::Cluster2x2,
            lend: Lend(self.shared.clone()),
            local,
            explicit_empty,
            both_bounds: self.flags == 3,
            day_charge: upper::ProjectionCharge::default(),
            full_seal: None,
            inline_bytes: None,
            bin_tag: tag,
            need_bin,
            claims: Vec::new(),
            day_csr: begin_csr,
            proj_workers: 0,
            dusk_peak: 0,
            csr_during_projection: 0,
            frozen_day: armed_day,
            dusk_limit: armed_dusk,
            work_limit: armed_work,
            planes_peak: 0,
            gather_peak: 0,
            plain_workers: 0,
        })
    }

    /// Short critical section: check POOL + scratch back in, then stage (and
    /// try the ring upload off the frame thread) or discard the candidate.
    pub fn end(&mut self, job: Job<K>, r: Result<(), Outcome>, live: &dyn Guard) -> Outcome {
        let Job {
            mut dir,
            pool,
            ledger,
            plan,
            scratch,
            strips,
            ticket,
            key,
            view,
            dirty,
            retired,
            visits,
            full,
            base_gen,
            live: handle,
            day,
            day_fell_back,
            requested,
            registered,
            mut lend,
            local,
            day_charge,
            full_seal,
            inline_bytes,
            mut claims,
            day_csr,
            proj_workers,
            dusk_peak,
            csr_during_projection,
            frozen_day,
            dusk_limit,
            work_limit,
            planes_peak,
            gather_peak,
            plain_workers,
            ..
        } = job;
        // R8: the path that actually ran. Only the DayProjection → binning
        // fallback changes a configuration bit (S3's single-page fallbacks
        // inside runs / 2×2 do not: S6 keeps the configured bit).
        let actual = if day_fell_back {
            requested & !(1 << 3)
        } else {
            requested
        };
        // R7: S1 projection accounting; release its temporary tables now.
        if day.is_some() {
            self.stats.projection_used += 1;
        }
        if day_fell_back {
            self.stats.projection_fallbacks += 1;
        }
        // R15: post-build accounting before anything is released. S1's own
        // checked figure for this build; an unreadable figure counts as
        // over the reservation (M2 re-admits, never assumes it fit).
        // R17 (S1 R16): the recorded charge is the source (peak kept even
        // when the build failed or was dropped over budget); the live
        // cache's own figure can only raise it. An inconsistent charge
        // (`split` refuses) is reported as over.
        // R25 (S1 R24 `ProjectionCharge::receipt`): read on EVERY exit —
        // not filtered by day / fallback (cancel, error and allocation
        // failure included). The projection is dropped right here, so
        // `released = true`. CSR and projection never overlap on P2's
        // order (CSR released before a projection build, rebuilt only after
        // the projection was dropped) → concurrent CSR 0 when a projection
        // was attempted; otherwise no projection term exists anyway.
        drop(day);
        // R26 (N07-R25-05): the CSR actually held when the projection began
        // (measured, 0 only when proven released; 0 with no projection).
        let concurrent_csr = csr_during_projection;
        let dusk_over = dusk_peak == u64::MAX;
        let scratch_actual = scratch.bytes();
        let planes_actual = scratch.planes_bytes();
        let gather_actual = scratch.gather_bytes();
        let direction_day = super::light07::day_of(view.s);
        // R30 (N07-R29-04): measured plain workers and exported map; the
        // items P2 cannot measure are flagged, never silently "paid".
        let plain_actual = plain_workers.saturating_mul(lower::dusk_plain_worker_base());
        let claims_actual = (claims.capacity() as u64).saturating_mul(8);
        // The Stage takes this independent retired vector, not dirty.retired.
        let writer_list_bytes = index::stage_list_bytes(&dirty.pages, &retired).ok();
        let writer_accounted = full && !self.direct && base_gen.is_none() && full_seal.is_some()
            && inline_bytes == Some(2048) && claims_actual == 2048
            && writer_list_bytes == Some(65536)
            && retired.capacity() == 0 && dirty.retired.capacity() == 0;
        let unmeasured: u32 = u32::from(!writer_accounted) | if full { 0 } else { 2 };
        // R26 (N07-R25-03): with an armed admission-time plan the receipt
        // is S1 `FrozenDay::finish` (frozen bins / exclusive / workers /
        // ticket checked); without one it is the plain receipt and the
        // charge is marked not frozen (M2 with a budget must refuse it).
        let frozen = frozen_day.is_some();
        let receipt = match frozen_day {
            Some(f) => f.finish(&day_charge, &day_csr, concurrent_csr, proj_workers, true),
            None => day_charge.receipt(&day_csr, concurrent_csr, proj_workers, true),
        };
        self.last_charge = Some(match receipt {
            Ok(r) => {
                let over = r.over || dusk_over;
                let total_peak = r
                    .peak
                    .checked_add(dusk_peak)
                    .and_then(|v| v.checked_add(planes_peak.max(planes_actual)))
                    .and_then(|v| v.checked_add(gather_peak.max(gather_actual)))
                    // R30: + the other MEASURED items only (unmeasured ones are
                    // flagged in `unmeasured`, never folded in).
                    .and_then(|v| v.checked_add(plain_actual))
                    .and_then(|v| v.checked_add(claims_actual))
                    .unwrap_or(u64::MAX);
                BuildCharge {
                    projection_reserved: r.projection_reserved,
                    projection_actual: r.projection_peak,
                    scratch_actual,
                    over,
                    projection_held: r.projection_held,
                    projection_transient: r.projection_transient,
                    csr_peak: r.csr_peak,
                    csr_held: r.csr_held,
                    day_peak: r.peak,
                    day_held: r.held,
                    dusk_peak,
                    frozen,
                    total_peak,
                    // R27 (N07-R26-02): per direction — day needs the frozen
                    // plan; dusk needs its same-ticket limits met. Neither
                    // armed / direction unknown → never complete.
                    // R28 (N07-R27-03): armed workspace limits must hold too.
                    complete: !over
                        && work_limit.map_or(true, |(p, g)| planes_peak <= p && gather_peak <= g)
                        && total_peak != u64::MAX
                        && match direction_day {
                            Some(true) => frozen,
                            Some(false) => dusk_limit.is_some_and(|(d, c)| dusk_peak <= d && r.csr_peak <= c),
                            None => false,
                        },
                    planes_actual,
                    gather_actual,
                    direction_day,
                    planes_peak,
                    gather_peak,
                    ticket: Some(ticket),
                    direct: self.direct,
                    plain_actual,
                    claims_actual,
                    writer_inline_bytes: inline_bytes,
                    writer_list_bytes,
                    unmeasured,
                }
            }
            // An unreadable receipt is charged as over, never as fit.
            Err(_) => BuildCharge {
                projection_reserved: day_charge.reserved,
                projection_actual: day_charge.peak,
                scratch_actual,
                over: true,
                csr_peak: day_csr.peak(),
                dusk_peak,
                frozen,
                total_peak: u64::MAX,
                ticket: Some(ticket),
                direct: self.direct,
                plain_actual,
                claims_actual,
                unmeasured,
                planes_actual,
                gather_actual,
                direction_day,
                ..BuildCharge::default()
            },
        });
        if let Some(p) = pool {
            self.pool = Some(p);
        }
        if let Some(l) = ledger {
            self.ledger = Some(l);
        }
        self.flush_deferred();
        self.return_scratch(scratch);
        // R22 (N07-R11-04 / R14-12): disarm only AFTER the workspace is back
        // (return_scratch clears `lent`); an unwind before this point still
        // clears it through `Lend::drop`, so the other profile never stays
        // Busy.
        lend.disarm();
        self.reclaim();
        let r = match r {
            // Either the caller's guard or the grant's own handle (same S6
            // request in practice) being dead cancels before staging.
            Ok(()) if !live.live() || !handle.live() => Err(Outcome::Cancelled),
            // Another activation happened meanwhile: `retired` is stale.
            Ok(()) if base_gen != self.live_generation() => Err(Outcome::Cancelled),
            // R8: never stage a table under a key that names another path.
            Ok(()) if actual != registered => Err(Outcome::PathMismatch {
                requested: registered,
                actual,
            }),
            other => other,
        };
        // R10 (S6 R10): a partial candidate is publishable only after the S6
        // Local seals it — the submitted slices equal this grant's
        // authorised ids, base generation and liveness (empty set included).
        // R11: the first seal (`Local::finish_exact`, which ran S3's
        // `exact.finish` once → EXACT_DONE) already ran in `Job::run`;
        // this is the second (EXACT_DONE → SEALED). Any
        // failure joins the common cleanup below; a dropped Local revokes the
        // grant. Full builds carry no Local.
        // R13: a pool that stopped borrowing never stages: fail before the
        // second seal, so the Local is dropped (revoked), not sealed.
        let r = if self.surrender && r.is_ok() {
            Err(Outcome::Rejected(Fault::Pool))
        } else {
            r
        };
        let r = match (r, full) {
            // R22 (S6 R21): the checked second seal — S6 validates against
            // the real pool length, configuration and sun, seals the header
            // and only then marks SEALED; on failure it revokes the grant.
            // Replaces `finish` + the later partial seal_header/validate_abi.
            (Ok(()), false) => match local {
                Some(lc) => lc
                    .finish_checked(&mut dir, self.pool_words(), view.s, self.abi())
                    .map_err(Outcome::Rejected),
                None => Err(Outcome::Rejected(Fault::Snapshot)),
            },
            (other, _) => {
                drop(local);
                other
            }
        };
        let drop_new = |s: &mut Self| {
            for &slot in &dirty.pages {
                if s.slot_state.get(slot as usize) == Some(&FREE) {
                    s.release_slot(slot);
                    s.stats.released_slots += 1;
                }
            }
        };
        // R22 (S6 R21): a failed Whole build ends its production grant
        // (BUILDING / STAGING only; idempotent; never a published one).
        // Direct grants are ended by the S6 ledger's checked discard.
        let reject_whole = |s: &Self| {
            if !s.direct {
                if let Some(pl) = handle.local_plan() {
                    let _ = pl.reject_build();
                }
            }
        };
        if let Err(o) = r {
            drop_new(self);
            reject_whole(self);
            // Direct: clear and return this job's STAGING pages (S6 ledger);
            // HELD pages of live / prev / in-flight generations untouched.
            if let Some(pl) = plan {
                self.discard_plan(pl);
            }
            match o {
                Outcome::Rejected(Fault::Budget) => self.stats.budget_rejects += 1,
                Outcome::Cancelled => self.stats.cancelled += 1,
                _ => {}
            }
            return o;
        }
        // R18 (S3 R18): a full build's table is sealed and validated by its
        // own FullSeal (one pass over the map held since `Writer::begin`,
        // same gates as seal_header + validate_abi); a full build without
        // a seal is refused — never the old validation as a fallback.
        // Partial builds keep R17: Local double seal, then P1 validation.
        let checked = if full {
            // R24 (S3 R24 `validate_into`): the second seal consumes the
            // writer's REAL exported occupancy with the job's own external
            // plan. R25: P1 `verify_claims` runs inside it (S3 index.rs) —
            // P2 does not scan the map a second time.
            let pl: Option<&dirty::Plan> = match plan.as_deref() {
                Some(p) => Some(p),
                None => handle.local_plan(),
            };
            match (full_seal, pl) {
                (Some(s), Some(pl)) => s
                    .validate_into(&mut dir, self.pool_words(), view.s, ticket, self.abi(), pl, &mut claims),
                _ => Err(Fault::Snapshot),
            }
        } else {
            // R22: already sealed and validated by S6 `finish_checked`.
            drop(full_seal);
            Ok(())
        };
        if let Err(f) = checked {
            drop_new(self);
            reject_whole(self);
            if let Some(pl) = plan {
                self.discard_plan(pl);
            }
            return Outcome::Rejected(f);
        }
        // R20 (N07-R5-04): Direct pages live in the S6 ledger only (P1 page
        // lists stay empty by contract) — report the ledger's staged count.
        let pages = if self.direct {
            self.ledger.as_ref().map_or(0, |l| l.staged_count())
        } else {
            dirty.pages.len()
        };
        self.staged = Some(Stage {
            dir,
            written: dirty.pages,
            retired,
            full,
            view,
            key,
            ticket,
            base_gen,
            ring: None,
            live: handle,
            plan,
            actual,
            claims: if full { claims } else { Vec::new() },
        });
        // Best effort now; `activate` retries before calling S6.
        let _ = self.stage_upload();
        Outcome::Staged {
            strips: strips.len(),
            pages,
            visits,
            requested,
            actual,
        }
    }
}

/// Direct backend (R5, independent; Whole stays the default). Page slots
/// are owned by the single S6 `SlotLedger`; P2 owns the GPU POOL, the DIR
/// ring, the leases and the completion watermark.
impl<M: GpuMem + 'static> Solar<M, dirty::Key> {
    /// No CPU POOL mirror. Fails (→ caller keeps Whole or arm A) if the
    /// ledger or the real GPU POOL (>= page_cap × 528 B, >= 16 B) can't be had.
    pub fn new_direct(
        alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<Self, Fault> {
        Self::make(alloc, page_cap, flags, columns, true)
    }

    /// R6: Direct first; on any construction failure fall back to Whole with
    /// the same allocator (hence `Arc`). Both failing → Err (host keeps A).
    /// The backend is then fixed for this Solar's life.
    pub fn new_preferring_direct(
        alloc: Arc<dyn Fn(usize) -> Option<M> + Send + Sync>,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<Self, Fault> {
        let a = alloc.clone();
        match Self::make(Box::new(move |n: usize| a(n)), page_cap, flags, columns, true) {
            Ok(s) => Ok(s),
            Err(_) => {
                Self::make(Box::new(move |n: usize| alloc(n)), page_cap, flags, columns, false)
            }
        }
    }

    pub fn build_direct(
        &mut self,
        view: &View,
        tris: &[V],
        grant: &DirectGrant,
        plan: &Plan,
        policy: &Policy,
    ) -> Outcome {
        let mut job = match self.begin_direct(view, tris, grant, plan) {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, &*grant.live);
        self.end(job, r, &*grant.live)
    }

    /// The lock is held only in `begin_direct` and `end`; STAGING pages are
    /// written by the job's committer thread without the lock (they are
    /// named by no bindable DIR, see `page_slice`).
    pub fn build_direct_shared(
        cell: &Mutex<Self>,
        view: &View,
        tris: &[V],
        grant: &DirectGrant,
        plan: &Plan,
        policy: &Policy,
    ) -> Outcome {
        let begun = match cell.lock() {
            Ok(mut s) => s.begin_direct(view, tris, grant, plan),
            Err(_) => return Outcome::Rejected(Fault::Budget),
        };
        let mut job = match begun {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, &*grant.live);
        match cell.lock() {
            Ok(mut s) => s.end(job, r, &*grant.live),
            Err(_) => Outcome::Rejected(Fault::Budget),
        }
    }

    /// Common `begin` (validation, fork, strips, bins, discard of an older
    /// stage, ledger checkout), then the S6 ledger job for this plan.
    pub fn begin_direct(
        &mut self,
        view: &View,
        tris: &[V],
        grant: &DirectGrant,
        plan: &Plan,
    ) -> Result<Job<dirty::Key>, Outcome> {
        // R13: a pool in the surrender protocol never takes a new writer.
        if !self.direct || self.surrender {
            self.stats.pool_rejects += 1;
            return Err(Outcome::Rejected(Fault::Pool));
        }
        // R11: retry quarantined discards first. S6 accepts no new job on
        // this pool until every private page of a discarded plan is
        // cleared; P2 refuses up front instead of claiming it is clean.
        // (Ledger lent to a running job → fall through: begin_inner says
        // Busy, as before; the queue is retried when the ledger returns.)
        // S6 R11: also refuse while the ledger itself still holds an
        // uncleared private suffix, or after `abandon_pool` (M2 must build
        // a new physical pool + ledger and do a whole build).
        if self.ledger.is_some() {
            let pending = |s: &Self| {
                !s.dead_plans.is_empty()
                    || s.ledger.as_ref().is_some_and(|l| l.cleanup_pending() || l.abandoned())
            };
            if pending(self) {
                self.flush_direct();
                if pending(self) {
                    self.stats.pool_rejects += 1;
                    return Err(Outcome::Rejected(Fault::Pool));
                }
            }
        }
        // R22 (S6 R21 `can_begin`; N07-R11-05 / R14-08): pre-check the
        // ledger BEFORE `begin_inner` may supersede (discard) the waiting
        // candidate — a refusal here changes nothing. Lent ledger → Busy
        // later in `begin_inner`, as before.
        if let Some(l) = self.ledger.as_ref() {
            if l.can_begin(&grant.plan).is_err() {
                self.stats.pool_rejects += 1;
                return Err(Outcome::Rejected(Fault::Pool));
            }
        }
        // S6 R7: the grant must have been issued for exactly this backend
        // configuration (columns incl. COL_ROWS, Direct, runs) and ABI.
        if !grant.plan.matches_backend(self.columns, true, self.runs)
            || grant.plan.abi() != self.abi()
        {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        // R10 (S6 R9): the live ticket, base generation and complete closure
        // must match the exact ids of this grant (None = full build).
        let ids = match &grant.scope {
            Scope::All => None,
            Scope::Coarse(ids) => Some(*ids),
        };
        if !grant.plan.matches_scope(grant.base, ids) {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        let scope = match &grant.scope {
            Scope::All => Scope::All,
            Scope::Coarse(ids) => Scope::Coarse(ids),
        };
        let g = Grant {
            key: grant.plan.key(),
            ticket: grant.plan.layout_ticket(),
            base: grant.base,
            scope,
            live: grant.live.clone(),
        };
        // R10: Direct passes its own S6 plan for `prepare_local`.
        let mut job = self.begin_inner(view, tris, &g, plan, Some(&*grant.plan))?;
        let gpu: Arc<dyn GpuMem> = self.gpu_pool.clone();
        job.gpu = Some(gpu);
        job.plan = Some(grant.plan.clone());
        let started = match job.ledger.as_mut() {
            Some(l) => l.begin(&grant.plan).is_ok(),
            None => false,
        };
        if !started {
            // Stale grant or a ledger job still open: return everything.
            // R22 (N07-R11-05 / R14-08): a refused ledger is a pool refusal,
            // not a cancellation (the `can_begin` pre-check above makes this
            // the rare race only).
            self.stats.pool_rejects += 1;
            let o = self.end(job, Err(Outcome::Rejected(Fault::Pool)), &*grant.live);
            return Err(o);
        }
        Ok(job)
    }

    /// Direct activation, frame thread, frame boundary. Same gates as
    /// `activate` (ticket, live, base generation; RingBusy / NoMemory split
    /// before any approval), then the last step under the lock is S6
    /// `ledger.publish` (it approves via the tracker itself — never call
    /// `tracker.publish` separately). Ok → infallible flip, the unique lease
    /// stays with the ring slot. Any failure: the ledger has cleared this
    /// job's STAGING pages (or P2 discards them), P2 drops the stage and
    /// aborts the S6 ticket; live / prev / in-flight pages never change.
    pub fn activate_direct(&mut self, tracker: &mut dirty::Tracker, frame: &dirty::Frame) -> Activate {
        if !self.direct {
            return Activate::Refused;
        }
        let Some(st) = self.staged.as_ref() else {
            return Activate::NotStaged;
        };
        let Some(plan) = st.plan.clone() else {
            self.discard();
            return Activate::Refused;
        };
        let fail = |s: &mut Self, t: &mut dirty::Tracker, oom: bool| {
            s.discard();
            let _ = t.abort(plan.ticket());
            if oom {
                s.stats.no_memory += 1;
                Activate::NoMemory
            } else {
                Activate::Refused
            }
        };
        if plan.layout_ticket() != st.ticket
            || !st.live.live()
            || st.base_gen != self.live_generation()
        {
            if !st.live.live() {
                self.stats.late_revoked += 1;
            }
            return fail(self, tracker, false);
        }
        match self.stage_upload() {
            Up::Ready => {}
            Up::Busy => {
                self.stats.ring_busy += 1;
                return Activate::RingBusy;
            }
            Up::NoMemory => return fail(self, tracker, true),
            Up::Dead | Up::Invalid | Up::Missing => {
                if self.staged.as_ref().is_some_and(|s| !s.live.live()) {
                    self.stats.late_revoked += 1;
                }
                return fail(self, tracker, false);
            }
        }
        if self.ledger.is_none() {
            // Ledger checked out by a running job (cannot coexist with a
            // stage in practice): keep the stage, retry next frame.
            self.stats.ring_busy += 1;
            return Activate::RingBusy;
        }
        // R8 (S6 begin_paths): confirm the actual path on the same plan
        // before approval. InvalidInput = plan carries no path choice (R7
        // begin_versioned); P2's own registered == actual check in `end`
        // is then the authority. Any other error refuses activation.
        let actual = self.staged.as_ref().map_or(0, |s| s.actual);
        match plan.confirm_paths(actual) {
            Ok(()) | Err(dirty::Error::InvalidInput) => {}
            Err(_) => return fail(self, tracker, false),
        }
        let pool_words = self.pool_words();
        let Some(st) = self.staged.take() else {
            return Activate::NotStaged;
        };
        let Some(i) = st.ring else {
            self.staged = Some(st);
            return fail(self, tracker, false);
        };
        let gpu = self.gpu_pool.clone();
        let cap = self.page_cap;
        let published = match self.ledger.as_mut() {
            // R11: checked clear — a short mapping is reported, not hidden.
            Some(l) => l.publish_checked(tracker, &plan, frame, &st.dir, pool_words, |s| {
                clear_page(&*gpu, cap, s)
            }),
            None => Err(dirty::Error::Stale),
        };
        let lease = match published {
            Ok(lease) => lease,
            Err(_) => {
                // The ledger tried to discard this job's STAGING pages. The
                // stage was taken above, so P2 recycles nothing itself. R11:
                // if S6's internal discard stopped on a short mapping, the
                // plan is still owned with an uncleared suffix — one more
                // checked discard here either reports `Stale` (already
                // clean → done) or quarantines the plan for retry.
                let _ = tracker.abort(plan.ticket());
                let _ = self.discard_plan(plan.clone());
                // R20 (N07-R5-04 / N07-R6-08): with slim on, the refused
                // candidate's CPU copy in its (unpinned) ring slot goes now.
                if self.slim && self.live != Some(i) && self.prev != Some(i) {
                    if let Some(r) = self.ring.get_mut(i) {
                        r.cpu.words = Vec::new();
                    }
                }
                self.stats.discarded += 1;
                self.stats.verify_refused += 1;
                return Activate::Refused;
            }
        };
        // R6: cross-check the lease identity S6 issued against the stage.
        // The flip itself must not fail after publish; a mismatch only makes
        // `acquire` refuse certification for this generation.
        // S6 R7: key, ticket and ABI of the issued lease must all match.
        let lease_ok = lease.matches_abi(st.key, st.ticket, self.abi());
        if !lease_ok {
            self.stats.key_mismatch += 1;
        }
        let gen = self.next_gen;
        self.next_gen += 1;
        if let Some(l) = self.live {
            if self.ring[l].ticket.snapshot != st.ticket.snapshot {
                self.prev = Some(l);
            }
        }
        let r = &mut self.ring[i];
        r.gen = gen;
        r.last_use = 0;
        r.key = Some(st.key);
        r.ticket = st.ticket;
        r.lease = Some(lease);
        r.lease_ok = lease_ok;
        self.gens.push_back((gen, i));
        self.live = Some(i);
        self.live_view = Some(st.view);
        self.reclaim();
        Activate::Live { gen }
    }
}

/// Base coarse entries only: P1 v2 tail columns start at words[H_DIR_WORDS].
fn coarse_words(d: &DirBuf) -> &[u32] {
    let end = (d.words.get(layout::H_DIR_WORDS).copied().unwrap_or(0) as usize).min(d.words.len());
    d.words.get(layout::HEAD_WORDS..end).unwrap_or(&[])
}

/// Rebuilt rect: P1 v2 `invalidate` (entry UNKNOWN, page detached, tail
/// columns cleared, old slot reported once in `retired`). The explicit
/// UNKNOWN write is idempotent under v2 and closes the v1.1 gap (N07-08).
fn clear_rect(dir: &mut DirBuf, r: Rect, cw: u32, ch: u32, retired: &mut Vec<u32>) {
    let before = retired.len();
    let p = layout::invalidate(dir, r, retired);
    for cy in p.y0..p.y1.min(ch) {
        for cx in p.x0..p.x1.min(cw) {
            let ci = (cy * cw + cx) as usize;
            let e = dir.get(ci);
            // P1 v2/R3 invalidate already wrote UNKNOWN (and cleared tail
            // columns and intersecting summary tiles). Touch the entry only
            // if it did not (older layout), so P1-maintained derived data is
            // never rewritten behind P1's back.
            if e.page == 0 && e.seal == 0 {
                continue;
            }
            if e.page != 0 {
                let s = e.page - 1;
                if !retired[before..].contains(&s) {
                    retired.push(s);
                }
            }
            dir.set(ci, Coarse::UNKNOWN);
        }
    }
}

/// A private build between `begin` and `end`. Owns the POOL mirror and the
/// scratch; nothing in it is bindable before S6-verified activation.
pub struct Job<K> {
    dir: DirBuf,
    /// Whole backend: the CPU POOL mirror (checked out).
    pool: Option<PoolBuf>,
    /// Direct backend: the S6 ledger (checked out), its plan and the GPU
    /// POOL the committer writes STAGING pages into.
    ledger: Option<dirty::SlotLedger>,
    plan: Option<Arc<dirty::Plan>>,
    gpu: Option<Arc<dyn GpuMem>>,
    /// Logical POOL words (page_cap × 132) for S3 / S6.
    pool_words: usize,
    scratch: Scratch,
    strips: Vec<Rect>,
    ticket: Ticket,
    key: K,
    view: View,
    dirty: Dirty,
    retired: Vec<u32>,
    visits: [u64; 2],
    /// allMin column present (S3 `*_with_min`, P1 COL_NEAR).
    min: bool,
    full: bool,
    base_gen: Option<u64>,
    /// The grant's cancellation handle, moved into the stage by `end`.
    live: Live,
    /// J07-R3-01 mode captured at `begin`.
    quad: Quad,
    /// R6 contiguous-runs switch captured at `begin`.
    runs: bool,
    /// R7: S1 DayProjection for this direction (replaces binning), built in
    /// `run` from `day_bytes`, shared read-only by the raster workers,
    /// dropped with the Job. `day_fell_back`: build failed, binning used.
    day: Option<upper::DayProjection>,
    day_bytes: Option<usize>,
    day_fell_back: bool,
    /// R8: Paths bits in force at `begin`, and the bits registered in the
    /// S6 key; the actual path is `requested` minus any fallback.
    requested: u32,
    registered: u32,
    /// R8: 2×2 local page order captured at `begin`.
    cluster: bool,
    /// R9: exclusive lend of the shared workspace (reset on drop).
    lend: Lend,
    /// R10 (S6 R10): the exact-slice authorisation of a partial build; S3
    /// submits every slice through it, `end` seals it (None for full).
    local: Option<dirty::Local>,
    /// R11: S6 issued an explicitly empty closure (grant ids empty and
    /// `prepare_local` accepted it). Only then may `run` succeed with zero
    /// slices — after one S3 `Exact::begin(&[])` + `finish`.
    explicit_empty: bool,
    /// R17: FLAG_UPPER | FLAG_LOWER (flags 3) — the S1/S3 day indexed path
    /// (both bounds from one face stream) is for these only.
    both_bounds: bool,
    /// R17 (S1 R16): projection charge recorded by `build_recorded`.
    day_charge: upper::ProjectionCharge,
    /// R18 (S3 R18): the full-table seal of this build (full builds only;
    /// never staged, never carried across tickets). None until `run` seals.
    full_seal: Option<index::FullSeal>,
    inline_bytes: Option<u64>,
    /// R23: inputs the binning must be built from (frozen at `begin`) and
    /// whether `run` still has to build it (lock-free).
    bin_tag: BinTag,
    need_bin: bool,
    /// R24 (S3 R23 `finish_into`): the full build's exported real
    /// occupancy map (exactly `claim_words(cap)`; this job only).
    claims: Vec<u64>,
    /// R25 (S1): the job's CSR observations (every growth / release).
    day_csr: upper::DayCsrCharge,
    /// R25: raster workers that read the projection (0 if none started).
    proj_workers: usize,
    /// R25 (S2): sum of dusk worker high-waters; `u64::MAX` = overflow.
    dusk_peak: u64,
    /// R26: real CSR bytes held when the projection started (0 = proven
    /// released).
    csr_during_projection: u64,
    /// R26 (S1 `freeze_day`): the admission-time frozen day plan, if M2
    /// armed one; consumed at `end` by `FrozenDay::finish`.
    frozen_day: Option<upper::FrozenDay>,
    /// R27 (N07-R26-02): same-ticket dusk limits armed by M2 (dusk worker
    /// peak, CSR) — the dusk direction's completion criterion.
    dusk_limit: Option<(u64, u64)>,
    /// R28 (N07-R27-03): same-ticket approved planes / gather split.
    work_limit: Option<(u64, u64)>,
    /// R28: workspace high-waters recorded by the growth gates.
    planes_peak: u64,
    gather_peak: u64,
    /// R30: plain (unmetered) dusk scratches actually built by workers.
    plain_workers: u64,
}

/// J07-R3-01: once per non-empty strip, after a successful raster and
/// before the committer charges the budget. Uses the same binned FP32
/// triangles as the raster (never stitched across strips). S2 only raises
/// proven `lo` and adds its work to `v[1]`; any error rejects the direction.
fn quad_pass(
    mode: Quad,
    view: &View,
    tris: &[V],
    rect: Rect,
    buf: &mut Planes,
    v: &mut [u64; 2],
) -> Result<(), Fault> {
    // R19 (N07-R4-03): never the bare S2 geometry calls — without the host
    // evidence gate a cover could be invented. Unreachable in practice
    // (`try_quad_cover` keeps Off); kept as a refusal, not a pass.
    let _ = (view, tris, rect, &buf.0, &v);
    match mode {
        Quad::Off => Ok(()),
        Quad::Exact | Quad::Guarded => {
            // -inf = failed lower bound (falls back, never "no cover").
            buf.1.fill(f32::NEG_INFINITY);
            Err(Fault::Check)
        }
    }
}

/// (hi, lo, all_min). all_min is per coarse cell and used only with `min`.
type Planes = (Vec<f32>, Vec<f32>, Vec<f32>);
type Msg = (usize, Result<[u64; 2], Fault>, Planes);

/// S3 R2 entry points (four fixed raster signatures), isolated here.
fn raster(
    view: &View,
    tris: &[V],
    rect: Rect,
    buf: &mut Planes,
    fused: bool,
    min: bool,
    dusk: &mut lower::DuskScratch,
) -> Result<[u64; 2], Fault> {
    let (hi, lo, am) = (&mut buf.0, &mut buf.1, &mut buf.2);
    // R9 (S2 R9): dusk tables reuse the worker's private page scratch
    // (non-fused, S2 page path + strip reuse on). Same planes and failure
    // contract as S3's raster; S3 still commits.
    if !fused
        && lower::PAGE_DUSK
        // R28 (N07-R27-04): the page path always runs on the worker's
        // METERED scratch, also when STRIP_REUSE is off (S3's own path
        // would use an unmetered local scratch).
        && super::light07::day_of(view.s) == Some(false)
    {
        let all_min = if min { Some(am.as_mut_slice()) } else { None };
        return lower::raster_dusk_with_scratch(view, tris, rect, hi, lo, all_min, dusk);
    }
    match (fused, min) {
        (false, false) => index::raster_strip(view, tris, rect, hi, lo),
        (true, false) => index::raster_strip_fused(view, tris, rect, hi, lo),
        (false, true) => index::raster_strip_with_min(view, tris, rect, hi, lo, am),
        (true, true) => index::raster_strip_fused_with_min(view, tris, rect, hi, lo, am),
    }
}

/// Binning proved no caster can touch `rect`: the planes S3 would produce
/// from an empty overlap (prefill EMPTY, all_min +inf = no caster), without
/// handing S3 an empty triangle list.
fn empty_planes(buf: &mut Planes, min: bool) -> Result<[u64; 2], Fault> {
    buf.0.fill(EMPTY[0]);
    buf.1.fill(EMPTY[1]);
    if min {
        buf.2.fill(f32::INFINITY);
    }
    Ok([0, 0])
}

/// R18 (S3 R18): one band of a full Whole build through this build's
/// Writer (exclusive DIR + occupancy map held since `begin`). Page order
/// (2×2 → runs → single) is chosen inside S3 from `runs` / `cluster`.
#[allow(clippy::too_many_arguments)]
fn commit_full_whole(
    w: &mut index::Writer<'_>,
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
    runs: bool,
    cluster: bool,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    w.whole(ticket, rect, &buf.0, &buf.1, all_min, pool, policy, dirty, runs, cluster)
}

/// R18 (S3 R18): one band of a full Direct build through the Writer. S6
/// stays the only allocator; pages go straight into the GPU POOL below
/// the logical capacity. Any P1 page list here would be a second ledger.
#[allow(clippy::too_many_arguments)]
fn commit_full_direct(
    w: &mut index::Writer<'_>,
    rect: Rect,
    buf: &Planes,
    min: bool,
    pool_words: usize,
    policy: &Policy,
    dirty: &mut Dirty,
    ledger: &mut dirty::SlotLedger,
    plan: &dirty::Plan,
    gpu: &dyn GpuMem,
    runs: bool,
    cluster: bool,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    let cap = u32::try_from(pool_words / layout::PAGE_WORDS).map_err(|_| Fault::Pool)?;
    w.direct(
        plan,
        rect,
        &buf.0,
        &buf.1,
        all_min,
        pool_words,
        policy,
        dirty,
        ledger,
        runs,
        cluster,
        |slot| page_slice(gpu, cap, slot),
    )?;
    if !dirty.pages.is_empty() || !dirty.retired.is_empty() {
        return Err(Fault::Pool);
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
#[allow(dead_code)] // R18: full builds go through the S3 Writer; kept as the R17 reference path.
fn commit(
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    if min {
        index::index_strip_with_min(
            ticket, rect, &buf.0, &buf.1, &buf.2, dir, pool, policy, dirty,
        )
    } else {
        index::index_strip(ticket, rect, &buf.0, &buf.1, dir, pool, policy, dirty)
    }
}

/// Direct backend commit (S3 R5 `index_strip_direct`). S3 decides which
/// coarse cells get a page; for each it calls back with (ci, valid, hi, lo).
/// The S6 ledger picks a FREE slot (0-based), P2 maps exactly that slot to a
/// 132-word GPU POOL slice, the ledger encodes the page (P1 `encode_page`:
/// code cleared → body → code) and returns (slot + 1, code). `Ok(None)` =
/// no FREE slot: S3 drops the page and keeps the coarse proof. Every ledger
/// error (stale grant, allocation, short slice, encode failure) becomes a
/// Fault that rejects the whole direction; the caller then discards the
/// plan, which clears and returns every STAGING page of this job.
#[allow(clippy::too_many_arguments)]
#[allow(dead_code)] // R18: full builds go through the S3 Writer; kept as the R17 reference path.
fn commit_direct(
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool_words: usize,
    policy: &Policy,
    dirty: &mut Dirty,
    ledger: &mut dirty::SlotLedger,
    plan: &dirty::Plan,
    gpu: &dyn GpuMem,
    runs: bool,
    cluster: bool,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    // Logical capacity: no slot at or beyond it is ever mapped (R6).
    let cap = u32::try_from(pool_words / layout::PAGE_WORDS).map_err(|_| Fault::Pool)?;
    let r = if cluster {
        // R8 S3 2×2 local order (full builds only; caller passes `cluster`
        // only when `full`). S6 reserve_cluster inside S3; corners missing,
        // odd last row/column and fragmentation fall back to single pages.
        // Still exactly one 132-word page per destination call.
        index::index_strip_direct_clusters(
            plan,
            rect,
            &buf.0,
            &buf.1,
            all_min,
            dir,
            pool_words,
            policy,
            dirty,
            ledger,
            |slot| page_slice(gpu, cap, slot),
        )
    } else if runs {
        // R6 S3 contiguous runs (2–4 adjacent full pages in one coarse row,
        // S6 reserve_run); S3 itself falls back to single pages for partial
        // plans or when S6 has no whole run. Still one 132-word page per
        // destination call.
        index::index_strip_direct_runs(
            plan,
            rect,
            &buf.0,
            &buf.1,
            all_min,
            dir,
            pool_words,
            policy,
            dirty,
            ledger,
            |slot| page_slice(gpu, cap, slot),
        )
    } else {
        index::index_strip_direct(
            ticket,
            rect,
            &buf.0,
            &buf.1,
            all_min,
            dir,
            pool_words,
            policy,
            dirty,
            |ci, valid, hi, lo| {
                ledger
                    .write(plan, ci, valid, hi, lo, |slot| page_slice(gpu, cap, slot))
                    .map_err(|e| match e {
                        dirty::Error::Allocation => Fault::Budget,
                        _ => Fault::Snapshot,
                    })
            },
        )
    };
    r?;
    // R6: Direct pages are accounted only by the S6 ledger. Anything in the
    // P1 page lists here would be a second ledger: reject the direction.
    if !dirty.pages.is_empty() || !dirty.retired.is_empty() {
        return Err(Fault::Pool);
    }
    Ok(())
}

/// Whole backend with S3 contiguous runs (full builds only, S3 R6).
#[allow(clippy::too_many_arguments)]
#[allow(dead_code)] // R18: full builds go through the S3 Writer; kept as the R17 reference path.
fn commit_runs(
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    index::index_strip_runs(ticket, rect, &buf.0, &buf.1, all_min, dir, pool, policy, dirty)
}

/// R9: Whole partial build, one S3 exact slice (single pages, authorised
/// rect only, shared `Exact` state of this job).
#[allow(clippy::too_many_arguments)]
fn commit_exact(
    exact: &mut index::Exact<'_>,
    local: &mut dirty::Local,
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    // R10 (S3 R10): S3 submits through `local` (the only registration).
    index::index_strip_exact(
        exact, local, ticket, rect, &buf.0, &buf.1, all_min, dir, pool, policy, dirty,
    )
}

/// R9: Direct partial build, one S3 exact slice through the S6 ledger.
/// Same capacity bound and empty-P1-list rule as `commit_direct`.
#[allow(clippy::too_many_arguments)]
fn commit_direct_exact(
    exact: &mut index::Exact<'_>,
    local: &mut dirty::Local,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool_words: usize,
    policy: &Policy,
    dirty: &mut Dirty,
    ledger: &mut dirty::SlotLedger,
    plan: &dirty::Plan,
    gpu: &dyn GpuMem,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    let cap = u32::try_from(pool_words / layout::PAGE_WORDS).map_err(|_| Fault::Pool)?;
    index::index_strip_direct_exact(
        exact,
        local,
        plan,
        rect,
        &buf.0,
        &buf.1,
        all_min,
        dir,
        pool_words,
        policy,
        dirty,
        ledger,
        |slot| page_slice(gpu, cap, slot),
    )?;
    if !dirty.pages.is_empty() || !dirty.retired.is_empty() {
        return Err(Fault::Pool);
    }
    Ok(())
}

/// R8: Whole backend with S3 2×2 local page order (full builds only).
#[allow(clippy::too_many_arguments)]
#[allow(dead_code)] // R18: full builds go through the S3 Writer; kept as the R17 reference path.
fn commit_clusters(
    ticket: Ticket,
    rect: Rect,
    buf: &Planes,
    min: bool,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    let all_min = if min { Some(&buf.2[..]) } else { None };
    index::index_strip_clusters(ticket, rect, &buf.0, &buf.1, all_min, dir, pool, policy, dirty)
}

impl<K> Job<K> {
    /// No lock held. Parallel raster per strip (worker-local planes), single
    /// writer in fixed strip order, direction budget over all strips.
    pub fn run(
        job: &mut Job<K>,
        tris: &[V],
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
    ) -> Result<(), Outcome> {
        // R26 (N07-R25-02): the FIRST statement samples the CSR — before any
        // early return (sealed, empty, explicit-empty, Exact) — so every exit
        // has an observed receipt (empty Vecs give a legal 0).
        observe_csr(job);
        // R18 (S3 R18): a job whose full table is already sealed never runs
        // again (no second build under one seal).
        if job.full_seal.is_some() {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        let n = job.strips.len();
        let ticket = job.ticket;
        // R11: no empty early success (R10 returned Ok here for any empty
        // list). Full: an empty list never certifies. Partial: only an
        // S6-issued explicitly empty closure, and only after exactly one
        // S3 seal over the empty slice set (`end` then seals S6's Local —
        // same ticket, two seals). No S1 projection, raster or page write.
        // S6/S3 R11: the single Exact is consumed by the same-ticket
        // `Local::finish_exact` (S3 `matches_local` → `exact.finish()` →
        // window EXACT_DONE); a direct `exact.finish()` would make the
        // second seal (`Local::finish` in `end`) refuse.
        if n == 0 {
            if job.full {
                return Err(Outcome::Rejected(Fault::Grid));
            }
            let direct = job.ledger.is_some();
            let Some(local) = job.local.as_mut() else {
                return Err(Outcome::Rejected(Fault::Snapshot));
            };
            // An empty Vec alone proves nothing: S6's original grant must
            // be explicitly empty (`Local::is_empty`) and agree with ours.
            if !job.explicit_empty
                || !local.is_empty()
                || local.ticket() != ticket
                || local.direct() != direct
            {
                return Err(Outcome::Rejected(Fault::Snapshot));
            }
            if !guard.live() || !job.live.live() {
                return Err(Outcome::Cancelled);
            }
            // R24 (S3 R23): the explicit-empty Exact is bound too (source
            // None) to the job's real plan before its seals.
            let zero_plan: &dirty::Plan = match job.plan.as_deref() {
                Some(pl) => pl,
                None => match job.live.local_plan() {
                    Some(pl) => pl,
                    None => return Err(Outcome::Rejected(Fault::Snapshot)),
                },
            };
            let mut exact = index::Exact::begin(ticket, &job.strips, &job.dir, direct)
                .map_err(Outcome::Rejected)?;
            exact.bind_target(zero_plan, None, &job.dir).map_err(Outcome::Rejected)?;
            if !guard.live() || !job.live.live() {
                exact.interrupt();
                return Err(Outcome::Cancelled);
            }
            return local.finish_exact(&job.dir, exact).map_err(Outcome::Rejected);
        }
        if job.explicit_empty {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        let view = job.view;
        let view = &view;
        // R7: S1 DayProjection, built here without the Solar lock, once per
        // job from the complete final AS stream; its cost is charged first.
        // Any failure (budget, scratch cap, allocation, cancellation) falls
        // back to the original binning for this build — never to "empty".
        if let Some(bytes) = job.day_bytes.take() {
            // R8 (S1 R8): only a budget / memory refusal may fall back to
            // binning (and that fallback is reported as PathMismatch in
            // `end`, never published under the dayproj key). Bad or empty
            // input, wrong direction, revoked ticket: reject the candidate.
            // R9 (S1 R9): a partial build projects only for the authorised
            // exact slices (`job.strips`, non-empty here); a full build keeps
            // the R8 whole-direction build. Output is still per exact rect.
            // R17 (S1 R16): the two builds as one recorded call; the charge
            // (reserved / peak / retained / budget refusal) feeds BuildCharge.
            // R26 (N07-R25-05): sample the CSR right before the projection
            // starts and keep THAT real byte count as the concurrent CSR —
            // 0 only because it was proven released, never by assumption.
            observe_csr(job);
            job.csr_during_projection = {
                let s = &job.scratch;
                (s.band.capacity() as u64)
                    .saturating_add(s.start.capacity() as u64)
                    .saturating_add(s.list.capacity() as u64)
                    .saturating_mul(4)
            };
            let scope = if job.full { None } else { Some(job.strips.as_slice()) };
            let built = upper::DayProjection::build_recorded(
                view,
                tris,
                ticket,
                bytes,
                scope,
                &mut job.day_charge,
                || guard.live(),
            );
            let over = |c: &[u64; 2]| c[0] > DIRECTION_BUDGET || c[1] > DIRECTION_BUDGET;
            match built {
                Ok((cache, cost)) if !over(&cost) => {
                    job.visits = cost;
                    job.day = Some(cache);
                }
                Ok((cache, _)) => {
                    // R14: over budget — give the projection's space back
                    // BEFORE binning (R13 kept the unbound cache alive to
                    // the end of the block: projection + bins at once).
                    drop(cache);
                    if !guard.live() {
                        return Err(Outcome::Cancelled);
                    }
                    job.day_fell_back = true;
                    early_path_mismatch(job)?;
                    release_bins(&mut job.scratch);
                    observe_csr(job);
                    let built = bin(&mut job.scratch, view, tris, plan, &mut job.day_csr, csr_limit_of(job.frozen_day.as_ref(), job.dusk_limit));
                    observe_csr(job);
                    built.map_err(Outcome::Rejected)?;
                }
                Err(Fault::Budget) => {
                    if !guard.live() {
                        return Err(Outcome::Cancelled);
                    }
                    job.day_fell_back = true;
                    early_path_mismatch(job)?;
                    release_bins(&mut job.scratch);
                    observe_csr(job);
                    let built = bin(&mut job.scratch, view, tris, plan, &mut job.day_csr, csr_limit_of(job.frozen_day.as_ref(), job.dusk_limit));
                    observe_csr(job);
                    built.map_err(Outcome::Rejected)?;
                }
                Err(f) => {
                    return Err(if guard.live() {
                        Outcome::Rejected(f)
                    } else {
                        Outcome::Cancelled
                    });
                }
            }
        }
        // R23: the binning frozen at `begin`, built HERE without the Solar
        // lock — only with a live ticket, the very same point stream (the
        // frozen tag: view, band height, address, length, snapshot) and
        // within budget (`bin` refuses with Budget). Any failure rejects the
        // job; nothing half-built is reused (the tag is set only on success).
        if job.need_bin {
            if !guard.live() {
                return Err(Outcome::Cancelled);
            }
            let tag = job.bin_tag;
            let same_source = same_view(&tag.view, view)
                && tag.rows == plan.strip_rows
                && tag.ptr == tris.as_ptr() as usize
                && tag.len == tris.len()
                && tag.snapshot == ticket.snapshot;
            if !same_source {
                return Err(Outcome::Rejected(Fault::Snapshot));
            }
            // Keep the CSR capacity for reuse; only the tag is invalidated.
            job.scratch.bins = None;
            // R25 (S1): observe after growth, also when binning failed.
            let built = bin(&mut job.scratch, view, tris, plan, &mut job.day_csr, csr_limit_of(job.frozen_day.as_ref(), job.dusk_limit));
            observe_csr(job);
            built.map_err(Outcome::Rejected)?;
            job.scratch.bins = Some(tag);
            job.need_bin = false;
        }
        // R24: the Exact state is now begun AFTER the Indexed source (S3 R23:
        // the source must outlive what is bound to it) — see below.
        let threads = plan.threads.clamp(1, 64).min(n);
        // R25 (S1 receipt): workers that will read the projection.
        job.proj_workers = if job.day.is_some() { threads } else { 0 };
        let window = plan.window.max(threads);
        let row_band = plan.strip_rows;
        // R16 (S2 R15 `raster_dusk_indexed`): one decision per job. The
        // dusk page path reads face ids straight from the binning (original
        // order, full point stream) — no gathered vertex copies, no quad
        // pass. Conditions exactly as S2 froze them; otherwise R15 path.
        // R23: ONE pre-plan (`indexed_route`) shared with the budget side
        // (`gather_free_for`) — the run-time facts (sun, projection actually
        // absent / not fallen back) are the only extra inputs here.
        let projection = job.day.is_some() || job.day_fell_back;
        let flags = if job.both_bounds { 3 } else { 2 };
        let quad_off = job.quad == Quad::Off;
        let sun_day = super::light07::day_of(view.s);
        let dusk_indexed = sun_day == Some(false)
            && indexed_route(false, flags, job.full, plan.fused, quad_off, projection);
        // R17 (S1/S3 R17 final): the ordinary full day build with BOTH
        // bounds (flags 3) from one face stream. flags 2 keeps the binning
        // gather (or the separate dayproj) as before.
        let day_indexed = sun_day == Some(true)
            && indexed_route(true, flags, job.full, plan.fused, quad_off, projection);
        // One gate per job. P2 proves the binning is this very point stream
        // (BinTag: view, band height, address, length, snapshot); S3
        // `Indexed::borrow` then checks the whole CSR ONCE (S2
        // `check_dusk_csr`) — P2 does not check again. Any failure refuses
        // the job; never a silent switch back to the gather path.
        let indexed = dusk_indexed || day_indexed;
        if indexed {
            let tag = BinTag {
                view: *view,
                rows: row_band,
                ptr: tris.as_ptr() as usize,
                len: tris.len(),
                snapshot: ticket.snapshot,
            };
            if !job.scratch.bins.as_ref().is_some_and(|b| b.same(&tag)) {
                return Err(Outcome::Rejected(Fault::Snapshot));
            }
        }
        // R28: what the workspace holds before any band grows it.
        // R29 (N07-R28-01): limits first; columns the job may not inherit
        // (over its approved split, or gather on an Indexed job) are released
        // BEFORE seeding — never borrowed at a zero budget.
        let (planes_limit, gather_limit) = job.work_limit.unwrap_or((u64::MAX, u64::MAX));
        if indexed || job.scratch.gather_bytes() > gather_limit {
            job.scratch.gather = Vec::new();
        }
        if job.scratch.planes_bytes() > planes_limit {
            job.scratch.planes = Vec::new();
        }
        let ws_planes0 = job.scratch.planes_bytes();
        let ws_gather0 = job.scratch.gather_bytes();
        let Scratch {
            band,
            start,
            list,
            gather,
            planes,
            ..
        } = &mut job.scratch;
        let (band, start, list) = (&*band, &*start, &*list);
        // S3 R17: borrow only the three immutable CSR columns; built before
        // any scratch vector is taken, so a refusal loses nothing.
        // R23 (S3 R22 `borrow_for`): S3 re-checks the same recipe facts
        // (full, actual DIR flags, fused, Quad, projection) besides the one
        // whole-table CSR check — the route is provable on both sides.
        let source = if indexed {
            Some(
                index::Indexed::borrow_for(
                    ticket, view, tris, row_band, band, start, list, job.full, flags,
                    plan.fused, quad_off, projection,
                )
                .map_err(Outcome::Rejected)?,
            )
        } else {
            None
        };
        let source = source.as_ref();
        // R18 (S3 R18 Writer): a full build holds ONE exclusive mutable DIR
        // and the real occupancy map for the whole build (built once, reused
        // across bands — no per-band table scan). Partial builds keep the
        // plain `&mut dir` for the R10 Exact path. Created before gather /
        // planes are taken, so a refusal loses no workspace. Workers never
        // capture `writer` / `local_dir`; only the single committer does.
        // R19: same-ticket proof before the Writer exists — the Direct
        // plan whose ledger the Writer will write through must carry this
        // job's ticket (Indexed / Writer / every band use the same one).
        if job.plan.as_deref().is_some_and(|pl| pl.layout_ticket() != ticket) {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        // R24 (S3 R23 `bind_target`): the real external plan of this job —
        // Direct: its S6 plan; Whole: the guard's Plan. No plan → refuse
        // (M2 passes `Arc<Plan>` as Live for Whole). Bound together with the
        // frozen source (Indexed borrow, None on the gather path) and the
        // job's ticket before the first band; a refusal ends the job and
        // `end` revokes (Whole `reject_build`, Direct checked discard).
        let bind_plan: &dirty::Plan = match job.plan.as_deref() {
            Some(pl) => pl,
            None => match job.live.local_plan() {
                Some(pl) => pl,
                None => return Err(Outcome::Rejected(Fault::Snapshot)),
            },
        };
        if bind_plan.layout_ticket() != ticket {
            return Err(Outcome::Rejected(Fault::Snapshot));
        }
        // R10 (S3 R10): one exact-commit state per partial job over the very
        // slices S6 authorised; a lazy placeholder for full builds. R24:
        // created after the source and bound BEFORE `&mut job.dir` is lent.
        let mut exact = if job.full {
            index::Exact::default()
        } else {
            let mut e = index::Exact::begin(ticket, &job.strips, &job.dir, job.ledger.is_some())
                .map_err(Outcome::Rejected)?;
            e.bind_target(bind_plan, source, &job.dir).map_err(Outcome::Rejected)?;
            e
        };
        if job.full {
            // R24: the exported-occupancy destination, allocated up front
            // (never after the build; an allocation failure is Budget).
            let cap = u32::try_from(job.pool_words / layout::PAGE_WORDS)
                .map_err(|_| Outcome::Rejected(Fault::Pool))?;
            let words = layout::claim_words(cap);
            job.claims.clear();
            job.claims
                .try_reserve_exact(words)
                .map_err(|_| Outcome::Rejected(Fault::Budget))?;
            job.claims.resize(words, 0);
            if cap == 16384 && job.ledger.is_none() && !job.runs && !job.cluster
                && job.work_limit.is_some() {
                if job.dirty.pages.capacity() != 0 || job.dirty.retired.capacity() != 0 {
                    return Err(Outcome::Rejected(Fault::Check));
                }
                job.dirty.pages.try_reserve_exact(cap as usize).map_err(|_| Outcome::Rejected(Fault::Budget))?;
                if job.dirty.pages.capacity() != cap as usize || job.claims.capacity() != words {
                    return Err(Outcome::Rejected(Fault::Budget));
                }
            }
        }
        let (mut writer, mut local_dir) = if job.full {
            let mut w = index::Writer::begin(ticket, &mut job.dir, &job.strips, job.ledger.is_some())
                .map_err(Outcome::Rejected)?;
            w.bind_target(bind_plan, source).map_err(Outcome::Rejected)?;
            (Some(w), None)
        } else {
            (None, Some(&mut job.dir))
        };
        if indexed {
            // Free the retained gather capacity for real (S2: only a freed
            // gather may leave the budget); workers keep empty lists.
            gather.clear();
            gather.shrink_to_fit();
        }
        gather.resize_with(gather.len().max(threads), Vec::new);
        let gathers = Mutex::new(std::mem::take(gather));
        let plane_pool = Mutex::new(std::mem::take(planes));
        let stop = AtomicBool::new(false);
        let next = AtomicUsize::new(0);
        let committed = Mutex::new(0usize);
        let wake = Condvar::new();
        let (tx, rx) = mpsc::channel::<Msg>();
        let strips = &job.strips;
        let pool = &mut job.pool;
        let ledger = &mut job.ledger;
        let dplan = job.plan.clone();
        let gpu = job.gpu.clone();
        let pool_words = job.pool_words;
        let dirty = &mut job.dirty;
        let (fused, min, quad) = (plan.fused, job.min, job.quad);
        let (runs, full, cluster) = (job.runs, job.full, job.cluster);
        let day = job.day.as_ref();
        let visits = &mut job.visits;
        // R10 (S6 R10): the Local the committer hands to S3 for each slice.
        let local = &mut job.local;
        let mut fatal: Option<Fault> = None;
        let mut cancelled = false;
        // R25 (S2 R24): one shared high-water counter per job.
        let dusk_total_cell = AtomicU64::new(0);
        // R28 (N07-R27-03): job-level workspace counters, seeded with what
        // the workspace already holds; gated limits from `arm_work_limits`.
        let planes_cell = AtomicU64::new(ws_planes0);
        let gather_cell = AtomicU64::new(ws_gather0);
        // R29 (N07-R28-02): current-holding counters (released blocks are
        // subtracted) plus separate high-water marks (fetch_max).
        let planes_peak = AtomicU64::new(ws_planes0);
        let gather_peak = AtomicU64::new(ws_gather0);
        let (planes_bytes, gather_bytes) = (&planes_cell, &gather_cell);
        let (planes_hw, gather_hw) = (&planes_peak, &gather_peak);
        let dusk_total = &dusk_total_cell;
        // R30: count of plain (unmetered) workers really instantiated.
        let plain_count_cell = AtomicU64::new(0);
        let plain_count = &plain_count_cell;
        // R27 (N07-R26-01): the same condition under which `raster` / S3
        // Indexed really use the dusk page scratch (and S2 prices it).
        let dusk_page = !plan.fused
            && lower::PAGE_DUSK
            // R28 (N07-R27-04): no STRIP_REUSE term — metering matches the
            // pricing condition (PAGE_DUSK, non-fused, dusk).
            && super::light07::day_of(view.s) == Some(false);
        std::thread::scope(|sc| {
            // Declared inside the scope so it drops BEFORE the implicit join.
            // A lost writer or a missing ordered strip must never strand a waiter.
            let _writer_wake = WakeOnUnwind(&committed, &stop, &wake);
            for _index in 0..threads {
                #[cfg(test)]
                if std::env::var("S07_FAULT").as_deref()==Ok("second") && _index==1 {
                    use std::time::{Duration, Instant};
                    let started=Instant::now();
                    while !WINDOW_TEST.load(Ordering::Acquire) && started.elapsed()<Duration::from_secs(10) {
                        std::thread::yield_now();
                    }
                    let reached=WINDOW_TEST.load(Ordering::Acquire);
                    eprintln!("S07_TEST injected second spawn; at_wait={reached}");
                    WINDOW_RELEASE.store(true,Ordering::Release);
                    fatal=Some(Fault::Budget);
                    break;
                }
                let tx = tx.clone();
                let (stop, next, committed, wake, plane_pool, gathers) =
                    (&stop, &next, &committed, &wake, &plane_pool, &gathers);
                let spawn = std::thread::Builder::new().stack_size(2 << 20).spawn_scoped(sc, move || {
                    let _worker_wake = WakeOnUnwind(committed, stop, wake);
                    // R9 (S2): one private dusk page scratch per worker
                    // thread, dropped when the thread exits.
                    // R25 (S2 R24): tracked worker — its high-water is added
                    // to the job total on drop, on every exit path.
                    // R27 (N07-R26-01): only a worker that really takes the
                    // dusk page path is metered (S2 tier price covers its
                    // fixed share); others use a plain, unmetered scratch.
                    let mut metered;
                    let mut plain;
                    let dusk: &mut lower::DuskScratch = if dusk_page {
                        metered = lower::DuskScratch::tracked(dusk_total);
                        &mut *metered
                    } else {
                        plain = lower::DuskScratch::default();
                        plain_count.fetch_add(1, Ordering::AcqRel);
                        &mut plain
                    };
                    let mut gather = gathers
                        .lock()
                        .map(|mut g| g.pop())
                        .ok()
                        .flatten()
                        .unwrap_or_default();
                    loop {
                        if stop.load(Ordering::Acquire) || !guard.live() {
                            break;
                        }
                        let i = next.fetch_add(1, Ordering::AcqRel);
                        if i >= strips.len() {
                            break;
                        }
                        if let Ok(mut c) = committed.lock() {
                            while i >= *c + window && !stop.load(Ordering::Acquire) {
                                #[cfg(test)]
                                if std::env::var("S07_FAULT").as_deref()==Ok("second") {
                                    WINDOW_TEST.store(true,Ordering::Release);
                                    while !WINDOW_RELEASE.load(Ordering::Acquire) {std::thread::yield_now();}
                                    std::thread::sleep(std::time::Duration::from_millis(12));
                                }
                                c = match wake.wait(c) {
                                    Ok(c) => c,
                                    Err(_) => return,
                                };
                            }
                        }
                        if stop.load(Ordering::Acquire) {
                            break;
                        }
                        #[cfg(test)]
                        if i == 0 && std::env::var("S07_FAULT").as_deref() == Ok("panic-worker") {
                            panic!("S07_TEST injected panic-worker");
                        }
                        let rect = strips[i];
                        gather.clear();
                        // R28 (N07-R27-03): every workspace growth is gated
                        // BEFORE it happens against the approved split and
                        // recorded after; a refused growth rejects the job.
                        let mut grow: Result<(), Fault> = Ok(());
                        // R7: with the S1 DayProjection the bin lists were
                        // not built for this job; never index them then.
                        if day.is_none() && !indexed {
                            let band = (rect.y0 / row_band) as usize;
                            let full = rect.x0 == 0 && rect.x1 == view.grid[0];
                            let ids = &list[start[band] as usize..start[band + 1] as usize];
                            let take = |t: u32| {
                                let p = &tris[3 * t as usize..3 * t as usize + 3];
                                full || touches_x(view, p, rect)
                            };
                            // Count first, reserve exactly, then copy.
                            let need = ids.iter().filter(|&&t| take(t)).count() * 3;
                            grow = gate_growth(&mut gather, need, 12, gather_bytes, gather_hw, gather_limit);
                            if grow.is_ok() {
                                for &t in ids {
                                    if take(t) {
                                        gather.extend_from_slice(
                                            &tris[3 * t as usize..3 * t as usize + 3],
                                        );
                                    }
                                }
                            }
                        }
                        let mut buf = plane_pool
                            .lock()
                            .map(|mut p| p.pop())
                            .ok()
                            .flatten()
                            .unwrap_or_default();
                        let len = rect.w() * rect.h();
                        let pages = rect.pages();
                        let floor_len = if min { pages.w() * pages.h() } else { 0 };
                        if grow.is_ok() {
                            grow = gate_planes(&mut buf, len, floor_len, planes_bytes, planes_hw, planes_limit);
                        }
                        if grow.is_ok() {
                            buf.0.resize(len, 0.0);
                            buf.1.resize(len, 0.0);
                            buf.2.resize(floor_len, f32::INFINITY);
                        }
                        let r = if let Err(f) = grow {
                            Err(f)
                        } else if let Some(dp) = day {
                            // Upper-only day planes from the shared read-only
                            // projection; lo is finite EMPTY[1] (S1 R6). All
                            // non-empty coarse blocks refined.
                            dp.raster_strip(
                                view,
                                ticket,
                                rect,
                                &mut buf.0,
                                &mut buf.1,
                                |_, _| true,
                                || guard.live(),
                            )
                        } else if let Some(src) = source {
                            // S3 R17: one method for every band — checked
                            // empty band, non-empty day (S1 both bounds) or
                            // dusk (S2 once); no worker-side emptiness test,
                            // no gather, no quad pass. Err refuses the job.
                            let (hi, lo, am) = (&mut buf.0, &mut buf.1, &mut buf.2);
                            let floor = if min { Some(am.as_mut_slice()) } else { None };
                            src.raster_strip(ticket, rect, hi, lo, floor, &mut *dusk)
                        } else if gather.is_empty() {
                            empty_planes(&mut buf, min)
                        } else {
                            match raster(view, &gather, rect, &mut buf, fused, min, &mut *dusk) {
                                Ok(mut v) => {
                                    quad_pass(quad, view, &gather, rect, &mut buf, &mut v).map(|()| v)
                                }
                                Err(f) => Err(f),
                            }
                        };
                        if tx.send((i, r, buf)).is_err() {
                            break;
                        }
                    }
                    if let Ok(mut g) = gathers.lock() {
                        g.push(gather);
                    }
                });
                if spawn.is_err() {
                    fatal = Some(Fault::Budget);
                    break; // always stop and join through the common exit below
                }
            }
            drop(tx);
            // Single writer in fixed strip order → deterministic DIR/POOL bytes.
            let mut held: BTreeMap<usize, (Result<[u64; 2], Fault>, Planes)> = BTreeMap::new();
            let mut k = 0usize;
            while k < n && fatal.is_none() {
                if !guard.live() {
                    cancelled = true;
                    break;
                }
                let Some((r, buf)) = held.remove(&k) else {
                    match rx.recv() {
                        Ok((i, r, buf)) => {
                            held.insert(i, (r, buf));
                        }
                        // All workers left: only on a dead grant or poison.
                        Err(_) => cancelled = true,
                    }
                    if cancelled {
                        break;
                    }
                    continue;
                };
                #[cfg(test)]
                if k == 0 && std::env::var("S07_FAULT").as_deref() == Ok("panic-committer") {
                    panic!("S07_TEST injected panic-committer");
                }
                #[cfg(test)]
                if k==0 && std::env::var("S07_FAULT").as_deref()==Ok("reject") {
                    eprintln!("S07_TEST injected early stripe rejection");
                    fatal=Some(Fault::Budget);
                    break;
                }
                match r {
                    Ok(v) => {
                        // N07-09: one budget per direction and face.
                        let up = visits[0].checked_add(v[0]);
                        let lo = visits[1].checked_add(v[1]);
                        match (up, lo) {
                            (Some(a), Some(b))
                                if a <= DIRECTION_BUDGET && b <= DIRECTION_BUDGET =>
                            {
                                *visits = [a, b];
                                // Single writer: Whole commits into the CPU
                                // mirror; Direct writes STAGING pages via the
                                // S6 ledger straight into the GPU POOL.
                                let done = match (
                                    pool.as_mut(),
                                    ledger.as_mut(),
                                    dplan.as_deref(),
                                    gpu.as_deref(),
                                ) {
                                    // R10 partial builds: S3 exact commits,
                                    // each slice submitted by S3 through the
                                    // S6 Local (registration + write in one
                                    // place; P2 does not register again).
                                    (Some(p), _, _, _) if !full => {
                                        match (local.as_mut(), local_dir.as_deref_mut()) {
                                            (Some(lc), Some(d)) => commit_exact(
                                                &mut exact, lc, ticket, strips[k], &buf, min, d,
                                                p, policy, dirty,
                                            ),
                                            _ => Err(Fault::Snapshot),
                                        }
                                    }
                                    (None, Some(l), Some(pl), Some(g)) if !full => {
                                        match (local.as_mut(), local_dir.as_deref_mut()) {
                                            (Some(lc), Some(d)) => commit_direct_exact(
                                                &mut exact, lc, strips[k], &buf, min, d,
                                                pool_words, policy, dirty, l, pl, g,
                                            ),
                                            _ => Err(Fault::Snapshot),
                                        }
                                    }
                                    // R18 full builds: the S3 Writer of this
                                    // build (2×2 → runs → single pages inside
                                    // S3, same order as R8 / R6).
                                    (Some(p), _, _, _) => match writer.as_mut() {
                                        Some(w) => commit_full_whole(
                                            w, ticket, strips[k], &buf, min, p, policy, dirty,
                                            runs, cluster,
                                        ),
                                        None => Err(Fault::Snapshot),
                                    },
                                    (None, Some(l), Some(pl), Some(g)) => match writer.as_mut() {
                                        Some(w) => commit_full_direct(
                                            w, strips[k], &buf, min, pool_words, policy, dirty,
                                            l, pl, g, runs, cluster,
                                        ),
                                        None => Err(Fault::Snapshot),
                                    },
                                    _ => Err(Fault::Pool),
                                };
                                if let Err(f) = done {
                                    fatal = Some(f);
                                }
                            }
                            _ => fatal = Some(Fault::Budget),
                        }
                    }
                    // S3 R2: any raster error (Budget above all) rejects
                    // the whole direction candidate; never commit around it.
                    Err(f) => fatal = Some(f),
                }
                if let Ok(mut p) = plane_pool.lock() {
                    p.push(buf);
                }
                if fatal.is_some() {
                    break;
                }
                k += 1;
                if let Ok(mut c) = committed.lock() {
                    *c = k;
                }
                wake.notify_all();
            }
            stop_and_wake(&committed, &stop, &wake);
            if let Ok(mut p) = plane_pool.lock() {
                for (_, (_, buf)) in std::mem::take(&mut held) {
                    p.push(buf);
                }
            }
        });
        while let Ok((_, _, buf)) = rx.try_recv() {
            if let Ok(mut p) = plane_pool.lock() {
                p.push(buf);
            }
        }
        *planes = plane_pool.into_inner().unwrap_or_default();
        // R25 (S2): every worker has dropped by now (scope joined).
        job.dusk_peak = dusk_total_cell.load(Ordering::Acquire);
        // R28 (N07-R27-03): workspace high-waters (counters only grow).
        job.planes_peak = planes_peak.load(Ordering::Acquire);
        job.gather_peak = gather_peak.load(Ordering::Acquire);
        // R30 (N07-R29-04): plain workers actually built (measured).
        job.plain_workers = plain_count.load(Ordering::Acquire);
        *gather = gathers.into_inner().unwrap_or_default();
        match (cancelled || !guard.live(), fatal) {
            (true, _) => Err(Outcome::Cancelled),
            (false, Some(f)) => Err(Outcome::Rejected(f)),
            // R10 (S3 R10): a partial job is complete only after S3's own
            // seal (every slice committed once, in order); `end` then seals
            // the S6 Local. Full builds' placeholder is never finished.
            // R11 (S6/S3 R11): the one Exact goes to the same-ticket
            // `Local::finish_exact`, which checks `matches_local` (original
            // run count) and calls `exact.finish()` once; never directly.
            // Failure arms above drop `exact` unfinished (S3: stopped).
            // R22 (N07-R11-12): the non-empty exit re-checks the grant too.
            (false, None) if !full && !job.live.live() => Err(Outcome::Cancelled),
            (false, None) if !full => match (local.as_mut(), local_dir.as_deref()) {
                (Some(lc), Some(d)) => lc.finish_exact(d, exact).map_err(Outcome::Rejected),
                _ => Err(Outcome::Rejected(Fault::Snapshot)),
            },
            // R18 (S3 R18): a full build is complete only when its Writer
            // seals the whole table (no cancellation, no error, guard and
            // grant still live). Every other exit just drops the Writer —
            // the DIR stays private, nothing is staged, the map dies here.
            (false, None) => match writer.take() {
                Some(w) if job.live.live() => {
                    // R24 (S3 R23 `finish_into`): the writer's REAL occupancy
                    // map goes into this job's own exactly-sized buffer
                    // (zeroed by S3 on failure); `end` validates with it.
                    if !runs && !cluster && job.work_limit.is_some() {
                        job.inline_bytes = w.measured_inline();
                    }
                    let seal = w.finish_into(&mut job.claims).map_err(Outcome::Rejected)?;
                    job.full_seal = Some(seal);
                    Ok(())
                }
                Some(_) => Err(Outcome::Cancelled),
                None => Err(Outcome::Rejected(Fault::Snapshot)),
            },
        }
    }
}

/// R23: the single, provable pre-plan for the gather-free S3 Indexed path,
/// shared by the budget side (`Solar::gather_free_for`) and `Job::run`
/// (which adds only the sun direction and the projection actually absent).
/// S3 `Indexed::borrow_for` re-checks the same recipe. Day: both bounds
/// (flags 3), full build. Dusk: PAGE_DUSK + STRIP_REUSE. Both: non-fused,
/// Quad::Off, no projection (none started, none fallen back).
fn indexed_route(day: bool, flags: u32, full: bool, fused: bool, quad_off: bool, projection: bool) -> bool {
    let common = !fused && quad_off && !projection;
    if day {
        common && flags == 3 && full
    } else {
        // R25 (S2 R24): the dusk route also needs a legal DIR (flags 2 / 3).
        common && (flags == 2 || flags == 3) && lower::PAGE_DUSK && lower::STRIP_REUSE
    }
}

/// R29 (J07-R28-01): every approved limit of one ticket, armed at once.
pub struct BudgetArm {
    /// Day: S1 `freeze_day` → `admitted_with_plain` result for this job.
    pub frozen_day: Option<upper::FrozenDay>,
    /// Dusk: (dusk worker peak, CSR bytes).
    pub dusk: Option<(u64, u64)>,
    /// Approved planes / gather split (gather may be 0 when Indexed).
    pub planes: u64,
    pub gather: u64,
}

/// R24 (M2, no Solar): recipe facts for the gather-free route.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RouteAsk {
    pub flags: u32,
    pub full: bool,
    pub fused: bool,
    pub quad_off: bool,
    /// A projection is configured or has fallen back (either forbids it).
    pub projection: bool,
}

/// R24 (M2): per direction, for the ACTUAL recipe, without a Solar — the
/// same pre-plan `Job::run` and S3 `borrow_for` use. True only when that
/// direction certainly makes no gather copy; the conservative entries
/// (`Solar::gather_free*`, `SplitOpts.dusk_indexed = false`) stay.
pub fn gather_free_route(ask: &RouteAsk, day: bool) -> bool {
    indexed_route(day, ask.flags, ask.full, ask.fused, ask.quad_off, ask.projection)
}

/// R25 (M2, same signatures old and new): the only way M2 should set
/// `SplitOpts.dusk_indexed = true` — for THIS direction and the ACTUAL
/// recipe, proven by the same pre-plan run / S3 use; otherwise false (the
/// gather reservation stays). After the build, check `last_charge()`:
/// a run that refused the indexed gate rejects the job (never re-gathers),
/// so a granted saving can only be used by a run that actually took it.
pub fn split_opts_for(ask: &RouteAsk, day: bool, low_memory: bool, batched: bool) -> SplitOpts {
    SplitOpts {
        low_memory,
        batched,
        dusk_indexed: gather_free_route(ask, day),
    }
}

/// R25 (S1 `DayCsrCharge::observe`): the binning CSR's real capacities
/// (band / start / list, 4 B each; no separate fill buffer here → 0) at
/// every growth and release in this job. A refusal is sticky inside S1
/// and makes the end-of-job receipt fail (charged as over, never as fit).
fn observe_csr<K>(job: &mut Job<K>) {
    // R26: `capture` (storage observed), never `observe(.., 0)` alone.
    let s = &job.scratch;
    let _ = job.day_csr.capture(&s.band, &s.start, &s.list);
}


/// R22 (N07-R8-02 / R10-06 / R14-07): the projection already fell back
/// (its cache was dropped first). When the registered path carries the
/// dayproj bit, the actual path can no longer match — refuse NOW with the
/// actual bits instead of binning, rastering and writing pages that `end`
/// would throw away. M2 then re-admits under a new ticket.
fn early_path_mismatch<K>(job: &Job<K>) -> Result<(), Outcome> {
    let actual = job.requested & !(1 << 3);
    if actual != job.registered {
        return Err(Outcome::PathMismatch {
            requested: job.registered,
            actual,
        });
    }
    Ok(())
}

/// R14: give the binning CSR's storage back (not only its length); the
/// tag goes with it, so nothing can reuse an emptied binning.
fn release_bins(s: &mut Scratch) {
    s.bins = None;
    s.band = Vec::new();
    s.start = Vec::new();
    s.list = Vec::new();
}

/// R14 low-memory switch: also give back strip planes and gather lists
/// between builds (and the binning unless its reuse is on).
fn release_transient(s: &mut Scratch, keep_bins: bool) {
    s.planes = Vec::new();
    s.gather = Vec::new();
    if !keep_bins {
        release_bins(s);
    }
}

/// R29 (N07-R28-02): gate one workspace growth BEFORE it happens. Plane /
/// gather contents are discardable at this point (cleared / rewritten), so
/// the old block is released first — no old + new coexistence. The net
/// increase is reserved atomically against the approved split (rolled back
/// and refused over it, nothing allocated); after the exact reservation the
/// allocator's real capacity is charged, and an overshoot past the split
/// stops the job at once. `cur` = bytes held now, `hw` = high-water.
fn gate_growth<T>(
    v: &mut Vec<T>,
    target: usize,
    elem: u64,
    cur: &AtomicU64,
    hw: &AtomicU64,
    limit: u64,
) -> Result<(), Fault> {
    let old = v.capacity();
    if target <= old {
        return Ok(());
    }
    let old_bytes = (old as u64).saturating_mul(elem);
    let want = (target as u64).checked_mul(elem).ok_or(Fault::Size)?;
    let net = want - old_bytes;
    let before = cur.fetch_add(net, Ordering::AcqRel);
    match before.checked_add(net) {
        Some(t) if t <= limit => {
            hw.fetch_max(t, Ordering::AcqRel);
        }
        _ => {
            cur.fetch_sub(net, Ordering::AcqRel);
            return Err(Fault::Budget);
        }
    }
    *v = Vec::new();
    if v.try_reserve_exact(target).is_err() {
        cur.fetch_sub(want, Ordering::AcqRel);
        return Err(Fault::Budget);
    }
    let extra = (v.capacity() as u64).saturating_mul(elem).saturating_sub(want);
    if extra != 0 {
        let t = cur.fetch_add(extra, Ordering::AcqRel).saturating_add(extra);
        hw.fetch_max(t, Ordering::AcqRel);
        if t > limit {
            return Err(Fault::Budget);
        }
    }
    Ok(())
}

/// R29: the three strip planes of one band (hi, lo: `len`; all_min:
/// `floor_len`), each through `gate_growth` (4 B per element).
fn gate_planes(
    buf: &mut Planes,
    len: usize,
    floor_len: usize,
    cur: &AtomicU64,
    hw: &AtomicU64,
    limit: u64,
) -> Result<(), Fault> {
    gate_growth(&mut buf.0, len, 4, cur, hw, limit)?;
    gate_growth(&mut buf.1, len, 4, cur, hw, limit)?;
    gate_growth(&mut buf.2, floor_len, 4, cur, hw, limit)
}

/// R27 (N07-R26-05): the approved CSR bound of this job — the day's frozen
/// `csr_bound`, else the dusk limit armed for this ticket; None = no budget.
fn csr_limit_of(frozen: Option<&upper::FrozenDay>, dusk: Option<(u64, u64)>) -> Option<u64> {
    frozen.map(|f| f.csr_bound()).or(dusk.map(|(_, c)| c))
}
/// R29 (N07-R28-02): BEFORE a CSR allocation — the three columns held now
/// plus the new request must fit the approved bound; nothing is allocated
/// on refusal (4 B per element in every column and the fill copy).
fn csr_admit(s: &Scratch, extra: usize, limit: Option<u64>) -> Result<(), Fault> {
    let held = (s.band.capacity() + s.start.capacity() + s.list.capacity()) as u64 * 4;
    let total = held.saturating_add(extra as u64);
    if limit.is_some_and(|l| total > l) {
        return Err(Fault::Budget);
    }
    Ok(())
}


/// R26 (N07-R25-01, S1 `DayCsrCharge::capture`): one sample at entry and
/// after EVERY single-column growth / release, and an `observe` with the
/// live fill copy while it exists — never a single snapshot outside.
fn csr_sample(csr: &mut upper::DayCsrCharge, s: &Scratch, limit: Option<u64>) -> Result<(), Fault> {
    csr.capture(&s.band, &s.start, &s.list)?;
    // R27 (N07-R26-05): over the approved CSR bound → stop NOW, before
    // any further scatter or dispatch (the high-water stays recorded).
    if limit.is_some_and(|l| csr.peak() > l) {
        return Err(Fault::Budget);
    }
    Ok(())
}

fn bin(
    s: &mut Scratch,
    view: &View,
    tris: &[V],
    plan: &Plan,
    csr: &mut upper::DayCsrCharge,
    limit: Option<u64>,
) -> Result<(), Fault> {
    csr_sample(csr, s, limit)?;
    let n = tris.len() / 3;
    let bands = view.grid[1].div_ceil(plan.strip_rows) as usize;
    if bands >= u16::MAX as usize || n > u32::MAX as usize {
        return Err(Fault::Size);
    }
    // R29 (N07-R28-02): release first (no old + new coexistence), admit,
    // then allocate exactly.
    s.band = Vec::new();
    csr_sample(csr, s, limit)?;
    csr_admit(s, n.saturating_mul(4), limit)?;
    let grown = s.band.try_reserve_exact(n);
    csr_sample(csr, s, limit)?;
    grown.map_err(|_| Fault::Budget)?;
    s.band.resize(n, [1, 0]);
    csr_sample(csr, s, limit)?;
    let threads = plan.threads.clamp(1, 64);
    let chunk = n.div_ceil(threads).max(1);
    let bad = AtomicBool::new(false);
    let mut spawn_failed = false;
    let rows = plan.strip_rows as f64;
    std::thread::scope(|sc| {
        for (c, out) in s.band.chunks_mut(chunk).enumerate() {
            #[cfg(test)]
            if c==1 && std::env::var("S07_FAULT").as_deref()==Ok("bin") {
                eprintln!("S07_TEST injected bin spawn");
                spawn_failed=true;
                break;
            }
            let bad = &bad;
            if std::thread::Builder::new().stack_size(2 << 20).spawn_scoped(sc, move || {
                #[cfg(test)]
                if c == 0 && std::env::var("S07_FAULT").as_deref() == Ok("panic-bin") {
                    panic!("S07_TEST injected panic-bin");
                }
                let base = c * chunk;
                for (j, o) in out.iter_mut().enumerate() {
                    let p = &tris[3 * (base + j)..3 * (base + j) + 3];
                    if !p
                        .iter()
                        .flatten()
                        .all(|x| x.is_finite() && x.abs() <= DOMAIN)
                    {
                        bad.store(true, Ordering::Relaxed);
                        return;
                    }
                    *o = band_range(view, p, rows);
                }
            }).is_err() {
                spawn_failed = true;
                break;
            }
        }
    });
    if spawn_failed {return Err(Fault::Budget);}
    if bad.load(Ordering::Relaxed) {
        return Err(Fault::NonFinite);
    }
    s.start = Vec::new();
    csr_sample(csr, s, limit)?;
    csr_admit(s, (bands + 1).saturating_mul(4), limit)?;
    // R27 (N07-R26-05): fallible growth, sampled before it is used.
    let grown = s.start.try_reserve_exact(bands + 1);
    csr_sample(csr, s, limit)?;
    grown.map_err(|_| Fault::Budget)?;
    s.start.resize(bands + 1, 0);
    csr_sample(csr, s, limit)?;
    for b in &s.band {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                let c = &mut s.start[k as usize + 1];
                *c = c.checked_add(1).ok_or(Fault::Budget)?;
            }
        }
    }
    for k in 0..bands {
        s.start[k + 1] = s.start[k + 1]
            .checked_add(s.start[k])
            .ok_or(Fault::Budget)?;
    }
    let total = s.start[bands] as usize;
    // R29 (N07-R28-02): discardable — release first, admit the new
    // request against the approved CSR bound, only then allocate.
    s.list = Vec::new();
    csr_sample(csr, s, limit)?;
    csr_admit(s, total.saturating_mul(4), limit)?;
    let grown = s.list.try_reserve_exact(total);
    csr_sample(csr, s, limit)?;
    grown.map_err(|_| Fault::Budget)?;
    s.list.resize(total, 0);
    csr_sample(csr, s, limit)?;
    // R27 (N07-R26-05): the fill cursor copy is a fallible, sampled
    // allocation (4 B per band), refused over the approved bound.
    csr_admit(s, bands.saturating_mul(4), limit)?;
    let mut fill: Vec<u32> = Vec::new();
    fill.try_reserve_exact(bands).map_err(|_| Fault::Budget)?;
    fill.extend_from_slice(&s.start[..bands]);
    // The fill cursor copy coexists with the three columns.
    csr.observe(
        [s.band.capacity(), s.start.capacity(), s.list.capacity()],
        fill.capacity(),
    )?;
    if limit.is_some_and(|l| csr.peak() > l) {
        return Err(Fault::Budget);
    }
    for (t, b) in s.band.iter().enumerate() {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                let f = &mut fill[k as usize];
                s.list[*f as usize] = t as u32;
                *f += 1;
            }
        }
    }
    drop(fill);
    // Fill released: back to the three columns only.
    csr_sample(csr, s, limit)?;
    Ok(())
}

/// Band range [lo, hi] of one triangle, or [1, 0] when it misses the grid.
fn band_range(view: &View, p: &[V], rows: f64) -> [u16; 2] {
    let [w, h] = view.grid;
    let rx = BIN_PAD / view.dx + 1.0;
    let ry = BIN_PAD / view.dy + 1.0;
    let q = [view.project(p[0]), view.project(p[1]), view.project(p[2])];
    let (mut x0, mut x1, mut y0, mut y1) = (
        f64::INFINITY,
        f64::NEG_INFINITY,
        f64::INFINITY,
        f64::NEG_INFINITY,
    );
    for a in q {
        x0 = x0.min(a[0]);
        x1 = x1.max(a[0]);
        y0 = y0.min(a[1]);
        y1 = y1.max(a[1]);
    }
    if !(x1 + rx >= 0.0 && x0 - rx < w as f64 && y1 + ry >= 0.0 && y0 - ry < h as f64) {
        return [1, 0];
    }
    let r0 = (y0 - ry).floor().max(0.0);
    let r1 = (y1 + ry).floor().min(h as f64 - 1.0);
    [(r0 / rows) as u16, (r1 / rows) as u16]
}

/// Same margin as `band_range`, against the rect's x span.
fn touches_x(view: &View, p: &[V], rect: Rect) -> bool {
    let rx = BIN_PAD / view.dx + 1.0;
    let xs = [
        view.project(p[0])[0],
        view.project(p[1])[0],
        view.project(p[2])[0],
    ];
    let lo = xs[0].min(xs[1]).min(xs[2]);
    let hi = xs[0].max(xs[1]).max(xs[2]);
    hi + rx >= rect.x0 as f64 && lo - rx < rect.x1 as f64
}

/// S6 coarse ids → page-aligned rects per strip band. `gap` None: one x
/// span per band (R1). Some(g): dirty column runs merged across gaps <= g
/// (JC-01 trial). Either way each rect is a full recompute from the
/// complete caster set, so clean cells inside it reproduce their values.
/// R9: no longer used for writes (S6 exact slices replace it; widening
/// would rewrite unauthorised pages). Kept for reference only.
#[allow(dead_code)]
fn dirty_strips(ids: &[u32], cw: u32, ch: u32, rows: u32, gap: Option<u32>) -> Option<Vec<Rect>> {
    let per = rows / PAGE_SIDE;
    if per == 0 {
        return None;
    }
    let bands = ch.div_ceil(per) as usize;
    let mut cols: Vec<Vec<u32>> = vec![Vec::new(); bands];
    for &ci in ids {
        if ci >= cw.checked_mul(ch)? {
            return None;
        }
        cols[(ci / cw / per) as usize].push(ci % cw);
    }
    let mut out = Vec::new();
    for (b, c) in cols.iter_mut().enumerate() {
        if c.is_empty() {
            continue;
        }
        c.sort_unstable();
        c.dedup();
        let y0 = b as u32 * rows;
        let y1 = ((b as u32 + 1) * rows).min(ch * PAGE_SIDE);
        let mut push = |a: u32, z: u32| {
            out.push(Rect {
                x0: a * PAGE_SIDE,
                x1: z * PAGE_SIDE,
                y0,
                y1,
            })
        };
        match gap {
            None => push(c[0], c[c.len() - 1] + 1),
            Some(g) => {
                let (mut a, mut z) = (c[0], c[0] + 1);
                for &x in &c[1..] {
                    if x <= z.saturating_add(g) {
                        z = x + 1;
                    } else {
                        push(a, z);
                        a = x;
                        z = x + 1;
                    }
                }
                push(a, z);
            }
        }
    }
    Some(out)
}

/// Stable: nearest strip to the camera row first, ties by original order.
fn prioritise(mut strips: Vec<Rect>, focus: Option<u32>) -> Vec<Rect> {
    if let Some(f) = focus {
        strips.sort_by_key(|r| ((r.y0 + r.y1) / 2).abs_diff(f));
    }
    strips
}


#[cfg(test)]
static WINDOW_TEST: AtomicBool = AtomicBool::new(false);
#[cfg(test)]
static WINDOW_RELEASE: AtomicBool = AtomicBool::new(false);

/// Do not stop siblings on ordinary worker exit. Propagate a panic to all
/// peers while the channel and condition variable are still alive.
struct WakeOnUnwind<'a>(&'a Mutex<usize>, &'a AtomicBool, &'a Condvar);
impl Drop for WakeOnUnwind<'_> {
    fn drop(&mut self) {
        if std::thread::panicking() {
            stop_and_wake(self.0, self.1, self.2);
        }
    }
}

/// Synchronize every stop with the wait predicate, even when spawning fails.
/// A waiter taking the lock later sees stop, while one about to sleep releases
/// this lock atomically with wait before the notifier can acquire it.
fn stop_and_wake(committed: &Mutex<usize>, stop: &AtomicBool, wake: &Condvar) {
    {
        let _guard = committed.lock().unwrap_or_else(|e| e.into_inner());
        stop.store(true, Ordering::Release);
    }
    wake.notify_all();
}
