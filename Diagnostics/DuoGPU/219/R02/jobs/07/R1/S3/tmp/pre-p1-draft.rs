//! SS07 R1 S3. One immutable final city AS point stream and one light per index.
//! Bins contain primitive IDs, never cached winners. A dirty tile can therefore
//! be rebuilt from scratch, including the caster exposed by a deletion.
use super::light07::{self, Cert, EMPTY, UNKNOWN, PAD, DOMAIN};

type Point = [f32; 3];
type Projected = [[f64; 3]; 3];
type Bin = [f32; 2];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    BadView,
    BadInput,
    Budget,
    Allocation,
    Cancelled,
    BadTile,
    BadBound,
}

fn zeros(n: usize) -> Result<Vec<u32>, Error> {
    let mut a = Vec::new();
    a.try_reserve_exact(n).map_err(|_| Error::Allocation)?;
    a.resize(n, 0);
    Ok(a)
}

// Half-open, clipped, in fine-cell coordinates. Broad phase only: use a
// slightly larger extent than either narrow phase, including exact contacts.
#[derive(Clone, Copy)]
struct Rect {
    x0: u32,
    y0: u32,
    x1: u32,
    y1: u32,
}
impl Rect {
    fn projected(t: &Projected, grid: [u32; 2], pitch: [f64; 2]) -> Option<Self> {
        let axis = |i: usize| {
            let lo = t[0][i].min(t[1][i]).min(t[2][i]);
            let hi = t[0][i].max(t[1][i]).max(t[2][i]);
            let radius = (PAD + 1e-7) / pitch[i];
            let clip = |a: f64| a.clamp(0., grid[i] as f64) as u32;
            (clip((lo - radius).floor()), clip((hi + radius).floor() + 1.))
        };
        let (x0, x1) = axis(0);
        let (y0, y1) = axis(1);
        (x0 < x1 && y0 < y1).then_some(Self { x0, x1, y0, y1 })
    }

    fn visits(self) -> u64 {
        u64::from(self.x1 - self.x0) * u64::from(self.y1 - self.y0)
    }

    fn bins(self, stride: u32, side: u32) -> impl Iterator<Item = usize> {
        let columns = self.x0 / side..=(self.x1 - 1) / side;
        (self.y0 / side..=(self.y1 - 1) / side)
            .flat_map(move |y| columns.clone().map(move |x| (y * stride + x) as usize))
    }
}

// CSR over coarse cells. Two passes avoid per-cell heaps and projected
// triangle copies. Do not expose partial offsets even when cancelled.
struct Bins {
    offsets: Vec<u32>,
    ids: Vec<u32>,
}
impl Bins {
    fn new(
        count: u32,
        stride: u32,
        side: u32,
        primitives: u32,
        max_refs: u32,
        rect: impl Fn(u32) -> Option<Rect>,
        cancelled: impl Fn() -> bool,
    ) -> Result<Self, Error> {
        let n = count as usize;
        let mut offsets = zeros(n + 1)?;
        let mut visits = 0u64;
        let mut refs = 0u32;
        for id in 0..primitives {
            if id % 1024 == 0 && cancelled() {
                return Err(Error::Cancelled);
            }
            let Some(r) = rect(id) else { continue };
            visits += r.visits();
            if visits > 350_000_000 {
                return Err(Error::Budget);
            }
            for i in r.bins(stride, side) {
                if refs >= max_refs {
                    return Err(Error::Budget);
                }
                refs += 1;
                offsets[i + 1] += 1;
            }
        }
        for i in 0..n {
            offsets[i + 1] += offsets[i];
        }
        let mut ids = zeros(refs as usize)?;
        // Reproject identical immutable inputs in reverse, packing from the
        // exclusive ends. At completion each end is its own original start.
        for id in (0..primitives).rev() {
            if id % 1024 == 0 && cancelled() {
                return Err(Error::Cancelled);
            }
            if let Some(r) = rect(id) {
                for i in r.bins(stride, side) {
                    offsets[i + 1] -= 1;
                    ids[offsets[i + 1] as usize] = id;
                }
            }
        }
        offsets.copy_within(1.., 0);
        offsets[n] = refs;
        Ok(Self { offsets, ids })
    }

    fn get(&self, id: u32) -> Result<&[u32], Error> {
        let i = id as usize;
        let end = *self.offsets.get(i + 1).ok_or(Error::BadTile)?;
        Ok(&self.ids[self.offsets[i] as usize..end as usize])
    }
}

struct Face {
    roof: super::upper07::Upper,
    cover: super::lower07::Lower,
}

impl Face {
    fn new(t: Projected) -> Result<Self, Error> {
        Ok(Self {
            roof: super::upper07::Upper::new(t).ok_or(Error::BadInput)?,
            cover: super::lower07::Lower::new(t).ok_or(Error::BadInput)?,
        })
    }

    // EMPTY is a local reduction identity only. It is never published before
    // all candidates have visited the cell. Unknown must poison the whole job.
    #[inline]
    fn add(&self, dst: &mut Bin, xy: [u32; 2], side: u32, pad: [f64; 2]) -> Result<(), Error> {
        let lo = [0, 1].map(|i| f64::from(xy[i]) - pad[i]);
        let hi = [0, 1].map(|i| f64::from(xy[i] + side) + pad[i]);
        let Some(upper) = self.roof.upper(lo, hi) else { return Ok(()) };
        if !upper.is_finite() || upper <= EMPTY[0] {
            return Err(Error::BadBound);
        }
        dst[0] = dst[0].max(upper);
        if let Some(lower) = self.cover.lower(lo, hi) {
            if !lower.is_finite() || lower <= EMPTY[1] || lower > upper {
                return Err(Error::BadBound);
            }
            dst[1] = dst[1].max(lower);
        }
        Ok(())
    }
}
