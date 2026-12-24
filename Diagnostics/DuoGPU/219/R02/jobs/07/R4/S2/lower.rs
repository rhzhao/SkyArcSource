//! R4 S2. Default witness: one opaque city-AS face over an expanded cell.
//! Optional quad pass: exact common edge, coplanarity and certified coverage.
//! S3 must independently accumulate S1's upper bound for EVERY possible hit.
use super::dirty::Upload;
use super::layout::{Coarse, Fault, Rect, State, View, V};
use super::light07::{self, Cert, FrameGen, LightKey, Route, SceneExtra, PAD};
// One preflight for separate and fused paths. It applies P1 STEP_MIN/MAX,
// the per-axis FP32 error budget and the same uploaded basis for both planes.
use super::upper::{supported, BinGrid, FaceBin, ProjectedFace, Upper, MAX_VISITS};

const MAX_COORD: f64 = 1_048_576.0;

type Point = [f64; 3];

// M2 rejects subnormal light inputs before fast-math can flush them to zero.
#[inline]
fn dusk_sun(sun: V) -> bool {
    light07::day_of(sun) == Some(false) && light07::guard_build(sun).is_ok()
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
    let visits = if tris.is_empty() || tris.len() % 3 != 0 {
        None
    } else {
        let faces = tris.chunks_exact(3).map(|t| Some([t[0], t[1], t[2]]));
        raster(view, faces, rect, lo)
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
        raster(self.req.view(), faces, rect, lo)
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
) -> Option<u64> {
    if !supported(view)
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
    if !evidence.opaque_unculled || !evidence.native_float3 {
        lo.fill(light07::UNKNOWN[1]);
        return Err(Fault::Check);
    }
    if mode == QuadMode::Exact && !evidence.watertight_shared_edges {
        return Ok(());
    }
    let mut next = *visits;
    let worker = if mode == QuadMode::Guarded { quad_cover_guarded } else { quad_cover };
    let result = worker(req.view(), evidence.final_points, rect, hi, lo, &mut next);
    if !req.live() {
        lo.fill(light07::UNKNOWN[1]);
        return Err(Fault::Snapshot);
    }
    result?;
    *visits = next;
    Ok(())
}

/// Low-level worker for a host-attested watertight opaque Float3 AS ONLY.
/// A user preference or exact vertex equality alone is insufficient. Use
/// quad_cover_guarded if the hardware shared-edge contract is unavailable.
/// Both entries require immutable same-ticket geometry and finished hi/lo.
pub fn quad_cover(
    view: &View, tris: &[V], rect: Rect, hi: &[f32], lo: &mut [f32],
    visits: &mut [u64; 2],
) -> Result<(), Fault> {
    supplement(view, tris, rect, hi, lo, visits, false)
}

/// Same opaque, unculled AS contract, but no assumption about a shared-edge
/// hit. Every subcell crossing the seam needs an independent interior hit.
pub fn quad_cover_guarded(
    view: &View, tris: &[V], rect: Rect, hi: &[f32], lo: &mut [f32],
    visits: &mut [u64; 2],
) -> Result<(), Fault> {
    supplement(view, tris, rect, hi, lo, visits, true)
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
        charge_lower(count, cells)?;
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
                charge_lower(count, 2)?;
                let Some(left) = self.pair[0].interval(a, b, h)? else { continue };
                let Some(right) = self.pair[1].interval(a, b, h)? else { continue };
                let mut z = left.min(right);
                if let Some(extra) = third {
                    charge_lower(count, 16 * 3 + 1)?;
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

fn charge_lower(count: &mut u64, n: u64) -> Result<(), Fault> {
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
