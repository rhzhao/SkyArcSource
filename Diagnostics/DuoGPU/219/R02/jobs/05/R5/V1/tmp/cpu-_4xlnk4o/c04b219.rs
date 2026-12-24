//! 219 · C04 R4 · building boundary runs for V-A (V1), an independent
//! read-only sample interface for V1/V3, occluder eligibility for V-B (V2)
//! and a bypass-only occluder quad extractor (J05-01). Pure CPU, no Metal,
//! no previous-frame or background state.
//!
//! Input is one immutable compact district page exactly as Geometry::page()
//! receives it (`Mesh::vertices`, `Mesh::indices`, `Mesh::scenery`). Output
//! cuts every parent `Tile::far` into contiguous index runs. The runs of a
//! parent concatenate to that parent byte for byte, so primitive order,
//! vertex order, material bytes and the parent LOD (`reach`) are unchanged.
//!
//! Boundary rule (census: tools/kovik_segments.py on the real 218 packets):
//! 1. A *building* is a maximal contiguous run of faces in which each face
//!    shares a corner position (bit-identical after folding -0.0 to +0.0)
//!    with a face already in the run. KOVIK005 has no building IDs; 218
//!    buildings are mostly 5-face boxes (10 triangles). Never split.
//! 2. Whole buildings are appended to the current run while the run has
//!    fewer than `min_tris` triangles, or while the union stays inside
//!    `max_extent` metres in x and z with at most `max_tris` triangles.
//!    No merge may make the x or z span exceed `hard_extent`, and a single
//!    connected structure wider than it is cut at face boundaries (R2,
//!    N05-R1-08: harbour rail lines). Pieces keep the structure's class.
//! 3. Wet buildings (a vertex at or below the caller's water line) and
//!    river/lake surfaces (material 31) never share a run with anything
//!    else. Ribbon (24..=28) and ground plate (46, 48, 50, 65..=67) faces
//!    are flagged per run but do not cut it. Flags are ORed per building.
//! 4. 16-bit pages: every run starts at an even index (Metal index buffer
//!    offsets are 4-byte aligned). A parent with an odd start fails closed.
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

/// world::survey::static_dry: y > 1.0 is dry. Kept for A/B census only.
pub(crate) const SEA: fn(f32, f32) -> f32 = |_, _| 1.0;

/// R3 unified water line (decision R2/05, N05-R2-04): the more
/// conservative line V1 already uses. Never below the sea line 1.0.
pub(crate) fn shore_line(stage: Option<f64>) -> f32 {
    (stage.unwrap_or(0.).max(0.) as f32 + 1.).max(1.)
}

/// The single water line for V1, V2, V3 and the census: city lakes and
/// river from sky_world::kovik::stage (the same lattice world/kovik.rs
/// water() meshes), plus 1 m, never below the sea line.
pub(crate) fn shore(x: f32, z: f32) -> f32 {
    shore_line(sky_world::kovik::stage(f64::from(x), f64::from(z)))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default, Hash)]
pub(crate) struct Class {
    /// Some vertex at or below the water line: quays, slipways, piers.
    pub wet: bool,
    /// Contains a river/lake surface face (material 31).
    pub water: bool,
    /// Contains a road / crossing UV ribbon face (24..=28), coplanar with terrain.
    pub ribbon: bool,
    /// Contains a ground plate face (46, 48, 50..=52, 65..=67).
    pub ground: bool,
    /// Contains a face whose vertices disagree on, or lack, an integer
    /// material (N05-R2-06). Never an occluder.
    pub odd: bool,
}

impl Class {
    /// Only wet and water start a new run. Ribbon and ground plates are
    /// interleaved with buildings in every district (about 648 k faces);
    /// splitting on them multiplied the run count by 14 in the R2 census
    /// for no frustum benefit, so they are recorded as flags only.
    fn split(self) -> (bool, bool) {
        (self.wet, self.water)
    }
    /// Can the whole run serve as an occluder? Necessary, not sufficient:
    /// the user must still prove opacity and depth writes.
    pub(crate) fn may_occlude(self) -> bool {
        !self.wet && !self.water && !self.ribbon && !self.ground && !self.odd
    }
    /// R2 policy for an actual skip (Arm::V): wet and water runs are always
    /// drawn until V3 has a shoreline witness. Frustum proofs are unchanged.
    pub(crate) fn keep_r2(self) -> bool {
        self.wet || self.water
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
    /// No merge beyond this x or z span, even below `min_tris`.
    pub hard_extent: f32,
    pub max_tris: u32,
}

/// R2 default. Census numbers are in report.md (tools/sweep.py).
pub(crate) const DEFAULT: Params = Params {
    min_tris: 192,
    max_extent: 40.,
    hard_extent: 96.,
    max_tris: 2048,
};
/// Coarser alternative for a tighter draw budget.
pub(crate) const COARSE: Params = Params {
    min_tris: 384,
    max_extent: 64.,
    hard_extent: 160.,
    max_tris: 4096,
};
/// R1 behaviour (no hard limit), kept for the A/B census.
pub(crate) const R1: Params = Params {
    min_tris: 192,
    max_extent: 40.,
    hard_extent: f32::INFINITY,
    max_tris: 2048,
};

/// Same generation as the vertex and index buffers. `generation` is a
/// monotonic id assigned by the caller per Geometry (C05/C01 own it); the
/// digest covers every parent range and LOD reach bits.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Key {
    pub generation: u64,
    pub parents: u32,
    pub len: u32,
    pub digest: u64,
}

struct Fnv(u64);
impl Fnv {
    fn new() -> Self {
        Self(0xcbf2_9ce4_8422_2325)
    }
    fn eat(&mut self, x: u32) {
        for b in x.to_le_bytes() {
            self.0 ^= u64::from(b);
            self.0 = self.0.wrapping_mul(0x0000_0100_0000_01b3);
        }
    }
}

