//! Pure offline observer for *issued* glass reliefHit calls. No render callback,
//! query setter or public skip predicate. Uses only the final AS triangle soup.
//! Both known hits and misses must be present in order; never feed only winners.
type Point = [f32; 3];
const WIDTH: usize = 384;
const LEVELS: usize = 8; // 384,192,96,48,24,12,6,3
const CELL: f64 = 128.;
const EDGE: f64 = 24576.;
const PAD: f64 = 0.5;
const EMPTY: i16 = i16::MIN;

#[path = "source.rs"]
mod source;
pub use source::Source;

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Snapshot {
    pub session: u64,
    pub trace: u64,
    pub publication: [u8; 32],
    pub triangles: usize,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Frame {
    pub snapshot: Snapshot,
    pub serial: u64,
    pub inputs: [u8; 32],
    pub source: Source,
}

#[derive(Clone, Copy)]
pub struct Observation {
    pub frame: Frame,
    pub row: usize,
    pub p: Point,
    pub r: Point,
    pub bound: f32,       // actual hit_3.d entering reliefHit, before 6.001 clamp
    pub result: [f32; 2], // original reliefHit float2, including miss (-1)
}

#[derive(Default, Debug, PartialEq, Eq)]
pub struct Counts {
    pub hits: usize,
    pub misses: usize,
    pub proposed_misses: usize,
    pub fallback: usize,
}

pub struct Observer {
    key: Snapshot,
    data: Vec<i16>,
    offsets: [usize; LEVELS],
    // Enclose every out-of-domain triangle in its entirety, even if only
    // one vertex is outside. Never throw away the in-domain portion.
    outside: Option<Rect>,
}

#[derive(Clone, Copy)]
struct Rect {
    lo: [f64; 2],
    hi: [f64; 2],
}

impl Rect {
    fn overlaps(self, other: Self) -> bool {
        (0..2).all(|i| self.lo[i] <= other.hi[i] && other.lo[i] <= self.hi[i])
    }

    fn expand(&mut self, other: Self) {
        for i in 0..2 {
            self.lo[i] = self.lo[i].min(other.lo[i]);
            self.hi[i] = self.hi[i].max(other.hi[i]);
        }
    }

    // Check signed coordinates before conversion. Positive edge is OPEN.
    fn cells(self, level: usize) -> Option<([usize; 2], [usize; 2])> {
        let n = WIDTH >> level;
        let coord = |v: f64| {
            if !(-EDGE..EDGE).contains(&v) {
                return None;
            }
            let i = ((v + EDGE) / (CELL * (1usize << level) as f64)).floor();
            if i >= 0. && i < n as f64 {
                Some(i as usize)
            } else {
                None
            }
        };
        Some((
            [coord(self.lo[0])?, coord(self.lo[1])?],
            [coord(self.hi[0])?, coord(self.hi[1])?],
        ))
    }
}

impl Observer {
    pub fn build(key: Snapshot, points: &[Point]) -> Option<Self> {
        if key.session == 0
            || key.trace == 0
            || key.publication == [0; 32]
            || !(1..=1 << 24).contains(&key.triangles)
            || points.len() != key.triangles * 3
        {
            return None;
        }
        let mut size = 0;
        let offsets = std::array::from_fn(|level| {
            let start = size;
            size += (WIDTH >> level).pow(2);
            start
        });
        let mut data = Vec::new();
        data.try_reserve_exact(size).ok()?;
        data.resize(size, EMPTY);
        let mut outside: Option<Rect> = None;
        for t in points.chunks_exact(3) {
            if t.iter().flatten().any(|v| !v.is_finite()) {
                return None;
            }
            let low = |k: usize| t.iter().map(|v| v[k] as f64).fold(f64::INFINITY, f64::min);
            let high = |k: usize| {
                t.iter()
                    .map(|v| v[k] as f64)
                    .fold(f64::NEG_INFINITY, f64::max)
            };
            let b = Rect {
                lo: [low(0) - PAD, low(2) - PAD],
                hi: [high(0) + PAD, high(2) + PAD],
            };
            let Some(([x0, z0], [x1, z1])) = b.cells(0) else {
                if let Some(o) = &mut outside {
                    o.expand(b)
                } else {
                    outside = Some(b)
                }
                continue;
            };
            let y = high(1).ceil();
            if y <= EMPTY as f64 || y > i16::MAX as f64 {
                return None;
            }
            for z in z0..=z1 {
                for v in &mut data[z * WIDTH + x0..=z * WIDTH + x1] {
                    *v = (*v).max(y as i16);
                }
            }
        }
        for level in 1..LEVELS {
            let n = WIDTH >> level;
            for z in 0..n {
                for x in 0..n {
                    let a = offsets[level - 1] + 4 * n * z + 2 * x;
                    let b = a + 2 * n;
                    data[offsets[level] + z * n + x] =
                        data[a].max(data[a + 1]).max(data[b]).max(data[b + 1]);
                }
            }
        }
        Some(Self {
            key,
            data,
            offsets,
            outside,
        })
    }

    // CPU reference only. Widen exact f32 inputs before multiply/add. Do not
    // normalize or infer a ray from camera, RGB, or a final terrain winner.
    fn proposal(&self, ray: &Observation) -> Option<bool> {
        let far = ray.bound.max(6.0f32 + 0.001f32) as f64;
        if far > 2048.
            || ray.p.iter().any(|v| v.abs() > EDGE as f32)
            || ray.r.iter().any(|v| v.abs() > 2.)
            || ray.r == [0.; 3]
        {
            return None;
        }
        let pos = |k: usize, t: f64| ray.p[k] as f64 + t * ray.r[k] as f64;
        let lo = |k| pos(k, 6.).min(pos(k, far)) - PAD;
        let hi = |k| pos(k, 6.).max(pos(k, far)) + PAD;
        let b = Rect {
            lo: [lo(0), lo(2)],
            hi: [hi(0), hi(2)],
        };
        if self.outside.is_some_and(|o| o.overlaps(b)) {
            return None;
        }
        let span = (b.hi[0] - b.lo[0]).max(b.hi[1] - b.lo[1]);
        let cells = (span / CELL).ceil() as usize;
        let level = cells.checked_next_power_of_two()?.trailing_zeros() as usize;
        if level >= LEVELS {
            return None;
        }
        let ([x0, z0], [x1, z1]) = b.cells(level)?;
        if x1 - x0 > 1 || z1 - z0 > 1 {
            return None;
        }
        let n = WIDTH >> level;
        let mut top = EMPTY;
        for z in z0..=z1 {
            for x in x0..=x1 {
                top = top.max(self.data[self.offsets[level] + n * z + x]);
            }
        }
        Some(top == EMPTY || lo(1) > top as f64)
    }

    // Only aggregate evidence leaves this module. One conflicting original
    // hit rejects the batch with its exact row; never report partial savings.
    pub fn audit<'a>(
        &self,
        frame: Frame,
        count: usize,
        rays: impl IntoIterator<Item = &'a Observation>,
    ) -> Result<Counts, (&'static str, usize)> {
        if frame.snapshot != self.key || frame.serial == 0 || frame.inputs == [0; 32] || count == 0
        {
            return Err(("batch", 0));
        }
        let mut c = Counts::default();
        for (i, ray) in rays.into_iter().enumerate() {
            let [d, id] = ray.result;
            if i >= count
                || ray.frame != frame
                || ray.row != i
                || !ray.bound.is_finite()
                || ray.p.iter().chain(&ray.r).any(|x| !x.is_finite())
                || !(ray.r[1] <= 0.78 && ray.bound > 6.)
                || !d.is_finite()
                || !id.is_finite()
            {
                return Err(("input", i));
            }
            if id == -1. {
                if d.to_bits() != ray.bound.to_bits() {
                    return Err(("miss", i));
                }
                c.misses += 1;
            } else {
                if id < 0.
                    || id.fract() != 0.
                    || id >= self.key.triangles as f32
                    || d < 6.
                    || d > ray.bound.max(6.0f32 + 0.001f32)
                {
                    return Err(("hit", i));
                }
                c.hits += 1;
            }
            match self.proposal(ray) {
                Some(true) if id != -1. => return Err(("false exclusion", i)),
                Some(true) => c.proposed_misses += 1,
                None => c.fallback += 1,
                Some(false) => {}
            }
        }
        if c.hits + c.misses != count {
            return Err(("truncated", c.hits + c.misses));
        }
        Ok(c)
    }
}
