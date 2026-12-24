//! 219 · C04 building boundary runs for V-A (V1) and occluder eligibility
//! for V-B (V2). Pure CPU, no Metal, no previous-frame or background state.
//!
//! Input is one immutable compact district page exactly as Geometry::page()
//! receives it (`Mesh::vertices`, `Mesh::indices`, `Mesh::scenery`). Output
//! cuts every parent `Tile::far` into contiguous index runs. The runs of a
//! parent concatenate to that parent byte for byte, so primitive order,
//! vertex order, material bytes and the parent LOD (`reach`) are unchanged.
//!
//! Boundary rule (census: tools/kovik_segments.py on the real 218 packets):
//! 1. A *building* is a maximal contiguous run of faces in which each face
//!    shares a bit-identical corner position with a face already in the run.
//!    KOVIK005 has no building IDs; 218 buildings are mostly 5-face boxes
//!    (10 triangles), see report.md. A building is never split.
//! 2. Whole buildings are appended to the current run while the run has
//!    fewer than `min_tris` triangles, or while the union stays inside
//!    `max_extent` metres in x and z and has at most `max_tris` triangles.
//! 3. Never mix classes: wet buildings (any vertex y <= 1.0, i.e. not
//!    static_dry) and road ribbons (material 24..=27) form their own runs.
//!    Class is the OR over the faces of the whole building.
//! 4. 16-bit pages only cut at even index offsets (Metal index buffer offset
//!    must be a multiple of 4 bytes).
//!
//! Correctness does not depend on the heuristic: each run carries the exact
//! box of the stored positions it indexes, and facade_vs/place() leave part
//! 3.5 positions unmoved. Anything unexpected returns None so the caller
//! keeps the original parent path (A).
use crate::world::{Tile, Vertex};
use std::collections::HashSet;
use std::ops::Range;

pub(crate) type Box3 = [f32; 6];

/// Static world bound used by v219.rs (keeps f32 subtraction error bounded).
const WORLD: f32 = 32768.;
/// world::survey::static_dry: y > 1.0 is dry. Shore and quay faces at or
/// below it keep their own runs so lake/sea edges can be handled apart.
const DRY_Y: f32 = 1.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub(crate) struct Class {
    /// Some vertex at or below sea level (y <= 1.0): quays, slipways, piers.
    pub wet: bool,
    /// Road / paving UV ribbons (material 24..=27), coplanar with terrain.
    pub ribbon: bool,
}

impl Class {
    /// Can V-B use this run as a depth occluder at all? Wet and ribbon runs
    /// are never occluders (coplanar with terrain or water). A true return
    /// is necessary, not sufficient: V2 must still prove opacity itself.
    pub(crate) fn may_occlude(self) -> bool {
        !self.wet && !self.ribbon
    }
}

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Run {
    pub ix: Range<u32>,
    pub bounds: Box3,
    pub class: Class,
    /// Number of whole buildings in this run (diagnostic only).
    pub buildings: u32,
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct Params {
    pub min_tris: u32,
    pub max_extent: f32,
    pub max_tris: u32,
}

/// Census default (tools/sweep.py on all 8.37 M district triangles of 218):
/// 9,840 runs, tri-weighted xz diagonal 47.3 m, against v219.rs hint
/// 12,263 runs, 67.6 m. Fewer draws and tighter boxes at the same time.
pub(crate) const DEFAULT: Params = Params {
    min_tris: 192,
    max_extent: 40.,
    max_tris: 2048,
};
/// Coarser alternative for a tighter draw budget: 4,705 runs, 66.2 m.
pub(crate) const COARSE: Params = Params {
    min_tris: 384,
    max_extent: 64.,
    max_tris: 4096,
};

/// Parent layout fingerprint. The table is built from the same `Mesh` in
/// the same Geometry::page() call as the vertex and index buffers and the
/// TraceBuilder input, so it shares their generation. A replaced page is a
/// new Geometry with a new table. Call `matches` before every use.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Key {
    pub parents: u32,
    pub len: u32,
    pub digest: u64,
}

impl Key {
    pub(crate) fn of(tiles: &[Tile], len: u32) -> Self {
        // FNV-1a over every parent range and LOD reach bits.
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        let mut eat = |x: u32| {
            for b in x.to_le_bytes() {
                h ^= u64::from(b);
                h = h.wrapping_mul(0x0000_0100_0000_01b3);
            }
        };
        for t in tiles {
            eat(t.far.start);
            eat(t.far.end);
            eat(t.reach.to_bits());
        }
        Self {
            parents: tiles.len() as u32,
            len,
            digest: h,
        }
    }
}

pub(crate) struct Table {
    pub key: Key,
    /// runs[first[i]..first[i + 1]] belong to tiles[i].
    pub first: Vec<u32>,
    pub runs: Vec<Run>,
}

