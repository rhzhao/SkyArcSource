//! Sky261 A2 r5. Inherit the visible layer on a retired building facade.
//! The survey has shared corners. Keep triangles, indices, normals and base
//! paint in place, and restore the exact material number before interpolation.
//! A read-only side table follows the last escape link in flightTree. Rebuild
//! it from the same Mesh as the draw on each upload. No frame state is cached.
use crate::world::{Mesh, Vertex};
use std::{borrow::Cow, collections::BTreeMap};

type Word = [f32; 4];
type Point = [f32; 3];
const NEAR: f32 = 2500.;
const SAMPLES: usize = 256;
// Only approximately parallel, local facade sheets contribute color.
// Wider strips (awnings, sloped frames, adjacent structures) veto color
// but never lend their own paint. A finite range avoids importing distant
// buildings solely because they overlap along the wall normal.
const VETO_RANGE: f32 = 3.;
const BLOCKER: u32 = u32::MAX;
const EXTRA: usize = 10;
const RECORDS: usize = 1 + 4 * 8; // box frame + four sides, each with up to two tile owners
// Changed only by an installer that proves D2 captured original material
// tags before this writer, and checks the final geometry at upload.
const D2_CAPTURED: bool = false;
const TAG: f32 = 8192.;
const FACET: Point = [0.6, -0.8, 0.];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Mode {
    Off,
    Full,
    Light,
    Warm,
    Ordinary,
}
fn parse(value: Option<&str>) -> Mode {
    match value {
        Some("1") => Mode::Full,
        Some("light") => Mode::Light,
        Some("warm") => Mode::Warm,
        Some("ordinary") => Mode::Ordinary,
        _ => Mode::Off,
    }
}

fn valid(v: &Vertex) -> bool {
    v.part == 3.5
        && v.p.iter().all(|f| f.is_finite() && f.abs() < 32768.)
        && v.paint[..3].iter().all(|c| (0. ..=1.).contains(c))
}
fn wall(v: &Vertex) -> bool {
    let k = v.paint[3];
    let tag = k.round();
    (((1. ..=5.).contains(&tag) && matches!(k - tag, 0. | 0.25 | 0.375)) || matches!(k, 43. | 44.))
        && v.n == FACET
        && valid(v)
}
fn cell(a: f32) -> i32 {
    (a / 32.).floor() as i32
}

#[derive(Clone, Copy, Default)]
struct Hit {
    d: f32,
    owner: u32,
    vertex: u32,
}

