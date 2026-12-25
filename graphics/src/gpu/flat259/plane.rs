//! Flat parts of roofs and walls with fewer triangles, and the proof for each.
//! Nothing here touches the GPU.
//!
//! A patch replaces some triangles of one tile by fewer. Both sets have the
//! same directed outline, corner by corner, and all their triangles face the
//! same way when one coordinate is dropped. The outline then fixes how often
//! any place inside is covered, so both sets cover the same places equally
//! often. Over any such place both surfaces lie between the lowest and the
//! highest corner, measured from one common slope. That span is the error: a
//! true bound in metres in both directions, taken against the shipping mesh
//! and not against another level. It needs no search and never adds up.
//!
//! The outline is untouched, so a patch meets its neighbours exactly, whatever
//! level they show. The error therefore stays inside the patch, and a level is
//! chosen for each cell of a tile by that cell alone.
//!
//! `certify` checks all of this again when a file is loaded.
use crate::world::{survey::FacadeVertex, Tile, Vertex};
use glam::{DVec3, Mat4, Vec3, Vec4};
use std::{collections::HashMap, ops::Range};

pub(super) const LEVELS: usize = 3;
/// Metres and degrees that a level may differ. Far away metres vanish, but a
/// wrong shade does not, so the angles stay small at every level.
pub(super) const LIMITS: [(f64, f64); LEVELS] = [(0.002, 0.1), (0.03, 0.5), (0.12, 1.)];
/// Plain masonry, timber, metal roofing. No glass, no window courses, nothing
/// that shines or moves. Roof tiles (60) only with a stored normal, see `sort`.
const MATERIALS: [i8; 10] = [38, 39, 40, 41, 42, 43, 44, 45, 60, 64];
/// Everything nearer than this is drawn from the shipping triangles.
pub(super) const GUARD: f32 = 500.;
pub(super) const SLACK: f32 = 0.5;
/// Twice the smallest projected area of a triangle, in square metres.
const AREA: f64 = 1e-7;
/// Draws for one tile at most. Beyond it the whole tile takes its finest level.
pub(super) const RUNS: usize = 6;
/// Triangles that a tile has to save, and each draw after the first. A guess,
/// not measured on any device.
const LEAST: u32 = 1000;
const EACH: u32 = 500;
/// A page that saves less than this many percent is left alone.
const PERCENT: usize = 3;

pub(super) type Place = [u32; 3];
pub(super) type Key = [u8; 12];
pub(super) fn place(v: &Vertex) -> Place {
    // Both zeros are the same place.
    v.p.map(|x| (x + 0.).to_bits())
}
/// Everything of a vertex that the shader sees, but for the position.
pub(super) fn key(v: &Vertex) -> Key {
    let b: [u8; 24] = bytemuck::cast(FacadeVertex::encode(v));
    std::array::from_fn(|k| b[12 + k])
}
/// The shader takes the normal from the triangle itself.
fn derived(k: &Key) -> bool {
    k[..3] == [0; 3]
}
pub(super) fn allowed(k: &Key) -> bool {
    let material = k[3] as i8;
    MATERIALS.contains(&material) && !(material == 60 && derived(k))
}
/// On which side of the thresholds in `wall_finish` and `ground_radiance` a
/// normal lies. Crossing one would turn a texture by a right angle.
fn sort(n: DVec3, material: i8) -> [bool; 5] {
    let n = n.abs();
    [n.x > n.z, n.y > 0.71, n.y > 0.9, material == 45 && n.y > 0.999, material == 45 && n.x > 0.001]
}
pub(super) fn at(v: &Vertex) -> DVec3 {
    Vec3::from(v.p).as_dvec3()
}

#[derive(Clone, Debug, Default, PartialEq)]
pub(super) struct Patch {
    pub tile: u32,
    pub cell: u32,
    pub level: u32,
    /// The coordinate that is dropped, and its slope along the next two.
    pub axis: u32,
    pub slope: [f32; 2],
    /// Triangles of the page.
    pub source: Vec<u32>,
    /// Vertices of the page, three for each new triangle.
    pub corners: Vec<u32>,
}
/// The two kept coordinates, and the height over the common slope.
pub(super) fn frame(p: DVec3, axis: usize, slope: [f32; 2]) -> DVec3 {
    let (u, v) = (p[(axis + 1) % 3], p[(axis + 2) % 3]);
    DVec3::new(u, v, p[axis] - f64::from(slope[0]) * u - f64::from(slope[1]) * v)
}
fn turn(t: [DVec3; 3]) -> f64 {
    let (a, b) = (t[1] - t[0], t[2] - t[0]);
    a.x * b.y - a.y * b.x
}

