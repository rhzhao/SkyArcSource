//! R02 07/S1 R30. Conservative city caster depth in the SS07 sun basis.
//! Cell coordinates are in fine cells, depth in metres. Both levels use
//! the very same projected vertices (including off-screen geometry).
use super::layout::{
    Coarse, DirBuf, Dirty, Fault, PoolBuf, Rect, State, Ticket, View,
    COARSE_AXIS_MAX, FLAG_LOWER, FLAG_UPPER, PAGE_MASK, PAGE_SIDE, V,
};
use super::{dirty, light07};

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

// One set of vertex checks for the optional bin pass and both rasterizers.
// Check all three vertices before any min/max, including out-of-grid faces.
#[inline]
fn project_points(view: &View, tri: [V; 3]) -> Option<[Point; 3]> {
    if !tri.iter().flatten().all(|x| x.abs() <= light07::DOMAIN) {
        return None;
    }
    Some(tri.map(|p| view.project(p)))
}

#[inline]
fn bounds(tri: &[Point; 3]) -> Option<(Point, Point)> {
    // Reserve enough room for both outward roundings. The predecessor of
    // Z_LIMIT is the largest representable legal magnitude.
    let limit = f64::from(f32::from_bits(light07::Z_LIMIT.to_bits() - 1));
    if !tri.iter().all(|p| {
        p[0].abs() <= MAX_COORD && p[1].abs() <= MAX_COORD
            && p[2].abs() + light07::PAD <= limit
    }) {
        return None;
    }
    let [a, b, c] = *tri;
    let min = [0, 1, 2].map(|i| a[i].min(b[i]).min(c[i]));
    let max = [0, 1, 2].map(|i| a[i].max(b[i]).max(c[i]));
    Some((min, max))
}

/// JC-R2-02. One entry per original AS face, indexed by P2's CSR face id.
/// Both intervals are half open internally. The all-zero value misses.
/// Refill the storage on every job, even on a same-size period switch.
#[derive(Clone, Copy, Debug, Default)]
pub struct FaceBin {
    x0: u16,
    x1: u16,
    first: u16,
    end: u16,
}

impl FaceBin {
    /// P2 uses an inclusive interval and [1, 0] for no band.
    #[inline]
    pub fn bands(self) -> [u16; 2] {
        if self.first < self.end {
            [self.first, self.end - 1]
        } else {
            [1, 0]
        }
    }

    /// Only for strips in bands(). The caller uses the same list for
    /// upper, allMin and lower, including triangles without a witness.
    #[inline]
    pub fn touches_x(self, rect: Rect) -> bool {
        rect.x0 < rect.x1 && u32::from(self.x0) < rect.x1 && rect.x0 < u32::from(self.x1)
    }
}

/// A worker-local projection for one granted View. No table, ticket
/// issuance, previous-period fallback or persistent geometry cache.
pub struct BinGrid {
    view: View,
    strip_rows: u32,
    band_bits: u32,
    x_shift: u32,
}

impl BinGrid {
    // Distinct from zero-filled storage and the unpacked [1,0] sentinel.
    const MISS: [u16; 2] = [u16::MAX, 0];

    pub fn new(view: &View, strip_rows: u32) -> Option<Self> {
        if strip_rows == 0 || strip_rows % PAGE_SIDE != 0 || !supported(view) {
            return None;
        }
        // One-based band numbers reserve zero for an invalid endpoint.
        // At most 2048 bands, so even the largest profile leaves 4 X bits.
        let bands = view.grid[1].div_ceil(strip_rows);
        let band_bits = u32::BITS - bands.leading_zeros();
        let x_bits = u32::BITS - (view.grid[0] - 1).leading_zeros();
        let x_shift = (x_bits + band_bits).saturating_sub(u16::BITS);
        Some(Self { view: *view, strip_rows, band_bits, x_shift })
    }

    /// Select the exact current ray, including signed zero. The other
    /// period can still be built explicitly with its own grant and new().
    pub fn active(view: &View, strip_rows: u32, sun: V) -> Option<Self> {
        if view.s.map(f32::to_bits) != sun.map(f32::to_bits) {
            return None;
        }
        Self::new(view, strip_rows)
    }

    /// Optional replacement for P2's two u16 band endpoints. Encode the
    /// inclusive leftmost and rightmost X buckets in their unused high bits.
    /// Coarsening only admits more faces. No depth or proof is quantized.
    #[inline]
    pub fn packed(&self, tri: [V; 3]) -> Option<[u16; 2]> {
        let b = self.project(tri)?;
        if b.first == b.end {
            return Some(Self::MISS);
        }
        let endpoint = |x: u16, band: u16| {
            let bucket = u32::from(x) >> self.x_shift;
            u16::try_from((bucket << self.band_bits) | u32::from(band)).ok()
        };
        Some([endpoint(b.x0, b.first + 1)?, endpoint(b.x1 - 1, b.end)?])
    }

    #[inline]
    fn unpack(&self, word: [u16; 2]) -> Option<FaceBin> {
        if word == Self::MISS {
            return Some(FaceBin::default());
        }
        let mask = (1u32 << self.band_bits) - 1;
        let [a, b] = word.map(u32::from);
        let first = (a & mask).checked_sub(1)?;
        let end = b & mask;
        let [w, h] = self.view.grid;
        let x0 = (a >> self.band_bits) << self.x_shift;
        let last = (b >> self.band_bits) << self.x_shift;
        if first >= end || end > h.div_ceil(self.strip_rows) || x0 > last || last >= w {
            return None;
        }
        Some(FaceBin {
            x0: x0 as u16,
            x1: (last + (1 << self.x_shift)).min(w) as u16,
            first: first as u16,
            end: end as u16,
        })
    }

    /// Use this in BOTH CSR passes. None rejects the candidate.
    #[inline]
    pub fn packed_bands(&self, word: [u16; 2]) -> Option<[u16; 2]> {
        Some(self.unpack(word)?.bands())
    }

    /// Use on this band's CSR list before fetching the triangle vertices.
    /// A wrong band or a malformed record invalidates the whole job.
    #[inline]
    pub fn packed_touches_x(&self, word: [u16; 2], rect: Rect) -> Option<bool> {
        if !valid_rect(&self.view, rect) {
            return None;
        }
        let b = self.unpack(word)?;
        let band = rect.y0 / self.strip_rows;
        if band != (rect.y1 - 1) / self.strip_rows
            || band < u32::from(b.first) || band >= u32::from(b.end)
        {
            return None;
        }
        Some(b.touches_x(rect))
    }

    /// Reuse only a private scratch allocation. A failure leaves no face
    /// ids to consume. The caller must abort on None and recheck the same
    /// live grant before committing, including after a successful fill.
    pub fn fill(
        &self,
        tris: &[V],
        bins: &mut Vec<FaceBin>,
        live: impl Fn() -> bool,
    ) -> Option<()> {
        bins.clear();
        if !live() || tris.is_empty() || tris.len() % 3 != 0 {
            return None;
        }
        let count = tris.len() / 3;
        if count > u32::MAX as usize {
            return None;
        }
        bins.try_reserve_exact(count).ok()?;
        for (i, tri) in tris.chunks_exact(3).enumerate() {
            if i % 1024 == 0 && !live() {
                bins.clear();
                return None;
            }
            let Some(bin) = self.project([tri[0], tri[1], tri[2]]) else {
                bins.clear();
                return None;
            };
            bins.push(bin);
        }
        if !live() {
            bins.clear();
            return None;
        }
        Some(())
    }

    /// None rejects the whole job. Only a successful empty FaceBin may be
    /// omitted. P2 can retain X alongside the row bands for dirty runs.
    #[inline]
    pub fn project(&self, tri: [V; 3]) -> Option<FaceBin> {
        self.projected(project_points(&self.view, tri)?)
    }

    #[inline]
    fn projected(&self, points: [Point; 3]) -> Option<FaceBin> {
        let v = &self.view;
        let (lo, hi) = bounds(&points)?;
        let axis = |k: usize, pitch: f64| {
            let pad = light07::PAD / pitch + 1.0;
            let start = (lo[k] - pad).floor().max(0.0) as u32;
            let stop = ((hi[k] + pad).floor() + 1.0).clamp(0.0, f64::from(v.grid[k])) as u32;
            (start, stop)
        };
        let (x0, x1) = axis(0, v.dx);
        let (y0, y1) = axis(1, v.dy);
        if x0 >= x1 || y0 >= y1 {
            return Some(FaceBin::default());
        }
        // supported bounds each clipped axis by 16384. Divide after
        // clipping, retaining the final, possibly incomplete row band.
        Some(FaceBin {
            x0: x0 as u16,
            x1: x1 as u16,
            first: (y0 / self.strip_rows) as u16,
            end: ((y1 - 1) / self.strip_rows + 1) as u16,
        })
    }
}

/// Stack-only shared setup for one triangle. Use the same View throughout
/// a strip. The final city AS order and point stream are never modified.
#[derive(Debug)]
pub struct ProjectedFace {
    pub tri: [Point; 3],
    pub normal: Point,
    pub min: Point,
    pub max: Point,
    pub scale: f64,
    pub edges: [[f64; 2]; 3],
}

impl ProjectedFace {
    /// Call supported(view) once before entering the primitive loop.
    /// A bad primitive rejects the strip even if it appears off-grid.
    #[inline]
    pub fn project(view: &View, tri: [V; 3]) -> Option<Self> {
        Self::new(project_points(view, tri)?)
    }

    #[inline]
    pub fn new(tri: [Point; 3]) -> Option<Self> {
        let (min, max) = bounds(&tri)?;
        let [a, b, c] = tri;
        let scale = 1.0_f64.max(-min[0]).max(-min[1]).max(max[0]).max(max[1]);
        let [u, v, w] = [0, 1, 2].map(|i| b[i] - a[i]);
        let [r, s, t] = [0, 1, 2].map(|i| c[i] - a[i]);
        let normal = [v * t - w * s, w * r - u * t, u * s - v * r];
        let sign = normal[2].signum();
        let edge = |p: Point, q: Point| [sign * (p[1] - q[1]), sign * (q[0] - p[0])];
        Some(Self {
            tri,
            normal,
            min,
            max,
            scale,
            edges: [edge(a, b), edge(b, c), edge(c, a)],
        })
    }

    /// Padded fine-cell AABB clipped to a validated half-open strip. This
    /// is the only broad phase shared by hi and allMin. A cover witness
    /// instead needs S2's *inset* candidate box.
    #[inline]
    pub fn span(&self, view: &View, rect: Rect) -> Option<Rect> {
        let axis = |i: usize, pitch: f64, first: u32, end: u32| {
            let r = light07::PAD / pitch;
            // Inclusive left contact: if min-r is integral the cell
            // immediately to its left also touches the closed box.
            let a = ((self.min[i] - r).ceil() - 1.).max(f64::from(first)) as u32;
            let b = ((self.max[i] + r).floor() + 1.).min(f64::from(end)) as u32;
            (a, b)
        };
        let (x0, x1) = axis(0, view.dx, rect.x0, rect.x1);
        let (y0, y1) = axis(1, view.dy, rect.y0, rect.y1);
        (x0 < x1 && y0 < y1).then_some(Rect { x0, y0, x1, y1 })
    }

    /// Includes every possible caster, even a grazing triangle or a
    /// behind-origin face. A false overlap can only lose a shortcut.
    #[inline]
    pub fn all_min(&self) -> f32 {
        light07::conservative_down(self.min[2] - light07::PAD)
    }
}

pub struct Upper {
    min: [f64; 2],
    max: [f64; 2],
    low: f64,
    high: f64,
    planes: Option<([Plane; 3], Plane)>,
}

impl Upper {
    #[inline]
    pub fn new(tri: [Point; 3]) -> Option<Self> {
        Some(Self::from_face(&ProjectedFace::new(tri)?))
    }