impl Key {
    pub(crate) fn of(tiles: &[Tile], len: u32, generation: u64) -> Option<Self> {
        let mut h = Fnv::new();
        for t in tiles {
            h.eat(t.far.start);
            h.eat(t.far.end);
            h.eat(t.reach.to_bits());
        }
        Some(Self {
            generation,
            parents: u32::try_from(tiles.len()).ok()?,
            len,
            digest: h.0,
        })
    }
}

/// Stable sample address inside one page: (parent index, run index).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub(crate) struct SampleId {
    pub parent: u32,
    pub run: u32,
}

pub(crate) struct Table {
    pub key: Key,
    /// FNV over every indexed position and material bit, once at build.
    /// For C05 audit only; never recomputed per frame.
    pub content: u64,
    first: Vec<u32>,
    runs: Vec<Run>,
}

impl Table {
    /// Call before every use. Any mismatch: the whole page takes path A.
    pub(crate) fn matches(&self, tiles: &[Tile], len: u32, generation: u64) -> bool {
        Key::of(tiles, len, generation).is_some_and(|k| k == self.key)
            && self.first.len() == tiles.len() + 1
    }
    pub(crate) fn parents(&self) -> usize {
        self.first.len().saturating_sub(1)
    }
    /// Layout part of `matches` (ranges and reach), generation not checked.
    pub(crate) fn matches_layout(&self, tiles: &[Tile]) -> bool {
        Key::of(tiles, self.key.len, self.key.generation).is_some_and(|k| k == self.key)
            && self.first.len() == tiles.len() + 1
    }
    /// Runs of one parent in original order. Read only.
    pub(crate) fn get(&self, parent: usize) -> Option<&[Run]> {
        let a = *self.first.get(parent)? as usize;
        let b = *self.first.get(parent + 1)? as usize;
        self.runs.get(a..b)
    }
    pub(crate) fn sample(&self, id: SampleId) -> Option<&Run> {
        self.get(id.parent as usize)?.get(id.run as usize)
    }
    /// Every sample of the page in original index order.
    pub(crate) fn samples(&self) -> impl Iterator<Item = (SampleId, &Run)> + '_ {
        (0..self.parents()).flat_map(move |p| {
            self.get(p)
                .unwrap_or(&[])
                .iter()
                .enumerate()
                .map(move |(r, run)| {
                    (
                        SampleId {
                            parent: p as u32,
                            run: r as u32,
                        },
                        run,
                    )
                })
        })
    }
    pub(crate) fn len(&self) -> usize {
        self.runs.len()
    }
}

