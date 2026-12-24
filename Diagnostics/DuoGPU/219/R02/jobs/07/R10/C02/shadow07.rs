//! 07 C02 · sun-shadow direction dependency and long-shadow fallback (R02 R3links).
//! Pure functions, std + sibling `light07` only, no state, no GPU, no allocation.
//! NOT compiled or run this round (static only); tests are written, not executed.
//!
//! Compatible with C05 (`jobs/CORE/R2/C05/src/c05_world.rs`):
//!   * `shadow_reach(h, sun) -> Option<f32>` and `shadow_bounds(b, floor, sun) ->
//!     Option<[f32; 6]>` keep C05's signatures and meaning (None = no safe bound,
//!     use WHOLE; Some(0) = sun at/below horizon), with C06-R2-09's overflow closed:
//!     the sun is scaled by its largest component before normalising.
//!   * `C05Mirror` is exactly `Snapshot::mirror()`: (gen, [geom, light, resident],
//!     parts[Part as usize], 0 = absent, slot 7 reserved zero).
//! R7: blocks facts from 218 (shape, direction-free components and guard cells), and
//! route_c05 no longer compares the blocks light domain (blocks never depend on the
//! current light, only on geometry plus the two preset directions).
//! New, 07-specific:
//!   * `town_reach` / `town_shadow_bounds`: the town_sun city ray is at most 1150 m long,
//!     so its shadow is bounded by 1150*cos(a) even at grazing sun. C05's long-shadow
//!     fallback (WHOLE below ~3 deg) stays the rule for every OTHER shadow path.
//!   * `blocks_dir_ok` / `blocks_dirty`: 218 `trace.rs:283 sun_bounds` projects the
//!     64 m street-height limits along exactly two directions (Day, Dusk); town_sun
//!     picks the field by `g.sun.w > 0.5`. That early-out is a proof only for the
//!     direction it was built with.
//!   * `relight_scope`: any bit change of the uploaded sun invalidates every
//!     sun-dependent result; no tolerance, no partial reuse.
//!   * `route_c05`: 07 routing from a C05 snapshot mirror plus independently observed
//!     bound part versions (handles JC-01 part inheritance; catches C06-R2-01 tears).
#![allow(dead_code)]

use super::light07::{self, Reject, Route, LIMIT, ORIGIN_LIFT};

/// Same as C05 `LOW_SUN_SIN` (sin of ~3 deg).
pub const LOW_SUN_SIN: f32 = 0.0523;
/// Same as C05 `SOFT` (m).
pub const SOFT: f32 = 8.0;
/// Same as C05 `WHOLE`.
pub const WHOLE: [f32; 6] = [
    f32::NEG_INFINITY,
    f32::NEG_INFINITY,
    f32::NEG_INFINITY,
    f32::INFINITY,
    f32::INFINITY,
    f32::INFINITY,
];
/// 218 `sun_bounds` grid (trace.rs:283).
pub const BLOCK_N: i32 = 768;
pub const BLOCK_CELL: f32 = 64.0;
pub const BLOCK_ORIGIN: f32 = 24576.0;
pub const BLOCK_STEPS: i32 = 18;
pub const BLOCK_PAD: f32 = 0.125;
pub const BLOCK_GUARD: i32 = 20;
/// `g.sun.w` above this reads the day field (low 12 bits), otherwise dusk.
pub const BLOCK_DAY_W: f32 = 0.5;
/// R7, 218 facts: blocks is Vec<[f32;4]>; the first 768*768 entries are street headers
/// (from `reflection_grid()`), followed by lamp/box records and 128^2 sub-grids.
pub const BLOCK_HEADERS: usize = (BLOCK_N as usize) * (BLOCK_N as usize);
/// The only component `sun_bounds` writes, and only in the headers: day | dusk << 12.
pub const BLOCK_DIR_COMPONENT: usize = 2;

