//! 07/M2 R2 host side of the solar219 certificate. Dev copy only, never the
//! public package. M2 only aggregates; every step belongs to its owner:
//!   S6 `new_snapshot` / `Tracker::begin` (epoch issued by S6, input 0) ->
//!   P2 `Solar::build` (S1/S2/S3 strips, visit budget, bounded scratch) ->
//!   P2 `activate(verify = S6 publish)` -> P2 `acquire` -> S6 `route` +
//!   `checked_binding` -> shader frame key. M2 has no counter, never reads GPU
//!   memory back and never derives a stamp from the table (JC-02, N07-01..03).
//!
//! Impact boundary: only the single `city_query` inside `town_sun` (city sun
//! direct visibility) of the hardware / daylight / clear_dusk libraries. Tree
//! shadow, sky, ambient, bounce, lamps, fire, explosions, lightning and every
//! other ray query are untouched. Main view, mirror, reflection probes and
//! shadow receivers read one {AS, blocks, DIR, POOL} generation: the pair is
//! owned by the `Trace` that owns the AS, built from the same immutable point
//! stream inside the same `Scene::build`, and activated before the first frame.
//!
//! Fallbacks to the original hardware query (same image): mode off, lab218 arm
//! not A, RT unavailable, any S6 / P2 refusal (cancel, budget, fault, ring),
//! allocation failure (no pair, original library), variant compile failure
//! (original library), S6 route not UseTable or checked_binding None, sun not
//! bit-equal, sun.w <= 0 (night LOW_SUN), revoked.
use super::dirty::{self, Frame, Inputs, Inventory, Key, Projection, Resource, Route, Tracker};
use super::layout::{Policy, View, FLAG_LOWER, FLAG_UPPER, V};
use super::m2core::{self as core, Bound, Columns, Control, Lib, Mode, Source};
use super::m2core::{CONTROL_SLOT, DAY, DIR_SLOT, DUSK, POOL_SLOT};
use super::upload::{self, Activate, GpuMem, Grant, Outcome, Scope, Solar};
use metal::{Buffer, BufferRef, DeviceRef, RenderCommandEncoderRef};
use std::cell::Cell;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};

/// P1 suggested cap per profile (8.25 MiB); pages beyond it keep coarse bounds only.
const PAGE_CAP: u32 = 16384;
/// Build recipe identity for S6 `Inputs::algorithm`: P2 strips over S1/S2/S3,
/// P1 v2 base layout without optional columns, tier "1" grids.
const ALGORITHM: u64 = 0x0007_0219_0002_0002;
const _: () = assert!(
    core::COL_NEAR == super::layout::COL_NEAR
        && core::COL_AUX_EMPTY == super::layout::COL_AUX_EMPTY
        && core::COL_AUX_COVER == super::layout::COL_AUX_COVER
);

static MODE: OnceLock<Mode> = OnceLock::new();
static COLUMNS: OnceLock<Columns> = OnceLock::new();
thread_local! {
    // Activated periods for the Scene being built on this loader thread.
    static LOADER: Cell<u32> = const { Cell::new(0) };
}

pub(crate) fn init(args: &[String], arm_a: bool) {
    let env = std::env::var("SKYARC_SOLAR07").ok();
    let m = *MODE.get_or_init(|| core::from_args(args, env.as_deref(), arm_a));
    let cols = std::env::var("SKYARC_SOLAR07_COLUMNS").ok();
    let c = *COLUMNS.get_or_init(|| Columns::from_args(args, cols.as_deref()));
    if m != Mode::Off {
        eprintln!("SkyArc 07 solar219 mode={m:?} columns={c:?}");
    }
}
pub(crate) fn mode() -> Mode {
    MODE.get().copied().unwrap_or_default()
}

/// RAII loader mask (N07-10.3): restored on every exit from `Scene::build`,
/// including `?` early returns and unwinding.
pub(crate) struct LoaderMask {
    prev: u32,
}
impl LoaderMask {
    pub(crate) fn set(mask: u32) -> LoaderMask {
        LoaderMask {
            prev: LOADER.with(|c| c.replace(mask)),
        }
    }
}
impl Drop for LoaderMask {
    fn drop(&mut self) {
        LOADER.with(|c| c.set(self.prev));
    }
}