struct Side {
    origin: Point,
    tangent: [f32; 2],
    width: f32,
    height: f32,
    samples: Box<[Hit; SAMPLES]>,
}
impl Side {
    fn normal(&self) -> [f32; 2] {
        [self.tangent[1], -self.tangent[0]]
    }
    // A Hammersley quadrature on the *physical* wall rectangle. Project each
    // actual triangle, discarding edge-on trim and unrelated planes. The survey is two-sided.
    // Depth along the wall normal picks one exterior material per area sample.
    fn project(&mut self, pts: [Point; 3], vertex: u32, owner: u32) {
        let [tx, tz] = self.tangent;
        let [x, y, z] = self.origin;
        let q = pts.map(|p| {
            let (dx, dz) = (p[0] - x, p[2] - z);
            [
                (dx * tx + dz * tz) / self.width,
                (p[1] - y) / self.height,
                dx * tz - dz * tx,
            ]
        });
        let [a, b, c] = q;
        let d0 = a[2].min(b[2]).min(c[2]);
        let d1 = a[2].max(b[2]).max(c[2]);
        if d1 < 0.012 || d0 > VETO_RANGE {
            return;
        }
        let owner = if d0 < 0.012 || d1 > 1.85 || d1 - d0 > 0.025 {
            BLOCKER
        } else {
            owner
        };
        let (du, dv) = (b[0] - a[0], b[1] - a[1]);
        let (eu, ev) = (c[0] - a[0], c[1] - a[1]);
        let area = du * ev - dv * eu;
        if area.abs() <= 1e-10 {
            return;
        }
        let from = (a[0].min(b[0]).min(c[0]) * SAMPLES as f32) as usize;
        let to = ((a[0].max(b[0]).max(c[0]) * SAMPLES as f32).ceil() as usize).min(SAMPLES);
        for j in from..to {
            let u = (j as f32 + 0.5) / SAMPLES as f32 - a[0];
            let v = ((j as u8).reverse_bits() as f32 + 0.5) / 256. - a[1];
            let f = u * ev - v * eu;
            let g = du * v - dv * u;
            if f * area < 0. || g * area < 0. || (area - f - g) * area < 0. {
                continue;
            }
            let d = a[2] + (f * (b[2] - a[2]) + g * (c[2] - a[2])) / area;
            let h = &mut self.samples[j];
            if (0.012..=VETO_RANGE).contains(&d) && (d > h.d || (d == h.d && owner == BLOCKER)) {
                *h = Hit { d, owner, vertex };
            }
        }
    }
    // One sample per column, increasing along the directed wall tangent.
    // Fit the split minimizing disagreements with the originating draw tile.
    // Prefer the middle of an uncovered gap when several cuts are equivalent.
    // Return the left and right tile, first right-hand sample, and a bit per
    // region recording interleaved cladding from the opposite source.
    fn partition(&self) -> Option<([u32; 2], usize, u32)> {
        let mut counts = BTreeMap::<u32, usize>::new();
        for h in self
            .samples
            .iter()
            .filter(|h| h.d > 0. && h.owner != BLOCKER)
        {
            *counts.entry(h.owner).or_default() += 1;
            if counts.len() > 2 {
                return None;
            }
        }
        let (&a, &na) = counts.first_key_value()?;
        if counts.len() == 1 {
            return Some(([a, a], SAMPLES, 0));
        }
        let (&b, &nb) = counts.last_key_value()?;
        let mut best = (usize::MAX, usize::MAX, 0, [a, b]);
        let (mut nl, mut nr) = (0, 0);
        let mut prev = 0;
        for (j, h) in self.samples.iter().enumerate() {
            if h.d <= 0. || h.owner == BLOCKER {
                continue;
            }
            if nl + nr > 0 {
                let split = (prev + j + 1) / 2;
                let wrong = nr + (na - nl);
                let reversed = nl + (nb - nr);
                let cand = (
                    wrong.min(reversed),
                    split.abs_diff(SAMPLES / 2),
                    split,
                    if wrong <= reversed { [a, b] } else { [b, a] },
                );
                if cand < best {
                    best = cand;
                }
            }
            prev = j;
            if h.owner == a {
                nl += 1;
            } else {
                nr += 1;
            }
        }
        let (_, _, cut, ids) = best;
        if cut == 0 || cut >= SAMPLES {
            return None;
        }
        let mut overlap = 0;
        for (j, h) in self.samples.iter().enumerate() {
            let zone = usize::from(j >= cut);
            if h.d > 0. && h.owner != BLOCKER && h.owner != ids[zone] {
                overlap |= 1 << zone;
            }
        }
        Some((ids, cut, overlap))
    }
    #[cfg(test)]
    fn encode(&self, mesh: &Mesh) -> Option<[Word; 8]> {
        self.encode_parts(mesh).map(|x| x.0)
    }
    // The opening width is fitted to all retired sheets. The auxiliary table
    // holds separate left-owner integrals only for interleaved surfaces. When
    // a real sheet returns, subtract its contribution without resizing windows
    // or normalizing the remaining paint over a smaller physical footprint.
    fn encode_parts(&self, mesh: &Mesh) -> Option<([Word; 8], Option<[Word; EXTRA]>)> {
        let (ids, cut, overlap) = self.partition()?;
        let mut all = [[[0.; 4]; 4]; 2];
        let mut left = [[[0.; 4]; 4]; 2];
        let mut count = [0usize; 2];
        for (j, h) in self
            .samples
            .iter()
            .enumerate()
            .filter(|(_, h)| h.d > 0. && h.owner != BLOCKER)
        {
            let paint = mesh.vertices.get(h.vertex as usize)?.paint;
            let (glass, scale) = finish(paint[3])?;
            count[glass] += 1;
            let zone = usize::from(j >= cut);
            accumulate(&mut all[zone], paint, glass, scale);
            if overlap != 0 && h.owner == ids[0] {
                accumulate(&mut left[zone], paint, glass, scale);
            }
        }
        if count[1] < 8 || count.iter().sum::<usize>() < 16 {
            return None;
        }
        let mut out = [[0.; 4]; 8];
        let mut more = [[0.; 4]; EXTRA];
        let mut sparse = overlap != 0;
        for (j, rows) in out.chunks_exact_mut(4).enumerate() {
            let width = if j == 0 { cut } else { SAMPLES - cut };
            if width == 0 {
                break;
            }
            let tile = mesh.scenery.get(ids[j] as usize)?;
            let [x, y, z] = tile.center.to_array();
            if tile.reach != NEAR
                || ![x, y, z, tile.radius].iter().all(|v| v.is_finite())
                || !(0. ..4096.).contains(&tile.radius)
            {
                return None;
            }
            rows[0] = [x, y, z, tile.reach + tile.radius];
            let norm = |row: Word| row.map(|x| x / width as f32);
            for i in 0..3 {
                rows[1 + i] = norm(all[j][i]);
            }
            let matte = all[j][2][2];
            sparse |= matte > 0. && matte < all[j][1][3];
            if overlap != 0 {
                for i in 0..4 {
                    more[4 * j + i] = norm(left[j][i]);
                }
            } else if j == 0 {
                // An unmixed split's left zone belongs to the first owner.
                for i in 0..4 {
                    more[i] = norm(all[0][i]);
                }
            }
            more[8 + j] = norm(all[j][3]);
        }
        out[3][3] = if cut == SAMPLES {
            256.
        } else {
            self.width * (cut as f32 / SAMPLES as f32 - 0.5)
        };
        // Replaced with distance to the extra rows when the table is committed.
        out[7][3] = overlap as f32;
        Some((out, sparse.then_some(more)))
    }
}