    #[inline]
    pub fn from_face(face: &ProjectedFace) -> Self {
        let [nx, ny, nz] = face.normal;
        // Preserve SS07's grazing-face guard, even on anisotropic grids.
        let stable = nz.abs() > 1e-5 * (nx * nx + ny * ny + nz * nz).sqrt().max(1.);
        let planes = stable.then(|| {
            let edges = face.edges.map(|[x, y]| Plane::edge(x, y, &face.tri));
            (edges, Plane::roof(-nx / nz, -ny / nz, &face.tri))
        });
        Self {
            min: [face.min[0], face.min[1]],
            max: [face.max[0], face.max[1]],
            low: face.min[2],
            high: face.max[2],
            planes,
        }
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

pub const MAX_VISITS: u64 = 350_000_000;

/// Check each axis in metres so day and dusk can use different pitches.
/// Use the actual f32 header vectors, even for the long dusk axis.
/// u = FP32 unit roundoff. Budget gamma(3) for the dot product, plus
/// 8u for offset/division on an in-grid result (inverse error bound).
/// This assumes the shader uses the C02 FP32 expression, never half.
fn axis_supported(n: u32, pitch: f64, offset: f64, axis: Point, sun: Point) -> bool {
    let exact = |v: f64| v.is_finite() && f64::from(v as f32) == v;
    if n == 0
        || n % PAGE_SIDE != 0
        || n / PAGE_SIDE > COARSE_AXIS_MAX
        || !(exact(pitch) && exact(offset))
        || pitch <= 0.0
        || f64::from(n) * pitch > f64::from(light07::Z_LIMIT)
        || offset.abs() > f64::from(light07::Z_LIMIT)
    {
        return false;
    }
    let u = 0.5 * f64::from(f32::EPSILON);
    let norm1 = axis[0].abs() + axis[1].abs() + axis[2].abs();
    let dot_bound = norm1 * f64::from(light07::DOMAIN);
    let dot_error = dot_bound * (3.0 * u) / (1.0 - 3.0 * u);
    let quant = f64::from(n) * pitch * (8.0 * u) / (1.0 - 8.0 * u);
    let along = dot(axis, sun).abs();
    let drift = along * f64::from(light07::LIMIT);
    // C02 checks all six basis products. This additional bound covers the
    // actual along-ray drift and every input before clipping to the grid.
    (dot_bound + offset.abs() + light07::PAD) / pitch <= MAX_COORD
        && dot_error + quant + drift < light07::PAD
}

#[inline]
fn dot(a: Point, b: Point) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// Shared preflight for the split and fused strip builders. A View can be
/// constructed from public fields, so compare CPU and upload coefficients.
pub fn supported(view: &View) -> bool {
    // Delegate the canonical STEP_MIN / STEP_MAX range to P1 instead of
    // copying it. Enforce our independent error budget on the exact header.
    View::from_parts(
        view.s,
        view.uf,
        view.vf,
        view.u0 as f32,
        view.v0 as f32,
        view.grid,
        view.dx as f32,
        view.dy as f32,
    )
    .is_ok()
        && light07::guard_build(view.s).is_ok()
        && light07::view_ok(view.s, view.uf, view.vf).is_ok()
        && view.d.map(f64::to_bits) == view.s.map(f64::from).map(f64::to_bits)
        && view.u.map(f64::to_bits) == view.uf.map(f64::from).map(f64::to_bits)
        && view.v.map(f64::to_bits) == view.vf.map(f64::from).map(f64::to_bits)
        && axis_supported(view.grid[0], view.dx, view.u0, view.u, view.d)
        && axis_supported(view.grid[1], view.dy, view.v0, view.v, view.d)
}

#[inline]
fn valid_rect(view: &View, r: Rect) -> bool {
    r.x0 < r.x1 && r.y0 < r.y1 && r.x1 <= view.grid[0] && r.y1 <= view.grid[1] && r.aligned()
}

// The single projection pass owns the complete coarse result. It never
// keeps the original AS alive, nor asks workers to reproject a triangle.
// Defer both levels of the directory until the first retained run.
// A group indexes at most 64 blocks; none of the three Vecs grows
// beyond its original reservation. No transient reallocation copy.
const CACHE_BLOCK: usize = 256;
const CACHE_GROUP: usize = 64;
const PREDECESSOR_SLOTS: usize = 2048;
const ROW_WORDS: usize = (COARSE_AXIS_MAX as usize + 63) / 64;
pub const DAY_ROW_BYTES: usize = std::mem::size_of::<[u64; ROW_WORDS]>();

/// Pre-ticket only. The caller has already reserved every other item
/// (including any shared loan). This is a ceiling on row masks alone.
/// P2 must re-price the full schedule before using a lower worker count.
pub fn day_worker_limit(limit: u64, fixed: u64, requested: usize) -> Result<usize, Fault> {
    if requested == 0 {
        return Err(Fault::Size);
    }
    let room = limit.checked_sub(fixed).ok_or(Fault::Budget)?;
    let unit = u64::try_from(DAY_ROW_BYTES).map_err(|_| Fault::Size)?;
    let fit = room.checked_div(unit).ok_or(Fault::Size)?;
    if fit == 0 {
        return Err(Fault::Budget);
    }
    Ok(requested.min(fit.min(64) as usize))
}

const NO_LINK: u32 = u32::MAX;
// Source-level rollback inside the opt-in dayproj path. Neither the
// ordered local grant nor the floating point solver depends on this.
const DAY_NARROW: bool = false;

// All projection allocations overlap until sealing or a terminal return.
// No allocation follows an early arena release or abandoned conversion.
// Keep this counter outside the fallible build so even a failed directory,
// cancellation in pack, or fallback to bins cannot lose the high-water mark.
#[derive(Default)]
struct DayBudget {
    limit: usize,
    peak: usize,
}

impl DayBudget {
    fn remaining(&self) -> usize {
        self.limit.saturating_sub(self.peak)
    }
}

fn day_storage<T>(n: usize, left: &mut DayBudget) -> Result<Vec<T>, Fault> {
    let bytes = std::mem::size_of::<T>();
    if n.checked_mul(bytes).ok_or(Fault::Budget)? > left.remaining() {
        return Err(Fault::Budget);
    }
    let mut v = Vec::new();
    v.try_reserve_exact(n).map_err(|_| Fault::Budget)?;
    // Even an unexpectedly oversized allocation existed before rejection.
    let Some(peak) = v.capacity().checked_mul(bytes).and_then(|b| left.peak.checked_add(b)) else {
        left.peak = usize::MAX;
        return Err(Fault::Size);
    };
    left.peak = peak;
    if peak > left.limit {
        return Err(Fault::Check);
    }
    Ok(v)
}

struct DayCache<T> {
    groups: Vec<Vec<Vec<T>>>,
    len: usize,
    limit: usize,
    bytes: usize,
}

impl<T> DayCache<T> {
    fn new(max: usize, left: usize) -> Self {
        let limit = max.min(left / std::mem::size_of::<T>()).min(NO_LINK as usize);
        Self { groups: Vec::new(), len: 0, limit, bytes: 0 }
    }

    fn start_block(&mut self, left: &mut DayBudget) -> Result<(), Fault> {
        let block = self.len / CACHE_BLOCK;
        let group = block / CACHE_GROUP;
        let remaining = self.limit - self.len;
        if self.groups.is_empty() {
            self.groups = day_storage(self.limit.div_ceil(CACHE_BLOCK * CACHE_GROUP), left)?;
        }
        if group == self.groups.len() {
            if self.groups.len() == self.groups.capacity() {
                return Err(Fault::Check);
            }
            let count = remaining.div_ceil(CACHE_BLOCK).min(CACHE_GROUP);
            self.groups.push(day_storage(count, left)?);
        }
        let blocks = self.groups.get_mut(group).ok_or(Fault::Check)?;
        if blocks.len() != block % CACHE_GROUP || blocks.len() == blocks.capacity() {
            return Err(Fault::Check);
        }
        blocks.push(day_storage(remaining.min(CACHE_BLOCK), left)?);
        Ok(())
    }

    fn push(&mut self, value: T, left: &mut DayBudget) -> Result<u32, Fault> {
        let i = self.len;
        if i >= self.limit {
            return Err(Fault::Budget);
        }
        if i % CACHE_BLOCK == 0 {
            let before = left.peak;
            let reserved = self.start_block(left);
            // Optional geometry can stop after a partially allocated
            // directory. Charge those retained headers on that path too.
            let used = left.peak.checked_sub(before).ok_or(Fault::Check)?;
            self.bytes = self.bytes.checked_add(used).ok_or(Fault::Size)?;
            reserved?;
        }
        let block = i / CACHE_BLOCK;
        let dst = self.groups.get_mut(block / CACHE_GROUP)
            .and_then(|g| g.get_mut(block % CACHE_GROUP)).ok_or(Fault::Check)?;
        if dst.len() != i % CACHE_BLOCK || dst.len() == dst.capacity() {
            return Err(Fault::Check);
        }
        dst.push(value);
        self.len += 1;
        Ok(i as u32)
    }

    fn get_mut(&mut self, id: u32) -> Result<&mut T, Fault> {
        let i = id as usize;
        let block = i / CACHE_BLOCK;
        self.groups.get_mut(block / CACHE_GROUP)
            .and_then(|g| g.get_mut(block % CACHE_GROUP))
            .and_then(|b| b.get_mut(i % CACHE_BLOCK))
            .ok_or(Fault::Check)
    }

    #[inline]
    fn get(&self, id: u32) -> Result<&T, Fault> {
        let i = id as usize;
        let block = i / CACHE_BLOCK;
        self.groups.get(block / CACHE_GROUP)
            .and_then(|g| g.get(block % CACHE_GROUP))
            .and_then(|b| b.get(i % CACHE_BLOCK))
            .ok_or(Fault::Check)
    }
}

// Half-open coarse columns in one row for one projected face. A gap
// always ends the run, even when the next retained face has the same X.
#[derive(Clone, Copy)]
struct DayLink {
    face: u32,
    next: u32,
    x0: u16,
    x1: u16,
}

// Job-private row bins only. Keep the logical link and traffic cap wide.
// Each retained face owns at least one link, so the same limit bounds
// both zero-based indices. The original AS primitive id is never packed.
enum DayLinks {
    Wide(DayCache<DayLink>),
    Compact(DayCache<[u32; 2]>),
}

impl DayLinks {
    const END: u32 = 0x00ff_ffff;

    fn compact(columns: u32, max: usize) -> bool {
        columns <= 256 && max <= Self::END as usize
    }

    fn new(columns: u32, max: usize, left: usize) -> Self {
        // Keep the old directory bound even when little scratch remains.
        let limit = max.min(left / std::mem::size_of::<DayLink>());
        if Self::compact(columns, max) {
            return Self::Compact(DayCache::new(limit, left));
        }
        Self::Wide(DayCache::new(limit, left))
    }

    fn len(&self) -> usize {
        match self {
            Self::Wide(v) => v.len,
            Self::Compact(v) => v.len,
        }
    }

    #[inline]
    fn encode(r: DayLink) -> Result<[u32; 2], Fault> {
        if r.x0 >= r.x1 || r.x1 > 256 || r.face >= Self::END
            || (r.next != NO_LINK && r.next >= Self::END)
        {
            return Err(Fault::Check);
        }
        // Store the last included column, so [0,256) is exact.
        let next = if r.next == NO_LINK { Self::END } else { r.next };
        Ok([r.face | (u32::from(r.x0) << 24), next | (u32::from(r.x1 - 1) << 24)])
    }

    #[inline]
    fn get(&self, id: u32) -> Result<DayLink, Fault> {
        let [a, b] = match self {
            Self::Wide(v) => return v.get(id).copied(),
            Self::Compact(v) => *v.get(id)?,
        };
        let next = b & Self::END;
        Ok(DayLink {
            face: a & Self::END,
            next: if next == Self::END { NO_LINK } else { next },
            x0: (a >> 24) as u16,
            x1: (b >> 24) as u16 + 1,
        })
    }

    fn replace(&mut self, id: u32, r: DayLink) -> Result<(), Fault> {
        match self {
            Self::Wide(v) => *v.get_mut(id)? = r,
            Self::Compact(v) => *v.get_mut(id)? = Self::encode(r)?,
        }
        Ok(())
    }

    fn push(&mut self, r: DayLink, left: &mut DayBudget) -> Result<u32, Fault> {
        match self {
            Self::Wide(v) => v.push(r, left),
            Self::Compact(v) => v.push(Self::encode(r)?, left),
        }
    }
}

#[derive(Clone, Copy)]
struct DayRow {
    head: u32,
    tail: u32,
    count: u32,
}

impl DayRow {
    const EMPTY: Self = Self { head: NO_LINK, tail: NO_LINK, count: 0 };

    fn append(
        &mut self,
        links: &mut DayLinks,
        face: u32,
        x: u32,
        left: &mut DayBudget,
    ) -> Result<(), Fault> {
        // supported() caps the exclusive end at 2048 coarse cells.
        let tail = if self.tail != NO_LINK {
            let mut prev = links.get(self.tail)?;
            if prev.face == face && u32::from(prev.x1) == x {
                prev.x1 = (x + 1) as u16;
                return links.replace(self.tail, prev);
            }
            Some(prev)
        } else {
            None
        };
        let id = links.push(DayLink {
            face, next: NO_LINK, x0: x as u16, x1: (x + 1) as u16,
        }, left)?;
        if let Some(mut prev) = tail {
            prev.next = id;
            links.replace(self.tail, prev)?;
        } else {
            self.head = id;
        }
        self.tail = id;
        self.count += 1;
        Ok(())
    }
}

#[derive(Clone, Copy)]
struct DayTile {
    hi: f32,
    // A ceiling replicated across a page is never a lower witness.
    uniform_hi: f32,
    // During build: fine visits (at most MAX_VISITS). After sealing:
    // negative values encode the length of a proved-empty horizontal run.
    // Neither count is part of the GPU layout.
    visits_or_skip: i32,
}

impl DayTile {
    const EMPTY: Self = Self {
        hi: light07::EMPTY[0], uniform_hi: light07::EMPTY[0], visits_or_skip: 0,
    };

    fn entry(self) -> Result<Coarse, Fault> {
        if self.hi == light07::EMPTY[0] && self.visits_or_skip <= 0
            && self.uniform_hi == light07::EMPTY[0]
        {
            return Ok(Coarse {
                hi: self.hi, lo: light07::EMPTY[1], page: 0, seal: State::Empty as u32,
            });
        }
        if !light07::zok(self.hi) || self.uniform_hi > self.hi
            || (self.uniform_hi != light07::EMPTY[0] && !light07::zok(self.uniform_hi))
            || self.visits_or_skip < 0
            || (self.visits_or_skip == 0 && self.uniform_hi != self.hi)
        {
            return Err(Fault::Check);
        }
        Ok(Coarse {
            hi: self.hi, lo: light07::UNKNOWN[1], page: 0, seal: State::Upper as u32,
        })
    }
}

impl Upper {
    // On a flat face the vertex ceiling is also the local ceiling. Require
    // the entire padded box inside its AABB and every relaxed half-plane.
    // This only suppresses refinement; it must never certify a dark hit.
    fn constant_top(&self, a: [f64; 2], b: [f64; 2]) -> bool {
        if self.low != self.high || (0..2).any(|i| a[i] < self.min[i] || b[i] > self.max[i]) {
            return false;
        }
        let Some((edges, _)) = &self.planes else { return false };
        // Reversing the corner choice gives the minimum over the box.
        edges.iter().all(|edge| edge.max_on(b, a) >= 0.0)
    }
}

// A missing segment grants no information. Even an allocated segment has
// no classification until every final AS primitive has been considered.
#[derive(Clone, Copy, PartialEq, Eq)]
enum DayClass {
    Pending,
    Empty,
    Ceiling,
    Boundary,
}

struct DaySegment {
    y: u32,
    x0: u32,
    x1: u32,
    first: u32,
    chain: DayRow,
    class: DayClass,
}

impl DaySegment {
    #[inline]
    fn index(&self, x: u32) -> usize {
        (self.first + (x - self.x0)) as usize
    }
}

// A read-only index of P2's exact list. It grants no write or publication
// authority. Only S6/P2 can establish that the impact closure is complete.
struct DayPlan {
    offsets: Vec<u32>,
    segments: Vec<DaySegment>,
    local: bool,
}

impl DayPlan {
    // No AS access or allocation. An explicit empty local restamp is
    // handled by P2/S3/S6, never by issuing an empty projection here.
    fn shape(
        view: &View,
        strips: &[Rect],
        local: bool,
        live: &impl Fn() -> bool,
    ) -> Result<(usize, usize), Fault> {
        if strips.is_empty() {
            return Err(Fault::Size);
        }
        if !local {
            let [w, h] = view.grid;
            let whole = Rect { x0: 0, y0: 0, x1: w, y1: h };
            if strips.len() != 1 || strips[0] != whole {
                return Err(Fault::Grid);
            }
        }
        let width = view.grid[0] / PAGE_SIDE;
        let height = view.grid[1] / PAGE_SIDE;
        let mut cells = 0usize;
        let mut count = 0usize;
        for (i, &rect) in strips.iter().enumerate() {
            if i % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            if !valid_rect(view, rect) {
                return Err(Fault::Grid);
            }
            if local {
                if rect.y1 - rect.y0 != PAGE_SIDE {
                    return Err(Fault::Grid);
                }
                if i != 0 {
                    let prev = strips[i - 1];
                    // S6 emits maximal runs. Even two touching pieces on
                    // one row would disagree with the S3 exact cursor.
                    if rect.y0 < prev.y0 || (rect.y0 == prev.y0 && rect.x0 <= prev.x1) {
                        return Err(Fault::Grid);
                    }
                }
            }
            let p = rect.pages();
            // Both axes <= 2048. Check the sum before allocating even
            // when the supplied list contains duplicate rectangles.
            cells += p.w() * p.h();
            if cells > (width * height) as usize {
                return Err(Fault::Grid);
            }
            count += p.h();
        }
        Ok((cells, count))
    }

    fn new(
        view: &View,
        strips: &[Rect],
        local: bool,
        (cells, count): (usize, usize),
        left: &mut DayBudget,
        live: &impl Fn() -> bool,
    ) -> Result<Self, Fault> {
        let height = view.grid[1] / PAGE_SIDE;
        let mut offsets = day_storage(height as usize + 1, left)?;
        let mut segments = day_storage(count, left)?;
        for &rect in strips {
            let p = rect.pages();
            for y in p.y0..p.y1 {
                segments.push(DaySegment {
                    y, x0: p.x0, x1: p.x1, first: 0,
                    chain: DayRow::EMPTY, class: DayClass::Pending,
                });
            }
        }
        // Never repair a bad grant by sorting or coalescing its entries.
        let mut cursor = 0usize;
        let mut first = 0u32;
        for y in 0..height {
            if !live() {
                return Err(Fault::Snapshot);
            }
            offsets.push(cursor as u32);
            let mut end = 0;
            while cursor < segments.len() && segments[cursor].y == y {
                let s = &mut segments[cursor];
                if s.x0 < end {
                    return Err(Fault::Grid);
                }
                s.first = first;
                first += s.x1 - s.x0;
                end = s.x1;
                cursor += 1;
            }
        }
        if cursor != count || first as usize != cells {
            return Err(Fault::Check);
        }
        offsets.push(cursor as u32);
        Ok(Self { offsets, segments, local })
    }

    // Only the full-grid builder can supply a subrectangle of a segment.
    fn segment(&self, y: u32, p: Rect) -> Result<&DaySegment, Fault> {
        let start = self.offsets[y as usize] as usize;
        let end = self.offsets[y as usize + 1] as usize;
        let row = &self.segments[start..end];
        let i = row.partition_point(|s| s.x1 <= p.x0);
        let s = row.get(i).ok_or(Fault::Grid)?;
        if s.y != y || p.x0 < s.x0 || p.x1 > s.x1 || s.class == DayClass::Pending
            || (self.local && (p.h() != 1 || p.x0 != s.x0 || p.x1 != s.x1))
        {
            return Err(Fault::Grid);
        }
        Ok(s)
    }
}

// The owner of this arena is a single completed projection, never a
// direction-wide or frame-wide cache. A face number is the unique slot
// assigned to one occurrence in that final AS stream (even for duplicates).
// Only immutable, *unclipped* geometry is shared. No depth, empty bit, row
// mask, caller choice or segment-local bound crosses a segment boundary.
struct DayGeometry {
    face: u32,
    outer: Rect,
    upper: Upper,
}

impl DayGeometry {
    fn from_raw(
        face: u32,
        triangles: &DayCache<[Point; 3]>,
        view: &View,
        whole: Rect,
    ) -> Result<Self, Fault> {
        let projected = ProjectedFace::new(*triangles.get(face)?).ok_or(Fault::NonFinite)?;
        let outer = projected.span(view, whole).ok_or(Fault::Check)?;
        Ok(Self { face, outer, upper: Upper::from_face(&projected) })
    }

    fn clipped(&self, r: Rect) -> Result<Rect, Fault> {
        // Intersect the original padded integer span. This is exactly the
        // max/min clipping of ProjectedFace::span on a nonnegative grid.
        let span = Rect {
            x0: self.outer.x0.max(r.x0), x1: self.outer.x1.min(r.x1),
            y0: self.outer.y0.max(r.y0), y1: self.outer.y1.min(r.y1),
        };
        if span.x0 >= span.x1 || span.y0 >= span.y1 {
            return Err(Fault::Check);
        }
        Ok(span)
    }
}

struct DayRun {
    face: u32,
    geometry: u32,
    x0: u16,
    x1: u16,
}

enum DayOrder {
    Chain(DayLinks),
    Narrow { runs: Vec<DayRun>, shared: DayCache<DayGeometry> },
}

impl DayOrder {
    fn resident_bytes(&self) -> Result<usize, Fault> {
        match self {
            Self::Chain(DayLinks::Wide(v)) => Ok(v.bytes),
            Self::Chain(DayLinks::Compact(v)) => Ok(v.bytes),
            Self::Narrow { runs, shared } => runs.capacity()
                .checked_mul(std::mem::size_of::<DayRun>())
                .and_then(|n| n.checked_add(shared.bytes))
                .ok_or(Fault::Size),
        }
    }

    // Reserve all indices before changing a segment. A refusal keeps
    // every R9 chain intact. Geometry blocks can then grow on demand,
    // with the retained three-point path available for every run.
    fn pack(
        view: &View,
        whole: Rect,
        plan: &mut DayPlan,
        tiles: &[DayTile],
        triangles: &DayCache<[Point; 3]>,
        links: DayLinks,
        budget: usize,
        left: &mut DayBudget,
        live: &impl Fn() -> bool,
    ) -> Result<Self, Fault> {
        use std::mem::size_of;
        let link_count = links.len();
        let mut runs = match day_storage::<DayRun>(link_count, left) {
            Ok(v) => v,
            Err(Fault::Budget) => return Ok(Self::Chain(links)),
            Err(f) => return Err(f),
        };
        // Direct-mapped hint only. Bound the predecessor array to 8 KiB
        // regardless of final AS length. No row stamps or epoch clearing.
        let entries = triangles.len.min(PREDECESSOR_SLOTS);
        let mut last = match day_storage::<u32>(entries, left) {
            Ok(v) => v,
            Err(Fault::Budget) => return Ok(Self::Chain(links)),
            Err(f) => return Err(f),
        };
        if last.capacity() > PREDECESSOR_SLOTS {
            return Ok(Self::Chain(links));
        }
        let raw = size_of::<[Point; 3]>();
        let delta = size_of::<DayGeometry>().saturating_sub(raw);
        let base = link_count.saturating_mul(size_of::<DayRun>() + raw);
        let mut spare = budget.saturating_sub(base);
        let limit = (link_count / 2)
            .min(left.remaining() / size_of::<DayGeometry>())
            .min(spare / (2 * delta.max(1)));
        let mut shared = DayCache::<DayGeometry>::new(limit, left.remaining());
        let mut admit = shared.limit != 0;
        last.resize(entries, NO_LINK);
        let mut row_y: Option<u32> = None;
        let mut row_first = 0u32;
        let mut previous_row = 0u32..0;
        for s in &mut plan.segments {
            if !live() {
                return Err(Fault::Snapshot);
            }
            if s.class != DayClass::Boundary {
                s.chain = DayRow::EMPTY;
                continue;
            }
            let start = runs.len() as u32;
            // Packed output is append-only in the validated S6 order.
            // Thus all candidates in the preceding coarse row occupy one
            // contiguous interval. A gap makes the interval empty.
            if row_y != Some(s.y) {
                previous_row = if row_y.is_some_and(|y| y + 1 == s.y) {
                    row_first..start
                } else {
                    start..start
                };
                row_y = Some(s.y);
                row_first = start;
            }
            let mut id = s.chain.head;
            let mut previous_face = None;
            for k in 0..s.chain.count {
                if k % 256 == 0 && !live() {
                    return Err(Fault::Snapshot);
                }
                let link = links.get(id)?;
                let x0 = u32::from(link.x0);
                let x1 = u32::from(link.x1);
                if x0 < s.x0 || x0 >= x1 || x1 > s.x1
                    || previous_face.is_some_and(|f| f > link.face)
                    || (link.next != NO_LINK && link.next <= id)
                    || (id == s.chain.tail) != (k + 1 == s.chain.count)
                {
                    return Err(Fault::Check);
                }
                previous_face = Some(link.face);
                id = link.next;
                // A later flat ceiling may already dominate this whole run.
                if !tiles[s.index(x0)..s.index(x1)].iter().any(|t| t.hi > t.uniform_hi) {
                    continue;
                }
                let face = link.face as usize;
                if face >= triangles.len {
                    return Err(Fault::Check);
                }
                let slot = face % PREDECESSOR_SLOTS;
                let prev = last[slot];
                let mut geometry = NO_LINK;
                // A slot collision loses only a reuse opportunity. Check
                // the full original occurrence before touching geometry.
                if previous_row.contains(&prev) && spare >= delta {
                    let prior = runs.get_mut(prev as usize).ok_or(Fault::Check)?;
                    if prior.face == link.face && prior.x0 <= link.x1 && link.x0 <= prior.x1 {
                        if prior.geometry != NO_LINK {
                            geometry = prior.geometry;
                            spare -= delta;
                        } else if admit && spare >= 2 * delta {
                            let g = DayGeometry::from_raw(link.face, triangles, view, whole)?;
                            match shared.push(g, left) {
                                Ok(slot) => {
                                    geometry = slot;
                                    prior.geometry = slot;
                                    spare -= 2 * delta;
                                    admit = shared.len < shared.limit;
                                }
                                Err(Fault::Budget) => admit = false,
                                Err(f) => return Err(f),
                            }
                        }
                    }
                }
                if runs.len() >= link_count {
                    return Err(Fault::Check);
                }
                last[slot] = runs.len() as u32;
                runs.push(DayRun { face: link.face, geometry, x0: link.x0, x1: link.x1 });
            }
            let end = runs.len() as u32;
            if id != NO_LINK || end <= start {
                return Err(Fault::Check);
            }
            s.chain = DayRow { head: start, tail: end - 1, count: end - start };
        }
        Ok(Self::Narrow { runs, shared })
    }

    #[inline]
    fn read(&self, id: u32, tail: u32) -> Result<(DayLink, u32), Fault> {
        match self {
            Self::Chain(links) => Ok((links.get(id)?, NO_LINK)),
            Self::Narrow { runs, .. } => {
                let r = runs.get(id as usize).ok_or(Fault::Check)?;
                let next = if id == tail { NO_LINK } else { id + 1 };
                Ok((DayLink { face: r.face, next, x0: r.x0, x1: r.x1 }, r.geometry))
            }
        }
    }

    #[inline]
    fn geometry(&self, slot: u32, face: u32) -> Result<&DayGeometry, Fault> {
        let Self::Narrow { shared, .. } = self else { return Err(Fault::Check) };
        let g = shared.get(slot)?;
        if g.face != face {
            return Err(Fault::Check);
        }
        Ok(g)
    }
}

fn storage_bytes<T>(n: usize) -> Result<usize, Fault> {
    n.checked_mul(std::mem::size_of::<T>()).ok_or(Fault::Size)
}

// A full cache bounds every prefix, including an unfinished last group.
// The inline Vec at the root is not another heap allocation.
fn cache_bound<T>(n: usize) -> Result<usize, Fault> {
    let blocks = n.div_ceil(CACHE_BLOCK);
    let top = storage_bytes::<Vec<Vec<T>>>(blocks.div_ceil(CACHE_GROUP))?;
    let dirs = storage_bytes::<Vec<T>>(blocks)?;
    let data = storage_bytes::<T>(n)?;
    top.checked_add(dirs).and_then(|v| v.checked_add(data)).ok_or(Fault::Size)
}

struct ProjectionLimits {
    links: usize,
    peak: usize,
}

fn projection_limits(
    grid: [u32; 2],
    triangles: usize,
    authorised_cells: Option<u64>,
    scratch_bytes: usize,
) -> Result<ProjectionLimits, Fault> {
    if grid.iter().any(|&n| n == 0 || n % PAGE_SIDE != 0 || n / PAGE_SIDE > COARSE_AXIS_MAX) {
        return Err(Fault::Grid);
    }
    let columns = grid[0] / PAGE_SIDE;
    let rows = (grid[1] / PAGE_SIDE) as usize;
    let whole = (columns as usize).checked_mul(rows).ok_or(Fault::Size)?;
    let (cells, segments) = match authorised_cells {
        None => (whole, rows),
        Some(0) => return Ok(ProjectionLimits { links: 0, peak: 0 }),
        Some(k) => {
            let cells = usize::try_from(k).map_err(|_| Fault::Size)?;
            if cells > whole {
                return Err(Fault::Grid);
            }
            // Maximal runs on one row have at least one gap between them.
            let runs = (columns as usize).div_ceil(2).checked_mul(rows).ok_or(Fault::Size)?;
            (cells, cells.min(runs))
        }
    };
    if triangles == 0 || triangles > u32::MAX as usize {
        return Err(Fault::Size);
    }
    // Keep the original wide-link fetch allowance even for compact bins.
    // A retained run consumes at least one coarse visit. Each projected
    // face is stored once even when referenced by several rows.
    let fetch = std::mem::size_of::<DayLink>() + std::mem::size_of::<[Point; 3]>();
    let links = triangles.checked_mul(cells).ok_or(Fault::Size)?
        .min(MAX_VISITS as usize).min(scratch_bytes / fetch);
    let faces = triangles.min(links);
    let bins = if DayLinks::compact(columns, links) {
        cache_bound::<[u32; 2]>(links)?
    } else {
        cache_bound::<DayLink>(links)?
    };
    let mut peak = storage_bytes::<u32>(rows.checked_add(1).ok_or(Fault::Size)?)?;
    let mut charge = |bytes: usize| -> Result<(), Fault> {
        peak = peak.checked_add(bytes).ok_or(Fault::Size)?;
        Ok(())
    };
    charge(storage_bytes::<DaySegment>(segments)?)?;
    charge(storage_bytes::<DayTile>(cells)?)?;
    charge(cache_bound::<[Point; 3]>(faces)?)?;
    charge(bins)?;
    if DAY_NARROW && authorised_cells.is_some() && segments > 1 && links > 1 {
        // pack still owns the old links while constructing runs. A new
        // geometry needs two distinct occurrences; hints never own faces.
        charge(storage_bytes::<DayRun>(links)?)?;
        charge(storage_bytes::<u32>(faces.min(PREDECESSOR_SLOTS))?)?;
        charge(cache_bound::<DayGeometry>(links / 2)?)?;
    }
    Ok(ProjectionLimits { links, peak: peak.min(scratch_bytes) })
}

/// P2 preflight, without allocation. None means whole, Some(k) counts
/// authorised coarse cells. Some(0) is a caller-side bypass only. A byte
/// bound never certifies geometry, scope, eligibility or a successful build.
pub fn projection_bound(
    grid: [u32; 2],
    triangles: usize,
    authorised_cells: Option<u64>,
    scratch_bytes: usize,
) -> Result<u64, Fault> {
    let limits = projection_limits(grid, triangles, authorised_cells, scratch_bytes)?;
    u64::try_from(limits.peak).map_err(|_| Fault::Size)
}

/// Owned heap capacities for one successful build. Peak already includes
/// resident. Host points, worker planes and DAY_ROW_BYTES are separate.
#[derive(Clone, Copy, Debug)]
pub struct DayMemory {
    pub plan: usize,
    pub tiles: usize,
    pub triangles: usize,
    pub bins: usize,
    pub resident: usize,
    pub peak: usize,
}

/// One attempt, owned by P2 independently of the projection's lifetime.
/// peak already includes retained. budget_refused does not grant a path
/// change: P2 records an actual retry only after releasing the projection.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct ProjectionCharge {
    pub reserved: u64,
    pub peak: u64,
    pub retained: u64,
    pub budget_refused: bool,
}

// Keep the counter outside the fallible arena. The budget is copied out
// even on unwinding; retained is set only after the cache is accepted.
struct ProjectionTrial<'a> {
    budget: DayBudget,
    out: &'a mut ProjectionCharge,
}

impl Drop for ProjectionTrial<'_> {
    fn drop(&mut self) {
        self.out.reserved = u64::try_from(self.budget.limit).unwrap_or(u64::MAX);
        self.out.peak = u64::try_from(self.budget.peak).unwrap_or(u64::MAX);
    }
}

// Only the private reverse scatter can seal an in-place cursor. The
// header stamp checks accounting consistency, never authorizes an upload.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct PackedScatter {
    ticket: Ticket,
    basis: dirty::Projection,
    rows: u32,
    faces: usize,
}

/// Per-job observations of band, start, list and the live scatter cursor.
/// All four elements are four bytes. Observe before first growth, after
/// each resize/reserve, at fill creation and after every release. During
/// replacement the old allocation must still be held at the sample.
#[derive(Clone, Copy, Debug, Default)]
pub struct DayCsrCharge {
    slots: [usize; 4],
    scatter: [usize; 3],
    held: u64,
    peak: u64,
    seen: bool,
    packed: Option<PackedScatter>,
    projection_csr: Option<u64>,
    started_bins: bool,
    refused: bool,
    limit: Option<u64>,
}