/// R7 exact exception: every header component except .z, and every trailing record, is
/// produced by `reflection_grid()` before `sun_bounds` runs and is never written by it,
/// so it does not depend on any light direction.
pub fn blocks_component_direction_free(component: usize) -> bool {
    component != BLOCK_DIR_COMPONENT
}

/// R7 exact exception: headers within BLOCK_GUARD cells of the map edge get
/// `4095 | 4095 << 12` in .z for every direction (trace.rs:283 `guard`), so their
/// early-out bound is direction-free. Out-of-grid cells return false.
pub fn blocks_cell_direction_free(x: i32, z: i32) -> bool {
    let n1 = BLOCK_N - 1;
    if x < 0 || z < 0 || x > n1 || z > n1 {
        return false;
    }
    x.min(z).min(n1 - x).min(n1 - z) < BLOCK_GUARD
}

/// R8 type gate for exception 1: a blocks component proven direction-free. Only S6/S3
/// code holding one of these may skip invalidating that component on a light change.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct DirFreeComponent(usize);
impl DirFreeComponent {
    pub fn new(component: usize) -> Option<DirFreeComponent> {
        if blocks_component_direction_free(component) {
            Some(DirFreeComponent(component))
        } else {
            None
        }
    }
    pub fn get(self) -> usize {
        self.0
    }
}

/// R8 type gate for exception 2: a header cell in the edge guard band whose .z is
/// 4095 | 4095 << 12 for every direction.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GuardCell {
    x: i32,
    z: i32,
}
impl GuardCell {
    pub fn new(x: i32, z: i32) -> Option<GuardCell> {
        if blocks_cell_direction_free(x, z) {
            Some(GuardCell { x, z })
        } else {
            None
        }
    }
    pub fn xz(self) -> (i32, i32) {
        (self.x, self.z)
    }
}

/// C05 `Part` indices in `mirror().2`.
pub const P_GEOMETRY: usize = 0;
pub const P_RT: usize = 1;
pub const P_MATERIAL: usize = 2;
pub const P_SHADOW: usize = 3;
pub const P_LIGHTING: usize = 4;
pub const P_GLASS: usize = 5;
pub const P_SEGMENTS: usize = 6;
pub const P_RESERVED: usize = 7;
/// C05 `Vv` indices in `mirror().1`.
pub const V_GEOM: usize = 0;
pub const V_LIGHT: usize = 1;
pub const V_RESIDENT: usize = 2;

pub type C05Mirror = (u64, [u64; 3], [u64; 8]);

// ---------------------------------------------------------------------------
// direction