// Match the tags used by landscape() for a real near sheet. 63 is glass;
// 64 is cladding shaded as 39. 43/44 retain their mean wood response. For
// sheet 45, use the unresolved mean of the patina and wash terms.
fn finish(k: f32) -> Option<(usize, f32)> {
    Some(match k {
        32. | 32.25 | 37. | 37.25 | 49. | 63. => (1, 1.),
        34. | 42. => (0, 0.78),
        0. => (0, 0.93),
        33. | 35. | 38. | 39. | 40. | 41. | 43. | 44. | 45. | 64. => (0, 1.),
        _ => return None,
    })
}
fn accumulate(rows: &mut [Word; 4], [r, g, b, k]: Word, glass: usize, scale: f32) {
    let rgba = [r, g, b];
    for (ch, val) in rgba.iter().enumerate() {
        let base = if k == 45. {
            let age = 0.24 + 0.38 * 0.5;
            ((1. - age) * val + age * [0.135, 0.147, 0.143][ch]) * (0.79 + 0.21 * 0.5 + 0.14 * 0.5)
        } else {
            scale * val
        };
        rows[glass][ch] += base;
    }
    rows[glass][3] += 1.;
    if matches!(k, 37. | 37.25) {
        let t = ((r - 0.103) / (0.131 - 0.103)).clamp(0., 1.);
        rows[2][0] += t * t * (3. - 2. * t);
        rows[2][1] += 1.;
    }
    if k == 49. {
        rows[2][2] += 1.;
        for (sum, value) in rows[3].iter_mut().zip([r, g, b, 1.]) {
            *sum += value;
        }
    }
}

