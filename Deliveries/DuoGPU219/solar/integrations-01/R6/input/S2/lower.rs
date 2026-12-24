//! R6 S2. Default witness: one opaque city-AS face over an expanded cell.
//! Optional quad pass: exact common edge, coplanarity and certified coverage.
//! Either S3 or raster_dusk must include EVERY possible hit in S1's upper.
use super::dirty::Upload;
use super::layout::{Coarse, Fault, Rect, State, View, V, PAGE_SIDE};
use super::light07::{self, Cert, FrameGen, LightKey, Route, SceneExtra, PAD};
// One preflight for separate and fused paths. It applies P1 STEP_MIN/MAX,
// the per-axis FP32 error budget and the same uploaded basis for both planes.
use super::upper::{supported, BinGrid, FaceBin, ProjectedFace, Upper, MAX_VISITS};

const MAX_COORD: f64 = 1_048_576.0;
/// Split path only. Include changes in the owner's selection key.
pub const LOCAL_DUSK: bool = false;
/// Select raster_dusk instead of both split passes. No change to the ABI.
pub const PAGE_DUSK: bool = false;

type Point = [f64; 3];

// M2 rejects subnormal light inputs before fast-math can flush them to zero.
#[inline]
fn dusk_sun(sun: V) -> bool {
    // Mirror C02 shadow07::LOW_SUN_SIN even without optional host modules.
    light07::day_of(sun) == Some(false) && light07::guard_build(sun).is_ok()
        && sun[1] >= 0.0523_f32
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

/// Prepare only for the current page. None inside Lower means a valid AS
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
        let f = self.0.as_ref()?;
        // The world-space normal must also be stable. With cell-space
        // z slopes gx,gy the metric slopes are gx/dx,gy/dy respectively.
        if !f.stable(view) {
            return None;
        }
        let axis = |k: usize, pitch: f64, start: u32, end: u32| {
            let pad = PAD / pitch;
            let left = (f.min[k] + pad).ceil();
            let right = (f.max[k] - pad).floor();
            // x - pad >= min and x + 1 + pad <= max. Equality at
            // an actual edge still fails the subsequent strict edge test.
            (start.max(left as u32), end.min(right as u32))
        };
        let (y0, y1) = axis(1, view.dy, rect.y0, rect.y1);
        if y0 >= y1 {
            return None;
        }
        let (x0, x1) = axis(0, view.dx, rect.x0, rect.x1);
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

    // Only the private guard pass can submit subcells. Each is separately
    // padded by the full metre-space error budget, never a fraction of it.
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
        let bound = light07::conservative_down(min_z.max(face.floor) - PAD);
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
    page_ok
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
    supported(&view).then_some(view)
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
        if !dusk_sun(active) || scratch.len().checked_mul(3)? != points.len() {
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
        let band = rect.y0 / self.rows;
        if ids.is_empty()
            || rect.y0 >= rect.y1
            || (rect.y1 - 1) / self.rows != band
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

// R6. Two explicit contenders and a conservative ceiling for the rest.
// Source indices live only during this call, never in a DIR or a cache.
#[derive(Clone, Copy)]
struct Lead {
    id: u32,
    hi: f32,
}

impl Lead {
    const NONE: Self = Self { id: u32::MAX, hi: light07::EMPTY[0] };

    fn project(self, view: &View, tris: &[V]) -> Result<ProjectedFace, Fault> {
        let i = self.id as usize * 3; // from this very slice's chunks_exact
        ProjectedFace::project(view, [tris[i], tris[i + 1], tris[i + 2]])
            .ok_or(Fault::NonFinite)
    }
}

#[derive(Clone, Copy)]
struct DuskPage {
    first: Lead,
    second: Lead,
    rest: f32,
}

impl DuskPage {
    const EMPTY: Self = Self {
        first: Lead::NONE, second: Lead::NONE, rest: light07::EMPTY[0],
    };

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
        Some(z) if light07::zok(z) => Ok(z),
        Some(_) => Err(Fault::NonFinite),
    }
}

// One complete outer-span reduction precedes ANY lower work. Even a slab
// with no stable normal participates in both hi and the independent all_min.
fn collect_pages(
    view: &View, tris: &[V], rect: Rect, pad: [f64; 2], pages: &mut [DuskPage],
    mut all_min: Option<&mut [f32]>, count: &mut u64,
) -> Result<(), Fault> {
    let grid = rect.pages();
    if let Some(m) = all_min.as_deref_mut() {
        m.fill(f32::INFINITY);
    }
    for (id, tri) in tris.chunks_exact(3).enumerate() {
        let p = ProjectedFace::project(view, [tri[0], tri[1], tri[2]])
            .ok_or(Fault::NonFinite)?;
        let Some(span) = p.span(view, rect) else { continue };
        let region = span.pages();
        charge_visits(count, region.w() as u64 * region.h() as u64)?;
        let min = p.all_min();
        let cap = light07::conservative_up(p.max[2] + PAD);
        if !light07::zok(min) || !light07::zok(cap) {
            return Err(Fault::NonFinite);
        }
        let mut roof = None;
        for y in region.y0..region.y1 {
            let row = (y - grid.y0) as usize * grid.w();
            for x in region.x0..region.x1 {
                let k = row + (x - grid.x0) as usize;
                if let Some(m) = all_min.as_deref_mut() {
                    m[k] = m[k].min(min);
                }
                let page = &mut pages[k];
                // The vertex ceiling bounds even a grazing face. Retain
                // it in rest when skipping the tighter S1 plane test.
                if cap <= page.second.hi {
                    page.rest = page.rest.max(cap);
                    continue;
                }
                let (a, b) = support(page_rect(x, y), pad);
                let hi = roof_at(roof.get_or_insert_with(|| Upper::from_face(&p)), a, b)?;
                if hi != light07::EMPTY[0] {
                    page.insert(Lead { id: id as u32, hi });
                }
            }
        }
    }
    Ok(())
}

// This is only a usefulness test for the interval. No receiver is
// classified here. S4/C02 must evaluate both strict gates at its own z.
fn has_near_window(hi: f32, lo: f32) -> bool {
    let left = f64::from(hi) - f64::from(light07::DARK_FAR);
    let right = f64::from(lo) - f64::from(light07::DARK_NEAR);
    left < right && light07::classify([hi, lo], ((left + right) * 0.5) as f32) == Cert::Dark
}

struct Strip<'a> {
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
        for y in r.y0..r.y1 {
            let k = (y - self.rect.y0) as usize * self.rect.w()
                + (r.x0 - self.rect.x0) as usize;
            self.hi[k..k + r.w()].fill(hi);
            self.lo[k..k + r.w()].fill(lo);
        }
    }

    fn page(&mut self, view: &View, tris: &[V], r: Rect, page: DuskPage) -> Result<(), Fault> {
        // Use at most one lower witness for the entire page, including
        // its children. S3 cannot promote a mosaic of different blockers.
        for (lead, rival) in [(page.first, page.second), (page.second, page.first)] {
            if lead.id == u32::MAX || lead.hi <= page.rest {
                break;
            }
            let p = lead.project(view, tris)?;
            let lower = Lower::from_face(&p);
            let Some(inner) = lower.span(view, r) else { continue };
            let mut witness = Witness {
                inner,
                cover: lower.0.ok_or(Fault::Check)?,
                owner: &p,
                rival,
                view,
                tris,
                roofs: None,
                rest: page.rest,
            };
            return witness.resolve(self, r, lead.hi, rival.hi, 0b111);
        }
        // True empty only when the complete first pass found no support.
        self.store(r, page.first.hi, light07::EMPTY[1]);
        Ok(())
    }
}