impl DayCsrCharge {
    // Capacity-only reports are for the actual live temporary cursor.
    // They cannot open a loan, attest its return or stand in for captures.
    pub fn observe(&mut self, capacities: [usize; 3], fill_capacity: usize) -> Result<(), Fault> {
        if !self.seen || self.packed.is_some() || self.slots[3] != 0
            || self.slots[..3] != capacities || fill_capacity == 0
        {
            self.peak = u64::MAX;
            return Err(Fault::Check);
        }
        self.record(capacities, fill_capacity)
    }

    fn record(&mut self, capacities: [usize; 3], fill_capacity: usize) -> Result<(), Fault> {
        if self.peak == u64::MAX {
            return Err(Fault::Size);
        }
        let [band, start, list] = capacities;
        let next = [band, start, list, fill_capacity];
        if self.seen && next.iter().zip(&self.slots).filter(|&(n, o)| n > o).count() > 1 {
            // Multiple reallocations were skipped. Their order and the
            // intervals in which both allocations existed are unknowable.
            self.peak = u64::MAX;
            return Err(Fault::Check);
        }
        let mut held = 0u64;
        let mut during = 0u64;
        // Sticky refusal even if conversion or addition below fails.
        let prior_peak = std::mem::replace(&mut self.peak, u64::MAX);
        for (&old, &new) in self.slots.iter().zip(&next) {
            let bytes = |n: usize| u64::try_from(n).ok().and_then(|v| v.checked_mul(4)).ok_or(Fault::Size);
            let current = bytes(new)?;
            held = held.checked_add(current).ok_or(Fault::Size)?;
            during = during.checked_add(current).ok_or(Fault::Size)?;
            if old != new {
                during = during.checked_add(bytes(old)?).ok_or(Fault::Size)?;
            }
        }
        if self.seen && next != self.slots {
            self.scatter = [0; 3];
            self.packed = None;
            if next.iter().zip(&self.slots).any(|(n, o)| n > o) {
                self.started_bins = true;
                // No end-of-projection event is implied by a later growth.
                // Without a disjoint retry on a new ticket, charge overlap.
                if let Some(bytes) = &mut self.projection_csr {
                    *bytes = (*bytes).max(during);
                }
            }
        }
        self.slots = next;
        self.held = held;
        self.peak = prior_peak.max(during);
        self.seen = true;
        // Even on refusal, preserve actual capacity and observe releases.
        // A caller cannot revive an over-limit loan with a larger retry.
        if self.limit.is_some_and(|limit| self.peak > limit) {
            self.refused = true;
            self.scatter = [0; 3];
            return Err(Fault::Budget);
        }
        Ok(())
    }

    /// Take the actual Vec capacities, including an empty but still lent
    /// allocation. Never substitute the requested size or the face count.
    #[allow(clippy::ptr_arg)]
    pub fn capture(
        &mut self, band: &Vec<[u16; 2]>, start: &Vec<u32>, list: &Vec<u32>,
    ) -> Result<(), Fault> {
        let caps = [band.capacity(), start.capacity(), list.capacity()];
        let fill = self.slots[3];
        if self.packed.is_some() || fill != 0 && self.slots[..3] != caps {
            self.peak = u64::MAX;
            return Err(Fault::Check);
        }
        self.record(caps, 0)?;
        // Only after the cursor has gone can we bind its capacity to
        // actual output lengths. Spare capacity is not a face count.
        if fill != 0 && !band.is_empty() && start.len() >= 2
            && start.first() == Some(&0) && start.last().copied().map(|v| v as usize) == Some(list.len())
            && fill >= start.len() - 1
        {
            self.scatter = [band.len(), start.len(), fill];
        } else if self.scatter[..2] != [band.len(), start.len()] {
            self.scatter = [0; 3];
        }
        Ok(())
    }

    /// Call at the phase boundary, immediately before build_recorded.
    /// Releasing the projection at end() does not prove this boundary.
    #[allow(clippy::ptr_arg)]
    pub fn capture_projection(
        &mut self, band: &Vec<[u16; 2]>, start: &Vec<u32>, list: &Vec<u32>,
    ) -> Result<u64, Fault> {
        if self.projection_csr.is_some() || self.slots[3] != 0 {
            self.peak = u64::MAX;
            return Err(Fault::Check);
        }
        self.capture(band, start, list)?;
        self.projection_csr = Some(self.held);
        Ok(self.held)
    }

    /// No sample is distinct from a proven loan of three vacant vectors.
    /// The peak already includes the still-held capacity.
    pub fn finish(self) -> Result<[u64; 2], Fault> {
        if self.peak == u64::MAX {
            return Err(Fault::Size);
        }
        if !self.seen || self.slots[3] != 0 || self.held > self.peak {
            return Err(Fault::Check);
        }
        Ok([self.peak, self.held])
    }

    pub fn peak(&self) -> u64 {
        if self.seen { self.peak } else { u64::MAX }
    }
    pub fn held(&self) -> u64 {
        if self.seen && self.peak != u64::MAX { self.held } else { u64::MAX }
    }

    /// Required element counts, not bytes. Price replacements in P2 order
    /// (band, start, list), keeping each old column through its replacement
    /// and releasing it before the next. The cursor then overlaps all three.
    /// A zero requirement retains that column's current capacity. Repeat
    /// after counting references, and capture every actual allocation.
    pub fn preflight(
        &mut self, required: [usize; 3], fill: usize, limit: u64,
    ) -> Result<(), Fault> {
        if !self.seen || self.slots[3] != 0 || self.packed.is_some()
            || self.projection_csr.is_some() || self.peak == u64::MAX
        {
            self.refused = true;
            return Err(Fault::Check);
        }
        let ceiling = self.limit.unwrap_or(limit).min(limit);
        self.limit = Some(ceiling);
        if self.refused || self.peak > ceiling {
            self.refused = true;
            return Err(Fault::Budget);
        }
        // Fail closed on any arithmetic error, but never enter requested
        // bytes as an observation in the actual high-water column.
        self.refused = true;
        let bytes = |n: usize| u64::try_from(n).ok()
            .and_then(|v| v.checked_mul(4)).ok_or(Fault::Size);
        let mut held = self.held;
        for (&old, new) in self.slots[..3].iter().zip(required) {
            if new <= old {
                continue;
            }
            let coexist = held.checked_add(bytes(new)?).ok_or(Fault::Size)?;
            if coexist > ceiling {
                return Err(Fault::Budget);
            }
            held = coexist.checked_sub(bytes(old)?).ok_or(Fault::Check)?;
        }
        if held.checked_add(bytes(fill)?).ok_or(Fault::Size)? > ceiling {
            return Err(Fault::Budget);
        }
        self.refused = false;
        Ok(())
    }

    /// First half of the parallel P2 route. The band is returned empty
    /// with space for all original face slots. Never reallocate on push.
    #[allow(clippy::ptr_arg)]
    pub fn prepare_band(
        &mut self, band: &mut Vec<[u16; 2]>, start: &Vec<u32>, list: &Vec<u32>,
        count: usize, limit: u64,
    ) -> Result<(), Fault> {
        self.capture(band, start, list)?;
        self.started_bins = true;
        self.scatter = [0; 3];
        if count == 0 || count > u32::MAX as usize {
            return Err(Fault::Size);
        }
        self.preflight([0; 3], 0, limit)?;
        if discard_short(band, count) {
            self.capture(band, start, list)?;
        }
        self.preflight([count, 0, 0], 0, limit)?;
        band.try_reserve_exact(count).map_err(|_| Fault::Budget)?;
        self.capture(band, start, list)?;
        Ok(())
    }

    /// P2 has already projected the complete original stream, in parallel
    /// if desired. Consume its actual intervals, not a second set of bins.
    /// Caller invalidates BinTag before any mutation, reissues on success.
    #[allow(clippy::ptr_arg)]
    pub fn scatter(
        &mut self, band: &Vec<[u16; 2]>, start: &mut Vec<u32>, list: &mut Vec<u32>,
        bands: usize, limit: u64, live: impl Fn() -> bool,
    ) -> Result<(), Fault> {
        if !self.seen || self.packed.is_some()
            || self.slots != [band.capacity(), start.capacity(), list.capacity(), 0]
        {
            // A final sample cannot recover a missed band growth.
            self.peak = u64::MAX;
            return Err(Fault::Check);
        }
        self.started_bins = true;
        self.scatter = [0; 3];
        let mut work = CsrWrite {
            bill: self, band, start, list, fill: Vec::new(), complete: false,
        };
        work.run(bands, limit, live)?;
        work.complete = true;
        drop(work);
        self.finish().map(|_| ())
    }
}

/// Only for columns whose old BinTag has already been invalidated. Keep
/// reusable capacity, but release an undersized block before requesting
/// its replacement. The caller records this boundary before preflight.
fn discard_short<T>(column: &mut Vec<T>, required: usize) -> bool {
    column.clear();
    if column.capacity() == 0 || column.capacity() >= required {
        return false;
    }
    drop(std::mem::take(column));
    true
}

/// Borrow only the three original columns. The short-lived cursor is
/// owned here so every error, cancellation and unwind ends its lifetime
/// before the external Job sees the remaining loan.
struct CsrWrite<'a> {
    bill: &'a mut DayCsrCharge,
    band: &'a Vec<[u16; 2]>,
    start: &'a mut Vec<u32>,
    list: &'a mut Vec<u32>,
    fill: Vec<u32>,
    complete: bool,
}

impl Drop for CsrWrite<'_> {
    fn drop(&mut self) {
        if !self.complete {
            self.start.clear();
            self.list.clear();
        }
        drop(std::mem::take(&mut self.fill));
        // observe poisons the bill on arithmetic failure. Never replace
        // it with a successful zero receipt during error handling.
        let _ = self.bill.capture(self.band, self.start, self.list);
        if !self.complete {
            self.bill.scatter = [0; 3];
        }
    }
}