/// Checks a patch against the shipping mesh and returns its error in metres.
pub(super) fn certify(vertices: &[Vertex], indices: &[u32], p: &Patch) -> Result<f32, &'static str> {
    let Some(&(metres, degrees)) = LIMITS.get(p.level as usize) else {
        return Err("unknown level");
    };
    if p.axis > 2 || !p.slope.iter().all(|s| s.is_finite() && s.abs() <= 1.01) {
        return Err("bad slope");
    }
    if p.source.is_empty() || p.corners.is_empty() || p.corners.len() % 3 != 0 {
        return Err("empty patch");
    }
    if p.source.iter().any(|&t| t as usize >= indices.len() / 3)
        || p.corners.iter().any(|&i| i as usize >= vertices.len())
    {
        return Err("number outside the page");
    }
    let old = p.source.iter().map(|&t| {
        let i = t as usize * 3;
        [indices[i], indices[i + 1], indices[i + 2]]
    });
    let new = p.corners.chunks_exact(3).map(|t| [t[0], t[1], t[2]]);
    let first = key(&vertices[indices[p.source[0] as usize * 3] as usize]);
    if !allowed(&first) {
        return Err("material is not plain");
    }
    let axis = p.axis as usize;
    let mut plane = DVec3::ZERO;
    plane[axis] = 1.;
    plane[(axis + 1) % 3] = -f64::from(p.slope[0]);
    plane[(axis + 2) % 3] = -f64::from(p.slope[1]);
    let plane = plane.normalize();
    let least = degrees.to_radians().cos();
    let mut side = 0f64;
    let mut kind = None;
    let (mut low, mut high) = (f64::INFINITY, f64::NEG_INFINITY);
    let mut outline = HashMap::<(Place, Place), i32>::new();
    for (sign, t) in old.map(|t| (1, t)).chain(new.map(|t| (-1, t))) {
        let v = t.map(|i| &vertices[i as usize]);
        if v.iter().any(|v| key(v) != first) {
            return Err("attributes differ");
        }
        let q = v.map(at);
        let f = q.map(|q| frame(q, axis, p.slope));
        let a = turn(f);
        if side == 0. {
            side = a.signum();
        }
        // Written so that anything not a number is refused.
        if !(a * side > AREA) {
            return Err("triangle turned over or without area");
        }
        let n = (q[1] - q[0]).cross(q[2] - q[0]).normalize();
        if !(n.dot(plane) * side >= least) {
            return Err("tilted too far");
        }
        let looks = sort(n, first[3] as i8);
        if derived(&first) && *kind.get_or_insert(looks) != looks {
            return Err("texture would turn");
        }
        for h in f {
            (low, high) = (low.min(h.z), high.max(h.z));
        }
        let c = v.map(place);
        for (a, b) in [(c[0], c[1]), (c[1], c[2]), (c[2], c[0])] {
            if a == b {
                return Err("edge without length");
            }
            let (e, way) = if a < b { ((a, b), sign) } else { ((b, a), -sign) };
            *outline.entry(e).or_default() += way;
        }
    }
    if outline.values().any(|&n| n != 0) {
        return Err("outline moved");
    }
    // Covers the arithmetic above.
    let error = high - low + 1e-5;
    if !(error <= metres) {
        return Err("too far from the shipping surface");
    }
    Ok(error as f32 * 1.000_001)
}

