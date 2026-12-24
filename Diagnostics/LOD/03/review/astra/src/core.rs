use glam::{Vec3,Vec4}; use std::io::Read; mod world {pub type Vertex=[f32;11];} type Buffer=();
const MAGIC: &[u8; 8] = b"SKYFAR01";
pub const NONE: u32 = u32::MAX;
pub const SAMPLE: usize = 997;
/// Near plane. Nothing is judged closer than this.
const NEAR: f32 = 0.55;
#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable, Debug, PartialEq)]
pub struct Batch {
    pub sphere: [f32; 4],
    pub down: u32,
    pub up: u32,
    /// First cluster and how many.
    pub first: u32,
    pub n: u32,
}
pub fn crc(indices: &[u32]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(indices));
    c.sum()
}
const HEAD: usize = 8 + 12 * 4;
/// A file that belongs to a mesh of this scene, not unpacked yet.
pub struct Sealed {
    bytes: Vec<u8>,
    n: [usize; 12],
}
impl Sealed {
    pub fn parse(bytes: Vec<u8>) -> Option<Self> {
        if bytes.len() < HEAD || &bytes[..8] != MAGIC {
            return None;
        }
        let n = std::array::from_fn(|k| u32::from_le_bytes(bytes[8 + k * 4..12 + k * 4].try_into().unwrap()) as usize);
        Some(Self { bytes, n })
    }
    /// Room for vertices that the shipping mesh does not have.
    pub fn extra(&self) -> u64 {
        (self.n[9] * self.n[10]) as u64
    }
    pub fn matches(&self, page: usize, vertices: &[crate::world::Vertex], indices: &[u32]) -> bool {
        self.n[..4] == [page, vertices.len(), indices.len(), crc(indices) as usize]
    }
    /// None when the file is damaged or was made from other vertices. Floats
    /// may differ in the last bits between machines, a millimetre may not.
    pub fn unpack(&self, same: impl Fn(usize) -> [f32; 3], extra: &mut [u8], index: &mut [u32]) -> Option<(Vec<[f32; 5]>, Vec<Batch>, Vec<([f32; 4], u32)>)> {
        let [_, vertices, _, _, samples, groups, batches, dry, clusters, stride, more, indices] = self.n;
        assert!(extra.len() == stride * more && index.len() == indices);
        let mut body = vec![];
        flate2::read::DeflateDecoder::new(&self.bytes[HEAD..]).read_to_end(&mut body).ok()?;
        let mut at = 0;
        let mut take = |n: usize| {
            let s = body.get(at..at + n);
            at += n;
            s
        };
        let floats = |b: &[u8]| -> Vec<f32> { b.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect() };
        let known = floats(take(samples * 12)?);
        for (k, p) in known.chunks_exact(3).enumerate() {
            let q = same(k * SAMPLE);
            if (0..3).any(|i| (p[i] - q[i]).abs() > 1e-3) {
                return None;
            }
        }
        let g: Vec<[f32; 5]> = floats(take(groups * 20)?).chunks_exact(5).map(|g| g.try_into().unwrap()).collect();
        let b: Vec<Batch> = take(batches * 32)?.chunks_exact(32).map(bytemuck::pod_read_unaligned).collect();
        let c: Vec<([f32; 4], u32)> = take(clusters * 20)?
            .chunks_exact(20)
            .map(|c| (floats(&c[..16]).try_into().unwrap(), u32::from_le_bytes(c[16..].try_into().unwrap())))
            .collect();
        for (k, column) in take(stride * more)?.chunks_exact(more.max(1)).enumerate() {
            for (v, &b) in column.iter().enumerate() {
                extra[v * stride + k] = b;
            }
        }
        let mut rest = body.get(at..)?.iter();
        let mut last = 0u32;
        for i in index.iter_mut() {
            let (mut z, mut shift) = (0u32, 0);
            loop {
                let b = *rest.next()?;
                z |= u32::from(b & 127) << shift;
                if b < 128 { break; }
                shift += 7;
                if shift > 28 { return None; }
            }
            last = last.wrapping_add((z >> 1) ^ (z & 1).wrapping_neg());
            *i = last;
        }
        // Nothing the GPU follows may lead outside.
        let good = rest.next().is_none()
            && dry <= batches
            && index.iter().all(|&i| (i as usize) < vertices + more)
            && c.windows(2).all(|w| w[0].1 <= w[1].1)
            && c.last().map_or(0, |c| c.1 as usize) * 3 == indices
            && b.iter().all(|b| (b.first as usize + b.n as usize) <= clusters && [b.down, b.up].iter().all(|&g| g == NONE || (g as usize) < groups));
        good.then_some((g, b, c))
    }
}

pub struct Page {
    /// Which page of the city.
    page: usize,
    /// The vertices it was unpacked for. With any others it is not drawn.
    v: Buffer,
    index: Buffer,
    groups: Vec<[f32; 5]>,
    batches: Vec<Batch>,
    dry: usize,
    clusters: Vec<([f32; 4], u32)>,
}
impl Page {
    fn triangles(&self, first: u32, end: u32) -> [u32; 2] {
        [if first == 0 { 0 } else { self.clusters[first as usize - 1].1 }, self.clusters[end as usize - 1].1]
    }
}

