//! 07/M2 R4 host side of the solar219 certificate. Dev copy only, never the
//! public package. Static source: not compiled, not run. R3msl adds the
//! generation-coded fallback reason (JM-R2-03) to the frozen per-frame choice.
//!
//! M2 only aggregates; every step belongs to its owner:
//!   S6 `new_snapshot` / `Tracker::begin[_with_columns]` (epoch issued by S6,
//!   input 0) -> P2 `Solar::build` (S1/S2/S3 strips, budget, bounded scratch)
//!   -> P2 `activate(verify = S6 publish)` -> per frame: P2 `acquire(serial)`
//!   + S6 `route` + `checked_binding` -> one frozen `Frame07` for every pass
//!   -> P2 `complete(serial)` once the command buffer is done or abandoned.
//! M2 has no stamp counter, never reads GPU memory back and never derives a
//! stamp from the table (JC-02, N07-01..03, N07-R2-08).
//!
//! Impact boundary: only the single `city_query` inside `town_sun` (city sun
//! direct visibility) of the hardware / daylight / clear_dusk libraries. Tree
//! shadow, sky, ambient, bounce, lamps, fire, explosions, lightning, moving
//! lights and every other ray query keep their own paths. Main view, mirror,
//! reflection probes, off-screen receivers and shadow receivers read one
//! {AS, blocks, DIR, POOL} generation: the pair is owned by the `Trace` that
//! owns the AS, built from the same immutable point stream (cross-block and
//! off-screen casters included) inside the same `Scene::build`, activated
//! before the first frame and selected once per command buffer.
//!
//! Fallbacks to the original hardware query (same image): mode off, lab218 arm
//! not A, RT unavailable, any S6 / P2 refusal, activation-time binding None
//! (no pair, original library), variant compile failure (original library),
//! per frame: P2 not certified, capacity mismatch, S6 route not UseTable or
//! checked_binding None, sun not bit-equal, sun.w / optics.x / sun.y failing
//! the bit gates, revoked.
use super::dirty::{self, Frame, Inputs, Inventory, Key, Projection, Resource, Route, Tracker};
use super::layout::{self, Policy, View, FLAG_LOWER, FLAG_UPPER, V};
use super::m2core::{self as core, Bound, Config, Control, Env, Lib, Run, Source};
use super::m2core::{CONTROL_SLOT, DAY, DIR_SLOT, DUSK, POOL_SLOT};
use super::upload::{self, Activate, GpuMem, Grant, Live, Outcome, Scope, SharedScratch, Solar};
use metal::{Buffer, BufferRef, CommandBuffer, CommandBufferRef, DeviceRef, MTLCommandBufferStatus};
use metal::RenderCommandEncoderRef;
use std::cell::Cell;
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, OnceLock};