/// Library source for this scene: original, 07 variant or 07 split variant.
pub(crate) fn pick(lib: Lib, variant: &'static str, split: &'static str, original: &'static str) -> &'static str {
    match core::source(mode(), lib, LOADER.with(Cell::get)) {
        Source::Original => original,
        Source::Variant => variant,
        Source::Split => split,
    }
}
pub(crate) fn compile_failed(lib: Lib, e: &str) {
    eprintln!("SkyArc 07 {lib:?} variant failed, original hardware RT kept: {e}");
}

/// Shared Metal buffer for P2. P2 only writes through `ptr`.
pub(crate) struct Mem(Buffer);
impl GpuMem for Mem {
    fn len(&self) -> usize {
        self.0.length() as usize
    }
    fn ptr(&self) -> *mut u8 {
        self.0.contents().cast()
    }
}

struct Pair {
    dir: Buffer,
    pool: Buffer,
    bound: Bound,
    // Owners kept for the life of the AS: P2 holds the ring/pool bookkeeping,
    // S6 the published scene; a revoke goes through the tracker.
    _solar: Solar<Mem, Key>,
    tracker: Tracker,
}

/// One per `Trace`, i.e. per immutable city AS.
pub(crate) struct Slot {
    pairs: Mutex<Vec<Pair>>,
    /// Copy of each pair's bind data so the per-frame path takes no lock.
    view: Vec<(Buffer, Buffer, Bound)>,
    revoked: AtomicBool,
}

/// The per-frame selection; every pass of one frame binds the same value.
pub(crate) struct Frame07<'a> {
    dir: &'a Buffer,
    pool: &'a Buffer,
    control: Control,
}
impl Frame07<'_> {
    pub(crate) fn bind(&self, enc: &RenderCommandEncoderRef) {
        enc.set_fragment_buffer(DIR_SLOT, Some(self.dir), 0);
        enc.set_fragment_buffer(POOL_SLOT, Some(self.pool), 0);
        let c = &self.control;
        enc.set_fragment_bytes(
            CONTROL_SLOT,
            std::mem::size_of::<Control>() as u64,
            (c as *const Control).cast(),
        );
    }
}

impl Slot {
    fn empty() -> Slot {
        Slot {
            pairs: Mutex::new(Vec::new()),
            view: Vec::new(),
            revoked: AtomicBool::new(false),
        }
    }
    /// `points` is the freshly concatenated shared vertex buffer that the city
    /// AS is built from next, `total` triangles in AS primitive order.
    pub(crate) fn build(d: &DeviceRef, points: &BufferRef, total: usize) -> Slot {
        let mut slot = Slot::empty();
        let m = mode();
        if m == Mode::Off {
            return slot;
        }
        let Some(bytes) = total.checked_mul(36) else {
            return slot;
        };
        if total == 0 || points.length() != bytes as u64 || points.contents().is_null() {
            eprintln!("SkyArc 07 table skipped: point buffer does not match the AS input");
            return slot;
        }
        // One scene snapshot from S6 for this Scene::build, shared by day/dusk.
        let snapshot = match dirty::new_snapshot() {
            Ok(s) => s,
            Err(e) => {
                eprintln!("SkyArc 07 no snapshot ({e:?}), original hardware RT");
                return slot;
            }
        };
        // SAFETY. Shared storage, written once by `concatenate`, no GPU user yet;
        // the AS build that follows reads the same immutable bytes.
        let tris = unsafe { std::slice::from_raw_parts(points.contents().cast::<V>(), total * 3) };
        use crate::period::TimeOfDay;
        let mut pairs = Vec::new();
        for (period, time) in [(DAY, TimeOfDay::Day), (DUSK, TimeOfDay::Dusk)] {
            if m.periods() & period == 0 {
                continue;
            }
            let start = std::time::Instant::now();
            match build_pair(d, tris, period, time.sun().to_array(), snapshot) {
                Ok(p) => {
                    eprintln!(
                        "SkyArc 07 {time:?} active snapshot={snapshot} frame={:?} in {:?}",
                        p.bound.binding,
                        start.elapsed()
                    );
                    slot.view.push((p.dir.clone(), p.pool.clone(), p.bound));
                    pairs.push(p);
                }
                Err(e) => eprintln!("SkyArc 07 {time:?} table unavailable, original hardware RT: {e}"),
            }
        }
        slot.pairs = Mutex::new(pairs);
        slot
    }
    /// Periods with an activated pair accepted by S6.
    pub(crate) fn mask(&self) -> u32 {
        self.view
            .iter()
            .filter(|p| p.2.binding.is_some())
            .fold(0, |a, p| a | p.2.period)
    }
    /// Background, resource loss, GPU error or any edit touching this AS: S6
    /// cancels, flags drop to 0 from the next frame. Buffers stay alive for
    /// frames in flight (command buffers retain them; P2 owns reclamation).
    #[allow(dead_code)]
    pub(crate) fn revoke(&self) {
        self.revoked.store(true, Ordering::Release);
        if let Ok(mut pairs) = self.pairs.lock() {
            pairs.iter_mut().for_each(|p| p.tracker.cancel());
        }
    }
    /// Select once per frame from that frame's `u.sun`. None: no pair, and no
    /// 07 library was compiled for this scene.
    pub(crate) fn frame(&self, sun: &[f32; 4]) -> Option<Frame07<'_>> {
        let i = core::choose(self.view.iter().map(|p| p.2.sun), *sun)?;
        let (dir, pool, bound) = &self.view[i];
        let control = core::control(mode(), self.revoked.load(Ordering::Acquire), bound, *sun);
        Some(Frame07 { dir, pool, control })
    }
    /// Same encoder, same call as the AS binding (scene.rs `bind_rays`). The
    /// pair is immutable for the life of this Slot, so the three bind_rays
    /// calls of one frame see one generation.
    pub(crate) fn bind(&self, enc: &RenderCommandEncoderRef, sun: &[f32; 4]) {
        if let Some(f) = self.frame(sun) {
            f.bind(enc);
        }
    }
}

