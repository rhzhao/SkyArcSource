//! R30 S2. Single opaque city-AS face over an expanded closed cell.
//! Completed empty rows travel in the original pair of fine planes.
//! Either S3 or raster_dusk must include EVERY possible hit in S1's upper.
use super::dirty::Upload;
use super::layout::{Coarse, Fault, Rect, State, View, V, COARSE_AXIS_MAX, PAGE_CELLS, PAGE_SIDE};
use super::light07::{self, Cert, FrameGen, LightKey, Route, SceneExtra, PAD};
// One preflight for separate and fused paths. It applies P1 STEP_MIN/MAX,
// the per-axis FP32 error budget and the same uploaded basis for both planes.
use super::upper::{supported, BinGrid, FaceBin, ProjectedFace, Upper, MAX_VISITS};
use std::cell::OnceCell;
use std::sync::atomic::{AtomicU64, Ordering};

const MAX_COORD: f64 = 1_048_576.0;
// Same positive lower limit as C02 shadow07. The fused entry calls
// Lower::span directly, without going through either dusk rasterizer.
const LOW_SUN_SIN: f32 = 0.0523;
/// Local split raster, or the local scan when both page options are on.
pub const LOCAL_DUSK: bool = false;
/// Select raster_dusk instead of both split passes. No change to the ABI.
pub const PAGE_DUSK: bool = false;
/// Reuse face setup within a strip and allocation capacity between strips.
pub const STRIP_REUSE: bool = false;
/// No new assembly bit. Turning LOCAL_DUSK off restores R9 page order.
pub const TIGHT_DUSK: bool = LOCAL_DUSK && PAGE_DUSK && STRIP_REUSE;
// Local assembly rollback only. No change to the submitted table or ticket.
pub const LEGACY_DUSK_SCRATCH: bool = false;
/// Local assembly rollback for per-band cursor packing only.
pub const WIDE_DUSK_IDS: bool = false;
/// Isolated full-build trial. No implicit substitution in the indexed path.
pub const COARSE_DUSK: bool = false;
const SHORT_SCRATCH: bool = TIGHT_DUSK && !LEGACY_DUSK_SCRATCH;
/// Upper bound on the private page vector's payload per active worker.
pub const DUSK_PAGE_BUDGET: usize = 2 * 1024 * 1024;

type Point = [f64; 3];

// M2 rejects subnormal light inputs before fast-math can flush them to zero.
#[inline]
fn dusk_sun(sun: V) -> bool {
    // Mirror C02 shadow07::LOW_SUN_SIN even without optional host modules.
    light07::day_of(sun) == Some(false) && light07::guard_build(sun).is_ok()
        && sun[1] >= LOW_SUN_SIN
}

/// M2 supplies the actual direction, independently of the table header.
/// The frame, period, strength, blocks and generation gates remain C02's.
pub fn dusk_ready(view: &View, active: V) -> bool {
    active.map(f32::to_bits) == view.s.map(f32::to_bits)
        && dusk_sun(active) && supported(view)
}

// After directed FP64 -> FP32 rounding, make subnormal depth bounds
// conservative even if the reader flushes them to zero. Canonicalise
// depth zeros only. The uploaded light direction stays bit-exact.
#[inline]
fn storage_hi(z: f32) -> f32 {
    let bits = z.to_bits();
    if (bits & 0x7fff_ffff) >= f32::MIN_POSITIVE.to_bits() {
        z
    } else if bits != 0 && bits < 0x8000_0000 {
        f32::MIN_POSITIVE
    } else {
        0.0
    }
}

#[inline]
fn storage_lo(z: f32) -> f32 {
    let bits = z.to_bits();
    if (bits & 0x7fff_ffff) >= f32::MIN_POSITIVE.to_bits() {
        z
    } else if bits > 0x8000_0000 {
        -f32::MIN_POSITIVE
    } else {
        0.0
    }
}

#[derive(Clone, Copy)]
struct Plane {
    x: f64,
    y: f64,
    c: f64,
}

impl Plane {
    #[inline]
    fn edge(a: Point, [x, y]: [f64; 2]) -> Self {
        Self {
            x,
            y,
            c: -(x * a[0] + y * a[1]),
        }
    }

    // The minimising corner for a linear form depends only on its signs.
    // Thus the three edge tests cover the closed rectangle, including its interior.
    #[inline]
    fn minimum(self, lo: [f64; 2], hi: [f64; 2]) -> f64 {
        let u = if self.x < 0.0 { hi[0] } else { lo[0] };
        let v = if self.y < 0.0 { hi[1] } else { lo[1] };
        self.x * u + self.y * v + self.c
    }
}

struct Cover {
    min: [f64; 2],
    max: [f64; 2],
    edges: [Plane; 3],
    depth: Plane,
    floor: f64,
    ceiling: f64,
    scale: f64,
    edge_guard: f64,
}

/// Prepare only for the current projection. None inside Lower means a valid AS
/// triangle which must still participate in S1 but cannot witness a shadow.
pub struct Lower(Option<Cover>);

impl Lower {
    /// Identical SS07 projection to S1. XY are in fine-cell units, Z is in
    /// metres. Bad inputs invalidate the build, not just a single primitive.
    #[inline]
    pub fn new(tri: [Point; 3]) -> Option<Self> {
        Some(Self::from_face(&ProjectedFace::new(tri)?))
    }

    /// Consume S1's checked projection directly. One face supplies BOTH
    /// bounds, but the S1 edge slack and clipped support box are not shared.
    #[inline]
    pub fn from_face(face: &ProjectedFace) -> Self {
        // Even a single padded fine cell spans more than one unit on BOTH
        // axes. Reject slivers before computing the depth slopes. This cannot
        // remove a triangle from the S1 ceiling or the separate allMin column.
        if face.max[0] - face.min[0] <= 1.0 || face.max[1] - face.min[1] <= 1.0 {
            return Self(None);
        }
        let [a, b, c] = face.tri;
        let [nx, ny, area] = face.normal;
        let scale = face.scale;
        // SS07 stability and minimum area gates, tightened for cancellation.
        // For coordinates bounded by scale each determinant uses differences
        // <= 2*scale and two products. Also cover affine evaluation roundoff.
        let edge_guard = 1e-6 + 128.0 * f64::EPSILON * scale * scale;
        let norm2 = nx * nx + ny * ny + area * area;
        if !(area.abs() > 0.001 + edge_guard && area * area > 1e-10 * norm2.max(1.0)) {
            return Self(None);
        }

        let edges = [
            Plane::edge(a, face.edges[0]),
            Plane::edge(b, face.edges[1]),
            Plane::edge(c, face.edges[2]),
        ];
        let x = -nx / area;
        let y = -ny / area;
        // As in S1, fix the rounded slopes first. Place this plane below
        // ALL three vertices, hence below every convex combination of them.
        // A poor slope can only loosen the bound. Include FP64 dot-product
        // and residual roundoff at both the vertices and the support corner.
        let residual = |v: Point| v[2] - (x * v[0] + y * v[1]);
        let slack = 32.0 * f64::EPSILON * MAX_COORD * (1.0 + x.abs() + y.abs());
        let depth = Plane {
            x,
            y,
            c: residual(a).min(residual(b)).min(residual(c)) - slack,
        };
        Self(Some(Cover {
            min: [face.min[0], face.min[1]],
            max: [face.max[0], face.max[1]],
            edges,
            depth,
            floor: face.min[2],
            ceiling: face.max[2],
            scale,
            edge_guard,
        }))
    }

    /// Candidate cells for a witness only. Never use this shrunken rectangle
    /// for S1, allMin, binning or invalidation. Those need the OUTER span.
    /// Call after supported(view), rect validation and ProjectedFace::project.
    #[inline]
    pub fn span(&self, view: &View, rect: Rect) -> Option<Rect> {
        // S3 has already checked the basis. No low-sun lower witness,
        // even in fused mode. Its independent upper pass still runs.
        if !(view.s[1] >= LOW_SUN_SIN) {
            return None;
        }
        self.inset(view, rect, [PAD / view.dx, PAD / view.dy])
    }

    #[inline]
    fn inset(&self, view: &View, rect: Rect, pad: [f64; 2]) -> Option<Rect> {
        let f = self.0.as_ref()?;
        // The world-space normal must also be stable. With cell-space
        // z slopes gx,gy the metric slopes are gx/dx,gy/dy respectively.
        if !f.stable(view) {
            return None;
        }
        let axis = |k: usize, start: u32, end: u32| {
            let left = (f.min[k] + pad[k]).ceil();
            let right = (f.max[k] - pad[k]).floor();
            // x - pad >= min and x + 1 + pad <= max. Equality at
            // an actual edge still fails the subsequent strict edge test.
            (start.max(left as u32), end.min(right as u32))
        };
        let (y0, y1) = axis(1, rect.y0, rect.y1);
        if y0 >= y1 {
            return None;
        }
        let (x0, x1) = axis(0, rect.x0, rect.x1);
        (x0 < x1).then_some(Rect { x0, y0, x1, y1 })
    }

    /// lo/hi MUST include PAD / [dx,dy] on BOTH sides. Never pass a
    /// box clipped to the triangle. None never proves empty.
    #[inline]
    pub fn lower(&self, lo: [f64; 2], hi: [f64; 2]) -> Option<f32> {
        let face = self.0.as_ref()?;
        if !(hi[0] - lo[0] > 1.0 && hi[1] - lo[1] > 1.0) {
            return None;
        }
        if !face.inside(lo, hi) {
            return None;
        }
        face.bound(lo, hi)
    }
}

impl Cover {
    #[inline]
    fn stable(&self, view: &View) -> bool {
        let gx = self.depth.x / view.dx;
        let gy = self.depth.y / view.dy;
        1.0 > 1e-10 * (gx * gx + gy * gy + 1.0)
    }

    // Each cell is padded by the entire metre-space error budget.
    #[inline]
    fn inside(&self, lo: [f64; 2], hi: [f64; 2]) -> bool {
        let face = self;
        lo[0] >= -face.scale
            && lo[1] >= -face.scale
            && hi[0] <= face.scale
            && hi[1] <= face.scale
            && face.edges.iter().all(|e| e.minimum(lo, hi) > face.edge_guard)
    }

    #[inline]
    fn bound(&self, lo: [f64; 2], hi: [f64; 2]) -> Option<f32> {
        let face = self;
        let min_z = face.depth.minimum(lo, hi);
        if !min_z.is_finite() {
            return Some(light07::UNKNOWN[1]);
        }
        if min_z > face.ceiling {
            return None;
        }
        // Both the global vertex minimum and local plane minimum bound z.
        let bound = storage_lo(light07::conservative_down(min_z.max(face.floor) - PAD));
        // Propagate a numeric failure through both rasterizers. None here
        // means a geometric miss only, never an unusable encoded depth.
        Some(if light07::zok(bound) { bound } else { light07::UNKNOWN[1] })
    }
}

/// CPU counterpart of the dusk shortcut AFTER S6 authorisation, C02 frame
/// routing and the original town_sun gates. A false return never authorises
/// use of stale blocks. S5's independent allMin does not participate here.
/// The caller supplies a resident, complete range from the current page, or
/// None on stale/unknown. Never use the lower witness alone for the far gate.
#[inline]
pub fn near_blocked(key: &LightKey, frame: &FrameGen, p: V, range: Option<[f32; 2]>) -> bool {
    let Some([upper, lower]) = range else {
        return false;
    };
    light07::rt_gate(frame.optics_x)
        && light07::sun_gate(frame.sun_w)
        && frame.sun_w <= 0.5 // C02 blocks selector must also be dusk
        && dusk_sun(frame.sun)
        && light07::zok(upper)
        && light07::zok(lower)
        && !light07::zero_pair(upper, lower)
        && lower <= upper
        && light07::certify(key, frame, p, range, None) == Cert::Dark
}

/// Final CPU decision for an actual receiver. Keep a stale scene distinct
/// from an unavailable shortcut, even for an absent range or disabled RT.
/// scene.passes must describe every actual consumer, including mirrors.
pub fn scene_dark(
    key: &LightKey,
    frame: &FrameGen,
    scene: &SceneExtra<'_>,
    p: V,
    range: Option<[f32; 2]>,
) -> Result<(), Route> {
    match light07::route_scene(frame, scene) {
        Route::Table if !scene.passes.is_empty() && near_blocked(key, frame, p, range) => Ok(()),
        Route::HoldPrevious => Err(Route::HoldPrevious),
        _ => Err(Route::Original),
    }
}

/// A completed coarse proof can settle the ray before any fine-page read.
/// The caller has validated DIR and located the receiver's own coarse entry.
#[inline]
pub fn coarse_dark(key: &LightKey, frame: &FrameGen, p: V, entry: Option<Coarse>) -> bool {
    let Some(e) = entry else { return false };
    // page == code == 0 is a valid *coarse* proof even with a zero
    // logical pool. Never derive a capacity from an aligned byte length.
    let page_ok = if e.page == 0 { e.code() == 0 } else { e.code() != 0 };
    // DirBuf::get has already stripped any row bits. A raw encoded page
    // or a row-bearing Cover cannot be used as a decoded coarse entry.
    e.page <= super::layout::PAGE_MASK && page_ok
        && e.state() == State::Cover
        && near_blocked(key, frame, p, Some([e.hi, e.lo]))
}

/// Build a complete strip of fine cells. The input set is the immutable city
/// AS stream, or its conservative strip subset. All old witnesses are discarded
/// even on incremental rebuild: deletion may reveal a different blocker.
/// None means the entire strip (including coarse entries) must be UNKNOWN.
pub fn lower(view: &View, tris: &[V], rect: Rect, lo: &mut [f32]) -> Option<u64> {
    lower_impl(view, tris, rect, lo, LOCAL_DUSK)
}

/// Explicit opt-in with the same input, failure and visit contract as lower.
pub fn lower_local(view: &View, tris: &[V], rect: Rect, lo: &mut [f32]) -> Option<u64> {
    lower_impl(view, tris, rect, lo, true)
}

fn lower_impl(view: &View, tris: &[V], rect: Rect, lo: &mut [f32], local: bool) -> Option<u64> {
    let visits = if tris.is_empty() || tris.len() % 3 != 0 {
        None
    } else {
        let faces = tris.chunks_exact(3).map(|t| Some([t[0], t[1], t[2]]));
        raster(view, faces, rect, lo, local)
    };
    finish(visits, lo)
}

/// Optional low-sun profile for the shared S6 request, never a private
/// S2 remap. Preserve the 3072 m by 1024 m footprint and number of cells.
/// At low elevation the V axis is nearly vertical. Spend more cells on V.
pub fn dusk_view(sun: V, centre: [f64; 3]) -> Option<View> {
    if !dusk_sun(sun) {
        return None;
    }
    let view = View::new(sun, centre, [1536, 2048], 2.0, 0.5).ok()?;
    dusk_ready(&view, sun).then_some(view)
}

/// Optional JC-R2-02 split path. A single live upload owns the projection.
/// Scratch holds only S1's conservative outer intervals. All mutable slots
/// are filled before any bin is exposed, including out-of-grid triangles.
/// Do not carry this object over to another request, even at equal sizes.
pub struct DuskBins<'a> {
    req: &'a Upload,
    rows: u32,
    points: &'a [V],
    bins: &'a [FaceBin],
    counts: Vec<i64>,
}

impl<'a> DuskBins<'a> {
    pub fn prepare(
        req: &'a Upload,
        active: V,
        rows: u32,
        points: &'a [V],
        scratch: &'a mut [FaceBin],
    ) -> Option<Self> {
        req.bin_key(points.len(), rows)?;
        if !dusk_ready(req.view(), active)
            || req.key().inputs.projection.sun != active.map(f32::to_bits)
            || scratch.len().checked_mul(3)? != points.len()
        {
            return None;
        }
        let grid = BinGrid::active(req.view(), rows, active)?;
        // Independent cardinalities for detecting truncated CSR slices.
        // One signed difference per band plus an end sentinel. At most
        // u32::MAX faces, thus the i64 prefix sum cannot overflow.
        let n = req.view().grid[1].div_ceil(rows) as usize;
        let mut counts = Vec::new();
        counts.try_reserve_exact(n + 1).ok()?;
        counts.resize(n + 1, 0_i64);
        for (i, (dst, tri)) in scratch.iter_mut().zip(points.chunks_exact(3)).enumerate() {
            if i % 1024 == 0 && !req.live() {
                return None;
            }
            *dst = grid.project([tri[0], tri[1], tri[2]])?;
            let [first, last] = dst.bands();
            if first <= last {
                *counts.get_mut(usize::from(first))? += 1;
                *counts.get_mut(usize::from(last) + 1)? -= 1;
            }
        }
        let mut sum = 0_i64;
        for c in &mut counts {
            sum += *c;
            *c = sum;
        }
        req.live().then_some(Self { req, rows, points, bins: scratch, counts })
    }

    /// P2 builds the full row-band CSR from bands(), in source order.
    /// Same list for every dirty X run in a band, including offscreen faces.
    pub fn bins(&self) -> Option<&[FaceBin]> {
        self.req.live().then_some(self.bins)
    }

    /// Read only this upload's immutable points. Reject malformed band
    /// lists. Strict order, membership and exact cardinality together
    /// prove completeness. A genuinely empty CSR band is handled by P2.
    pub fn lower(&self, rect: Rect, ids: &[u32], lo: &mut [f32]) -> Option<u64> {
        let visits = self.raster_band(rect, ids, lo).filter(|_| self.req.live());
        finish(visits, lo)
    }

    fn raster_band(&self, rect: Rect, ids: &[u32], lo: &mut [f32]) -> Option<u64> {
        let bins = self.bins()?;
        let band = strip_index(self.req.view().grid, self.rows, rect).ok()?;
        if ids.is_empty()
            || usize::try_from(*self.counts.get(band as usize)?).ok()? != ids.len()
        {
            return None;
        }
        let mut previous = None;
        let faces = ids.iter().enumerate().filter_map(|(i, &id)| {
            if (i % 1024 == 0 && !self.req.live()) || previous.is_some_and(|p| p >= id) {
                return Some(None);
            }
            previous = Some(id);
            let Some(&bin) = bins.get(id as usize) else { return Some(None) };
            let [first, last] = bin.bands();
            if band < u32::from(first) || band > u32::from(last) {
                return Some(None);
            }
            if !bin.touches_x(rect) {
                return None;
            }
            // id < bins.len(), and 3 * bins.len() == points.len().
            let k = 3 * id as usize;
            Some(Some([self.points[k], self.points[k + 1], self.points[k + 2]]))
        });
        raster(self.req.view(), faces, rect, lo, LOCAL_DUSK)
    }
}

fn finish(visits: Option<u64>, lo: &mut [f32]) -> Option<u64> {
    if visits.is_none() {
        lo.fill(light07::UNKNOWN[1]);
    }
    visits
}

// A missing item signals invalid input, distinct from skipping a disjoint
// face. Both sources share the same numerical path and visit accounting.
fn raster(
    view: &View,
    faces: impl Iterator<Item = Option<[V; 3]>>,
    rect: Rect,
    lo: &mut [f32],
    local: bool,
) -> Option<u64> {
    if !supported(view)
        || (light07::day_of(view.s) == Some(false) && !dusk_sun(view.s))
        || rect.x0 >= rect.x1
        || rect.y0 >= rect.y1
        || rect.x1 > view.grid[0]
        || rect.y1 > view.grid[1]
        || !rect.aligned()
        || rect.w().checked_mul(rect.h())? != lo.len()
        || !lo.iter().all(|&z| z == light07::EMPTY[1])
    {
        return None;
    }
    if local && dusk_sun(view.s) {
        return local_pages(view, faces, rect, lo);
    }
    let stride = rect.w();
    let rx = PAD / view.dx;
    let ry = PAD / view.dy;
    let mut visits = 0_u64;
    for tri in faces {
        let projected = ProjectedFace::project(view, tri?)?;
        let face = Lower::from_face(&projected);
        let Some(Rect { x0, y0, x1, y1 }) = face.span(view, rect) else {
            continue;
        };
        visits = visits.checked_add(u64::from(x1 - x0) * u64::from(y1 - y0))?;
        if visits > MAX_VISITS {
            return None;
        }
        for j in y0..y1 {
            let start = (j - rect.y0) as usize * stride + (x0 - rect.x0) as usize;
            let row = &mut lo[start..start + (x1 - x0) as usize];
            let bottom = f64::from(j) - ry;
            let top = f64::from(j + 1) + ry;
            for (i, dst) in (x0..x1).zip(row) {
                let a = [f64::from(i) - rx, bottom];
                let b = [f64::from(i + 1) + rx, top];
                if let Some(bound) = face.lower(a, b) {
                    if !light07::zok(bound) {
                        return None;
                    }
                    *dst = (*dst).max(bound);
                }
            }
        }
    }
    Some(visits)
}