/// Overflow-safe unit sun. None for any non-finite component, zero vector, or a
/// result that is not finite. Scaling by the largest |component| first means
/// `[1e30, 1e30, 0]` normalises to 45 deg instead of collapsing to zero (C06-R2-09).
pub fn sun_dir(sun: [f32; 3]) -> Option<[f32; 3]> {
    if !sun.iter().all(|x| light07::fin(*x)) {
        return None;
    }
    let m = sun.iter().fold(0f64, |a, x| a.max(f64::from(*x).abs()));
    if !(m > 0.0) {
        return None;
    }
    let v = sun.map(|x| f64::from(x) / m);
    let len = (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt();
    if !(len > 0.0) || !len.is_finite() {
        return None;
    }
    let out = v.map(|x| (x / len) as f32);
    if out.iter().all(|x| light07::fin(*x)) {
        Some(out)
    } else {
        None
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Relit {
    /// Uploaded sun bits identical: every sun-dependent result may be reused.
    Same,
    /// Any bit differs (or either is invalid): 07 table, blocks for the active field,
    /// shadow caches and every lit receiver are invalid. Whole map.
    Whole,
}
/// Direction dependency of every sun-derived result. Compares the vectors exactly as
/// uploaded to `g.sun.xyz` (no re-normalisation, no tolerance).
pub fn relight_scope(old: [f32; 3], new: [f32; 3]) -> Relit {
    let ok = |v: [f32; 3]| v.iter().all(|x| light07::fin(*x));
    if ok(old) && ok(new) && old.map(f32::to_bits) == new.map(f32::to_bits) {
        Relit::Same
    } else {
        Relit::Whole
    }
}

// ---------------------------------------------------------------------------
// C05-compatible generic shadow reach (long-shadow fallback = WHOLE)

/// Horizontal shadow reach of height `h` for a generic (unbounded) shadow path.
/// None = no safe flat bound (near horizon, bad input, overflow): whole map.
/// Some(0) = sun at/below horizon (C05 semantics; C05 itself maps that case to WHOLE
/// for local lights). Result rounded outward.
pub fn shadow_reach(h: f32, sun: [f32; 3]) -> Option<f32> {
    let d = sun_dir(sun)?;
    if !light07::fin(h) {
        return None;
    }
    let s = f64::from(d[1]);
    if s <= 0.0 {
        return Some(0.0);
    }
    if s < f64::from(LOW_SUN_SIN) {
        return None;
    }
    let c = (1.0 - s * s).max(0.0).sqrt();
    let r = light07::conservative_up(f64::from(h.max(0.0)) * c / s);
    if light07::fin(r) {
        Some(r)
    } else {
        None
    }
}

/// C05 `shadow_bounds` equivalent: footprint `b` = [x0,y0,z0,x1,y1,z1] extruded away
/// from the sun down to `floor`, plus SOFT, outward-rounded. None = use WHOLE.
pub fn shadow_bounds(b: [f32; 6], floor: f32, sun: [f32; 3]) -> Option<[f32; 6]> {
    let d = sun_dir(sun)?;
    let r = shadow_reach(top_minus(b, floor)?, sun)?;
    extrude(b, floor, d, f64::from(r))
}

// ---------------------------------------------------------------------------
// 07 / town_sun bounded reach

/// Horizontal reach of the town_sun city shadow ray from a caster of height `h` above
/// the lowest receiver: min(h*cot a, 1150*cos a), plus the 0.12 m origin lift.
/// Bounded at grazing sun (no WHOLE needed). None for invalid input or a sun at/below
/// the horizon with positive intensity (rays would point down; not a 218 period).
pub fn town_reach(h: f32, sun: [f32; 3]) -> Option<f32> {
    let d = sun_dir(sun)?;
    if !light07::fin(h) {
        return None;
    }
    let s = f64::from(d[1]);
    if !(s > 0.0) {
        return None;
    }
    let c = (1.0 - s * s).max(0.0).sqrt();
    let hh = f64::from(h.max(0.0)) + f64::from(ORIGIN_LIFT);
    let flat = hh * c / s; // may be huge at grazing sun; min() below bounds it
    let cap = f64::from(LIMIT) * c;
    let r = light07::conservative_up(if flat < cap { flat } else { cap });
    if light07::fin(r) {
        Some(r)
    } else {
        None
    }
}

/// World box whose receivers can change their town_sun result (07 table cells, blocks
/// early-out, direct coefficient) when caster box `b` appears/disappears.
/// Only for the town_sun effect; other shadow passes use `shadow_bounds`.
pub fn town_shadow_bounds(b: [f32; 6], floor: f32, sun: [f32; 3]) -> Option<[f32; 6]> {
    let d = sun_dir(sun)?;
    let r = town_reach(top_minus(b, floor)?, sun)?;
    extrude(b, floor, d, f64::from(r))
}

fn top_minus(b: [f32; 6], floor: f32) -> Option<f32> {
    if !light07::fin(floor) || !b.iter().all(|x| light07::fin(*x)) {
        return None;
    }
    let h = f64::from(b[4]) - f64::from(floor.min(b[1]));
    let h = light07::conservative_up(h);
    if light07::fin(h) {
        Some(h)
    } else {
        None
    }
}

fn extrude(b: [f32; 6], floor: f32, d: [f32; 3], reach: f64) -> Option<[f32; 6]> {
    if !light07::fin(floor) || !b.iter().all(|x| light07::fin(*x)) {
        return None;
    }
    if !(b[0] <= b[3] && b[1] <= b[4] && b[2] <= b[5]) || !(reach >= 0.0) || !reach.is_finite() {
        return None;
    }
    let hl = (f64::from(d[0]).powi(2) + f64::from(d[2]).powi(2)).sqrt();
    let (dx, dz) = if hl > 0.0 && reach > 0.0 {
        (-f64::from(d[0]) / hl * reach, -f64::from(d[2]) / hl * reach)
    } else {
        (0.0, 0.0)
    };
    let soft = f64::from(SOFT);
    let lo_y = f64::from(floor.min(b[1]));
    let out = [
        light07::conservative_down(f64::from(b[0]) + dx.min(0.0) - soft),
        light07::conservative_down(lo_y - soft),
        light07::conservative_down(f64::from(b[2]) + dz.min(0.0) - soft),
        light07::conservative_up(f64::from(b[3]) + dx.max(0.0) + soft),
        light07::conservative_up(f64::from(b[4]) + soft),
        light07::conservative_up(f64::from(b[5]) + dz.max(0.0) + soft),
    ];
    if out.iter().all(|x| light07::fin(*x)) {
        Some(out)
    } else {
        None
    }
}

// ---------------------------------------------------------------------------
// blocks (218 sun_bounds) direction dependency

/// The two directions a `blocks` buffer was projected with, exactly as passed to
/// `sun_bounds` (`TimeOfDay::Day.sun()`, `TimeOfDay::Dusk.sun()`), as bits.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BlocksDirs {
    pub day: [u32; 3],
    pub dusk: [u32; 3],
}

/// Which packed field town_sun reads. None for a non-finite intensity.
pub fn blocks_field_day(sun_w: f32) -> Option<bool> {
    if light07::fin(sun_w) {
        Some(sun_w > BLOCK_DAY_W)
    } else {
        None
    }
}

/// The blocks early-out may only be trusted when the uploaded sun is bit-identical to
/// the direction that field was projected with. At sun.w <= 0 town_sun returns before
/// reading blocks, so any blocks is acceptable. A Relight to a new direction needs the
/// Shadow part (blocks) rebuilt for that direction, otherwise HoldPrevious: the
/// original pipeline itself would leak shadows there.
pub fn blocks_dir_ok(b: &BlocksDirs, sun: [f32; 3], sun_w: f32) -> bool {
    match blocks_field_day(sun_w) {
        None => false,
        Some(_) if sun_w <= 0.0 => true,
        Some(day) => {
            sun.iter().all(|x| light07::fin(*x)) && sun.map(f32::to_bits) == if day { b.day } else { b.dusk }
        }
    }
}

/// Inclusive cell rectangle on the 768x768 blocks grid.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CellRect {
    pub x0: i32,
    pub z0: i32,
    pub x1: i32,
    pub z1: i32,
}
impl CellRect {
    pub fn union(self, o: CellRect) -> CellRect {
        CellRect { x0: self.x0.min(o.x0), z0: self.z0.min(o.z0), x1: self.x1.max(o.x1), z1: self.z1.max(o.z1) }
    }
}

fn block_cell(x: f64) -> i32 {
    let c = ((x + f64::from(BLOCK_ORIGIN)) / f64::from(BLOCK_CELL)).floor();
    c.max(-1.0).min(f64::from(BLOCK_N)) as i32
}

/// Cells of `blocks` whose packed bound may change when a caster with box `b` (call for
/// the old box AND the new box, union the results) changes, for one projection
/// direction `dir` exactly as sun_bounds receives it. Mirrors trace.rs:283: tops cells
/// of the box grown by 0.125 m, shifted by -round(dir.xz * step) for step 0..=18,
/// dilated by 1, plus one extra cell for rounding. Removal lowers `tops`, which must be
/// recomputed from the complete current stream for these cells, never subtracted.
/// None when the box does not touch the grid at all or input is invalid.
pub fn blocks_dirty(b: [f32; 6], dir: [f32; 3]) -> Option<CellRect> {
    if !b.iter().all(|x| light07::fin(*x)) || !dir.iter().all(|x| light07::fin(*x)) {
        return None;
    }
    if !(b[0] <= b[3] && b[2] <= b[5]) {
        return None;
    }
    let pad = f64::from(BLOCK_PAD);
    let (cx0, cx1) = (block_cell(f64::from(b[0]) - pad), block_cell(f64::from(b[3]) + pad));
    let (cz0, cz1) = (block_cell(f64::from(b[2]) - pad), block_cell(f64::from(b[5]) + pad));
    if cx1 < 0 || cz1 < 0 || cx0 >= BLOCK_N || cz0 >= BLOCK_N {
        return None;
    }
    // f32 products as in sun_bounds; offsets are monotonic in step, so the extremes
    // are at step 0 and step 18.
    let ox = (dir[0] * BLOCK_STEPS as f32).round() as i32;
    let oz = (dir[2] * BLOCK_STEPS as f32).round() as i32;
    let grow = 2; // 1 dilation + 1 rounding guard
    let n1 = BLOCK_N - 1;
    Some(CellRect {
        x0: (cx0.max(0) - ox.max(0) - grow).max(0),
        z0: (cz0.max(0) - oz.max(0) - grow).max(0),
        x1: (cx1.min(n1) - ox.min(0) + grow).min(n1),
        z1: (cz1.min(n1) - oz.min(0) + grow).min(n1),
    })
}

// ---------------------------------------------------------------------------
// routing from a C05 snapshot

/// Independently recorded facts of what is actually bound this frame (never read back
/// from GPU, never derived from the 07 table header).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct C05Observed {
    pub sun: [f32; 3],
    pub sun_w: f32,
    pub optics_x: f32,
    /// Part gen of the bound city AS (must equal parts[Rt]).
    pub accel: u64,
    /// Vv.geom the bound AS was built from (must equal vv[geom]).
    pub accel_geom: u64,
    /// Part gen of the bound blocks buffer (registered under Shadow or Geometry).
    pub blocks: u64,
    /// Vv.geom the bound blocks were built from (218: city + terrain stream at load).
    pub blocks_geom: u64,
    /// R7: kept for ABI, NOT compared. 218 blocks never depend on the current light:
    /// only header .z depends on the two preset directions, checked by blocks_dirs.
    pub blocks_light: u64,
    pub blocks_dirs: BlocksDirs,
    /// Part gen of the bound light list (Lighting), and the Vv.light it holds.
    pub lights: u64,
    pub lights_light: u64,
    /// Shadow part gen the 07 DIR/POOL were published under; 0 = no table.
    pub table_part: u64,
    pub dir_snapshot: u32,
    pub dir_epoch: u32,
    pub ticket_snapshot: u32,
    pub ticket_epoch: u32,
    /// S6 checked_binding returned Some.
    pub binding_ok: bool,
}