const MAGIC: &[u8; 8] = b"SKYFLAT1";
fn crc(bytes: &[u8]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytes);
    c.sum()
}
/// What a file was made from: vertices, triangles, and which tile has which.
fn origin(page: u32, vertices: &[Vertex], indices: &[u32], tiles: &[Tile]) -> [u32; 6] {
    let t: Vec<u32> = tiles.iter().flat_map(|t| [t.far.start, t.far.end, t.reach.to_bits()]).collect();
    [
        page,
        vertices.len() as u32,
        indices.len() as u32,
        crc(bytemuck::cast_slice(vertices)),
        crc(bytemuck::cast_slice(indices)),
        crc(bytemuck::cast_slice(&t)),
    ]
}
#[cfg(test)]
pub(super) fn write(
    page: u32,
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    patches: &[Patch],
) -> Vec<u8> {
    let mut body = vec![patches.len() as u32];
    for p in patches {
        body.extend([p.tile, p.cell, p.level, p.axis, p.slope[0].to_bits(), p.slope[1].to_bits()]);
        body.extend([p.source.len() as u32, p.corners.len() as u32]);
        body.extend(&p.source);
        body.extend(&p.corners);
    }
    let raw: Vec<u8> = body.iter().flat_map(|w| w.to_le_bytes()).collect();
    let mut out = MAGIC.to_vec();
    for w in origin(page, vertices, indices, tiles).into_iter().chain([crc(&raw)]) {
        out.extend(w.to_le_bytes());
    }
    out.extend(raw);
    out
}
pub(super) fn read(
    file: &[u8],
    page: u32,
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
) -> Result<Vec<Patch>, String> {
    if file.len() < 36 || file.len() % 4 != 0 || &file[..8] != MAGIC {
        return Err("not a SKYFLAT1 file".into());
    }
    let mut words = file[8..].chunks_exact(4).map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]));
    let made: [u32; 6] = std::array::from_fn(|_| words.next().unwrap());
    if made != origin(page, vertices, indices, tiles) {
        return Err("made from another mesh".into());
    }
    if words.next() != Some(crc(&file[36..])) {
        return Err("damaged".into());
    }
    let mut next = || words.next().ok_or_else(|| "truncated".to_string());
    let count = next()?;
    let mut out = vec![];
    for _ in 0..count {
        let mut p = Patch { tile: next()?, cell: next()?, level: next()?, axis: next()?, ..Patch::default() };
        p.slope = [f32::from_bits(next()?), f32::from_bits(next()?)];
        let (source, corners) = (next()?, next()?);
        // No room is taken in advance for a number that the file only claims.
        for _ in 0..source {
            p.source.push(next()?);
        }
        for _ in 0..corners {
            p.corners.push(next()?);
        }
        out.push(p);
    }
    if next().is_ok() {
        return Err("more than it should hold".into());
    }
    Ok(out)
}

/// A neighbourhood within one tile. Shows one level at a time.
#[derive(Debug)]
pub(super) struct Cell {
    pub centre: Vec3,
    pub radius: f32,
    /// Metres, for level 1 and up.
    pub error: [f32; LEVELS],
    /// Shipping triangles first, then the levels.
    pub index: [Range<u32>; LEVELS + 1],
}
/// One tile that has cells. In the index list, without gaps:
/// cells as shipped, the rest of the tile, cells at level 1, at level 2, ...
/// So a tile that shows one level needs one or two draws.
#[derive(Debug)]
pub(super) struct Block {
    pub tile: usize,
    pub cells: Range<usize>,
    pub rest: Range<u32>,
    /// The whole tile as shipped, in another order.
    pub fine: Range<u32>,
}
#[derive(Debug)]
pub(super) struct Flat {
    pub blocks: Vec<Block>,
    pub cells: Vec<Cell>,
    /// Triangles of the page, and what the coarsest level takes away.
    pub total: usize,
    pub saved: usize,
}
/// Scratch space, one for all pages. Reserved when a page is loaded.
#[derive(Default)]
pub(super) struct Work {
    pub levels: Vec<u8>,
    pub runs: Vec<Range<u32>>,
    /// Block, and its part of `runs`.
    pub spans: Vec<(usize, Range<usize>)>,
}