// Both reductions borrow exactly this order and the same original stream.
// A page stores a cursor, never a triangle or an unchecked global face id.
// Dense callers have the identity order. An empty indexed order is invalid.
struct DuskSource<'a> {
    tris: &'a [V],
    ids: Option<&'a [u32]>,
}

impl DuskSource<'_> {
    fn len(&self) -> usize {
        self.ids.map_or(self.tris.len() / 3, |ids| ids.len())
    }

    #[inline]
    fn id_at(&self, cursor: u32) -> Result<u32, Fault> {
        let id = match self.ids {
            Some(order) => *order.get(cursor as usize).ok_or(Fault::Check)?,
            None => cursor,
        };
        if id as usize >= self.tris.len() / 3 {
            return Err(Fault::Check);
        }
        Ok(id)
    }
}

// Only pass one face by value to S1. Neither path owns expanded vertices.
#[inline]
fn project_id(view: &View, tris: &[V], id: u32) -> Result<ProjectedFace, Fault> {
    let start = (id as usize).checked_mul(3).ok_or(Fault::Size)?;
    let end = start.checked_add(3).ok_or(Fault::Size)?;
    let tri: &[V; 3] = tris.get(start..end).and_then(|p| p.try_into().ok())
        .ok_or(Fault::Check)?;
    ProjectedFace::project(view, *tri).ok_or(Fault::NonFinite)
}

// Two explicit contenders and a conservative ceiling for the rest.
#[derive(Clone, Copy)]
struct Lead {
    cursor: u32,
    hi: f32,
}

impl Lead {
    const NONE: Self = Self { cursor: u32::MAX, hi: light07::EMPTY[0] };
}

#[derive(Clone, Copy)]
struct DuskPage {
    first: Lead,
    second: Lead,
    rest: f32,
    // One bit per possibly occupied row. Its complement is meaningful
    // only after collect_pages succeeds for the complete gather.
    possible: u8,
}

impl DuskPage {
    const EMPTY: Self = Self {
        first: Lead::NONE, second: Lead::NONE, rest: light07::EMPTY[0], possible: 0,
    };

    // Only after the complete gather. Missing lower evidence, an empty
    // allocation or a missing physical page never establishes this state.
    fn proven_empty(&self) -> bool {
        self.possible == 0 && self.first.cursor == u32::MAX && self.second.cursor == u32::MAX
            && self.first.hi == light07::EMPTY[0] && self.second.hi == light07::EMPTY[0]
            && self.rest == light07::EMPTY[0]
    }

    fn insert(&mut self, mut item: Lead) {
        if item.hi > self.first.hi {
            std::mem::swap(&mut item, &mut self.first);
        }
        if item.hi > self.second.hi {
            std::mem::swap(&mut item, &mut self.second);
        }
        self.rest = self.rest.max(item.hi);
    }
}

// Ordinary wide scans use explicit pages. Tight and compact scans borrow
// the not-yet-written first row of each output page until its resolution.
const INLINE_PAGES: usize = 4;
const PAGE_STRIDE: usize = std::mem::size_of::<DuskPage>();
const MAX_PAGES: usize = DUSK_PAGE_BUDGET / PAGE_STRIDE;

/// Private heap allowance for one initially empty worker, given the
/// largest rectangle it can receive (in coarse pages). Stack separate.
pub fn dusk_peak_bytes(max_pages: usize) -> usize {
    if max_pages <= INLINE_PAGES {
        return 0;
    }
    max_pages.min(MAX_PAGES).next_power_of_two().min(MAX_PAGES) * PAGE_STRIDE
}

/// Heap payload for a fresh worker. An existing worker also retains its
/// prior capacity. Count max(scratch.bytes(), this estimate), not their sum.
pub fn dusk_peak_bytes_checked(max_pages: usize) -> Result<usize, Fault> {
    if max_pages > MAX_PAGES {
        return Err(Fault::Budget);
    }
    if max_pages <= INLINE_PAGES || mask_words(max_pages) != 0 {
        return Ok(0);
    }
    // The checked rectangle already gives the exact number of records.
    // prepare drops a smaller allocation before asking for this many.
    max_pages.checked_mul(PAGE_STRIDE).ok_or(Fault::Size)
}

// The same class selects the const-generic stack frame and prices it.
const FULL_MASK: usize = MAX_WORDS + MAX_WORDS / 64;

fn mask_words(pages: usize) -> usize {
    if !TIGHT_DUSK || pages == 0 || pages > MAX_WORDS * 64 {
        return 0;
    }
    match pages.div_ceil(64) {
        1 => 2,
        2..=4 => 5,
        5..=16 => 17,
        // One summary word plus exactly 24 / 48 occupancy words for
        // 64 fine rows of the anisotropic / isotropic dusk layout.
        17..=24 if SHORT_SCRATCH => 25,
        25..=48 if SHORT_SCRATCH => 49,
        17..=128 => 130,
        _ => FULL_MASK,
    }
}

fn check_bands(grid: [u32; 2], strip_rows: u32) -> Result<(), Fault> {
    if strip_rows == 0 || strip_rows % PAGE_SIDE != 0
        || grid.iter().any(|&n| n == 0 || n % PAGE_SIDE != 0 || n / PAGE_SIDE > COARSE_AXIS_MAX)
    {
        return Err(Fault::Grid);
    }
    Ok(())
}

// Replay either ordinary or paired scatter in original face order, with
// one independent cursor per band. Never reproject the point stream.
#[inline(never)]
fn replay_bands<const N: usize>(
    band: &[[u16; 2]], start: &[u32], list: &[u32],
) -> Result<(), Fault> {
    let count = start.len() - 1;
    let mut cursors = [0u32; N];
    let next = cursors.get_mut(..count).ok_or(Fault::Size)?;
    next.copy_from_slice(&start[..count]);
    let ends = &start[1..];
    for (id, &[lo, hi]) in band.iter().enumerate() {
        if [lo, hi] == [1, 0] {
            continue;
        }
        if lo > hi || usize::from(hi) >= count {
            return Err(Fault::Check);
        }
        for row in usize::from(lo)..=usize::from(hi) {
            let at = next[row];
            // Check the end of THIS row before looking at the next id.
            // A matching id at the start of the next row is not evidence.
            if at >= ends[row] || list.get(at as usize).copied() != Some(id as u32) {
                return Err(Fault::Check);
            }
            next[row] = at + 1; // at < ends[row] <= u32::MAX
        }
    }
    if &*next != ends {
        return Err(Fault::Check);
    }
    Ok(())
}

/// Shared day/dusk gate called once by the owner of the job borrow.
/// P2 must pin the exact original stream, view, row height and snapshot
/// behind band. These intervals alone cannot authenticate their source.
pub fn check_dusk_csr(
    grid: [u32; 2], strip_rows: u32, vertices: usize,
    band: &[[u16; 2]], start: &[u32], list: &[u32],
) -> Result<(), Fault> {
    check_bands(grid, strip_rows)?;
    let count = grid[1].div_ceil(strip_rows) as usize;
    if vertices == 0 || vertices % 3 != 0 || vertices / 3 != band.len()
        || band.len() > u32::MAX as usize || start.len() != count + 1
        || start[0] != 0 || start[count] as usize != list.len()
    {
        return Err(Fault::Size);
    }
    // Validate the complete partition first, including repeated offsets
    // in a run of empty bands. Each face can occur at most once per row.
    if start.windows(2).any(|p| p[1] < p[0] || (p[1] - p[0]) as usize > band.len()) {
        return Err(Fault::Check);
    }
    // An all-empty scatter is possible only if every original face has
    // the canonical miss interval. A truncated segment cannot grant it.
    if list.is_empty() {
        return if band.iter().all(|&span| span == [1, 0]) {
            Ok(())
        } else {
            Err(Fault::Check)
        };
    }
    // Include 32-row dusk bands. The larger cursor frame is used only
    // during this one job-level borrow, before workers start.
    if count <= 32 {
        return replay_bands::<32>(band, start, list);
    }
    if count <= 64 {
        return replay_bands::<64>(band, start, list);
    }
    // Many narrow bands: retain the R16 constant-space proof. Strict
    // order plus membership gives a duplicate-free subset. Equal size
    // proves equality, including rows with no expected members.
    let mut expected = 0usize;
    for &[lo, hi] in band {
        if [lo, hi] == [1, 0] {
            continue;
        }
        if lo > hi || hi as usize >= count {
            return Err(Fault::Check);
        }
        expected = expected.checked_add(usize::from(hi - lo) + 1).ok_or(Fault::Size)?;
    }
    if expected != list.len() {
        return Err(Fault::Check);
    }
    for (row, bounds) in start.windows(2).enumerate() {
        let ids = list.get(bounds[0] as usize..bounds[1] as usize).ok_or(Fault::Size)?;
        let mut previous = None;
        for &id in ids {
            let &[lo, hi] = band.get(id as usize).ok_or(Fault::Check)?;
            if row < usize::from(lo) || row > usize::from(hi)
                || previous.is_some_and(|last| last >= id)
            {
                return Err(Fault::Check);
            }
            previous = Some(id);
        }
    }
    Ok(())
}

// Both the split and the shared Indexed route use this geometry gate.
// Membership of a local run in the live S6 grant is still checked by its
// owner. A one-page row does not by itself imply a full-build tail.
fn strip_index(grid: [u32; 2], strip_rows: u32, rect: Rect) -> Result<u32, Fault> {
    check_bands(grid, strip_rows)?;
    if !rect.aligned() || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
        || rect.x1 > grid[0] || rect.y1 > grid[1]
        || rect.y0 / strip_rows != (rect.y1 - 1) / strip_rows
    {
        return Err(Fault::Grid);
    }
    // P2 issues complete full-width strips (the tail can be shorter).
    // S6 local repairs are exactly one page row high. Do not silently
    // accept an arbitrary sub-rectangle just because its band is empty.
    let row = rect.y0 / strip_rows;
    let first = row * strip_rows;
    let last = first + (grid[1] - first).min(strip_rows);
    let whole = rect.x0 == 0 && rect.x1 == grid[0] && rect.y0 == first && rect.y1 == last;
    if !whole && rect.y1 - rect.y0 != PAGE_SIDE {
        return Err(Fault::Grid);
    }
    Ok(row)
}

// P2 may schedule the focus band first. Its position in the schedule
// is never a page offset. Derive the band from global fine coordinates.
fn full_band(grid: [u32; 2], rows: u32, rect: Rect) -> Result<u32, Fault> {
    let index = strip_index(grid, rows, rect)?;
    if rect.x0 != 0 || rect.x1 != grid[0] || rect.y0 % rows != 0
        || rect.h() != rows.min(grid[1] - rect.y0) as usize
    {
        return Err(Fault::Grid);
    }
    Ok(index)
}

/// The owner must have checked the complete immutable CSR and its
/// generation first. Never turn a missing offset into an empty band.
pub fn dusk_band<'a>(
    grid: [u32; 2], strip_rows: u32, rect: Rect, start: &[u32], list: &'a [u32],
) -> Result<&'a [u32], Fault> {
    let row = strip_index(grid, strip_rows, rect)?;
    let count = grid[1].div_ceil(strip_rows) as usize;
    if start.len() != count + 1 || start[0] != 0 || start[count] as usize != list.len() {
        return Err(Fault::Size);
    }
    let i = row as usize;
    if start[i] > start[i + 1] || (i > 0 && start[i - 1] > start[i])
        || (i + 1 < count && start[i + 1] > start[i + 2])
    {
        return Err(Fault::Check);
    }
    list.get(start[i] as usize..start[i + 1] as usize).ok_or(Fault::Size)
}

// Includes the exit receipt handle even for idle and empty-only workers.
const ONE_SHOT: bool = dusk_metered(false, false) && !STRIP_REUSE;
type LocalMeter = std::cell::Cell<Option<(u64, u64)>>;
const WORKER: usize = std::mem::size_of::<DuskWorker<'static>>()
    + if ONE_SHOT { std::mem::size_of::<LocalMeter>() } else { 0 };

/// Also charge this object on other routes if the closure constructs it.
pub const fn dusk_worker_base() -> u64 {
    WORKER as u64
}

/// Only for closures that actually instantiate the plain, idle scratch.
/// This belongs to ordinary worker storage, outside the page receipt.
pub const fn dusk_plain_worker_base() -> u64 {
    std::mem::size_of::<DuskScratch>() as u64
}

/// Shared by the worker dispatch, S3 raster and preflight. Reuse only
/// changes the lifetime of the allocation, never who pays for the strip.
pub const fn dusk_metered(day: bool, fused: bool) -> bool {
    !day && !fused && PAGE_DUSK
}

/// Split an inclusive batch once. Never infer a worker count from bytes.
pub fn dusk_worker_parts(workers: usize, total: u64) -> Result<[u64; 2], Fault> {
    if workers > 64 || workers == 0 && total != 0 {
        return Err(Fault::Check);
    }
    if total == u64::MAX {
        return Err(Fault::Budget);
    }
    let fixed = dusk_worker_base().checked_mul(workers as u64).ok_or(Fault::Size)?;
    Ok([fixed, total.checked_sub(fixed).ok_or(Fault::Check)?])
}

/// Classify the actual joined closures. The result belongs exclusively
/// to plain_workers OR dusk, never both. Only dusk enters dusk_peak.
pub fn dusk_worker_charge(
    workers: usize, day: bool, fused: bool, tracked_peak: u64,
) -> Result<u64, Fault> {
    if dusk_metered(day, fused) {
        dusk_worker_parts(workers, tracked_peak)?;
        return Ok(tracked_peak);
    }
    if workers > 64 || tracked_peak != 0 {
        return Err(Fault::Check);
    }
    dusk_plain_worker_base().checked_mul(workers as u64).ok_or(Fault::Size)
}

/// Observed [plain, dusk] for ONE joined scope. The caller still checks
/// the expected schedule, original job ticket and approved columns. A
/// forecast, a missing count or an incomplete join is not a receipt.
pub fn worker_observed(
    day: bool, fused: bool, started: usize, exited: usize, tracked_peak: u64,
) -> Result<[u64; 2], Fault> {
    if started != exited {
        return Err(Fault::Check);
    }
    let bytes = dusk_worker_charge(exited, day, fused, tracked_peak)?;
    Ok(if dusk_metered(day, fused) { [0, bytes] } else { [bytes, 0] })
}

/// Pre-ticket trial only. Reprice the window, gather, shared workspace
/// and both directions with the resulting schedule before issuing a grant.
pub fn dusk_worker_limit(
    limit: u64, fixed: u64, unit: u64, requested: usize,
) -> Result<usize, Fault> {
    if unit == 0 || requested == 0 || requested > 64 || limit == u64::MAX {
        return Err(Fault::Check);
    }
    let slots = limit.checked_sub(fixed).ok_or(Fault::Budget)? / unit;
    if slots == 0 {
        return Err(Fault::Budget);
    }
    Ok(slots.min(requested as u64) as usize)
}
// The stage descriptor and the collection OR resolution view are only
// needed on ranked strips. Neither view owns another array.
const PAGE_VIEW: usize = {
    let write = std::mem::size_of::<PageStore<'static>>();
    let read = std::mem::size_of::<PageInput<'static>>();
    if write > read { write } else { read }
};
// A singleton owns exactly one immutable face. Only ranked runs need
// the second face, the decoded record and a collection/resolution view.
const SINGLE: usize = std::mem::size_of::<FaceSlot<'static>>()
    + std::mem::size_of::<Strip<'static>>()
    + std::mem::size_of::<Witness<'static, 'static>>();
const RANKED: usize = std::mem::size_of::<FaceSlot<'static>>() + PAGE_STRIDE + PAGE_VIEW
    + std::mem::size_of::<BandFold>();
const STAGING: usize = std::mem::size_of::<Stage>();
const RESOLVE: usize = SINGLE + RANKED
    + if ONE_SHOT { std::mem::size_of::<OneShotScratch>() } else { 0 };

fn scan_bytes(pages: usize) -> Result<usize, Fault> {
    let words = mask_words(pages);
    if words == 0 {
        return Ok(0);
    }
    let mask = words.checked_mul(std::mem::size_of::<u64>()).ok_or(Fault::Size)?;
    std::mem::size_of::<LocalScan<'static>>().checked_add(mask).ok_or(Fault::Size)
}

/// Preflight one non-fused dusk page worker, before bins or strips exist.
/// Short scratch releases ordinary storage before the masked stack frame.
/// Legacy scratch can retain it for a smaller run.
/// X and Y are layout axes, never sorted by pitch or physical distance.
pub fn dusk_bytes_per_thread(grid: [u32; 2], strip_rows: u32) -> Result<u64, Fault> {
    check_bands(grid, strip_rows)?;
    let pages = ((grid[0] / PAGE_SIDE) as usize)
        .checked_mul((grid[1].min(strip_rows) / PAGE_SIDE) as usize).ok_or(Fault::Size)?;
    let heap = dusk_peak_bytes_checked(pages)?;
    let scan = scan_bytes(pages.min(MAX_WORDS * 64))?;
    // Wide unmasked strips use the heap or inline pages, never a Stage.
    // A compact strip always drops the wide heap first. Only the legacy
    // masked wide path can carry the previous heap into a staged call.
    let staged = if scan != 0 || BandIds::for_len(Some(2)).compact() {
        STAGING.checked_add(scan).ok_or(Fault::Size)?
    } else {
        0
    };
    let extra = if scan != 0 && !SHORT_SCRATCH {
        heap.checked_add(staged).ok_or(Fault::Size)?
    } else {
        heap.max(staged)
    };
    let bytes = WORKER.checked_add(RESOLVE).and_then(|n| n.checked_add(extra))
        .ok_or(Fault::Size)?;
    u64::try_from(bytes).map_err(|_| Fault::Size)
}

/// Same recipe as S3 Indexed::borrow_for. The owner separately checks
/// the actual sun, immutable AS and BinTag, and locks the route on failure.
pub fn dusk_indexed_ok(flags: u32, fused: bool, quad_off: bool, projection: bool) -> bool {
    use super::layout::{FLAG_LOWER, FLAG_UPPER};
    dusk_metered(false, fused) && STRIP_REUSE && quad_off && !projection
        && (flags == FLAG_UPPER || flags == (FLAG_UPPER | FLAG_LOWER))
}

/// P2 PeakSpec unit price. The caller chooses this independently for
/// each actual schedule. A true argument commits the dusk job to Indexed
/// or rejection. It is never authority to discard the gather reservation.
pub fn dusk_tier_bytes_per_thread(
    grid: [u32; 2], rows: u32, triangles: usize, dusk_indexed: bool,
) -> Result<u64, Fault> {
    if dusk_indexed {
        dusk_indexed_bytes_per_thread(grid, rows, triangles)
    } else {
        dusk_bytes_per_thread(grid, rows)
    }
}

/// Price the dedicated page account when P2 instantiates a tracked worker
/// only on this route. None is a pre-ticket upper bound; a live job must
/// have an actual direction. No indexed discount before direction lock.
pub fn dusk_page_unit(
    grid: [u32; 2], rows: u32, triangles: usize, day: Option<bool>, fused: bool, indexed: bool,
) -> Result<u64, Fault> {
    if !dusk_metered(day.unwrap_or(false), fused) {
        return Ok(0);
    }
    dusk_tier_bytes_per_thread(grid, rows, triangles, day == Some(false) && indexed)
}

/// Same route choice as P2 dispatch, before spawning workers. Unknown
/// direction may use either object, but may not claim the indexed rate.
pub fn dusk_worker_unit(
    grid: [u32; 2], rows: u32, triangles: usize, day: Option<bool>, fused: bool, indexed: bool,
) -> Result<u64, Fault> {
    let page = dusk_page_unit(grid, rows, triangles, day, fused, indexed)?;
    Ok(page.max(dusk_plain_worker_base()))
}

