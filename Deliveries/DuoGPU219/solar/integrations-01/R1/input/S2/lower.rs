//! S2. A lower bound on the depth of ONE opaque city-AS triangle covering
//! the entire expanded cell. Never combine partial coverage across triangles.
//! S3 must independently accumulate S1's upper bound for EVERY possible hit.
use super::layout::{Coarse, Rect, State, View, PAGE_SIDE, V};
use super::light07::{self, Cert, LightKey, DOMAIN, PAD, Z_LIMIT};

const MAX_COORD: f64 = 1_048_576.0;
const MAX_VISITS: u64 = 350_000_000;

type Point = [f64; 3];

#[derive(Clone, Copy)]
struct Plane {
    x: f64,
    y: f64,
    c: f64,
}

impl Plane {
    #[inline]
    fn edge(a: Point, b: Point, sign: f64) -> Self {
        let x = sign * (a[1] - b[1]);
        let y = sign * (b[0] - a[0]);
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
        let mut scale = 1.0f64;
        for [x, y, z] in tri {
            if !(x.abs() <= MAX_COORD && y.abs() <= MAX_COORD && z.abs() <= Z_LIMIT as f64) {
                return None;
            }
            scale = scale.max(x.abs()).max(y.abs());
        }
        let [a, b, c] = tri;
        let [bx, by, bz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        let [cx, cy, cz] = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
        let area = bx * cy - by * cx;
        let nx = bz * cy - by * cz;
        let ny = bx * cz - bz * cx;
        // SS07 stability and minimum area gates, tightened for cancellation.
        // For coordinates bounded by scale each determinant uses differences
        // <= 2*scale and two products. Also cover affine evaluation roundoff.
        let edge_guard = 1e-6 + 128.0 * f64::EPSILON * scale * scale;
        let norm2 = nx * nx + ny * ny + area * area;
        if !(area.abs() > 0.001 + edge_guard && area * area > 1e-10 * norm2.max(1.0)) {
            return Some(Self(None));
        }

        let sign = area.signum();
        let edges = [
            Plane::edge(a, b, sign),
            Plane::edge(b, c, sign),
            Plane::edge(c, a, sign),
        ];
        let floor = a[2].min(b[2]).min(c[2]);
        let ceiling = a[2].max(b[2]).max(c[2]);
        let x = nx / area;
        let y = ny / area;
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
        Some(Self(Some(Cover {
            edges,
            depth,
            floor,
            ceiling,
            scale,
            edge_guard,
        })))
    }

    /// lo/hi MUST include PAD / [dx,dy] on BOTH sides. None never proves empty.
    #[inline]
    pub fn lower(&self, lo: [f64; 2], hi: [f64; 2]) -> Option<f32> {
        let face = self.0.as_ref()?;
        if !(lo[0] < hi[0]
            && lo[1] < hi[1]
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

/// CPU counterpart of the dusk shortcut AFTER the original town_sun gates.
/// The caller supplies a resident, complete range from the current page, or
/// None on stale/unknown. Never use the lower witness alone for the far gate.
#[inline]
pub fn near_blocked(key: &LightKey, sun: V, snapshot: u32, p: V, range: Option<[f32; 2]>) -> bool {
    let Some([upper, lower]) = range else {
        return false;
    };
    sun[1] <= 0.5
        && upper.abs() < Z_LIMIT
        && lower.abs() < Z_LIMIT
        && lower < upper
        && light07::guard_build(sun).is_ok()
        && light07::certify(key, sun, snapshot, p, range) == Cert::Dark
}

/// A completed coarse proof can settle the ray before any fine-page read.
/// The caller has validated DIR and located the receiver's own coarse entry.
#[inline]
pub fn coarse_dark(key: &LightKey, sun: V, snapshot: u32, p: V, entry: Option<Coarse>) -> bool {
    let Some(e) = entry else { return false };
    (e.seal & 3) == State::Cover as u32
        && (e.page == 0) == (e.seal >> 2 == 0)
        && near_blocked(key, sun, snapshot, p, Some([e.hi, e.lo]))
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

// The public View fields must still describe the f32 head used by S4.
// Reject projective drift, degenerate axes or extremes outside SS07's budget.
fn valid_view(v: &View) -> bool {
    let exact = |x: f64| x.is_finite() && (x as f32) as f64 == x;
    let dot = |a: Point, b: Point| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let eps = light07::DIR_UNIT_EPS as f64;
    light07::guard_build(v.s).is_ok()
        && v.d == v.s.map(f64::from)
        && v.grid
            .iter()
            .all(|&n| n != 0 && n % PAGE_SIDE == 0 && f64::from(n) < MAX_COORD)
        && [v.u0, v.v0]
            .iter()
            .all(|&x| exact(x) && x.abs() <= Z_LIMIT as f64)
        && [v.dx, v.dy]
            .iter()
            .all(|&x| exact(x) && (0.5..=4.0).contains(&x))
        && [v.u, v.v].iter().all(|&axis| {
            axis.into_iter().all(exact)
                && (dot(axis, axis) - 1.0).abs() <= eps
                && dot(axis, v.d).abs() <= eps
        })
        && dot(v.u, v.v).abs() <= eps
}

fn raster(view: &View, tris: &[V], rect: Rect, lo: &mut [f32]) -> Option<u64> {
    if tris.is_empty()
        || tris.len() % 3 != 0
        || !valid_view(view)
        || rect.x0 >= rect.x1
        || rect.y0 >= rect.y1
        || rect.x1 > view.grid[0]
        || rect.y1 > view.grid[1]
        || [rect.x0, rect.y0, rect.x1, rect.y1]
            .iter()
            .any(|&n| n % PAGE_SIDE != 0)
        || rect.w().checked_mul(rect.h())? != lo.len()
        || !lo.iter().all(|&z| z == light07::EMPTY[1])
    {
        return None;
    }
    let rx = PAD / view.dx;
    let ry = PAD / view.dy;
    let mut visits = 0_u64;
    for t in tris.chunks_exact(3) {
        if !t.iter().flatten().all(|x| x.abs() <= DOMAIN) {
            return None;
        }
        let tri = [view.project(t[0]), view.project(t[1]), view.project(t[2])];
        let [a, b, c] = tri;
        // Shrink the candidate box: even the expanded cell must fit INSIDE
        // the triangle's bounding box. Rounding here can only lose witnesses.
        // This is never used for S1, dirty-region marking or empty tests.
        let span = |k: usize, pad: f64, start: u32, end: u32| {
            let left = a[k].min(b[k]).min(c[k]) + pad;
            let right = a[k].max(b[k]).max(c[k]) - pad;
            (start.max(left.ceil() as u32), end.min(right.floor() as u32))
        };
        let (y0, y1) = span(1, ry, rect.y0, rect.y1);
        if y0 >= y1 {
            continue;
        }
        let (x0, x1) = span(0, rx, rect.x0, rect.x1);
        if x0 >= x1 {
            continue;
        }
        let face = Lower::new(tri)?;
        if face.0.is_none() {
            continue;
        }
        visits = visits.checked_add(u64::from(x1 - x0) * u64::from(y1 - y0))?;
        if visits > MAX_VISITS {
            return None;
        }
        for j in y0..y1 {
            let start = (j - rect.y0) as usize * rect.w() + (x0 - rect.x0) as usize;
            let row = &mut lo[start..start + (x1 - x0) as usize];
            let y = f64::from(j);
            for (i, dst) in row.iter_mut().enumerate() {
                let x = f64::from(x0) + i as f64;
                if let Some(bound) = face.lower([x - rx, y - ry], [x + 1.0 + rx, y + 1.0 + ry]) {
                    *dst = (*dst).max(bound);
                }
            }
        }
    }
    Some(visits)
}
