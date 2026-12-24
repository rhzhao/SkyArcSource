//! R02 07/S1 R7. Conservative city caster depth in the SS07 sun basis.
//! Cell coordinates are in fine cells, depth in metres. Both levels use
//! the very same projected vertices (including off-screen geometry).
use super::layout::{
    Coarse, DirBuf, Dirty, Fault, PoolBuf, Rect, State, Ticket, View,
    COARSE_AXIS_MAX, FLAG_UPPER, PAGE_SIDE, V,
};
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
        let v = &self.view;
        let (lo, hi) = bounds(&project_points(v, tri)?)?;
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
// Allocate blocks on demand. Pre-reserve the block directory so growth
// cannot temporarily duplicate a large array behind the caller's budget.
const CACHE_BLOCK: usize = 256;
const NO_LINK: u32 = u32::MAX;

fn day_storage<T>(n: usize, left: &mut usize) -> Result<Vec<T>, Fault> {
    let bytes = std::mem::size_of::<T>();
    if n.checked_mul(bytes).ok_or(Fault::Budget)? > *left {
        return Err(Fault::Budget);
    }
    let mut v = Vec::new();
    v.try_reserve_exact(n).map_err(|_| Fault::Budget)?;
    let used = v.capacity().checked_mul(bytes).ok_or(Fault::Budget)?;
    *left = (*left).checked_sub(used).ok_or(Fault::Budget)?;
    Ok(v)
}

struct DayCache<T> {
    blocks: Vec<Vec<T>>,
    len: usize,
    limit: usize,
}

impl<T> DayCache<T> {
    fn new(max: usize, left: &mut usize) -> Result<Self, Fault> {
        let limit = max.min(*left / std::mem::size_of::<T>()).min(NO_LINK as usize);
        let blocks = day_storage(limit.div_ceil(CACHE_BLOCK), left)?;
        Ok(Self { blocks, len: 0, limit })
    }

    fn push(&mut self, value: T, left: &mut usize) -> Result<u32, Fault> {
        let i = self.len;
        if i >= self.limit {
            return Err(Fault::Budget);
        }
        if i % CACHE_BLOCK == 0 {
            let count = CACHE_BLOCK.min(self.limit - i);
            self.blocks.push(day_storage(count, left)?);
        }
        self.blocks[i / CACHE_BLOCK].push(value);
        self.len += 1;
        Ok(i as u32)
    }

    // Predict BOTH reservations before opting a face into the fine cache.
    // An actual allocation failure after admission still aborts the job.
    fn next_bytes(&self) -> usize {
        if self.len >= self.limit {
            usize::MAX
        } else if self.len % CACHE_BLOCK == 0 {
            CACHE_BLOCK.min(self.limit - self.len) * std::mem::size_of::<T>()
        } else {
            0
        }
    }

    fn get_mut(&mut self, id: u32) -> Result<&mut T, Fault> {
        let i = id as usize;
        self.blocks.get_mut(i / CACHE_BLOCK)
            .and_then(|b| b.get_mut(i % CACHE_BLOCK))
            .ok_or(Fault::Check)
    }

    #[inline]
    fn get(&self, id: u32) -> Result<&T, Fault> {
        let i = id as usize;
        self.blocks.get(i / CACHE_BLOCK)
            .and_then(|b| b.get(i % CACHE_BLOCK))
            .ok_or(Fault::Check)
    }
}

#[derive(Clone, Copy)]
struct DayLink {
    face: u32,
    next: u32,
}

#[derive(Clone, Copy)]
struct DayTile {
    hi: f32,
    // A constant contribution to the upper envelope, never a lower
    // bound, a cover witness, an allMin value, or a visibility decision.
    uniform_hi: f32,
    head: u32,
    tail: u32,
    all_min: f32,
    visits: u32,
    refs: u32,
    empty_run: u16,
    // Scheduling hint from the outer spans. Never exported as ABI row bits.
    touched_rows: u8,
}