impl Flat {
    /// Believes nothing. Returns the index list that goes with it.
    pub fn build(
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
        patches: &[Patch],
    ) -> Result<(Self, Vec<u32>), String> {
        let total = indices.len() / 3;
        let mut home = vec![u32::MAX; total];
        for (k, t) in tiles.iter().enumerate() {
            let r = t.far.start as usize..t.far.end as usize;
            if r.start % 3 != 0 || r.end % 3 != 0 || r.start > r.end || r.end > indices.len() {
                return Err("tile outside the mesh".into());
            }
            for h in &mut home[r.start / 3..r.end / 3] {
                if std::mem::replace(h, k as u32) != u32::MAX {
                    return Err("tiles overlap".into());
                }
            }
        }
        // Which levels replace a triangle, and in which cell.
        let mut seen = vec![0u8; total];
        let mut owner = vec![u32::MAX; total];
        let mut errors = Vec::with_capacity(patches.len());
        let mut last = (0, 0, 0);
        for p in patches {
            let now = (p.tile, p.cell, p.level);
            if now < last || p.tile as usize >= tiles.len() {
                return Err("patches out of order".into());
            }
            last = now;
            errors.push(certify(vertices, indices, p)?);
            for &t in &p.source {
                let t = t as usize;
                if home[t] != p.tile || (owner[t] != u32::MAX && owner[t] != p.cell) {
                    return Err("patch crosses a tile or a cell".into());
                }
                if seen[t] >> p.level & 1 == 1 {
                    return Err("triangle replaced twice".into());
                }
                seen[t] |= 1 << p.level;
                owner[t] = p.cell;
            }
        }
        if seen.iter().any(|&s| s != 0 && s != (1 << LEVELS) - 1) {
            return Err("levels cover different places".into());
        }

        let mut out = Self { blocks: vec![], cells: vec![], total, saved: 0 };
        let mut index: Vec<u32> = vec![];
        let triangle = |t: usize| indices[t * 3..t * 3 + 3].iter().copied();
        let mut from = 0;
        while from < patches.len() {
            let tile = patches[from].tile;
            let to = from + patches[from..].iter().take_while(|p| p.tile == tile).count();
            let own = &patches[from..to];
            let start = index.len() as u32;
            let first = out.cells.len();
            for group in own.chunk_by(|a, b| a.cell == b.cell) {
                let mut source: Vec<u32> =
                    group.iter().filter(|p| p.level == 0).flat_map(|p| p.source.iter().copied()).collect();
                source.sort_unstable();
                let begin = index.len() as u32;
                index.extend(source.iter().flat_map(|&t| triangle(t as usize)));
                let (mut lo, mut hi) = (Vec3::MAX, Vec3::MIN);
                for &i in &index[begin as usize..] {
                    let p = Vec3::from(vertices[i as usize].p);
                    (lo, hi) = (lo.min(p), hi.max(p));
                }
                let mut index_of: [Range<u32>; LEVELS + 1] = std::array::from_fn(|_| 0..0);
                index_of[0] = begin..index.len() as u32;
                out.cells.push(Cell {
                    centre: (lo + hi) * 0.5,
                    // Over water or land, f32 rounding stays far below this.
                    radius: (hi - lo).length() * 0.5 + 0.05,
                    error: [0.; LEVELS],
                    index: index_of,
                });
            }
            let middle = index.len() as u32;
            let far = &tiles[tile as usize].far;
            for t in far.start as usize / 3..far.end as usize / 3 {
                if seen[t] == 0 {
                    index.extend(triangle(t));
                }
            }
            let rest = middle..index.len() as u32;
            for level in 0..LEVELS {
                let groups = own.chunk_by(|a, b| a.cell == b.cell);
                let mut done = from;
                for (group, cell) in groups.zip(&mut out.cells[first..]) {
                    let begin = index.len() as u32;
                    let mut error = if level > 0 { cell.error[level - 1] } else { 0. };
                    for (k, p) in group.iter().enumerate().filter(|(_, p)| p.level as usize == level) {
                        index.extend(&p.corners);
                        error = error.max(errors[done + k]);
                    }
                    done += group.len();
                    cell.error[level] = error;
                    cell.index[level + 1] = begin..index.len() as u32;
                }
            }
            for cell in &out.cells[first..] {
                let count = |r: &Range<u32>| r.len() / 3;
                if cell.index.windows(2).any(|w| count(&w[1]) > count(&w[0])) {
                    return Err("a higher level has more triangles".into());
                }
                out.saved += count(&cell.index[0]) - count(&cell.index[LEVELS]);
            }
            out.blocks.push(Block { tile: tile as usize, cells: first..out.cells.len(), rest: rest.clone(), fine: start..rest.end });
            from = to;
        }
        if out.saved * 100 < total * PERCENT || out.saved == 0 {
            return Err(format!("not worth it, {} of {total} triangles", out.saved));
        }
        Ok((out, index))
    }
    pub fn reserve(&self, w: &mut Work) {
        let most = self.blocks.iter().map(|b| b.cells.len()).max().unwrap_or(0);
        w.levels.clear();
        w.levels.reserve(most);
        w.runs.clear();
        w.runs.reserve(self.blocks.len() * RUNS + 1);
        w.spans.clear();
        w.spans.reserve(self.blocks.len());
    }
    /// Which tiles are drawn from the new list, and how. The others keep their
    /// original submission. Nothing from an earlier call is used.
    pub fn plan(&self, view: &View, w: &mut Work) {
        w.runs.clear();
        w.spans.clear();
        for (k, b) in self.blocks.iter().enumerate() {
            let cells = &self.cells[b.cells.clone()];
            w.levels.clear();
            w.levels.extend(cells.iter().map(|c| view.level(c)));
            let from = w.runs.len();
            if !emit(cells, &b.rest, &w.levels, &mut w.runs, from) {
                // Finer than needed is always right.
                let least = w.levels.iter().copied().min().unwrap_or(0);
                w.levels.fill(least);
                w.runs.truncate(from);
                emit(cells, &b.rest, &w.levels, &mut w.runs, from);
            }
            let drawn: u32 = w.runs[from..].iter().map(|r| r.len() as u32 / 3).sum();
            let saved = (b.fine.len() as u32 / 3).saturating_sub(drawn);
            let draws = (w.runs.len() - from) as u32;
            if saved < LEAST + EACH * draws.saturating_sub(1) {
                w.runs.truncate(from);
            } else {
                w.spans.push((k, from..w.runs.len()));
            }
        }
    }
}
/// In the order of the index list, so that neighbours join. False if there
/// would be too many draws.
fn emit(cells: &[Cell], rest: &Range<u32>, levels: &[u8], runs: &mut Vec<Range<u32>>, from: usize) -> bool {
    let mut put = |r: &Range<u32>| -> bool {
        if r.is_empty() {
            return true;
        }
        if let Some(l) = runs[from..].last_mut().filter(|l| l.end == r.start) {
            l.end = r.end;
            return true;
        }
        if runs.len() - from == RUNS {
            return false;
        }
        runs.push(r.clone());
        true
    };
    for level in 0..=LEVELS {
        for (c, _) in cells.iter().zip(levels).filter(|(_, &l)| l as usize == level) {
            if !put(&c.index[level]) {
                return false;
            }
        }
        if level == 0 && !put(rest) {
            return false;
        }
    }
    true
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(in crate::gpu) enum Kind {
    Main = 0,
    Mirror = 1,
}
/// One camera of one pass, made anew for each. The mirror has its own eye below
/// the water and its own pixels.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(in crate::gpu) struct View {
    pub(super) kind: Kind,
    /// Where the camera is, and where the picture is taken from.
    pub(super) real: Vec3,
    pub(super) optical: Vec3,
    /// Distance in metres at which one metre of error is just allowed.
    pub(super) gain: f32,
}
impl View {
    /// `eye` relative to `origin`, `size` of the target of this pass. None for
    /// anything that is not a perspective picture from there.
    pub fn new(kind: Kind, vp: Mat4, size: [u32; 2], origin: Vec3, eye: Vec3, pixels: f32) -> Option<Self> {
        let real = origin + eye;
        let optical = match kind {
            Kind::Main => real,
            Kind::Mirror => real * Vec3::new(1., -1., 1.),
        };
        let r = vp.transpose();
        let forward = r.w_axis.truncate();
        let split = |row: Vec4| {
            let row = row.truncate();
            let o = row.dot(forward);
            (row - forward * o, o)
        };
        let ((x, ox), (y, oy)) = (split(r.x_axis), split(r.y_axis));
        let (sx, sy) = (x.length(), y.length());
        let good = (forward.length() - 1.).abs() < 1e-3
            && sx > 0.
            && sy > 0.
            && x.dot(y).abs() < 1e-3 * sx * sy
            // The matrix belongs to this eye and not to an earlier one.
            && [r.x_axis, r.y_axis, r.w_axis]
                .iter()
                .all(|a| a.dot((optical - origin).extend(1.)).abs() < 0.05)
            && real.is_finite()
            && pixels > 0.;
        if !good {
            return None;
        }
        // Off the axis a picture is stretched, by 1 / cos^2 at worst.
        let (tx, ty) = ((1. + ox.abs()) / sx, (1. + oy.abs()) / sy);
        let sharp = (sx * size[0] as f32).max(sy * size[1] as f32) * 0.5;
        let gain = sharp * (1. + tx * tx + ty * ty) / pixels;
        (gain.is_finite() && gain > 0.).then_some(Self { kind, real, optical, gain })
    }
    /// 0 is the shipping mesh. Written so that anything not a number gives 0.
    pub(super) fn level(&self, c: &Cell) -> u8 {
        let away = c.centre.distance(self.real).min(c.centre.distance(self.optical)) - c.radius;
        if !(away > GUARD + SLACK) {
            return 0;
        }
        // Errors grow with the level.
        c.error.iter().take_while(|&&e| e * self.gain + e <= away).count() as u8
    }
}