/// What a view can see and how sharply.
pub struct Eye<'a> {
    /// Of the render target, relative to `origin`.
    pub sides: &'a [Vec4; 4],
    pub origin: Vec3,
    /// Where the picture is taken from. Below the water for the mirror.
    pub at: Vec3,
    /// Nothing further from `centre` than this is drawn.
    pub centre: Vec3,
    pub cutoff: f32,
    /// Pixels per metre at one metre distance.
    pub scale: f32,
}
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub struct Tally {
    pub triangles: u32,
    pub draws: u32,
    pub micros: f32,
}
/// Kept from frame to frame, so that choosing allocates nothing.
#[derive(Default)]
struct Work {
    coarse: Vec<bool>,
    /// Ranges to draw, in triangles.
    runs: Vec<[u32; 2]>,
}
/// Does the page draw this at all, and is all of it in sight?
#[derive(PartialEq, Clone, Copy)]
enum Seen {
    Out,
    Partly,
    All,
}
impl Eye<'_> {
    fn sees(&self, s: &[f32; 4]) -> Seen {
        let c = Vec3::new(s[0], s[1], s[2]);
        if (c - self.centre).length_squared() > (self.cutoff + s[3]).powi(2) {
            return Seen::Out;
        }
        let c = (c - self.origin).extend(1.);
        let mut all = Seen::All;
        for side in self.sides {
            let d = side.dot(c);
            if d < -s[3] {
                return Seen::Out;
            }
            if d < s[3] {
                all = Seen::Partly;
            }
        }
        all
    }
}

/// A group replaces what it was made from where its error is at most the
/// tolerance: beyond the distance `error * gain`. Every group is asked once,
/// so what it made and what it replaced never appear together.
/// Returns where the runs that reach below the water begin.
fn choose(p: &Page, eye: &Eye, gain: f32, work: &mut Work) -> usize {
    work.runs.clear();
    work.coarse.clear();
    work.coarse.extend(p.groups.iter().map(|g| {
        let d = [g[0] - eye.at.x, g[1] - eye.at.y, g[2] - eye.at.z];
        let away = ((d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt() - g[3]).max(NEAR);
        g[4] * gain <= away
    }));
    let Work { coarse, runs } = work;
    let coarse = |g: u32| coarse[g as usize];
    let mut wet = 0;
    for (k, half) in [&p.batches[..p.dry], &p.batches[p.dry..]].into_iter().enumerate() {
        wet = if k == 0 { 0 } else { runs.len() };
        for b in half {
            if (b.down != NONE && !coarse(b.down)) || (b.up != NONE && coarse(b.up)) {
                continue;
            }
            let mut add = |first: u32, end: u32| {
                let r = p.triangles(first, end);
                match runs[wet..].last_mut() {
                    Some(l) if l[1] == r[0] => l[1] = r[1],
                    _ => runs.push(r),
                }
            };
            match eye.sees(&b.sphere) {
                Seen::Out => {}
                Seen::All => add(b.first, b.first + b.n),
                Seen::Partly => {
                    for c in b.first..b.first + b.n {
                        if eye.sees(&p.clusters[c as usize].0) != Seen::Out {
                            add(c, c + 1);
                        }
                    }
                }
            }
        }
    }
    wet
}
#[derive(Clone, Copy, Debug)]
pub struct Governor {
    pub target: f32,
    /// Finest and coarsest tolerance in pixels.
    pub range: [f32; 2],
    pub tolerance: f32,
    /// 1 on the way to the target, half as much each time it was overshot.
    /// Below `REST` it stands still.
    ease: f32,
    above: bool,
    /// Frames since the target was last crossed, or since standing still.
    calm: u32,
    /// How far off it was when it came to rest.
    held: f32,
}
const REST: f32 = 0.05;
impl Governor {
    pub fn new(target: f32, range: [f32; 2]) -> Self {
        Self { target, range, tolerance: 1f32.clamp(range[0], range[1]), ease: 1., above: false, calm: 0, held: 0. }
    }
    /// Call once per frame with the triangles of the last finished frame.
    pub fn update(&mut self, triangles: u64) -> f32 {
        if self.target <= 0. || !self.target.is_finite() {
            return self.tolerance;
        }
        // Twice the tolerance is a little less than half the triangles.
        let off = (triangles.max(1) as f32 / self.target).ln();
        // The count answers late and in steps. Going back and forth over the
        // target means there is nothing in between: come to rest.
        // At rest only `held` and the clock count, and it rests below the target.
        if self.ease >= REST && off.abs() > 0.03 && (off > 0.) != self.above {
            self.above = off > 0.;
            self.ease *= 0.5;
            if self.above {
                self.ease = self.ease.max(REST);
            }
            self.calm = 0;
        }
        self.calm = self.calm.saturating_add(1);
        if self.ease >= REST {
            // No turn for a second: the way is clear.
            if self.calm > 60 {
                self.ease = 1.;
            }
        } else if self.calm <= 4 {
            self.held = off; // the last steps are still on their way
        } else if off > 0.03 || (off - self.held).abs() > 0.05 {
            // The world has changed, or it stopped on the wrong side.
            (self.ease, self.calm, self.above) = (1., 0, off > 0.);
        } else if off.abs() > 0.1 && self.calm > 300 {
            (self.ease, self.calm) = (0.25, 0); // perhaps there is a way now
        }
        // Leave small differences alone, or it would never come to rest.
        let step = if off.abs() < 0.03 || self.ease < REST { 0. } else { (off * 0.15).clamp(-0.02, 0.02) * self.ease };
        self.tolerance = (self.tolerance * step.exp()).clamp(self.range[0], self.range[1]);
        self.tolerance
    }
}

