//! 07/M2 R1 host side of the solar219 certificate: table build from the same
//! immutable point stream as the city AS, CPU validation, upload, per-frame
//! binding and switches. Dev copy only, never the public package.
//!
//! Impact boundary: only the single `city_query` inside `town_sun` (city sun
//! direct visibility) of the hardware / daylight / clear_dusk libraries. Tree
//! shadow, sky, ambient, bounce, lamps, fire, explosions, lightning, mirrors'
//! own visibility and every other ray query are untouched. Main view, mirror,
//! reflection probes and shadows read the same {AS, DIR, POOL} snapshot because
//! the pair is owned by the `Trace` that owns the AS and is bound with it.
//!
//! Fallbacks to the original hardware query (same image): mode off, lab218 arm
//! not A, RT unavailable, any build / validation / allocation failure (no pair,
//! original library compiled), variant compile failure (original library),
//! sun not bit-equal to the pair, snapshot or epoch mismatch, revoked pair.
use super::layout::{self, DirBuf, Dirty, Policy, PoolBuf, Rect, View, EMPTY, FLAG_LOWER, FLAG_UPPER, V};
use super::m2core::{self as core, Control, Lib, Mode, PairKey, CONTROL_SLOT, DAY, DIR_SLOT, DUSK, POOL_SLOT};
use super::{lower, upper};
use metal::{Buffer, BufferRef, DeviceRef, RenderCommandEncoderRef};
use std::cell::Cell;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::OnceLock;

/// P1 suggested cap per profile (8.25 MiB); pages beyond it leave coarse bounds only.
const PAGE_CAP: u32 = 16384;

static MODE: OnceLock<Mode> = OnceLock::new();
/// AS generation. 0 is never issued, so an all-zero header can never match.
static GENERATION: AtomicU32 = AtomicU32::new(1);
thread_local! {
    // Pairs resident for the Scene being built on this loader thread.
    static LOADER: Cell<u32> = const { Cell::new(0) };
}

pub(crate) fn init(args: &[String], arm_a: bool) {
    let env = std::env::var("SKYARC_SOLAR07").ok();
    let m = *MODE.get_or_init(|| core::from_args(args, env.as_deref(), arm_a));
    if m != Mode::Off {
        eprintln!("SkyArc 07 solar219 mode={m:?}");
    }
}
pub(crate) fn mode() -> Mode {
    MODE.get().copied().unwrap_or_default()
}
pub(crate) fn loader_mask(mask: u32) {
    LOADER.with(|c| c.set(mask));
}
/// Selects the 07 variant source only when it can serve a resident pair.
pub(crate) fn pick(lib: Lib, variant: &'static str, original: &'static str) -> &'static str {
    if core::use_variant(mode(), lib, LOADER.with(Cell::get)) {
        variant
    } else {
        original
    }
}
pub(crate) fn compile_failed(lib: Lib, e: &str) {
    eprintln!("SkyArc 07 {lib:?} variant failed, original hardware RT kept: {e}");
}

struct Pair {
    dir: Buffer,
    pool: Buffer,
    key: PairKey,
}

/// One per `Trace`, i.e. per immutable city AS.
pub(crate) struct Slot {
    snapshot: u32,
    pairs: Vec<Pair>,
    revoked: AtomicBool,
}

impl Slot {
    /// `points` is the freshly concatenated shared vertex buffer that the city
    /// AS is built from next, `total` triangles in AS primitive order.
    pub(crate) fn build(d: &DeviceRef, points: &BufferRef, total: usize) -> Slot {
        let snapshot = loop {
            let g = GENERATION.fetch_add(1, Ordering::Relaxed);
            if g != 0 {
                break g;
            }
        };
        let mut slot = Slot {
            snapshot,
            pairs: Vec::new(),
            revoked: AtomicBool::new(false),
        };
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
        // SAFETY. Shared storage, written once by `concatenate`, no GPU user yet,
        // and the AS build below reads the same immutable bytes.
        let tris = unsafe { std::slice::from_raw_parts(points.contents().cast::<V>(), total * 3) };
        use crate::period::TimeOfDay;
        for (period, time) in [(DAY, TimeOfDay::Day), (DUSK, TimeOfDay::Dusk)] {
            if m.periods() & period == 0 {
                continue;
            }
            let start = std::time::Instant::now();
            match build_pair(d, tris, period, time.sun().to_array(), snapshot) {
                Ok(p) => {
                    eprintln!(
                        "SkyArc 07 {time:?} pair snapshot={} dir={}w pool={}w in {:?}",
                        snapshot,
                        p.key.dir_words,
                        p.key.pool_words,
                        start.elapsed()
                    );
                    slot.pairs.push(p);
                }
                Err(e) => eprintln!("SkyArc 07 {time:?} table unavailable, original hardware RT: {e}"),
            }
        }
        slot
    }
    /// Periods with a resident, validated pair.
    pub(crate) fn mask(&self) -> u32 {
        self.pairs.iter().fold(0, |a, p| a | p.key.period)
    }
    /// S6 hook: any scene change touching this AS before a new pair is
    /// published. Flags drop to 0 on the next bind; buffers stay bound and alive
    /// for frames in flight (command buffers retain them).
    #[allow(dead_code)]
    pub(crate) fn revoke(&self) {
        self.revoked.store(true, Ordering::Release);
    }
    /// Same encoder, same call as the AS binding (scene.rs `bind_rays`).
    pub(crate) fn bind(&self, enc: &RenderCommandEncoderRef, sun: &[f32; 4]) {
        let s = [sun[0], sun[1], sun[2]];
        let Some(i) = core::choose(self.pairs.iter().map(|p| p.key.sun), s) else {
            return; // no pair: variant libraries were not compiled for this scene
        };
        let p = &self.pairs[i];
        let c: Control = core::control(mode(), self.snapshot, self.revoked.load(Ordering::Acquire), &p.key, s);
        enc.set_fragment_buffer(DIR_SLOT, Some(&p.dir), 0);
        enc.set_fragment_buffer(POOL_SLOT, Some(&p.pool), 0);
        enc.set_fragment_bytes(
            CONTROL_SLOT,
            std::mem::size_of::<Control>() as u64,
            (&c as *const Control).cast(),
        );
    }
}