impl DayTile {
    const EMPTY: Self = Self {
        hi: light07::EMPTY[0], uniform_hi: light07::EMPTY[0], head: NO_LINK,
        tail: NO_LINK, all_min: f32::INFINITY, visits: 0, refs: 0,
        empty_run: 0, touched_rows: 0,
    };

    // Withdraw ALL detail for this tile, including any earlier links. The
    // complete ceiling is safe in every subcell. Later taller casters still
    // participate; no missing triangle can ever be interpreted as a hole.
    fn coarse_only(&mut self) {
        self.uniform_hi = self.hi;
        self.head = NO_LINK;
        self.tail = NO_LINK;
        self.visits = 0;
        self.refs = 0;
        self.touched_rows = u8::MAX;
    }

    fn entry(self) -> Result<Coarse, Fault> {
        if (self.head == NO_LINK) != (self.tail == NO_LINK)
            || (self.head == NO_LINK) != (self.refs == 0)
            || (self.refs == 0) != (self.visits == 0)
        {
            return Err(Fault::Check);
        }
        if self.hi == light07::EMPTY[0] && self.head == NO_LINK
            && self.uniform_hi == light07::EMPTY[0]
        {
            return Ok(Coarse {
                hi: self.hi, lo: light07::EMPTY[1], page: 0, seal: State::Empty as u32,
            });
        }
        if !light07::zok(self.hi) || self.uniform_hi > self.hi
            || !light07::zok(self.all_min) || self.all_min > self.hi
            || (self.uniform_hi != light07::EMPTY[0] && !light07::zok(self.uniform_hi))
            || (self.head == NO_LINK && self.uniform_hi != self.hi)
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

/// One private, complete daylight upper envelope, immutable after build.
/// The only public constructor consumes the entire final point stream.
pub struct DayProjection {
    view: View,
    ticket: Ticket,
    tiles: Vec<DayTile>,
    triangles: DayCache<[Point; 3]>,
    links: DayCache<DayLink>,
    bytes: usize,
}

impl DayProjection {
    pub fn scratch_bytes(&self) -> usize {
        self.bytes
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
        if !ticket.live() || !live() {
            return Err(Fault::Snapshot);
        }
        if !supported(view) || light07::day_of(view.s) != Some(true) {
            return Err(Fault::Sun);
        }
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Fault::Size);
        }
        let [w, h] = view.grid;
        let whole = Rect { x0: 0, y0: 0, x1: w, y1: h };
        let pages = whole.pages();
        let n = pages.w().checked_mul(pages.h()).ok_or(Fault::Size)?;
        let mut left = scratch_bytes;
        let mut tiles = day_storage(n, &mut left)?;
        tiles.resize(n, DayTile::EMPTY);
        let count = tris.len() / 3;
        let mut triangles = DayCache::new(count.min(MAX_VISITS as usize), &mut left)?;
        let max_links = count.saturating_mul(n).min(MAX_VISITS as usize);
        let mut links = DayCache::<DayLink>::new(max_links, &mut left)?;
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
            // Each axis is bounded by COARSE_AXIS_MAX. Count even rejected
            // intersections, and keep the fine charges separate.
            visits += p.w() as u64 * p.h() as u64;
            if visits > MAX_VISITS {
                return Err(Fault::Budget);
            }
            let upper = Upper::from_face(&face);
            let all_min = face.all_min();
            if !light07::zok(all_min) {
                return Err(Fault::NonFinite);
            }
            let mut stored = None;
            for y in p.y0..p.y1 {
                if p.h() > 1 && !live() {
                    return Err(Fault::Snapshot);
                }
                let base = y as usize * pages.w();
                let bottom = f64::from(y * PAGE_SIDE) - ry;
                let top = f64::from((y + 1) * PAGE_SIDE) + ry;
                for x in p.x0..p.x1 {
                    let tile = &mut tiles[base + x as usize];
                    // S5 requires the minimum over ALL expanded spans,
                    // including faces later rejected by edge separation.
                    tile.all_min = tile.all_min.min(all_min);
                    let a = [f64::from(x * PAGE_SIDE) - rx, bottom];
                    let b = [f64::from((x + 1) * PAGE_SIDE) + rx, top];
                    let Some(z) = upper.upper(a, b) else { continue };
                    if !light07::zok(z) {
                        return Err(Fault::NonFinite);
                    }
                    if z <= tile.uniform_hi {
                        continue;
                    }
                    tile.hi = tile.hi.max(z);
                    if upper.constant_top(a, b) {
                        tile.uniform_hi = z;
                        tile.touched_rows = u8::MAX;
                        if z >= tile.hi {
                            // Every prior contribution is bounded by z.
                            // Other tiles can still reference those faces.
                            tile.coarse_only();
                        }
                        continue;
                    }
                    let extra = if stored.is_some() { 0 } else { triangles.next_bytes() };
                    if extra.saturating_add(links.next_bytes()) > left {
                        // Planned coarse-only admission, not a failed or
                        // truncated write. Finish the entire AS traversal.
                        tile.coarse_only();
                        continue;
                    }
                    let id = match stored {
                        Some(id) => id,
                        None => {
                            let id = triangles.push(face.tri, &mut left)?;
                            stored = Some(id);
                            id
                        }
                    };
                    // Append, never prepend: each tile sees the retained
                    // primitives in final AS order regardless of strip order.
                    let link = links.push(DayLink { face: id, next: NO_LINK }, &mut left)?;
                    if tile.tail == NO_LINK {
                        tile.head = link;
                    } else {
                        links.get_mut(tile.tail)?.next = link;
                    }
                    tile.tail = link;
                    tile.refs += 1;
                    let x0 = x * PAGE_SIDE;
                    let y0 = y * PAGE_SIDE;
                    let nx = span.x1.min(x0 + PAGE_SIDE) - span.x0.max(x0);
                    let first = span.y0.max(y0) - y0;
                    let ny = span.y1.min(y0 + PAGE_SIDE) - y0 - first;
                    tile.visits = tile.visits.saturating_add(nx * ny);
                    tile.touched_rows |= (((1u16 << ny) - 1) << first) as u8;
                }
            }
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        let mut cache = Self {
            view: *view, ticket, tiles, triangles, links, bytes: scratch_bytes - left,
        };
        cache.plan_detail(MAX_VISITS - visits, scratch_bytes, &live)?;
        Ok((cache, [visits, 0]))
    }