impl CsrWrite<'_> {
    fn run(&mut self, bands: usize, limit: u64, live: impl Fn() -> bool) -> Result<(), Fault> {
        if !live() {
            return Err(Fault::Snapshot);
        }
        if bands == 0 || bands > COARSE_AXIS_MAX as usize
            || self.band.is_empty() || self.band.len() > u32::MAX as usize
        {
            return Err(Fault::Size);
        }
        self.bill.preflight([0; 3], 0, limit)?;
        if discard_short(self.start, bands + 1) {
            self.bill.capture(self.band, self.start, self.list)?;
        }
        self.list.clear();
        self.bill.preflight([0, bands + 1, 0], bands, limit)?;
        self.start.try_reserve_exact(bands + 1).map_err(|_| Fault::Budget)?;
        self.bill.capture(self.band, self.start, self.list)?;
        self.bill.preflight([0; 3], bands, limit)?;
        self.start.resize(bands + 1, 0);
        let mut refs = 0u32;
        for (face, &[lo, hi]) in self.band.iter().enumerate() {
            if face % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            if [lo, hi] == [1, 0] {
                continue;
            }
            if lo > hi || usize::from(hi) >= bands {
                return Err(Fault::Check);
            }
            refs = refs.checked_add(u32::from(hi - lo) + 1).ok_or(Fault::Budget)?;
            for k in lo..=hi {
                // Every per-band count is bounded by the checked total.
                self.start[usize::from(k) + 1] += 1;
            }
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        for k in 0..bands {
            self.start[k + 1] = self.start[k + 1].checked_add(self.start[k]).ok_or(Fault::Size)?;
        }
        if self.start[bands] != refs {
            return Err(Fault::Check);
        }
        // Count is exact for this immutable band column. Reject before
        // allocating even the list if the later fill would not fit.
        if discard_short(self.list, refs as usize) {
            self.bill.capture(self.band, self.start, self.list)?;
        }
        self.bill.preflight([0, 0, refs as usize], bands, limit)?;
        self.list.try_reserve_exact(refs as usize).map_err(|_| Fault::Budget)?;
        self.bill.capture(self.band, self.start, self.list)?;
        self.bill.preflight([0; 3], bands, limit)?;
        if !live() {
            return Err(Fault::Snapshot);
        }
        self.list.resize(refs as usize, 0);
        self.fill.try_reserve_exact(bands).map_err(|_| Fault::Budget)?;
        self.bill.observe([self.band.capacity(), self.start.capacity(), self.list.capacity()],
            self.fill.capacity())?;
        self.fill.extend_from_slice(&self.start[..bands]);
        for (face, &[lo, hi]) in self.band.iter().enumerate() {
            if face % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            for k in lo..=hi {
                let cursor = &mut self.fill[usize::from(k)];
                if *cursor >= self.start[usize::from(k) + 1] {
                    return Err(Fault::Check);
                }
                self.list[*cursor as usize] = face as u32;
                *cursor += 1;
            }
        }
        if self.fill.as_slice() != &self.start[1..] {
            return Err(Fault::Check);
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        Ok(())
    }
}

/// Only the mutually scheduled CSR and projection payloads. This is not
/// a publication grant, a complete scratch bill or a new reservation.
#[must_use]
#[derive(Clone, Copy, Debug)]
pub struct DayReceipt {
    pub projection_reserved: u64,
    pub projection_peak: u64,
    pub projection_held: u64,
    pub projection_transient: u64,
    pub csr_peak: u64,
    pub csr_held: u64,
    pub peak: u64,
    pub held: u64,
    pub over: bool,
}

// During selection, an unproven phase boundary means overlap. After the
// job the owner can replace it with the actual still-borrowed capacities.
fn day_overlap(csr_peak: u64, concurrent_csr: u64, projected: u64) -> Result<u64, Fault> {
    if concurrent_csr > csr_peak {
        return Err(Fault::Check);
    }
    Ok(csr_peak.max(concurrent_csr.checked_add(projected).ok_or(Fault::Size)?))
}

impl ProjectionCharge {
    /// Read on every exit, including before day_fell_back can be set.
    /// released only affects current ownership, never historical charge.
    pub fn receipt(
        &self, csr: &DayCsrCharge, concurrent_csr: u64, workers: usize, released: bool,
    ) -> Result<DayReceipt, Fault> {
        let [csr_peak, csr_held] = csr.finish()?;
        let masks = u64::try_from(workers).ok()
            .and_then(|n| n.checked_mul(DAY_ROW_BYTES as u64)).ok_or(Fault::Size)?;
        let projected = self.peak.max(self.retained.checked_add(masks).ok_or(Fault::Size)?);
        let retained = if released { 0 } else { self.retained };
        let held = csr_held.checked_add(retained).ok_or(Fault::Size)?;
        // A final zero or a dropped projection cannot prove the bins
        // were absent at peak. Missing phase sample => charge both peaks.
        let required = if *self == Self::default() && workers == 0 {
            0
        } else {
            csr.projection_csr.unwrap_or(csr_peak)
        };
        let overlap = concurrent_csr.max(required).max(if released { 0 } else { csr_held });
        let peak = csr_peak.max(overlap.checked_add(projected).ok_or(Fault::Size)?);
        Ok(DayReceipt {
            projection_reserved: self.reserved, projection_peak: self.peak,
            projection_held: retained, projection_transient: self.peak.saturating_sub(retained),
            csr_peak, csr_held, peak, held,
            over: csr.refused || concurrent_csr < required || self.split(false).is_err()
                || csr.started_bins && csr.packed.is_none() && csr.scatter == [0; 3]
                || workers > 64 || workers != 0 && self.retained == 0
                || concurrent_csr > csr_peak || retained != 0 && concurrent_csr < csr_held,
        })
    }

    /// Post-build only. csr_peak includes the temporary scatter cursors.
    /// concurrent_csr is the largest CSR allocation still held during
    /// projection or its workers. Without a drop receipt use csr_peak.
    /// Do not add this result to another copy of bins or projection.
    pub fn combined_peak(
        &self, csr_peak: u64, concurrent_csr: u64, workers: usize,
    ) -> Result<u64, Fault> {
        self.split(false)?;
        if workers > 64 || (workers != 0 && self.retained == 0) {
            return Err(Fault::Check);
        }
        let masks = (workers as u64).checked_mul(DAY_ROW_BYTES as u64).ok_or(Fault::Size)?;
        // Builder-only allocations die before strip workers begin.
        let projected = self.peak.max(self.retained.checked_add(masks).ok_or(Fault::Size)?);
        day_overlap(csr_peak, concurrent_csr, projected)
    }

    /// (still held before workers, high-water excess over that capacity).
    /// Only pass true after P2 has dropped the cache to retry with bins.
    /// Release never erases peak or retroactively refunds the reservation.
    pub fn split(&self, fell_back: bool) -> Result<(u64, u64), Fault> {
        if self.peak > self.reserved || self.retained > self.peak
            || (self.budget_refused && self.retained != 0)
        {
            return Err(Fault::Check);
        }
        let held = if fell_back { 0 } else { self.retained };
        Ok((held, self.peak - held))
    }
}

/// One private daylight upper envelope, immutable after build. The full
/// AS is mandatory even when the requested output is just one page.
pub struct DayProjection {
    view: View,
    ticket: Ticket,
    tiles: Vec<DayTile>,
    plan: DayPlan,
    triangles: DayCache<[Point; 3]>,
    links: DayOrder,
    memory: DayMemory,
}

/// Consume the private result while the caller still holds the original
/// S6 build guard. No ordinary bin allocation or page write on this edge.
/// P2 must also check its external guard and return its own loans in end.
pub fn finish_day_projection(
    built: Result<(DayProjection, [u64; 2]), Fault>,
    charge: &mut ProjectionCharge, plan: &dirty::Plan, registered: u32,
) -> Result<(DayProjection, [u64; 2]), super::upload::Outcome> {
    use super::upload::{Outcome, Paths, Quad, DIRECTION_BUDGET};
    let result = (|| {
        let path = Paths::from_bits(registered).ok_or(Fault::Check)?;
        let key = plan.key();
        let columns = ((key.inputs.algorithm >> 40) & 0xff) as u32;
        if !path.day_projection || path.fused || path.quad != Quad::Off
            || columns & super::layout::COL_NEAR != 0
            || key.inputs.selection >> 32 != u64::from(FLAG_UPPER)
            || plan.paths().map(|p| p.selected) != Some(registered)
            || !plan.matches_backend(columns, path.direct, path.runs)
        {
            return Err(Fault::Check);
        }
        charge.split(false)?;
        let (cache, cost) = built?;
        let req = plan.upload_with_columns(plan.base_key(), columns).map_err(|_| Fault::Snapshot)?;
        let [w, h] = req.view().grid;
        cache.region(req.view(), plan.layout_ticket(), Rect { x0: 0, y0: 0, x1: w, y1: h })?;
        if charge.budget_refused || cache.projection_bytes()? != charge.peak
            || u64::try_from(cache.memory.resident).ok() != Some(charge.retained)
            || cache.plan.local == plan.all()
            || dirty::Projection::of(req.view()).ok() != Some(key.inputs.projection)
        {
            return Err(Fault::Check);
        }
        if cache.plan.local && !cache.plan.segments.iter().map(|s| Rect {
            x0: s.x0 * PAGE_SIDE, x1: s.x1 * PAGE_SIDE,
            y0: s.y * PAGE_SIDE, y1: (s.y + 1) * PAGE_SIDE,
        }).eq(plan.strips()) {
            return Err(Fault::Snapshot);
        }
        if cost.iter().any(|&v| v > DIRECTION_BUDGET) {
            return Err(Fault::Budget);
        }
        if !req.live() {
            return Err(Fault::Snapshot);
        }
        Ok((cache, cost))
    })();
    // The FnOnce and every failed cache have been dropped at this point.
    let fault = match result {
        Ok(value) => return Ok(value),
        Err(f) => f,
    };
    charge.retained = 0;
    if !plan.ticket().live() {
        let _ = plan.reject_build();
        return Err(Outcome::Cancelled);
    }
    if matches!(fault, Fault::Budget) {
        charge.budget_refused = true;
    }
    // The private projection failed before any alternate route ran.
    // Neither a refusal nor the cap gives us an observed path mask.
    // Only P2's real requested/actual pair may enter S6 fault collection.
    let _ = plan.reject_build();
    Err(Outcome::Rejected(fault))
}

impl DayProjection {
    pub fn scratch_bytes(&self) -> usize {
        self.memory.peak
    }

    pub fn memory(&self) -> DayMemory {
        self.memory
    }

    /// P2 PeakSpec.projection_bytes for this build only. Before the
    /// first allocation use projection_bound with the same original quota.
    pub fn projection_bytes(&self) -> Result<u64, Fault> {
        u64::try_from(self.memory.peak).map_err(|_| Fault::Size)
    }

    /// Charge the returned pair once for this direction, before strip work.
    /// No partial object escapes cancellation, bad geometry or allocation
    /// failure. In particular a truncated cache cannot create empty cells.
    pub fn build(
        view: &View,
        tris: &[V],
        ticket: Ticket,
        scratch_bytes: usize,
        live: impl Fn() -> bool,
    ) -> Result<(Self, [u64; 2]), Fault> {
        Self::build_recorded(
            view, tris, ticket, scratch_bytes, None, &mut ProjectionCharge::default(), live,
        )
    }

    /// One projection and one shared set of bins for the entire grant.
    /// The caller owns the closure of invalidated pages, including the
    /// previous caster footprint. Geometry is never reduced to that set.
    pub fn build_for_strips(
        view: &View,
        tris: &[V],
        ticket: Ticket,
        scratch_bytes: usize,
        strips: &[Rect],
        live: impl Fn() -> bool,
    ) -> Result<(Self, [u64; 2]), Fault> {
        Self::build_recorded(
            view, tris, ticket, scratch_bytes, Some(strips), &mut ProjectionCharge::default(), live,
        )
    }

    /// Use None for the entire direction, Some for the exact local grant.
    /// No charge or cache from an earlier job participates in this attempt.
    pub fn build_recorded(
        view: &View,
        tris: &[V],
        ticket: Ticket,
        scratch_bytes: usize,
        strips: Option<&[Rect]>,
        charge: &mut ProjectionCharge,
        live: impl Fn() -> bool,
    ) -> Result<(Self, [u64; 2]), Fault> {
        *charge = ProjectionCharge::default();
        let result = {
            let mut trial = ProjectionTrial { budget: DayBudget::default(), out: &mut *charge };
            Self::build_scoped(view, tris, ticket, scratch_bytes, strips, &mut trial.budget, live)
        };
        // All private storage on an error has now been released. Preserve
        // its actual peak before the caller can enter the ordinary CSR path.
        if charge.peak > charge.reserved {
            return Err(Fault::Check);
        }
        charge.budget_refused = matches!(&result, Err(Fault::Budget));
        let (cache, visits) = result?;
        if cache.projection_bytes()? != charge.peak {
            return Err(Fault::Check);
        }
        // A refused trial has no resident bytes. Keep its high-water mark
        // even when P2 aborts this ticket without ever starting a worker.
        if visits.iter().any(|&n| n > super::upload::DIRECTION_BUDGET) {
            drop(cache);
            charge.budget_refused = true;
            return Err(Fault::Budget);
        }
        charge.retained = u64::try_from(cache.memory.resident).map_err(|_| Fault::Size)?;
        Ok((cache, visits))
    }

    fn build_scoped(
        view: &View,
        tris: &[V],
        ticket: Ticket,
        scratch_bytes: usize,
        strips: Option<&[Rect]>,
        left: &mut DayBudget,
        live: impl Fn() -> bool,
    ) -> Result<(Self, [u64; 2]), Fault> {
        if !ticket.live() || !live() {
            return Err(Fault::Snapshot);
        }
        if !supported(view) || light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        let [w, h] = view.grid;
        let whole = Rect { x0: 0, y0: 0, x1: w, y1: h };
        let local = strips.is_some();
        let strips = strips.unwrap_or(std::slice::from_ref(&whole));
        let shape = DayPlan::shape(view, strips, local, &live)?;
        if tris.is_empty() || tris.len() % 3 != 0 || tris.len() / 3 > u32::MAX as usize {
            return Err(Fault::Size);
        }
        let n = shape.0;
        let count = tris.len() / 3;
        let grant = if local { Some(u64::try_from(n).map_err(|_| Fault::Size)?) } else { None };
        let limits = projection_limits(view.grid, count, grant, scratch_bytes)?;
        left.limit = limits.peak;
        // Bad input remains an error even if the first allocation would
        // already exceed the budget. Do not project or gather in this pass.
        for batch in tris.chunks(3072) {
            if !live() {
                return Err(Fault::Snapshot);
            }
            if !batch.iter().flatten().all(|x| x.is_finite() && x.abs() <= light07::DOMAIN) {
                return Err(Fault::NonFinite);
            }
        }
        let mut plan = DayPlan::new(view, strips, local, shape, left, &live)?;
        let plan_bytes = left.peak;
        let mut tiles = day_storage(n, left)?;
        tiles.resize(n, DayTile::EMPTY);
        let tile_bytes = left.peak.checked_sub(plan_bytes).ok_or(Fault::Check)?;
        let max_links = limits.links;
        // R14 limits the number of links using the wide stride even on
        // compact rows. Keep its original quota for that logical limit:
        // dividing the tighter 8-byte reservation by 12 would lose slots.
        // All allocations still debit only the bounded pool.
        let quota = scratch_bytes.checked_sub(plan_bytes)
            .and_then(|n| n.checked_sub(tile_bytes)).ok_or(Fault::Check)?;
        let mut triangles = DayCache::<[Point; 3]>::new(count.min(max_links), quota);
        let mut links = DayLinks::new(w / PAGE_SIDE, max_links, quota);
        let mut fine = 0u64;
        let rx = light07::PAD / view.dx;
        let ry = light07::PAD / view.dy;
        let mut visits = 0u64;
        for (i, t) in tris.chunks_exact(3).enumerate() {
            if i % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            let face = ProjectedFace::project(view, [t[0], t[1], t[2]])
                .ok_or(Fault::NonFinite)?;
            let Some(span) = face.span(view, whole) else { continue };
            let p = span.pages();
            let mut solver = None;
            let mut stored = None;
            // Jump over unrequested rows, then lower-bound the first
            // possible horizontal intersection in each nonempty row.
            let mut cursor = plan.offsets[p.y0 as usize] as usize;
            let stop = plan.offsets[p.y1 as usize] as usize;
            while cursor < stop {
                if p.h() > 1 && !live() {
                    return Err(Fault::Snapshot);
                }
                let y = plan.segments[cursor].y;
                let end = plan.offsets[y as usize + 1] as usize;
                let row = &mut plan.segments[cursor..end];
                cursor = end;
                let first = row.partition_point(|s| s.x1 <= p.x0);
                let y0 = y * PAGE_SIDE;
                let bottom = f64::from(y0) - ry;
                let top = f64::from(y0 + PAGE_SIDE) + ry;
                let ny = span.y1.min(y0 + PAGE_SIDE) - span.y0.max(y0);
                for s in &mut row[first..] {
                    if s.x0 >= p.x1 {
                        break;
                    }
                    let left_x = s.x0.max(p.x0);
                    let right_x = s.x1.min(p.x1);
                    // Include every rejected coarse intersection, but
                    // never charge or materialize a hole between grants.
                    visits += u64::from(right_x - left_x);
                    if visits + fine > MAX_VISITS {
                        return Err(Fault::Budget);
                    }
                    let upper = solver.get_or_insert_with(|| Upper::from_face(&face));
                    for x in left_x..right_x {
                        let x0 = x * PAGE_SIDE;
                        let a = [f64::from(x0) - rx, bottom];
                        let b = [f64::from(x0 + PAGE_SIDE) + rx, top];
                        let Some(z) = upper.upper(a, b) else { continue };
                        if !light07::zok(z) {
                            return Err(Fault::NonFinite);
                        }
                        let tile = &mut tiles[s.index(x)];
                        if z <= tile.uniform_hi {
                            continue;
                        }
                        tile.hi = tile.hi.max(z);
                        if upper.constant_top(a, b) {
                            tile.uniform_hi = z;
                            continue;
                        }
                        let nx = span.x1.min(x0 + PAGE_SIDE) - span.x0.max(x0);
                        fine += u64::from(nx * ny);
                        if fine + visits > MAX_VISITS {
                            return Err(Fault::Budget);
                        }
                        tile.visits_or_skip += (nx * ny) as i32;
                        // One copy across all fragments, in original AS order.
                        let id = match stored {
                            Some(id) => id,
                            None => {
                                let id = triangles.push(face.tri, left)?;
                                stored = Some(id);
                                id
                            }
                        };
                        s.chain.append(&mut links, id, x, left)?;
                    }
                }
            }
        }
        // Publish no empty interval until the last caster has contributed.
        let mut needs_faces = false;
        for s in &mut plan.segments {
            if !live() {
                return Err(Fault::Snapshot);
            }
            let mut class = DayClass::Empty;
            let mut run = 0i32;
            for tile in tiles[s.index(s.x0)..s.index(s.x1)].iter_mut().rev() {
                if tile.entry()?.state() == State::Empty {
                    run += 1;
                    tile.visits_or_skip = -run;
                } else {
                    run = 0;
                    if tile.hi > tile.uniform_hi {
                        class = DayClass::Boundary;
                    } else if class == DayClass::Empty {
                        class = DayClass::Ceiling;
                    }
                }
            }
            if (class == DayClass::Boundary && s.chain.count == 0)
                || (class == DayClass::Empty && s.chain.count != 0)
            {
                return Err(Fault::Check);
            }
            if class == DayClass::Boundary {
                needs_faces = true;
            } else {
                s.chain = DayRow::EMPTY;
            }
            s.class = class;
        }
        // Nothing from the transient AS traversal is visible to a worker
        // before the final face and every requested boundary have sealed.
        let links = if !needs_faces {
            // A late uniform ceiling may have superseded every boundary.
            // Release both arenas before the workers borrow their planes.
            // Do not refund peak or reinterpret a ceiling as an empty cell.
            drop(links);
            triangles = DayCache::new(0, 0);
            DayOrder::Chain(DayLinks::new(w / PAGE_SIDE, 0, 0))
        } else if local && DAY_NARROW && plan.segments.len() > 1 && links.len() > 1 {
            DayOrder::pack(
                view, whole, &mut plan, &tiles, &triangles, links, scratch_bytes, left, &live,
            )?
        } else {
            DayOrder::Chain(links)
        };
        if !live() {
            return Err(Fault::Snapshot);
        }
        let bins = links.resident_bytes()?;
        let peak = left.peak;
        let resident = plan_bytes.checked_add(tile_bytes)
            .and_then(|n| n.checked_add(triangles.bytes))
            .and_then(|n| n.checked_add(bins)).ok_or(Fault::Size)?;
        if resident > peak {
            return Err(Fault::Check);
        }
        let memory = DayMemory {
            plan: plan_bytes, tiles: tile_bytes, triangles: triangles.bytes, bins, resident, peak,
        };
        let cache = Self { view: *view, ticket, tiles, plan, triangles, links, memory };
        Ok((cache, [visits, 0]))
    }

    fn region(&self, v: &View, ticket: Ticket, r: Rect) -> Result<Rect, Fault> {
        let a = &self.view;
        if ticket != self.ticket || !supported(v) || v.grid != a.grid
            || v.s.map(f32::to_bits) != a.s.map(f32::to_bits)
            || v.uf.map(f32::to_bits) != a.uf.map(f32::to_bits)
            || v.vf.map(f32::to_bits) != a.vf.map(f32::to_bits)
            || [v.dx, v.dy, v.u0, v.v0].map(f64::to_bits)
                != [a.dx, a.dy, a.u0, a.v0].map(f64::to_bits)
        {
            return Err(Fault::Snapshot);
        }
        if !valid_rect(a, r) {
            return Err(Fault::Grid);
        }
        Ok(r.pages())
    }

    /// Optional read of phase one, without any traversal of face lists.
    pub fn coarse_strip(
        &self,
        view: &View,
        ticket: Ticket,
        rect: Rect,
        out: &mut [Coarse],
        live: impl Fn() -> bool,
    ) -> Result<(), Fault> {
        let result = (|| {
            let p = self.region(view, ticket, rect)?;
            if out.len() != p.w() * p.h() {
                return Err(Fault::Size);
            }
            for (y, row) in (p.y0..p.y1).zip(out.chunks_exact_mut(p.w())) {
                if !live() {
                    return Err(Fault::Snapshot);
                }
                let at = self.plan.segment(y, p)?.index(p.x0);
                for (dst, tile) in row.iter_mut().zip(&self.tiles[at..at + p.w()]) {
                    *dst = tile.entry()?;
                }
            }
            if !live() {
                return Err(Fault::Snapshot);
            }
            Ok(())
        })();
        if result.is_err() {
            out.fill(Coarse::UNKNOWN);
        }
        result
    }

    /// P2 Job::run uses this entry with every unresolved page enabled.
    pub fn raster_strip(
        &self,
        view: &View,
        ticket: Ticket,
        rect: Rect,
        hi: &mut [f32],
        lo: &mut [f32],
        refine: impl FnMut(u32, Coarse) -> bool,
        live: impl Fn() -> bool,
    ) -> Result<[u64; 2], Fault> {
        let result = self.write_strip(view, ticket, rect, hi, lo, refine, live);
        if result.is_err() {
            hi.fill(light07::UNKNOWN[0]);
            lo.fill(light07::UNKNOWN[1]);
        }
        result
    }

    /// Compatibility entry. An allMin request requires the full bin path.
    pub fn raster_job(
        &self,
        view: &View,
        ticket: Ticket,
        rect: Rect,
        hi: &mut [f32],
        lo: &mut [f32],
        all_min: Option<&mut [f32]>,
        live: impl Fn() -> bool,
    ) -> Result<[u64; 2], Fault> {
        // Reject before borrowing any worker plane for the upper-only path.
        if let Some(m) = all_min {
            hi.fill(light07::UNKNOWN[0]);
            lo.fill(light07::UNKNOWN[1]);
            m.fill(f32::NEG_INFINITY);
            return Err(Fault::Check);
        }
        self.raster_strip(view, ticket, rect, hi, lo, |_, _| true, live)
    }

    fn write_strip(
        &self,
        view: &View,
        ticket: Ticket,
        rect: Rect,
        hi: &mut [f32],
        lo: &mut [f32],
        mut refine: impl FnMut(u32, Coarse) -> bool,
        live: impl Fn() -> bool,
    ) -> Result<[u64; 2], Fault> {
        let p = self.region(view, ticket, rect)?;
        if hi.len() != rect.w() * rect.h() || lo.len() != hi.len() {
            return Err(Fault::Size);
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        hi.fill(light07::EMPTY[0]);
        lo.fill(light07::EMPTY[1]);
        let visits = {
            let stride = view.grid[0] / PAGE_SIDE;
            let mut visits = 0u64;
            for y in p.y0..p.y1 {
                if !live() {
                    return Err(Fault::Snapshot);
                }
                let segment = self.plan.segment(y, p)?;
                if segment.class == DayClass::Empty {
                    continue;
                }
                let y0 = y * PAGE_SIDE;
                let mut expected = 0u64;
                // One worker-local row, never a grid bitmap. In particular
                // a one-page dirty strip does not clear 2048 byte flags.
                let mut active = [0u64; ROW_WORDS];
                let mut x = p.x0;
                while x < p.x1 {
                    let ci = y * stride + x;
                    let tile = self.tiles[segment.index(x)];
                    if tile.visits_or_skip < 0 {
                        x += tile.visits_or_skip.unsigned_abs().min(p.x1 - x);
                        continue;
                    }
                    let e = tile.entry()?;
                    let detail = tile.hi > tile.uniform_hi && refine(ci, e);
                    if detail {
                        active[(x / 64) as usize] |= 1u64 << (x % 64);
                        expected += tile.visits_or_skip as u64;
                    }
                    // Declining refinement can only replicate a finite
                    // ceiling. It never deletes an occupied coarse cell.
                    let init = if detail { tile.uniform_hi } else { e.hi };
                    if init != light07::EMPTY[0] {
                        let x0 = x * PAGE_SIDE;
                        for j in y0..y0 + PAGE_SIDE {
                            let at = (j - rect.y0) as usize * rect.w() + (x0 - rect.x0) as usize;
                            hi[at..at + PAGE_SIDE as usize].fill(init);
                        }
                    }
                    x += 1;
                }
                if expected != 0 {
                    let before = visits;
                    self.refine_row(segment, rect, &active, hi, &mut visits, &live)?;
                    if visits - before != expected {
                        return Err(Fault::Check);
                    }
                }
            }
            visits
        };
        if !live() {
            return Err(Fault::Snapshot);
        }
        Ok([visits, 0])
    }

    fn refine_row(
        &self,
        segment: &DaySegment,
        rect: Rect,
        active: &[u64],
        hi: &mut [f32],
        visits: &mut u64,
        live: &impl Fn() -> bool,
    ) -> Result<(), Fault> {
        let view = &self.view;
        let rx = light07::PAD / view.dx;
        let ry = light07::PAD / view.dy;
        let p = rect.pages();
        if segment.class != DayClass::Boundary {
            return Err(Fault::Check);
        }
        let row = segment.chain;
        let y0 = segment.y * PAGE_SIDE;
        let enabled = |x: u32| active[(x / 64) as usize] & (1u64 << (x % 64)) != 0;
        let mut id = row.head;
        let mut walked = 0u32;
        while id != NO_LINK {
            if walked % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            let (link, shared) = self.links.read(id, row.tail)?;
            if (link.next != NO_LINK && link.next <= id)
                || (link.next == NO_LINK) != (id == row.tail)
                || walked >= row.count || link.x0 >= link.x1
                || u32::from(link.x0) < segment.x0 || u32::from(link.x1) > segment.x1
            {
                return Err(Fault::Check);
            }
            id = link.next;
            walked += 1;
            let mut x = p.x0.max(u32::from(link.x0));
            let end = p.x1.min(u32::from(link.x1));
            while x < end && !enabled(x) {
                x += 1;
            }
            if x >= end {
                continue;
            }
            let raw;
            let geometry = if shared == NO_LINK {
                let whole = Rect { x0: 0, y0: 0, x1: view.grid[0], y1: view.grid[1] };
                raw = DayGeometry::from_raw(link.face, &self.triangles, view, whole)?;
                &raw
            } else {
                self.links.geometry(shared, link.face)?
            };
            let upper = &geometry.upper;
            while x < end {
                let first = x;
                while x < end && enabled(x) {
                    x += 1;
                }
                let run = Rect {
                    x0: first * PAGE_SIDE, y0, x1: x * PAGE_SIDE, y1: y0 + PAGE_SIDE,
                };
                let span = geometry.clipped(run)?;
                *visits += span.w() as u64 * span.h() as u64;
                if *visits > MAX_VISITS {
                    return Err(Fault::Budget);
                }
                for j in span.y0..span.y1 {
                    let base = (j - rect.y0) as usize * rect.w() + (span.x0 - rect.x0) as usize;
                    let bottom = f64::from(j) - ry;
                    let top = f64::from(j + 1) + ry;
                    for (i, dst) in (span.x0..span.x1).zip(&mut hi[base..base + span.w()]) {
                        let a = [f64::from(i) - rx, bottom];
                        let b = [f64::from(i + 1) + rx, top];
                        if let Some(z) = upper.upper(a, b) {
                            if !light07::zok(z) {
                                return Err(Fault::NonFinite);
                            }
                            *dst = (*dst).max(z);
                        }
                    }
                }
                while x < end && !enabled(x) {
                    x += 1;
                }
            }
        }
        if walked != row.count {
            return Err(Fault::Check);
        }
        Ok(())
    }
}

/// Opt in once per S6 grant, after C02 admission. All workers share the
/// immutable, complete city point stream. There is no constructor from
/// external bins, visible objects, a changed-object list or a previous DIR.
pub struct DayBins<'a> {
    ticket: Ticket,
    grid: BinGrid,
    tris: &'a [V],
    words: Vec<[u16; 2]>,
    offsets: Vec<u32>,
    ids: Vec<u32>,
}

impl<'a> DayBins<'a> {
    /// scratch_bytes covers the three arrays, excluding the borrowed AS,
    /// private worker outputs and destination DIR. live checks this grant,
    /// not merely that the same scene still exists.
    pub fn build(
        view: &View,
        tris: &'a [V],
        strip_rows: u32,
        ticket: Ticket,
        scratch_bytes: usize,
        live: impl Fn() -> bool,
    ) -> Option<Self> {
        let mut bill = DayCsrCharge::default();
        Self::build_charged(view, tris, strip_rows, ticket, scratch_bytes, &mut bill, live)
    }

    /// The packed path scatters in place, without a separate cursor.
    /// Private columns die on any failed build. The job keeps the peak
    /// even if the last allocation was larger than try_reserve requested.
    pub fn build_charged(
        view: &View, tris: &'a [V], strip_rows: u32, ticket: Ticket,
        scratch_bytes: usize, bill: &mut DayCsrCharge, live: impl Fn() -> bool,
    ) -> Option<Self> {
        if bill.held != 0 || bill.peak == u64::MAX || bill.refused
            || bill.packed.is_some() || bill.projection_csr.is_some()
        {
            return None;
        }
        struct PackedTrial<'b> {
            budget: DayBudget,
            bill: &'b mut DayCsrCharge,
            issued: bool,
        }
        impl Drop for PackedTrial<'_> {
            fn drop(&mut self) {
                self.bill.peak = self.bill.peak.max(u64::try_from(self.budget.peak).unwrap_or(u64::MAX));
                self.bill.refused |= self.budget.peak > self.budget.limit;
                if !self.issued {
                    // All private allocations were declared after this guard.
                    self.bill.packed = None;
                    if self.bill.seen || self.budget.peak != 0 {
                        let _ = self.bill.record([0; 3], 0);
                    }
                }
            }
        }
        // No private vectors exist yet. This is a build attempt, not a
        // clean restamp, even if the very first reserve fails.
        bill.started_bins = true;
        bill.scatter = [0; 3];
        let mut trial = PackedTrial {
            budget: DayBudget { limit: scratch_bytes, peak: 0 }, bill, issued: false,
        };
        if !ticket.live() || !live() || light07::day_of(view.s) != Some(true)
            || tris.is_empty() || tris.len() % 3 != 0
        {
            return None;
        }
        let grid = BinGrid::new(view, strip_rows)?;
        let basis = dirty::Projection::of(view).ok()?;
        let bands = view.grid[1].div_ceil(strip_rows) as usize;
        let count = tris.len() / 3;
        // Use the same fallible capacity accounting as DayProjection.
        // Nothing escapes until the last scatter cursor is sealed.
        if count > u32::MAX as usize {
            return None;
        }
        let mut offsets = day_storage::<u32>(bands + 1, &mut trial.budget).ok()?;
        trial.bill.record([0, offsets.capacity(), 0], 0).ok()?;
        let mut words = day_storage::<[u16; 2]>(count, &mut trial.budget).ok()?;
        trial.bill.record([words.capacity(), offsets.capacity(), 0], 0).ok()?;
        offsets.resize(bands + 1, 0u32);
        let limit = trial.budget.remaining() / std::mem::size_of::<u32>();
        let mut refs = 0usize;
        for (i, t) in tris.chunks_exact(3).enumerate() {
            if i % 256 == 0 && !live() {
                return None;
            }
            let word = grid.packed([t[0], t[1], t[2]])?;
            words.push(word);
            let [first, last] = grid.packed_bands(word)?;
            if first > last {
                continue; // Only the explicit, successfully projected MISS.
            }
            refs = refs.checked_add(usize::from(last - first) + 1)?;
            if refs > limit || refs > u32::MAX as usize {
                return None;
            }
            for n in &mut offsets[usize::from(first)..=usize::from(last)] {
                *n = n.checked_add(1)?;
            }
        }
        if !live() {
            return None;
        }
        // Inclusive prefix sums are per-band end cursors. Scatter in reverse
        // AS order; the very same cursors become the final CSR starts. The
        // extra zero count leaves offsets[bands] at the total throughout.
        let mut end = 0u32;
        for n in &mut offsets {
            end = end.checked_add(*n)?;
            *n = end;
        }
        if end as usize != refs {
            return None;
        }
        let mut ids = day_storage::<u32>(refs, &mut trial.budget).ok()?;
        trial.bill.capture(&words, &offsets, &ids).ok()?;
        ids.resize(refs, u32::MAX);
        let mut remaining = refs;
        for (i, &word) in words.iter().enumerate().rev() {
            if i % 256 == 0 && !live() {
                return None;
            }
            let [first, last] = grid.packed_bands(word)?;
            for band in first..=last {
                let cursor = &mut offsets[usize::from(band)];
                *cursor = cursor.checked_sub(1)?;
                let id = ids.get_mut(*cursor as usize)?;
                if *id != u32::MAX {
                    return None;
                }
                *id = i as u32;
                remaining = remaining.checked_sub(1)?;
            }
        }
        if remaining != 0 || words.len() != count || offsets[0] != 0 || offsets[bands] as usize != refs
            || offsets.windows(2).any(|pair| pair[0] > pair[1]) || !live()
        {
            return None;
        }
        if trial.bill.held != u64::try_from(trial.budget.peak).ok()? {
            return None;
        }
        // The inclusive ends have all become starts in the same allocation.
        // Zero references after projecting every face is also valid.
        trial.bill.packed = Some(PackedScatter { ticket, basis, rows: strip_rows, faces: count });
        trial.issued = true;
        Some(Self { ticket, grid, tris, words, offsets, ids })
    }

    /// End the private packed loan before retrying the ordinary route.
    pub fn release(self, bill: &mut DayCsrCharge) -> Result<(), Fault> {
        if bill.slots != [self.words.capacity(), self.offsets.capacity(), self.ids.capacity(), 0]
            || !bill.packed.is_some_and(|seal| seal.ticket == self.ticket
                && seal.faces == self.words.len() && seal.rows == self.grid.strip_rows
                && dirty::Projection::of(&self.grid.view).ok() == Some(seal.basis))
        {
            bill.peak = u64::MAX;
            return Err(Fault::Check);
        }
        drop(self);
        bill.record([0; 3], 0)
    }

    /// Worker path. A successful empty range proves absence even when this
    /// strip has no faces at all. A malformed or wrong-band range cannot.
    pub fn coarse_strip(
        &self,
        ticket: Ticket,
        rect: Rect,
        out: &mut [Coarse],
        live: impl Fn() -> bool,
    ) -> Option<u64> {
        let grid = &self.grid;
        if ticket != self.ticket || !valid_rect(&grid.view, rect)
            || rect.y0 / grid.strip_rows != (rect.y1 - 1) / grid.strip_rows
        {
            out.fill(Coarse::UNKNOWN);
            return None;
        }
        let band = (rect.y0 / grid.strip_rows) as usize;
        let start = self.offsets[band] as usize;
        let end = self.offsets[band + 1] as usize;
        let Some(ids) = self.ids.get(start..end) else {
            out.fill(Coarse::UNKNOWN);
            return None;
        };
        // The band already excludes every miss on either grid axis.
        // A full-width strip needs no second read of the packed X buckets.
        let full_width = rect.x0 == 0 && rect.x1 == grid.view.grid[0];
        coarse_pages(
            &grid.view, self.tris, rect, out, live,
            ids.iter().map(|&id| id as usize),
            |i| {
                if full_width {
                    return Some(true);
                }
                grid.packed_touches_x(*self.words.get(i)?, rect)
            },
        )
    }

    /// Optional single-writer adapter for P2. Own the entire unpublished
    /// candidate so no error, including a late cancellation, can hand back
    /// a partially filled DIR. Use either this or the parallel strip API.
    pub fn index_day(
        &self,
        ticket: Ticket,
        strip: &mut [Coarse],
        live: impl Fn() -> bool,
    ) -> Result<(DirBuf, Dirty, [u64; 2]), Fault> {
        let result = self.index_private(ticket, strip, live);
        if result.is_err() {
            strip.fill(Coarse::UNKNOWN);
        }
        result
    }

    fn index_private(
        &self,
        ticket: Ticket,
        strip: &mut [Coarse],
        live: impl Fn() -> bool,
    ) -> Result<(DirBuf, Dirty, [u64; 2]), Fault> {
        use super::index::{charge, index_coarse_day};

        let v = &self.grid.view;
        let [w, h] = v.grid;
        let rows = self.grid.strip_rows.min(h);
        let width = (w / PAGE_SIDE) as usize;
        if self.ticket != ticket || !live() {
            return Err(Fault::Snapshot);
        }
        if strip.len() < width * (rows / PAGE_SIDE) as usize {
            return Err(Fault::Size);
        }
        let mut dir = DirBuf::with_columns(v, ticket, 0, FLAG_UPPER, 0)?;
        let pool = PoolBuf::new(0)?;
        let mut dirty = Dirty::default();
        let mut total = [0u64; 2];
        for y0 in (0..h).step_by(rows as usize) {
            let y1 = (y0 + rows).min(h);
            let rect = Rect { x0: 0, x1: w, y0, y1 };
            let out = &mut strip[..width * rect.pages().h()];
            let visits = self.coarse_strip(ticket, rect, out, &live)
                .ok_or_else(|| if live() { Fault::Check } else { Fault::Snapshot })?;
            charge(&mut total, [visits, 0])?;
            if !live() {
                return Err(Fault::Snapshot);
            }
            index_coarse_day(ticket, rect, out, &mut dir, &pool, &mut dirty)?;
        }
        DirBuf::validate(&dir.words, pool.words.len(), v.s, ticket)?;
        if !live() {
            return Err(Fault::Snapshot);
        }
        Ok((dir, dirty, total))
    }
}