struct Witness<'a> {
    inner: Rect,
    cover: Cover,
    owner: &'a ProjectedFace,
    rival: Lead,
    view: &'a View,
    tris: &'a [V],
    roofs: Option<(Upper, Option<Upper>)>,
    rest: f32,
}

impl Witness<'_> {
    // A resolved root uses the first pass's two ceilings directly.
    // Only an actual split needs the projection of the rival again.
    fn roofs(&mut self) -> Result<&(Upper, Option<Upper>), Fault> {
        if self.roofs.is_none() {
            let other = if self.rival.hi > self.rest {
                Some(Upper::from_face(&self.rival.project(self.view, self.tris)?))
            } else {
                None
            };
            self.roofs = Some((Upper::from_face(self.owner), other));
        }
        self.roofs.as_ref().ok_or(Fault::Check)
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
        &mut self, dst: &mut Strip<'_>, r: Rect, owner: f32, rival: f32, active: u8,
    ) -> Result<(), Fault> {
        charge_visits(&mut dst.visits[1], 1)?;
        let foreign = self.rest.max(rival);
        let hi = owner.max(foreign);
        let inner = self.inner;
        if owner <= self.rest || r.x1 <= inner.x0 || r.y1 <= inner.y0
            || r.x0 >= inner.x1 || r.y0 >= inner.y1
        {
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
            if light07::conservative_down(cap - PAD) <= self.rest {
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
        let rest = self.rest;
        for child in children {
            let (a, b) = support(child, dst.pad);
            charge_visits(&mut dst.visits[0], 1)?;
            let (roof, competitor) = self.roofs()?;
            let local = owner.min(roof_at(roof, a, b)?);
            let mut other = rival;
            if let Some(roof) = competitor {
                if rival > rest {
                    charge_visits(&mut dst.visits[0], 1)?;
                    other = rival.min(roof_at(roof, a, b)?);
                }
            }
            self.resolve(dst, child, local, other, bits)?;
        }
        Ok(())
    }
}

/// Independent, nonempty, complete dusk strip. Called instead of BOTH
/// split rasterizers. P2 retains authority over the gather and the ticket.
pub fn raster_dusk(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        if !dusk_sun(view.s) {
            return Err(Fault::Sun);
        }
        if !supported(view) || !rect.aligned() || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
            || rect.x1 > view.grid[0] || rect.y1 > view.grid[1]
        {
            return Err(Fault::Grid);
        }
        let grid = rect.pages();
        let n = grid.w().checked_mul(grid.h()).ok_or(Fault::Size)?;
        if tris.is_empty() || tris.len() % 3 != 0 || tris.len() / 3 > u32::MAX as usize
            || rect.w().checked_mul(rect.h()) != Some(hi.len()) || hi.len() != lo.len()
            || all_min.as_ref().is_some_and(|m| m.len() != n)
        {
            return Err(Fault::Size);
        }
        // Per worker, no unbounded per-face or page-by-face lists.
        let limit = (2 * 1024 * 1024) / std::mem::size_of::<DuskPage>();
        if n > limit {
            return Err(Fault::Budget);
        }
        let mut pages = Vec::new();
        pages.try_reserve_exact(n).map_err(|_| Fault::Size)?;
        if pages.capacity() > limit {
            return Err(Fault::Budget);
        }
        pages.resize(n, DuskPage::EMPTY);
        let mut dst = Strip {
            rect, hi: &mut *hi, lo: &mut *lo, visits: [0; 2],
            pad: [PAD / view.dx, PAD / view.dy], pitch: [view.dx, view.dy],
        };
        collect_pages(view, tris, rect, dst.pad, &mut pages, all_min.as_deref_mut(),
                      &mut dst.visits[0])?;
        for y in grid.y0..grid.y1 {
            let row = (y - grid.y0) as usize * grid.w();
            for x in grid.x0..grid.x1 {
                let k = row + (x - grid.x0) as usize;
                dst.page(view, tris, page_rect(x, y), pages[k])?;
            }
        }
        Ok(dst.visits)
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
        let cap = light07::conservative_down(face.ceiling - PAD);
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

// J07-R3-01. This optional pass is separate from both S3 rasterizers.
// No geometric adjacency, opacity or seam guarantee follows from two
// consecutive indices. The production stream must be the final opaque,
// unculled, packed Float3 city AS, with exactly the native shadow semantics.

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

/// Strict owner entry. The point slice belongs to the indicated AS, in
/// original order. Missing semantic evidence cannot create a new witness.
/// A stale request, by contrast, invalidates the complete private strip.
pub fn quad_cover_for_upload(
    mode: QuadMode, req: &Upload, evidence: &QuadEvidence<'_>, rect: Rect,
    hi: &[f32], lo: &mut [f32], visits: &mut [u64; 2],
) -> Result<(), Fault> {
    if mode == QuadMode::Off {
        return Ok(());
    }
    let key = req.key();
    if !req.live() || !req.ticket().same(evidence.ticket)
        || key != evidence.key || key.snapshot == 0 || key.epoch == 0
        || evidence.city_version != key.city
        || evidence.light_version != key.inputs.light.version
        || key.inputs.projection.sun != evidence.active_sun.map(f32::to_bits)
        || [evidence.as_snapshot, evidence.material_snapshot, evidence.hit_snapshot]
            != [key.snapshot; 3]
        || evidence.active_sun.map(f32::to_bits) != req.view().s.map(f32::to_bits)
    {
        lo.fill(light07::UNKNOWN[1]);
        return Err(Fault::Snapshot);
    }
    if !evidence.opaque_unculled || !evidence.native_float3
        || !evidence.watertight_shared_edges || !dusk_sun(evidence.active_sun)
        || PAGE_DUSK
    {
        lo.fill(light07::UNKNOWN[1]);
        return Err(Fault::Check);
    }
    let mut next = *visits;
    let result = supplement(req.view(), evidence.final_points, rect, hi, lo,
                            &mut next, mode == QuadMode::Guarded);
    if !req.live() {
        lo.fill(light07::UNKNOWN[1]);
        return Err(Fault::Snapshot);
    }
    result?;
    *visits = next;
    Ok(())
}

/// A bare P2 enum cannot attest AS or seam rules. Explicitly reject an
/// unsupported request rather than reporting a successful quad pass.
pub fn quad_cover(
    _view: &View, _tris: &[V], _rect: Rect, _hi: &[f32], lo: &mut [f32],
    _visits: &mut [u64; 2],
) -> Result<(), Fault> {
    lo.fill(light07::UNKNOWN[1]);
    Err(Fault::Check)
}

/// A backup face does not waive the attestation requirement either.
pub fn quad_cover_guarded(
    view: &View, tris: &[V], rect: Rect, hi: &[f32], lo: &mut [f32],
    visits: &mut [u64; 2],
) -> Result<(), Fault> {
    quad_cover(view, tris, rect, hi, lo, visits)
}

// Exact predicate on a subset of Float3. A rejected coordinate is never
// rounded to fit. With |p| <= 2^15 the scaled coordinates are <= 2^39,
// differences <= 2^40 and the six signed products sum to < 2^123.
fn coplanar(world: [V; 4]) -> bool {
    let mut t = [[0_i128; 3]; 4];
    for (out, v) in t.iter_mut().zip(world) {
        for (dst, x) in out.iter_mut().zip(v) {
            if !(x.abs() <= 32768.0) {
                return false;
            }
            let exact = f64::from(x) * 16_777_216.0;
            *dst = exact as i128;
            if *dst as f64 != exact {
                return false;
            }
        }
    }
    let diff = |p: [i128; 3]| [0, 1, 2].map(|k| p[k] - t[0][k]);
    let [x, y, z] = diff(t[1]);
    let [u, v, w] = diff(t[2]);
    let [i, j, k] = diff(t[3]);
    (y * w - z * v) * i + (z * u - x * w) * j + (x * v - y * u) * k == 0
}

// Require exactly one oppositely traversed shared edge, and four distinct
// vertices. Compare original world bits (including the sign of zero).
fn common_edge(a: [V; 3], b: [V; 3]) -> Option<(usize, usize)> {
    let bits = |p: V| p.map(f32::to_bits);
    let (a, b) = (a.map(bits), b.map(bits));
    let mut edge = None;
    for i in 0..3 {
        for j in 0..3 {
            if a[i] == b[(j + 1) % 3] && a[(i + 1) % 3] == b[j] {
                if edge.is_some() || a[(i + 2) % 3] == b[(j + 2) % 3] {
                    return None;
                }
                edge = Some((i, j));
            }
        }
    }
    edge
}

struct Member {
    cover: Cover,
    roof: Upper,
}

impl Member {
    fn new(face: &ProjectedFace, view: &View) -> Option<Self> {
        let cover = Lower::from_face(face).0?;
        cover.stable(view).then(|| Self { cover, roof: Upper::from_face(face) })
    }

    // Both quantities are extrema over SUPERSETS of the actual intersection.
    // Never clip the lower support to a partial projected triangle.
    fn interval(&self, a: [f64; 2], b: [f64; 2], hi: f32) -> Result<Option<f32>, Fault> {
        let Some(z) = self.cover.bound(a, b) else { return Ok(None) };
        let Some(top) = self.roof.upper(a, b) else { return Ok(None) };
        if !light07::zok(z) || !light07::zok(top) || z > top || top > hi
            || light07::zero_pair(top, z)
        {
            return Err(Fault::NonFinite);
        }
        Ok(Some(z))
    }
}

struct QuadCover {
    pair: [Member; 2],
    outside: [Plane; 4],
    seam: Plane,
    guard: f64,
    span: Rect,
}

impl QuadCover {
    fn try_pair(
        view: &View, rect: Rect, a: [V; 3], b: [V; 3],
        fa: &ProjectedFace, fb: &ProjectedFace,
    ) -> Option<Self> {
        let (i, j) = common_edge(a, b)?;
        let (q, r, s) = ((i + 1) % 3, (i + 2) % 3, (j + 2) % 3);
        if !coplanar([a[i], a[q], a[r], b[s]]) {
            return None;
        }
        let pair = [Member::new(fa, view)?, Member::new(fb, view)?];
        let guard = pair[0].cover.edge_guard.max(pair[1].cover.edge_guard);
        let sign = fa.normal[2].signum();
        if fb.normal[2].signum() != sign {
            return None;
        }
        // Faces P-Q-R and Q-P-S, boundary P-S-Q-R. Demand that BOTH
        // nonincident vertices are strictly inside every directed edge.
        let v = [fa.tri[i], fb.tri[s], fa.tri[q], fa.tri[r]];
        let edge = |p: Point, q: Point| {
            Plane::edge(p, [sign * (p[1] - q[1]), sign * (q[0] - p[0])])
        };
        let at = |e: Plane, p: Point| e.minimum([p[0], p[1]], [p[0], p[1]]);
        let seam = edge(v[0], v[2]);
        if !(at(seam, v[3]) > guard && at(seam, v[1]) < -guard) {
            return None;
        }
        let outside = [0, 1, 2, 3].map(|k| edge(v[k], v[(k + 1) % 4]));
        for (k, &e) in outside.iter().enumerate() {
            if !(at(e, v[(k + 2) % 4]) > guard && at(e, v[(k + 3) % 4]) > guard) {
                return None;
            }
        }
        // Only straddling cells are interesting. Each must be in both
        // conservative outer spans, including on the last row of a strip.
        let l = fa.span(view, rect)?;
        let h = fb.span(view, rect)?;
        let span = Rect {
            x0: l.x0.max(h.x0), y0: l.y0.max(h.y0),
            x1: l.x1.min(h.x1), y1: l.y1.min(h.y1),
        };
        (span.x0 < span.x1 && span.y0 < span.y1)
            .then_some(Self { pair, outside, seam, guard, span })
    }

    fn crosses(&self, a: [f64; 2], b: [f64; 2]) -> bool {
        self.seam.minimum(a, b) < -self.guard
            && self.seam.minimum(b, a) > self.guard // maximum on the same box
            && self.outside.iter().all(|e| e.minimum(a, b) > self.guard)
    }

    // Cover the nominal cell by sixteen CLOSED rectangles. Each rectangle
    // gets the entire PAD on both sides, so this never samples or assumes
    // that nearby rays hit the same triangle. Any uncertainty leaves a gap.
    fn guarded(&self, origin: [f64; 2], pad: [f64; 2], third: &Member) -> bool {
        for j in 0..4 {
            for i in 0..4 {
                let x = origin[0] + f64::from(i) * 0.25;
                let y = origin[1] + f64::from(j) * 0.25;
                let a = [x - pad[0], y - pad[1]];
                let b = [x + 0.25 + pad[0], y + 0.25 + pad[1]];
                if !self.pair[0].cover.inside(a, b)
                    && !self.pair[1].cover.inside(a, b)
                    && !third.cover.inside(a, b)
                {
                    return false;
                }
            }
        }
        true
    }

    fn fill(
        &self, view: &View, rect: Rect, hi: &[f32], lo: &mut [f32],
        third: Option<&Member>, count: &mut u64,
    ) -> Result<(), Fault> {
        let pad = [PAD / view.dx, PAD / view.dy];
        let cells = u64::from(self.span.x1 - self.span.x0)
            * u64::from(self.span.y1 - self.span.y0);
        charge_visits(count, cells)?;
        for j in self.span.y0..self.span.y1 {
            let row = (j - rect.y0) as usize * rect.w();
            for i in self.span.x0..self.span.x1 {
                let k = row + (i - rect.x0) as usize;
                if lo[k] != light07::EMPTY[1] {
                    continue;
                }
                let (x, y) = (f64::from(i), f64::from(j));
                let a = [x - pad[0], y - pad[1]];
                let b = [x + 1.0 + pad[0], y + 1.0 + pad[1]];
                if !self.crosses(a, b) {
                    continue;
                }
                let h = hi[k];
                if !light07::zok(h) {
                    return Err(Fault::NonFinite);
                }
                charge_visits(count, 2)?;
                let Some(left) = self.pair[0].interval(a, b, h)? else { continue };
                let Some(right) = self.pair[1].interval(a, b, h)? else { continue };
                let mut z = left.min(right);
                if let Some(extra) = third {
                    charge_visits(count, 16 * 3 + 1)?;
                    if !self.guarded([x, y], pad, extra) {
                        continue;
                    }
                    let Some(back) = extra.interval(a, b, h)? else { continue };
                    z = z.min(back);
                }
                if light07::zero_pair(h, z) || z > h {
                    return Err(Fault::Check);
                }
                // A receiver must still pass BOTH original strict C02 gates.
                // A far caster can veto this witness. No private upper column.
                if f64::from(h) - f64::from(z)
                    < f64::from(light07::DARK_FAR) - f64::from(light07::DARK_NEAR)
                {
                    lo[k] = z;
                }
            }
        }
        Ok(())
    }
}

fn charge_visits(count: &mut u64, n: u64) -> Result<(), Fault> {
    *count = count.checked_add(n).filter(|&v| v <= MAX_VISITS).ok_or(Fault::Budget)?;
    Ok(())
}

fn supplement(
    view: &View, tris: &[V], rect: Rect, hi: &[f32], lo: &mut [f32],
    visits: &mut [u64; 2], guarded: bool,
) -> Result<(), Fault> {
    let result = (|| {
        if !supported(view) || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
            || !rect.aligned() || rect.x1 > view.grid[0] || rect.y1 > view.grid[1]
        {
            return Err(Fault::Grid);
        }
        if tris.is_empty() || tris.len() % 3 != 0 || hi.len() != lo.len()
            || rect.w().checked_mul(rect.h()) != Some(lo.len())
        {
            return Err(Fault::Size);
        }
        if visits.iter().any(|&n| n > MAX_VISITS) {
            return Err(Fault::Budget);
        }
        if !hi.iter().zip(lo.iter()).all(|(&h, &l)| {
            (h == light07::EMPTY[0] && l == light07::EMPTY[1])
                || (light07::zok(h) && (l == light07::EMPTY[1]
                    || (light07::zok(l) && l <= h && !light07::zero_pair(h, l))))
        }) {
            return Err(Fault::NonFinite);
        }
        if !dusk_sun(view.s) {
            return Ok(());
        }
        let mut count = visits[1];
        let tri = |i: usize| [tris[i * 3], tris[i * 3 + 1], tris[i * 3 + 2]];
        let projected = |t| ProjectedFace::project(view, t).ok_or(Fault::NonFinite);
        let mut a = tri(0);
        let mut fa = projected(a)?;
        let n = tris.len() / 3;
        for i in 1..n {
            let b = tri(i);
            let fb = projected(b)?;
            if let Some(quad) = QuadCover::try_pair(view, rect, a, b, &fa, &fb) {
                if guarded {
                    // Bounded search. A missed candidate can only lose a shortcut.
                    let next = if i + 1 < n { Some(i + 1) } else { None };
                    for idx in [next, i.checked_sub(2)].into_iter().flatten() {
                        let fc = projected(tri(idx))?;
                        if let Some(backup) = Member::new(&fc, view) {
                            quad.fill(view, rect, hi, lo, Some(&backup), &mut count)?;
                        }
                    }
                } else {
                    quad.fill(view, rect, hi, lo, None, &mut count)?;
                }
            }
            a = b;
            fa = fb;
        }
        visits[1] = count;
        Ok(())
    })();
    if result.is_err() {
        lo.fill(light07::UNKNOWN[1]);
    }
    result
}