    // Freeze decisions before sharing with the P2 workers. A link fetch and
    // its projected vertices count once per tile, even on a cache hit. The
    // caller's scratch limit doubles as a logical payload-read budget for
    // refinement. S3 still charges actual visits against the full direction.
    fn plan_detail(
        &mut self, mut visits: u64, bytes: usize, live: &impl Fn() -> bool,
    ) -> Result<(), Fault> {
        let width = (self.view.grid[0] / PAGE_SIDE) as usize;
        let height = (self.view.grid[1] / PAGE_SIDE) as usize;
        let fetch = std::mem::size_of::<DayLink>() + std::mem::size_of::<[Point; 3]>();
        let mut reads = (bytes / fetch) as u64;
        let mut demand = 0u64;
        let mut links = 0u64;
        let mut active = 0u64;
        for row in self.tiles.chunks_exact_mut(width) {
            if !live() {
                return Err(Fault::Snapshot);
            }
            let mut run = 0u16;
            for tile in row.iter_mut().rev() {
                let e = tile.entry()?;
                // Only a completed row of explicit Empty records may be
                // skipped in bulk. Occupied Upper depends on receiver z.
                run = if e.state() == State::Empty { run + 1 } else { 0 };
                tile.empty_run = run;
                if tile.head != NO_LINK {
                    demand += u64::from(tile.visits);
                    links += u64::from(tile.refs);
                    active += 1;
                }
            }
        }
        if demand <= visits && links <= reads {
            return if live() { Ok(()) } else { Err(Fault::Snapshot) };
        }

        // Use the current projection only. Fixed 4x4 work groups match the
        // S3 four-page run width. Give each group a share by active cells,
        // returning unused visits and reads to the rest of the direction.
        const SIDE: usize = 4;
        for y0 in (0..height).step_by(SIDE) {
            if !live() {
                return Err(Fault::Snapshot);
            }
            for x0 in (0..width).step_by(SIDE) {
                let mut rows = [0usize; SIDE];
                let mut cols = [0usize; SIDE];
                let mut ids = [0usize; SIDE * SIDE];
                let mut n = 0;
                for y in y0..(y0 + SIDE).min(height) {
                    for x in x0..(x0 + SIDE).min(width) {
                        let ci = y * width + x;
                        if self.tiles[ci].head != NO_LINK {
                            rows[y - y0] += 1;
                            cols[x - x0] += 1;
                            ids[n] = ci;
                            n += 1;
                        }
                    }
                }
                if n == 0 {
                    continue;
                }
                let share = |budget: u64| budget * n as u64 / active;
                let mut cells_left = share(visits);
                let mut reads_left = share(reads);
                active -= n as u64;
                let concentration = |axis: [usize; SIDE]| axis.iter().map(|&k| k * k).sum::<usize>();
                let horizontal = concentration(rows);
                let vertical = concentration(cols);
                // Only the admission order changes. Dense crossings favor
                // mixed pages with more untouched rows, then cheaper spans.
                // On narrow projected strips prefer the most populated lane
                // along the current long axis. The global id breaks ties.
                ids[..n].sort_unstable_by_key(|&ci| {
                    if horizontal == vertical {
                        let t = &self.tiles[ci];
                        (t.touched_rows.count_ones() as usize, t.visits as usize, ci)
                    } else if horizontal > vertical {
                        let lane = ci / width - y0;
                        (SIDE - rows[lane], lane, ci)
                    } else {
                        let lane = ci % width - x0;
                        (SIDE - cols[lane], lane, ci)
                    }
                });
                for &ci in &ids[..n] {
                    let t = &mut self.tiles[ci];
                    let cost = u64::from(t.visits);
                    let loads = u64::from(t.refs);
                    if cost > cells_left || loads > reads_left {
                        t.coarse_only();
                    } else {
                        cells_left -= cost;
                        reads_left -= loads;
                        visits -= cost;
                        reads -= loads;
                    }
                }
            }
        }
        if !live() {
            return Err(Fault::Snapshot);
        }
        Ok(())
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
            let stride = (view.grid[0] / PAGE_SIDE) as usize;
            for (y, row) in (p.y0..p.y1).zip(out.chunks_exact_mut(p.w())) {
                if !live() {
                    return Err(Fault::Snapshot);
                }
                let at = y as usize * stride + p.x0 as usize;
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

    /// R6 call site. The optional callback may decline additional pages.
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
        self.write_strip(view, ticket, rect, hi, lo, None, refine, live)
    }

    /// P2 Job::run hands the result to S3 Whole or Direct, single or runs.
    /// No witness is supplied for LOWER. NEAR has an independent allMin.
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
        self.write_strip(view, ticket, rect, hi, lo, all_min, |_, _| true, live)
    }