/// Candidate only, before reserving a direction. Return replacement
/// [plain_workers, dusk] columns, never an increment or a release.
/// Zero workers requires a separately authorised empty dispatch.
pub fn worker_quote(
    grid: [u32; 2], rows: u32, triangles: usize,
    day: bool, fused: bool, dusk_indexed: bool, workers: usize,
) -> Result<[u64; 2], Fault> {
    check_bands(grid, rows)?;
    let page = dusk_metered(day, fused);
    if workers > 64 || dusk_indexed && (!page || !STRIP_REUSE || workers == 0) {
        return Err(Fault::Check);
    }
    if workers == 0 {
        return Ok([0, 0]);
    }
    let unit = dusk_worker_unit(grid, rows, triangles, Some(day), fused, dusk_indexed)?;
    let bytes = unit.checked_mul(workers as u64).ok_or(Fault::Size)?;
    if bytes == u64::MAX {
        return Err(Fault::Budget);
    }
    Ok(if page { [0, bytes] } else { [bytes, 0] })
}

/// Inclusive unit for a tracked closure. A plain idle closure instead
/// reserves dusk_plain_worker_base() in its ordinary worker account.
pub fn dusk_unit_bytes(
    grid: [u32; 2], rows: u32, triangles: usize, day: bool, fused: bool, indexed: bool,
) -> Result<u64, Fault> {
    Ok(dusk_page_unit(grid, rows, triangles, Some(day), fused, indexed)?
        .max(dusk_worker_base()))
}

/// Before binning, an authenticated band cannot contain more entries
/// than the original AS face count. A compact cursor cannot spill into
/// the wide heap even in the longest shadow band. Once the full band
/// exceeds the mask ceiling, smaller tails need their own price.
pub fn dusk_indexed_bytes_per_thread(
    grid: [u32; 2], rows: u32, triangles: usize,
) -> Result<u64, Fault> {
    if !PAGE_DUSK || !STRIP_REUSE {
        return Err(Fault::Check);
    }
    if triangles == 0 || triangles > u32::MAX as usize {
        return Err(Fault::Size);
    }
    let coding = BandIds::for_len(Some(triangles));
    if !coding.compact() {
        return dusk_bytes_per_thread(grid, rows);
    }
    check_bands(grid, rows)?;
    // strip_index permits exactly full-width bands, their one residual
    // tail, or a single coarse row of an exact run. On that row, every
    // shorter width is cheaper or equal: inline, then monotone mask
    // classes (COARSE_AXIS_MAX <= MAX_WORDS * 64). No fictitious
    // intermediate height can push a tiny tail into the largest class.
    const _: () = assert!(COARSE_AXIS_MAX as usize <= MAX_WORDS * 64);
    let heights = [grid[1].min(rows), grid[1] % rows, PAGE_SIDE];
    let mut extra = 0;
    for (i, &height) in heights.iter().enumerate() {
        if height == 0 || heights[..i].contains(&height) {
            continue;
        }
        let rect = Rect { x0: 0, y0: 0, x1: grid[0], y1: height };
        let pages = rect.pages().w().checked_mul(rect.pages().h()).ok_or(Fault::Size)?;
        let work = BandWork::select(coding, triangles, rect, pages)?;
        extra = extra.max(work.payload(pages)?);
    }
    u64::try_from(WORKER.checked_add(extra).ok_or(Fault::Size)?).map_err(|_| Fault::Size)
}

/// Private payload for one fresh worker and one authorised strip, including
/// an authenticated empty band. This prices an existing borrow, never
/// proves its completeness or covers a retained workspace.
pub fn dusk_strip_bytes(
    grid: [u32; 2], rows: u32, rect: Rect, start: &[u32], list: &[u32],
) -> Result<u64, Fault> {
    dusk_workers_bytes(grid, rows, 1, std::slice::from_ref(&rect), start, list)
}

/// One live no-CSR window. Named reduction payload only. Charge the
/// original immutable points, request, output planes and ordinary stack
/// separately. No DuskScratch, list, per-face allocation or heap growth.
pub fn dusk_window_bytes(grid: [u32; 2], rows: u32, rect: Rect) -> Result<u64, Fault> {
    strip_index(grid, rows, rect)?;
    if !PAGE_DUSK || !STRIP_REUSE {
        return Err(Fault::Check);
    }
    let area = rect.pages();
    let pages = area.w().checked_mul(area.h()).ok_or(Fault::Size)?;
    if pages > MAX_PAGES {
        return Err(Fault::Budget);
    }
    // Reserve both phases even though projection and resolution alternate.
    let bytes = SINGLE + RANKED + STAGING
        + std::mem::size_of::<ProjectedFace>() + std::mem::size_of::<Upper>();
    u64::try_from(bytes).map_err(|_| Fault::Size)
}

/// Bound the whole indexed job given P2's actual strips and complete CSR.
/// Fresh scratch per worker. Do not multiply this result by threads again.
/// Excludes P2 planes, old gather capacity, CSR, point stream and ordinary
/// stack. This is payload accounting, not a measurement of thread stacks.
pub fn dusk_workers_bytes(
    grid: [u32; 2], strip_rows: u32, threads: usize, strips: &[Rect],
    start: &[u32], list: &[u32],
) -> Result<u64, Fault> {
    check_bands(grid, strip_rows)?;
    if !PAGE_DUSK || !STRIP_REUSE {
        return Err(Fault::Check);
    }
    // P2/S6 handle the explicit zero-strip grant before binning. Never
    // price an existing scatter with a missing dispatch list at zero.
    if strips.is_empty() {
        return if start.is_empty() && list.is_empty() { Ok(0) } else { Err(Fault::Check) };
    }
    let bands = grid[1].div_ceil(strip_rows) as usize;
    if start.len() != bands + 1 || start[0] != 0 || start[bands] as usize != list.len()
        || start.windows(2).any(|pair| pair[0] > pair[1])
    {
        return Err(Fault::Check);
    }
    let workers = threads.clamp(1, 64).min(strips.len());
    // Each worker reaches its maximum on one of its own strips. Keep
    // only the T largest charges. This also covers cancellation after
    // any subset and does not allocate or sort a second dispatch list.
    let mut largest = [0usize; 64];
    let mut heap_sum = 0usize;
    let mut heap_max = 0usize;
    for &rect in strips {
        let ids = dusk_band(grid, strip_rows, rect, start, list)?;
        if ids.is_empty() {
            continue;
        }
        let r = rect.pages();
        let pages = r.w().checked_mul(r.h()).ok_or(Fault::Size)?;
        let coding = BandIds::select(Some(ids));
        let work = BandWork::select(coding, ids.len(), rect, pages)?;
        let mut charge = work.payload(pages)?;
        if matches!(work, BandWork::Wide) {
            let heap = dusk_peak_bytes_checked(pages)?;
            if TIGHT_DUSK && !SHORT_SCRATCH {
                // Legacy can keep a large heap through a smaller masked
                // call. Price the independently attained maxima together.
                heap_sum = heap_sum.checked_add(heap).ok_or(Fault::Size)?;
                heap_max = heap_max.max(heap);
            } else {
                charge = charge.checked_add(heap).ok_or(Fault::Size)?;
            }
        }
        if charge > largest[workers - 1] {
            let pos = largest[..workers].partition_point(|&v| v >= charge);
            largest.copy_within(pos..workers - 1, pos + 1);
            largest[pos] = charge;
        }
    }
    let fixed = WORKER.checked_mul(workers).ok_or(Fault::Size)?;
    let heap = heap_sum.min(heap_max.checked_mul(workers).ok_or(Fault::Size)?);
    let bytes = largest[..workers].iter().try_fold(fixed.checked_add(heap).ok_or(Fault::Size)?,
        |total, &extra| total.checked_add(extra).ok_or(Fault::Size))?;
    u64::try_from(bytes).map_err(|_| Fault::Size)
}

/// Ordinary dusk only. No packed/reused scatter, projection or coarse
/// substitution. The immutable S6 source stays with the owner of the job.
#[must_use]
pub struct FrozenDusk {
    ticket: super::dirty::Ticket,
    recipe: super::upload::Plan,
    flags: u32,
    vertices: usize,
    grid: [u32; 2],
    rows: u32,
    workers: usize,
    indexed: bool,
    bins: u64,
    worker_budget: [u64; 2],
    workspace: [u64; 2],
    loan: Option<DuskWorkspace>,
    dispatched: bool,
    joined: Option<[u64; 2]>,
    admitted: bool,
    attempted: bool,
    scatter: Option<[u64; 2]>,
}

pub fn freeze_dusk(
    plan: &super::dirty::Plan, req: &Upload, actual: super::dirty::AsStamp,
    points: &[V], schedule: &super::upload::Plan, flags: u32,
) -> Result<FrozenDusk, Fault> {
    use super::layout::{COL_NEAR, COL_ROWS, FLAG_LOWER, FLAG_UPPER};
    use super::upload::{Paths, Quad, RouteAsk};
    let key = plan.key();
    let path = Paths::from_bits(plan.paths().ok_or(Fault::Snapshot)?.selected)
        .ok_or(Fault::Check)?;
    let columns = ((key.inputs.algorithm >> 40) & 0xff) as u32;
    let view = req.view();
    let grid = view.grid;
    let rows = schedule.strip_rows;
    check_bands(grid, rows)?;
    if !req.ticket().same(plan.ticket()) || req.key() != key || !req.live()
        || !actual.matches(key) || actual.vertex_count().ok() != Some(points.len())
        || !plan.matches_scope(plan.base_key(), req.coarse())
        || req.bin_key(points.len(), rows).is_none() || !dusk_ready(view, view.s)
        || super::dirty::Projection::of(view).ok() != Some(key.inputs.projection)
    {
        return Err(Fault::Snapshot);
    }
    if (flags != FLAG_UPPER && flags != (FLAG_UPPER | FLAG_LOWER))
        || key.inputs.selection >> 32 != u64::from(flags)
        || path.fused != schedule.fused || path.merge_gap != schedule.merge_gap.is_some()
        || path.rows != (columns & COL_ROWS != 0) || path.quad != Quad::Off
        || path.day_projection || path.reuse_bins || path.runs && path.cluster
        || !plan.all() && (path.runs || path.cluster || path.merge_gap)
        || !plan.matches_backend(columns, path.direct, path.runs)
    {
        return Err(Fault::Check);
    }
    // S6 prepare_local emits one strip per maximal run in a coarse row.
    // Count without allocating another copy of either IDs or rectangles.
    let strips = match req.coarse() {
        Some(ids) if !plan.all() => super::layout::dirty_runs(
            ids, grid[0] / PAGE_SIDE, grid[1] / PAGE_SIDE,
        )?.count(),
        None if plan.all() => grid[1].div_ceil(rows) as usize,
        _ => return Err(Fault::Snapshot),
    };
    if strips == 0 {
        plan.with_as_points(actual, points, |_| ()).map_err(|_| Fault::Snapshot)?;
    } else {
        plan.with_as_chunks(actual, points, 1024, |_, _| Ok(())).map_err(|_| Fault::Snapshot)?;
    }
    let ask = RouteAsk {
        flags, full: plan.all(), fused: schedule.fused, quad_off: true, projection: false,
    };
    let indexed = strips != 0 && super::upload::gather_free_route(&ask, false)
        && super::index::indexed_ok(Some(false), ask.full, flags, ask.fused, true, false);
    let threads = schedule.threads.clamp(1, 64);
    let workers = threads.min(strips);
    let worker_budget = worker_quote(
        grid, rows, actual.triangles, false, schedule.fused, indexed, workers,
    )?;
    let bins = super::upper::day_csr_bound(grid, actual.triangles, rows)?;
    let lanes = schedule.window.max(threads).checked_add(threads).ok_or(Fault::Size)?;
    let fine = u64::from(grid[0]) * u64::from(rows);
    let near = if columns & COL_NEAR != 0 { fine / 64 * 4 } else { 0 };
    let planes = fine.checked_mul(8).and_then(|n| n.checked_add(near))
        .and_then(|n| n.checked_mul(lanes as u64)).ok_or(Fault::Size)?;
    let gather = if indexed { 0 } else {
        (points.len() as u64).checked_mul(std::mem::size_of::<V>() as u64)
            .and_then(|n| n.checked_mul(workers as u64)).ok_or(Fault::Size)?
    };
    Ok(FrozenDusk {
        ticket: plan.ticket().clone(), recipe: *schedule, flags,
        vertices: points.len(), grid, rows, workers,
        indexed, bins, worker_budget, workspace: [planes, gather], dispatched: false,
        admitted: false, attempted: false, scatter: None, loan: None, joined: None,
    })
}

impl FrozenDusk {
    pub fn matches_ticket(&self, ticket: &super::dirty::Ticket) -> bool {
        self.ticket.live() && self.ticket.same(ticket)
    }
    pub fn matches_job(
        &self, ticket: &super::dirty::Ticket, actual: &super::upload::Plan, flags: u32,
    ) -> bool {
        self.admitted && self.matches_ticket(ticket) && flags == self.flags
            && actual.strip_rows == self.rows && actual.threads == self.recipe.threads
            && actual.window == self.recipe.window && actual.focus_row == self.recipe.focus_row
            && actual.merge_gap == self.recipe.merge_gap && actual.fused == self.recipe.fused
    }
    pub fn csr_bound(&self) -> u64 { self.bins }
    pub fn worker_bound(&self) -> u64 { self.worker_budget[1] }
    pub fn plain_bound(&self) -> u64 { self.worker_budget[0] }
    pub fn matches_work_limits(&self, planes: u64, gather: u64) -> bool {
        self.admitted && self.ticket.live() && self.workspace == [planes, gather]
            && self.loan.as_ref().is_some_and(|ws| !ws.refused && !ws.closed
                && ws.belongs_to(&self.ticket, self.workspace, self.indexed))
    }
    pub fn gather_free(&self) -> bool { self.indexed && self.ticket.live() }

    /// Use only the ordinary worker line from this split. Idle scratch
    /// cannot borrow unused page space or change the frozen schedule.
    pub fn admitted(
        self, ticket: &super::dirty::Ticket, held: &super::upload::PeakSplit,
    ) -> Result<Self, Fault> {
        self.admitted_with_plain(ticket, held, held.items.plain_workers)
    }

    /// ordinary is the independently reserved idle scratch allowance,
    /// never slack taken from a different component of the split.
    pub fn admitted_with_plain(
        mut self, ticket: &super::dirty::Ticket, held: &super::upload::PeakSplit, ordinary: u64,
    ) -> Result<Self, Fault> {
        if self.admitted || self.loan.is_some() || !self.matches_ticket(ticket) {
            return Err(Fault::Snapshot);
        }
        let items = &held.items;
        if ordinary != items.plain_workers || items.projection != 0
            || held.exclusive != items.bins_or_projection
        {
            return Err(Fault::Check);
        }
        if [ordinary, items.dusk, items.bins, held.exclusive, items.planes, items.gather,
            held.build, held.workspace, held.resident].contains(&u64::MAX)
            || self.plain_bound() > ordinary
            || ordinary.checked_add(items.dusk).is_none_or(|sum| sum > held.build)
            || self.bins > items.bins || self.bins > held.exclusive
            || self.worker_bound() > items.dusk || self.workspace[0] > items.planes
            || self.workspace[1] > items.gather
        {
            return Err(Fault::Budget);
        }
        let mut loan = DuskWorkspace::new(items.planes, items.gather, self.indexed);
        loan.owner = Some(self.ticket.clone());
        self.workspace = loan.limit;
        self.loan = Some(loan);
        self.admitted = true;
        Ok(self)
    }

    /// Open at checkout, lend under one lock across the scope, then
    /// reconcile after the channel and all private worker slots drain.
    pub fn workspace(&mut self) -> Result<&mut DuskWorkspace, Fault> {
        if !self.admitted || !self.ticket.live() {
            return Err(Fault::Snapshot);
        }
        let loan = self.loan.as_mut().ok_or(Fault::Check)?;
        if !loan.belongs_to(&self.ticket, self.workspace, self.indexed) {
            return Err(Fault::Snapshot);
        }
        Ok(loan)
    }

    /// Bind once before the scope starts. An unbound diagnostic batch or
    /// a late result from a different pool must never complete this job.
    pub fn batch<'a>(&mut self, output: &'a mut u64) -> Result<DuskBatch<'a>, Fault> {
        if !self.admitted || self.dispatched || self.workers == 0 || *output != 0
            || self.scatter.is_none() || !self.ticket.live()
            || !self.loan.as_ref().is_some_and(|ws| ws.opened && !ws.closed && !ws.refused
                && ws.belongs_to(&self.ticket, self.workspace, self.indexed))
        {
            self.admitted = false;
            return Err(Fault::Check);
        }
        self.dispatched = true;
        let mut batch = DuskBatch::new(output);
        batch.owner = Some(BatchGrant {
            ticket: self.ticket.clone(),
            recipe: self.recipe,
            flags: self.flags,
            workspace: self.workspace,
            indexed: self.indexed,
            workers: self.workers as u64,
            // worker_quote is the exact product for this frozen dispatch.
            page_unit: self.worker_bound() / self.workers as u64,
        });
        Ok(batch)
    }

    /// The batch guard still writes its page peak to Job on every error.
    pub fn join_batch(&mut self, batch: DuskBatch<'_>) -> Result<(), Fault> {
        if !self.admitted || !self.dispatched || !self.ticket.live() || self.joined.is_some()
            || !batch.owner.as_ref().is_some_and(|owner|
                self.matches_job(&owner.ticket, &owner.recipe, owner.flags)
                    && owner.workspace == self.workspace && owner.indexed == self.indexed
                    && owner.workers == self.workers as u64
                    && owner.page_unit.checked_mul(owner.workers) == Some(self.worker_bound()))
        {
            self.admitted = false;
            return Err(Fault::Check);
        }
        self.admitted = false;
        let actual = batch.observed(self.workers, false, self.recipe.fused)?;
        if actual[0] != self.plain_bound() || actual[1] > self.worker_bound() {
            return Err(Fault::Budget);
        }
        self.joined = Some(actual);
        self.admitted = true;
        Ok(())
    }

    /// Use S1's actual fallible fill, not a final-size assertion. P2
    /// captures the loan before release, uses prepare_band, projects the
    /// original faces and supplies the same three columns to this call.
    #[allow(clippy::ptr_arg)]
    pub fn scatter(
        &mut self, csr: &mut super::upper::DayCsrCharge, band: &Vec<[u16; 2]>,
        start: &mut Vec<u32>, list: &mut Vec<u32>, live: impl Fn() -> bool,
    ) -> Result<(), Fault> {
        self.scatter = None;
        if std::mem::replace(&mut self.attempted, true) || !self.admitted
            || !self.loan.as_ref().is_some_and(|ws| ws.opened && !ws.closed && !ws.refused
                && ws.belongs_to(&self.ticket, self.workspace, self.indexed))
            || self.workers == 0 || !self.ticket.live() || !live()
            || band.len() != self.vertices / 3
        {
            return Err(Fault::Snapshot);
        }
        let bands = self.grid[1].div_ceil(self.rows) as usize;
        csr.scatter(band, start, list, bands, self.bins, || self.ticket.live() && live())?;
        // Indexed::borrow_for checks the partition once on its own path.
        if !self.indexed {
            check_dusk_csr(self.grid, self.rows, self.vertices, band, start, list)?;
        }
        self.scatter = Some((*csr).finish()?);
        Ok(())
    }

    /// Both routes need an observed batch for every nonempty dispatch.
    /// The scalar peak is P2's page column, never an ordinary allowance.
    /// This returns the CSR portion alone. Add the worker and two workspace
    /// peaks exactly once. P2 still owns BinTag, S3 seal and live pool.
    pub fn finish(
        self, charge: &super::upper::ProjectionCharge, csr: &super::upper::DayCsrCharge,
        workers: usize, peak: u64,
    ) -> Result<super::upper::DayReceipt, Fault> {
        let mut r = charge.receipt(csr, 0, 0, true)?;
        r.over |= !self.admitted || !self.ticket.live() || workers != self.workers
            || !self.loan.as_ref().is_some_and(|ws| ws.closed && !ws.refused
                && ws.belongs_to(&self.ticket, self.workspace, self.indexed))
            || workers != 0 && self.joined != Some([self.plain_bound(), peak])
            || peak > self.worker_bound()
            || *charge != super::upper::ProjectionCharge::default()
            || r.csr_peak > self.bins || if self.workers == 0 {
                self.attempted || self.dispatched || self.scatter.is_some()
            } else {
                self.scatter != Some([r.csr_peak, r.csr_held])
            };
        Ok(r)
    }
}

type PlaneSet = (Vec<f32>, Vec<f32>, Vec<f32>);

