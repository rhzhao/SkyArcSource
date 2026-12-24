//! R02 07/S1. Conservative city caster depth in the SS07 sun basis.
//! Cell coordinates are in fine cells, depth in metres. Both levels use
//! the very same projected vertices (including off-screen geometry).
use super::layout::{Coarse, Rect, State, View, PAGE_SIDE, V};
use super::light07;

type Point = [f64; 3];

// An affine function bounded on the complete triangle by its three vertex
// values. We use this twice: to reject a disjoint cell and to bound its z.
// Support is evaluated at a corner of the expanded box, never at a sample.
#[derive(Clone, Copy)]
struct Plane {
    x: f64,
    y: f64,
    bias: f64,
}

impl Plane {
    #[inline]
    fn max_on(self, lo: [f64; 2], hi: [f64; 2]) -> f64 {
        let x = if self.x >= 0.0 { hi[0] } else { lo[0] };
        let y = if self.y >= 0.0 { hi[1] } else { lo[1] };
        self.x * x + self.y * y + self.bias
    }

    // Treat the (possibly rounded) coefficients as given. Re-anchor on
    // ALL vertices, so errors in a slope or winding can only loosen a bound.
    #[inline]
    fn edge(x: f64, y: f64, tri: &[Point; 3]) -> Self {
        let value = |p: Point| x * p[0] + y * p[1];
        let least = value(tri[0]).min(value(tri[1])).min(value(tri[2]));
        Self {
            x,
            y,
            bias: -least + slack(x, y) + 1e-6,
        }
    }

    #[inline]
    fn roof(x: f64, y: f64, tri: &[Point; 3]) -> Self {
        let value = |p: Point| p[2] - (x * p[0] + y * p[1]);
        let top = value(tri[0]).max(value(tri[1])).max(value(tri[2]));
        Self {
            x,
            y,
            bias: top + slack(x, y),
        }
    }
}

// Includes cancellation in the two dot products and residual addition.
// The guard scales with coefficient magnitude even on a steep triangle.
const MAX_COORD: f64 = 1_048_576.0;
#[inline]
fn slack(x: f64, y: f64) -> f64 {
    32.0 * f64::EPSILON * MAX_COORD * (1.0 + x.abs() + y.abs())
}

/// Temporary per-face state, shared across the touched cells of a tile.
/// Never retain one of these per primitive in the scene.
pub struct Upper {
    min: [f64; 2],
    max: [f64; 2],
    low: f64,
    high: f64,
    planes: Option<([Plane; 3], Plane)>,
}

impl Upper {
    /// Invalid input poisons the build. It does not denote an absent caster.
    #[inline]
    pub fn new(tri: [Point; 3]) -> Option<Self> {
        if !tri.iter().all(|p| {
            p[0].abs() <= MAX_COORD
                && p[1].abs() <= MAX_COORD
                && p[2].abs() <= light07::Z_LIMIT as f64
        }) {
            return None;
        }
        let [a, b, c] = tri;
        let min = [0, 1].map(|i| a[i].min(b[i]).min(c[i]));
        let max = [0, 1].map(|i| a[i].max(b[i]).max(c[i]));
        let low = a[2].min(b[2]).min(c[2]);
        let high = a[2].max(b[2]).max(c[2]);
        let [u, v, w] = [0, 1, 2].map(|i| b[i] - a[i]);
        let [r, s, t] = [0, 1, 2].map(|i| c[i] - a[i]);
        let nx = v * t - w * s;
        let ny = w * r - u * t;
        let nz = u * s - v * r;
        // Same stability cut as SS07. A thin, degenerate or grazing
        // triangle contributes its full z ceiling across its padded box.
        let stable = nz.abs() > 1e-5 * (nx * nx + ny * ny + nz * nz).sqrt().max(1.);
        let planes = stable.then(|| {
            let sign = nz.signum();
            let edge =
                |p: Point, q: Point| Plane::edge(sign * (p[1] - q[1]), sign * (q[0] - p[0]), &tri);
            (
                [edge(a, b), edge(b, c), edge(c, a)],
                Plane::roof(-nx / nz, -ny / nz, &tri),
            )
        });
        Some(Self {
            min,
            max,
            low,
            high,
            planes,
        })
    }

    /// Expanded closed box, in the SAME units as the projected vertices.
    /// None means strictly disjoint. Positive infinity requires fallback.
    #[inline]
    pub fn upper(&self, lo: [f64; 2], hi: [f64; 2]) -> Option<f32> {
        for i in 0..2 {
            if !(lo[i] >= -MAX_COORD && lo[i] < hi[i] && hi[i] <= MAX_COORD) {
                return Some(light07::UNKNOWN[0]);
            }
        }
        // The intersection cannot extend outside the projected face AABB.
        // Clip the support box first so a high corner beyond a narrow roof
        // cannot inflate the bound. Keep point/line contacts on either side.
        let lo = [0, 1].map(|i| lo[i].max(self.min[i]));
        let hi = [0, 1].map(|i| hi[i].min(self.max[i]));
        if lo[0] > hi[0] || lo[1] > hi[1] {
            return None;
        }
        let mut z = self.high;
        if let Some((edges, roof)) = &self.planes {
            if edges.iter().any(|edge| edge.max_on(lo, hi) < 0.) {
                return None;
            }
            // Ill-conditioned contact: keep the full vertex ceiling if
            // the local plane falls below every vertex (e.g. SAT slack).
            let local = roof.max_on(lo, hi);
            if local >= self.low {
                z = z.min(local);
            }
        }
        Some(light07::conservative_up(z + light07::PAD))
    }
}