struct Block {
    ids: [u32; 8],
    center: [f32; 2],
    sides: [Side; 4],
}
impl Block {
    fn from_component(mesh: &Mesh, triangles: &[[u32; 3]]) -> Option<Self> {
        if triangles.len() != 12 {
            return None;
        }
        let mut ids: Vec<_> = triangles.iter().flatten().copied().collect();
        ids.sort_unstable();
        ids.dedup();
        let ids: [u32; 8] = ids.try_into().ok()?;
        let v = |id: u32| &mesh.vertices[id as usize];
        let first = v(ids[0]);
        if ids
            .iter()
            .any(|&i| !wall(v(i)) || v(i).paint != first.paint)
        {
            return None;
        }
        let p = ids.map(|i| v(i).p);
        let low = p.iter().map(|q| q[1]).fold(f32::INFINITY, f32::min);
        let high = p.iter().map(|q| q[1]).fold(f32::NEG_INFINITY, f32::max);
        let height = high - low;
        let bottom = |y: f32| (y - low).abs() < 0.005;
        let top = |y: f32| (y - high).abs() < 0.005;
        if !(2. ..350.).contains(&height) || p.iter().any(|q| !bottom(q[1]) && !top(q[1])) {
            return None;
        }
        let center = [0, 2].map(|i| p.iter().map(|q| q[i]).sum::<f32>() * 0.125);
        let mut edges = Vec::<(u32, u32)>::new();
        for t in triangles {
            for j in 0..3 {
                let (a, b) = (t[j], t[(j + 1) % 3]);
                if bottom(v(a).p[1]) && bottom(v(b).p[1]) && top(v(t[(j + 2) % 3]).p[1]) {
                    edges.push((a, b));
                }
            }
        }
        if edges.len() != 4 {
            return None;
        }
        let mut sides: [Option<Side>; 4] = std::array::from_fn(|_| None);
        let mut axis = [0.; 2];
        for (j, (a, b)) in edges.into_iter().enumerate() {
            let (mut o, mut r) = (v(a).p, v(b).p);
            let mut dx = r[0] - o[0];
            let mut dz = r[2] - o[2];
            if dz * (o[0] - center[0]) - dx * (o[2] - center[1]) < 0. {
                std::mem::swap(&mut o, &mut r);
                dx = -dx;
                dz = -dz;
            }
            let width = (dx * dx + dz * dz).sqrt();
            if !(2. ..200.).contains(&width)
                || [o, r].iter().any(|q| {
                    !p.iter().any(|w| {
                        (q[0] - w[0]).abs() < 0.005 && (q[2] - w[2]).abs() < 0.005 && top(w[1])
                    })
                })
            {
                return None;
            }
            let side = Side {
                origin: o,
                tangent: [dx / width, dz / width],
                width,
                height,
                samples: Box::new([Hit::default(); SAMPLES]),
            };
            let n = side.normal();
            if j == 0 {
                axis = n;
            }
            let nx = n[0] * axis[0] + n[1] * axis[1];
            let nz = -n[0] * axis[1] + n[1] * axis[0];
            let slot = if nx.abs() > 0.99999 {
                usize::from(nx < 0.)
            } else if nz.abs() > 0.99999 {
                2 + usize::from(nz < 0.)
            } else {
                return None;
            };
            if sides[slot].replace(side).is_some() {
                return None;
            }
        }
        let [a, b, c, d] = sides;
        Some(Self {
            ids,
            center,
            sides: [a?, b?, c?, d?],
        })
    }
}