/// Payload only. Each Vec belongs to this one loan from checkout through
/// the writer, channel, free list and return. Metadata belongs to P2.
pub struct DuskWorkspace {
    owner: Option<super::dirty::Ticket>,
    limit: [u64; 2],
    held: [u64; 2],
    peak: [u64; 2],
    opened: bool,
    closed: bool,
    refused: bool,
    indexed: bool,
}

impl DuskWorkspace {
    /// One loan, either direction. Open before retiring old capacities.
    /// A missing budget cannot be represented by a saturated sample.
    pub fn new(planes_limit: u64, gather_limit: u64, indexed: bool) -> Self {
        Self {
            owner: None, limit: [planes_limit, gather_limit], held: [0; 2], peak: [0; 2],
            opened: false, closed: false, indexed,
            refused: planes_limit == u64::MAX || gather_limit == u64::MAX,
        }
    }

    // A standalone P2 loan cannot be substituted for a frozen ticket's
    // observations, even when both jobs happened to reserve equal bytes.
    fn belongs_to(&self, ticket: &super::dirty::Ticket, limit: [u64; 2], indexed: bool) -> bool {
        self.limit == limit && self.indexed == indexed
            && self.owner.as_ref().is_some_and(|owner| owner.same(ticket))
    }

    pub fn peaks(&self) -> [u64; 2] { self.peak }

    fn bytes<T>(n: usize) -> Result<u64, Fault> {
        u64::try_from(n).ok().and_then(|v| v.checked_mul(std::mem::size_of::<T>() as u64))
            .ok_or(Fault::Size)
    }

    fn sample(planes: &[PlaneSet], gather: &[Vec<V>]) -> Result<[u64; 2], Fault> {
        let mut out = [0u64; 2];
        for (hi, lo, near) in planes {
            for v in [hi, lo, near] {
                out[0] = out[0].checked_add(Self::bytes::<f32>(v.capacity())?).ok_or(Fault::Size)?;
            }
        }
        for v in gather {
            out[1] = out[1].checked_add(Self::bytes::<V>(v.capacity())?).ok_or(Fault::Size)?;
        }
        Ok(out)
    }

    fn record(&mut self, now: [u64; 2]) -> Result<(), Fault> {
        self.held = now;
        for (high, bytes) in self.peak.iter_mut().zip(now) {
            *high = (*high).max(bytes);
        }
        if now[0] > self.limit[0] || now[1] > self.limit[1] {
            return Err(Fault::Budget);
        }
        Ok(())
    }

    fn capture(&mut self, planes: &[PlaneSet], gather: &[Vec<V>]) -> Result<(), Fault> {
        match Self::sample(planes, gather) {
            Ok(now) => self.record(now),
            Err(error) => {
                self.peak = [u64::MAX; 2];
                Err(error)
            }
        }
    }

    /// Even a retained gather that will be freed immediately must fit
    /// the loan at entry. With a zero grant it must have been retired
    /// under the previous owner's budget before checkout.
    pub fn open(&mut self, planes: &[PlaneSet], gather: &mut Vec<Vec<V>>) -> Result<(), Fault> {
        if self.opened || self.refused {
            self.refused = true;
            return Err(Fault::Check);
        }
        self.refused = true;
        self.capture(planes, gather)?;
        if self.indexed {
            gather.clear();
            self.held[1] = 0;
        }
        self.opened = true;
        self.refused = false;
        Ok(())
    }

    // Only recycled buffers, before writing a strip. No live data may
    // be copied away. Release first so old and new never overlap.
    fn empty<T>(&mut self, slot: usize, v: &mut Vec<T>, n: usize) -> Result<(), Fault> {
        if !self.opened || self.closed || self.refused || slot == 1 && self.indexed && n != 0 {
            self.refused = true;
            return Err(Fault::Check);
        }
        self.refused = true;
        v.clear();
        let base = self.held[slot].checked_sub(Self::bytes::<T>(v.capacity())?).ok_or(Fault::Check)?;
        if v.capacity() < n {
            let ask = base.checked_add(Self::bytes::<T>(n)?).ok_or(Fault::Size)?;
            if ask > self.limit[slot] {
                return Err(Fault::Budget);
            }
            *v = Vec::new();
            self.held[slot] = base;
            let allocated = v.try_reserve_exact(n);
            let mut now = self.held;
            now[slot] = base.checked_add(Self::bytes::<T>(v.capacity())?).ok_or(Fault::Size)?;
            self.record(now)?;
            allocated.map_err(|_| Fault::Budget)?;
        }
        self.refused = false;
        Ok(())
    }

    pub fn empty_plane(&mut self, v: &mut Vec<f32>, cells: usize) -> Result<(), Fault> {
        self.empty(0, v, cells)
    }

    /// Before the first append. The full authenticated band bounds
    /// every x-filtered subset, including a certified empty row.
    pub fn empty_gather(&mut self, v: &mut Vec<V>, faces: usize) -> Result<(), Fault> {
        let Some(points) = faces.checked_mul(3) else {
            self.refused = true;
            return Err(Fault::Size);
        };
        self.empty(1, v, points)
    }

    pub fn close(&mut self, planes: &[PlaneSet], gather: &[Vec<V>]) -> Result<[u64; 2], Fault> {
        let ready = self.opened && !self.closed && !self.refused;
        self.refused = true;
        let prior = self.held;
        self.capture(planes, gather)?;
        if !ready || prior != self.held || self.indexed && self.held[1] != 0 {
            return Err(Fault::Check);
        }
        self.closed = true;
        self.refused = false;
        Ok(self.peak)
    }

    /// Under the outgoing loan's lock, after all workers and consumers
    /// have returned. Preserve its peak before retiring incompatible
    /// blocks. The incoming job must still open a fresh, funded loan.
    pub fn close_for_next(
        &mut self, planes: &mut Vec<PlaneSet>, gather: &mut Vec<Vec<V>>,
        next_limits: [u64; 2], next_indexed: bool,
    ) -> Result<[u64; 2], Fault> {
        if next_limits.contains(&u64::MAX) {
            self.refused = true;
            return Err(Fault::Budget);
        }
        let peak = self.close(planes, gather)?;
        if self.held[0] > next_limits[0] {
            *planes = Vec::new();
            self.held[0] = 0;
        }
        if next_indexed || self.held[1] > next_limits[1] {
            *gather = Vec::new();
            self.held[1] = 0;
        }
        Ok(peak)
    }
}

// Preflight does not mutate the receipt. Only an actual allocation or
// live payload can increase the observed high-water, even on refusal.
fn require_room(limit: u64, fixed: u64, extra: Option<u64>) -> Result<(), Fault> {
    let ask = extra.and_then(|v| fixed.checked_add(v)).ok_or(Fault::Size)?;
    if ask == u64::MAX || ask > limit { Err(Fault::Budget) } else { Ok(()) }
}

// MAX denotes an unusable receipt, never a measured process RSS.
fn record_peak(peak: &mut u64, fixed: u64, extra: Option<u64>) -> Result<u64, Fault> {
    let charge = extra.and_then(|n| fixed.checked_add(n)).unwrap_or(u64::MAX);
    *peak = (*peak).max(charge);
    if *peak == u64::MAX {
        return Err(Fault::Size);
    }
    Ok(charge)
}

#[derive(Default)]
pub struct DuskScratch {
    pages: Vec<DuskPage>,
    inline: Option<[DuskPage; INLINE_PAGES]>,
    indexed: bool,
    // The plain scratch used by day and fused workers has no exit
    // receipt. A reset releases pages but must not detach a real worker.
    unit: u64,
    peak: u64,
}

// Legacy raster_dusk has no scratch argument. Its synchronous one-shot
// raster must run on the same scoped worker. P2 passes scratch directly.
// Bridge only (high-water, worker limit), never a pointer or geometric fact.
// None means no owner. Overlapping registrations poison both receipts.
std::thread_local! {
    static ONE_SHOT_PEAK: LocalMeter = const { std::cell::Cell::new(None) };
}

struct OneShotScratch(DuskScratch);

impl Drop for OneShotScratch {
    fn drop(&mut self) {
        if ONE_SHOT {
            ONE_SHOT_PEAK.with(|slot| {
                if let Some((prior, limit)) = slot.get() {
                    // The temporary has no second counter handle or TLS slot.
                    // Its own base charge substitutes for the live outer
                    // worker, so add exactly the inner scratch object here.
                    let both = self.0.peak_bytes()
                        .saturating_add(std::mem::size_of::<Self>() as u64);
                    slot.set(Some((prior.max(both), limit)));
                }
            });
        }
    }
}

struct BatchGrant {
    ticket: super::dirty::Ticket,
    recipe: super::upload::Plan,
    flags: u32,
    workspace: [u64; 2],
    indexed: bool,
    workers: u64,
    page_unit: u64,
}

/// A single attempt, borrowed outside thread::scope. Its owning Job sees
/// the high-water even if an error skips the post-join success path. Only
/// a joined scope, never a byte total alone, certifies the worker count.
pub struct DuskBatch<'a> {
    output: &'a mut u64,
    owner: Option<BatchGrant>,
    total: AtomicU64,
    started: AtomicU64,
    plain: AtomicU64,
    exited: AtomicU64,
}

impl<'a> DuskBatch<'a> {
    pub fn new(output: &'a mut u64) -> Self {
        Self {
            output, owner: None, total: AtomicU64::new(0), started: AtomicU64::new(0),
            plain: AtomicU64::new(0), exited: AtomicU64::new(0),
        }
    }

    fn count(counter: &AtomicU64) {
        let _ = counter.fetch_update(Ordering::AcqRel, Ordering::Acquire,
            |n| Some(n.saturating_add(1)));
    }

    // An extra closure or wrong worker class invalidates the batch even
    // if a caller discards its error. No page is allocated on this path.
    fn enter(&self, page: bool) -> Result<u64, Fault> {
        let (limit, unit) = match &self.owner {
            Some(owner) if owner.ticket.live() && page == (owner.page_unit != 0) =>
                (owner.workers, owner.page_unit),
            Some(_) => {
                self.started.store(u64::MAX, Ordering::Release);
                return Err(Fault::Check);
            }
            None => (64, u64::MAX),
        };
        let prior = self.started.fetch_update(Ordering::AcqRel, Ordering::Acquire,
            |n| Some(n.saturating_add(1))).map_err(|_| Fault::Check)?;
        if prior >= limit { Err(Fault::Check) } else { Ok(unit) }
    }

    pub fn worker(&self) -> DuskWorker<'_> {
        // Legacy infallible signature. A zero unit denies raster access
        // and makes Drop contribute the unusable receipt sentinel.
        let unit = self.enter(true).unwrap_or(0);
        let mut worker = DuskScratch::register(&self.total, unit);
        worker.exited = Some(&self.exited);
        worker
    }

    pub fn worker_with_limit(&self, unit: u64) -> Result<DuskWorker<'_>, Fault> {
        let max = self.enter(true)?;
        if unit > max {
            return Err(Fault::Budget);
        }
        let mut worker = DuskScratch::tracked_with_limit(&self.total, unit)?;
        worker.exited = Some(&self.exited);
        Ok(worker)
    }

    /// Wrap one whole plain closure, including all its early returns.
    /// This keeps the ordinary object the same size as P2's plain scratch.
    /// A panic or unexpected page allocation leaves an unmatched start.
    pub fn with_plain<T>(&self, run: impl FnOnce(&mut DuskScratch) -> T) -> Result<T, Fault> {
        self.enter(false)?;
        let mut scratch = DuskScratch::default();
        Self::count(&self.plain);
        let result = run(&mut scratch);
        if scratch.unit != 0 || scratch.peak_bytes() != dusk_plain_worker_base() {
            return Err(Fault::Check);
        }
        drop(scratch);
        Self::count(&self.exited);
        Ok(result)
    }

    fn observed(&self, expected: usize, day: bool, fused: bool) -> Result<[u64; 2], Fault> {
        let started = self.started.load(Ordering::Acquire);
        let exited = self.exited.load(Ordering::Acquire);
        let plain = self.plain.load(Ordering::Acquire);
        let expected_plain = if dusk_metered(day, fused) { 0 } else { started };
        if expected > 64 || started != expected as u64 || plain != expected_plain
            || exited != started || *self.output != 0
        {
            return Err(Fault::Check);
        }
        worker_observed(day, fused, started as usize, exited as usize,
                        self.total.load(Ordering::Acquire))
    }

    /// The limit is the admitted job total, including idle workers.
    /// An explicit zero-strip grant spawns no workers. The host still
    /// checks the live plan, direction, source and other budget items.
    pub fn finish(self, workers: usize, limit: u64) -> Result<u64, Fault> {
        let exited = self.exited.load(Ordering::Acquire);
        let peak = self.total.load(Ordering::Acquire);
        if exited != workers as u64 || self.started.load(Ordering::Acquire) != exited
            || self.plain.load(Ordering::Acquire) != 0 || *self.output != 0
        {
            return Err(Fault::Check);
        }
        dusk_worker_parts(workers, peak)?;
        if limit == u64::MAX || peak > limit {
            return Err(Fault::Budget);
        }
        Ok(peak)
    }
}

impl Drop for DuskBatch<'_> {
    fn drop(&mut self) {
        *self.output = (*self.output).max(self.total.load(Ordering::Acquire));
    }
}

/// Create and drop inside P2's worker closure. Only the job counter crosses
/// threads. No atomic updates per strip, and no TLS access on Indexed.
pub struct DuskWorker<'a> {
    scratch: DuskScratch,
    total: &'a AtomicU64,
    exited: Option<&'a AtomicU64>,
    local: std::marker::PhantomData<*mut ()>,
}

impl std::ops::Deref for DuskWorker<'_> {
    type Target = DuskScratch;
    fn deref(&self) -> &Self::Target {
        &self.scratch
    }
}

impl std::ops::DerefMut for DuskWorker<'_> {
    fn deref_mut(&mut self) -> &mut Self::Target {
        &mut self.scratch
    }
}

impl DuskWorker<'_> {
    /// Read-only preview. Drop remains the sole writer of this worker's
    /// contribution, including when an early return bypasses the last band.
    pub fn peak_bytes(&self) -> u64 {
        if self.scratch.unit == 0 {
            return u64::MAX;
        }
        let own = self.scratch.peak_bytes();
        if !ONE_SHOT {
            return own;
        }
        // Non-reuse releases each private heap before another call.
        own.max(ONE_SHOT_PEAK.with(|slot| slot.get().map_or(u64::MAX, |(peak, _)| peak)))
    }
}

impl Drop for DuskWorker<'_> {
    fn drop(&mut self) {
        let amount = self.peak_bytes();
        if ONE_SHOT {
            ONE_SHOT_PEAK.with(|slot| slot.set(None));
        }
        // End the exclusive page borrow before reporting. The owner still
        // joins all workers before reading the job's sum.
        self.scratch.reset();
        let _ = self.total.fetch_update(Ordering::AcqRel, Ordering::Acquire,
            |sum| Some(sum.saturating_add(amount)));
        if let Some(exited) = self.exited {
            let _ = exited.fetch_update(Ordering::AcqRel, Ordering::Acquire,
                |n| Some(n.saturating_add(1)));
        }
    }
}

// Empty strips are resolved by the authenticated S3 source before
// reaching this selector. A raw empty slice cannot buy the empty tier.
#[derive(Clone, Copy)]
enum BandWork {
    Single,
    Inline,
    Masked(usize),
    Staged,
    Wide,
}

impl BandWork {
    fn select(coding: BandIds, len: usize, rect: Rect, n: usize) -> Result<Self, Fault> {
        if n == 0 || len == 0 {
            return Err(Fault::Size);
        }
        if n > MAX_PAGES {
            return Err(Fault::Budget);
        }
        let mask = mask_words(n);
        Ok(if coding.single(len) {
            Self::Single
        } else if coding.inline_run(rect, n) {
            Self::Inline
        } else if mask != 0 {
            Self::Masked(mask)
        } else if coding.compact() {
            Self::Staged
        } else {
            Self::Wide
        })
    }

    // Excludes the worker object and any actual heap capacity.
    fn payload(self, n: usize) -> Result<usize, Fault> {
        match self {
            Self::Single => Ok(SINGLE),
            Self::Inline | Self::Wide => Ok(SINGLE + RANKED),
            Self::Staged => Ok(SINGLE + RANKED + STAGING),
            Self::Masked(_) => (SINGLE + RANKED + STAGING)
                .checked_add(scan_bytes(n)?).ok_or(Fault::Size),
        }
    }
}

// Only ordinals in the complete, immutable band are narrowed. Each
// all-ones lane means no runner-up. Global AS face ids stay u32.
#[derive(Clone, Copy)]
enum BandIds {
    Pair12,
    Pair24,
    Wide,
}

impl BandIds {
    const MASK12: u32 = (1 << 12) - 1;
    const MASK24: u32 = (1 << 24) - 1;

    fn select(ids: Option<&[u32]>) -> Self {
        Self::for_len(ids.map(|order| order.len()))
    }

    fn for_len(len: Option<usize>) -> Self {
        if !PAGE_DUSK || !STRIP_REUSE || WIDE_DUSK_IDS {
            return Self::Wide;
        }
        match len {
            Some(n) if n != 0 && n <= Self::MASK12 as usize => Self::Pair12,
            Some(n) if n != 0 && n <= Self::MASK24 as usize => Self::Pair24,
            _ => Self::Wide,
        }
    }

    fn compact(self) -> bool {
        !matches!(self, Self::Wide)
    }

    fn single(self, len: usize) -> bool {
        self.compact() && len == 1
    }

    // The worker already owns four wide records. Short, single-row
    // reductions can use them without a LocalScan or any lo staging.
    fn inline_run(self, rect: Rect, pages: usize) -> bool {
        self.compact() && pages <= INLINE_PAGES && rect.y0.checked_add(PAGE_SIDE) == Some(rect.y1)
    }

    fn write(self, out: &mut [f32], a: u32, b: u32) -> Result<(), Fault> {
        let lane = |id: u32, mask: u32| {
            if id == u32::MAX { Ok(mask) }
            else if id < mask { Ok(id) }
            else { Err(Fault::Check) }
        };
        match self {
            Self::Pair12 => {
                let pair = lane(a, Self::MASK12)? | (lane(b, Self::MASK12)? << 12);
                out[0] = pair as f32;
            }
            Self::Pair24 => {
                out[0] = lane(a, Self::MASK24)? as f32;
                out[1] = lane(b, Self::MASK24)? as f32;
            }
            Self::Wide => {
                out[0] = f32::from(a as u16);
                out[1] = f32::from((a >> 16) as u16);
                out[2] = f32::from(b as u16);
                out[3] = f32::from((b >> 16) as u16);
            }
        }
        Ok(())
    }

    fn read(self, src: &[f32]) -> Result<[u32; 2], Fault> {
        let exact = |v: f32, max: u32| {
            let n = v as u32;
            (n <= max && (n as f32).to_bits() == v.to_bits())
                .then_some(n).ok_or(Fault::Check)
        };
        let lane = |n: u32, mask: u32| if n == mask { u32::MAX } else { n };
        Ok(match self {
            Self::Pair12 => {
                let pair = exact(src[0], Self::MASK24)?;
                [lane(pair & Self::MASK12, Self::MASK12), lane(pair >> 12, Self::MASK12)]
            }
            Self::Pair24 => [
                lane(exact(src[0], Self::MASK24)?, Self::MASK24),
                lane(exact(src[1], Self::MASK24)?, Self::MASK24),
            ],
            Self::Wide => {
                let half = |v| exact(v, u32::from(u16::MAX));
                [half(src[0])? | (half(src[1])? << 16),
                 half(src[2])? | (half(src[3])? << 16)]
            }
        })
    }
}

// The upper pass finishes before any output is resolved. A record lives
// inside its own 8x8 page, so writing a preceding page or an empty gap
// cannot destroy it. Masked scans require a fresh LocalScan bit. Plain
// compact scans own only [begin, end), including freshly tagged holes.
enum PageStore<'a> {
    Ready(&'a mut [DuskPage]),
    Staged(&'a mut [f32], &'a mut Stage),
}

struct Stage {
    width: usize,
    begin: usize,
    end: usize,
    count: u32,
    ids: BandIds,
    masked: bool,
}