/// u64 C05 generation -> u32 07 snapshot. 0 and > u32::MAX are invalid.
pub fn narrow(g: u64) -> Option<u32> {
    if g == 0 || g > u64::from(u32::MAX) {
        None
    } else {
        Some(g as u32)
    }
}

/// Scene first (HoldPrevious), then sun/RT (Original), then table (Original).
pub fn route_c05_why(m: &C05Mirror, o: &C05Observed) -> Result<(), (Route, Reject)> {
    let hold = Route::HoldPrevious;
    let (gen, vv, parts) = (m.0, m.1, m.2);
    // 1. committed snapshot sanity (C06-R2-07 kinds of drift)
    let core = [P_GEOMETRY, P_RT, P_SHADOW, P_LIGHTING];
    if gen == 0 || core.iter().any(|&p| parts[p] == 0) || parts.iter().any(|&p| p > gen) || parts[P_RESERVED] != 0 {
        return Err((hold, Reject::SceneStale));
    }
    // 2. bound resources = committed parts, built from the committed domains
    //    (a stale Rt under new geometry is a tear even if C05 committed it: C06-R2-01)
    if o.accel != parts[P_RT] || o.accel_geom != vv[V_GEOM] {
        return Err((hold, Reject::SceneStale));
    }
    // R7: blocks content = f(geometry stream, two preset directions) in 218 (trace.rs:283,
    // scene.rs:518-524). Freshness proof = built from the committed geometry domain; the
    // part id only has to be a committed part (C05 may file it under Shadow or Geometry).
    // The direction half is step 3. A Relight to another preset needs no rebuild.
    let blocks_part = o.blocks != 0 && (o.blocks == parts[P_SHADOW] || o.blocks == parts[P_GEOMETRY]);
    if !blocks_part || o.blocks_geom != vv[V_GEOM] {
        return Err((hold, Reject::BlocksStale));
    }
    if o.lights != parts[P_LIGHTING] || o.lights_light != vv[V_LIGHT] {
        return Err((hold, Reject::LightsStale));
    }
    // 3. blocks projected for the active direction (sun-shadow direction dependency).
    //    R10: a direction mismatch is NOT a mixed-version frame: 218 itself renders A with
    //    these very blocks, so the consistent frame is A (Original). HoldPrevious here
    //    could freeze the display forever on a 1-ulp uniform difference.
    if !blocks_dir_ok(&o.blocks_dirs, o.sun, o.sun_w) {
        return Err((Route::Original, Reject::BlocksStale));
    }
    // 4. direct sun and RT (same gates as light07::route)
    let orig = Route::Original;
    if !light07::sun_gate(o.sun_w) {
        return Err((orig, Reject::NoDirectSun));
    }
    if !light07::rt_gate(o.optics_x) {
        return Err((orig, Reject::RtOff));
    }
    if light07::guard_build(o.sun).is_err() {
        return Err((orig, Reject::SunNonFinite));
    }
    // 5. 07 table: published under the committed Shadow part, keyed to this AS gen,
    //    one S6 ticket, checked binding
    if o.table_part == 0 || o.dir_snapshot == 0 || o.ticket_snapshot == 0 {
        return Err((orig, Reject::ZeroSnapshot));
    }
    if o.dir_epoch == 0 || o.ticket_epoch == 0 {
        return Err((orig, Reject::ZeroEpoch));
    }
    let as32 = narrow(parts[P_RT]).ok_or((orig, Reject::GenMismatch))?;
    if o.table_part != parts[P_SHADOW] || o.dir_snapshot != as32 || o.ticket_snapshot != as32 {
        return Err((orig, Reject::GenMismatch));
    }
    if o.dir_epoch != o.ticket_epoch {
        return Err((orig, Reject::GenMismatch));
    }
    if !o.binding_ok {
        return Err((orig, Reject::BindingUnchecked));
    }
    Ok(())
}