/// Read-only face stream for either full-direction reducer. Borrow the
/// producer's actual post-fit vertices, never a visible list or a digest.
/// The accessors alone are not completeness evidence. A successful visit
/// is required before even one empty or covered cell can be consumed.
pub struct FrozenFaces<'a> {
    plan: &'a dirty::Plan,
    req: &'a dirty::Upload,
    actual: dirty::AsStamp,
    points: &'a [V],
}

impl<'a> FrozenFaces<'a> {
    pub fn new(
        plan: &'a dirty::Plan, req: &'a dirty::Upload, actual: dirty::AsStamp,
        points: &'a [V], rows: u32,
    ) -> Result<Self, Fault> {
        if !plan.all() || !req.live() || !plan.ticket().same(req.ticket())
            || req.key() != plan.key() || req.coarse().is_some()
            || !actual.matches(plan.key()) || actual.vertex_count().ok() != Some(points.len())
            || req.bin_key(points.len(), rows).is_none()
            || dirty::Projection::of(req.view()).ok() != Some(plan.key().inputs.projection)
        {
            return Err(Fault::Snapshot);
        }
        plan.with_as_points(actual, points, |_| ()).map_err(|_| Fault::Snapshot)?;
        Ok(Self { plan, req, actual, points })
    }

    pub fn points(&self) -> &'a [V] { self.points }
    pub fn view(&self) -> &'a View { self.req.view() }

    pub fn visit(
        &self, faces_per_chunk: usize, mut visit: impl FnMut(usize, &[V]) -> Result<(), Fault>,
    ) -> Result<(), Fault> {
        let mut next = 0usize;
        let mut fault = None;
        let result = self.plan.with_as_chunks(self.actual, self.points, faces_per_chunk, |first, chunk| {
            let n = (self.actual.triangles - next).min(faces_per_chunk);
            if first != next || n == 0 || chunk.len() != n * 3
                || !std::ptr::eq(chunk, &self.points[next * 3..(next + n) * 3])
            {
                return Err(dirty::Error::Mismatch);
            }
            visit(first, chunk).map_err(|f| {
                fault = Some(f);
                dirty::Error::InvalidInput
            })?;
            next += n;
            Ok(())
        });
        result.map_err(|_| fault.unwrap_or(Fault::Snapshot))?;
        if next != self.actual.triangles || !self.req.live() {
            return Err(Fault::Snapshot);
        }
        Ok(())
    }
}

// Isolated low-memory experiment. Nothing in the ordinary fallback
// ladder may select this by downgrading a projection in place.
const DAY_COARSE_ONLY: bool = false;

/// Private ceiling words, one output row and the Writer partition. No AS copy, page pool,
/// CSR, activation, retained DIR or upload charge belongs to this amount.
pub fn coarse_only_bound(grid: [u32; 2]) -> Result<usize, Fault> {
    if grid.iter().any(|&n| n == 0 || n % PAGE_SIDE != 0 || n / PAGE_SIDE > COARSE_AXIS_MAX) {
        return Err(Fault::Grid);
    }
    let [w, h] = grid.map(|n| (n / PAGE_SIDE) as usize);
    let cells = w.checked_mul(h).ok_or(Fault::Size)?;
    let row = storage_bytes::<Coarse>(w)?;
    let schedule = storage_bytes::<Rect>(h)?;
    storage_bytes::<f32>(cells)?.checked_add(row)
        .and_then(|v| v.checked_add(schedule)).ok_or(Fault::Size)
}

/// One global reduction, no per-strip replay. Each nonempty face interval
/// is the padded, outward-rounded AABB from BinGrid, never an inset. Any
/// point in the triangle is a convex combination of the three vertices,
/// so the maximum vertex depth bounds every possible hit in every touched
/// cell, even at a grazing edge or on a triangle of zero projected area.
/// An oversized interval can only turn a shortcut into an original query.
fn reduce_coarse_chunk(
    grid: &BinGrid, points: &[V], hi: &mut [f32], remaining: &mut u64,
    live: &impl Fn() -> bool,
) -> Result<(), Fault> {
    let cw = (grid.view.grid[0] / PAGE_SIDE) as usize;
    for face in points.chunks_exact(3) {
        let tri = project_points(&grid.view, [face[0], face[1], face[2]])
            .ok_or(Fault::NonFinite)?;
        let span = grid.projected(tri).ok_or(Fault::NonFinite)?;
        if span.first == span.end {
            continue;
        }
        let x0 = (u32::from(span.x0) / PAGE_SIDE) as usize;
        let x1 = u32::from(span.x1).div_ceil(PAGE_SIDE) as usize;
        if x0 >= x1 || x1 > cw {
            return Err(Fault::Grid);
        }
        let count = (x1 - x0) as u64 * u64::from(span.end - span.first);
        *remaining = remaining.checked_sub(count).ok_or(Fault::Budget)?;
        let roof = tri[0][2].max(tri[1][2]).max(tri[2][2]);
        let z = light07::conservative_up(roof + light07::PAD);
        if !light07::zok(z) || z.is_subnormal() {
            return Err(Fault::NonFinite);
        }
        for y in span.first..span.end {
            if !live() {
                return Err(Fault::Snapshot);
            }
            let base = usize::from(y) * cw;
            let row = hi.get_mut(base + x0..base + x1).ok_or(Fault::Grid)?;
            for cell in row {
                if z.total_cmp(cell).is_gt() {
                    *cell = z;
                }
            }
        }
    }
    Ok(())
}

/// Private zero-page Whole candidate. Caller separately admits the DIR,
/// keeps the actual read-only AS frozen and owns the S6 guard through
/// publication. This function never issues a ticket or writes a live DIR.
pub fn build_coarse_only(
    plan: &dirty::Plan, actual: dirty::AsStamp, tris: &[V], pool: &PoolBuf,
    scratch_bytes: usize, visit_limit: u64, live: impl Fn() -> bool,
) -> Result<(DirBuf, Dirty, [u64; 2]), Fault> {
    let mut peak = 0;
    build_coarse_only_charged(plan, actual, tris, pool, scratch_bytes, visit_limit, &mut peak, live)
}

/// peak belongs to this trial, not to the projection/CSR receipt.
/// All upper allocations stay live until the last strip is submitted.
#[allow(clippy::too_many_arguments)]
pub fn build_coarse_only_charged(
    plan: &dirty::Plan, actual: dirty::AsStamp, tris: &[V], pool: &PoolBuf,
    scratch_bytes: usize, visit_limit: u64, peak: &mut u64, live: impl Fn() -> bool,
) -> Result<(DirBuf, Dirty, [u64; 2]), Fault> {
    *peak = 0;
    if !DAY_COARSE_ONLY {
        return Err(Fault::Check);
    }
    let key = plan.key();
    if !plan.all() || !plan.matches_backend(0, false, false)
        || plan.paths().map(|p| p.selected) != Some(0)
        || key.inputs.selection != u64::from(FLAG_UPPER) << 32
        || plan.abi() != super::layout::MAGIC || !pool.words.is_empty() || !pool.free.is_empty()
    {
        return Err(Fault::Check);
    }
    let req = plan.upload_with_columns(None, 0).map_err(|_| Fault::Snapshot)?;
    let faces = FrozenFaces::new(plan, &req, actual, tris, PAGE_SIDE)?;
    let view = faces.view();
    let alive = || req.live() && live();
    if !alive() || light07::day_of(view.s) != Some(true) {
        return Err(Fault::Snapshot);
    }
    let grid = BinGrid::new(view, PAGE_SIDE).ok_or(Fault::Grid)?;
    let need = coarse_only_bound(view.grid)?;
    let limit = visit_limit.min(MAX_VISITS).min(super::upload::DIRECTION_BUDGET);
    // Charge even off-grid faces for one projection, then every cell
    // update. A giant face cannot start a partially budgeted rectangle.
    let mut remaining = limit.checked_sub(actual.triangles as u64).ok_or(Fault::Budget)?;
    if need > scratch_bytes {
        return Err(Fault::Budget);
    }
    let [w, h] = view.grid;
    let cw = (w / PAGE_SIDE) as usize;
    let cells = cw * (h / PAGE_SIDE) as usize;
    let guard = plan.build_guard().map_err(|_| Fault::Snapshot)?;
    struct Trial<'a> {
        budget: DayBudget,
        peak: &'a mut u64,
    }
    impl Drop for Trial<'_> {
        fn drop(&mut self) {
            *self.peak = u64::try_from(self.budget.peak).unwrap_or(u64::MAX);
        }
    }
    let mut trial = Trial { budget: DayBudget { limit: need, peak: 0 }, peak };
    let mut hi = day_storage::<f32>(cells, &mut trial.budget)?;
    hi.resize(cells, f32::NEG_INFINITY);
    faces.visit(2048, |_, points| {
        if !alive() {
            return Err(Fault::Snapshot);
        }
        reduce_coarse_chunk(&grid, points, &mut hi, &mut remaining, &alive)
    })?;
    if !alive() {
        return Err(Fault::Snapshot);
    }
    let mut visits = [0, 0];
    super::index::charge(&mut visits, [limit - remaining, 0])?;
    let mut row = day_storage::<Coarse>(cw, &mut trial.budget)?;
    row.resize(cw, Coarse::UNKNOWN);
    let mut strips = day_storage::<Rect>((h / PAGE_SIDE) as usize, &mut trial.budget)?;
    for y in 0..h / PAGE_SIDE {
        let y0 = y * PAGE_SIDE;
        strips.push(Rect { x0: 0, x1: w, y0, y1: y0 + PAGE_SIDE });
    }
    let (mut dir, mut dirty) = plan.directory(None, 0, FLAG_UPPER).map_err(|_| Fault::Snapshot)?;
    let ticket = plan.layout_ticket();
    let mut writer = super::index::Writer::begin(ticket, &mut dir, &strips, false)?;
    writer.bind_target(plan, None)?;
    // Only now, after the last chunk and the source recheck, can the
    // untouched private sentinel become a canonical empty certificate.
    for (&rect, depths) in strips.iter().zip(hi.chunks_exact(cw)) {
        if !alive() {
            return Err(Fault::Snapshot);
        }
        for (dst, &z) in row.iter_mut().zip(depths) {
            *dst = if z == f32::NEG_INFINITY {
                Coarse { hi: light07::EMPTY[0], lo: light07::EMPTY[1], page: 0, seal: State::Empty as u32 }
            } else {
                Coarse { hi: z, lo: light07::UNKNOWN[1], page: 0, seal: State::Upper as u32 }
            };
        }
        writer.coarse_day(rect, &row, pool, &mut dirty)?;
    }
    let seal = writer.finish()?;
    drop(hi);
    drop(row);
    drop(strips);
    seal.validate(&mut dir, pool.words.len(), view.s, ticket, plan.abi())?;
    if !alive() {
        return Err(Fault::Snapshot);
    }
    guard.handoff();
    Ok((dir, dirty, visits))
}

/// Independent, opt-in daylight upper-only build. Out is the caller's
/// private page rectangle, never a live DIR. No fine/cover/aux/near claim.
/// Test one expanded coarse box per touched page and caster. Since it
/// contains all 64 expanded fine boxes, a disjoint box excludes the whole
/// page. A hit is only an upper bound; it does not establish coverage.
pub fn coarse_day(
    view: &View,
    tris: &[V],
    rect: Rect,
    out: &mut [Coarse],
    live: impl Fn() -> bool,
) -> Option<u64> {
    coarse_pages(view, tris, rect, out, live, 0..tris.len() / 3, |_| Some(true))
}

/// Both full scans and complete band lists feed exactly the same geometric
/// reduction. Only an explicit false may skip a face before vertex fetch.
fn coarse_pages(
    view: &View,
    tris: &[V],
    rect: Rect,
    out: &mut [Coarse],
    live: impl Fn() -> bool,
    ids: impl Iterator<Item = usize>,
    touches_x: impl Fn(usize) -> Option<bool>,
) -> Option<u64> {
    out.fill(Coarse::UNKNOWN);
    let result = (|| {
        if !live() || !supported(view) || light07::day_of(view.s) != Some(true)
            || !valid_rect(view, rect) || tris.is_empty() || tris.len() % 3 != 0
        {
            return None;
        }
        let pages = rect.pages();
        if pages.w().checked_mul(pages.h())? != out.len() {
            return None;
        }
        let rx = light07::PAD / view.dx;
        let ry = light07::PAD / view.dy;
        let mut visits = 0u64;
        for (i, id) in ids.enumerate() {
            if i % 1024 == 0 && !live() {
                return None;
            }
            if !touches_x(id)? {
                continue;
            }
            let tri = tris.get(id.checked_mul(3)?..)?.get(..3)?;
            let face = ProjectedFace::project(view, [tri[0], tri[1], tri[2]])?;
            let Some(span) = face.span(view, rect) else {
                continue;
            };
            let p = span.pages();
            visits = visits.checked_add((p.w() as u64).checked_mul(p.h() as u64)?)?;
            if visits > MAX_VISITS {
                return None;
            }
            let top = Upper::from_face(&face);
            for y in p.y0..p.y1 {
                if p.h() > 1 && !live() {
                    return None;
                }
                let low = f64::from(y * PAGE_SIDE) - ry;
                let high = f64::from((y + 1) * PAGE_SIDE) + ry;
                let base = (y - pages.y0) as usize * pages.w() + (p.x0 - pages.x0) as usize;
                for (x, dst) in (p.x0..p.x1).zip(&mut out[base..base + p.w()]) {
                    let a = [f64::from(x * PAGE_SIDE) - rx, low];
                    let b = [f64::from((x + 1) * PAGE_SIDE) + rx, high];
                    let Some(z) = top.upper(a, b) else { continue };
                    if !light07::zok(z) {
                        return None;
                    }
                    if dst.state() == State::Unknown || z.total_cmp(&dst.hi).is_gt() {
                        *dst = Coarse {
                            hi: z, lo: light07::UNKNOWN[1], page: 0, seal: State::Upper as u32,
                        };
                    }
                }
            }
        }
        // Only a complete enumeration can turn an untouched entry into
        // Empty. Nothing from an old page, mask or visibility list survived.
        for (i, dst) in out.iter_mut().enumerate() {
            if i % 4096 == 0 && !live() {
                return None;
            }
            if dst.state() == State::Unknown {
                *dst = Coarse {
                    hi: light07::EMPTY[0], lo: light07::EMPTY[1], page: 0, seal: State::Empty as u32,
                };
            }
        }
        live().then_some(visits)
    })();
    if result.is_none() {
        out.fill(Coarse::UNKNOWN);
    }
    result
}

const DAY_BAND_GROUP: usize = 128;
const DAY_SEGMENTED: bool = false;
const DAY_CHUNK: usize = 1 << 16;

/// Same configuration gate for reservation, begin and run. P2 separately
/// pins the final AS, light, grant and BinTag. A direction-independent
/// reservation must also prove the dusk path cannot gather.
pub fn day_indexed_ok(full: bool, flags: u32, fused: bool, quad_off: bool, projection: bool) -> bool {
    full && flags == (FLAG_UPPER | FLAG_LOWER) && !fused && quad_off && !projection
}

/// The three Vec payloads *actually* held, even after clear(). Excludes
/// the outer scratch object and the short-lived cursor owned by P2::bin.
#[allow(clippy::ptr_arg)]
pub fn day_csr_bytes(
    band: &Vec<[u16; 2]>, start: &Vec<u32>, list: &Vec<u32>,
) -> Result<u64, Fault> {
    let slots = band.capacity().checked_add(start.capacity())
        .and_then(|n| n.checked_add(list.capacity())).ok_or(Fault::Size)?;
    u64::try_from(slots).ok().and_then(|n| n.checked_mul(4)).ok_or(Fault::Size)
}

/// P2's ordinary CSR, including start and the temporary scatter cursors.
/// Successful u32 prefixes bound the list. This is a payload bound, not
/// permission to ignore old capacity, allocator rounding or plane storage.
pub fn day_csr_bound(grid: [u32; 2], triangles: usize, rows: u32) -> Result<u64, Fault> {
    let [retained, fill] = csr_columns(grid, triangles, rows, None)?;
    retained.checked_add(fill).ok_or(Fault::Size)
}

/// [band + start + list, ordinary P2 scatter cursors], bytes. An exact
/// reference count is usable only after scanning all final AS faces.
fn csr_columns(
    grid: [u32; 2], triangles: usize, rows: u32, complete: Option<u64>,
) -> Result<[u64; 2], Fault> {
    day_band_bound(grid, triangles, rows)?;
    let n = u64::try_from(triangles).map_err(|_| Fault::Size)?;
    let b = u64::from(grid[1].div_ceil(rows));
    let limit = n.checked_mul(b).ok_or(Fault::Size)?.min(u64::from(u32::MAX));
    let refs = complete.unwrap_or(limit);
    if refs > limit {
        return Err(Fault::Size);
    }
    let retained = n.checked_add(refs).and_then(|x| x.checked_add(b + 1))
        .and_then(|x| x.checked_mul(4)).ok_or(Fault::Size)?;
    Ok([retained, 4 * b])
}

/// A single direction's immutable post-selection bill. No points, pointers
/// or reusable geometry here. P2 keeps its actual source and plan alive.
#[must_use]
pub struct FrozenDay {
    ticket: dirty::Ticket,
    recipe: super::upload::Plan,
    flags: u32,
    workspace: [u64; 2],
    // None until independently funded. Keep the exact grant distinct from
    // the two minimum requirements derived from this job's geometry.
    approved_work: Option<[u64; 2]>,
    workers: usize,
    gather_free: bool,
    bins: u64,
    scatter: [usize; 3],
    packed: Option<PackedScatter>,
    restamp: bool,
    projection: Option<u64>,
    exclusive: u64,
}

impl FrozenDay {
    pub fn gather_free(&self) -> bool { self.gather_free && self.ticket.live() }
    pub fn exclusive_bound(&self) -> u64 { self.exclusive }
    pub fn csr_bound(&self) -> u64 { self.bins }
    pub fn matches_ticket(&self, ticket: &dirty::Ticket) -> bool {
        self.ticket.same(ticket) && self.ticket.live()
    }

    /// Strong checkout gate for callers carrying the independently held split.
    pub fn matches_job(
        &self, ticket: &dirty::Ticket, actual: &super::upload::Plan, flags: u32,
    ) -> bool {
        self.approved_work.is_some() && self.matches_ticket(ticket) && flags == self.flags
            && actual.strip_rows == self.recipe.strip_rows && actual.threads == self.recipe.threads
            && actual.window == self.recipe.window && actual.focus_row == self.recipe.focus_row
            && actual.merge_gap == self.recipe.merge_gap && actual.fused == self.recipe.fused
    }

    /// A zero gather allowance is meaningful. Missing or mismatched
    /// workspace limits must not become an unlimited allocation.
    pub fn matches_work_limits(&self, planes: u64, gather: u64) -> bool {
        self.ticket.live() && self.approved_work == Some([planes, gather])
    }

    /// Day workers construct plain scratch, even on Indexed. No dusk page heap.
    pub fn plain_bound(&self) -> u64 {
        self.workers as u64 * super::lower::dusk_plain_worker_base()
    }