// A view of the completed reduction. A staged view contains no borrow
// of lo: read a whole page by value before the first store to that page.
#[derive(Clone, Copy)]
enum PageInput<'a> {
    Ready(&'a [DuskPage]),
    Staged(&'a Stage),
}

impl PageInput<'_> {
    fn get(self, lo: &[f32], k: usize) -> Result<DuskPage, Fault> {
        match self {
            Self::Ready(p) => p.get(k).copied().ok_or(Fault::Size),
            Self::Staged(stage) => stage.read(lo, k),
        }
    }
}

// Width is in coarse pages. The lo slice uses the local fine stride.
fn stage_range(k: usize, width: usize) -> Result<std::ops::Range<usize>, Fault> {
    if width == 0 {
        return Err(Fault::Grid);
    }
    let column = (k % width).checked_mul(PAGE_SIDE as usize).ok_or(Fault::Size)?;
    let start = (k / width).checked_mul(width)
        .and_then(|v| v.checked_mul(PAGE_CELLS))
        .and_then(|v| v.checked_add(column))
        .ok_or(Fault::Size)?;
    Ok(start..start.checked_add(8).ok_or(Fault::Size)?)
}

impl Stage {
    fn new(width: usize, count: usize, ids: BandIds, masked: bool) -> Result<Self, Fault> {
        let count = u32::try_from(count).map_err(|_| Fault::Size)?;
        if width == 0 || count == 0 {
            return Err(Fault::Size);
        }
        match ids {
            BandIds::Pair12 if count > BandIds::MASK12 => return Err(Fault::Size),
            BandIds::Pair24 if count > BandIds::MASK24 => return Err(Fault::Size),
            // A no-CSR window can use all eight lanes of the first
            // fine row, including four exact u16 halves for global ids.
            _ => {}
        }
        Ok(Self { width, begin: 0, end: 0, count, ids, masked })
    }

    // Encoding width alone does not authenticate an ordinal. Check the
    // actual band on both sides of staging, before a later rank can hide it.
    fn valid_pair(&self, a: u32, b: u32) -> bool {
        a < self.count && (b == u32::MAX || (b < self.count && b != a))
    }

    // Faces can arrive on either side of the current range. Only invalidate
    // the open gap to the new record. Each such hole is tagged at most once.
    // Neither an earlier record nor the page about to be written is cleared.
    fn include(&mut self, lo: &mut [f32], k: usize) -> Result<(), Fault> {
        let next = k.checked_add(1).ok_or(Fault::Size)?;
        let gap = if self.begin == self.end {
            self.begin = k;
            self.end = next;
            return Ok(());
        } else if k < self.begin {
            next..self.begin
        } else if k >= self.end {
            self.end..k
        } else {
            return Ok(());
        };
        for i in gap {
            let s = lo.get_mut(stage_range(i, self.width)?).ok_or(Fault::Size)?;
            s[3] = light07::Z_LIMIT;
        }
        self.begin = self.begin.min(k);
        self.end = self.end.max(next);
        Ok(())
    }

    fn put(&mut self, lo: &mut [f32], k: usize, page: DuskPage) -> Result<(), Fault> {
        if k >= lo.len() / PAGE_CELLS {
            return Err(Fault::Size);
        }
        // No write may turn an occupied tag back into an untouched page.
        if page.possible == 0 || !self.valid_pair(page.first.cursor, page.second.cursor) {
            return Err(Fault::Check);
        }
        if !self.masked {
            self.include(lo, k)?;
        }
        let s = lo.get_mut(stage_range(k, self.width)?).ok_or(Fault::Size)?;
        self.ids.write(&mut s[4..], page.first.cursor, page.second.cursor)?;
        s[0] = page.first.hi;
        s[1] = page.second.hi;
        s[2] = page.rest;
        s[3] = light07::Z_LIMIT + f32::from(page.possible);
        Ok(())
    }

    fn read(&self, lo: &[f32], k: usize) -> Result<DuskPage, Fault> {
        if k >= lo.len() / PAGE_CELLS {
            return Err(Fault::Size);
        }
        if !self.masked && (k < self.begin || k >= self.end) {
            return Ok(DuskPage::EMPTY);
        }
        let s = lo.get(stage_range(k, self.width)?).ok_or(Fault::Size)?;
        if !self.masked && s[3] == light07::Z_LIMIT {
            return Ok(DuskPage::EMPTY);
        }
        let [a, b] = self.ids.read(&s[4..])?;
        let first = Lead { hi: s[0], cursor: a };
        let second = Lead { hi: s[1], cursor: b };
        let rest = s[2];
        let possible = (s[3] - light07::Z_LIMIT) as u8;
        let empty = light07::EMPTY[0];
        if possible == 0 || light07::Z_LIMIT + f32::from(possible) != s[3]
            || !self.valid_pair(a, b) || !light07::zok(first.hi)
            || (second.cursor == u32::MAX) != (second.hi == empty)
            || (second.hi != empty && !light07::zok(second.hi))
            || (rest != empty && !light07::zok(rest))
            || first.hi < second.hi || second.hi < rest
        {
            return Err(Fault::Check);
        }
        Ok(DuskPage { first, second, rest, possible })
    }
}

impl PageStore<'_> {
    fn put(&mut self, k: usize, page: DuskPage) -> Result<(), Fault> {
        match self {
            Self::Ready(p) => *p.get_mut(k).ok_or(Fault::Size)? = page,
            Self::Staged(lo, stage) => stage.put(lo, k, page)?,
        }
        Ok(())
    }

    fn existing(&self, k: usize) -> Result<DuskPage, Fault> {
        match self {
            Self::Ready(p) => p.get(k).copied().ok_or(Fault::Size),
            Self::Staged(lo, stage) => stage.read(lo, k),
        }
    }
}

impl DuskScratch {
    /// Legacy route, after P2 has already admitted all full-size workers.
    pub fn tracked(total: &AtomicU64) -> DuskWorker<'_> {
        Self::register(total, u64::MAX)
    }

    /// P2 pre-reserves the full worker count before starting the scope.
    /// Passing a whole-job ceiling to each worker would multiply the grant.
    pub fn tracked_with_limit(total: &AtomicU64, unit: u64) -> Result<DuskWorker<'_>, Fault> {
        if unit < dusk_worker_base() || unit == u64::MAX {
            return Err(Fault::Budget);
        }
        if ONE_SHOT && ONE_SHOT_PEAK.with(|slot| slot.get().is_some()) {
            return Err(Fault::Check);
        }
        Ok(Self::register(total, unit))
    }

    fn register(total: &AtomicU64, unit: u64) -> DuskWorker<'_> {
        if ONE_SHOT {
            ONE_SHOT_PEAK.with(|slot| {
                let prior = if slot.get().is_some() { u64::MAX } else { 0 };
                slot.set(Some((prior, unit)));
            });
        }
        DuskWorker {
            scratch: Self { unit, ..Self::default() },
            total, exited: None, local: std::marker::PhantomData,
        }
    }

    /// Current retained page allocation only. Never use as a high-water mark.
    pub fn bytes(&self) -> usize {
        self.pages.capacity() * PAGE_STRIDE
    }

    /// One worker over the entire attempt, including authenticated empty
    /// bands and early exits. Only a new worker starts a new receipt.
    pub fn peak_bytes(&self) -> u64 {
        let fixed = if self.unit == 0 { dusk_plain_worker_base() } else { dusk_worker_base() };
        let live = fixed.saturating_add(self.bytes() as u64);
        self.peak.max(live)
    }

    fn preflight(&self, payload: usize, heap: usize) -> Result<(), Fault> {
        let extra = payload.checked_add(heap).and_then(|v| u64::try_from(v).ok());
        let limit = if self.unit == 0 && !PAGE_DUSK { u64::MAX } else { self.unit };
        require_room(limit, dusk_worker_base(), extra)
    }

    fn observe(&mut self, payload: usize, heap: usize) -> Result<(), Fault> {
        let extra = payload.checked_add(heap).and_then(|v| u64::try_from(v).ok());
        let amount = record_peak(&mut self.peak, dusk_worker_base(), extra)?;
        if self.unit != 0 && amount > self.unit {
            return Err(Fault::Budget);
        }
        Ok(())
    }

    fn clear_strip(&mut self) {
        self.pages.clear();
        self.inline = None;
    }

    // S3 uses this boundary for rejected and certified empty bands.
    // A later gather job must not inherit an exclusive indexed heap.
    pub fn reset(&mut self) {
        self.peak = self.peak_bytes();
        self.pages = Vec::new();
        self.inline = None;
        self.indexed = false;
    }

    fn prepare(&mut self, n: usize, payload: usize) -> Result<&mut [DuskPage], Fault> {
        if n == 0 || n > MAX_PAGES {
            return Err(Fault::Budget);
        }
        // Unmasked scans read every page, including pages without hits.
        self.clear_strip();
        if n <= INLINE_PAGES {
            let p = self.inline.get_or_insert_with(|| [DuskPage::EMPTY; INLINE_PAGES]);
            return Ok(&mut p[..n]);
        }
        if self.pages.capacity() < n {
            // No live entries survive a call. Drop the old storage before
            // growth so realloc never needs two live page arrays.
            self.pages = Vec::new();
            let bytes = dusk_peak_bytes_checked(n)?;
            if bytes / PAGE_STRIDE < n {
                return Err(Fault::Budget);
            }
            // A denied request allocates nothing. A larger returned
            // capacity still reaches the receipt before reset on error.
            self.preflight(payload, bytes)?;
            let reserved = self.pages.try_reserve_exact(bytes / PAGE_STRIDE);
            self.observe(payload, self.bytes())?;
            if reserved.is_err() || self.bytes() != bytes {
                self.pages = Vec::new();
                return Err(Fault::Budget);
            }
        }
        self.pages.resize(n, DuskPage::EMPTY);
        Ok(&mut self.pages[..n])
    }
}

// supported(view) bounds the FP32 query error separately in metres on
// each axis. Convert the full allowance to cells independently. The extra
// FP64 margin covers division and endpoint rounding at |xy| <= MAX_COORD.
// Even two such margins at STEP_MAX are inside S6's extra 1e-6 metres.
const CELL_ROUND: f64 = 8.0 * f64::EPSILON * (MAX_COORD + 1.0);

fn dusk_pad(view: &View) -> [f64; 2] {
    [view.dx, view.dy].map(|pitch| PAD / pitch + CELL_ROUND)
}

// Same inclusive contact rule as S1::span. Widen the broad phase once
// more for the opposite evaluation order (face - pad versus cell + pad).
// Apply this before clipping to pages, including the first/last X page.
fn dusk_span(face: &ProjectedFace, rect: Rect, pad: [f64; 2]) -> Option<Rect> {
    let axis = |k: usize, start: u32, end: u32| {
        let lo = (face.min[k] - pad[k] - CELL_ROUND).ceil() - 1.0;
        let hi = (face.max[k] + pad[k] + CELL_ROUND).floor() + 1.0;
        (start.max(lo as u32), end.min(hi as u32))
    };
    let (x0, x1) = axis(0, rect.x0, rect.x1);
    let (y0, y1) = axis(1, rect.y0, rect.y1);
    (x0 < x1 && y0 < y1).then_some(Rect { x0, y0, x1, y1 })
}

// Union of the expanded closed Y intervals across ALL eight columns.
fn possible_rows(span: Rect, py: u32) -> Result<u8, Fault> {
    let base = py * PAGE_SIDE;
    let end = base + PAGE_SIDE;
    let first = span.y0.max(base);
    let last = span.y1.min(end);
    // Never turn an inconsistent span into a geometric empty row.
    // The exclusive endpoint at eight needs a ninth bit.
    if first >= last {
        return Err(Fault::Check);
    }
    Ok(((1_u16 << (last - base)) - (1_u16 << (first - base))) as u8)
}

fn page_rect(x: u32, y: u32) -> Rect {
    Rect {
        x0: x * PAGE_SIDE, y0: y * PAGE_SIDE,
        x1: (x + 1) * PAGE_SIDE, y1: (y + 1) * PAGE_SIDE,
    }
}

fn support(r: Rect, [rx, ry]: [f64; 2]) -> ([f64; 2], [f64; 2]) {
    ([f64::from(r.x0) - rx, f64::from(r.y0) - ry],
     [f64::from(r.x1) + rx, f64::from(r.y1) + ry])
}

fn roof_at(roof: &Upper, a: [f64; 2], b: [f64; 2]) -> Result<f32, Fault> {
    match roof.upper(a, b) {
        None => Ok(light07::EMPTY[0]),
        Some(z) if light07::zok(z) => Ok(storage_hi(z)),
        Some(_) => Err(Fault::NonFinite),
    }
}

// Private to a single successful gather + resolve. Slot collisions only
// cause a fresh projection from the original triangle, never a rank change.
const HOT_FACES: usize = 8;
const MAX_WORDS: usize = 512;

struct HotFace {
    id: u32,
    weight: u32,
    face: ProjectedFace,
    roof: Upper,
}

struct LocalScan<'a> {
    active: &'a mut [u64],
    // Bit j denotes a nonempty active[j]. Both levels are strip-local.
    live_words: &'a mut [u64],
    marked: usize,
    hot: [Option<HotFace>; HOT_FACES],
}

// Payload only. Account for the worker's normal call stack separately.
const _: () = assert!(std::mem::size_of::<LocalScan<'static>>()
    + (MAX_WORDS + MAX_WORDS / 64) * std::mem::size_of::<u64>() <= 8 * 1024);

impl LocalScan<'_> {
    #[inline]
    fn present(&self, k: usize) -> bool {
        self.active[k / 64] & (1_u64 << (k % 64)) != 0
    }

    fn mark(&mut self, k: usize) {
        let word = k / 64;
        self.active[word] |= 1_u64 << (k % 64);
        self.live_words[word / 64] |= 1_u64 << (word % 64);
        self.marked += 1;
    }

    // Prefer a face promoted in many pages over a one-page sliver.
    // Retain the original projection and untightened S1 plane only.
    fn remember(&mut self, id: u32, weight: u32, face: ProjectedFace, roof: Upper) {
        let slot = &mut self.hot[id as usize % HOT_FACES];
        if slot.as_ref().is_some_and(|old| old.weight > weight) {
            return;
        }
        *slot = Some(HotFace { id, weight, face, roof });
    }
}

// [0, written) belongs to this gather, including any +inf gaps. A span
// may arrive out of order. Never take min with an unowned suffix. This
// frontier is independent of roof rejection and the occupied-page bits.
fn floor_run(
    values: &mut [f32], written: &mut usize, begin: usize, end: usize, z: f32,
) -> Result<(), Fault> {
    if begin >= end || end > values.len() || *written > values.len() {
        return Err(Fault::Size);
    }
    if *written < begin {
        values[*written..begin].fill(f32::INFINITY);
    }
    let split = (*written).clamp(begin, end);
    for v in &mut values[begin..split] {
        *v = (*v).min(z);
    }
    if split < end {
        values[split..end].fill(z);
        *written = end;
    }
    Ok(())
}

// Both one-face and ranked bands charge the entire projected rectangle,
// and retain every floor contribution even when the tighter roof misses.
fn outer_span(
    p: &ProjectedFace, rect: Rect, pad: [f64; 2], count: &mut u64,
) -> Result<Option<(Rect, f32, f32)>, Fault> {
    let Some(span) = dusk_span(p, rect, pad) else { return Ok(None) };
    let grid = rect.pages();
    let region = span.pages();
    if region.x0 < grid.x0 || region.x1 > grid.x1
        || region.y0 < grid.y0 || region.y1 > grid.y1
        || region.x0 >= region.x1 || region.y0 >= region.y1
    {
        return Err(Fault::Grid);
    }
    let cells = region.w().checked_mul(region.h()).ok_or(Fault::Size)?;
    charge_visits(count, u64::try_from(cells).map_err(|_| Fault::Size)?)?;
    let min = storage_lo(p.all_min());
    let cap = storage_hi(light07::conservative_up(p.max[2] + PAD));
    if !light07::zok(min) || !light07::zok(cap) || min > cap {
        return Err(Fault::NonFinite);
    }
    Ok(Some((span, min, cap)))
}

// One cursor over the complete immutable order. Never reset the ranking,
// the floor frontier or the ordering check at a segment boundary.
const SEGMENT_FACES: u32 = 2048;

#[derive(Default)]
struct BandFold {
    next: u32,
    previous: Option<u32>,
    written: usize,
}