    fn write_strip(
        &self,
        view: &View,
        ticket: Ticket,
        rect: Rect,
        hi: &mut [f32],
        lo: &mut [f32],
        mut all_min: Option<&mut [f32]>,
        mut refine: impl FnMut(u32, Coarse) -> bool,
        live: impl Fn() -> bool,
    ) -> Result<[u64; 2], Fault> {
        let result = (|| {
            let p = self.region(view, ticket, rect)?;
            if hi.len() != rect.w() * rect.h() || lo.len() != hi.len()
                || all_min.as_ref().is_some_and(|m| m.len() != p.w() * p.h())
            {
                return Err(Fault::Size);
            }
            if !live() {
                return Err(Fault::Snapshot);
            }
            hi.fill(light07::EMPTY[0]);
            lo.fill(light07::EMPTY[1]);
            let stride = view.grid[0] / PAGE_SIDE;
            let mut visits = 0u64;
            for y in p.y0..p.y1 {
                if !live() {
                    return Err(Fault::Snapshot);
                }
                if let Some(m) = all_min.as_deref_mut() {
                    let at = (y - p.y0) as usize * p.w();
                    let src = (y * stride + p.x0) as usize;
                    for (dst, t) in m[at..at + p.w()].iter_mut().zip(&self.tiles[src..src + p.w()]) {
                        *dst = t.all_min;
                    }
                }
                let mut x = p.x0;
                while x < p.x1 {
                    let ci = y * stride + x;
                    let tile = self.tiles[ci as usize];
                    if tile.empty_run != 0 {
                        // hi/lo already carry both finite EMPTY markers.
                        x += u32::from(tile.empty_run).min(p.x1 - x);
                        continue;
                    }
                    let e = tile.entry()?;
                    let x0 = x * PAGE_SIDE;
                    x += 1;
                    let y0 = y * PAGE_SIDE;
                    let cell = Rect { x0, y0, x1: x0 + PAGE_SIDE, y1: y0 + PAGE_SIDE };
                    let detail = tile.head != NO_LINK && refine(ci, e);
                    // A declined page is still occupied. Replicating the
                    // conservative ceiling cannot assert a new empty cell.
                    let init = if detail { tile.uniform_hi } else { e.hi };
                    if init != light07::EMPTY[0] {
                        for j in y0..cell.y1 {
                            let at = (j - rect.y0) as usize * rect.w() + (x0 - rect.x0) as usize;
                            hi[at..at + PAGE_SIDE as usize].fill(init);
                        }
                    }
                    if detail {
                        let before = visits;
                        self.refine_tile(tile, cell, rect, hi, &mut visits, &live)?;
                        if visits - before != u64::from(tile.visits) {
                            return Err(Fault::Check);
                        }
                    }
                }
            }
            if !live() {
                return Err(Fault::Snapshot);
            }
            Ok([visits, 0])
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

    fn refine_tile(
        &self,
        tile: DayTile,
        cell: Rect,
        rect: Rect,
        hi: &mut [f32],
        visits: &mut u64,
        live: &impl Fn() -> bool,
    ) -> Result<(), Fault> {
        let view = &self.view;
        let rx = light07::PAD / view.dx;
        let ry = light07::PAD / view.dy;
        let mut id = tile.head;
        let mut walked = 0usize;
        while id != NO_LINK {
            if walked % 256 == 0 && !live() {
                return Err(Fault::Snapshot);
            }
            let link = self.links.get(id)?;
            if (link.next != NO_LINK && link.next <= id)
                || (link.next == NO_LINK) != (id == tile.tail)
                || walked >= tile.refs as usize
            {
                return Err(Fault::Check);
            }
            id = link.next;
            walked += 1;
            // Reconstruct coefficients from the exact cached f64 vertices.
            // No world transform, dot with the view or vertex rounding here.
            let face = ProjectedFace::new(*self.triangles.get(link.face)?)
                .ok_or(Fault::NonFinite)?;
            let span = face.span(view, cell).ok_or(Fault::Check)?;
            *visits += span.w() as u64 * span.h() as u64;
            if *visits > MAX_VISITS {
                return Err(Fault::Budget);
            }
            let upper = Upper::from_face(&face);
            for y in span.y0..span.y1 {
                let base = (y - rect.y0) as usize * rect.w() + (span.x0 - rect.x0) as usize;
                let bottom = f64::from(y) - ry;
                let top = f64::from(y + 1) + ry;
                for (x, dst) in (span.x0..span.x1).zip(&mut hi[base..base + span.w()]) {
                    let a = [f64::from(x) - rx, bottom];
                    let b = [f64::from(x + 1) + rx, top];
                    if let Some(z) = upper.upper(a, b) {
                        if !light07::zok(z) {
                            return Err(Fault::NonFinite);
                        }
                        // Keep the original fine solver's outward result,
                        // including its full vertex ceiling on grazing edges.
                        *dst = (*dst).max(z);
                    }
                }
            }
        }
        if walked != tile.refs as usize {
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
        if !ticket.live() || !live() || light07::day_of(view.s) != Some(true)
            || tris.is_empty() || tris.len() % 3 != 0
        {
            return None;
        }
        let grid = BinGrid::new(view, strip_rows)?;
        let bands = view.grid[1].div_ceil(strip_rows) as usize;
        let count = tris.len() / 3;
        // Every array element occupies four bytes. Budget before allocating,
        // then account for any extra capacity returned by the allocator.
        let room = scratch_bytes / 4;
        if count > u32::MAX as usize || count.checked_add(bands + 1)? > room {
            return None;
        }
        let mut words = Vec::new();
        let mut offsets = Vec::new();
        words.try_reserve_exact(count).ok()?;
        offsets.try_reserve_exact(bands + 1).ok()?;
        offsets.resize(bands + 1, 0u32);
        let limit = room.checked_sub(words.capacity())?.checked_sub(offsets.capacity())?;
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
        let mut ids = Vec::new();
        ids.try_reserve_exact(refs).ok()?;
        if ids.capacity() > limit {
            return None;
        }
        ids.resize(refs, u32::MAX);
        for (i, &word) in words.iter().enumerate().rev() {
            if i % 256 == 0 && !live() {
                return None;
            }
            let [first, last] = grid.packed_bands(word)?;
            for band in first..=last {
                let cursor = &mut offsets[usize::from(band)];
                *cursor = cursor.checked_sub(1)?;
                *ids.get_mut(*cursor as usize)? = i as u32;
            }
        }
        if offsets[0] != 0 || !live() {
            return None;
        }
        Some(Self { ticket, grid, tris, words, offsets, ids })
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
    let result = raster(view, tris, rect, hi, floor.as_deref_mut());
    if result.is_none() {
        hi.fill(light07::UNKNOWN[0]);
        if let Some(m) = floor {
            m.fill(f32::NEG_INFINITY);
        }
    }
    result
}

fn raster(
    view: &View,
    tris: &[V],
    rect: Rect,
    hi: &mut [f32],
    mut floor: Option<&mut [f32]>,
) -> Option<u64> {
    if !supported(view)
        || !valid_rect(view, rect)
        || tris.is_empty()
        || tris.len() % 3 != 0
        || hi.len() != rect.w().checked_mul(rect.h())?
        || !hi.iter().all(|&z| z == light07::EMPTY[0])
    {
        return None;
    }
    let pages = rect.pages();
    if let Some(m) = floor.as_deref_mut() {
        if m.len() != pages.w().checked_mul(pages.h())? {
            return None;
        }
        m.fill(f32::INFINITY);
    }
    let rx = light07::PAD / view.dx;
    let ry = light07::PAD / view.dy;
    let mut visits = 0u64;
    for t in tris.chunks_exact(3) {
        let face = ProjectedFace::project(view, [t[0], t[1], t[2]])?;
        let Some(span) = face.span(view, rect) else {
            continue;
        };
        visits = visits.checked_add((span.w() as u64).checked_mul(span.h() as u64)?)?;
        if visits > MAX_VISITS {
            return None;
        }
        // BEFORE any SAT or full-cover test. Include the entire expanded
        // footprint, even a caster that has no usable cover witness.
        if let Some(m) = floor.as_deref_mut() {
            let touched = span.pages();
            let lower = face.all_min();
            if !light07::zok(lower) {
                return None;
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
                        return None;
                    }
                    *cell = (*cell).max(z);
                }
            }
        }
    }
    Some(visits)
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
    if (e.page == 0) != (e.code() == 0) || (state == State::Empty && e.page != 0) {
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