    /// Compare with the independent reservation, not with numbers reported
    /// by a projection attempt. No mutable pending state survives a refusal.
    /// The scheduler must still compare the job's ticket again at checkout.
    pub fn admitted(
        self, ticket: &dirty::Ticket, held: &super::upload::PeakSplit,
    ) -> Result<Self, Fault> {
        self.admitted_with_plain(ticket, held, held.items.plain_workers)
    }

    /// The ordinary grant belongs to this split. A page allowance must
    /// never stand in for missing ordinary workers or be charged twice.
    pub fn admitted_with_plain(
        mut self, ticket: &dirty::Ticket, held: &super::upload::PeakSplit, ordinary: u64,
    ) -> Result<Self, Fault> {
        if self.approved_work.is_some() || !self.matches_ticket(ticket) {
            return Err(Fault::Snapshot);
        }
        let items = &held.items;
        if ordinary != items.plain_workers || items.projection != self.projection.unwrap_or(0)
            || items.bins_or_projection != held.exclusive
        {
            return Err(Fault::Check);
        }
        if [ordinary, items.dusk, items.bins, held.exclusive, items.planes, items.gather,
            held.build, held.workspace, held.resident].contains(&u64::MAX)
            || self.plain_bound() > ordinary
            || self.workspace[0] > items.planes || self.workspace[1] > items.gather
            || self.bins > items.bins || self.exclusive > held.exclusive
        {
            return Err(Fault::Budget);
        }
        if let Some(bytes) = self.projection {
            // Never silently change worker count under a live grant.
            if day_worker_limit(held.exclusive, bytes, self.workers)? != self.workers {
                return Err(Fault::Budget);
            }
        }
        // Normal and low-memory profiles place the workspace in different
        // buckets. Neither may borrow from resident or exclusive. Use the
        // held amounts, not merely the minimum needed for this strip count.
        let work = items.planes.checked_add(items.gather).ok_or(Fault::Size)?;
        let inline = if held.workspace == 0 { work } else {
            if held.workspace != work {
                return Err(Fault::Check);
            }
            0
        };
        let minimum = [inline, ordinary, items.dusk, items.claimed, items.local]
            .into_iter().try_fold(0u64, u64::checked_add).ok_or(Fault::Size)?;
        if held.resident == 0 || minimum > held.build || items.bins > held.exclusive
            || held.workspace.checked_add(held.build).and_then(|v| v.checked_add(held.exclusive))
                .and_then(|v| v.checked_add(held.resident)).is_none_or(|v| v == u64::MAX)
        {
            return Err(Fault::Budget);
        }
        if !self.matches_ticket(ticket) {
            return Err(Fault::Snapshot);
        }
        self.approved_work = Some([items.planes, items.gather]);
        Ok(self)
    }

    fn accepts_bins(&self, csr: &DayCsrCharge) -> bool {
        if csr.projection_csr.is_some() {
            return false;
        }
        if self.restamp {
            // Only S6's exact empty edit can succeed without a build.
            // Unmodified nonempty scratch is still charged in full.
            return !csr.started_bins && csr.packed.is_none() && csr.scatter == [0; 3];
        }
        let [faces, starts, bands] = self.scatter;
        if let Some(seal) = csr.packed {
            return self.packed == Some(seal) && csr.scatter == [0; 3]
                && csr.slots[0] >= faces && csr.slots[1] >= starts;
        }
        // Ordinary CSR always owns a separate, observed cursor, even
        // when every projected face missed and the list is empty.
        csr.scatter[..2] == [faces, starts] && csr.scatter[2] >= bands
    }

    /// Consume even for a cancelled job. Keep the numbers on refusal.
    /// A dead grant, missing attempt or a changed route cannot certify fit.
    /// This receipt covers CSR, projection and masks only. The host still
    /// needs independent work limits and both measured workspace peaks.
    pub fn finish(
        self, charge: &ProjectionCharge, csr: &DayCsrCharge,
        concurrent_csr: u64, workers: usize, released: bool,
    ) -> Result<DayReceipt, Fault> {
        let mut r = charge.receipt(csr, concurrent_csr, workers, released)?;
        // Even a perfectly empty loan cannot turn a proposal into approval.
        // Keep all observations on this refusal so P2 can unwind the loan.
        r.over |= self.approved_work.is_none() || !self.ticket.live() || !csr.seen
            || r.csr_peak > self.bins || r.peak > self.exclusive
            || match self.projection {
                Some(allowed) => charge.reserved != allowed || charge.peak > allowed
                    || charge.budget_refused || charge.retained == 0 || workers == 0
                    || workers != self.workers
                    || concurrent_csr != 0 || csr.held != 0 || csr.packed.is_some()
                    || csr.scatter != [0; 3] || csr.projection_csr.unwrap_or(csr.peak) != 0,
                None => *charge != ProjectionCharge::default() || workers != 0
                    || !self.accepts_bins(csr),
            };
        Ok(r)
    }
}

/// Post-ticket, before checkout allocations. On old/reused storage P2
/// must separately admit retained capacities and any growth overlap.
pub fn freeze_day(
    plan: &dirty::Plan, req: &dirty::Upload, actual: dirty::AsStamp,
    points: &[V], schedule: &super::upload::Plan, flags: u32, scratch_bytes: usize,
) -> Result<FrozenDay, Fault> {
    let path = plan.paths().ok_or(Fault::Snapshot)?;
    let selected = super::upload::Paths::from_bits(path.selected).ok_or(Fault::Check)?;
    let projection = if selected.day_projection {
        let grant = req.coarse().map(|ids| u64::try_from(ids.len()).map_err(|_| Fault::Size))
            .transpose()?;
        Some(projection_bound(req.view().grid, actual.triangles, grant, scratch_bytes)?)
    } else {
        None
    };
    freeze_day_bound(plan, req, actual, points, schedule, flags, projection)
}

fn freeze_day_bound(
    plan: &dirty::Plan, req: &dirty::Upload, actual: dirty::AsStamp,
    points: &[V], schedule: &super::upload::Plan, flags: u32, projection: Option<u64>,
) -> Result<FrozenDay, Fault> {
    let key = plan.key();
    let path = super::upload::Paths::from_bits(plan.paths().ok_or(Fault::Snapshot)?.selected)
        .ok_or(Fault::Check)?;
    let columns = ((key.inputs.algorithm >> 40) & 0xff) as u32;
    let view = req.view();
    let day = light07::day_of(view.s).ok_or(Fault::Sun)?;
    let rows = schedule.strip_rows;
    let restamp = req.coarse().is_some_and(|ids| ids.is_empty());
    if !req.ticket().same(plan.ticket()) || req.key() != key || !req.live()
        || !actual.matches(key) || actual.vertex_count().ok() != Some(points.len())
        || !plan.matches_scope(plan.base_key(), req.coarse())
        || restamp && (plan.all() || projection.is_some())
        || req.bin_key(points.len(), rows).is_none()
        || !supported(view) || !day || super::lower::dusk_metered(day, schedule.fused)
        || dirty::Projection::of(view).ok() != Some(key.inputs.projection)
    {
        return Err(Fault::Snapshot);
    }
    if (flags != FLAG_UPPER && flags != (FLAG_UPPER | FLAG_LOWER))
        || key.inputs.selection >> 32 != u64::from(flags)
        || path.fused != schedule.fused || path.merge_gap != schedule.merge_gap.is_some()
        || path.rows != (columns & super::layout::COL_ROWS != 0)
        || path.quad != super::upload::Quad::Off || path.runs && path.cluster
        || !plan.all() && (path.runs || path.cluster || path.merge_gap)
        || !plan.matches_backend(columns, path.direct, path.runs)
        || path.day_projection != projection.is_some()
        || path.day_projection && (flags != FLAG_UPPER || path.fused
            || columns & super::layout::COL_NEAR != 0 || projection == Some(0))
    {
        return Err(Fault::Check);
    }
    // A clean restamp authenticates the source and scope but never reads
    // geometry or earns a gather discount. All real builds need every face.
    if restamp {
        plan.with_as_points(actual, points, |_| ()).map_err(|_| Fault::Snapshot)?;
    } else {
        plan.with_as_chunks(actual, points, 1024, |_, _| Ok(())).map_err(|_| Fault::Snapshot)?;
    }
    let threads = schedule.threads.clamp(1, 64);
    let bins = day_csr_bound(view.grid, actual.triangles, rows)?;
    let bands = view.grid[1].div_ceil(rows) as usize;
    // P2 uses min(threads, job.strips.len()). S6 local strips are whole
    // coarse runs, not the count of touched rows or dirty pages.
    let strips = match req.coarse() {
        Some(ids) if !plan.all() => super::layout::dirty_runs(
            ids, view.grid[0] / PAGE_SIDE, view.grid[1] / PAGE_SIDE,
        )?.count(),
        None if plan.all() => bands,
        _ => return Err(Fault::Snapshot),
    };
    let workers = threads.min(strips);
    let exclusive = day_exclusive(bins, projection, workers, path.share || path.reuse_bins)?;
    let ask = super::upload::RouteAsk {
        flags, full: plan.all(), fused: schedule.fused,
        quad_off: path.quad == super::upload::Quad::Off, projection: path.day_projection,
    };
    let gather_free = !restamp && !path.reuse_bins && super::upload::gather_free_route(&ask, day)
        && super::index::indexed_ok(Some(day), ask.full, flags, ask.fused, ask.quad_off, ask.projection);
    let planes = day_planes(view, schedule, columns & super::layout::COL_NEAR != 0)?;
    let gather = if gather_free { 0 } else {
        (points.len() as u64).checked_mul(std::mem::size_of::<V>() as u64)
            .and_then(|n| n.checked_mul(workers as u64)).ok_or(Fault::Size)?
    };
    let packed = (plan.all() && flags == FLAG_UPPER && !path.fused
        && !path.reuse_bins && projection.is_none()).then_some(PackedScatter {
            ticket: req.layout_ticket(), basis: key.inputs.projection, rows, faces: actual.triangles,
        });
    if !req.live() || !plan.ticket().live() {
        return Err(Fault::Snapshot);
    }
    Ok(FrozenDay {
        recipe: *schedule, flags, workspace: [planes, gather], approved_work: None,
        ticket: plan.ticket().clone(), workers, gather_free, bins, projection, exclusive,
        scatter: [actual.triangles, bands + 1, bands], packed, restamp,
    })
}

// P2 keeps the configured window PLUS worker slots. Even for a narrow
// local rectangle the pool is priced at full width.
fn day_planes(view: &View, schedule: &super::upload::Plan, near: bool) -> Result<u64, Fault> {
    let threads = schedule.threads.clamp(1, 64);
    let lanes = schedule.window.max(threads).checked_add(threads).ok_or(Fault::Size)?;
    let fine = u64::from(view.grid[0]) * u64::from(schedule.strip_rows);
    let floor = if near { fine / 64 * 4 } else { 0 };
    fine.checked_mul(8).and_then(|n| n.checked_add(floor))
        .and_then(|n| n.checked_mul(lanes as u64)).ok_or(Fault::Size)
}

// Admission and the optional quote must agree on simultaneous storage.
// Projection bytes do not include the per-worker row masks.
fn day_exclusive(
    bins: u64, projection: Option<u64>, workers: usize, shared: bool,
) -> Result<u64, Fault> {
    let Some(bytes) = projection else { return Ok(bins) };
    if bytes == 0 || !(1..=64).contains(&workers) {
        return Err(Fault::Check);
    }
    let masks = (workers as u64).checked_mul(DAY_ROW_BYTES as u64).ok_or(Fault::Size)?;
    let projected = bytes.checked_add(masks).ok_or(Fault::Size)?;
    day_overlap(bins, if shared { bins } else { 0 }, projected)
}

/// Optional, allocation-free daylight quote for one full candidate only.
/// Input: P2's unissued split for this view and schedule. Keep its gather
/// decision and all writer allowances. No point loan, reservation or proof
/// of measured capacity. Never substitute this for a held split on a retry.
pub fn day_quote(
    mut split: super::upload::PeakSplit, view: &View,
    schedule: &super::upload::Plan, shared: bool,
) -> Result<super::upload::PeakSplit, Fault> {
    let rows = schedule.strip_rows;
    if !supported(view) || light07::day_of(view.s) != Some(true)
        || rows == 0 || rows % PAGE_SIDE != 0
    {
        return Err(Fault::Check);
    }
    let workers = schedule.threads.clamp(1, 64).min(view.grid[1].div_ceil(rows) as usize);
    let items = &mut split.items;
    // Only the two known full-width plane layouts are meaningful here.
    // A projection excludes the additional complete-cover column.
    let base_planes = day_planes(view, schedule, false)?;
    if workers == 0 || split.resident == 0 || items.bins == 0
        || (items.planes != base_planes
            && (items.projection != 0 || items.planes != day_planes(view, schedule, true)?))
        || items.bins_or_projection != split.exclusive
        || items.bins.max(items.projection) > split.exclusive
        || items.projection != 0 && (schedule.fused || items.gather == 0)
    {
        return Err(Fault::Check);
    }
    let columns = items.planes.checked_add(items.gather).ok_or(Fault::Size)?;
    let inline = if split.workspace == 0 { columns } else {
        if split.workspace != columns { return Err(Fault::Check); }
        0
    };
    // P2 includes both possible worker accounts in build before selection.
    // Replace those terms once. The ordinary amount is never a dusk peak.
    let quoted = items.dusk.checked_add(items.plain_workers).ok_or(Fault::Size)?;
    let other = split.build.checked_sub(quoted).ok_or(Fault::Check)?;
    let minimum = [inline, items.claimed, items.local].into_iter()
        .try_fold(0u64, u64::checked_add).ok_or(Fault::Size)?;
    if other < minimum || split.build == u64::MAX {
        return Err(Fault::Budget);
    }
    items.dusk = 0;
    items.plain_workers = (workers as u64).checked_mul(super::lower::dusk_plain_worker_base())
        .ok_or(Fault::Size)?;
    split.build = other.checked_add(items.plain_workers).ok_or(Fault::Size)?;
    let projection = (items.projection != 0).then_some(items.projection);
    split.exclusive = split.exclusive.max(day_exclusive(items.bins, projection, workers, shared)?);
    items.bins_or_projection = split.exclusive;
    // A gather-free P2 candidate can still have pre-discount raw totals.
    items.transient = [items.planes, split.exclusive, items.plain_workers, items.gather,
        items.claimed, items.s3_staging, items.local].into_iter()
        .try_fold(0u64, u64::checked_add).ok_or(Fault::Size)?;
    items.total = items.resident.checked_add(items.transient).ok_or(Fault::Size)?;
    if items.total == u64::MAX || [split.resident, split.workspace, split.exclusive, split.build]
        .into_iter().try_fold(0u64, u64::checked_add).is_none_or(|n| n == u64::MAX)
    {
        return Err(Fault::Size);
    }
    Ok(split)
}

/// Post-selection only, on the full-build M2 selection format. A nonempty
/// or lent workspace needs separate admission, not a zero-gather discount.
/// Return a replacement P2 split, never an incremental charge on top of it.
pub fn day_peak<M: super::upload::GpuMem>(
    solar: &super::upload::Solar<M, dirty::Key>, plan: &dirty::Plan,
    schedule: &super::upload::Plan, actual: dirty::AsStamp, points: &[V],
    overheads: &super::upload::Overheads,
) -> Result<super::upload::PeakSplit, Fault> {
    let shape = solar.shape();
    let selected = solar.paths(schedule);
    if !plan.all() || plan.paths().map(|p| p.selected) != Some(selected.bits())
        || plan.abi() != solar.abi() || !plan.matches_backend(shape.columns, selected.direct, selected.runs)
        || plan.key().inputs.selection != (u64::from(shape.page_cap) | u64::from(shape.flags) << 32)
        || selected.reuse_bins || selected.runs && selected.cluster
        || selected.quad != super::upload::Quad::Off
    {
        return Err(Fault::Check);
    }
    if solar.workspace_bytes() != Some(0) {
        return Err(Fault::Budget);
    }
    plan.with_as_points(actual, points, |_| ()).map_err(|_| Fault::Snapshot)?;
    let request = plan.upload_with_columns(None, shape.columns).map_err(|_| Fault::Snapshot)?;
    let view = request.view();
    let n = actual.triangles;
    let rows = schedule.strip_rows;
    if !supported(view) || light07::day_of(view.s) != Some(true)
        || request.bin_key(points.len(), rows).is_none()
        || dirty::Projection::of(view).ok() != Some(plan.key().inputs.projection)
    {
        return Err(Fault::Snapshot);
    }
    let base = super::upload::PeakInput {
        grid: view.grid, triangles: n, bands_per_tri: view.grid[1].div_ceil(rows) as usize,
        columns_words: super::layout::tail_words(view.grid, shape.columns).ok_or(Fault::Size)?,
    };
    let spec = solar.peer_spec(schedule, base, None, false)?;
    let frozen = freeze_day_bound(plan, &request, actual, points, schedule, shape.flags,
        spec.projection_bytes)?;
    let locked_gather_free = solar.gather_free_for(schedule, &spec, true)
        && frozen.gather_free();
    let mut split = solar.peak_split(schedule, &spec, overheads)?;
    let items = &mut split.items;
    let threads = schedule.threads.clamp(1, 64) as u64;
    let full_copy = (n as u64).checked_mul(36 * threads).ok_or(Fault::Size)?;
    if !locked_gather_free && items.gather < full_copy
        || selected.day_projection != spec.projection_bytes.is_some()
        || items.projection != spec.projection_bytes.unwrap_or(0)
    {
        return Err(Fault::Check);
    }
    // The common split may still include a gather required only at dusk.
    // P2 moves planes AND gather to build in low-memory mode. Deduct
    // exactly once and only from a recognised layout with no old loan.
    if locked_gather_free && items.gather != 0 {
        if items.gather != full_copy {
            return Err(Fault::Check);
        }
        if split.workspace == 0 {
            split.build = split.build.checked_sub(items.gather).ok_or(Fault::Check)?;
        } else if items.planes.checked_add(items.gather) == Some(split.workspace) {
            split.workspace = items.planes;
        } else {
            return Err(Fault::Check);
        }
        items.gather = 0;
    }
    // Bind the same full-grid quote to this frozen source. A shared
    // workspace observation alone does not prove a release boundary.
    items.bins = frozen.bins;
    let split = day_quote(split, view, schedule, selected.share)?;
    if split.items.plain_workers != frozen.plain_bound() || split.exclusive < frozen.exclusive_bound() {
        return Err(Fault::Check);
    }
    if !request.live() || solar.workspace_bytes() != Some(0) {
        return Err(Fault::Snapshot);
    }
    // A proposal is not a receipt. S6 arms the independently held split.
    Ok(split)
}

/// One job, independent of the number of worker threads. The optional
/// segmented representation must fit inside the same byte ceiling.
/// Does not include the AS, plane pools, writer or retained scratch.
pub fn day_band_bound(grid: [u32; 2], triangles: usize, rows: u32) -> Result<u64, Fault> {
    if rows == 0 || rows % PAGE_SIDE != 0
        || grid.iter().any(|&n| n == 0 || n % PAGE_SIDE != 0 || n / PAGE_SIDE > COARSE_AXIS_MAX)
    {
        return Err(Fault::Grid);
    }
    if triangles == 0 || triangles > u32::MAX as usize {
        return Err(Fault::Size);
    }
    let n = triangles.checked_add(triangles.div_ceil(DAY_BAND_GROUP)).ok_or(Fault::Size)?;
    u64::try_from(storage_bytes::<[u16; 2]>(n)?).map_err(|_| Fault::Size)
}

/// One independent complete CSR for one S6 capability. Only the input
/// positions are shared. No retained cross-frame pointer or second list.
pub struct PreSegment<'a> {
    request: dirty::Upload,
    points: &'a [V],
    rows: u32,
    flags: u32,
    day: bool,
    band: Vec<[u16; 2]>,
    start: Vec<u32>,
    list: Vec<u32>,
}

impl<'a> PreSegment<'a> {
    fn route(plan: &dirty::Plan, day: bool, flags: u32) -> Result<(), Fault> {
        let choice = plan.paths().ok_or(Fault::Snapshot)?;
        let path = super::upload::Paths::from_bits(choice.selected).ok_or(Fault::Check)?;
        if !plan.ticket().live() || !plan.all() || path.reuse_bins || path.share
            || plan.key().inputs.selection >> 32 != u64::from(flags)
            || path.runs && path.cluster || flags != (FLAG_UPPER | FLAG_LOWER)
            || !super::index::indexed_ok(Some(day), true, flags, path.fused,
                path.quad == super::upload::Quad::Off, path.day_projection)
        {
            return Err(Fault::Check);
        }
        Ok(())
    }

    fn new(
        plan: &dirty::Plan, day: bool, points: &'a [V], rows: u32, flags: u32,
        budget: &mut DayBudget,
    ) -> Result<Self, Fault> {
        Self::route(plan, day, flags)?;
        let request = plan.upload(None).map_err(|_| Fault::Snapshot)?;
        let view = request.view();
        let key = request.key();
        if request.coarse().is_some() || request.bin_key(points.len(), rows).is_none()
            || dirty::Projection::of(view).ok() != Some(key.inputs.projection)
            || light07::day_of(view.s) != Some(day)
            || !day && !super::lower::dusk_ready(view, view.s)
        {
            return Err(Fault::Snapshot);
        }
        let n = points.len() / 3;
        let bands = view.grid[1].div_ceil(rows) as usize;
        csr_columns(view.grid, n, rows, Some(0))?;
        let band = day_storage(n, budget)?;
        let mut start = day_storage(bands + 1, budget)?;
        start.resize(bands + 1, 0);
        Ok(Self { request, points, rows, flags, day, band, start, list: Vec::new() })
    }

    fn count(&mut self, interval: [u16; 2], refs_left: &mut usize) -> Result<(), Fault> {
        let [lo, hi] = interval;
        if interval != [1, 0] {
            if lo > hi || hi as usize + 1 >= self.start.len() {
                return Err(Fault::Check);
            }
            *refs_left = refs_left.checked_sub(usize::from(hi - lo) + 1).ok_or(Fault::Budget)?;
            for k in lo..=hi {
                let count = &mut self.start[k as usize + 1];
                *count = count.checked_add(1).ok_or(Fault::Budget)?;
            }
        }
        self.band.push(interval);
        Ok(())
    }

    fn prefix(&mut self) -> Result<usize, Fault> {
        if !self.request.live() || self.band.len() != self.points.len() / 3 {
            return Err(Fault::Snapshot);
        }
        let mut total = 0u32;
        for end in &mut self.start[1..] {
            total = total.checked_add(*end).ok_or(Fault::Budget)?;
            *end = total;
        }
        let [retained, _] = csr_columns(self.request.view().grid, self.band.len(),
            self.rows, Some(u64::from(total)))?;
        usize::try_from(retained).map_err(|_| Fault::Size)
    }