impl Table {
    pub(crate) fn matches(&self, tiles: &[Tile], len: u32) -> bool {
        self.key == Key::of(tiles, len) && self.first.len() == tiles.len() + 1
    }
    pub(crate) fn of_parent(&self, i: usize) -> &[Run] {
        &self.runs[self.first[i] as usize..self.first[i + 1] as usize]
    }
}

/// One face as append_city() writes it: private consecutive vertices,
/// triangle (a, a+1, a+2) and for a quad also (a, a+2, a+3). Same fail-closed
/// format check as v219.rs face(). Returns (index count, corners).
fn face<'a>(vertices: &'a [Vertex], ix: &[u32]) -> Option<(u32, &'a [Vertex])> {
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
    for v in points {
        if v.part != 3.5 || !v.p.iter().all(|f| f.is_finite() && f.abs() <= WORLD) {
            return None;
        }
    }
    Some((if quad { 6 } else { 3 }, points))
}

fn class_of(points: &[Vertex]) -> Class {
    Class {
        wet: points.iter().any(|v| v.p[1] <= DRY_Y),
        ribbon: points
            .iter()
            .any(|v| (24. ..=27.).contains(&v.paint[3]) && v.paint[3].fract() == 0.),
    }
}

fn grow(b: &mut Box3, p: [f32; 3]) {
    for j in 0..3 {
        b[j] = b[j].min(p[j]);
        b[j + 3] = b[j + 3].max(p[j]);
    }
}

fn union(a: &Box3, b: &Box3) -> Box3 {
    let mut u = *a;
    for j in 0..3 {
        u[j] = u[j].min(b[j]);
        u[j + 3] = u[j + 3].max(b[j + 3]);
    }
    u
}

fn key(p: [f32; 3]) -> [u32; 3] {
    p.map(f32::to_bits)
}

/// Corner set of the current building. Most 218 buildings are 5-face boxes
/// (20 corners), so a short linear list avoids hashing; large buildings
/// switch to a HashSet. Same answers either way.
#[derive(Default)]
struct Corners {
    few: Vec<[u32; 3]>,
    many: HashSet<[u32; 3]>,
}

impl Corners {
    const SPILL: usize = 48;
    fn clear(&mut self) {
        self.few.clear();
        self.many.clear();
    }
    fn contains(&self, k: &[u32; 3]) -> bool {
        if self.many.is_empty() {
            self.few.contains(k)
        } else {
            self.many.contains(k)
        }
    }
    fn insert(&mut self, k: [u32; 3]) {
        if self.many.is_empty() {
            if self.few.len() < Self::SPILL {
                self.few.push(k);
                return;
            }
            self.many.extend(self.few.drain(..));
        }
        self.many.insert(k);
    }
}

/// Step 1 for one parent: exact building runs, in order.
fn buildings(vertices: &[Vertex], indices: &[u32], parent: Range<u32>) -> Option<Vec<Run>> {
    let mut out: Vec<Run> = Vec::new();
    let mut corners = Corners::default();
    let mut at = parent.start;
    while at < parent.end {
        let (n, points) = face(vertices, indices.get(at as usize..parent.end as usize)?)?;
        let class = class_of(points);
        let joined = out
            .last()
            .is_some_and(|r| r.ix.end == at && points.iter().any(|v| corners.contains(&key(v.p))));
        if !joined {
            corners.clear();
            let p = points[0].p;
            out.push(Run {
                ix: at..at,
                bounds: [p[0], p[1], p[2], p[0], p[1], p[2]],
                class,
                buildings: 1,
            });
        }
        let r = out.last_mut()?;
        // Class belongs to the whole building: a quay wall that dips below
        // y = 1 makes its roof wet too, so a building is never split.
        r.class.wet |= class.wet;
        r.class.ribbon |= class.ribbon;
        for v in points {
            grow(&mut r.bounds, v.p);
            corners.insert(key(v.p));
        }
        at = at.checked_add(n)?;
        r.ix.end = at;
    }
    (at == parent.end).then_some(out)
}

