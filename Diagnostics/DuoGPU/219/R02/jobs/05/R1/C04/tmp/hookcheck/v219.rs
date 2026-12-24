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
fn observe(_record: Record) {}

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

// The KOVIK005 face stream has no building IDs. The discontinuity between
// disjoint footprints gives a cut *hint*. Neither the hint nor a proxy shell
// is ever used as a visibility bound. Adjacent small footprints share a run.
const MIN_GROUP: u32 = 384 * 3;
const INNER_GAP: u32 = 1024 * 3;
const WORLD: f32 = 32768.;
type Box3 = [f32; 6];

fn extend(a: &mut Box3, b: &Box3) {
    for j in 0..3 {
        a[j] = a[j].min(b[j]);
        a[j + 3] = a[j + 3].max(b[j + 3]);
    }
}

fn separated(a: &Box3, b: &Box3) -> bool {
    [0, 2]
        .into_iter()
        .any(|j| a[j] > b[j + 3] + 1. || b[j] > a[j + 3] + 1.)
}

// append_city() emits each face with private consecutive vertices, and
// cluster() bins both triangles by their common first vertex. Fail closed
// if that format changes. In particular never slice the diagonal of a quad.
fn face(vertices: &[Vertex], ix: &[u32]) -> Option<(u32, Box3)> {
    let a = *ix.first()?;
    let b = a.checked_add(1)?;
    let c = a.checked_add(2)?;
    if ix.get(..3)? != [a, b, c] {
        return None;
    }
    let quad = ix.get(3) == Some(&a);
    if quad && ix.get(3..6)? != [a, c, a.checked_add(3)?] {
        return None;
    }
    let n = if quad { 4 } else { 3 };
    let points = vertices.get(a as usize..)?.get(..n)?;
    let [x, y, z] = points[0].p;
    let mut bounds = [x, y, z, x, y, z];
    for v in points {
        if v.part != 3.5 || !v.p.into_iter().all(|f| f.abs() <= WORLD) {
            return None;
        }
        let [x, y, z] = v.p;
        extend(&mut bounds, &[x, y, z, x, y, z]);
    }
    Some((if quad { 6 } else { 3 }, bounds))
}

struct Segment {
    ix: Range<u32>,
    bounds: Box3,
}

struct Parent {
    ix: Range<u32>,
    runs: Range<usize>,
}

pub(crate) struct Page {
    parents: Vec<Parent>,
    segments: Vec<Segment>,
}

impl Page {
    pub(crate) fn build(vertices: &[Vertex], indices: &[u32], tiles: &[Tile]) -> Option<Self> {
        let len = u32::try_from(indices.len()).ok()?;
        if tiles.is_empty() || len == 0 {
            return None;
        }
        // Keep new index buffer offsets 4-byte aligned for either format.
        let short = vertices.len() <= 65536;
        let aligned = |i: u32| !short || i % 2 == 0;
        let mut parents = Vec::new();
        let mut segments = Vec::new();
        parents.try_reserve_exact(tiles.len()).ok()?;
        segments
            .try_reserve_exact(tiles.len().checked_add((len / MIN_GROUP) as usize)?)
            .ok()?;
        let mut at = 0;
        for t in tiles {
            let ix = t.far.clone();
            if ix.start != at || ix.is_empty() || ix.end > len || !aligned(at) || ix.end % 3 != 0 {
                return None;
            }
            let begin = segments.len();
            let mut first = at;
            let mut group = [0.; 6];
            let mut footprint = [0.; 6];
            while at < ix.end {
                let (n, b) = face(vertices, &indices[at as usize..ix.end as usize])?;
                if at == first {
                    footprint = b;
                    group = b;
                } else {
                    if separated(&footprint, &b) {
                        if at - first >= MIN_GROUP && aligned(at) {
                            segments.push(Segment {
                                ix: first..at,
                                bounds: group,
                            });
                            first = at;
                            group = b;
                        }
                        footprint = b;
                    } else {
                        extend(&mut footprint, &b);
                    }
                    extend(&mut group, &b);
                }
                at += n;
            }
            segments.push(Segment {
                ix: first..at,
                bounds: group,
            });
            parents.push(Parent {
                ix,
                runs: begin..segments.len(),
            });
        }
        (at == len).then_some(Self { parents, segments })
    }

    // Called before the first draw. A replaced page or changed parent layout
    // invalidates the whole table; never draw a partial plan and then retry.
    pub(crate) fn matches(&self, tiles: &[Tile], len: u32) -> bool {
        self.parents.last().is_some_and(|p| p.ix.end == len)
            && self.parents.len() == tiles.len()
            && self.parents.iter().zip(tiles).all(|(p, t)| p.ix == t.far)
    }

    pub(crate) fn visit(
        &self,
        page: usize,
        tiles: &[Tile],
        view: Option<&View>,
        mut selected: impl FnMut(&Tile) -> bool,
        mut emit: impl FnMut(Range<u32>, Record),
    ) {
        for (tile, (p, t)) in self.parents.iter().zip(tiles).enumerate() {
            if !selected(t) {
                continue;
            }
            let group = &self.segments[p.runs.clone()];
            let mut output = |s: &Segment, plane| {
                emit(
                    p.ix.clone(),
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
            let Some(view) = view else {
                for s in group {
                    output(s, 0);
                }
                continue;
            };
            // Retain small holes in the middle. A prefix, suffix or whole
            // parent can go immediately. Every skipped member needs its own
            // witness, even when neighbours are outside different planes.
            let mut i = 0;
            while i < group.len() {
                let first = i;
                let plane = view.outside(&group[i].bounds);
                if plane == 0 {
                    output(&group[i], 0);
                    i += 1;
                    continue;
                }
                i += 1;
                while i < group.len() && view.outside(&group[i].bounds) != 0 {
                    i += 1;
                }
                let skip = first == 0
                    || i == group.len()
                    || group[i - 1].ix.end - group[first].ix.start >= INNER_GAP;
                output(&group[first], if skip { plane } else { 0 });
                for s in &group[first + 1..i] {
                    output(s, if skip { view.outside(&s.bounds) } else { 0 });
                }
            }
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

// v219.rs 顶部。#[path] 相对 v219.rs 所在目录 graphics/src/apple/。
#[path = "c04b219.rs"]
mod c04b219;

impl Page {
    /// 与 build() 同签名、同 Parent/Segment 结构。只替换切点来源，
    /// 不改可见性证明、INNER_GAP 规则和提交。
    pub(crate) fn build_c04(vertices: &[Vertex], indices: &[u32], tiles: &[Tile]) -> Option<Self> {
        let t = c04b219::table(vertices, indices, tiles, c04b219::DEFAULT)?;
        let short = vertices.len() <= 65536;
        let mut parents = Vec::new();
        let mut segments = Vec::new();
        parents.try_reserve_exact(tiles.len()).ok()?;
        segments.try_reserve_exact(t.runs.len()).ok()?;
        for (i, tile) in tiles.iter().enumerate() {
            // build() 对父级起点的对齐要求保持不变。
            if short && tile.far.start % 2 != 0 {
                return None;
            }
            let begin = segments.len();
            for r in t.of_parent(i) {
                segments.push(Segment { ix: r.ix.clone(), bounds: r.bounds });
            }
            parents.push(Parent { ix: tile.far.clone(), runs: begin..segments.len() });
        }
        Some(Self { parents, segments })
    }
}