/// SS07 tier "1": day 2048² @ 2 m, low sun 3072×1024 @ 1 m, Kovik centroid.
fn build_pair(d: &DeviceRef, tris: &[V], period: u32, sun: V, snapshot: u32) -> Result<Pair, String> {
    if core::period_of(sun) != period {
        return Err("preset sun disagrees with the shader period selector".into());
    }
    let (grid, dx, dy, quality) = if period == DAY {
        ([2048, 2048], 2.0, 2.0, 1u64)
    } else {
        ([3072, 1024], 1.0, 1.0, 2u64)
    };
    use sky_world::kovik::{H, W, X, Z};
    let centre = [X as f64 + 8. * (W - 1) as f64, 96., Z as f64 + 8. * (H - 1) as f64];
    let view = View::new(sun, centre, grid, dx, dy).map_err(|e| format!("view {e:?}"))?;
    let flags = FLAG_UPPER | FLAG_LOWER;
    // Column choice is part of the recipe: a different set never reuses a table.
    let columns = COLUMNS.get().copied().unwrap_or_default().bits(period);
    let bits = sun.map(f32::to_bits);
    let request = Key {
        inputs: Inputs {
            light: Resource {
                id: u64::from(period),
                version: u64::from(bits[0]) << 32 | u64::from(bits[1]),
            },
            projection: Projection::of(&view).map_err(|e| format!("projection {e:?}"))?,
            resource: Resource { id: 0x07, version: 1 },
            algorithm: ALGORITHM | u64::from(columns) << 40,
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
    let plan = tracker
        .begin(request, view, Inventory::default(), &[])
        .map_err(|e| format!("S6 begin {e:?}"))?;
    let key = plan.key();
    let device = d.to_owned();
    let alloc = Box::new(move |n: usize| super::super::render::shared(&device, n as u64).ok().map(Mem));
    let mut solar: Solar<Mem, Key> =
        Solar::new(alloc, PAGE_CAP, flags, columns).map_err(|e| format!("P2 new {e:?}"))?;
    let resident = solar.resident();
    let req = plan.upload(resident).map_err(|e| format!("S6 upload {e:?}"))?;
    let live = || req.live();
    let grant = Grant {
        key: req.key(),
        ticket: req.layout_ticket(),
        base: resident,
        scope: req.coarse().map_or(Scope::All, Scope::Coarse),
        live: &live,
    };
    match solar.build(req.view(), tris, &grant, &upload::Plan::default(), &Policy::default()) {
        Outcome::Staged { strips, pages, visits } => {
            eprintln!("SkyArc 07 staged strips={strips} pages={pages} visits={visits:?}")
        }
        other => return Err(format!("P2 build {other:?}")),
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
    match solar.activate(plan.layout_ticket(), |dir, words| {
        tracker.publish(&plan, &frame, dir, words).is_ok()
    }) {
        Activate::Live { .. } => {}
        other => {
            let _ = tracker.abort(plan.ticket());
            return Err(format!("P2 activate {other:?}"));
        }
    }
    let route = tracker.route(&frame);
    let b = solar.acquire(0, frame.acceleration).ok_or("P2 acquire: no live pair")?;
    let binding = (route == Route::UseTable && b.certified && b.key == key)
        .then(|| tracker.checked_binding(&frame, b.key, b.cpu, b.dir_words, b.pool_words))
        .flatten()
        .filter(|f| core::valid_frame(*f));
    let (dir, pool) = (b.dir.0.clone(), b.pool.0.clone());
    drop(b);
    Ok(Pair {
        dir,
        pool,
        bound: Bound {
            sun: bits,
            period,
            binding,
        },
        _solar: solar,
        tracker,
    })
}