/// Steps 2–4 for one parent.
pub(crate) fn runs(
    vertices: &[Vertex],
    indices: &[u32],
    parent: Range<u32>,
    short: bool,
    p: Params,
) -> Option<Vec<Run>> {
    if parent.is_empty() || parent.start % 3 != 0 || parent.end % 3 != 0 {
        return None;
    }
    let mut out: Vec<Run> = Vec::new();
    for b in buildings(vertices, indices, parent.clone())? {
        if let Some(a) = out.last_mut() {
            let u = union(&a.bounds, &b.bounds);
            let tris = (b.ix.end - a.ix.start) / 3;
            let small = (a.ix.end - a.ix.start) / 3 < p.min_tris;
            let fits = (u[3] - u[0]).max(u[5] - u[2]) <= p.max_extent && tris <= p.max_tris;
            let misaligned = short && b.ix.start % 2 != 0;
            if a.class == b.class && (small || fits) || misaligned {
                a.bounds = u;
                a.ix.end = b.ix.end;
                a.buildings += b.buildings;
                // A forced (misaligned) join of different classes keeps the
                // stricter class so it is never used as an occluder.
                a.class.wet |= b.class.wet;
                a.class.ribbon |= b.class.ribbon;
                continue;
            }
        }
        out.push(b);
    }
    // A tiny compatible tail joins its predecessor.
    if out.len() > 1 {
        let n = out.len();
        let tail = &out[n - 1];
        if (tail.ix.end - tail.ix.start) / 3 < p.min_tris && out[n - 2].class == tail.class {
            let t = out.pop()?;
            let a = out.last_mut()?;
            a.bounds = union(&a.bounds, &t.bounds);
            a.ix.end = t.ix.end;
            a.buildings += t.buildings;
        }
    }
    debug_assert!(check(&out, &parent));
    Some(out)
}

/// Runs tile the parent exactly, in order, without gaps or overlap.
pub(crate) fn check(runs: &[Run], parent: &Range<u32>) -> bool {
    let mut at = parent.start;
    for r in runs {
        if r.ix.start != at || r.ix.is_empty() {
            return false;
        }
        at = r.ix.end;
    }
    at == parent.end
}