// Full-domain traversal uses the same immutable S1 view as day. The
// S6 exact local window has a different authority and cannot mint it.
enum DuskFeed<'a, 'src> {
    Window(&'a super::dirty::Plan, super::dirty::AsStamp),
    Full(&'a super::upper::FrozenFaces<'src>),
}

// One complete outer-span reduction precedes ANY lower work. Even a slab
// with no stable normal participates in both hi and the independent all_min.
fn collect_pages(
    view: &View, source: &DuskSource<'_>, rect: Rect, pad: [f64; 2], pages: &mut PageStore<'_>,
    mut all_min: Option<&mut [f32]>, count: &mut u64, mut local: Option<&mut LocalScan<'_>>,
    feed: Option<DuskFeed<'_, '_>>,
) -> Result<(), Fault> {
    let len = u32::try_from(source.len()).map_err(|_| Fault::Size)?;
    if len == 0 {
        return Err(Fault::Size);
    }
    let mut fold = BandFold::default();
    if let Some(feed) = feed {
        if source.ids.is_some() || local.is_some() {
            return Err(Fault::Check);
        }
        // S6 checks the pinned post-fit stamp and live ticket at each
        // segment. Bind the visitor's slice to the global order also used
        // by the second pass. A short middle segment is never a tail.
        let mut step = |first: usize, chunk: &[V]| {
            let take = (len - fold.next).min(SEGMENT_FACES);
            if first != fold.next as usize || take == 0 || chunk.len() != take as usize * 3 {
                return Err(Fault::Check);
            }
            let end = fold.next + take;
            // Both bounds are face offsets in a complete, validated &[V].
            if !std::ptr::eq(chunk, &source.tris[first * 3..end as usize * 3]) {
                return Err(Fault::Check);
            }
            feed_segment(view, source, rect, pad, pages, all_min.as_deref_mut(), count,
                         None, &mut fold, end)
        };
        match feed {
            DuskFeed::Full(frozen) => frozen.visit(SEGMENT_FACES as usize, step)?,
            DuskFeed::Window(plan, actual) => {
                let mut failure = None;
                let done = plan.with_as_chunks(actual, source.tris, SEGMENT_FACES as usize,
                    |first, chunk| step(first, chunk).map_err(|fault| {
                        failure = Some(fault);
                        super::dirty::Error::InvalidInput
                    }));
                if let Some(fault) = failure {
                    return Err(fault);
                }
                done.map_err(|_| Fault::Snapshot)?;
            }
        }
    } else {
        // Indexed jobs already hold an authenticated complete CSR.
        while fold.next < len {
            let end = fold.next + (len - fold.next).min(SEGMENT_FACES);
            feed_segment(view, source, rect, pad, pages, all_min.as_deref_mut(), count,
                         local.as_deref_mut(), &mut fold, end)?;
        }
    }
    if fold.next != len {
        return Err(Fault::Check);
    }
    if let Some(m) = all_min {
        m.get_mut(fold.written..).ok_or(Fault::Size)?.fill(f32::INFINITY);
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn feed_segment(
    view: &View, source: &DuskSource<'_>, rect: Rect, pad: [f64; 2], pages: &mut PageStore<'_>,
    mut all_min: Option<&mut [f32]>, count: &mut u64, mut local: Option<&mut LocalScan<'_>>,
    fold: &mut BandFold, end: u32,
) -> Result<(), Fault> {
    if end <= fold.next || end - fold.next > SEGMENT_FACES || end as usize > source.len() {
        return Err(Fault::Size);
    }
    let grid = rect.pages();
    // The cursor names the complete band or the entire original stream,
    // never the local segment. Even a missed face participates in order.
    for cursor in fold.next..end {
        let id = source.id_at(cursor)?;
        if fold.previous.is_some_and(|last| last >= id) {
            return Err(Fault::Check);
        }
        fold.previous = Some(id);
        let p = project_id(view, source.tris, id)?;
        let Some((span, min, cap)) = outer_span(&p, rect, pad, count)? else { continue };
        let region = span.pages();
        let mut roof = None;
        let mut weight = 0_u32;
        for y in region.y0..region.y1 {
            let row = (y - grid.y0) as usize * grid.w();
            let possible = possible_rows(span, y)?;
            if let Some(m) = all_min.as_deref_mut() {
                let begin = row + (region.x0 - grid.x0) as usize;
                floor_run(m, &mut fold.written, begin, begin + region.w(), min)?;
            }
            for x in region.x0..region.x1 {
                let k = row + (x - grid.x0) as usize;
                // Unmarked storage can contain an unrelated prior run.
                // Do not even inspect its second ceiling before first use.
                if let Some(scan) = local.as_deref_mut() {
                    if !scan.present(k) {
                        let (a, b) = support(page_rect(x, y), pad);
                        let hi = roof_at(roof.get_or_insert_with(|| Upper::from_face(&p)), a, b)?;
                        if hi != light07::EMPTY[0] {
                            let first = Lead { cursor, hi };
                            pages.put(k, DuskPage { first, possible, ..DuskPage::EMPTY })?;
                            scan.mark(k);
                            weight += 2;
                        }
                        continue;
                    }
                }
                let mut page = pages.existing(k)?;
                // The vertex ceiling bounds even a grazing face. Retain
                // it in rest when skipping the tighter S1 plane test.
                if cap <= page.second.hi {
                    page.possible |= possible;
                    page.rest = page.rest.max(cap);
                    pages.put(k, page)?;
                    continue;
                }
                let (a, b) = support(page_rect(x, y), pad);
                let hi = roof_at(roof.get_or_insert_with(|| Upper::from_face(&p)), a, b)?;
                if hi != light07::EMPTY[0] {
                    let lead = Lead { cursor, hi };
                    if local.is_some() && hi > page.second.hi {
                        weight += if hi > page.first.hi { 2 } else { 1 };
                    }
                    page.possible |= possible;
                    page.insert(lead);
                    pages.put(k, page)?;
                }
            }
        }
        if weight != 0 {
            if let (Some(scan), Some(roof)) = (local.as_deref_mut(), roof) {
                scan.remember(id, weight, p, roof);
            }
        }
    }
    fold.next = end;
    Ok(())
}

// This is only a usefulness test for the interval. No receiver is
// classified here. S4/C02 must evaluate both strict gates at its own z.
fn has_near_window(hi: f32, lo: f32) -> bool {
    // Only propose a representable z. C02 Cover delegates to the same
    // strict FP32 additions as the fine pair. Never invert those rounded
    // comparisons to certify an actual receiver.
    let z = ((hi - light07::DARK_FAR) + (lo - light07::DARK_NEAR)) * 0.5;
    light07::classify_coarse(State::Cover as u32, hi, lo, z) == Cert::Dark
}

// Two slots per scan band. Bind the source slice, projection and clip at
// construction: an equal local id from another gather must never hit here.
// Nothing page-dependent (ceilings, row masks, edge decisions) is cached.
struct FaceSlot<'a> {
    view: &'a View,
    tris: &'a [V],
    hot: &'a [Option<HotFace>],
    rect: Rect,
    pad: [f64; 2],
    id: u32,
    projected: OnceCell<Result<ProjectedFace, Fault>>,
    candidate: OnceCell<Option<(Cover, Rect)>>,
    roof: OnceCell<Upper>,
}

impl<'a> FaceSlot<'a> {
    fn new(
        view: &'a View, tris: &'a [V], rect: Rect, pad: [f64; 2], hot: &'a [Option<HotFace>],
    ) -> Self {
        Self {
            view, tris, hot, rect, pad, id: u32::MAX,
            projected: OnceCell::new(), candidate: OnceCell::new(), roof: OnceCell::new(),
        }
    }

    fn select(&mut self, id: u32) {
        if !STRIP_REUSE || self.id != id {
            self.id = id;
            self.projected = OnceCell::new();
            self.candidate = OnceCell::new();
            self.roof = OnceCell::new();
        }
    }

    #[inline]
    fn saved(&self) -> Option<&HotFace> {
        self.hot.get(self.id as usize % HOT_FACES)?.as_ref().filter(|face| face.id == self.id)
    }

    fn face(&self) -> Result<&ProjectedFace, Fault> {
        if let Some(saved) = self.saved() {
            return Ok(&saved.face);
        }
        self.projected.get_or_init(|| project_id(self.view, self.tris, self.id))
            .as_ref().map_err(|&e| e)
    }

    fn candidate(&self) -> Result<Option<&(Cover, Rect)>, Fault> {
        if let Some(cached) = self.candidate.get() {
            return Ok(cached.as_ref());
        }
        let face = self.face()?;
        Ok(self.candidate.get_or_init(|| {
            let lower = Lower::from_face(face);
            let inner = lower.inset(self.view, self.rect, self.pad)?;
            Some((lower.0?, inner))
        }).as_ref())
    }

    fn roof(&self) -> Result<&Upper, Fault> {
        if let Some(saved) = self.saved() {
            return Ok(&saved.roof);
        }
        if let Some(roof) = self.roof.get() {
            return Ok(roof);
        }
        let face = self.face()?;
        Ok(self.roof.get_or_init(|| Upper::from_face(face)))
    }
}

struct Strip<'a> {
    source: DuskSource<'a>,
    rect: Rect,
    pad: [f64; 2],
    pitch: [f64; 2],
    hi: &'a mut [f32],
    lo: &'a mut [f32],
    visits: [u64; 2],
}

impl Strip<'_> {
    // Fill every destination exactly once. A constant proven page causes
    // no depth spread or mixed coverage in S3's existing page reducer.
    fn store(&mut self, r: Rect, hi: f32, lo: f32) {
        if TIGHT_DUSK && r.x0 == self.rect.x0 && r.x1 == self.rect.x1 {
            let start = (r.y0 - self.rect.y0) as usize * self.rect.w();
            let end = (r.y1 - self.rect.y0) as usize * self.rect.w();
            self.hi[start..end].fill(hi);
            self.lo[start..end].fill(lo);
            return;
        }
        for y in r.y0..r.y1 {
            let k = (y - self.rect.y0) as usize * self.rect.w()
                + (r.x0 - self.rect.x0) as usize;
            self.hi[k..k + r.w()].fill(hi);
            self.lo[k..k + r.w()].fill(lo);
        }
    }

    // Split only at changes in row support. An occupied run is NOT a
    // proof of either coverage or emptiness. Both cases still need the
    // normal interval logic. No masks escape the private strip: S3/P1
    // derive them from the final 64 pairs only after a successful page.
    fn runs(
        &mut self, page: Rect, possible: u8,
        mut occupied: impl FnMut(&mut Self, Rect) -> Result<(), Fault>,
    ) -> Result<(), Fault> {
        if possible == u8::MAX {
            return occupied(self, page);
        }
        // Shift a widened mask so a run ending at bit seven is legal.
        // Only nonempty runs enter the witness or upper-only resolver.
        let mut bits = u32::from(possible);
        let mut cursor = page.y0;
        while bits != 0 {
            let first = bits.trailing_zeros();
            let end = first + (bits >> first).trailing_ones();
            let y0 = page.y0 + first;
            let y1 = page.y0 + end;
            if cursor < y0 {
                self.store(Rect { y0: cursor, y1: y0, ..page },
                           light07::EMPTY[0], light07::EMPTY[1]);
            }
            occupied(self, Rect { y0, y1, ..page })?;
            cursor = y1;
            bits &= u32::MAX << end;
        }
        if cursor < page.y1 {
            self.store(Rect { y0: cursor, ..page }, light07::EMPTY[0], light07::EMPTY[1]);
        }
        Ok(())
    }

    // Only an entire authenticated one-id band may omit rank staging.
    // Filtering a many-id band to one local hit does not qualify. Bind the
    // original face, inset and roof once for the entire immutable band.
    #[inline(never)]
    fn single_band(&mut self, view: &View, all_min: Option<&mut [f32]>) -> Result<(), Fault> {
        if !matches!(self.source.ids, Some([_])) {
            return Err(Fault::Check);
        }
        let id = self.source.id_at(0)?;
        let grid = self.rect.pages();
        let mut owner = FaceSlot::new(view, self.source.tris, self.rect, self.pad, &[]);
        owner.select(id);
        let outer = outer_span(owner.face()?, self.rect, self.pad, &mut self.visits[0])?;
        let Some((span, min, _)) = outer else {
            // A valid face may miss this authorised local X interval.
            self.empty_rows(grid.y0, grid.y1);
            if let Some(m) = all_min {
                m.fill(f32::INFINITY);
            }
            return Ok(());
        };
        let region = span.pages();
        // Finish the independent floor first. Its extent is the broad
        // span, even for rows on which every subsequent roof test misses.
        if let Some(m) = all_min {
            let mut written = 0;
            for y in region.y0..region.y1 {
                let begin = ((y - grid.y0) as usize).checked_mul(grid.w())
                    .and_then(|base| base.checked_add((region.x0 - grid.x0) as usize))
                    .ok_or(Fault::Size)?;
                let end = begin.checked_add(region.w()).ok_or(Fault::Size)?;
                floor_run(m, &mut written, begin, end, min)?;
            }
            m[written..].fill(f32::INFINITY);
        }
        let roof = owner.roof()?;
        let witness = owner.candidate()?.map(|(cover, inner)| Witness {
            inner: *inner, cover, owner: &owner, rival: None, rest: light07::EMPTY[0],
        });
        self.empty_rows(grid.y0, region.y0);
        for y in region.y0..region.y1 {
            let possible = possible_rows(span, y)?;
            let mut next = grid.x0;
            for x in region.x0..region.x1 {
                let r = page_rect(x, y);
                let (a, b) = support(r, self.pad);
                let hi = roof_at(roof, a, b)?;
                if hi == light07::EMPTY[0] {
                    continue;
                }
                if next < x {
                    self.empty_run(y, next, x);
                }
                // Use exactly the page admission test of page(). The
                // absence of a second id never constitutes a lower bound.
                if let Some(w) = witness.as_ref().filter(|w| !w.outside(r)) {
                    self.runs(r, possible, |dst, band| {
                        w.resolve(dst, band, hi, light07::EMPTY[0], 0b111)
                    })?;
                } else {
                    self.runs(r, possible, |dst, band| {
                        dst.store(band, hi, light07::EMPTY[1]);
                        Ok(())
                    })?;
                }
                next = x + 1;
            }
            if next < grid.x1 {
                self.empty_run(y, next, grid.x1);
            }
        }
        self.empty_rows(region.y1, grid.y1);
        Ok(())
    }

    // Shared unmasked reduction. The output slab is private until the
    // last cursor, the floor suffix and the caller's lifetime gate agree.
    fn staged(
        &mut self, view: &View, all_min: Option<&mut [f32]>, coding: BandIds,
        window: Option<(&super::dirty::Plan, super::dirty::AsStamp)>,
    ) -> Result<(), Fault> {
        let grid = self.rect.pages();
        let mut stage = Stage::new(grid.w(), self.source.len(), coding, false)?;
        collect_pages(view, &self.source, self.rect, self.pad,
                      &mut PageStore::Staged(&mut *self.lo, &mut stage),
                      all_min, &mut self.visits[0], None,
                      window.map(|(plan, actual)| DuskFeed::Window(plan, actual)))?;
        if stage.begin == stage.end {
            self.empty_rows(grid.y0, grid.y1);
            return Ok(());
        }
        self.scan(view, PageInput::Staged(&stage))
    }

    // Size the temporary bitset from the actual authorised strip. Do
    // not allocate the largest stack class for every single-page edit.
    #[inline(never)]
    fn tight<const STORAGE: usize>(
        &mut self, view: &View, all_min: Option<&mut [f32]>, ids: BandIds,
    ) -> Result<(), Fault> {
        let grid = self.rect.pages();
        let words = grid.w().checked_mul(grid.h()).ok_or(Fault::Size)?.div_ceil(64);
        let groups = words.div_ceil(64);
        if words == 0 || words > MAX_WORDS || words + groups > STORAGE
            || STORAGE > MAX_WORDS + MAX_WORDS / 64
        {
            return Err(Fault::Size);
        }
        // Both levels are fresh. Up to 64 pages need just two words,
        // including the summary, and no slots for unused summary groups.
        let mut mask = [0_u64; STORAGE];
        let (active, live_words) = mask[..words + groups].split_at_mut(words);
        let mut scan = LocalScan {
            active,
            live_words,
            marked: 0,
            hot: std::array::from_fn(|_| None),
        };
        let mut stage = Stage::new(grid.w(), self.source.len(), ids, true)?;
        {
            let mut pages = PageStore::Staged(&mut *self.lo, &mut stage);
            collect_pages(view, &self.source, self.rect, self.pad, &mut pages, all_min,
                          &mut self.visits[0], Some(&mut scan), None)?;
        }
        self.scan_active(view, &scan, &stage)
    }

    // Only after the complete upper reduction. Visit set bits in linear
    // order, not all the rows between the first and last occupied pages.
    // A word can span many rows. Recompute the row at each crossing, even
    // within a word, and never read an unmarked page from the prior strip.
    fn scan_active(
        &mut self, view: &View, scan: &LocalScan<'_>, stage: &Stage,
    ) -> Result<(), Fault> {
        let grid = self.rect.pages();
        if scan.marked == 0 {
            if scan.live_words.iter().any(|&word| word != 0) {
                return Err(Fault::Check);
            }
            self.empty_rows(grid.y0, grid.y1);
            return Ok(());
        }
        let tris = self.source.tris;
        let mut slots = std::array::from_fn(|_| {
            FaceSlot::new(view, tris, self.rect, self.pad, &scan.hot)
        });
        let width = grid.w();
        let mut row = 0;
        let mut y = grid.y0;
        let mut cursor = grid.x0;
        let mut visited = 0;
        for (group, &summary) in scan.live_words.iter().enumerate() {
            let mut words = summary;
            while words != 0 {
                let word = group * 64 + words.trailing_zeros() as usize;
                words &= words - 1;
                let mut bits = *scan.active.get(word).ok_or(Fault::Check)?;
                if bits == 0 {
                    return Err(Fault::Check);
                }
                while bits != 0 {
                    let index = word * 64 + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    // Own the record before the first final store to this
                    // page, even when its very first fine row is empty.
                    let page = stage.read(self.lo, index)?;
                    if index >= row + width {
                        // Finish a partial row, then clear the entire gap
                        // in two contiguous plane writes. On the first hit
                        // the gap may include the very first row.
                        if cursor != grid.x0 {
                            if cursor < grid.x1 {
                                self.empty_run(y, cursor, grid.x1);
                            }
                            y += 1;
                        }
                        let next = index / width;
                        let target = grid.y0 + next as u32;
                        self.empty_rows(y, target);
                        y = target;
                        row = next * width;
                        cursor = grid.x0;
                    }
                    let x = grid.x0 + (index - row) as u32;
                    if cursor < x {
                        self.empty_run(y, cursor, x);
                    }
                    self.page(&mut slots, page_rect(x, y), &page)?;
                    cursor = x + 1;
                    visited += 1;
                }
            }
        }
        if visited != scan.marked {
            return Err(Fault::Check);
        }
        if cursor != grid.x0 {
            if cursor < grid.x1 {
                self.empty_run(y, cursor, grid.x1);
            }
            y += 1;
        }
        self.empty_rows(y, grid.y1);
        Ok(())
    }

    fn empty_rows(&mut self, y0: u32, y1: u32) {
        if y0 < y1 {
            self.store(Rect { y0: y0 * PAGE_SIDE, y1: y1 * PAGE_SIDE, ..self.rect },
                       light07::EMPTY[0], light07::EMPTY[1]);
        }
    }

    fn empty_run(&mut self, y: u32, x0: u32, x1: u32) {
        let r = Rect {
            x0: x0 * PAGE_SIDE, x1: x1 * PAGE_SIDE,
            y0: y * PAGE_SIDE, y1: (y + 1) * PAGE_SIDE,
        };
        self.store(r, light07::EMPTY[0], light07::EMPTY[1]);
    }

    // A single authorised row of dirty pages can start at any global
    // column. Coalesce only proven empty pages inside this very run.
    // Never fetch a neighbouring page across a gap, even within a 2x2.
    fn scan_run(&mut self, view: &View, pages: PageInput<'_>) -> Result<(), Fault> {
        let grid = self.rect.pages();
        if grid.h() != 1 {
            return Err(Fault::Size);
        }
        let tris = self.source.tris;
        let mut slots = std::array::from_fn(|_| FaceSlot::new(view, tris, self.rect, self.pad, &[]));
        let mut next = grid.x0;
        for x in grid.x0..grid.x1 {
            let page = pages.get(self.lo, (x - grid.x0) as usize)?;
            if page.first.cursor == u32::MAX {
                if !page.proven_empty() {
                    return Err(Fault::Check);
                }
                continue;
            }
            if next < x {
                self.empty_run(grid.y0, next, x);
            }
            self.page(&mut slots, page_rect(x, grid.y0), &page)?;
            next = x + 1;
        }
        if next < grid.x1 {
            self.empty_run(grid.y0, next, grid.x1);
        }
        Ok(())
    }

    // With reuse, walk columns down/up alternately in globally aligned
    // pairs of page rows. Consecutive pages in a band share an edge and
    // each 2x2 group is consecutive, even for clipped dirty rectangles.
    // Without reuse, visit one row at a time and reset setup per page.
    fn scan(&mut self, view: &View, pages: PageInput<'_>) -> Result<(), Fault> {
        let grid = self.rect.pages();
        if STRIP_REUSE && grid.h() == 1 {
            return self.scan_run(view, pages);
        }
        let tris = self.source.tris;
        let mut y = grid.y0;
        while y < grid.y1 {
            let pair = STRIP_REUSE && (y & 1) == 0 && y + 1 < grid.y1;
            let row = (y - grid.y0) as usize * grid.w();
            let height = if pair { 2 } else { 1 };
            // After the complete reduction, rows outside the occupied
            // interval contain no staged records. Overwrite both planes
            // together, without looking at stale cells or opening slots.
            if let PageInput::Staged(stage) = pages {
                let end = row + height as usize * grid.w();
                if !stage.masked && (end <= stage.begin || row >= stage.end) {
                    self.empty_rows(y, y + height);
                    y += height;
                    continue;
                }
            }
            let mut slots = std::array::from_fn(|_| FaceSlot::new(view, tris, self.rect, self.pad, &[]));
            for x in grid.x0..grid.x1 {
                let k = row + (x - grid.x0) as usize;
                let down = !pair || ((x - grid.x0) & 1) == 0;
                if down {
                    let page = pages.get(self.lo, k)?;
                    self.page(&mut slots, page_rect(x, y), &page)?;
                }
                if pair {
                    let page = pages.get(self.lo, k + grid.w())?;
                    self.page(&mut slots, page_rect(x, y + 1), &page)?;
                }
                if !down {
                    let page = pages.get(self.lo, k)?;
                    self.page(&mut slots, page_rect(x, y), &page)?;
                }
            }
            y += height;
        }
        Ok(())
    }

    fn page(&mut self, slots: &mut [FaceSlot<'_>; 2], r: Rect, page: &DuskPage) -> Result<(), Fault> {
        if page.first.cursor == u32::MAX {
            if !page.proven_empty() {
                return Err(Fault::Check);
            }
            self.store(r, light07::EMPTY[0], light07::EMPTY[1]);
            return Ok(());
        }
        if page.possible == 0 {
            return Err(Fault::Check);
        }
        // Resolve both ranks through the order used by collect_pages,
        // even when a hot projection can satisfy the subsequent fetch.
        let a = self.source.id_at(page.first.cursor)?;
        let b = if page.second.cursor == u32::MAX {
            if page.second.hi != light07::EMPTY[0] {
                return Err(Fault::Check);
            }
            u32::MAX
        } else {
            self.source.id_at(page.second.cursor)?
        };
        if a == b {
            return Err(Fault::Check);
        }
        // Either rank can survive in either slot. Swap indices, never
        // move planes or carry a previous page's rank or depth forward.
        let flip = STRIP_REUSE && (slots[1].id == a || (b != u32::MAX && slots[0].id == b));
        let first = usize::from(flip);
        slots[first].select(a);
        slots[1 - first].select(b);
        // Use at most one lower witness for the entire page, including
        // its children. S3 cannot promote a mosaic of different blockers.
        for (i, id, other_id, lead, rival) in [(first, a, b, page.first, page.second),
                                               (1 - first, b, a, page.second, page.first)] {
            if id == u32::MAX || lead.hi <= page.rest {
                break;
            }
            let owner = &slots[i];
            let other = &slots[1 - i];
            // Bind both ranked ceilings to this source before taking any
            // cover from the cache. All runs and descendants share this
            // single immutable witness, including after a rank swap.
            if owner.id != id || other.id != other_id {
                return Err(Fault::Check);
            }
            let Some((cover, inner)) = owner.candidate()? else { continue };
            // Intersect the strip-wide inset with this page BEFORE
            // choosing the owner. A miss must still try the second face.
            if r.x1 <= inner.x0 || r.y1 <= inner.y0 || r.x0 >= inner.x1 || r.y0 >= inner.y1 {
                continue;
            }
            let witness = Witness {
                inner: *inner,
                cover,
                owner,
                rival: (other_id != u32::MAX).then_some(other),
                rest: page.rest,
            };
            return self.runs(r, page.possible, |dst, band| {
                witness.resolve(dst, band, lead.hi, rival.hi, 0b111)
            });
        }
        // A sliver may occupy a row even though it cannot supply lo.
        self.runs(r, page.possible, |dst, band| {
            dst.store(band, page.first.hi, light07::EMPTY[1]);
            Ok(())
        })
    }
}

struct Witness<'a, 'src> {
    inner: Rect,
    cover: &'a Cover,
    owner: &'a FaceSlot<'src>,
    rival: Option<&'a FaceSlot<'src>>,
    rest: f32,
}

impl Witness<'_, '_> {
    #[inline]
    fn outside(&self, r: Rect) -> bool {
        r.x1 <= self.inner.x0 || r.y1 <= self.inner.y0
            || r.x0 >= self.inner.x1 || r.y0 >= self.inner.y1
    }

