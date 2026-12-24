//! 219 V-A. One immutable table per compact district buffer pair. No depth,
//! material visibility, background work or previous-frame state participates.
use crate::world::{Tile, Vertex};
use std::ops::Range;

#[derive(Clone, Copy, Debug)]
pub(crate) struct Record {
    pub page: usize,
    pub tile: usize,
    pub first: u32,
    pub count: u32,
    pub bounds: [f32; 6],
    pub plane: u8,
}

#[inline]
fn observe(record: Record) {
    V3_RECORDS.with(|r| {
        if let Some(out) = r.borrow_mut().as_mut() { out.push(record); }
    });
}
// Only the synchronous CPU visit between the two V1 markers is tapped.
std::thread_local! {
    static V3_RECORDS: std::cell::RefCell<Option<Vec<Record>>> =
        const { std::cell::RefCell::new(None) };
}
pub(crate) fn v3_begin() {
    V3_RECORDS.with(|r| *r.borrow_mut() = Some(Vec::new()));
}
pub(crate) fn v3_end() -> Option<Vec<Record>> {
    V3_RECORDS.with(|r| r.borrow_mut().take())
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Mode {
    Split,
    Observe,
    Cull,
}

#[derive(Debug, Default)]
pub(crate) struct Counts {
    pub batches: u32,
    pub rejected: u32,
    pub selected: u64,
    pub triangles: u64,
}

// One immutable table for the exact vertex/index buffers uploaded together.
// C04 is vendored by V1 so assembly never reads a moving peer checkout.
#[allow(dead_code)]
#[path = "c04b219.rs"]
mod c04b219;

const INNER_GAP: u32 = 1024 * 3;
const WORLD: f32 = 32768.;
type Box3 = [f32; 6];

pub(crate) fn next_generation() -> u64 {
    use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
    static NEXT: AtomicU64 = AtomicU64::new(1);
    // A unique identity, not a publication fence. Never issue a reused ID.
    NEXT.fetch_update(Relaxed, Relaxed, |v| v.checked_add(1))
        .unwrap_or(0)
}

struct Segment {
    ix: Range<u32>,
    bounds: Box3,
    tile: u32,
    retain: bool,
}

struct Parent {
    ix: Range<u32>,
    runs: Range<usize>,
    id: usize,
    gate: [u32; 5],
}

fn gate(t: &Tile) -> [u32; 5] {
    let [x, y, z] = t.center.to_array();
    [x, y, z, t.radius, t.reach].map(f32::to_bits)
}

pub(crate) struct Page {
    generation: u64,
    vertices: u32,
    width: u32,
    parents: Vec<Parent>,
    segments: Vec<Segment>,
}

impl Page {
    pub(crate) fn build(
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
        generation: u64,
        short: bool,
        wet_line: impl Fn(f32, f32) -> f32,
    ) -> Option<Self> {
        let len = u32::try_from(indices.len()).ok()?;
        let count = u32::try_from(vertices.len()).ok()?;
        if generation == 0 || tiles.is_empty() || len == 0 || count == 0 || short && count > 65536 {
            return None;
        }
        let mut parents = Vec::new();
        let mut segments = Vec::new();
        parents.try_reserve_exact(tiles.len()).ok()?;
        let mut at = 0;
        for (tile, t) in tiles.iter().enumerate() {
            let tile = u32::try_from(tile).ok()?;
            let ix = t.far.clone();
            if ix.start != at
                || ix.is_empty()
                || ix.end > len
                || ix.end % 3 != 0
                || !t.center.to_array().into_iter().all(f32::is_finite)
                || !t.radius.is_finite()
                || t.radius < 0.
                || !(t.reach > 0.)
            {
                return None;
            }
            // Pass the actual Metal index width. A promoted page must not
            // be mistaken for an ordinary 16-bit page by its vertex count.
            let runs = c04b219::runs(
                vertices,
                indices,
                ix.clone(),
                short,
                c04b219::DEFAULT,
                &wet_line,
            )?;
            segments.try_reserve(runs.len()).ok()?;
            let begin = segments.len();
            for r in runs {
                if r.ix.start != at
                    || r.ix.is_empty()
                    || r.ix.end > ix.end
                    || r.ix.end % 3 != 0
                    || short && at % 2 != 0
                    || !(0..3).all(|i| {
                        -WORLD <= r.bounds[i]
                            && r.bounds[i] <= r.bounds[i + 3]
                            && r.bounds[i + 3] <= WORLD
                    })
                {
                    return None;
                }
                at = r.ix.end;
                segments.push(Segment {
                    ix: r.ix,
                    bounds: r.bounds,
                    tile,
                    retain: r.class.keep_r2(),
                });
            }
            if at != ix.end || begin == segments.len() {
                return None;
            }
            parents.push(Parent {
                ix,
                runs: begin..segments.len(),
                id: t.id,
                gate: gate(t),
            });
        }
        (at == len).then_some(Self {
            generation,
            vertices: count,
            width: if short { 2 } else { 4 },
            parents,
            segments,
        })
    }

    pub(crate) fn matches(
        &self,
        tiles: &[Tile],
        len: u32,
        generation: u64,
        width: u32,
        bytes: [u64; 2],
    ) -> bool {
        self.generation == generation
            && generation != 0
            && self.width == width
            && bytes
                == [
                    u64::from(self.vertices) * 24,
                    u64::from(len) * u64::from(width),
                ]
            && self.parents.last().is_some_and(|p| p.ix.end == len)
            && self.parents.len() == tiles.len()
            && self
                .parents
                .iter()
                .zip(tiles)
                .all(|(p, t)| p.ix == t.far && p.id == t.id && p.gate == gate(t))
    }

    pub(crate) fn visit(
        &self,
        page: usize,
        tiles: &[Tile],
        view: Option<&View>,
        mut selected: impl FnMut(&Tile) -> bool,
        mut emit: impl FnMut(Range<u32>, Record),
    ) {
        let mut output = |s: &Segment, plane| {
            let tile = s.tile as usize;
            emit(
                self.parents[tile].ix.clone(),
                Record {
                    page,
                    tile,
                    first: s.ix.start,
                    count: s.ix.end - s.ix.start,
                    bounds: s.bounds,
                    plane,
                },
            );
        };
        // Work on the same maximal adjacent ranges as the original subset().
        // A parent boundary inside such a range is not a free draw boundary.
        let mut flush = |group: &[Segment]| {
            let Some(view) = view else {
                for s in group {
                    output(s, 0);
                }
                return;
            };
            let side = |s: &Segment| if s.retain { 0 } else { view.outside(&s.bounds) };
            let mut i = 0;
            while i < group.len() {
                let first = i;
                let plane = side(&group[i]);
                i += 1;
                if plane == 0 {
                    output(&group[first], 0);
                    continue;
                }
                // For a prefix or a sufficiently large internal gap no
                // lookahead is needed. Re-evaluate only buffered candidates.
                while first != 0
                    && i < group.len()
                    && group[i - 1].ix.end - group[first].ix.start < INNER_GAP
                    && side(&group[i]) != 0
                {
                    i += 1;
                }
                let skip = first == 0
                    || i == group.len()
                    || group[i - 1].ix.end - group[first].ix.start >= INNER_GAP;
                output(&group[first], if skip { plane } else { 0 });
                for s in &group[first + 1..i] {
                    output(s, if skip { side(s) } else { 0 });
                }
                if skip {
                    while i < group.len() {
                        let plane = side(&group[i]);
                        if plane == 0 {
                            break;
                        }
                        output(&group[i], plane);
                        i += 1;
                    }
                }
            }
        };
        let mut start = 0;
        for (p, t) in self.parents.iter().zip(tiles) {
            if !selected(t) {
                if start < p.runs.start {
                    flush(&self.segments[start..p.runs.start]);
                }
                start = p.runs.end;
            }
        }
        if start < self.segments.len() {
            flush(&self.segments[start..]);
        }
    }

    pub(crate) fn submit(
        &self,
        page: usize,
        tiles: &[Tile],
        mode: Mode,
        view: &View,
        selected: impl FnMut(&Tile) -> bool,
        mut draw: impl FnMut(Range<u32>),
    ) -> Counts {
        let mut stats = Counts::default();
        let mut pending: Range<u32> = 0..0;
        self.visit(
            page,
            tiles,
            (mode != Mode::Split).then_some(view),
            selected,
            |_, r| {
                stats.batches += 1;
                stats.selected += u64::from(r.count / 3);
                if r.plane != 0 {
                    stats.rejected += 1;
                    stats.triangles += u64::from(r.count / 3);
                }
                let ix = r.first..r.first + r.count;
                match mode {
                    Mode::Split => draw(ix),
                    // The caller runs the original subset() exactly once.
                    Mode::Observe => observe(r),
                    Mode::Cull if r.plane == 0 => {
                        if pending.end == ix.start {
                            pending.end = ix.end;
                        } else {
                            if !pending.is_empty() {
                                draw(pending.clone());
                            }
                            pending = ix;
                        }
                    }
                    Mode::Cull => {}
                }
            },
        );
        if !pending.is_empty() {
            draw(pending);
        }
        stats
    }
}

// Work in homogeneous clip space, directly from the actual bound uniforms.
// Use f64 on the CPU and keep both terms of the numerical error estimate
// separate even if their plane coefficients cancel almost completely.
struct Plane {
    normal: [f64; 3],
    corner: [usize; 3],
    constant: f64,
}

impl Plane {
    fn new(vp: &[f32; 16], origin: &[f32; 4], axis: usize, sign: f64) -> Self {
        let mut normal = [0.; 3];
        let mut corner = [0; 3];
        let mut constant = f64::from(vp[15]) + sign * f64::from(vp[12 + axis]);
        let mut magnitude = f64::from(vp[15]).abs() + f64::from(vp[12 + axis]).abs();
        for j in 0..3 {
            let a = f64::from(vp[4 * j + 3]);
            let b = f64::from(vp[4 * j + axis]);
            normal[j] = a + sign * b;
            corner[j] = if normal[j] >= 0. { j + 3 } else { j };
            constant -= normal[j] * f64::from(origin[j]);
            magnitude += (a.abs() + b.abs()) * (f64::from(WORLD) + f64::from(origin[j]).abs());
        }
        // One f32 origin subtraction, two 4-term dots and a clip sum.
        // Allow 32 eps times the unsigned expression plus a full clip unit.
        // The bounded input domain keeps products far from overflow.
        constant += 1. + 32. * f64::from(f32::EPSILON) * magnitude;
        Self {
            normal,
            corner,
            constant,
        }
    }

    #[inline]
    fn maximum(&self, b: &Box3) -> f64 {
        let [x, y, z] = self.corner;
        self.constant
            + self.normal[0] * f64::from(b[x])
            + self.normal[1] * f64::from(b[y])
            + self.normal[2] * f64::from(b[z])
    }
}

pub(crate) struct View {
    sides: [Plane; 4],
    // With infinite reverse Z, clip.z is the near distance. This plane is
    // used only to keep near/eye crossings, never to reject geometry.
    near: Plane,
}

impl View {
    pub(crate) fn new(vp: &[f32; 16], origin: &[f32; 4]) -> Option<Self> {
        if origin[3] != 0.
            || !origin.iter().all(|x| x.abs() <= WORLD)
            || !vp.iter().all(|x| x.abs() <= 65536.)
            || [vp[2], vp[6], vp[10]] != [0.; 3]
            || !(0.01..=16.).contains(&vp[14])
        {
            return None;
        }
        let norm = |row: usize| (0..3).map(|j| vp[j * 4 + row].powi(2)).sum::<f32>();
        if !(0.99..=1.01).contains(&norm(3))
            || [0, 1]
                .into_iter()
                .any(|r| !(0.001..=4096.).contains(&norm(r)))
        {
            return None;
        }
        let sides = [(0, 1.), (0, -1.), (1, 1.), (1, -1.)]
            .map(|(axis, sign)| Plane::new(vp, origin, axis, sign));
        // max(near - w) = max((-row_w + row_z) dot p).
        let inverse = vp.map(|x| -x);
        let near = Plane::new(&inverse, origin, 2, -1.);
        Some(Self { sides, near })
    }

    #[inline]
    fn outside(&self, b: &Box3) -> u8 {
        if self.near.maximum(b) >= 0. {
            return 0;
        }
        for (k, plane) in self.sides.iter().enumerate() {
            if plane.maximum(b) < 0. {
                return k as u8 + 1;
            }
        }
        0
    }
}