/// SS07 tier "1": day 2048² @ 2 m, low sun 3072×1024 @ 1 m, Kovik centroid.
fn build_pair(d: &DeviceRef, tris: &[V], period: u32, sun: V, snapshot: u32) -> Result<Pair, String> {
    if core::period_of(sun) != period {
        return Err("preset sun disagrees with the shader period selector".into());
    }
    let (grid, dx, dy) = if period == DAY {
        ([2048, 2048], 2.0, 2.0)
    } else {
        ([3072, 1024], 1.0, 1.0)
    };
    use sky_world::kovik::{H, W, X, Z};
    let centre = [X as f64 + 8. * (W - 1) as f64, 96., Z as f64 + 8. * (H - 1) as f64];
    let view = View::new(sun, centre, grid, dx, dy).map_err(|e| format!("view {e:?}"))?;
    let epoch = 1;
    let mut dir =
        DirBuf::new(&view, snapshot, epoch, PAGE_CAP, FLAG_UPPER | FLAG_LOWER).map_err(|e| format!("dir {e:?}"))?;
    let mut pool = PoolBuf::new(PAGE_CAP).map_err(|e| format!("pool {e:?}"))?;
    let ticket = dir.ticket();
    let policy = Policy::default();
    let mut dirty = Dirty::default();
    let workers = std::thread::available_parallelism().map_or(2, |n| n.get().min(4)) as u32;
    let strips: Vec<Rect> = core::strips(grid[1], workers)
        .into_iter()
        .map(|(y0, y1)| Rect {
            x0: 0,
            y0,
            x1: grid[0],
            y1,
        })
        .collect();
    // Planes are computed in parallel, committed in strip order on this thread.
    let planes: Vec<(Vec<f32>, Vec<f32>)> = std::thread::scope(|scope| {
        let jobs: Vec<_> = strips
            .iter()
            .map(|&r| std::thread::Builder::new().spawn_scoped(scope, move || plane(&view, tris, r)))
            .collect();
        jobs.into_iter()
            .zip(&strips)
            .map(|(j, r)| j.ok().and_then(|h| h.join().ok()).unwrap_or_else(|| unknown(*r)))
            .collect()
    });
    for (r, (hi, lo)) in strips.iter().zip(&planes) {
        layout::commit_strip(ticket, *r, hi, lo, &mut dir, &mut pool, &policy, &mut dirty)
            .map_err(|e| format!("commit {e:?}"))?;
    }
    drop(planes);
    dir.seal_header();
    DirBuf::validate(&dir.words, pool.words.len(), sun, snapshot).map_err(|e| format!("validate {e:?}"))?;
    let dir_buf = super::super::render::buffer(d, dir.bytes()).ok_or("DIR allocation")?;
    let pool_buf = super::super::render::buffer(d, pool.bytes()).ok_or("POOL allocation")?;
    // Real Metal lengths, independent of the table's own fields.
    let words = |b: &Buffer| u32::try_from(b.length() / 4).ok().filter(|_| b.length() % 4 == 0);
    let key = PairKey {
        sun: sun.map(f32::to_bits),
        snapshot,
        epoch,
        dir_words: words(&dir_buf).ok_or("DIR length")?,
        pool_words: words(&pool_buf).ok_or("POOL length")?,
        period,
    };
    if key.dir_words as usize != dir.words.len() || (key.pool_words as usize) < PAGE_CAP as usize * 132 {
        return Err("uploaded length differs from validated table".into());
    }
    if dirty.dropped != 0 {
        eprintln!("SkyArc 07 {} pages over budget kept coarse bounds only", dirty.dropped);
    }
    Ok(Pair {
        dir: dir_buf,
        pool: pool_buf,
        key,
    })
}

/// Fine planes for one strip. Upper failure: whole strip unknown. Lower
/// failure: no cover proof (upper bounds remain valid).
fn plane(view: &View, tris: &[V], r: Rect) -> (Vec<f32>, Vec<f32>) {
    let n = r.w() * r.h();
    let mut hi = vec![EMPTY[0]; n];
    let mut lo = vec![EMPTY[1]; n];
    if upper::upper(view, tris, r, &mut hi).is_none() {
        hi.fill(f32::INFINITY);
    }
    if lower::lower(view, tris, r, &mut lo).is_none() {
        lo.fill(f32::NEG_INFINITY);
    }
    (hi, lo)
}
fn unknown(r: Rect) -> (Vec<f32>, Vec<f32>) {
    let n = r.w() * r.h();
    (vec![f32::INFINITY; n], vec![f32::NEG_INFINITY; n])
}