    // A child inherits every strict edge already proved on its parent.
    // A negative maximum rules out all descendants. Never use a clipped
    // box to prove coverage, even for a boundary sliver.
    fn edges(&self, a: [f64; 2], b: [f64; 2], active: u8) -> Option<u8> {
        let mut bits = active;
        for (i, edge) in self.cover.edges.iter().enumerate() {
            let bit = 1 << i;
            if active & bit == 0 {
                continue;
            }
            if edge.minimum(a, b) > self.cover.edge_guard {
                bits &= !bit;
            } else if edge.minimum(b, a) <= self.cover.edge_guard {
                return None;
            }
        }
        Some(bits)
    }

    fn resolve(
        &self, dst: &mut Strip<'_>, r: Rect, owner: f32, rival: f32, active: u8,
    ) -> Result<(), Fault> {
        charge_visits(&mut dst.visits[1], 1)?;
        let foreign = self.rest.max(rival);
        let hi = owner.max(foreign);
        let inner = self.inner;
        if owner <= self.rest || self.outside(r) {
            dst.store(r, hi, light07::EMPTY[1]);
            return Ok(());
        }
        let (a, b) = support(r, dst.pad);
        let scale = self.cover.scale;
        let in_scale = a[0] >= -scale && a[1] >= -scale && b[0] <= scale && b[1] <= scale;
        // The opposite corner bounds every possible child minimum. If
        // even this optimistic lo cannot clear the retained third ceiling,
        // no finer block can unlock a same-face witness under this policy.
        if in_scale && self.rest != light07::EMPTY[0] {
            let peak = self.cover.depth.minimum(b, a);
            if !peak.is_finite() {
                return Err(Fault::NonFinite);
            }
            let cap = peak.max(self.cover.floor).min(self.cover.ceiling);
            if storage_lo(light07::conservative_down(cap - PAD)) <= self.rest {
                dst.store(r, hi, light07::EMPTY[1]);
                return Ok(());
            }
        }
        let remaining = if in_scale { self.edges(a, b, active) } else { Some(active) };
        let Some(bits) = remaining else {
            dst.store(r, hi, light07::EMPTY[1]);
            return Ok(());
        };
        if in_scale && bits == 0 && r.x0 >= inner.x0 && r.x1 <= inner.x1
            && r.y0 >= inner.y0 && r.y1 <= inner.y1
        {
            if let Some(lo) = self.cover.bound(a, b) {
                if !light07::zok(lo) || lo > owner || light07::zero_pair(hi, lo) {
                    return Err(Fault::NonFinite);
                }
                // Both endpoints must come from the same face. Even a
                // tied foreign ceiling keeps the near shortcut closed.
                if lo > foreign && has_near_window(hi, lo) {
                    dst.store(r, hi, lo);
                    return Ok(());
                }
            }
        }
        if r.w() == 1 && r.h() == 1 {
            dst.store(r, hi, light07::EMPTY[1]);
            return Ok(());
        }
        // Bisect the physically longer remaining axis. At most six
        // bisections on a path from an 8x8 root to a single cell.
        let split_x = r.w() > 1 && (r.h() == 1 ||
            r.w() as f64 * dst.pitch[0] >= r.h() as f64 * dst.pitch[1]);
        let children = if split_x {
            let mid = (r.x0 + r.x1) / 2;
            [Rect { x1: mid, ..r }, Rect { x0: mid, ..r }]
        } else {
            let mid = (r.y0 + r.y1) / 2;
            [Rect { y1: mid, ..r }, Rect { y0: mid, ..r }]
        };
        // No competitor plane is needed if its inherited ceiling is
        // already covered by rest. Never tighten rest on that basis.
        let roof = self.owner.roof()?;
        for child in children {
            let (a, b) = support(child, dst.pad);
            charge_visits(&mut dst.visits[0], 1)?;
            let local = owner.min(roof_at(roof, a, b)?);
            // Exactly the no-witness branch at the top of resolve. A
            // child outside the inset may still contain other casters.
            // In that case omit a rival projection ONLY when tightening
            // its upper bound cannot affect the returned maximum.
            let terminal = STRIP_REUSE && (local <= self.rest || self.outside(child));
            let mut other = rival;
            if rival > self.rest {
                // Keep the original budget charge even for a dominated rival.
                charge_visits(&mut dst.visits[0], 1)?;
                if !terminal || rival > local {
                    let face = self.rival.ok_or(Fault::Check)?;
                    other = rival.min(roof_at(face.roof()?, a, b)?);
                }
            }
            if terminal {
                charge_visits(&mut dst.visits[1], 1)?;
                dst.store(child, local.max(self.rest.max(other)), light07::EMPTY[1]);
            } else {
                self.resolve(dst, child, local, other, bits)?;
            }
        }
        Ok(())
    }
}

// Check half-open bounds before Rect::w/h/pages. A coarse reduction
// has no full-size fine planes and must not claim to have checked them.
fn dusk_region(view: &View, rect: Rect, vertices: usize) -> Result<usize, Fault> {
    if !dusk_sun(view.s) {
        return Err(Fault::Sun);
    }
    if PAGE_SIDE != u8::BITS || PAGE_CELLS != u64::BITS as usize
        || view.grid.iter().any(|&n| n == 0 || n > PAGE_SIDE * COARSE_AXIS_MAX || n % PAGE_SIDE != 0)
        || !rect.aligned() || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
        || rect.x1 > view.grid[0] || rect.y1 > view.grid[1] || !supported(view)
    {
        return Err(Fault::Grid);
    }
    let grid = rect.pages();
    let n = grid.w().checked_mul(grid.h()).ok_or(Fault::Size)?;
    if vertices == 0 || vertices % 3 != 0 || vertices / 3 > u32::MAX as usize || n == 0 {
        return Err(Fault::Size);
    }
    Ok(n)
}

// The compact page mask and external floor column must use the same n.
fn dusk_shape(
    view: &View, rect: Rect, vertices: usize, hi: usize, lo: usize, floor: Option<usize>,
) -> Result<usize, Fault> {
    let n = dusk_region(view, rect, vertices)?;
    if n.checked_mul(PAGE_CELLS) != Some(hi)
        || rect.w().checked_mul(rect.h()) != Some(hi) || hi != lo
        || floor.is_some_and(|len| len != n)
    {
        return Err(Fault::Size);
    }
    Ok(n)
}

/// Compatibility only. When pages are selected the local allocation can
/// only be billed to an existing one-shot worker on this same thread.
/// P2 and S3 pass the job worker to raster_dusk_with_scratch directly.
pub fn raster_dusk(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    let unit = if ONE_SHOT {
        ONE_SHOT_PEAK.with(|slot| {
            slot.get().and_then(|(peak, limit)| {
                if peak == u64::MAX { return None; }
                limit.checked_sub(std::mem::size_of::<OneShotScratch>() as u64)
            }).filter(|&v| v >= dusk_worker_base()).unwrap_or(0)
        })
    } else { 0 };
    // Do not create an uncharged inner object on a rejected call. Reuse
    // requires the real scratch argument, never a second private owner.
    if PAGE_DUSK && unit == 0 {
        hi.fill(light07::UNKNOWN[0]);
        lo.fill(light07::UNKNOWN[1]);
        if let Some(m) = all_min {
            m.fill(f32::NEG_INFINITY);
        }
        return Err(Fault::Budget);
    }
    let mut local = OneShotScratch(DuskScratch { unit, ..DuskScratch::default() });
    raster_dusk_with_scratch(view, tris, rect, hi, lo, all_min, &mut local.0)
}

/// P2 can keep the same receipt even with reuse disabled. Each such
/// call releases all pages before returning. The caller supplies a complete conservative
/// gather for each authorised rect and holds the live ticket until commit.
pub fn raster_dusk_with_scratch(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    all_min: Option<&mut [f32]>, scratch: &mut DuskScratch,
) -> Result<[u64; 2], Fault> {
    raster_source(view, tris, None, rect, hi, lo, all_min, scratch)
}

/// Borrow a complete, ordered, nonempty P2 band (see dusk_band)
/// of original triangle ids and the immutable AS stream directly. Only
/// the owner can establish band completeness and the live ticket. Empty
/// authorised bands are resolved by S3 Indexed::raster_strip.
pub fn raster_dusk_indexed(
    view: &View, tris: &[V], ids: &[u32], rect: Rect,
    hi: &mut [f32], lo: &mut [f32], all_min: Option<&mut [f32]>,
    scratch: &mut DuskScratch,
) -> Result<[u64; 2], Fault> {
    raster_source(view, tris, Some(ids), rect, hi, lo, all_min, scratch)
}

// Both bin-free alternatives derive the geometry and scope from the
// actual upload. Neither a detached ID list nor a day projection qualifies.
fn dusk_request(
    plan: &super::dirty::Plan, req: &Upload, vertices: usize, rows: u32, flags: u32,
) -> Result<super::upload::Paths, Fault> {
    let choice = plan.paths().ok_or(Fault::Snapshot)?;
    let path = super::upload::Paths::from_bits(choice.selected).ok_or(Fault::Check)?;
    if flags != (super::layout::FLAG_UPPER | super::layout::FLAG_LOWER)
        || path.fused || path.quad != super::upload::Quad::Off || path.day_projection
        || path.reuse_bins || (path.runs && path.cluster)
        || (!plan.all() && (path.merge_gap || path.runs || path.cluster))
    {
        return Err(Fault::Check);
    }
    let key = req.key();
    if !req.live() || !req.ticket().same(plan.ticket()) || key != plan.key()
        || req.bin_key(vertices, rows).is_none()
        || super::dirty::Projection::of(req.view()).ok() != Some(key.inputs.projection)
        || !plan.matches_scope(plan.base_key(), req.coarse())
    {
        return Err(Fault::Snapshot);
    }
    Ok(path)
}

/// Low-memory alternative chosen BEFORE binning, one authorised window
/// at a time. The owner supplies the actual DIR flags and original S6
/// request. Local callers run synchronously inside the open exact grant.
/// Successful output still requires the owner's normal Writer and seal.
#[allow(clippy::too_many_arguments)]
pub fn raster_dusk_window(
    plan: &super::dirty::Plan, req: &Upload, actual: super::dirty::AsStamp,
    points: &[V], rows: u32, flags: u32, rect: Rect,
    hi: &mut [f32], lo: &mut [f32], mut all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        let view = req.view();
        dusk_request(plan, req, points.len(), rows, flags)?;
        dusk_window_bytes(view.grid, rows, rect)?;
        dusk_shape(view, rect, points.len(), hi.len(), lo.len(),
                   all_min.as_ref().map(|m| m.len()))?;
        let full = plan.all();
        if full {
            full_band(view.grid, rows, rect)?;
        } else if !plan.allows_strip(rect) {
            return Err(Fault::Snapshot);
        }
        // Both source checks bracket the entire reduction AND resolution.
        // A global id remains valid for the second lookup even after the
        // segment that introduced it is no longer on the stack.
        let visits = plan.with_as_points(actual, points, |tris| {
            let mut dst = Strip {
                source: DuskSource { tris, ids: None },
                rect, hi: &mut *hi, lo: &mut *lo, visits: [0; 2],
                pad: dusk_pad(view), pitch: [view.dx, view.dy],
            };
            dst.staged(view, all_min.as_deref_mut(), BandIds::Wide, Some((plan, actual)))?;
            Ok::<_, Fault>(dst.visits)
        }).map_err(|_| Fault::Snapshot)??;
        if !req.live() || (!full && !plan.allows_strip(rect)) {
            return Err(Fault::Snapshot);
        }
        Ok(visits)
    })();
    if result.is_err() {
        hi.fill(light07::UNKNOWN[0]);
        lo.fill(light07::UNKNOWN[1]);
        if let Some(m) = all_min {
            m.fill(f32::NEG_INFINITY);
        }
    }
    result
}

// J07-R15-01. One immutable full-map reduction, then one synchronous
// output strip at a time. No persistent second stream or per-band bins.
const COVER_WORDS: usize = (COARSE_AXIS_MAX as usize + 63) / 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct DuskCoarseBytes {
    /// Shared input payload, owned and charged separately by the producer.
    pub borrowed: u64,
    pub pages: u64,
    pub floor: u64,
    pub planes: u64,
    pub projection: u64,
    pub worker: u64,
    /// Named private payload, including the one serial worker.
    pub private: u64,
}

fn coarse_charge(
    vertices: usize, pages: usize, floor: usize, plane: usize,
) -> Result<DuskCoarseBytes, Fault> {
    use std::mem::size_of;
    let bytes = |count: usize, stride: usize| {
        let n = count.checked_mul(stride).ok_or(Fault::Size)?;
        u64::try_from(n).map_err(|_| Fault::Size)
    };
    let borrowed = bytes(vertices, size_of::<V>())?;
    let pages = bytes(pages, PAGE_STRIDE)?;
    let floor = bytes(floor, size_of::<f32>())?;
    let planes = bytes(plane, size_of::<[f32; 2]>())?;
    // Projection scratch is constant. Resolution may reproject the two
    // leaders inside FaceSlot, already priced in SINGLE and RANKED.
    let projection = bytes(1, size_of::<ProjectedFace>() + size_of::<Option<Upper>>()
        + size_of::<[V; 3]>())?;
    let worker = bytes(1, SINGLE + RANKED
        + size_of::<[u64; COVER_WORDS]>() + size_of::<Vec<DuskPage>>()
        + 3 * size_of::<Vec<f32>>() + 2 * size_of::<DuskCoarseBytes>()
        + size_of::<super::dirty::BuildGuard>() + size_of::<super::upper::FrozenFaces<'static>>()
        + size_of::<CoarseWorker<'static>>())?;
    let private = [pages, floor, planes, projection, worker].into_iter()
        .try_fold(0u64, |total, n| total.checked_add(n).ok_or(Fault::Size))?;
    Ok(DuskCoarseBytes { borrowed, pages, floor, planes, projection, worker, private })
}

/// Preflight before creating any CSR, gather or plane queue. This does
/// not include allocator bookkeeping, ordinary stack or Writer storage.
pub fn dusk_coarse_bytes(
    grid: [u32; 2], rows: u32, vertices: usize, columns: u32,
) -> Result<DuskCoarseBytes, Fault> {
    use super::layout::{COL_AUX_COVER, COL_AUX_SOLO, COL_NEAR, COL_ROWS, COL_SUPER};
    if !COARSE_DUSK || !PAGE_DUSK || !STRIP_REUSE
        || columns & !(COL_AUX_COVER | COL_AUX_SOLO | COL_NEAR | COL_ROWS | COL_SUPER) != 0
        || (columns & COL_AUX_SOLO != 0 && columns & COL_AUX_COVER == 0)
    {
        return Err(Fault::Check);
    }
    check_bands(grid, rows)?;
    if vertices == 0 || vertices % 3 != 0 || vertices / 3 > u32::MAX as usize {
        return Err(Fault::Size);
    }
    let pages = ((grid[0] / PAGE_SIDE) as usize)
        .checked_mul((grid[1] / PAGE_SIDE) as usize).ok_or(Fault::Size)?;
    if pages > MAX_PAGES {
        return Err(Fault::Budget);
    }
    let plane = (grid[0] as usize).checked_mul(grid[1].min(rows) as usize).ok_or(Fault::Size)?;
    let floor = if columns & COL_NEAR != 0 { pages } else { 0 };
    coarse_charge(vertices, pages, floor, plane)
}

// Match the exact complete strip schedule before doing any work. Check
// cardinality AND uniqueness, including a short tail in arbitrary order.
fn coarse_partition(grid: [u32; 2], rows: u32, strips: &[Rect]) -> Result<(), Fault> {
    check_bands(grid, rows)?;
    let bands = grid[1].div_ceil(rows);
    if strips.len() != bands as usize {
        return Err(Fault::Size);
    }
    let mut seen = [0_u64; COVER_WORDS];
    for &r in strips {
        if !super::layout::claim(&mut seen, bands, full_band(grid, rows, r)?) {
            return Err(Fault::Check);
        }
    }
    Ok(())
}

// Serial counterpart to DuskWorker. No inline pages or per-band heap
// here. Write straight through to S3's slot so no callback, failure or
// unwind can lose the high-water mark. Never count a previous attempt's
// peak as currently live. All four columns live until the final callback.
struct CoarseWorker<'a> {
    held: u64,
    peak: &'a mut u64,
    limit: u64,
    req: &'a Upload,
}

impl CoarseWorker<'_> {
    fn peak_bytes(&self) -> u64 {
        *self.peak
    }

    fn live(&self) -> Result<(), Fault> {
        if self.req.live() { Ok(()) } else { Err(Fault::Snapshot) }
    }

    fn buffer<T: Copy>(&mut self, n: usize, initial: T) -> Result<Vec<T>, Fault> {
        self.live()?;
        let bytes = |count: usize| count.checked_mul(std::mem::size_of::<T>())
            .and_then(|b| u64::try_from(b).ok());
        require_room(self.limit, self.held, bytes(n))?;
        let mut buf = Vec::new();
        let reserved = buf.try_reserve_exact(n);
        self.held = record_peak(self.peak, self.held, bytes(buf.capacity()))?;
        if reserved.is_err() || buf.capacity() != n || self.held > self.limit {
            return Err(Fault::Budget);
        }
        self.live()?;
        buf.resize(n, initial);
        Ok(buf)
    }
}

/// Full builds only. The callback may write only to the private Writer
/// bound to this plan and this partition. On ANY error discard the entire
/// candidate, including strips already submitted. No publication here.
#[allow(clippy::too_many_arguments)]
pub fn raster_dusk_coarse(
    plan: &super::dirty::Plan, req: &Upload, actual: super::dirty::AsStamp,
    points: &[V], rows: u32, flags: u32, columns: u32, strips: &[Rect], grant: Option<u64>,
    submit: impl FnMut(Rect, &[f32], &[f32], Option<&[f32]>) -> Result<(), Fault>,
) -> Result<([u64; 2], DuskCoarseBytes), Fault> {
    let mut peak = 0;
    raster_dusk_coarse_charged(plan, req, actual, points, rows, flags, columns, strips,
                               grant, &mut peak, submit)
}