/// P1 suggested cap per profile (8.25 MiB); pages beyond it keep coarse bounds only.
const PAGE_CAP: u32 = 16384;
/// Build recipe identity for S6 `Inputs::algorithm`: P2 strips over S1/S2/S3,
/// tier "1" grids. Columns, fused projection and the dusk grid are mixed in.
const ALGORITHM: u64 = 0x0007_0219_0003_0000;
const _: () = assert!(
    core::COL_NEAR == layout::COL_NEAR
        && core::COL_AUX_EMPTY == layout::COL_AUX_EMPTY
        && core::COL_AUX_COVER == layout::COL_AUX_COVER
        && core::COL_SUPER == layout::COL_SUPER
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
    let (m, c, a, s, f, n) = (
        get("SKYARC_SOLAR07"),
        get("SKYARC_SOLAR07_COLUMNS"),
        get("SKYARC_SOLAR07_ACTIVE"),
        get("SKYARC_SOLAR07_SHARE"),
        get("SKYARC_SOLAR07_FUSED"),
        get("SKYARC_SOLAR07_ANISO"),
    );
    let env = Env {
        mode: m.as_deref(),
        columns: c.as_deref(),
        active: a.as_deref(),
        share: s.as_deref(),
        fused: f.as_deref(),
        aniso: n.as_deref(),
    };
    let cfg = *CONFIG.get_or_init(|| Config::from_args(args, &env, arm_a));
    if cfg != Config::default() {
        eprintln!("SkyArc 07 solar219 {cfg:?}");
    }
}
fn config() -> Config {
    CONFIG.get().copied().unwrap_or_default()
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

/// Why a frame uses the table or the original query. Fallbacks are recorded
/// with the generation (snapshot, epoch) they belong to (JM-R2-03: only a
/// generation-coded fallback; a frame never mixes two decisions).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Reason {
    Table,
    NoLivePair,
    NotCertified,
    Capacity,
    Route(Route),
    Refused,
    Gate,
    /// cancel / invalidate_before was called for this Slot.
    Revoked,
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

/// S6 checked_binding memo: valid while the bound ticket and both real
/// lengths are unchanged and the tracker was not touched (reset on revoke).
type Memo = (layout::Ticket, u32, u32, Option<[u32; 4]>);

struct Pair {
    period: u32,
    sun: [u32; 3],
    key: Key,
    frame: Frame,
    solar: Solar<Mem, Key>,
    tracker: Tracker,
    /// Activation-time real pair: bound with flags 0 if acquire ever fails.
    dir: Buffer,
    pool: Buffer,
    memo: Option<Memo>,
}

struct Inner {
    pairs: Vec<Pair>,
    /// Registered command buffers, oldest first; None = abandoned (no drawable).
    inflight: VecDeque<(u64, Option<CommandBuffer>)>,
    serial: u64,
    current: Option<Frame07>,
    /// Last logged (reason, stamp): transitions only, never per frame.
    last: Option<(Reason, [u32; 2])>,
}

/// One per `Trace`, i.e. per immutable city AS.
pub(crate) struct Slot {
    inner: Mutex<Inner>,
    mask: u32,
    revoked: AtomicBool,
}

impl Slot {
    fn lock(&self) -> MutexGuard<'_, Inner> {
        // A poisoned lock still holds consistent bookkeeping; never drop a binding.
        self.inner.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// `points` is the freshly concatenated shared vertex buffer that the city
    /// AS is built from next, `total` triangles in AS primitive order.
    pub(crate) fn build(d: &DeviceRef, points: &BufferRef, total: usize) -> Slot {
        let empty = |pairs: Vec<Pair>| {
            let mask = pairs.iter().fold(0, |a, p| a | p.period);
            Slot {
                inner: Mutex::new(Inner { pairs, inflight: VecDeque::new(), serial: 0, current: None, last: None }),
                mask,
                revoked: AtomicBool::new(false),
            }
        };
        let cfg = config();
        if cfg.mode == core::Mode::Off {
            return empty(Vec::new());
        }
        let Some(bytes) = total.checked_mul(36) else {
            return empty(Vec::new());
        };
        if total == 0 || points.length() != bytes as u64 || points.contents().is_null() {
            eprintln!("SkyArc 07 table skipped: point buffer does not match the AS input");
            return empty(Vec::new());
        }
        // One scene snapshot from S6 for this Scene::build, shared by day/dusk.
        let snapshot = match dirty::new_snapshot() {
            Ok(s) => s,
            Err(e) => {
                eprintln!("SkyArc 07 no snapshot ({e:?}), original hardware RT");
                return empty(Vec::new());
            }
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
            match build_pair(d, tris, period, time.sun().to_array(), snapshot, &cfg, shared.clone()) {
                Ok(p) => {
                    eprintln!("SkyArc 07 {time:?} active snapshot={snapshot} in {:?}", start.elapsed());
                    pairs.push(p);
                }
                Err(e) => eprintln!("SkyArc 07 {time:?} table unavailable, original hardware RT: {e}"),
            }
        }
        empty(pairs)
    }

    /// Periods with an activated pair accepted by S6 (variant libraries gate).
    pub(crate) fn mask(&self) -> u32 {
        self.mask
    }

    /// Map switch, background, device / resource / GPU submission error (S6 R4:
    /// `tracker.cancel()`). Flags drop to 0 from the next frame; the frame
    /// already frozen keeps its value, so no command buffer mixes two
    /// decisions. Re-activation needs a new scene build (not in R4).
    pub(crate) fn cancel(&self, why: &str) {
        let first = !self.revoked.swap(true, Ordering::AcqRel);
        let mut s = self.lock();
        for p in &mut s.pairs {
            p.tracker.cancel();
            p.memo = None;
        }
        release(&mut s);
        if first && !s.pairs.is_empty() {
            eprintln!("SkyArc 07 cancelled ({why}); original hardware RT until the next scene build");
        }
    }

    /// Inter-frame edit: a confirmed new scene number whose inputs are not
    /// complete yet (S6 R4 `invalidate_before`). New bindings of the old scene
    /// are refused from the next frame; encoded frames stay physically valid
    /// (P2 last-use protection). No caller in 218 (no editor path).
    #[allow(dead_code)]
    pub(crate) fn invalidate_before(&self, snapshot: u32) {
        self.revoked.store(true, Ordering::Release);
        let mut s = self.lock();
        for p in &mut s.pairs {
            if let Err(e) = p.tracker.invalidate_before(snapshot) {
                eprintln!("SkyArc 07 invalidate_before({snapshot}) refused: {e:?}");
            }
            p.memo = None;
        }
    }

    /// Completion-side reclamation outside frame begin: called from every
    /// `Renderer::poll`, so intermittent (map idle) drawing still retires the
    /// last committed frames (N07-R3-04).
    pub(crate) fn poll(&self) {
        let mut s = self.lock();
        release(&mut s);
    }

    /// Once per command buffer, after `u` is final and before the first pass.
    pub(crate) fn begin(&self, sun: &[f32; 4], optics: f32, cmd: &CommandBufferRef) {
        let mut guard = self.lock();
        let s = &mut *guard;
        release(s);
        if s.pairs.is_empty() {
            s.current = None;
            return;
        }
        s.serial += 1;
        let serial = s.serial;
        s.inflight.push_back((serial, Some(cmd.to_owned())));
        let revoked = self.revoked.load(Ordering::Acquire);
        let mode = config().mode;
        let Some(i) = core::choose(s.pairs.iter().map(|p| p.sun), *sun) else {
            s.current = None;
            return;
        };
        let p = &mut s.pairs[i];
        let route = p.tracker.route(&p.frame);
        let frame = match p.solar.acquire(serial, p.frame.acceleration) {
            Some(b) => {
                let real_dir = u32::try_from(b.dir.len() / 4).unwrap_or(0);
                let real_pool = u32::try_from(b.pool.len() / 4).unwrap_or(0);
                let capacity = real_dir >= b.dir_words
                    && real_pool >= b.pool_words
                    && core::capacity_ok(PAGE_CAP, b.pool_logical_words, b.pool_words, b.cpu.words.len(), b.dir_words);
                let blocked = if !(b.certified && b.key == p.key) {
                    Some(Reason::NotCertified)
                } else if !capacity {
                    Some(Reason::Capacity)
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
                    let r = p
                        .tracker
                        .checked_binding(&p.frame, b.key, b.cpu, b.dir_words, b.pool_words)
                        .filter(|f| core::valid_frame(*f));
                    p.memo = Some((b.ticket, b.dir_words, b.pool_words, r));
                    r
                };
                let bound = Bound { sun: p.sun, period: p.period, binding };
                let control = core::control(mode, revoked, &bound, *sun, optics);
                let reason = match (blocked, binding, control.flags) {
                    _ if revoked => Reason::Revoked,
                    (Some(r), _, _) => r,
                    (None, None, _) => Reason::Refused,
                    (None, Some(_), 0) => Reason::Gate,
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
                control: Control::default(),
                reason: Reason::NoLivePair,
                stamp: [p.key.snapshot, p.key.epoch],
            },
        };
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
/// tickets and retire what already finished. Frames still in flight keep their
/// DIR/POOL alive through Metal's retained command-buffer references; the P2
/// bookkeeping dies with the Solar, so no slot of this pool can be rewritten.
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
            p.solar.complete(serial);
        }
    }
}

/// SS07 tier "1": day 2048² @ 2 m, low sun 3072×1024 @ 1 m (or S2 dusk_view),
/// Kovik centroid.
fn build_pair(
    d: &DeviceRef,
    tris: &[V],
    period: u32,
    sun: V,
    snapshot: u32,
    cfg: &Config,
    shared: Option<Arc<Mutex<SharedScratch>>>,
) -> Result<Pair, String> {
    if core::period_of(sun) != Some(period) {
        return Err("preset sun disagrees with the shader period selector".into());
    }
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
    let flags = FLAG_UPPER | FLAG_LOWER;
    let columns = cfg.columns.bits(period);
    let bits = sun.map(f32::to_bits);
    let request = Key {
        inputs: Inputs {
            // N07-R3-02 / S6 R4: id = period, version = real light generation
            // (standalone 218: the scene snapshot). The full three-component sun
            // lives in projection.sun; no sun bits or digest go into the version.
            light: dirty::solar_light(period, sun, u64::from(snapshot)).map_err(|e| format!("S6 light {e:?}"))?,
            projection: Projection::of(&view).map_err(|e| format!("projection {e:?}"))?,
            resource: Resource { id: 0x07, version: 1 },
            algorithm: ALGORITHM | u64::from(columns) << 8 | u64::from(cfg.fused),
            quality,
            selection: u64::from(PAGE_CAP) | u64::from(flags) << 32,
        },
        world: u64::from(snapshot),
        city: u64::from(snapshot),
        snapshot,
        epoch: 0, // S6 issues the epoch
    };
    let mut tracker = Tracker::default();
    // 218 has no stable object IDs: always a full build of the final stream.
    let plan = if columns == 0 {
        tracker.begin(request, view, Inventory::default(), &[])
    } else {
        tracker.begin_with_columns(request, view, Inventory::default(), &[], columns)
    }
    .map_err(|e| format!("S6 begin {e:?}"))?;
    let key = plan.key();
    let device = d.to_owned();
    let alloc = Box::new(move |n: usize| super::super::render::shared(&device, n as u64).ok().map(Mem));
    let mut solar: Solar<Mem, Key> =
        Solar::new(alloc, PAGE_CAP, flags, columns).map_err(|e| format!("P2 new {e:?}"))?;
    if let Some(s) = shared {
        solar.share_scratch(s);
    }
    let resident = solar.resident();
    let req = plan.upload(resident).map_err(|e| format!("S6 upload {e:?}"))?;
    let ticket = req.ticket().clone();
    let live: Live = Arc::new(move || ticket.live());
    let grant = Grant {
        key: req.key(),
        ticket: req.layout_ticket(),
        base: resident,
        scope: req.coarse().map_or(Scope::All, Scope::Coarse),
        live,
    };
    let schedule = upload::Plan { fused: cfg.fused, ..upload::Plan::default() };
    match solar.build(req.view(), tris, &grant, &schedule, &Policy::default()) {
        Outcome::Staged { strips, pages, visits } => {
            eprintln!("SkyArc 07 staged strips={strips} pages={pages} visits={visits:?}")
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
    match solar.activate(plan.layout_ticket(), |dir, words| tracker.publish(&plan, &frame, dir, words).is_ok()) {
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
        if !(b.certified && b.key == key && capacity && route == Route::UseTable) {
            return Err(format!("not bindable: certified={} capacity={capacity} route={route:?}", b.certified));
        }
        let r = tracker
            .checked_binding(&frame, b.key, b.cpu, b.dir_words, b.pool_words)
            .filter(|f| core::valid_frame(*f));
        // N07-R2-01: a pair S6 refuses is never kept, so it never gates a library.
        let Some(f) = r else {
            return Err("S6 checked_binding refused".into());
        };
        (b.dir.0.clone(), b.pool.0.clone(), (b.ticket, b.dir_words, b.pool_words, Some(f)))
    };
    Ok(Pair { period, sun: bits, key, frame, solar, tracker, dir, pool, memo: Some(memo) })
}