    fn scatter(&mut self, budget: &mut DayBudget) -> Result<(), Fault> {
        if !self.request.live() {
            return Err(Fault::Snapshot);
        }
        let last = self.start.len() - 1;
        let total = self.start[last];
        self.list = day_storage(total as usize, budget)?;
        self.list.resize(total as usize, 0);
        // The end of each row doubles as its descending fill cursor.
        // Descending original face ids thus yield ascending row contents.
        for (id, &[lo, hi]) in self.band.iter().enumerate().rev() {
            if id % 1024 == 0 && !self.request.live() {
                return Err(Fault::Snapshot);
            }
            for k in lo..=hi {
                let cursor = &mut self.start[k as usize + 1];
                *cursor = cursor.checked_sub(1).ok_or(Fault::Check)?;
                *self.list.get_mut(*cursor as usize).ok_or(Fault::Check)? = id as u32;
            }
        }
        self.start.copy_within(1.., 0);
        self.start[last] = total;
        Ok(())
    }

    pub fn bytes(&self) -> usize {
        // All three capacities passed the same checked DayBudget.
        4 * (self.band.capacity() + self.start.capacity() + self.list.capacity())
    }

    /// Call once per direction before launching workers. Even identical
    /// epoch numbers from independent trackers do not identify a ticket.
    pub fn indexed(&self, plan: &dirty::Plan) -> Result<super::index::Indexed<'_>, Fault> {
        Self::route(plan, self.day, self.flags)?;
        if !self.request.ticket().same(plan.ticket()) || self.request.key() != plan.key() {
            return Err(Fault::Snapshot);
        }
        let source = super::index::Indexed::borrow_for(
            plan.layout_ticket(), self.request.view(), self.points, self.rows,
            &self.band, &self.start, &self.list, true, self.flags, false, true, false,
        )?;
        if !self.request.live() {
            return Err(Fault::Snapshot);
        }
        Ok(source)
    }
}

/// J07-R10-01, opt-in full-build form. Call before either ordinary bin
/// allocation. The caller charges both CSRs together, and the one existing
/// producer stream once. A failure drops both private outputs.
pub fn presegment_pair<'a>(
    plans: [&dirty::Plan; 2], actual: dirty::AsStamp, points: &'a [V],
    rows: [u32; 2], flags: [u32; 2], bytes: usize,
) -> Result<[PreSegment<'a>; 2], Fault> {
    let [day, dusk] = plans;
    let (a, b) = (day.key(), dusk.key());
    if day.ticket().same(dusk.ticket()) || !actual.matches(a) || !actual.matches(b)
        || a.world != b.world || a.inputs.selection != b.inputs.selection
        || actual.vertex_count().ok() != Some(points.len())
    {
        return Err(Fault::Snapshot);
    }
    // Both S6 capabilities check the very same immutable producer slice
    // before and after the pass. Neither borrowed callback parameter escapes.
    day.with_as_points(actual, points, |p| {
        dusk.with_as_points(actual, p, |stream| {
            let mut budget = DayBudget { limit: bytes, peak: 0 };
            let mut left = PreSegment::new(day, true, points, rows[0], flags[0], &mut budget)?;
            let mut right = PreSegment::new(dusk, false, points, rows[1], flags[1], &mut budget)?;
            let first = BinGrid::new(left.request.view(), rows[0]).ok_or(Fault::Grid)?;
            let second = BinGrid::new(right.request.view(), rows[1]).ok_or(Fault::Grid)?;
            // Account for both eventual lists before walking a huge span.
            let mut refs_left = budget.remaining() / std::mem::size_of::<u32>();
            for (id, face) in stream.chunks_exact(3).enumerate() {
                if id % 1024 == 0 && (!left.request.live() || !right.request.live()) {
                    return Err(Fault::Snapshot);
                }
                let tri = [face[0], face[1], face[2]];
                if !tri.iter().flatten().all(|x| x.abs() <= light07::DOMAIN) {
                    return Err(Fault::NonFinite);
                }
                let span = |grid: &BinGrid| {
                    grid.projected(tri.map(|v| grid.view.project(v)))
                        .map(FaceBin::bands).ok_or(Fault::NonFinite)
                };
                left.count(span(&first)?, &mut refs_left)?;
                right.count(span(&second)?, &mut refs_left)?;
            }
            let need = left.prefix()?.checked_add(right.prefix()?).ok_or(Fault::Size)?;
            if need > bytes {
                return Err(Fault::Budget);
            }
            left.scatter(&mut budget)?;
            right.scatter(&mut budget)?;
            if left.bytes().checked_add(right.bytes()) != Some(budget.peak) {
                return Err(Fault::Check);
            }
            Ok([left, right])
        }).map_err(|_| Fault::Snapshot)?
    }).map_err(|_| Fault::Snapshot)?
}

enum DaySource<'a> {
    Csr { start: &'a [u32], list: &'a [u32] },
    // Prefix of group envelopes, then one inclusive interval per AS face.
    Banded { table: Vec<[u16; 2]>, both: bool },
    // Row-major (strip, AS chunk). No u16 sentinel: offset 65535 is real.
    Segmented { start: Vec<u32>, offsets: Vec<u16>, chunks: usize },
}

// Count and scatter use identical immutable input, padding and clipping.
// Visit each (row, id) once per pass, with no worker-local copies.
fn day_references(
    grid: &BinGrid, tris: &[V], chunks: usize, live: &impl Fn() -> bool,
    mut emit: impl FnMut(usize, u16) -> Result<(), Fault>,
) -> Result<(), Fault> {
    for (id, t) in tris.chunks_exact(3).enumerate() {
        if id % DAY_BAND_GROUP == 0 && !live() {
            return Err(Fault::Snapshot);
        }
        let [first, last] = grid.project([t[0], t[1], t[2]]).ok_or(Fault::NonFinite)?.bands();
        let block = id / DAY_CHUNK;
        let offset = u16::try_from(id % DAY_CHUNK).map_err(|_| Fault::Budget)?;
        for row in first..=last {
            let k = usize::from(row).checked_mul(chunks)
                .and_then(|x| x.checked_add(block)).ok_or(Fault::Budget)?;
            emit(k, offset)?;
        }
    }
    if !live() {
        return Err(Fault::Snapshot);
    }
    Ok(())
}

// No R18 range table is alive during this construction. Count into the
// directory itself. Its right endpoints double as forward fill cursors.
fn day_segments(
    grid: &BinGrid, tris: &[V], limit: usize, live: &impl Fn() -> bool,
) -> Result<DaySource<'static>, Fault> {
    let faces = tris.len() / 3;
    let chunks = faces.div_ceil(DAY_CHUNK);
    let rows = grid.view.grid[1].div_ceil(grid.strip_rows) as usize;
    let len = rows.checked_mul(chunks).and_then(|n| n.checked_add(1)).ok_or(Fault::Budget)?;
    let mut budget = DayBudget { limit, peak: 0 };
    let mut start = day_storage::<u32>(len, &mut budget)?;
    start.resize(len, 0);
    let max_refs = (budget.remaining() / std::mem::size_of::<u16>()).min(u32::MAX as usize);
    let mut refs = 0usize;
    day_references(grid, tris, chunks, live, |k, _| {
        if refs >= max_refs {
            return Err(Fault::Budget);
        }
        let count = start[1..].get_mut(k).ok_or(Fault::Check)?;
        *count = count.checked_add(1).ok_or(Fault::Budget)?;
        refs += 1;
        Ok(())
    })?;
    let mut base = 0u32;
    for count in &mut start[1..] {
        let next = base.checked_add(*count).ok_or(Fault::Budget)?;
        *count = base;
        base = next;
    }
    if base as usize != refs {
        return Err(Fault::Check);
    }
    if !live() {
        return Err(Fault::Snapshot);
    }
    let mut offsets = day_storage::<u16>(refs, &mut budget)?;
    offsets.resize(refs, 0);
    day_references(grid, tris, chunks, live, |k, off| {
        let cursor = start[1..].get_mut(k).ok_or(Fault::Check)?;
        *offsets.get_mut(*cursor as usize).ok_or(Fault::Check)? = off;
        *cursor = cursor.checked_add(1).ok_or(Fault::Budget)?;
        Ok(())
    })?;
    // Seal all rows, including zero-length spans and the short final
    // chunk. No external producer can supply an unchecked compressed list.
    if start.last() != Some(&base) || start[0] != 0 {
        return Err(Fault::Check);
    }
    for (k, pair) in start.windows(2).enumerate() {
        if k % DAY_BAND_GROUP == 0 && !live() {
            return Err(Fault::Snapshot);
        }
        let part = offsets.get(pair[0] as usize..pair[1] as usize).ok_or(Fault::Check)?;
        let available = (faces - (k % chunks) * DAY_CHUNK).min(DAY_CHUNK);
        if part.last().is_some_and(|&x| usize::from(x) >= available)
            || part.windows(2).any(|p| p[0] >= p[1])
        {
            return Err(Fault::Check);
        }
    }
    if !live() {
        return Err(Fault::Snapshot);
    }
    Ok(DaySource::Segmented { start, offsets, chunks })
}

/// One immutable job, shared by strip workers. P2 owns the full AS
/// grant, current direction, DIR flags and liveness through publication.
pub struct DayCsr<'a> {
    ticket: Ticket,
    view: &'a View,
    tris: &'a [V],
    rows: u32,
    source: DaySource<'a>,
}

impl<'a> DayCsr<'a> {
    /// P2 low-memory entry, after exclusive checkout and BinTag::same.
    /// P2 retains ownership. Borrow the three vacated CSR buffers for
    /// the source lifetime, so they cannot be refilled beside the table.
    /// Gather headers may be reused by the workers, but no point storage.
    #[allow(clippy::too_many_arguments, clippy::ptr_arg)]
    pub fn build_exclusive(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32,
        full: bool, flags: u32, fused: bool, quad_off: bool, projection: bool,
        band: &'a Vec<[u16; 2]>, start: &'a Vec<u32>, list: &'a Vec<u32>,
        gather: &[Vec<V>], scratch_bytes: usize, live: impl Fn() -> bool,
    ) -> Result<Self, Fault> {
        if !day_indexed_ok(full, flags, fused, quad_off, projection)
            || band.capacity() != 0 || start.capacity() != 0 || list.capacity() != 0
            || gather.iter().any(|v| v.capacity() != 0)
        {
            return Err(Fault::Check);
        }
        Self::build_banded(ticket, view, tris, rows, flags, scratch_bytes, live)
    }

    /// Legacy upper-only borrow. P2 pins the exact AS. A structural
    /// CSR check alone cannot authenticate a missing interval.
    pub fn borrow(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32,
        band: &[[u16; 2]], start: &'a [u32], list: &'a [u32],
    ) -> Result<Self, Fault> {
        if !ticket.live() {
            return Err(Fault::Snapshot);
        }
        if !supported(view) || light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        super::lower::check_dusk_csr(view.grid, rows, tris.len(), band, start, list)?;
        let grid = BinGrid::new(view, rows).ok_or(Fault::Grid)?;
        for (p, &span) in tris.chunks_exact(3).zip(band) {
            if grid.project([p[0], p[1], p[2]]).ok_or(Fault::NonFinite)?.bands() != span {
                return Err(Fault::Check);
            }
        }
        Ok(Self { ticket, view, tris, rows, source: DaySource::Csr { start, list } })
    }

    /// Alternative to building a CSR, never an additional pass over one.
    /// Admit the entire table before projecting even the first triangle.
    pub fn build_banded(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32, flags: u32,
        scratch_bytes: usize, live: impl Fn() -> bool,
    ) -> Result<Self, Fault> {
        if !ticket.live() || !live() {
            return Err(Fault::Snapshot);
        }
        if light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        if flags & !FLAG_LOWER != FLAG_UPPER {
            return Err(Fault::Check);
        }
        if tris.len() % 3 != 0 {
            return Err(Fault::Size);
        }
        let grid = BinGrid::new(view, rows).ok_or(Fault::Grid)?;
        let count = tris.len() / 3;
        let limit = usize::try_from(day_band_bound(view.grid, count, rows)?)
            .map_err(|_| Fault::Size)?;
        if limit > scratch_bytes {
            return Err(Fault::Budget);
        }
        if DAY_SEGMENTED && flags == (FLAG_UPPER | FLAG_LOWER) {
            let source = day_segments(&grid, tris, limit, &live)?;
            return Ok(Self { ticket, view, tris, rows, source });
        }
        let groups = count.div_ceil(DAY_BAND_GROUP);
        let mut budget = DayBudget { limit, peak: 0 };
        let mut table = day_storage::<[u16; 2]>(groups + count, &mut budget)?;
        table.resize(groups, [1, 0]);
        for (block, points) in tris.chunks(3 * DAY_BAND_GROUP).enumerate() {
            if !live() {
                return Err(Fault::Snapshot);
            }
            let mut envelope = [u16::MAX, 0];
            for t in points.chunks_exact(3) {
                // A validated clipped miss alone has reversed endpoints.
                // Keep its slot so the next index remains the real AS id.
                let span = grid.project([t[0], t[1], t[2]]).ok_or(Fault::NonFinite)?.bands();
                table.push(span);
                if span[0] <= span[1] {
                    envelope[0] = envelope[0].min(span[0]);
                    envelope[1] = envelope[1].max(span[1]);
                }
            }
            if envelope[0] <= envelope[1] {
                table[block] = envelope;
            }
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        if table.len() != groups + count || budget.peak != limit {
            return Err(Fault::Check);
        }
        let source = DaySource::Banded { table, both: flags & FLAG_LOWER != 0 };
        Ok(Self { ticket, view, tris, rows, source })
    }

    /// Caller checks liveness before and after work. A crossing rectangle
    /// cannot borrow only the first row. Even a known empty band must pass
    /// shape and ticket checks before producing the empty identity.
    pub fn raster_strip(
        &self, ticket: Ticket, rect: Rect, hi: &mut [f32], lo: &mut [f32],
        all_min: Option<&mut [f32]>,
    ) -> Result<[u64; 2], Fault> {
        if ticket != self.ticket {
            reject_day(hi, lo, all_min);
            return Err(Fault::Snapshot);
        }
        if !valid_rect(self.view, rect) || rect.x0 != 0 || rect.x1 != self.view.grid[0]
            || rect.y0 % self.rows != 0
            || rect.y1 != rect.y0.saturating_add(self.rows).min(self.view.grid[1])
        {
            reject_day(hi, lo, all_min);
            return Err(Fault::Grid);
        }
        match &self.source {
            DaySource::Csr { start, list } => {
                let band = super::lower::dusk_band(self.view.grid, self.rows, rect, start, list);
                let ids = match band {
                    Ok(ids) => ids,
                    Err(f) => {
                        reject_day(hi, lo, all_min);
                        return Err(f);
                    }
                };
                day_faces(self.view, self.tris, ids.iter().map(|&i| i as usize),
                    rect, hi, lo, all_min, false)
            }
            DaySource::Banded { table, both } => {
                // At most COARSE_AXIS_MAX bands. No cursor is carried
                // between strips, even for out-of-order worker scheduling.
                let row = (rect.y0 / self.rows) as u16;
                let count = self.tris.len() / 3;
                let (groups, ranges) = table.split_at(count.div_ceil(DAY_BAND_GROUP));
                let ids = ranges.chunks(DAY_BAND_GROUP).enumerate().flat_map(|(block, chunk)| {
                    let [first, last] = groups[block];
                    let active = if first <= row && row <= last { chunk } else { &chunk[..0] };
                    active.iter().enumerate().filter_map(move |(i, &[a, b])| {
                        (a <= row && row <= b).then_some(block * DAY_BAND_GROUP + i)
                    })
                });
                day_faces(self.view, self.tris, ids, rect, hi, lo, all_min, *both)
            }
            DaySource::Segmented { start, offsets, chunks } => {
                // The sealed directory is immutable. This complete row
                // concatenates increasing chunks and increasing offsets.
                let first = (rect.y0 / self.rows) as usize * *chunks;
                let row = &start[first..=first + *chunks];
                let ids = row.windows(2).enumerate().flat_map(|(block, p)| {
                    let base = block * DAY_CHUNK;
                    offsets[p[0] as usize..p[1] as usize].iter()
                        .map(move |&off| base + usize::from(off))
                });
                day_faces(self.view, self.tris, ids, rect, hi, lo, all_min, true)
            }
        }
    }
}

fn reject_day(hi: &mut [f32], lo: &mut [f32], floor: Option<&mut [f32]>) {
    hi.fill(light07::UNKNOWN[0]);
    lo.fill(light07::UNKNOWN[1]);
    if let Some(m) = floor {
        m.fill(f32::NEG_INFINITY);
    }
}

/// Return the actual S3 object to bind to Writer/Exact. The frozen Upload
/// must come from P2's resident check at checkout. P2 still owns BinTag,
/// the complete point borrow and the choice of whether to dispatch Local.
/// This does not turn an unselected local route into a gather discount.
#[allow(clippy::too_many_arguments)]
pub fn frozen_day_indexed<'a>(
    plan: &dirty::Plan, request: &'a dirty::Upload, actual: dirty::AsStamp,
    tris: &'a [V], rows: u32, band: &'a [[u16; 2]], start: &'a [u32], list: &'a [u32],
    full: bool, flags: u32, fused: bool, quad_off: bool, projection: bool,
) -> Result<super::index::Indexed<'a>, Fault> {
    let key = plan.key();
    let choice = plan.paths().ok_or(Fault::Snapshot)?;
    let path = super::upload::Paths::from_bits(choice.selected).ok_or(Fault::Check)?;
    let columns = ((key.inputs.algorithm >> 40) & 0xff) as u32;
    if full != plan.all() || flags != (FLAG_UPPER | FLAG_LOWER)
        || key.inputs.selection >> 32 != u64::from(flags)
        || fused || !quad_off || projection || path.fused || path.day_projection
        || path.quad != super::upload::Quad::Off || path.reuse_bins
        || (path.cluster && path.runs) || (!full && (path.merge_gap || path.runs || path.cluster))
        || !plan.matches_backend(columns, path.direct, path.runs)
    {
        return Err(Fault::Check);
    }
    let view = request.view();
    if !request.ticket().same(plan.ticket()) || request.key() != key
        || request.coarse().is_none() != full || request.coarse().is_some_and(|ids| ids.is_empty())
        || request.bin_key(tris.len(), rows).is_none()
        || light07::day_of(view.s) != Some(true)
        || dirty::Projection::of(view).ok() != Some(key.inputs.projection)
    {
        return Err(Fault::Snapshot);
    }
    // Unlike the legacy with_as_points, this requires a pinned source,
    // not just a compatible stamp. S3 performs the sole CSR and interval
    // replay over these same immutable borrows, including every miss.
    plan.with_as_chunks(actual, tris, 1024, |_, _| Ok(())).map_err(|_| Fault::Snapshot)?;
    let source = super::index::Indexed::borrow_for(plan.layout_ticket(), view, tris, rows,
        band, start, list, full, flags, fused, quad_off, projection)?;
    if !request.live() {
        return Err(Fault::Snapshot);
    }
    Ok(source)
}

/// Alternative strip API using the same complete proof, never a second CSR. The
/// producer pins the original resident, AS and all three vectors until
/// the last worker returns. No new capacity is reserved by this adapter.
pub struct DayNarrow<'a> {
    request: dirty::Upload,
    tris: &'a [V],
    rows: u32,
    start: &'a [u32],
    list: &'a [u32],
    bytes: [u64; 2],
    near: bool,
}

pub struct DayStrip<'a> {
    request: &'a dirty::Upload,
    tris: &'a [V],
    ids: &'a [u32],
    rect: Rect,
    near: bool,
}

impl<'a> DayNarrow<'a> {
    /// Exclusive ordinary CSR build, including the initial borrow, a
    /// possible band growth and the real scatter cursor. Never issue a
    /// new BinTag on error. The caller owns all three retained buffers.
    #[allow(clippy::too_many_arguments)]
    pub fn build_charged(
        plan: &dirty::Plan, actual: dirty::AsStamp, tris: &'a [V], rows: u32,
        band: &'a mut Vec<[u16; 2]>, start: &'a mut Vec<u32>, list: &'a mut Vec<u32>,
        limit: u64, bill: &mut DayCsrCharge, live: impl Fn() -> bool,
    ) -> Result<Self, Fault> {
        bill.capture(band, start, list)?;
        let key = plan.key();
        let columns = ((key.inputs.algorithm >> 40) & 0xff) as u32;
        let req = plan.upload_with_columns(plan.base_key(), columns).map_err(|_| Fault::Snapshot)?;
        let view = req.view();
        if !live() || !req.live() || !actual.matches(key)
            || actual.vertex_count().ok() != Some(tris.len())
            || req.bin_key(tris.len(), rows).is_none()
            || req.coarse().is_some_and(|ids| ids.is_empty())
            || light07::day_of(view.s) != Some(true)
            || dirty::Projection::of(view).ok() != Some(key.inputs.projection)
        {
            return Err(Fault::Snapshot);
        }
        let selected = plan.paths().ok_or(Fault::Snapshot)?.selected;
        let path = super::upload::Paths::from_bits(selected).ok_or(Fault::Check)?;
        if key.inputs.selection >> 32 != u64::from(FLAG_UPPER | FLAG_LOWER)
            || path.fused || path.quad != super::upload::Quad::Off
            || path.day_projection || path.reuse_bins || path.cluster && path.runs
            || !plan.all() && (path.merge_gap || path.runs || path.cluster)
            || !plan.matches_backend(columns, path.direct, path.runs)
        {
            return Err(Fault::Check);
        }
        let grid = BinGrid::new(view, rows).ok_or(Fault::Grid)?;
        let guard = plan.build_guard().map_err(|_| Fault::Snapshot)?;
        let count = actual.triangles;
        let bands = view.grid[1].div_ceil(rows) as usize;
        // Both output columns are disposable. Capture the release before
        // pricing the pair and its cursor; the exact list follows counting.
        bill.preflight([0; 3], 0, limit)?;
        discard_short(band, count);
        discard_short(start, bands + 1);
        list.clear();
        bill.capture(band, start, list)?;
        bill.preflight([count, bands + 1, 0], bands, limit)?;
        bill.prepare_band(band, start, list, count, limit)?;
        bill.preflight([0, bands + 1, 0], bands, limit)?;
        let mut invalid = false;
        let pass = plan.with_as_chunks(actual, tris, 1024, |first, chunk| {
            if !live() || first != band.len() {
                return Err(dirty::Error::Stale);
            }
            for face in chunk.chunks_exact(3) {
                let Some(span) = grid.project([face[0], face[1], face[2]]) else {
                    invalid = true;
                    return Err(dirty::Error::InvalidInput);
                };
                band.push(span.bands());
            }
            Ok(())
        });
        if pass.is_err() || band.len() != count {
            band.clear();
            return Err(if invalid { Fault::NonFinite } else { Fault::Snapshot });
        }
        bill.scatter(band, start, list, bands, limit, || live() && req.live())?;
        let [peak, held] = bill.finish()?;
        let mut result = Self::borrow(plan, actual, tris, rows, band, start, list)?;
        if !live() || !req.live() || result.bytes[0] != held {
            return Err(Fault::Snapshot);
        }
        result.bytes = [held, peak];
        guard.handoff();
        Ok(result)
    }