// Gather tagged procedural shells and solid timber backing walls. Shared vertices are assigned once for
// the connected component, so coverage never interpolates across unrelated IDs.
fn blocks(mesh: &Mesh) -> Option<Vec<Block>> {
    if mesh.indices.len() % 3 != 0 || mesh.scenery.len() > u32::MAX as usize {
        return None;
    }
    let mut refs = vec![0u8; mesh.vertices.len()];
    for &i in &mesh.indices {
        let n = refs.get_mut(i as usize)?;
        *n = n.saturating_add(1);
    }
    // An index-sized adjacency list avoids per-vertex tree allocations. A pair
    // of links is stored only for edges of long-range building candidates.
    const END: u32 = u32::MAX;
    let mut heads = vec![END; mesh.vertices.len()];
    let mut edges = Vec::<(u32, u32)>::new();
    let mut tris = Vec::new();
    for tile in &mesh.scenery {
        if tile.reach <= NEAR || tile.reach.is_nan() {
            continue;
        }
        let ts = mesh
            .indices
            .get(tile.far.start as usize..tile.far.end as usize)?;
        if ts.len() % 3 != 0 {
            return None;
        }
        for tri in ts.chunks_exact(3) {
            let v = mesh.vertices.get(tri[0] as usize)?;
            if v.part == 3.5 && v.paint[3] < -TAG {
                // The BVH and the tagged city must be issued together once.
                return None;
            }
            if !wall(v) {
                continue;
            }
            let t = [tri[0], tri[1], tri[2]];
            for i in t {
                let head = heads.get_mut(i as usize)?;
                if edges.len() >= END as usize {
                    return None;
                }
                let next = std::mem::replace(head, edges.len() as u32);
                edges.push((tris.len() as u32, next));
            }
            tris.push(t);
        }
    }
    let mut visited = vec![false; tris.len()];
    let mut result = vec![];
    for i in 0..tris.len() {
        if visited[i] {
            continue;
        }
        let mut group = vec![];
        let mut pending = vec![i];
        while let Some(j) = pending.pop() {
            if std::mem::replace(&mut visited[j], true) {
                continue;
            }
            group.push(tris[j]);
            for v in tris[j] {
                let mut link = std::mem::replace(&mut heads[v as usize], END);
                let from = pending.len();
                while link != END {
                    let (face, next) = edges[link as usize];
                    pending.push(face as usize);
                    link = next;
                }
                pending[from..].reverse();
            }
        }
        if let Some(block) = Block::from_component(mesh, &group) {
            // A new material code must never interpolate onto a different primitive.
            if block
                .ids
                .iter()
                .map(|&i| refs[i as usize] as usize)
                .sum::<usize>()
                == group.len() * 3
            {
                result.push(block);
            }
        }
    }
    Some(result)
}

fn derive(mesh: &Mesh) -> Option<Vec<Block>> {
    let mut blocks = blocks(mesh)?;
    if blocks.is_empty() || blocks.len() > 8192 {
        return None;
    }
    // A compact, bounded grid makes the many near-field triangle lookups
    // independent of the total number of nearby buildings. Use the existing
    // renderer if a different world needs a substantially larger index.
    let range = |s: &Side, k: usize, t: usize| {
        let a = s.origin[k];
        let b = a + s.tangent[t] * s.width;
        cell(a.min(b) - VETO_RANGE)..=cell(a.max(b) + VETO_RANGE)
    };
    let (mut x0, mut x1, mut z0, mut z1) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN);
    for s in blocks.iter().flat_map(|b| &b.sides) {
        let (xs, zs) = (range(s, 0, 0), range(s, 2, 1));
        x0 = x0.min(*xs.start());
        x1 = x1.max(*xs.end());
        z0 = z0.min(*zs.start());
        z1 = z1.max(*zs.end());
    }
    let count = ((x1 - x0 + 1) * (z1 - z0 + 1)) as usize;
    if count > 1_048_576 {
        return None;
    }
    let mut cells = vec![Vec::<(u16, u8)>::new(); count];
    let index = |x: i32, z: i32| ((x - x0) * (z1 - z0 + 1) + (z - z0)) as usize;
    for (i, block) in blocks.iter().enumerate() {
        for (j, s) in block.sides.iter().enumerate() {
            for x in range(s, 0, 0) {
                for z in range(s, 2, 1) {
                    cells[index(x, z)].push((i as u16, j as u8));
                }
            }
        }
    }
    for (id, tile) in mesh.scenery.iter().enumerate() {
        if tile.reach < NEAR || tile.reach.is_nan() {
            continue;
        }
        let ts = mesh
            .indices
            .get(tile.far.start as usize..tile.far.end as usize)?;
        if ts.len() % 3 != 0 {
            return None;
        }
        for tri in ts.chunks_exact(3) {
            let a = mesh.vertices.get(tri[0] as usize)?;
            if a.part != 3.5 {
                continue;
            }
            let b = mesh.vertices.get(tri[1] as usize)?;
            let c = mesh.vertices.get(tri[2] as usize)?;
            if a.p[1] == b.p[1] && a.p[1] == c.p[1] {
                continue;
            }
            if [a, b, c]
                .iter()
                .any(|v| v.p.iter().any(|x| !x.is_finite() || x.abs() >= 32768.))
            {
                return None;
            }
            // A gradient is a physical occluder, but cannot be represented
            // by the first vertex's paint. Unsupported paints block as well.
            let owner = if valid(a)
                && valid(b)
                && valid(c)
                && a.paint == b.paint
                && a.paint == c.paint
                && tile.reach == NEAR
                && finish(a.paint[3]).is_some()
            {
                id as u32
            } else {
                BLOCKER
            };
            let pts = [a.p, b.p, c.p];
            // A wall can straddle a bin boundary. Any repeated projection is
            // idempotent because a hit can only be replaced by a nearer one.
            let range = |k: usize| {
                cell(a.p[k].min(b.p[k]).min(c.p[k]))..=cell(a.p[k].max(b.p[k]).max(c.p[k]))
            };
            let (xs, zs) = (range(0), range(2));
            for x in x0.max(*xs.start())..=x1.min(*xs.end()) {
                for z in z0.max(*zs.start())..=z1.min(*zs.end()) {
                    for &(i, j) in &cells[index(x, z)] {
                        let side = &mut blocks[i as usize].sides[j as usize];
                        if a.p[1].max(b.p[1]).max(c.p[1]) < side.origin[1]
                            || a.p[1].min(b.p[1]).min(c.p[1]) > side.origin[1] + side.height
                        {
                            continue;
                        }
                        side.project(pts, tri[0], owner);
                    }
                }
            }
        }
    }
    // Keep winning vetoes through projection. Partition and encode skip
    // their material, and that portion of the backing retains its stock paint.
    Some(blocks)
}

