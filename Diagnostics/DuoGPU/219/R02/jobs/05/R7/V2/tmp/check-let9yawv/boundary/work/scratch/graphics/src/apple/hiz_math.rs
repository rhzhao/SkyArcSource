//! CPU half of the VO observation protocol. No dependency on the renderer.
#[derive(Clone, Copy, Debug)]
pub struct Query {
    pub bounds: [f32; 6],
    pub opaque_static: bool,
    pub generation: u64, // zero invalidates the entire observation
}

#[repr(C, align(16))]
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Row {
    pub stamp: [u32; 4],
    pub meta: [u32; 4],
    pub z: [f32; 4],
}
const _: () = assert!(std::mem::size_of::<Row>() == 48);

pub const CANDIDATE: u32 = 1;
const UNTRUSTED: u32 = 2;
const CLIPPED: u32 = 3;
const EDGE: u32 = 4;
const HOLE: u32 = 5;
const NOT_SEPARATED: u32 = 6;
pub const MAX_QUERIES: usize = 262_144;
const MAX_DIM: u32 = 8192;

// A target may have a glass *appearance*: the frozen facade pipeline is
// opaque, unblended, no discard/depth output. This does not make it a
// blocker. Keep wet, ground, ribbons and unknown encodings for R2.
pub fn target(part: f32, material: f32) -> bool {
    part == 3.5
        && material.fract() == 0.
        && (0.0..=67.).contains(&material)
        && !matches!(material as i32,24..=28|31|46|48|50..=52|65..=67)
}