/// P2 owns the high-water slot across all exits. A retry may merge
/// nonoverlapping attempts by maximum only after the old worker exits.
#[allow(clippy::too_many_arguments)]
pub fn raster_dusk_coarse_charged(
    plan: &super::dirty::Plan, req: &Upload, actual: super::dirty::AsStamp,
    points: &[V], rows: u32, flags: u32, columns: u32, strips: &[Rect], grant: Option<u64>,
    peak: &mut u64,
    mut submit: impl FnMut(Rect, &[f32], &[f32], Option<&[f32]>) -> Result<(), Fault>,
) -> Result<([u64; 2], DuskCoarseBytes), Fault> {
    let limit = grant.ok_or(Fault::Budget)?;
    let view = req.view();
    let grid = view.grid;
    let bound = dusk_coarse_bytes(grid, rows, points.len(), columns)?;
    if limit == u64::MAX || bound.private > limit {
        return Err(Fault::Budget);
    }
    let path = dusk_request(plan, req, points.len(), rows, flags)?;
    if !plan.all() || req.coarse().is_some() || !plan.matches_backend(columns, path.direct, path.runs)
        || !actual.matches(plan.key()) || actual.vertex_count().ok() != Some(points.len())
        || path.rows != (columns & super::layout::COL_ROWS != 0)
        || plan.upload_with_columns(None, columns).map_err(|_| Fault::Snapshot)?
            .bin_key(points.len(), rows) != req.bin_key(points.len(), rows)
    {
        return Err(Fault::Snapshot);
    }
    // Ownership is now established. A malformed partition, a cancelled
    // allocation or a rejected final callback must revoke this same ticket.
    let guard = plan.build_guard().map_err(|_| Fault::Snapshot)?;
    let held = record_peak(peak, bound.worker, Some(bound.projection))?;
    let mut worker = CoarseWorker { held, peak, limit, req };
    coarse_partition(grid, rows, strips)?;
    let entire = Rect { x0: 0, y0: 0, x1: grid[0], y1: grid[1] };
    let n = dusk_region(view, entire, points.len())?;
    let width = entire.pages().w();
    let plane = entire.w().checked_mul(rows.min(grid[1]) as usize).ok_or(Fault::Size)?;
    let near = columns & super::layout::COL_NEAR != 0;
    let receipt = plan.with_as_points(actual, points, |tris| {
        let frozen = super::upper::FrozenFaces::new(plan, req, actual, tris, rows)?;
        if !std::ptr::eq(frozen.points(), tris) || !std::ptr::eq(frozen.view(), view) {
            return Err(Fault::Snapshot);
        }
        let mut pages = worker.buffer(n, DuskPage::EMPTY)?;
        let mut floor = worker.buffer(if near { n } else { 0 }, f32::INFINITY)?;
        let pad = dusk_pad(view);
        let mut visits = [0_u64; 2];
        // S6 with_as_chunks checks producer identity, exact slices and
        // cancellation. Keep all upper contenders, even partial casters.
        collect_pages(view, &DuskSource { tris, ids: None }, entire, pad,
                      &mut PageStore::Ready(&mut pages), near.then_some(floor.as_mut_slice()),
                      &mut visits[0], None, Some(DuskFeed::Full(&frozen)))?;
        // The whole source must pass before a plane is allocated. Retain
        // the conservative sum in the receipt even across these phases.
        let mut hi = worker.buffer(plane, light07::UNKNOWN[0])?;
        let mut lo = worker.buffer(plane, light07::UNKNOWN[1])?;
        let used = coarse_charge(tris.len(), pages.capacity(), floor.capacity(),
                                 hi.capacity().max(lo.capacity()))?;
        if used != bound || used.private != worker.held || used.private > limit
            || worker.peak_bytes() < used.private
        {
            return Err(Fault::Budget);
        }
        for &rect in strips {
            worker.live()?;
            // Only full-width bands are contiguous. Do not use this
            // offset calculation for a dirty run with an X origin.
            let r = rect.pages();
            let first = (r.y0 as usize).checked_mul(width).ok_or(Fault::Size)?;
            let end = (r.y1 as usize).checked_mul(width).ok_or(Fault::Size)?;
            let band = pages.get(first..end).ok_or(Fault::Size)?;
            let minima = if near {
                Some(floor.get(first..end).ok_or(Fault::Size)?)
            } else {
                None
            };
            let len = band.len().checked_mul(PAGE_CELLS).ok_or(Fault::Size)?;
            let h = hi.get_mut(..len).ok_or(Fault::Size)?;
            let l = lo.get_mut(..len).ok_or(Fault::Size)?;
            if dusk_shape(view, rect, tris.len(), h.len(), l.len(), minima.map(|m| m.len()))?
                != band.len()
            {
                return Err(Fault::Size);
            }
            let mut dst = Strip {
                source: DuskSource { tris, ids: None }, rect, pad, visits,
                pitch: [view.dx, view.dy], hi: h, lo: l,
            };
            if band.iter().all(DuskPage::proven_empty) {
                dst.empty_rows(r.y0, r.y1);
            } else {
                dst.scan(view, PageInput::Ready(band))?;
            }
            visits = dst.visits;
            // Neither an empty band nor the last band bypasses these
            // gates. A synchronous Writer may cancel while accepting it.
            worker.live()?;
            if visits.iter().any(|&v| v > MAX_VISITS.min(super::upload::DIRECTION_BUDGET)) {
                return Err(Fault::Budget);
            }
            submit(rect, dst.hi, dst.lo, minima)?;
            worker.live()?;
        }
        Ok((visits, used))
    }).map_err(|_| Fault::Snapshot)??;
    worker.live()?;
    guard.handoff();
    Ok(receipt)
}

fn raster_source(
    view: &View, tris: &[V], ids: Option<&[u32]>, rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut all_min: Option<&mut [f32]>, scratch: &mut DuskScratch,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        // The standalone strip has no independent frame direction. The
        // owner must check dusk_ready(view, active) at the ticket boundary.
        // Reject a plain loan before any page allocation or output write.
        // Both gathered and indexed failures pass through the same reset
        // below, so no old near or full-cover certificate survives.
        if dusk_metered(false, false) && scratch.unit == 0 {
            return Err(Fault::Budget);
        }
        let n = dusk_shape(view, rect, tris.len(), hi.len(), lo.len(),
                           all_min.as_ref().map(|m| m.len()))?;
        if n > MAX_PAGES {
            return Err(Fault::Budget);
        }
        if let Some(order) = ids {
            if !PAGE_DUSK || !STRIP_REUSE {
                return Err(Fault::Check);
            }
            // Reject empty, oversized and out-of-bounds tails before
            // allocating pages. Only P2 can attest to completeness.
            if rect.h() != PAGE_SIDE as usize && (rect.x0 != 0 || rect.x1 != view.grid[0]) {
                return Err(Fault::Grid);
            }
            if order.is_empty() || order.len() > tris.len() / 3 {
                return Err(Fault::Size);
            }
            if order[order.len() - 1] as usize >= tris.len() / 3 {
                return Err(Fault::Check);
            }
        }
        let coding = BandIds::select(ids);
        let work = BandWork::select(coding, ids.map_or(tris.len() / 3, |order| order.len()), rect, n)?;
        let payload = work.payload(n)?;
        if !STRIP_REUSE || scratch.indexed != ids.is_some() || coding.compact() {
            // Release before any other path acquires exclusive storage.
            // Short runs use the inline slots, longer compact bands borrow lo.
            scratch.reset();
        }
        scratch.indexed = ids.is_some();
        if SHORT_SCRATCH && matches!(work, BandWork::Masked(_)) {
            // The previous heap peak was recorded when it was allocated.
            // Its lifetime ends before the noinline masked frame starts.
            scratch.pages = Vec::new();
        }
        scratch.preflight(payload, scratch.bytes())?;
        scratch.observe(payload, scratch.bytes())?;
        let mut dst = Strip {
            source: DuskSource { tris, ids },
            rect, hi: &mut *hi, lo: &mut *lo, visits: [0; 2],
            pad: dusk_pad(view), pitch: [view.dx, view.dy],
        };
        if matches!(work, BandWork::Single) {
            dst.single_band(view, all_min.as_deref_mut())?;
        } else if matches!(work, BandWork::Inline) {
            // Never narrow the input to hits in this X run. Even a face
            // that cannot witness coverage contributes to upper and floor.
            let pages = scratch.prepare(n, payload)?;
            collect_pages(view, &dst.source, rect, dst.pad, &mut PageStore::Ready(&mut *pages),
                          all_min.as_deref_mut(), &mut dst.visits[0], None, None)?;
            if pages.iter().all(DuskPage::proven_empty) {
                dst.empty_rows(rect.pages().y0, rect.pages().y1);
            } else {
                dst.scan_run(view, PageInput::Ready(pages))?;
            }
        } else if let BandWork::Masked(storage) = work {
            let floor = all_min.as_deref_mut();
            match storage {
                2 => dst.tight::<2>(view, floor, coding)?,
                5 => dst.tight::<5>(view, floor, coding)?,
                17 => dst.tight::<17>(view, floor, coding)?,
                25 => dst.tight::<25>(view, floor, coding)?,
                49 => dst.tight::<49>(view, floor, coding)?,
                130 => dst.tight::<130>(view, floor, coding)?,
                FULL_MASK => dst.tight::<FULL_MASK>(view, floor, coding)?,
                _ => return Err(Fault::Size),
            }
        } else if matches!(work, BandWork::Staged) {
            // The unmasked path preserves the R17 page order and its
            // page-count admission limit. No second page array is live.
            dst.staged(view, all_min.as_deref_mut(), coding, None)?;
        } else {
            let pages = scratch.prepare(n, payload)?;
            collect_pages(view, &dst.source, rect, dst.pad, &mut PageStore::Ready(&mut *pages),
                          all_min.as_deref_mut(), &mut dst.visits[0], None, None)?;
            dst.scan(view, PageInput::Ready(pages))?;
        }
        Ok(dst.visits)
    })();
    // Only a successful strip can retain capacity in the same mode.
    if result.is_err() {
        scratch.reset();
        hi.fill(light07::UNKNOWN[0]);
        lo.fill(light07::UNKNOWN[1]);
        if let Some(m) = all_min {
            m.fill(f32::NEG_INFINITY);
        }
    } else if !STRIP_REUSE {
        scratch.reset();
    } else {
        scratch.clear_strip();
    }
    result
}

// R5 split path. S1 has already visited the complete outer spans for hi
// and (when requested) all_min. Nothing below can change those reductions.
// Merge a bounded set of row-major page cursors instead of materialising a
// second strip-wide face list. Never carry a cursor across strip builds.
const BATCH: usize = 16;
const DONE: (u32, u32) = (u32::MAX, u32::MAX);
const CHECK_CELLS: u8 = 1 << 3; // the low three bits select unresolved edges

struct LocalFace {
    face: Cover,
    span: Rect,
    next: (u32, u32), // fine (y, x) of next page origin
    cap: f32,         // upper bound on THIS face's possible lo, never S1 hi
}

impl LocalFace {
    fn take_page(&mut self) -> Rect {
        let (y, x) = self.next;
        let r = self.span;
        self.next = if x + PAGE_SIDE < r.x1 {
            (y, x + PAGE_SIDE)
        } else if y + PAGE_SIDE < r.y1 {
            (y + PAGE_SIDE, r.x0 / PAGE_SIDE * PAGE_SIDE)
        } else {
            DONE
        };
        Rect {
            x0: x.max(r.x0), y0: y.max(r.y0),
            x1: (x + PAGE_SIDE).min(r.x1), y1: (y + PAGE_SIDE).min(r.y1),
        }
    }
}

fn local_pages(
    view: &View, faces: impl Iterator<Item = Option<[V; 3]>>, rect: Rect, lo: &mut [f32],
) -> Option<u64> {
    let pad = [PAD / view.dx, PAD / view.dy];
    let mut batch = Vec::new();
    batch.try_reserve_exact(BATCH).ok()?;
    let mut visits = 0_u64;
    for tri in faces {
        let witness = Lower::from_face(&ProjectedFace::project(view, tri?)?);
        let Some(span) = witness.span(view, rect) else { continue };
        visits = visits.checked_add(span.w() as u64 * span.h() as u64)?;
        if visits > MAX_VISITS {
            return None;
        }
        let face = witness.0?;
        // S1 checks all three depths with PAD headroom. These finite
        // endpoints bracket every successful Cover::bound, even for a
        // skipped cell. The projected domain and slope guards bound all
        // intermediate f64 products well below overflow.
        let cap = storage_lo(light07::conservative_down(face.ceiling - PAD));
        if !light07::zok(cap) || !light07::zok(light07::conservative_down(face.floor - PAD)) {
            return None;
        }
        let page = span.snap();
        batch.push(LocalFace { face, span, next: (page.y0, page.x0), cap });
        if batch.len() == BATCH {
            drain_pages(&mut batch, pad, rect, lo)?;
            batch.clear();
        }
    }
    drain_pages(&mut batch, pad, rect, lo)?;
    Some(visits)
}

fn drain_pages(
    batch: &mut [LocalFace], pad: [f64; 2], rect: Rect, lo: &mut [f32],
) -> Option<()> {
    // Sort small indices, not planes. A tie keeps the original face order.
    let mut order: [usize; BATCH] = std::array::from_fn(|i| i);
    let order = &mut order[..batch.len()];
    order.sort_unstable_by(|&a, &b| {
        batch[b].cap.total_cmp(&batch[a].cap).then(a.cmp(&b))
    });
    loop {
        let page = batch.iter().map(|f| f.next).min().unwrap_or(DONE);
        if page == DONE {
            return Some(());
        }
        // Full pages first. Keep each partial span and only its unresolved
        // edge bits. No second classification or repeated face setup.
        let mut deferred = [None; BATCH];
        let mut count = 0;
        let mut floor = light07::EMPTY[1];
        for &i in order.iter() {
            let f = &mut batch[i];
            if f.next != page {
                continue;
            }
            let r = f.take_page();
            if floor >= f.cap {
                continue;
            }
            // A clipped span cannot fill the page. Delay even the first
            // edge test until full-page witnesses have had their turn.
            let mask = if r.aligned() {
                let mask = f.face.unresolved(r, pad)?;
                if mask == 0 {
                    floor = f.write(r, mask, pad, rect, lo)?;
                    continue;
                }
                Some(mask)
            } else {
                None
            };
            deferred[count] = Some((i, r, mask));
            count += 1;
        }
        for &(i, r, saved) in deferred[..count].iter().flatten() {
            let f = &batch[i];
            if floor >= f.cap {
                break; // remaining caps are no larger, only for this page
            }
            let mask = match saved {
                Some(bits) => bits,
                None => f.face.unresolved(r, pad)?,
            };
            f.write(r, mask, pad, rect, lo)?;
        }
    }
}

impl Cover {
    // The min over the padded union equals the min at the worst padded
    // corner cell. Preserve the original expression, including operation
    // order. Test the scale fence before accepting an entire block.
    fn unresolved(&self, r: Rect, [rx, ry]: [f64; 2]) -> Option<u8> {
        let a = [f64::from(r.x0) - rx, f64::from(r.y0) - ry];
        let b = [f64::from(r.x1) + rx, f64::from(r.y1) + ry];
        if a[0] < -self.scale || a[1] < -self.scale
            || b[0] > self.scale || b[1] > self.scale
        {
            // Possible last-bit disagreement with span's ceil/floor.
            // Defer to the original per-cell scale and edge tests.
            return Some(CHECK_CELLS);
        }
        let mut mask = 0;
        for (i, edge) in self.edges.iter().enumerate() {
            let d = edge.minimum(a, b);
            if !d.is_finite() {
                return None;
            }
            if d <= self.edge_guard {
                mask |= 1 << i;
            }
        }
        Some(mask)
    }
}

// For one unresolved edge, visit rows from best to worst and columns
// from worst to best. Rejected columns stay rejected on every later row.
// The same signed corner and f64 operations as Plane::minimum are used
// throughout. No addition by recurrence, epsilon stepping or edge divide.
type Rows = [(u32, u32); PAGE_SIDE as usize];

impl Plane {
    fn trim(self, r: Rect, [rx, ry]: [f64; 2], guard: f64, rows: &mut Rows) {
        let mut rejected = 0;
        for j in 0..r.y1 - r.y0 {
            let y = if self.y < 0.0 { r.y0 + j } else { r.y1 - 1 - j };
            if j == 0 || self.y != 0.0 {
                while rejected < r.x1 - r.x0 {
                    // The very worst corner already failed in unresolved.
                    let worst_y = self.y == 0.0 || j + 1 == r.y1 - r.y0;
                    if rejected != 0 || !worst_y {
                        let x = if self.x < 0.0 { r.x1 - 1 - rejected } else { r.x0 + rejected };
                        let a = [f64::from(x) - rx, f64::from(y) - ry];
                        let b = [f64::from(x + 1) + rx, f64::from(y + 1) + ry];
                        if self.minimum(a, b) > guard {
                            break;
                        }
                    }
                    rejected += 1;
                    if self.x == 0.0 {
                        rejected = r.x1 - r.x0;
                    }
                }
            }
            let (left, right) = &mut rows[(y - r.y0) as usize];
            if self.x < 0.0 {
                *right = (*right).min(r.x1 - rejected);
            } else {
                *left = (*left).max(r.x0 + rejected);
            }
        }
    }
}

impl LocalFace {
    // Return a page-wide floor only usable by the caller for a complete
    // page with mask == 0. Even a depth miss contributes the old cell
    // value to that minimum, so a hole cannot authorise a page skip.
    fn write(
        &self, r: Rect, mask: u8, pad: [f64; 2], rect: Rect, lo: &mut [f32],
    ) -> Option<f32> {
        let mut rows = [(r.x0, r.x1); PAGE_SIDE as usize];
        for (i, edge) in self.face.edges.iter().enumerate() {
            if mask & (1 << i) != 0 {
                edge.trim(r, pad, self.face.edge_guard, &mut rows);
            }
        }
        let [rx, ry] = pad;
        let mut floor = if mask == 0 && r.aligned() {
            f32::INFINITY
        } else {
            light07::EMPTY[1]
        };
        for (y, (left, right)) in (r.y0..r.y1).zip(rows) {
            let base = (y - rect.y0) as usize * rect.w();
            for x in left..right {
                let dst = &mut lo[base + (x - rect.x0) as usize];
                if *dst < self.cap {
                    let a = [f64::from(x) - rx, f64::from(y) - ry];
                    let b = [f64::from(x + 1) + rx, f64::from(y + 1) + ry];
                    if mask != CHECK_CELLS || self.face.inside(a, b) {
                        if let Some(z) = self.face.bound(a, b) {
                            if !light07::zok(z) {
                                return None;
                            }
                            *dst = (*dst).max(z);
                        }
                    }
                }
                floor = floor.min(*dst);
            }
        }
        Some(floor)
    }
}

fn charge_visits(count: &mut u64, n: u64) -> Result<(), Fault> {
    *count = count.checked_add(n).filter(|&v| v <= MAX_VISITS).ok_or(Fault::Budget)?;
    Ok(())
}

// Keep the P2 and frozen host signatures. There is no shared-edge
// inference in this revision, even if historical evidence is supplied.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum QuadMode {
    #[default]
    Off,
    Guarded,
    Exact,
}

/// Host attestations for the real bound AS, not facts read back from DIR.
/// A change to acceptance or edge rules must advance the S6 selection key.
pub struct QuadEvidence<'a> {
    pub key: super::dirty::Key,
    pub ticket: &'a super::dirty::Ticket,
    pub as_snapshot: u32,
    pub material_snapshot: u32,
    pub hit_snapshot: u32,
    pub city_version: u64,
    pub light_version: u64,
    pub active_sun: V,
    pub final_points: &'a [V],
    pub opaque_unculled: bool,
    pub native_float3: bool,
    pub watertight_shared_edges: bool,
}

// N07-R4-03. No current input proves the hardware seam rule, material
// eligibility, LOWER permission and exact generation together. Do not
// let a bare enum, a historical evidence struct or a backup face opt in.
// Refuse before touching geometry or charging any lower visits.
fn refuse_quad(lo: &mut [f32]) -> Result<(), Fault> {
    lo.fill(light07::UNKNOWN[1]);
    Err(Fault::Check)
}

pub fn quad_cover_for_upload(
    mode: QuadMode, _req: &Upload, _evidence: &QuadEvidence<'_>, _rect: Rect,
    _hi: &[f32], lo: &mut [f32], _visits: &mut [u64; 2],
) -> Result<(), Fault> {
    match mode {
        QuadMode::Off => Ok(()),
        QuadMode::Guarded | QuadMode::Exact => refuse_quad(lo),
    }
}

/// A bare P2 enum cannot attest AS or seam rules. Explicitly reject an
/// unsupported request rather than reporting a successful quad pass.
pub fn quad_cover(
    _view: &View, _tris: &[V], _rect: Rect, _hi: &[f32], lo: &mut [f32],
    _visits: &mut [u64; 2],
) -> Result<(), Fault> {
    refuse_quad(lo)
}

/// A backup face does not waive the attestation requirement either.
pub fn quad_cover_guarded(
    _view: &View, _tris: &[V], _rect: Rect, _hi: &[f32], lo: &mut [f32],
    _visits: &mut [u64; 2],
) -> Result<(), Fault> {
    refuse_quad(lo)
}