/// Whole page. None means: keep every parent of this page on the A path.
pub(crate) fn table(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    p: Params,
) -> Option<Table> {
    let len = u32::try_from(indices.len()).ok()?;
    if tiles.is_empty() || len == 0 {
        return None;
    }
    let short = vertices.len() <= 65536;
    let mut first = Vec::with_capacity(tiles.len() + 1);
    let mut all = Vec::new();
    let mut at = 0;
    for t in tiles {
        if t.far.start != at || t.far.end > len {
            return None;
        }
        first.push(all.len() as u32);
        all.extend(runs(vertices, indices, t.far.clone(), short, p)?);
        at = t.far.end;
    }
    if at != len {
        return None;
    }
    first.push(all.len() as u32);
    Some(Table {
        key: Key::of(tiles, len),
        first,
        runs: all,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use glam::Vec3;

    fn v(p: [f32; 3], k: f32) -> Vertex {
        Vertex {
            p,
            n: [0.6, -0.8, 0.],
            paint: [0.5, 0.5, 0.5, k],
            part: 3.5,
        }
    }
    // Same face writer as append_city(): private vertices per face.
    fn quad(vs: &mut Vec<Vertex>, ix: &mut Vec<u32>, q: [Vec3; 4], k: f32) {
        let i = vs.len() as u32;
        vs.extend(q.map(|p| v(p.to_array(), k)));
        ix.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    // world::Mesh::block layout: 4 walls + roof, 10 triangles.
    fn block(vs: &mut Vec<Vertex>, ix: &mut Vec<u32>, p: Vec3, d: Vec3, k: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            quad(
                vs,
                ix,
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                k,
            );
        }
        quad(
            vs,
            ix,
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            k,
        );
    }
    fn tile(far: Range<u32>) -> Tile {
        Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: f32::INFINITY,
            id: 0,
            far,
        }
    }
    fn street(n: usize, gap: f32, y: f32, k: f32) -> (Vec<Vertex>, Vec<u32>) {
        let (mut vs, mut ix) = (vec![], vec![]);
        for i in 0..n {
            block(
                &mut vs,
                &mut ix,
                Vec3::new(i as f32 * gap, y, 0.),
                Vec3::new(8., 12., 8.),
                k,
            );
        }
        (vs, ix)
    }
    const ONE: Params = Params {
        min_tris: 1,
        max_extent: 0.,
        max_tris: 0,
    };

    #[test]
    fn a_block_is_one_building_and_separate_blocks_split() {
        let (vs, ix) = street(5, 20., 5., 1.);
        let r = runs(&vs, &ix, 0..ix.len() as u32, false, ONE).unwrap();
        assert_eq!(r.len(), 5);
        assert!(r.iter().all(|r| r.ix.len() == 30 && r.buildings == 1));
        assert!(check(&r, &(0..ix.len() as u32)));
    }

    #[test]
    fn runs_concatenate_to_the_parent_and_boxes_are_exact() {
        let (vs, ix) = street(40, 11., 3., 1.);
        let parent = 0..ix.len() as u32;
        for p in [DEFAULT, COARSE, ONE] {
            let r = runs(&vs, &ix, parent.clone(), false, p).unwrap();
            assert!(check(&r, &parent));
            let joined: Vec<u32> = r
                .iter()
                .flat_map(|r| ix[r.ix.start as usize..r.ix.end as usize].to_vec())
                .collect();
            assert_eq!(joined, ix);
            for run in &r {
                let mut b = [
                    f32::INFINITY,
                    f32::INFINITY,
                    f32::INFINITY,
                    f32::NEG_INFINITY,
                    f32::NEG_INFINITY,
                    f32::NEG_INFINITY,
                ];
                for &i in &ix[run.ix.start as usize..run.ix.end as usize] {
                    grow(&mut b, vs[i as usize].p);
                }
                assert_eq!(b, run.bounds);
            }
        }
    }

    #[test]
    fn extent_and_minimum_control_the_merge() {
        // 80 blocks 11 m apart, 10 tris each. COARSE keeps >= 384 tris per
        // run unless the run is the whole parent; DEFAULT keeps >= 192.
        let (vs, ix) = street(80, 11., 3., 1.);
        let all = 0..ix.len() as u32;
        let c = runs(&vs, &ix, all.clone(), false, COARSE).unwrap();
        assert!(c.iter().all(|r| r.ix.len() / 3 >= 384 || r.ix == all));
        let d = runs(&vs, &ix, all.clone(), false, DEFAULT).unwrap();
        assert!(d.iter().all(|r| r.ix.len() / 3 >= 192 || r.ix == all));
        assert!(d.len() >= c.len() && c.len() > 1);
    }

    #[test]
    fn wet_and_ribbon_runs_stay_apart() {
        let (mut vs, mut ix) = street(3, 20., 5., 1.);
        let (w, wi) = street(3, 20., -2., 1.);
        let base = vs.len() as u32;
        vs.extend(w);
        ix.extend(wi.iter().map(|i| i + base));
        let (r2, ri) = street(3, 20., 5., 25.);
        let base = vs.len() as u32;
        vs.extend(r2);
        ix.extend(ri.iter().map(|i| i + base));
        let big = Params {
            min_tris: 100_000,
            max_extent: 1e9,
            max_tris: u32::MAX,
        };
        let r = runs(&vs, &ix, 0..ix.len() as u32, false, big).unwrap();
        assert_eq!(r.len(), 3);
        assert_eq!(r[0].class, Class::default());
        assert!(r[1].class.wet && !r[1].class.may_occlude());
        assert!(r[2].class.ribbon && !r[2].class.may_occlude());
    }

    #[test]
    fn short_pages_cut_only_at_even_offsets() {
        let (mut vs, mut ix) = (vec![], vec![]);
        // Triangles (3 indices) make odd offsets possible.
        for i in 0..9 {
            let i0 = vs.len() as u32;
            let x = i as f32 * 30.;
            vs.extend([[x, 5., 0.], [x + 1., 5., 0.], [x, 6., 0.]].map(|p| v(p, 1.)));
            ix.extend([i0, i0 + 1, i0 + 2]);
        }
        let r = runs(&vs, &ix, 0..ix.len() as u32, true, ONE).unwrap();
        assert!(r.iter().all(|r| r.ix.start % 2 == 0));
        assert!(check(&r, &(0..ix.len() as u32)));
    }

    #[test]
    fn unexpected_layout_or_moving_parts_fail_closed() {
        let (mut vs, ix) = street(2, 20., 5., 1.);
        let mut bad = ix.clone();
        bad.swap(0, 1);
        assert!(runs(&vs, &bad, 0..bad.len() as u32, false, DEFAULT).is_none());
        vs[3].part = 4.; // lamp: place() moves it
        assert!(runs(&vs, &ix, 0..ix.len() as u32, false, DEFAULT).is_none());
        vs[3].part = 3.5;
        vs[3].p[0] = f32::NAN;
        assert!(runs(&vs, &ix, 0..ix.len() as u32, false, DEFAULT).is_none());
    }

    #[test]
    fn table_key_tracks_the_parent_layout() {
        let (vs, ix) = street(20, 11., 3., 1.);
        let n = ix.len() as u32;
        let half = (n / 2 / 6) * 6;
        let tiles = vec![tile(0..half), tile(half..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT).unwrap();
        assert!(t.matches(&tiles, n));
        assert!(check(t.of_parent(0), &(0..half)) && check(t.of_parent(1), &(half..n)));
        let moved = vec![tile(0..half + 6), tile(half + 6..n)];
        assert!(!t.matches(&moved, n));
        let mut lod = vec![tile(0..half), tile(half..n)];
        lod[1].reach = 2500.;
        assert!(!t.matches(&lod, n));
        assert!(table(&vs, &ix, &[tile(0..half)], DEFAULT).is_none());
    }
}