#[derive(Default)]
pub(super) struct Profiles(Vec<Word>, Vec<Word>);
impl Profiles {
    pub(super) fn append(&self, mut tree: Vec<Word>, arc07: bool) -> Vec<Word> {
        if arc07 {
            tree.extend_from_slice(&self.1);
            tree.extend_from_slice(&self.0);
        }
        tree
    }
}
fn build(mesh: &mut Mesh, mode: Mode) -> Option<Profiles> {
    let blocks = derive(mesh)?;
    // Only warm mode consumes the four plane intercepts. Keep every other
    // mode at the original 33 words per building.
    let stride = RECORDS + usize::from(mode == Mode::Warm);
    let mut words = vec![];
    let mut extra = vec![];
    let mut edits = vec![];
    let mut faces = 0;
    let mut kinds = [0usize; 4];
    for b in &blocks {
        let tag = mesh.vertices[b.ids[0] as usize].paint[3];
        let kind = if tag >= 43. {
            3
        } else if tag.fract() == 0.375 {
            2
        } else if tag.fract() == 0.25 {
            1
        } else {
            0
        };
        if mode == Mode::Ordinary && kind != 1 {
            continue;
        }
        let mut rows = [[0.; 4]; RECORDS];
        let n = b.sides[0].normal();
        rows[0] = [b.center[0], b.center[1], n[0], n[1]];
        let mut covered = 0;
        for (j, s) in b.sides.iter().enumerate() {
            let Some((mut data, aux)) = s.encode_parts(mesh) else {
                continue;
            };
            if let Some(aux) = aux {
                // Store the auxiliary rows in reverse side order, ahead of
                // all regular records. A positive word count is relative
                // to this box's head, independent of the BVH prefix length.
                extra.extend(aux.into_iter().rev());
                data[7][3] = (words.len() + extra.len()) as f32;
            } else {
                data[7][3] = 0.;
            }
            rows[1 + j * 8..9 + j * 8].copy_from_slice(&data);
            covered += 1;
        }
        if covered == 0 {
            continue;
        }
        kinds[kind] += 1;
        edits.push((b.ids, words.len()));
        words.extend(rows);
        if mode == Mode::Warm {
            words.push(std::array::from_fn(|j| {
                let s = &b.sides[j];
                let [nx, nz] = s.normal();
                // Surveyed signed intercept; quantize once on the CPU so a
                // plane's two triangles and all fragments use an identical ID.
                ((nx * s.origin[0] + nz * s.origin[2]) * 128.).round()
            }));
        }
        faces += covered;
    }
    if words.is_empty() || edits.len() > 8192 {
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!(
        "SKY261_A2 r5 mode={mode:?} candidates={} accepted_boxes={} matched_faces={} table_bytes={} [integer,ordinary,matte,timber]={kinds:?}",
        blocks.len(),
        edits.len(),
        faces,
        16 * (words.len()+extra.len())
    );
    let _ = (faces, kinds);
    // Every shade path needs the original paint (including the shared roof).
    // The vertex stage decodes this exact eighth-unit tag before interpolation.
    for (ids, base) in edits {
        let key = ((words.len() - base) / stride) as f32;
        for i in ids {
            let v = &mut mesh.vertices[i as usize];
            v.paint[3] = -(TAG + 64. * key + v.paint[3]);
        }
    }
    extra.reverse();
    Some(Profiles(words, extra))
}

// Install only after city_bounds has validated the unchanged WGSL.
fn shader(scene: &str, mode: Mode) -> Option<String> {
    if mode == Mode::Off
        || (mode == Mode::Warm
            && (scene.contains("fn a3_main(") || scene.contains("let a3_active=")))
    {
        return None;
    }
    let mut source = scene.to_owned();
    let mut change = |old: &str, new: &str| -> Option<()> {
        if source.matches(old).count() != 1 {
            return None;
        }
        source = source.replacen(old, new, 1);
        Some(())
    };
    change(
        " let payload=v.c;",
        r#" var payload=v.c;
 if v.part==3.5 && v.c.w< -8192. {
    let code= -8192.-v.c.w;
    let a2key=floor(code/64.);
    payload.w=code-64.*a2key;
    // Only FACET vertices have a profile. The GPU survey represents them
    // by (.6,-.8,0); real normal components are confined to [-128/127,1].
    normal.z= -1.-a2key;
 }"#,
    )?;
    change(
        "if all(abs(raw-vec3f(.6,-.8,0.))<vec3f(.0001)){",
        "if all(abs(raw-vec3f(.6,-.8,0.))<vec3f(.0001)) || (relative && raw.z< -1.5){",
    )?;
    change(
        "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32)->vec3f{",
        "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32,a2key:f32)->vec3f{",
    )?;
    change(
        "district_paving(s.paint,p,footprint,n,light*vis)",
        "district_paving(s.paint,p,footprint,n,light*vis,(-1.-s.n.z))",
    )?;
    change(
        "   c=mix(c,masonry,select(.59,.31,k==5.));",
        r#"   c=mix(c,masonry,select(.59,.31,k==5.));
   let a2=a2_material(a2key,p,n);
   let cover=a2.weight;
   let filmWeight=select(0.,cover,A2_FILM && a2.pane.w>0.);
   var a2film=vec3f(0.);"#,
    )?;
    change(
        "   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);",
        r#"   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);
   var opening=0.;
   if cover>0. {opening=a2_mask(w,a2.coverage.x,panes,aa,fade);}
   let trimShare=cover*(1.-opening)*a2.coverage.y;
   let paneShare=filmWeight*opening*a2.coverage.z;
   let stockShare=(1.-cover)+cover*((1.-opening)*(1.-a2.coverage.y)+opening*(1.-a2.coverage.z));
   // Only one expensive glass call. Rank the two visible paths by their
   // weights in the final linear mix, including the stock film coefficient.
   let stockEligible=g.optics.x>.5 && mask>.025 && k!=3. && a.w-k<=.3125 && stockShare>0.;
   let stockContribution=stockShare*mask*select(.42,.69,k==1.||k==5.);
   let inheritedContribution=paneShare*sat(1.-a2.optics.z/max(a2.pane.w,.00001));
   let tracePane=!A2_LIGHT && opening>.025 && inheritedContribution>0. &&
                 (!stockEligible || inheritedContribution>=stockContribution);"#,
    )?;
    change(
        "   }else if g.optics.x>.5 && mask>.025 && k!=3. {",
        "   }else if stockEligible && !tracePane {",
    )?;
    change(
        "   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);",
        r#"   if paneShare>0. {
      a2film=a2_glazing(a2,p,n,dir,sky,light,exposure,fp,select(0.,1.,tracePane));
      if A2_WARM && a2.optics.y<a2.pane.w && g.sun.w<1. {
         let cell=floor(cells);
         let suite=vec2f(floor(cell.x/3.),cell.y+k)+a2.suite;
         let occupied=select(0.,1.,occupied_room(cell,suite));
         let intensity=smoothstep(.589,.78,.68*noise(cell)+.23*room_cluster+.21*level);
         let lamp=mix(occupied*intensity,.12690249,fade);
         let unframed=sat(1.-(a2.optics.y+a2.optics.z)/a2.pane.w);
         a2film+=shade*(1.-g.sun.w)*1.41*lamp*a2.optics.w*unframed;
      }
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);"#,
    )?;
    change("   return frontage*(.88+.12*smoothstep(23.,85.,p.y))+vec3f(.355,.195,.068)*lobby*(1.-g.sun.w);",
        r#"   let stock=frontage*(.88+.12*smoothstep(23.,85.,p.y))+vec3f(.355,.195,.068)*lobby*(1.-g.sun.w);
   if cover<=0. {return stock;}
   var finish=vec3f(0.);
   if a2.wall.w>0. {
      finish=land_radiance(a2.wall.rgb/a2.wall.w,p,n,d,light,3.5,vec3f(0.));
   }
   return stockShare*stock+trimShare*finish+paneShare*a2film;"#)?;
    change(
        "       return tonemap(fog(stone*(1.-.18*s.occlusion.y),s.p));",
        r#"       let untouched=stone*(1.-.18*s.occlusion.y);
       if (material==43. || material==44.) && s.n.z< -1.5 && abs(n.y)<.58 {
          let wood=a2_material((-1.-s.n.z),p,n);
          if wood.weight>0. {
             let layer=a2_wood(wood,untouched,p,n,dist,light*vis,footprint);
             return tonemap(fog(layer,s.p));
          }
       }
       return tonemap(fog(untouched,s.p));"#,
    )?;
    source.push_str(&format!(
        "\nconst A2_FILM:bool=true;\nconst A2_WARM:bool={};\nconst A2_LIGHT:bool={};\n",
        mode == Mode::Warm,
        mode == Mode::Light
    ));
    source.push_str(include_str!("a2_exterior.wgsl"));
    Some(source)
}
fn supported(mode: Mode, map: bool, get: impl Fn(&str) -> Option<String>) -> bool {
    // Independent street pages can still be submitted by their own selector.
    // The base-page variant replaces our source ranges and their distance test.
    let enabled = |key: &str| {
        !matches!(
            get(key).as_deref(),
            None | Some("" | "0" | "off" | "OFF" | "false" | "base")
        )
    };
    if mode == Mode::Off || map {
        return false;
    }
    // Report only an explicit conflict, during setup. No per-frame logging.
    for key in [
        "SKY261_A",
        "SKY261_A1",
        "SKY261_D2",
        "SKY261_HOUSE",
        "SKY261_WINDOW",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_A6R4",
        "SKY261_A6R5",
        "SKY261_B_WINDOW",
        "SKY261_C_SURVEY",
        "SKY261_C5",
        "SKY261_A3T",
    ] {
        if enabled(key) && !(D2_CAPTURED && key == "SKY261_D2") {
            eprintln!("SKY261_A2 {mode:?} disabled by {key}");
            return false;
        }
    }
    if mode == Mode::Warm && enabled("SKY261_A3") {
        eprintln!("SKY261_A2 Warm disabled by SKY261_A3");
        return false;
    }
    if enabled("SKY261_B") && enabled("SKY261_B_BASE") {
        eprintln!("SKY261_A2 {mode:?} disabled by SKY261_B + SKY261_B_BASE");
        return false;
    }
    true
}
pub(super) fn prepare(
    city: &mut Mesh,
    scene: Cow<'static, str>,
    skip: bool,
) -> (Profiles, Cow<'static, str>) {
    let mode = if cfg!(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    )) {
        parse(std::env::var("SKY261_A2").ok().as_deref())
    } else {
        Mode::Off
    };
    if !supported(mode, skip, |key| std::env::var(key).ok()) {
        return (Profiles::default(), scene);
    }
    if let Some(source) = shader(&scene, mode) {
        if let Some(profiles) = build(city, mode) {
            return (profiles, source.into());
        }
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!("SKY261_A2 {mode:?} incompatible source or mesh, using original");
    (Profiles::default(), scene)
}