#[derive(Default)]
pub struct Targets219 {
    generation: u64,
    triangles: u32,
    odd_short_page: bool,
    blocked: Vec<u64>,
}
impl Targets219 {
    pub fn build(
        generation: u64,
        len: usize,
        odd_short_page: bool,
        mut eligible: impl FnMut(usize) -> bool,
    ) -> Self {
        if generation == 0 || len == 0 || len % 3 != 0 || len > u32::MAX as usize {
            return Self::default();
        }
        let triangles = (len / 3) as u32;
        // No per-triangle storage or material scan for a fully vetoed page.
        if odd_short_page {
            return Self {
                generation,
                triangles,
                odd_short_page,
                blocked: Vec::new(),
            };
        }
        let mut blocked = Vec::new();
        let words = triangles.div_ceil(64) as usize;
        if blocked.try_reserve_exact(words).is_err() {
            return Self::default();
        }
        blocked.resize(words, 0_u64);
        for i in 0..triangles as usize {
            if !eligible(i) {
                blocked[i / 64] |= 1_u64 << (i % 64);
            }
        }
        Self {
            generation,
            triangles,
            odd_short_page,
            blocked,
        }
    }
    pub fn matches(&self, generation: u64, len: u32) -> bool {
        generation != 0
            && generation == self.generation
            && self.triangles.checked_mul(3) == Some(len)
            && self.blocked.len()
                == if self.odd_short_page {
                    0
                } else {
                    self.triangles.div_ceil(64) as usize
                }
    }
    // A wider VO copy repairs diagnostic offsets, never main eligibility.
    // Mark the entire short page as retained even for aligned subranges.
    pub fn widths_valid(&self, widths: [u32; 2]) -> bool {
        matches!(
            (self.odd_short_page, widths),
            (true, [2, 4]) | (false, [2, 2] | [4, 4])
        )
    }
    pub fn query(
        &self,
        generation: u64,
        len: u32,
        widths: [u32; 2],
        first: u32,
        count: u32,
        bounds: [f32; 6],
    ) -> Query {
        let mut q = Query {
            bounds,
            opaque_static: false,
            generation: 0,
        };
        if !self.matches(generation, len)
            || first % 3 != 0
            || count == 0
            || count % 3 != 0
            || !self.widths_valid(widths)
            || (widths[1] == 2 && first % 2 != 0)
            || first.checked_add(count).is_none_or(|end| end > len)
        {
            return q;
        }
        q.generation = generation;
        if self.odd_short_page {
            return q;
        }
        let start = first / 3;
        let last = (first + count) / 3 - 1;
        for word in start / 64..=last / 64 {
            let lo = if word == start / 64 { start % 64 } else { 0 };
            let hi = if word == last / 64 { last % 64 } else { 63 };
            let mask = (!0u64 << lo) & (!0u64 >> (63 - hi));
            if self.blocked[word as usize] & mask != 0 {
                return q;
            }
        }
        q.opaque_static = true;
        q
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Level {
    pub width: u32,
    pub height: u32,
    pub offset: u32,
}

pub struct Layout {
    pub size: [u32; 2],
    pub levels: Vec<Level>,
    pub words: u32,
}

impl Layout {
    pub fn new(size: [u32; 2]) -> Option<Self> {
        let [mut width, mut height] = size;
        // Bound temporary allocations, 32-bit device addressing and shifts.
        if !size.iter().all(|n| (1..=MAX_DIM).contains(n)) || width * height > 8_388_608 {
            return None;
        }
        let mut levels = Vec::new();
        let mut words = 0;
        loop {
            width = width.div_ceil(2);
            height = height.div_ceil(2);
            levels.push(Level {
                width,
                height,
                offset: words,
            });
            words += width * height;
            if width <= 4 && height <= 4 {
                break;
            }
        }
        Some(Self {
            size,
            levels,
            words,
        })
    }

    // Sent as constant memory independently of the per-slot address.
    pub fn descriptors(&self) -> [[u32; 4]; 13] {
        let mut table = [[0; 4]; 13];
        for (i, l) in self.levels.iter().enumerate() {
            table[i] = [l.width, l.height, l.offset, l.offset + l.width * l.height];
        }
        table
    }

    // Two uint4s per input. Inclusive tile rectangle then base, stride,
    // log2(block side), nearest depth bits. A zero shift means retain.
    pub fn project(&self, vp: &[f32; 16], origin: &[f32; 4], q: Query) -> [u32; 8] {
        let keep = |reason| [0, 0, 0, 0, 0, 0, 0, reason];
        let b = q.bounds;
        if q.generation == 0
            || !q.opaque_static
            || (0..3).any(|i| b[i] > b[i + 3])
            || b.iter()
                .chain(&origin[..3])
                .any(|x| !x.is_finite() || x.abs() >= 65536.)
            || vp.iter().any(|x| !x.is_finite() || x.abs() >= 65536.)
        {
            return keep(UNTRUSTED);
        }

        // For positive w, bounds on each linear-fractional coordinate follow
        // from the corners. Bound the *absolute* sum of products, including
        // both sides of world - origin, not the nearly cancelled result.
        // A single uniform error box encloses every point of the AABB.
        let o = origin.map(f64::from);
        let scale = |i: usize| f64::from(b[i].abs().max(b[i + 3].abs())) + o[i].abs();
        let m = vp.map(f64::from);
        let error: [f64; 4] = std::array::from_fn(|r| {
            let mag = m[r].abs() * scale(0)
                + m[4 + r].abs() * scale(1)
                + m[8 + r].abs() * scale(2)
                + m[12 + r].abs();
            32. * f64::from(f32::EPSILON) * mag + 1e-12
        });
        let mut lo = [f64::INFINITY; 2];
        let mut hi = [f64::NEG_INFINITY; 2];
        let mut nearest = 0_f64;
        for bits in 0..8 {
            let p = |i: usize| f64::from(b[i + 3 * ((bits >> i) & 1)]) - o[i];
            let c: [f64; 4] = std::array::from_fn(|r| {
                m[r] * p(0) + m[4 + r] * p(1) + m[8 + r] * p(2) + m[12 + r]
            });
            let w0 = c[3] - error[3];
            let w1 = c[3] + error[3];
            // Metal clip volume, including the reverse-Z near plane z = w.
            if w0 <= 1e-4 || c[2] - error[2] <= 0. || c[2] + error[2] >= w0 {
                return keep(CLIPPED);
            }
            nearest = nearest.max((c[2] + error[2]) / w0);
            for axis in 0..2 {
                let a = if axis == 0 { c[axis] } else { -c[axis] };
                let l = a - error[axis];
                let h = a + error[axis];
                lo[axis] = lo[axis].min((l / w0).min(l / w1));
                hi[axis] = hi[axis].max((h / w0).max(h / w1));
            }
        }
        let mut rect = [0; 4];
        for i in 0..2 {
            let dim = f64::from(self.size[i]);
            let low = ((lo[i] + 1.) * 0.5 * dim).floor() - 2.;
            let high = ((hi[i] + 1.) * 0.5 * dim).ceil() + 2.;
            if !(low > 0. && high < dim && low <= high) {
                return keep(EDGE);
            }
            rect[i] = low as u32;
            rect[i + 2] = high as u32;
        }
        let bits = (nearest as f32).to_bits() + 1; // round out even if cast rounded down
        if f32::from_bits(bits) >= 1. {
            return keep(CLIPPED);
        }
        for (index, layer) in self.levels.iter().enumerate() {
            let shift = index as u32 + 1;
            let [x, y, r, s] = rect.map(|p| p >> shift);
            if r - x <= 3 && s - y <= 3 {
                return [x, y, r, s, layer.offset, layer.width, shift, bits];
            }
        }
        keep(EDGE)
    }
}

// Re-evaluate the strict comparison on CPU. This checks transport and
// arithmetic, not raster coverage. V3's independent winner test is mandatory.
pub fn validate(row: &Row, input: &[u32; 8], stamp: [u32; 4], slot: u32) -> bool {
    let [id, candidate, reason, shift] = row.meta;
    if stamp.contains(&0) || row.stamp != stamp || id != slot || shift != input[6] {
        return false;
    }
    if shift == 0 {
        return candidate == 0
            && reason == input[7]
            && matches!(reason, UNTRUSTED | CLIPPED | EDGE)
            && row.z == [0.; 4];
    }
    let [near, far, bias, padding] = row.z;
    if near.to_bits() != input[7]
        || !(near > 0. && near < 1.)
        || !(0.0..=1.).contains(&far)
        || padding != 0.
        || bias != (far / 32768.).max(1e-9)
    {
        return false;
    }
    let expected = if far == 0. {
        HOLE
    } else if far > near + bias {
        CANDIDATE
    } else {
        NOT_SEPARATED
    };
    candidate == u32::from(expected == CANDIDATE) && reason == expected
}