/// Diagnostic helper (V3 ledgers, offline replay). Two samples join only
/// when the second starts exactly where the first ends (no seam) and both
/// are kept. Never reorders. NOT for the R2 main view: a skipped sample in
/// the middle would split an A draw; use vs_draws()/trim_draws() there.
pub(crate) fn coalesce<'a>(
    runs: impl Iterator<Item = (&'a Run, bool)>,
    mut draw: impl FnMut(Range<u32>),
) {
    let mut pending: Option<Range<u32>> = None;
    for (r, keep) in runs {
        if !keep {
            if let Some(p) = pending.take() {
                draw(p);
            }
            continue;
        }
        match &mut pending {
            Some(p) if p.end == r.ix.start => p.end = r.ix.end,
            _ => {
                if let Some(p) = pending.replace(r.ix.clone()) {
                    draw(p);
                }
            }
        }
    }
    if let Some(p) = pending {
        draw(p);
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

fn material(v: &Vertex) -> Option<u32> {
    let k = v.paint[3];
    (k.fract() == 0. && (0. ..=255.).contains(&k)).then_some(k as u32)
}

fn class_of(points: &[Vertex], wet_line: &impl Fn(f32, f32) -> f32) -> Class {
    // Every corner must carry the same integer material (N05-R2-06).
    let k = material(&points[0]);
    let odd = k.is_none() || points.iter().any(|v| material(v) != k);
    Class {
        wet: points.iter().any(|v| v.p[1] <= wet_line(v.p[0], v.p[2])),
        water: points.iter().any(|v| material(v) == Some(31)),
        ribbon: points.iter().any(|v| matches!(material(v), Some(24..=28))),
        ground: points
            .iter()
            .any(|v| matches!(material(v), Some(46 | 48 | 50..=52 | 65..=67))),
        odd,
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

fn span(b: &Box3) -> f32 {
    (b[3] - b[0]).max(b[5] - b[2])
}

/// Bit key with -0.0 folded into +0.0 (N05-R1-09).
fn key(p: [f32; 3]) -> [u32; 3] {
    p.map(|x| if x == 0. { 0 } else { x.to_bits() })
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
fn buildings(
    vertices: &[Vertex],
    indices: &[u32],
    parent: Range<u32>,
    wet_line: &impl Fn(f32, f32) -> f32,
) -> Option<Vec<Run>> {
    let mut out: Vec<Run> = Vec::new();
    let mut corners = Corners::default();
    let mut at = parent.start;
    while at < parent.end {
        let (n, points) = face(vertices, indices.get(at as usize..parent.end as usize)?)?;
        let class = class_of(points, wet_line);
        let joined = out
            .last()
            .is_some_and(|r| r.ix.end == at && points.iter().any(|v| corners.contains(&key(v.p))));
        if !joined {
            corners.clear();
            let p = points[0].p;
            out.push(Run {
                ix: at..at,
                bounds: [p[0], p[1], p[2], p[0], p[1], p[2]],
                class: Class::default(),
                buildings: 1,
            });
        }
        let r = out.last_mut()?;
        // Class belongs to the whole building: a quay wall that dips below
        // the water line makes its roof wet too, so a building is never split.
        r.class.wet |= class.wet;
        r.class.water |= class.water;
        r.class.ribbon |= class.ribbon;
        r.class.ground |= class.ground;
        r.class.odd |= class.odd;
        for v in points {
            grow(&mut r.bounds, v.p);
            corners.insert(key(v.p));
        }
        at = at.checked_add(n)?;
        r.ix.end = at;
    }
    (at == parent.end).then_some(out)
}

/// Step 1b (R2, N05-R1-08): a connected structure wider than `hard` (the
/// harbour rail lines reach 969 m in 01) is cut at face boundaries so that
/// each piece stays within `hard` unless a single face is wider. The pieces
/// keep the whole structure's class. Order and bytes are unchanged.
fn pieces(
    vertices: &[Vertex],
    indices: &[u32],
    b: Run,
    hard: f32,
    out: &mut Vec<Run>,
) -> Option<()> {
    if span(&b.bounds) <= hard {
        out.push(b);
        return Some(());
    }
    let mut at = b.ix.start;
    let mut cur: Option<Run> = None;
    while at < b.ix.end {
        let (n, points) = face(vertices, indices.get(at as usize..b.ix.end as usize)?)?;
        let p0 = points[0].p;
        let mut fb = [p0[0], p0[1], p0[2], p0[0], p0[1], p0[2]];
        for v in points {
            grow(&mut fb, v.p);
        }
        match &mut cur {
            Some(c) if span(&union(&c.bounds, &fb)) <= hard => {
                c.bounds = union(&c.bounds, &fb);
                c.ix.end = at + n;
            }
            _ => {
                if let Some(c) = cur.take() {
                    out.push(c);
                }
                cur = Some(Run {
                    ix: at..at + n,
                    bounds: fb,
                    class: b.class,
                    buildings: 0,
                });
            }
        }
        at += n;
    }
    let mut last = cur?;
    last.buildings = 1;
    out.push(last);
    Some(())
}

/// Steps 2–4 for one parent.
pub(crate) fn runs(
    vertices: &[Vertex],
    indices: &[u32],
    parent: Range<u32>,
    short: bool,
    p: Params,
    wet_line: &impl Fn(f32, f32) -> f32,
) -> Option<Vec<Run>> {
    if parent.is_empty() || parent.start % 3 != 0 || parent.end % 3 != 0 {
        return None;
    }
    // N05-R1-03: the first run of a 16-bit parent must be aligned too.
    if short && parent.start % 2 != 0 {
        return None;
    }
    let mut split: Vec<Run> = Vec::new();
    for b in buildings(vertices, indices, parent.clone(), wet_line)? {
        pieces(vertices, indices, b, p.hard_extent, &mut split)?;
    }
    let mut out: Vec<Run> = Vec::new();
    for b in split {
        if let Some(a) = out.last_mut() {
            let u = union(&a.bounds, &b.bounds);
            let tris = (b.ix.end - a.ix.start) / 3;
            let small = (a.ix.end - a.ix.start) / 3 < p.min_tris;
            let fits = span(&u) <= p.max_extent && tris <= p.max_tris;
            let bounded = span(&u) <= p.hard_extent;
            let misaligned = short && b.ix.start % 2 != 0;
            if a.class.split() == b.class.split() && bounded && (small || fits) || misaligned {
                a.bounds = u;
                a.ix.end = b.ix.end;
                a.buildings += b.buildings;
                // A forced (misaligned) join of different classes keeps the
                // union of flags, so it stays kept and never occludes.
                a.class.wet |= b.class.wet;
                a.class.water |= b.class.water;
                a.class.ribbon |= b.class.ribbon;
                a.class.ground |= b.class.ground;
                a.class.odd |= b.class.odd;
                continue;
            }
        }
        out.push(b);
    }
    // A tiny compatible tail joins its predecessor within the hard limit.
    if out.len() > 1 {
        let n = out.len();
        let (a, t) = (&out[n - 2], &out[n - 1]);
        if (t.ix.end - t.ix.start) / 3 < p.min_tris
            && a.class.split() == t.class.split()
            && span(&union(&a.bounds, &t.bounds)) <= p.hard_extent
        {
            let t = out.pop()?;
            let a = out.last_mut()?;
            a.bounds = union(&a.bounds, &t.bounds);
            a.ix.end = t.ix.end;
            a.buildings += t.buildings;
            a.class.ribbon |= t.class.ribbon;
            a.class.ground |= t.class.ground;
            a.class.odd |= t.class.odd;
        }
    }
    (check(&out, &parent) && out.iter().all(|r| !short || r.ix.start % 2 == 0)).then_some(out)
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
/// `short` is derived from the vertex count (16-bit index buffer). A caller
/// that knows the real GPU index width, or that builds logical runs for a
/// page whose 16-bit parents start at odd offsets (V1 page 3, VO witness
/// only), must use `table_short` (N05-R3-05 item 5).
pub(crate) fn table(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    p: Params,
    generation: u64,
    wet_line: impl Fn(f32, f32) -> f32,
) -> Option<Table> {
    table_short(
        vertices,
        indices,
        tiles,
        vertices.len() <= 65536,
        p,
        generation,
        wet_line,
    )
}

/// As `table`, with the alignment rule chosen by the caller: `short` true
/// enforces even starts (16-bit GPU indices), false accepts any start (u32
/// indices, or logical-only runs that are never submitted).
pub(crate) fn table_short(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    short: bool,
    p: Params,
    generation: u64,
    wet_line: impl Fn(f32, f32) -> f32,
) -> Option<Table> {
    let len = u32::try_from(indices.len()).ok()?;
    if tiles.is_empty() || len == 0 {
        return None;
    }
    let mut first = Vec::new();
    first.try_reserve_exact(tiles.len().checked_add(1)?).ok()?;
    let mut all: Vec<Run> = Vec::new();
    let mut at = 0;
    for t in tiles {
        if t.far.start != at || t.far.end > len {
            return None;
        }
        first.push(u32::try_from(all.len()).ok()?);
        all.extend(runs(vertices, indices, t.far.clone(), short, p, &wet_line)?);
        at = t.far.end;
    }
    if at != len {
        return None;
    }
    first.push(u32::try_from(all.len()).ok()?);
    let mut h = Fnv::new();
    for &i in indices {
        let v = vertices.get(i as usize)?;
        for x in key(v.p) {
            h.eat(x);
        }
        h.eat(v.paint[3].to_bits());
    }
    Some(Table {
        key: Key::of(tiles, len, generation)?,
        content: h.0,
        first,
        runs: all,
    })
}

// ---------------------------------------------------------------------------
// R2 logical cuts (device P0, D/images/b219/cut219.csv). Physical split
// draws changed 64,172 pixels (peak 79) on CBD window glass across five
// photos. Runs are therefore *logical* only: the main view always submits
// A's own coalesced ranges (scene.rs subset()). VS rebuilds those ranges
// from the runs and must equal them exactly. A later V variant may only
// trim a skippable prefix or suffix off an A draw, or drop a whole A draw;
// it never splits one, so every kept triangle stays in the same draw with
// the same neighbours as in A.

/// Exactly scene.rs subset(): coalesce visible parents whose ranges touch.
pub(crate) fn a_draws<'t>(tiles: impl Iterator<Item = &'t Tile>) -> Vec<Range<u32>> {
    let mut out: Vec<Range<u32>> = Vec::new();
    let mut ix: Range<u32> = 0..0;
    for t in tiles {
        if ix.end != t.far.start {
            if !ix.is_empty() {
                out.push(ix);
            }
            ix = t.far.clone();
        } else {
            ix.end = t.far.end;
        }
    }
    if !ix.is_empty() {
        out.push(ix);
    }
    out
}

/// Per-frame digest of a submission list (FNV over every start and end).
pub(crate) fn digest(draws: &[Range<u32>]) -> u64 {
    let mut h = Fnv::new();
    h.eat(draws.len() as u32);
    for d in draws {
        h.eat(d.start);
        h.eat(d.end);
    }
    h.0
}

/// VS: rebuild the submission from the logical runs of the selected parents
/// (in order) and hard-check it against A. Err means: draw A, count a
/// failure; never draw the rebuilt list.
pub(crate) fn vs_draws(
    table: &Table,
    tiles: &[Tile],
    selected: &[usize],
) -> Result<Vec<Range<u32>>, &'static str> {
    if selected.windows(2).any(|w| w[0] >= w[1]) {
        return Err("selection out of order");
    }
    // N05-R2-04: reject before any indexing.
    if selected
        .iter()
        .any(|&i| i >= tiles.len() || i >= table.parents())
    {
        return Err("missing tile");
    }
    if !table.matches_layout(tiles) {
        return Err("table does not match tiles");
    }
    let a = a_draws(selected.iter().map(|&i| &tiles[i]));
    let mut rebuilt: Vec<Range<u32>> = Vec::new();
    for &i in selected {
        let runs = table.get(i).ok_or("missing parent")?;
        if !check(runs, &tiles.get(i).ok_or("missing tile")?.far) {
            return Err("runs do not tile the parent");
        }
        for r in runs {
            match rebuilt.last_mut() {
                Some(d) if d.end == r.ix.start => d.end = r.ix.end,
                _ => rebuilt.push(r.ix.clone()),
            }
        }
    }
    if rebuilt != a {
        return Err("rebuilt submission differs from A");
    }
    Ok(rebuilt)
}

/// V candidate: within each A draw, drop the longest prefix and suffix made
/// of whole skippable samples; drop the draw when all are skippable.
/// `skip(parent, run)` must be a per-frame proof (e.g. strictly outside one
/// frustum side) and false for keep_r2() runs. Never splits a draw.
pub(crate) fn trim_draws(
    table: &Table,
    tiles: &[Tile],
    selected: &[usize],
    mut skip: impl FnMut(usize, usize, &Run) -> bool,
) -> Result<Vec<Range<u32>>, &'static str> {
    let a = vs_draws(table, tiles, selected)?;
    // Samples in submission order with their verdicts.
    let mut flat: Vec<(Range<u32>, bool)> = Vec::new();
    for &i in selected {
        for (k, r) in table.get(i).ok_or("missing parent")?.iter().enumerate() {
            flat.push((r.ix.clone(), !r.class.keep_r2() && skip(i, k, r)));
        }
    }
    let mut out = Vec::new();
    let mut at = 0;
    for d in &a {
        let first = at;
        while at < flat.len() && flat[at].0.end <= d.end {
            at += 1;
        }
        let group = &flat[first..at];
        if group.first().map(|g| g.0.start) != Some(d.start)
            || group.last().map(|g| g.0.end) != Some(d.end)
        {
            return Err("samples do not tile the A draw");
        }
        let lo = group.iter().position(|g| !g.1);
        let hi = group.iter().rposition(|g| !g.1);
        if let (Some(lo), Some(hi)) = (lo, hi) {
            out.push(group[lo].0.start..group[hi].0.end);
        }
    }
    if !trimmed_from(&a, &out) {
        return Err("trim check failed");
    }
    Ok(out)
}

/// Hard assertion for V: `out` is A with some draws removed and the rest
/// shortened at either end only; same order, never more draws than A;
/// every bound on a triangle boundary (N05-R2-06).
pub(crate) fn trimmed_from(a: &[Range<u32>], out: &[Range<u32>]) -> bool {
    trimmed_from_aligned(a, out, false)
}

/// As `trimmed_from`, and for a 16-bit page every start is even (Metal
/// index buffer offset alignment).
pub(crate) fn trimmed_from_aligned(a: &[Range<u32>], out: &[Range<u32>], short: bool) -> bool {
    let mut j = 0;
    for d in out {
        if d.is_empty() || d.start % 3 != 0 || d.end % 3 != 0 || short && d.start % 2 != 0 {
            return false;
        }
        while j < a.len() && !(a[j].start <= d.start && d.end <= a[j].end) {
            j += 1;
        }
        if j == a.len() {
            return false;
        }
        j += 1; // at most one output per A draw
    }
    true
}

// ---------------------------------------------------------------------------
// J05-01 bypass only. Decision R1/05: "保守双源标记仅旁路". Nothing here may
// change what the main view draws; V1/V3 may record it next to a sample.

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct OccluderQuad {
    /// Inset corners, same winding as the source face.
    pub v: [[f32; 3]; 4],
    /// Area of the inset quad, m².
    pub area: f32,
}

pub(crate) const OCC_INSET: f64 = 0.20;
pub(crate) const OCC_MIN_AREA: f64 = 100.;
pub(crate) const OCC_PLANAR: f64 = 1e-3;

fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn norm(a: [f64; 3]) -> Option<[f64; 3]> {
    let l = dot(a, a).sqrt();
    (l > 1e-9 && l.is_finite()).then(|| [a[0] / l, a[1] / l, a[2] / l])
}

/// Planar strictly convex quad of one face, shrunk by OCC_INSET in its own
/// plane. None for anything degenerate, non-planar, non-convex or small.
fn inset_quad(q: [[f32; 3]; 4]) -> Option<OccluderQuad> {
    let p = q.map(|v| v.map(f64::from));
    let n = norm(cross(sub(p[1], p[0]), sub(p[2], p[0])))?;
    if dot(sub(p[3], p[0]), n).abs() > OCC_PLANAR {
        return None;
    }
    for i in 0..4 {
        let e0 = sub(p[(i + 1) % 4], p[i]);
        let e1 = sub(p[(i + 2) % 4], p[(i + 1) % 4]);
        if dot(cross(e0, e1), n) <= 1e-9 {
            return None;
        }
    }
    let mut out = [[0f64; 3]; 4];
    for i in 0..4 {
        let prev = sub(p[i], p[(i + 3) % 4]);
        let next = sub(p[(i + 1) % 4], p[i]);
        // Counter-clockwise about n: n x e points inside.
        let a = norm(cross(n, prev))?;
        let b = norm(cross(n, next))?;
        let d = 1. + dot(a, b);
        if d < 1e-3 {
            return None;
        }
        let k = OCC_INSET / d;
        out[i] = [
            p[i][0] + k * (a[0] + b[0]),
            p[i][1] + k * (a[1] + b[1]),
            p[i][2] + k * (a[2] + b[2]),
        ];
    }
    for i in 0..4 {
        let e0 = sub(out[(i + 1) % 4], out[i]);
        let e1 = sub(out[(i + 2) % 4], out[(i + 1) % 4]);
        if dot(cross(e0, e1), n) <= 1e-9 {
            return None;
        }
    }
    let area = 0.5 * dot(cross(sub(out[2], out[0]), sub(out[3], out[1])), n);
    (area >= OCC_MIN_AREA).then(|| OccluderQuad {
        v: out.map(|v| v.map(|x| x as f32)),
        area: area as f32,
    })
}

/// Up to `k` largest inset quads of a run. Empty for wet or water runs;
/// ribbon, ground-plate and water faces are never extracted.
pub(crate) fn occluders(
    vertices: &[Vertex],
    indices: &[u32],
    run: &Run,
    k: usize,
) -> Vec<OccluderQuad> {
    let mut out: Vec<OccluderQuad> = Vec::new();
    if run.class.wet || run.class.water || k == 0 {
        return out;
    }
    let mut at = run.ix.start;
    while at < run.ix.end {
        let Some((n, points)) = indices
            .get(at as usize..run.ix.end as usize)
            .and_then(|ix| face(vertices, ix))
        else {
            return Vec::new();
        };
        let c = class_of(points, &|_, _| f32::NEG_INFINITY);
        if points.len() == 4 && !c.water && !c.ribbon && !c.ground {
            if let Some(q) = inset_quad([points[0].p, points[1].p, points[2].p, points[3].p]) {
                out.push(q);
            }
        }
        at += n;
    }
    // Largest first; ties keep source order (stable sort).
    out.sort_by(|a, b| b.area.total_cmp(&a.area));
    out.truncate(k);
    out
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
        hard_extent: f32::INFINITY,
        max_tris: 0,
    };
    const BIG: Params = Params {
        min_tris: 100_000,
        max_extent: 1e9,
        hard_extent: f32::INFINITY,
        max_tris: u32::MAX,
    };
    fn all(ix: &[u32]) -> Range<u32> {
        0..ix.len() as u32
    }

    #[test]
    fn a_block_is_one_building_and_separate_blocks_split() {
        let (vs, ix) = street(5, 20., 5., 1.);
        let r = runs(&vs, &ix, all(&ix), false, ONE, &SEA).unwrap();
        assert_eq!(r.len(), 5);
        assert!(r.iter().all(|r| r.ix.len() == 30 && r.buildings == 1));
    }

    #[test]
    fn runs_concatenate_to_the_parent_and_boxes_are_exact() {
        let (vs, ix) = street(40, 11., 3., 1.);
        for p in [DEFAULT, COARSE, R1, ONE] {
            let r = runs(&vs, &ix, all(&ix), false, p, &SEA).unwrap();
            assert!(check(&r, &all(&ix)));
            let joined: Vec<u32> = r
                .iter()
                .flat_map(|r| ix[r.ix.start as usize..r.ix.end as usize].to_vec())
                .collect();
            assert_eq!(joined, ix);
            for run in &r {
                let mut b = [f32::INFINITY; 6];
                b[3..].fill(f32::NEG_INFINITY);
                for &i in &ix[run.ix.start as usize..run.ix.end as usize] {
                    grow(&mut b, vs[i as usize].p);
                }
                assert_eq!(b, run.bounds);
            }
        }
    }

    #[test]
    fn hard_extent_bounds_every_run_even_below_the_minimum() {
        // Sparse harbour: 12 blocks 60 m apart, far below min_tris.
        let (vs, ix) = street(12, 60., 3., 1.);
        let r1 = runs(&vs, &ix, all(&ix), false, R1, &SEA).unwrap();
        assert_eq!(r1.len(), 1);
        let d = runs(&vs, &ix, all(&ix), false, DEFAULT, &SEA).unwrap();
        assert!(d.len() > 1);
        assert!(d
            .iter()
            .all(|r| span(&r.bounds) <= DEFAULT.hard_extent || r.buildings == 1));
    }

    #[test]
    fn a_long_connected_structure_is_cut_into_pieces() {
        // 40 m quads sharing edges along x: one 1.6 km connected "rail".
        let (mut vs, mut ix) = (vec![], vec![]);
        for i in 0..40 {
            let x = i as f32 * 40.;
            quad(
                &mut vs,
                &mut ix,
                [
                    Vec3::new(x, 3., 0.),
                    Vec3::new(x + 40., 3., 0.),
                    Vec3::new(x + 40., 3., 6.),
                    Vec3::new(x, 3., 6.),
                ],
                25.,
            );
        }
        let one = runs(&vs, &ix, all(&ix), false, ONE, &SEA).unwrap();
        assert_eq!(one.len(), 1, "connected under the R2 corner rule");
        let d = runs(&vs, &ix, all(&ix), false, DEFAULT, &SEA).unwrap();
        assert!(d.len() >= 16);
        assert!(d.iter().all(|r| span(&r.bounds) <= DEFAULT.hard_extent));
        assert!(d.iter().all(|r| r.class.ribbon));
        assert!(check(&d, &all(&ix)));
        assert_eq!(d.iter().map(|r| r.buildings).sum::<u32>(), 1);
    }

    #[test]
    fn extent_and_minimum_control_the_merge() {
        let (vs, ix) = street(80, 11., 3., 1.);
        let open = Params {
            hard_extent: f32::INFINITY,
            ..COARSE
        };
        let c = runs(&vs, &ix, all(&ix), false, open, &SEA).unwrap();
        assert!(c.iter().all(|r| r.ix.len() / 3 >= 384 || r.ix == all(&ix)));
        let d = runs(&vs, &ix, all(&ix), false, R1, &SEA).unwrap();
        assert!(d.iter().all(|r| r.ix.len() / 3 >= 192 || r.ix == all(&ix)));
        assert!(d.len() >= c.len() && c.len() > 1);
        // With its hard limit COARSE never exceeds 160 m (8 m blocks).
        let h = runs(&vs, &ix, all(&ix), false, COARSE, &SEA).unwrap();
        assert!(h.iter().all(|r| span(&r.bounds) <= COARSE.hard_extent));
    }

    #[test]
    fn classes_stay_apart_and_follow_the_water_line() {
        let mut vs = vec![];
        let mut ix = vec![];
        let mut add = |(w, wi): (Vec<Vertex>, Vec<u32>)| {
            let base = vs.len() as u32;
            vs.extend(w);
            ix.extend(wi.iter().map(|i| i + base));
        };
        add(street(3, 20., 5., 1.)); // dry
        add(street(3, 20., -2., 1.)); // sea wet
        add(street(3, 20., 5., 31.)); // river surface
        add(street(3, 20., 5., 28.)); // crossing ribbon, flag only
        add(street(3, 20., 19., 46.)); // ground plate on a 19 m lake bank
        let r = runs(&vs, &ix, all(&ix), false, BIG, &SEA).unwrap();
        assert_eq!(
            r.len(),
            4,
            "dry | wet | water | dry with ribbon+ground flags"
        );
        let lake = |_: f32, _: f32| 20.8 + 1.;
        let w = runs(&vs, &ix, all(&ix), false, BIG, &lake).unwrap();
        // Under the lake line every street at y <= 21.8 is wet.
        assert!(w.iter().all(|r| r.class.wet));
        assert!(r[1].class.wet && r[1].class.keep_r2() && !r[1].class.may_occlude());
        assert!(r[2].class.water && r[2].class.keep_r2() && !r[2].class.may_occlude());
        assert!(r[3].class.ribbon && r[3].class.ground && !r[3].class.keep_r2());
        assert!(!r[3].class.may_occlude() && r[0].class.may_occlude());
    }

    #[test]
    fn negative_zero_does_not_split_a_building() {
        assert_eq!(key([-0.0, 1., -0.0]), key([0., 1., 0.]));
        assert_ne!(key([1., 0., 0.]), key([-1., 0., 0.]));
        // Two triangles whose only shared corner is (0, 5, 0) vs (-0, 5, 0).
        let vs = vec![
            v([0., 5., 0.], 1.),
            v([1., 5., 0.], 1.),
            v([0., 6., 0.], 1.),
            v([-0.0, 5., 0.], 1.),
            v([0., 6., -1.], 1.),
            v([-0.0, 7., -1.], 1.),
        ];
        let ix = vec![0, 1, 2, 3, 4, 5];
        let r = runs(&vs, &ix, all(&ix), false, ONE, &SEA).unwrap();
        assert_eq!(r.len(), 1);
    }

    #[test]
    fn short_pages_cut_only_at_even_offsets_and_reject_odd_parents() {
        let (mut vs, mut ix) = (vec![], vec![]);
        for i in 0..9 {
            let i0 = vs.len() as u32;
            let x = i as f32 * 30.;
            vs.extend([[x, 5., 0.], [x + 1., 5., 0.], [x, 6., 0.]].map(|p| v(p, 1.)));
            ix.extend([i0, i0 + 1, i0 + 2]);
        }
        let r = runs(&vs, &ix, all(&ix), true, ONE, &SEA).unwrap();
        assert!(r.iter().all(|r| r.ix.start % 2 == 0));
        // N05-R1-03: two parents meeting at index 3.
        let tiles = vec![tile(0..3), tile(3..27)];
        assert!(table(&vs, &ix, &tiles, DEFAULT, 1, SEA).is_none());
        assert!(table(&vs, &ix, &[tile(0..6), tile(6..27)], DEFAULT, 1, SEA).is_some());
    }

    #[test]
    fn unexpected_layout_or_moving_parts_fail_closed() {
        let (mut vs, ix) = street(2, 20., 5., 1.);
        let mut bad = ix.clone();
        bad.swap(0, 1);
        assert!(runs(&vs, &bad, all(&bad), false, DEFAULT, &SEA).is_none());
        vs[3].part = 4.; // lamp: place() moves it
        assert!(runs(&vs, &ix, all(&ix), false, DEFAULT, &SEA).is_none());
        vs[3].part = 3.5;
        vs[3].p[0] = f32::NAN;
        assert!(runs(&vs, &ix, all(&ix), false, DEFAULT, &SEA).is_none());
    }

    #[test]
    fn key_tracks_layout_lod_and_generation() {
        let (vs, ix) = street(20, 11., 3., 1.);
        let n = ix.len() as u32;
        let half = (n / 2 / 6) * 6;
        let tiles = vec![tile(0..half), tile(half..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT, 7, SEA).unwrap();
        assert!(t.matches(&tiles, n, 7));
        assert!(!t.matches(&tiles, n, 8));
        assert!(check(t.get(0).unwrap(), &(0..half)) && check(t.get(1).unwrap(), &(half..n)));
        assert!(t.get(2).is_none());
        assert!(!t.matches(&[tile(0..half + 6), tile(half + 6..n)], n, 7));
        let mut lod = vec![tile(0..half), tile(half..n)];
        lod[1].reach = 2500.;
        assert!(!t.matches(&lod, n, 7));
        assert!(table(&vs, &ix, &[tile(0..half)], DEFAULT, 7, SEA).is_none());
        // Same layout, moved geometry: same Key, different content digest.
        let mut moved = vs.clone();
        moved[0].p[1] += 1.;
        let u = table(&moved, &ix, &tiles, DEFAULT, 7, SEA).unwrap();
        assert_eq!(u.key, t.key);
        assert_ne!(u.content, t.content);
    }

    #[test]
    fn samples_are_in_order_and_split_draw_is_identical() {
        let (vs, ix) = street(60, 11., 3., 1.);
        let n = ix.len() as u32;
        let tiles = vec![tile(0..600), tile(600..1200), tile(1200..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT, 1, SEA).unwrap();
        let mut at = 0;
        let mut count = 0;
        for (id, r) in t.samples() {
            assert_eq!(r.ix.start, at);
            assert_eq!(t.sample(id), Some(r));
            at = r.ix.end;
            count += 1;
        }
        assert_eq!((at, count), (n, t.len()));
        // VS: split full draw issues exactly the parent bytes.
        let mut drawn = vec![];
        for p in 0..t.parents() {
            for r in t.get(p).unwrap() {
                drawn.extend_from_slice(&ix[r.ix.start as usize..r.ix.end as usize]);
            }
        }
        assert_eq!(drawn, ix);
        // Coalesce: all kept, no seams -> one draw; a skipped sample splits.
        let mut draws = vec![];
        coalesce(t.samples().map(|(_, r)| (r, true)), |d| draws.push(d));
        assert_eq!(draws, vec![0..n]);
        let skip = t.samples().nth(1).unwrap().0;
        let mut draws = vec![];
        coalesce(t.samples().map(|(id, r)| (r, id != skip)), |d| {
            draws.push(d)
        });
        assert_eq!(draws.len(), 2);
        // A seam (non-adjacent order) is never merged.
        let picked: Vec<&Run> = t.samples().map(|(_, r)| r).step_by(2).collect();
        let mut draws = vec![];
        coalesce(picked.iter().map(|r| (*r, true)), |d| draws.push(d));
        assert_eq!(draws.len(), picked.len());
    }

    #[test]
    fn vs_rebuilds_exactly_the_a_submission() {
        let (vs, ix) = street(60, 11., 3., 1.);
        let n = ix.len() as u32;
        let tiles = vec![tile(0..600), tile(600..1200), tile(1200..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT, 1, SEA).unwrap();
        assert!(t.len() > tiles.len(), "logical runs are finer than parents");
        for sel in [vec![0, 1, 2], vec![0, 2], vec![1], vec![]] {
            let a = a_draws(sel.iter().map(|&i| &tiles[i]));
            let v = vs_draws(&t, &tiles, &sel).unwrap();
            assert_eq!(v, a);
            assert_eq!(digest(&v), digest(&a));
        }
        assert_eq!(a_draws(tiles.iter()), vec![0..n]);
        assert_eq!(
            a_draws([&tiles[0], &tiles[2]].into_iter()),
            vec![0..600, 1200..n]
        );
        assert!(vs_draws(&t, &tiles, &[2, 0]).is_err());
        let other = vec![tile(0..606), tile(606..1200), tile(1200..n)];
        assert!(vs_draws(&t, &other, &[0, 1]).is_err());
    }

    #[test]
    fn trim_only_shortens_or_drops_a_draws() {
        let (vs, ix) = street(60, 11., 3., 1.);
        let n = ix.len() as u32;
        let tiles = vec![tile(0..600), tile(600..1200), tile(1200..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT, 1, SEA).unwrap();
        let all3 = [0, 1, 2];
        let a = vs_draws(&t, &tiles, &all3).unwrap();
        // Nothing skipped: identical to A.
        assert_eq!(trim_draws(&t, &tiles, &all3, |_, _, _| false).unwrap(), a);
        // Everything skipped: no draw.
        assert!(trim_draws(&t, &tiles, &all3, |_, _, _| true)
            .unwrap()
            .is_empty());
        // Middle samples skipped: A is not split, the draw stays whole.
        let total = t.len();
        let mut k = 0;
        let mid = trim_draws(&t, &tiles, &all3, |_, _, _| {
            k += 1;
            k > 1 && k < total
        })
        .unwrap();
        assert_eq!(mid, a, "a hole in the middle is drawn");
        // First parent skipped: prefix trim of the single A draw.
        let pre = trim_draws(&t, &tiles, &all3, |p, _, _| p == 0).unwrap();
        assert_eq!(pre, vec![600..n]);
        assert!(trimmed_from(&a, &pre));
        assert!(!trimmed_from(&a, &[0..300, 600..n]), "a split is rejected");
        assert!(!trimmed_from(&[0..600], &[0..1200]));
    }

    #[test]
    fn table_short_matches_v1_page3_contract() {
        // 16-bit page whose second parent starts at an odd index.
        let (mut vs, mut ix) = (vec![], vec![]);
        for i in 0..9 {
            let i0 = vs.len() as u32;
            let x = i as f32 * 30.;
            vs.extend([[x, 5., 0.], [x + 1., 5., 0.], [x, 6., 0.]].map(|p| v(p, 1.)));
            ix.extend([i0, i0 + 1, i0 + 2]);
        }
        let tiles = vec![tile(0..3), tile(3..27)];
        assert!(table(&vs, &ix, &tiles, DEFAULT, 1, SEA).is_none());
        let t = table_short(&vs, &ix, &tiles, false, DEFAULT, 1, SEA).unwrap();
        assert!(check(t.get(1).unwrap(), &(3..27)));
        // Same answer as V1's per-parent call with short && !unaligned_parent.
        let direct = runs(&vs, &ix, 3..27, false, DEFAULT, &SEA).unwrap();
        assert_eq!(t.get(1).unwrap(), &direct[..]);
    }

    #[test]
    fn r3_guards_bounds_alignment_and_three_vertex_material() {
        let (vs, ix) = street(20, 11., 3., 1.);
        let n = ix.len() as u32;
        let tiles = vec![tile(0..300), tile(300..n)];
        let t = table(&vs, &ix, &tiles, DEFAULT, 1, SEA).unwrap();
        assert_eq!(vs_draws(&t, &tiles, &[2]), Err("missing tile"));
        assert!(vs_draws(&t, &tiles[..1], &[0]).is_err());
        assert!(trim_draws(&t, &tiles, &[5], |_, _, _| true).is_err());
        assert!(!trimmed_from(&[0..6], &[1..4]));
        assert!(trimmed_from(&[0..12], &[3..9]));
        assert!(!trimmed_from_aligned(&[0..12], &[3..9], true));
        assert!(trimmed_from_aligned(&[0..12], &[6..12], true));
        // One corner with another material: odd, never an occluder.
        let mut bad = vs.clone();
        bad[1].paint[3] = 2.;
        let r = runs(&bad, &ix, 0..30, false, ONE, &SEA).unwrap();
        assert!(r[0].class.odd && !r[0].class.may_occlude());
        bad[1].paint[3] = 1.5;
        let r = runs(&bad, &ix, 0..30, false, ONE, &SEA).unwrap();
        assert!(r[0].class.odd);
        // 51 and 52 are ground plates.
        let (g, gi) = street(1, 20., 5., 52.);
        let r = runs(&g, &gi, all(&gi), false, ONE, &SEA).unwrap();
        assert!(r[0].class.ground && !r[0].class.may_occlude());
        // Water line: never below the sea line, stage + 1 above it.
        assert_eq!(shore_line(None), 1.);
        assert_eq!(shore_line(Some(-3.)), 1.);
        assert_eq!(shore_line(Some(19.6)), 20.6);
    }

    #[test]
    fn occluder_quads_are_inset_planar_and_bypass_only_eligible() {
        let (mut vs, mut ix) = (vec![], vec![]);
        block(
            &mut vs,
            &mut ix,
            Vec3::new(0., 5., 0.),
            Vec3::new(30., 20., 12.),
            1.,
        );
        let r = runs(&vs, &ix, all(&ix), false, ONE, &SEA).unwrap();
        let q = occluders(&vs, &ix, &r[0], 3);
        // Walls 30x20 = 600 m², 12x20 = 240 m², roof 360 m².
        assert_eq!(q.len(), 3);
        assert!(q[0].area >= q[1].area && q[1].area >= q[2].area);
        let a = (30. - 0.4) * (20. - 0.4);
        assert!((q[0].area - a).abs() < 0.01, "{}", q[0].area);
        // Inset corners stay inside the source box.
        for o in &q {
            for p in o.v {
                for j in 0..3 {
                    assert!(p[j] >= r[0].bounds[j] - 1e-4 && p[j] <= r[0].bounds[j + 3] + 1e-4);
                }
            }
        }
        // Small blocks and wet runs give none.
        let (vs2, ix2) = street(1, 20., 5., 1.);
        let r2 = runs(&vs2, &ix2, all(&ix2), false, ONE, &SEA).unwrap();
        assert!(occluders(&vs2, &ix2, &r2[0], 3).is_empty());
        let mut wet = r[0].clone();
        wet.class.wet = true;
        assert!(occluders(&vs, &ix, &wet, 3).is_empty());
        // Non-planar quad is rejected.
        assert!(
            inset_quad([[0., 0., 0.], [20., 0., 0.], [20., 20., 0.1], [0., 20., 0.]]).is_none()
        );
    }
}