pub fn route_c05(m: &C05Mirror, o: &C05Observed) -> Route {
    match route_c05_why(m, o) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

#[cfg(test)]
mod tests {
    // Written for the next compile round; NOT executed in R3links.
    use super::*;

    // DAY_SUN / LOW_SUN of period.rs, normalised by hand (|s|^2 - 1 within 4e-6).
    const DAY: [f32; 3] = [0.52874, 0.77213, 0.35249];
    const DUSK: [f32; 3] = [-0.41345, 0.14561, -0.89881];

    fn dirs() -> BlocksDirs {
        BlocksDirs { day: DAY.map(f32::to_bits), dusk: DUSK.map(f32::to_bits) }
    }
    fn mirror() -> C05Mirror {
        // Relight at gen 4 inherited Rt/Geometry from gen 3 (JC-01).
        (4, [7, 2, 1], [3, 3, 3, 4, 4, 0, 3, 0])
    }
    fn obs() -> C05Observed {
        C05Observed {
            sun: DAY,
            sun_w: 1.0,
            optics_x: 1.0,
            accel: 3,
            accel_geom: 7,
            blocks: 4,
            blocks_geom: 7,
            blocks_light: 2,
            blocks_dirs: dirs(),
            lights: 4,
            lights_light: 2,
            table_part: 4,
            dir_snapshot: 3,
            dir_epoch: 11,
            ticket_snapshot: 3,
            ticket_epoch: 11,
            binding_ok: true,
        }
    }

    #[test]
    fn direction_overflow_and_dependency() {
        let d = sun_dir([1e30, 1e30, 0.0]).unwrap();
        assert!((d[0] - 0.70710677).abs() < 1e-6 && (d[1] - 0.70710677).abs() < 1e-6);
        assert_eq!(sun_dir([0.0; 3]), None);
        assert_eq!(sun_dir([f32::NAN, 1.0, 0.0]), None);
        assert_eq!(sun_dir([f32::MAX, f32::MAX, f32::MAX]).map(|v| v[1] > 0.57), Some(true));
        assert_eq!(relight_scope(DAY, DAY), Relit::Same);
        let turn = [DAY[0], f32::from_bits(DAY[1].to_bits() + 1), DAY[2]];
        assert_eq!(relight_scope(DAY, turn), Relit::Whole);
        assert_eq!(relight_scope([f32::NAN; 3], [f32::NAN; 3]), Relit::Whole);
    }

    #[test]
    fn generic_reach_keeps_c05_semantics() {
        assert_eq!(shadow_reach(10.0, [0.0, -1.0, 0.0]), Some(0.0));
        assert_eq!(shadow_reach(10.0, [1.0, 0.02, 0.0]), None); // below ~3 deg: WHOLE
        assert_eq!(shadow_reach(f32::INFINITY, DAY), None);
        let r = shadow_reach(100.0, [1.0, 1.0, 0.0]).unwrap();
        assert!(r >= 100.0 && r < 100.001); // 45 deg
        assert!(shadow_reach(10.0, [1e30, 1e30, 0.0]).unwrap() >= 10.0); // C06-R2-09
        assert_eq!(shadow_bounds([0.0; 6], 0.0, [1.0, 0.02, 0.0]), None);
    }

    #[test]
    fn town_reach_bounded_at_grazing_sun() {
        let r = town_reach(300.0, [1.0, 0.001, 0.0]).unwrap();
        assert!(r <= 1150.001 && r > 1149.0);
        let r = town_reach(10.0, [1.0, 1.0, 0.0]).unwrap();
        assert!(r >= 10.12 && r < 10.2);
        assert_eq!(town_reach(10.0, [1.0, 0.0, 0.0]), None);
        assert_eq!(town_reach(10.0, [1.0, -0.1, 0.0]), None);
        let b = town_shadow_bounds([0.0, 0.0, 0.0, 10.0, 300.0, 10.0], 0.0, [1.0, 0.001, 0.0]).unwrap();
        assert!(b[0] <= -1150.0 - 8.0 + 0.01 && b[0] > -1150.0 - 8.0 - 2.0 && b[3] >= 18.0);
        assert!(b[1] <= -8.0 && b[4] >= 308.0);
        assert_eq!(town_shadow_bounds([1.0, 0.0, 0.0, 0.0, 1.0, 1.0], 0.0, DAY), None); // inverted box
    }

    #[test]
    fn blocks_direction_and_dirty_cells() {
        assert!(blocks_dir_ok(&dirs(), DAY, 1.0));
        assert!(blocks_dir_ok(&dirs(), DUSK, 0.24));
        assert!(!blocks_dir_ok(&dirs(), DUSK, 1.0)); // wrong field
        assert!(!blocks_dir_ok(&dirs(), [0.6, 0.8, 0.0], 1.0)); // arbitrary relight
        assert!(blocks_dir_ok(&dirs(), [0.6, 0.8, 0.0], 0.0)); // night: blocks unread
        assert!(!blocks_dir_ok(&dirs(), DAY, f32::NAN));
        let r = blocks_dirty([0.0, 0.0, 0.0, 10.0, 50.0, 10.0], [1.0, 0.0, 0.0]).unwrap();
        // caster cells 383..=384 (0.125 m pad crosses x=0), receivers shifted by -18, +-2
        assert_eq!((r.x0, r.x1, r.z0, r.z1), (383 - 18 - 2, 384 + 2, 383 - 2, 384 + 2));
        assert_eq!(blocks_dirty([1e6, 0.0, 1e6, 1e6 + 1.0, 1.0, 1e6 + 1.0], DAY), None);
        let e = blocks_dirty([-24576.0, 0.0, -24576.0, -24570.0, 1.0, -24570.0], [-1.0, 0.0, -1.0]).unwrap();
        assert_eq!((e.x0, e.z0), (0, 0));
    }

    #[test]
    fn route_from_c05() {
        let m = mirror();
        assert_eq!(route_c05(&m, &obs()), Route::Table);
        // C06-R2-01 tear: new geometry domain but inherited old AS
        assert_eq!(route_c05(&(4, [8, 2, 1], m.2), &obs()), Route::HoldPrevious);
        assert_eq!(route_c05(&m, &C05Observed { blocks: 2, ..obs() }), Route::HoldPrevious);
        // R7: blocks filed under Geometry is accepted; light domain is not compared
        assert_eq!(route_c05(&m, &C05Observed { blocks: 3, ..obs() }), Route::Table);
        assert_eq!(route_c05(&m, &C05Observed { blocks_light: 1, ..obs() }), Route::Table);
        assert_eq!(route_c05(&m, &C05Observed { blocks_geom: 6, ..obs() }), Route::HoldPrevious);
        // exact direction-free exceptions (218 source)
        assert!(blocks_component_direction_free(0) && !blocks_component_direction_free(BLOCK_DIR_COMPONENT));
        assert!(blocks_cell_direction_free(0, 400) && blocks_cell_direction_free(767, 400));
        assert!(blocks_cell_direction_free(19, 400) && !blocks_cell_direction_free(20, 400));
        assert!(!blocks_cell_direction_free(384, 384) && !blocks_cell_direction_free(-1, 0));
        assert_eq!(route_c05(&m, &C05Observed { lights_light: 1, ..obs() }), Route::HoldPrevious);
        assert_eq!(route_c05(&m, &C05Observed { sun: [0.6, 0.8, 0.0], ..obs() }), Route::Original); // R10
        assert_eq!(route_c05(&(4, m.1, [3, 3, 3, 4, 4, 0, 5, 0]), &obs()), Route::HoldPrevious); // part > gen
        assert_eq!(route_c05(&(4, m.1, [3, 3, 3, 4, 4, 0, 3, 1]), &obs()), Route::HoldPrevious); // reserved
        // stale scene beats "no table yet"
        let none = C05Observed { table_part: 0, dir_snapshot: 0, ticket_snapshot: 0, ..obs() };
        assert_eq!(route_c05(&m, &C05Observed { accel: 2, ..none }), Route::HoldPrevious);
        assert_eq!(route_c05(&m, &none), Route::Original);
        assert_eq!(route_c05(&m, &C05Observed { table_part: 3, ..obs() }), Route::Original);
        assert_eq!(route_c05(&m, &C05Observed { dir_epoch: 10, ..obs() }), Route::Original);
        assert_eq!(route_c05(&m, &C05Observed { optics_x: 0.5, ..obs() }), Route::Original);
        assert_eq!(route_c05(&m, &C05Observed { binding_ok: false, ..obs() }), Route::Original);
        assert_eq!(narrow(1 << 40), None);
    }
}