    pub fn borrow(
        plan: &dirty::Plan, actual: dirty::AsStamp, tris: &'a [V], rows: u32,
        band: &'a Vec<[u16; 2]>, start: &'a Vec<u32>, list: &'a Vec<u32>,
    ) -> Result<Self, Fault> {
        let columns = ((plan.key().inputs.algorithm >> 40) & 0xff) as u32;
        let request = plan.upload_with_columns(plan.base_key(), columns).map_err(|_| Fault::Snapshot)?;
        frozen_day_indexed(plan, &request, actual, tris, rows, band, start, list,
            plan.all(), FLAG_UPPER | FLAG_LOWER, false, true, false)?;
        let held = day_csr_bytes(band, start, list)?;
        // An immutable borrow after scatter cannot see a dead allocation
        // or the old side of a realloc. Never mint a receipt from shape.
        let bytes = [held, u64::MAX];
        if !request.live() {
            return Err(Fault::Snapshot);
        }
        Ok(Self { request, tris, rows, start, list, bytes, near: columns & super::layout::COL_NEAR != 0 })
    }

    /// Legacy order [held, peak]. A borrow-only peak is unknown (MAX).
    /// For checked billing use the original job's DayCsrCharge::finish.
    pub fn peak_bytes(&self) -> [u64; 2] {
        self.bytes
    }

    pub fn strip(&self, plan: &dirty::Plan, rect: Rect) -> Result<DayStrip<'_>, Fault> {
        let req = &self.request;
        let view = req.view();
        if !req.live() || !req.ticket().same(plan.ticket()) || req.key() != plan.key() {
            return Err(Fault::Snapshot);
        }
        let ids = super::lower::dusk_band(view.grid, self.rows, rect, self.start, self.list)?;
        if plan.all() {
            if rect.x0 != 0 || rect.x1 != view.grid[0] || rect.y0 % self.rows != 0
                || rect.y1 - rect.y0 != self.rows.min(view.grid[1] - rect.y0)
            {
                return Err(Fault::Grid);
            }
        } else {
            // S6 pinned a strictly ordered list. Prove a maximal run
            // without rescanning every other dirty row on each worker.
            let dirty = req.coarse().ok_or(Fault::Snapshot)?;
            let p = rect.pages();
            let cw = view.grid[0] / PAGE_SIDE;
            let first = p.y0 * cw + p.x0;
            let end = p.y0 * cw + p.x1;
            let i = dirty.binary_search(&first).map_err(|_| Fault::Snapshot)?;
            let j = i.checked_add(p.w()).ok_or(Fault::Size)?;
            if rect.y1 - rect.y0 != PAGE_SIDE
                || dirty.get(j - 1) != Some(&(end - 1))
                || (p.x0 != 0 && i != 0 && dirty[i - 1] == first - 1)
                || (p.x1 != cw && dirty.get(j) == Some(&end))
            {
                return Err(Fault::Snapshot);
            }
        }
        if !req.live() {
            return Err(Fault::Snapshot);
        }
        Ok(DayStrip { request: req, tris: self.tris, ids, rect, near: self.near })
    }
}

impl DayStrip<'_> {
    /// Only the entire row band can supply a skip. The owner must still
    /// replace old cells and complete both seals, even on a true result.
    pub fn is_empty(&self) -> Result<bool, Fault> {
        self.request.live().then_some(self.ids.is_empty()).ok_or(Fault::Snapshot)
    }

    /// Output payload, including for a certified empty row passed to S3.
    /// The validated axes are bounded by COARSE_AXIS_MAX * PAGE_SIDE.
    pub fn plane_bytes(&self) -> u64 {
        let p = self.rect.pages();
        8 * self.rect.w() as u64 * self.rect.h() as u64
            + 4 * u64::from(self.near) * p.w() as u64 * p.h() as u64
    }

    pub fn raster(
        self, hi: &mut [f32], lo: &mut [f32], mut all_min: Option<&mut [f32]>,
    ) -> Result<[u64; 2], Fault> {
        let result = (|| {
            let empty = self.is_empty()?;
            if self.near != all_min.is_some() {
                return Err(Fault::Check);
            }
            let view = self.request.view();
            let cost = if empty {
                day_faces(view, self.tris, std::iter::empty(), self.rect,
                    hi, lo, all_min.as_deref_mut(), true)?
            } else if self.request.coarse().is_some() {
                raster_day_segment(view, self.tris, self.ids, self.rect, hi, lo, all_min.as_deref_mut())?
            } else {
                raster_day_indexed(view, self.tris, self.ids, self.rect, hi, lo, all_min.as_deref_mut())?
            };
            self.request.live().then_some(cost).ok_or(Fault::Snapshot)
        })();
        if result.is_err() {
            reject_day(hi, lo, all_min);
        }
        result
    }
}

/// Ordinary full daylight build (both bounds), non-fused, Quad::Off.
/// P2 owns the input tag. S3 Indexed checks the entire CSR once, then
/// lends the original nonempty band. A sparse slice alone cannot prove
/// completeness. Keep both visit counts even when all_min is disabled.
pub fn raster_day_indexed(
    view: &View, tris: &[V], ids: &[u32], rect: Rect,
    hi: &mut [f32], lo: &mut [f32], all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    if rect.x0 != 0 || rect.x1 != view.grid[0] {
        reject_day(hi, lo, all_min);
        return Err(Fault::Grid);
    }
    if ids.is_empty() || ids.len() > tris.len() / 3 {
        reject_day(hi, lo, all_min);
        return Err(Fault::Size);
    }
    day_faces(view, tris, ids.iter().map(|&i| i as usize), rect, hi, lo, all_min, true)
}

/// S3 Indexed has checked the entire partition and projection. Supply
/// the whole nonempty band even for a single narrow S6 repair. Clipping
/// takes place in the existing projected-face kernel, never on vertices.
pub fn raster_day_segment(
    view: &View, tris: &[V], ids: &[u32], rect: Rect,
    hi: &mut [f32], lo: &mut [f32], all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    if !valid_rect(view, rect) || rect.y0.checked_add(PAGE_SIDE) != Some(rect.y1) {
        reject_day(hi, lo, all_min);
        return Err(Fault::Grid);
    }
    if ids.is_empty() || ids.len() > tris.len() / 3 {
        reject_day(hi, lo, all_min);
        return Err(Fault::Size);
    }
    day_faces(view, tris, ids.iter().map(|&i| i as usize), rect, hi, lo, all_min, true)
}

// Only a complete checked source may supply an empty iterator.
fn day_faces<'a>(
    view: &View, tris: &'a [V], ids: impl Iterator<Item = usize>, rect: Rect,
    hi: &mut [f32], lo: &mut [f32], mut all_min: Option<&mut [f32]>, both: bool,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        if light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        if (rect.x0 != 0 || rect.x1 != view.grid[0])
            && rect.y0.checked_add(PAGE_SIDE) != Some(rect.y1)
        {
            return Err(Fault::Grid);
        }
        if tris.is_empty() || tris.len() % 3 != 0 || tris.len() / 3 > u32::MAX as usize
            || lo.len() != hi.len()
        {
            return Err(Fault::Size);
        }
        // Validated CSR or original input order. Neither producer stages
        // points or a per-strip id list. A bad access rejects the strip.
        // On P2's ordinary path the authenticated u32 CSR stays in place.
        // Narrow only the position within the current 65536-face block.
        // A partial last block never borrows vertices of a following AS.
        let mut previous = None;
        let mut block = usize::MAX;
        let mut window: &'a [V] = &[];
        let faces = ids.map(|id| {
            if previous.is_some_and(|last| id <= last) {
                return Err(Fault::Check);
            }
            previous = Some(id);
            let (points, local): (&'a [V], usize) = if DAY_SEGMENTED {
                let next = id / DAY_CHUNK;
                if next != block {
                    let first = next.checked_mul(3 * DAY_CHUNK).ok_or(Fault::Size)?;
                    let tail = tris.get(first..).ok_or(Fault::Check)?;
                    window = &tail[..tail.len().min(3 * DAY_CHUNK)];
                    block = next;
                }
                let off = u16::try_from(id % DAY_CHUNK).map_err(|_| Fault::Size)?;
                (window, usize::from(off))
            } else {
                (tris, id)
            };
            let i = local.checked_mul(3).ok_or(Fault::Size)?;
            points.get(i..i.checked_add(3).ok_or(Fault::Size)?).ok_or(Fault::Check)
        });
        hi.fill(light07::EMPTY[0]);
        lo.fill(light07::EMPTY[1]);
        let cover = if both { Some(&mut *lo) } else { None };
        raster(view, faces, rect, hi, all_min.as_deref_mut(), cover)
    })();
    if result.is_err() {
        reject_day(hi, lo, all_min);
    }
    result
}

/// At most 256 KiB of borrowed float3 triples per callback. This bounds
/// the exposed slice, not the allocation policy of an external producer.
pub const DAY_CHUNK_FACES: usize = 7281;

/// Replay the actual post-fit city AS in primitive order from face zero.
/// A block may be reused as soon as visit returns. No clipping by camera,
/// region, or strip; a producer without full replay must refuse.
pub trait ChunkedCasterSource: Sync {
    fn stream_chunks(
        &self,
        visit: &mut dyn FnMut(dirty::AsStamp, usize, &[V]) -> Result<(), Fault>,
    ) -> Result<dirty::AsStamp, Fault>;
}

/// Initial-build adapter. Neither the callback's input nor the borrowed
/// producer can escape with the result. S6 rechecks the grant on return.
pub fn with_day_source<T>(
    plan: &dirty::Plan, actual: dirty::AsStamp, points: &[V],
    consume: impl FnOnce(&dyn ChunkedCasterSource) -> Result<T, Fault>,
) -> Result<T, Fault> {
    struct Borrowed<'a>(dirty::AsStamp, &'a [V]);
    impl ChunkedCasterSource for Borrowed<'_> {
        fn stream_chunks(
            &self, visit: &mut dyn FnMut(dirty::AsStamp, usize, &[V]) -> Result<(), Fault>,
        ) -> Result<dirty::AsStamp, Fault> {
            for (i, slice) in self.1.chunks(3 * DAY_CHUNK_FACES).enumerate() {
                visit(self.0, i * DAY_CHUNK_FACES, slice)?;
            }
            Ok(self.0)
        }
    }
    if !plan.all() {
        return Err(Fault::Snapshot);
    }
    plan.with_as_points(actual, points, |p| consume(&Borrowed(actual, p)))
        .map_err(|_| Fault::Snapshot)?
}

/// Independent full-stream route, outside the Solar lock and instead of
/// either binning. Replays one whole AS per strip. The caller retains the
/// original grant through Writer completion and charges both visit totals.
#[allow(clippy::too_many_arguments)]
pub fn raster_day_chunks(
    plan: &dirty::Plan, expected: dirty::AsStamp, source: &dyn ChunkedCasterSource,
    rows: u32, flags: u32, rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut all_min: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        let choice = plan.paths().ok_or(Fault::Snapshot)?;
        let path = super::upload::Paths::from_bits(choice.selected).ok_or(Fault::Check)?;
        if !day_indexed_ok(plan.all(), flags, path.fused,
            path.quad == super::upload::Quad::Off, path.day_projection)
        {
            return Err(Fault::Check);
        }
        let req = plan.upload(None).map_err(|_| Fault::Snapshot)?;
        let vertices = expected.vertex_count().map_err(|_| Fault::Size)?;
        let key = req.key();
        let view = req.view();
        if rows == 0 || !req.live() || !expected.matches(key) || !req.ticket().same(plan.ticket())
            || req.coarse().is_some() || req.bin_key(vertices, rows).is_none()
            || dirty::Projection::of(view).ok() != Some(key.inputs.projection)
        {
            return Err(Fault::Snapshot);
        }
        if light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        if !valid_rect(view, rect) || rect.x0 != 0 || rect.x1 != view.grid[0]
            || rect.y0 % rows != 0 || rect.y1 != rect.y0.saturating_add(rows).min(view.grid[1])
        {
            return Err(Fault::Grid);
        }
        if hi.len() != lo.len() {
            return Err(Fault::Size);
        }
        start_raster(view, rect, hi, all_min.as_deref_mut())?;
        hi.fill(light07::EMPTY[0]);
        lo.fill(light07::EMPTY[1]);
        let mut next = 0usize;
        let mut visits = [0, 0];
        let mut failed = None;
        let returned = source.stream_chunks(&mut |stamp, first, points| {
            // A producer ignoring an earlier callback error must not
            // be able to turn a partial reduction into a valid strip.
            if let Some(f) = failed {
                return Err(f);
            }
            let step = (|| {
                if !req.live() || stamp != expected || first != next {
                    return Err(Fault::Snapshot);
                }
                if points.is_empty() || points.len() % 3 != 0 || points.len() > 3 * DAY_CHUNK_FACES {
                    return Err(Fault::Size);
                }
                let end = next.checked_add(points.len() / 3).ok_or(Fault::Size)?;
                if end > expected.triangles {
                    return Err(Fault::Size);
                }
                visits = append_raster(view, points.chunks_exact(3).map(Ok), rect, hi,
                    all_min.as_deref_mut(), Some(&mut *lo), visits)?;
                if !req.live() {
                    return Err(Fault::Snapshot);
                }
                next = end;
                Ok(())
            })();
            failed = step.err();
            step
        });
        if let Some(f) = failed {
            return Err(f);
        }
        if returned? != expected || next != expected.triangles || !req.live() {
            return Err(Fault::Snapshot);
        }
        Ok(visits)
    })();
    if result.is_err() {
        reject_day(hi, lo, all_min);
    }
    result
}

/// Build a private strip. The caller must sum the returned counts across
/// strips with checked_add and discard the candidate on any failure.
pub fn upper(view: &View, tris: &[V], rect: Rect, hi: &mut [f32]) -> Option<u64> {
    build(view, tris, rect, hi, None)
}

/// Optional independent all-caster floor for S5. Coarse row-major strip,
/// absent (+inf) and failed (-inf) are both unusable. Never derive from lo.
pub fn upper_with_min(
    view: &View,
    tris: &[V],
    rect: Rect,
    hi: &mut [f32],
    all_min: &mut [f32],
) -> Option<u64> {
    build(view, tris, rect, hi, Some(all_min))
}

fn build(
    view: &View,
    tris: &[V],
    rect: Rect,
    hi: &mut [f32],
    mut floor: Option<&mut [f32]>,
) -> Option<u64> {
    let result = if tris.is_empty() || tris.len() % 3 != 0
        || !hi.iter().all(|&z| z == light07::EMPTY[0])
    {
        None
    } else {
        raster(view, tris.chunks_exact(3).map(Ok), rect, hi, floor.as_deref_mut(), None)
            .ok().map(|v| v[0])
    };
    if result.is_none() {
        hi.fill(light07::UNKNOWN[0]);
        if let Some(m) = floor {
            m.fill(f32::NEG_INFINITY);
        }
    }
    result
}

// All producers initialise once per strip, never once per input chunk.
fn start_raster(
    view: &View,
    rect: Rect,
    hi: &[f32],
    floor: Option<&mut [f32]>,
) -> Result<(), Fault> {
    if !supported(view) || !valid_rect(view, rect) {
        return Err(Fault::Grid);
    }
    if hi.len() != rect.w().checked_mul(rect.h()).ok_or(Fault::Size)? {
        return Err(Fault::Size);
    }
    let pages = rect.pages();
    if let Some(m) = floor {
        if m.len() != pages.w().checked_mul(pages.h()).ok_or(Fault::Size)? {
            return Err(Fault::Size);
        }
        m.fill(f32::INFINITY);
    }
    Ok(())
}

fn raster<'a>(
    view: &View,
    faces: impl Iterator<Item = Result<&'a [V], Fault>>,
    rect: Rect,
    hi: &mut [f32],
    mut floor: Option<&mut [f32]>,
    cover: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    start_raster(view, rect, hi, floor.as_deref_mut())?;
    append_raster(view, faces, rect, hi, floor, cover, [0, 0])
}

fn append_raster<'a>(
    view: &View,
    faces: impl Iterator<Item = Result<&'a [V], Fault>>,
    rect: Rect,
    hi: &mut [f32],
    mut floor: Option<&mut [f32]>,
    mut cover: Option<&mut [f32]>,
    prior: [u64; 2],
) -> Result<[u64; 2], Fault> {
    let pages = rect.pages();
    let rx = light07::PAD / view.dx;
    let ry = light07::PAD / view.dy;
    let [mut visits, mut lower_visits] = prior;
    for points in faces {
        let t = points?;
        let face = ProjectedFace::project(view, [t[0], t[1], t[2]]).ok_or(Fault::NonFinite)?;
        let Some(span) = face.span(view, rect) else {
            continue;
        };
        let area = (span.w() as u64).checked_mul(span.h() as u64).ok_or(Fault::Size)?;
        visits = visits.checked_add(area).ok_or(Fault::Size)?;
        if visits > MAX_VISITS {
            return Err(Fault::Budget);
        }
        // BEFORE any SAT or full-cover test. Include the entire expanded
        // footprint, even a caster that has no usable cover witness.
        if let Some(m) = floor.as_deref_mut() {
            let touched = span.pages();
            let lower = face.all_min();
            if !light07::zok(lower) {
                return Err(Fault::NonFinite);
            }
            for j in touched.y0..touched.y1 {
                let base = (j - pages.y0) as usize * pages.w() + (touched.x0 - pages.x0) as usize;
                for entry in &mut m[base..base + touched.w()] {
                    *entry = lower.min(*entry);
                }
            }
        }
        let top = Upper::from_face(&face);
        for j in span.y0..span.y1 {
            let base = (j - rect.y0) as usize * rect.w() + (span.x0 - rect.x0) as usize;
            let row = &mut hi[base..base + span.w()];
            let bottom = f64::from(j) - ry;
            let end = f64::from(j + 1) + ry;
            for (i, cell) in (span.x0..span.x1).zip(row) {
                let lo = [f64::from(i) - rx, bottom];
                let hi = [f64::from(i + 1) + rx, end];
                if let Some(z) = top.upper(lo, hi) {
                    if !light07::zok(z) {
                        return Err(Fault::NonFinite);
                    }
                    *cell = (*cell).max(z);
                }
            }
        }
        // S2's independent inset and strict edge test need the original
        // padded cell, never the AABB clipped by Upper. The face is still
        // on the stack, so the lower pass needs no second AS read.
        let Some(dst) = cover.as_deref_mut() else { continue };
        let witness = super::lower::Lower::from_face(&face);
        let Some(inner) = witness.span(view, rect) else { continue };
        if inner.x0 < span.x0 || inner.x1 > span.x1 || inner.y0 < span.y0 || inner.y1 > span.y1 {
            return Err(Fault::Check);
        }
        let area = (inner.w() as u64).checked_mul(inner.h() as u64).ok_or(Fault::Size)?;
        lower_visits = lower_visits.checked_add(area).ok_or(Fault::Size)?;
        if lower_visits > MAX_VISITS {
            return Err(Fault::Budget);
        }
        for y in inner.y0..inner.y1 {
            let base = (y - rect.y0) as usize * rect.w();
            let bottom = f64::from(y) - ry;
            let top = f64::from(y + 1) + ry;
            for x in inner.x0..inner.x1 {
                let a = [f64::from(x) - rx, bottom];
                let b = [f64::from(x + 1) + rx, top];
                if let Some(z) = witness.lower(a, b) {
                    let k = base + (x - rect.x0) as usize;
                    if !light07::zok(z) || hi[k] == light07::EMPTY[0] || z > hi[k] {
                        return Err(Fault::Check);
                    }
                    dst[k] = dst[k].max(z);
                }
            }
        }
    }
    Ok([visits, lower_visits])
}

/// Day CPU counterpart of S4's fast path. S6 must first approve a single
/// frame and the owner must supply its matching DIR entry for this p. A
/// false return never permits using stale blocks or an older scene.
#[inline]
pub fn coarse_lit(
    key: &light07::LightKey,
    frame: &light07::FrameGen,
    p: V,
    entry: Option<Coarse>,
) -> bool {
    light07::route(frame) == light07::Route::Table
        && day_ready(key, frame)
        && entry_lit(frame, p, entry)
}

#[inline]
fn day_ready(key: &light07::LightKey, frame: &light07::FrameGen) -> bool {
    // route / route_scene already checked the actual binding, core, lights
    // (where provided), ticket, optics and sun.w before profile selection.
    light07::guard_build(frame.sun).is_ok()
        && light07::day_of(frame.sun) == Some(true)
        // route already rejected non-positive and non-normal sun.w.
        // C02 requires the blocks field to agree with the ray profile.
        && frame.sun_w.to_bits() > light07::HALF_BITS
        && key.snapshot == frame.dir_snapshot
        && key.epoch == frame.dir_epoch
        && key.sun == frame.sun.map(f32::to_bits)
}

#[inline]
fn entry_lit(
    frame: &light07::FrameGen,
    p: V,
    entry: Option<Coarse>,
) -> bool {
    let Some(e) = entry else {
        return false;
    };
    // This entry is usable even with a zero-capacity fine pool. Binding
    // and capacity checks stay with S6, including the real buffer lengths.
    let state = e.state();
    if e.page > PAGE_MASK || (e.page == 0) != (e.code() == 0)
        || (state == State::Empty && e.page != 0)
    {
        return false;
    }
    // Respect town_sun's receiver boundary, never use it to trim casters.
    // The caller still owns the original distance and 64 m blocks gates.
    if !(p[0].abs() < 24576.0 && p[2].abs() < 24576.0) {
        return false;
    }
    let o = light07::origin(p);
    if !o.iter().copied().all(light07::in_domain) {
        return false;
    }
    // Only the explicit Upper state permits -inf in the metadata. Never
    // send it through a fine-cell classifier or replace it with EMPTY.
    let z = light07::proj(o, frame.sun);
    light07::classify_coarse(state as u32, e.hi, e.lo, z) == light07::Cert::Lit
}

/// Entry for callers with the full pass list and moving-light generation.
/// Keep HoldPrevious distinct from an ordinary lookup miss, even if there
/// is no usable entry. S6 still owns the seven-part grant and DIR checks.
pub fn scene_lit(
    key: &light07::LightKey,
    frame: &light07::FrameGen,
    scene: &light07::SceneExtra<'_>,
    p: V,
    entry: Option<Coarse>,
) -> Result<bool, light07::Route> {
    let route = light07::route_scene(frame, scene);
    if route != light07::Route::Table {
        return Err(route);
    }
    // A real receiver is being queried, so it must have a recorded pass.
    if scene.passes.is_empty() || !day_ready(key, frame) {
        return Err(light07::Route::Original);
    }
    Ok(entry_lit(frame, p, entry))
}