// Require the same representable coefficients as the packed GPU header.
// Reject pitch/extent outside the error envelope of the SS07 profiles.
fn supported(view: &View) -> bool {
    let dot = |a: Point, b: Point| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let eps = f64::from(light07::DIR_UNIT_EPS);
    let exact = |v: f64| v.is_finite() && f64::from(v as f32) == v;
    let axis_ok = |a: Point| {
        a.into_iter().all(exact) && (dot(a, a) - 1.).abs() <= eps && dot(a, view.d).abs() <= eps
    };
    light07::guard_build(view.s).is_ok()
        && view.d == view.s.map(f64::from)
        && axis_ok(view.u)
        && axis_ok(view.v)
        && dot(view.u, view.v).abs() <= eps
        && [view.dx, view.dy]
            .into_iter()
            .all(|d| exact(d) && (0.5..=4.).contains(&d))
        && [view.u0, view.v0]
            .into_iter()
            .all(|v| exact(v) && v.abs() <= f64::from(light07::Z_LIMIT))
        && view
            .grid
            .into_iter()
            .all(|n| n != 0 && n % PAGE_SIDE == 0 && f64::from(n) < MAX_COORD)
}

/// Build one private, page-aligned, row-major upper strip from a complete
/// city AS stream. No prior extrema survive a deletion or movement. On failure
/// the caller MUST invalidate the entire strip, including its lower plane.
pub fn upper(view: &View, tris: &[V], rect: Rect, hi: &mut [f32]) -> Option<u64> {
    let result = raster(view, tris, rect, hi);
    if result.is_none() {
        hi.fill(light07::UNKNOWN[0]);
    }
    result
}

const MAX_VISITS: u64 = 350_000_000;

fn raster(view: &View, tris: &[V], rect: Rect, hi: &mut [f32]) -> Option<u64> {
    let Rect { x0, y0, x1, y1 } = rect;
    if !supported(view)
        || x0 >= x1
        || y0 >= y1
        || x1 > view.grid[0]
        || y1 > view.grid[1]
        || [x0, y0, x1, y1].into_iter().any(|i| i % PAGE_SIDE != 0)
        || tris.is_empty()
        || tris.len() % 3 != 0
        || hi.len() != rect.w().checked_mul(rect.h())?
        || !hi.iter().all(|&z| z == light07::EMPTY[0])
    {
        return None;
    }
    let rx = light07::PAD / view.dx;
    let ry = light07::PAD / view.dy;
    let stride = rect.w();
    let mut visits = 0u64;
    for t in tris.chunks_exact(3) {
        if !t.iter().flatten().all(|v| v.abs() <= light07::DOMAIN) {
            return None;
        }
        let tri = [view.project(t[0]), view.project(t[1]), view.project(t[2])];
        // The validated basis and finite AS inputs bound every projection.
        // Clip against the strip BEFORE setting up the three edge equations.
        let span = |axis: usize, pad: f64, first: u32, end: u32| {
            let [a, b, c] = tri.map(|p| p[axis]);
            let lo = a.min(b).min(c) - pad;
            let hi = a.max(b).max(c) + pad;
            // Keep +1 before conversion: floor(-0.1)+1 is 0, not 1.
            let start = lo.floor().max(f64::from(first)) as u32;
            let stop = (hi.floor() + 1.).min(f64::from(end)) as u32;
            (start, stop)
        };
        let (j0, j1) = span(1, ry, y0, y1);
        if j0 >= j1 {
            continue;
        }
        let (i0, i1) = span(0, rx, x0, x1);
        if i0 >= i1 {
            continue;
        }
        visits = visits.checked_add(u64::from(i1 - i0) * u64::from(j1 - j0))?;
        if visits > MAX_VISITS {
            return None;
        }
        let face = Upper::new(tri)?;
        for j in j0..j1 {
            let offset = ((j - y0) as usize) * stride + (i0 - x0) as usize;
            let row = &mut hi[offset..offset + (i1 - i0) as usize];
            let bottom = f64::from(j) - ry;
            let top = f64::from(j + 1) + ry;
            for (i, cell) in (i0..i1).zip(row) {
                let lo = [f64::from(i) - rx, bottom];
                let hi = [f64::from(i + 1) + rx, top];
                if let Some(z) = face.upper(lo, hi) {
                    if !z.is_finite() {
                        return None;
                    }
                    *cell = (*cell).max(z);
                }
            }
        }
    }
    Some(visits)
}

/// Day fast path, before fetching the optional refinement. The caller gates
/// RT/direct sun, validates the DIR and supplies this receiver's own entry.
/// p has NOT yet been lifted. False means refine or run the unmodified ray.
#[inline]
pub fn coarse_lit(
    key: &light07::LightKey,
    sun: V,
    snapshot: u32,
    p: V,
    entry: Option<Coarse>,
) -> bool {
    let Some(e) = entry else {
        return false;
    };
    if !(sun[1] > 0.5 && light07::guard_build(sun).is_ok()) {
        return false;
    }
    let state = e.seal & 3;
    let valid = if state == State::Empty as u32 {
        e.page == 0 && e.seal >> 2 == 0 && [e.hi, e.lo] == light07::EMPTY
    } else if state == State::Upper as u32 {
        e.hi.abs() < light07::Z_LIMIT && e.lo == f32::NEG_INFINITY
    } else if state == State::Cover as u32 {
        e.hi.abs() < light07::Z_LIMIT && e.lo.abs() < light07::Z_LIMIT && e.lo <= e.hi
    } else {
        false
    };
    // The Upper state's -inf lower field is unused. Pass only the finite
    // upper certificate to C02, never a non-finite value or a dark proof.
    valid
        && (e.page == 0) == (e.seal >> 2 == 0)
        && light07::certify(key, sun, snapshot, p, Some([e.hi, light07::EMPTY[1]]))
            == light07::Cert::Lit
}
