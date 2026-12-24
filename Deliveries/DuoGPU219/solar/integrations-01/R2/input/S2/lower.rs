//! R2 S2. A lower bound on the depth of ONE opaque city-AS triangle covering
//! the entire expanded cell. Never combine partial coverage across triangles.
//! S3 must independently accumulate S1's upper bound for EVERY possible hit.
use super::layout::{Coarse, Rect, State, View, V};
use super::light07::{self, Cert, FrameGen, LightKey, PAD, Z_LIMIT};
// One preflight for separate and fused paths. It applies P1 STEP_MIN/MAX,
// the per-axis FP32 error budget and the same uploaded basis for both planes.
use super::upper::{supported, ProjectedFace, MAX_VISITS};

const MAX_COORD: f64 = 1_048_576.0;

type Point = [f64; 3];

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
        let gx = f.depth.x / view.dx;
        let gy = f.depth.y / view.dy;
        if !(1.0 > 1e-10 * (gx * gx + gy * gy + 1.0)) {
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
        if !(hi[0] - lo[0] > 1.0
            && hi[1] - lo[1] > 1.0
            && lo[0] >= -face.scale
            && lo[1] >= -face.scale
            && hi[0] <= face.scale
            && hi[1] <= face.scale)
        {
            return None;
        }
        if !face
            .edges
            .iter()
            .all(|e| e.minimum(lo, hi) > face.edge_guard)
        {
            return None;
        }
        let min_z = face.depth.minimum(lo, hi);
        if !min_z.is_finite() || min_z > face.ceiling {
            return None;
        }
        // Both the global vertex minimum and local plane minimum bound z.
        Some(light07::conservative_down(min_z.max(face.floor) - PAD))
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
    light07::zok(upper)
        && light07::zok(lower)
        && lower <= upper
        && light07::guard_build(frame.sun).is_ok()
        && frame.sun[1] <= 0.5
        && light07::certify(key, frame, p, range, None) == Cert::Dark
}

/// A completed coarse proof can settle the ray before any fine-page read.
/// The caller has validated DIR and located the receiver's own coarse entry.
#[inline]
pub fn coarse_dark(key: &LightKey, frame: &FrameGen, p: V, entry: Option<Coarse>) -> bool {
    let Some(e) = entry else { return false };
    e.state() == State::Cover
        && (e.page == 0) == (e.code() == 0)
        && near_blocked(key, frame, p, Some([e.hi, e.lo]))
}

/// Build a complete strip of fine cells. The input set is the immutable city
/// AS stream, or its conservative strip subset. All old witnesses are discarded
/// even on incremental rebuild: deletion may reveal a different blocker.
/// None means the entire strip (including coarse entries) must be UNKNOWN.
pub fn lower(view: &View, tris: &[V], rect: Rect, lo: &mut [f32]) -> Option<u64> {
    let visits = raster(view, tris, rect, lo);
    if visits.is_none() {
        lo.fill(light07::UNKNOWN[1]);
    }
    visits
}

/// Optional low-sun profile for the shared S6 request, never a private
/// S2 remap. Preserve the 3072 m by 1024 m footprint and number of cells.
/// At low elevation the V axis is nearly vertical. Spend more cells on V.
pub fn dusk_view(sun: V, centre: [f64; 3]) -> Option<View> {
    if light07::guard_build(sun).is_err() || sun[1] > 0.5 {
        return None;
    }
    let view = View::new(sun, centre, [1536, 2048], 2.0, 0.5).ok()?;
    supported(&view).then_some(view)
}

fn raster(view: &View, tris: &[V], rect: Rect, lo: &mut [f32]) -> Option<u64> {
    if tris.is_empty()
        || tris.len() % 3 != 0
        || !supported(view)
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
    for t in tris.chunks_exact(3) {
        let projected = ProjectedFace::project(view, [t[0], t[1], t[2]])?;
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
                    if !(bound.abs() < Z_LIMIT) {
                        return None;
                    }
                    *dst = (*dst).max(bound);
                }
            }
        }
    }
    Some(visits)
}
