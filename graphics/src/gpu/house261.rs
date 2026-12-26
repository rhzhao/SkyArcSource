//! Preserve selected source facade sets on the mixed page only.
//! One immutable plan per city generation. Original index order and ranges win.
use super::{w, Geometry, Mesh, Renderer, Tile};
use glam::{Mat4, Vec3};
use std::{collections::HashMap, ops::Range};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Kind {
    Bounded,
    Anchored,
    Clipped,
}
fn selected()->Option<Kind>{Some(Kind::Clipped)}
fn logging()->bool{false}
const MAX: usize = 8192;
const SHORT: f32 = 2500.;
const PAD: Vec3 = Vec3::new(2.4, 2.5, 2.4);
const CELL: f32 = 32.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Marked,
    Blocks,
    Town,
}

impl Mode {
    fn shell(self, k: f32) -> bool {
        matches!(
            k,
            1.25 | 2.25 | 3.25 | 4.25 | 5.25 | 1.375 | 2.375 | 3.375 | 4.375 | 5.375
        ) || (self != Self::Marked && matches!(k, 1. | 2. | 3. | 4. | 5.))
            || (self == Self::Town && matches!(k, 43. | 44.))
    }
}
#[derive(Clone, Copy, Debug)]
struct Bounds {
    lo: Vec3,
    hi: Vec3,
}
impl Bounds {
    fn point(p: Vec3) -> Self {
        Self { lo: p, hi: p }
    }
    fn include(&mut self, b: Self) {
        self.lo = self.lo.min(b.lo);
        self.hi = self.hi.max(b.hi);
    }
    fn size(self) -> Vec3 {
        self.hi - self.lo
    }
    fn center(self) -> Vec3 {
        (self.hi + self.lo) * 0.5
    }
    fn expanded(self) -> Self {
        Self {
            lo: self.lo - PAD,
            hi: self.hi + PAD,
        }
    }
    fn contains(self, p: Vec3) -> bool {
        self.lo.cmple(p).all() && self.hi.cmpge(p).all()
    }
    fn stack(self, b: Self) -> bool {
        // Geometric overlap only. Narrow gaps across a storey seam count,
        // but neighboring buildings with disjoint footprints stay separate.
        let overlap = self.hi.min(b.hi) - self.lo.max(b.lo);
        let d = self.size().min(b.size());
        overlap.y >= -1.25 && overlap.x >= 0.63 * d.x && overlap.z >= 0.63 * d.z
    }
}
fn root(p: &mut [usize], mut i: usize) -> usize {
    while p[i] != i {
        p[i] = p[p[i]];
        i = p[i];
    }
    i
}
fn join(p: &mut [usize], i: usize, j: usize) {
    let a = root(p, i);
    let b = root(p, j);
    p[a.max(b)] = a.min(b);
}
fn finite(p: Vec3) -> bool {
    p.is_finite() && p.abs().max_element() < 65536.
}

// Connected components use shared indices, across all source tile seams.
// The original mesh is available here, before C1 redirects equivalent corners.
fn buildings(m: &Mesh, mode: Mode) -> Option<Vec<Bounds>> {
    let mut ids = HashMap::<u32, usize>::new();
    let mut parents = Vec::new();
    let mut pts = Vec::new();
    for t in m.scenery.iter().filter(|t| t.reach > SHORT) {
        if !m.casters.contains(&t.far.start) {
            continue;
        }
        for tri in m.indices[t.far.start as usize..t.far.end as usize].chunks_exact(3) {
            let a = m.vertices.get(tri[0] as usize)?;
            if a.part != 3.5 || !mode.shell(a.paint[3]) {
                continue;
            }
            if !tri.iter().all(|&i| {
                m.vertices
                    .get(i as usize)
                    .is_some_and(|v| v.part == 3.5 && v.paint[3] == a.paint[3])
            }) {
                continue;
            }
            let mut k = [0; 3];
            for (j, &i) in tri.iter().enumerate() {
                let p = Vec3::from(m.vertices[i as usize].p);
                if !finite(p) {
                    return None;
                }
                k[j] = *ids.entry(i).or_insert_with(|| {
                    let index = parents.len();
                    pts.push(p);
                    parents.push(index);
                    index
                });
            }
            join(&mut parents, k[0], k[1]);
            join(&mut parents, k[0], k[2]);
        }
    }
    let mut boxes: Vec<_> = pts.iter().map(|p| (Bounds::point(*p), 0usize)).collect();
    for (j, p) in pts.into_iter().enumerate() {
        let (b, n) = &mut boxes[root(&mut parents, j)];
        *n += 1;
        b.include(Bounds::point(p));
    }
    let mut shells: Vec<_> = boxes
        .into_iter()
        .filter_map(|(b, n)| {
            let d = b.size();
            (n >= 8 && d.y >= 2.8 && d.y < 350. && d.x >= 3. && d.z >= 3. && d.x.max(d.z) < 200.)
                .then_some(b)
        })
        .collect();
    if shells.len() > MAX {
        return None;
    }
    let mut links: Vec<_> = (0..shells.len()).collect();
    // Sweep along x. Merge storeys before projection so adjacent floors
    // cannot retire at different reaches. The union order is deterministic.
    shells.sort_by(|a, b| a.lo.x.total_cmp(&b.lo.x));
    for (i, &b) in shells.iter().enumerate() {
        for (j, &c) in shells.iter().enumerate().skip(i + 1) {
            if c.lo.x > b.hi.x {
                break;
            }
            if b.stack(c) {
                join(&mut links, i, j);
            }
        }
    }
    for j in 0..shells.len() {
        let r = root(&mut links, j);
        let this = shells[j];
        shells[r].include(this);
    }
    Some(
        shells
            .into_iter()
            .enumerate()
            .filter_map(|(i, b)| (links[i] == i).then_some(b))
            .collect(),
    )
}

/// Sparse footprints populated along their entire horizontal extent.
/// An AABB that fits inside a padded block must have its first corner there.
struct Footprints {
    review: Option<review::Index>,
    bins: HashMap<(i32, i32), Vec<usize>>,
    bounds: Vec<Bounds>,
}
fn cell(p: Vec3) -> (i32, i32) {
    ((p.x / CELL).floor() as i32, (p.z / CELL).floor() as i32)
}
impl Footprints {
    fn make(shells: &[Bounds]) -> Option<Self> {
        let mut bins = HashMap::<(i32, i32), Vec<usize>>::new();
        let bounds: Vec<_> = shells.iter().map(|b| b.expanded()).collect();
        for (j, &b) in bounds.iter().enumerate() {
            let (x0, z0) = cell(b.lo);
            let (x1, z1) = cell(b.hi);
            if x1 - x0 > 12 || z1 - z0 > 12 {
                return None;
            }
            for x in x0..=x1 {
                for z in z0..=z1 {
                    bins.entry((x, z)).or_default().push(j);
                }
            }
        }
        Some(Self {
            bins,
            bounds,
            review: None,
        })
    }
    fn make_for(shells: &[Bounds], revised: bool) -> Option<Self> {
        if revised {
            review::Index::make(shells)
        } else {
            Self::make(shells)
        }
    }
    fn contains(&self, p: Vec3) -> bool {
        self.bins.contains_key(&cell(p)) || self.review.as_ref().is_some_and(|r| r.contains(p))
    }
    fn owner(&self, p: [Vec3; 3]) -> Option<usize> {
        if let Some(r) = &self.review {
            return r.owner(&self.bins, p);
        }
        let options = self.bins.get(&cell(p[0]))?;
        let mut best = None;
        let mut d = f32::INFINITY;
        for &i in options {
            let b = self.bounds[i];
            if p.iter().all(|&q| b.contains(q)) {
                let dist = (p[0] + p[1] + p[2] - 3. * b.center()).length_squared();
                if dist < d {
                    d = dist;
                    best = Some(i);
                }
            }
        }
        best
    }
}

mod review {
    // Optional AN4 proof path. Localized large shells and measured façade attachment.
    use super::*;
    const OVERHANG: f32 = 3.2;
    const CONTACT2: f32 = 0.04; // 20 cm at any vertex

    type Bins = HashMap<(i32, i32), Vec<usize>>;
    pub(super) struct Index {
        raw: Vec<Bounds>,
        coarse: Bins,
    }
    fn broad(p: Vec3) -> (i32, i32) {
        let (x, z) = cell(p);
        (x.div_euclid(4), z.div_euclid(4))
    }
    fn outside(b: Bounds, p: Vec3) -> Vec3 {
        (b.lo - p).max(p - b.hi)
    }
    // Squared distance to the nearest face of the unpadded box. Inside
    // the box use the nearest face, outside use the closest clamped point.
    fn gap2(b: Bounds, p: Vec3) -> f32 {
        let d = outside(b, p);
        let inward = d.max_element().min(0.);
        d.max(Vec3::ZERO).length_squared() + inward * inward
    }
    impl Index {
        pub(super) fn make(raw: &[Bounds]) -> Option<Footprints> {
            if raw.len() > MAX {
                return None;
            }
            let mut bins = Bins::new();
            let mut coarse = Bins::new();
            let bounds = raw.iter().map(|b| b.expanded()).collect::<Vec<_>>();
            for (id, &b) in raw.iter().enumerate() {
                if !finite(b.lo) || !finite(b.hi) || b.size().min_element() <= 0. {
                    continue;
                }
                let lo = b.lo - Vec3::splat(OVERHANG);
                let hi = b.hi + Vec3::splat(OVERHANG);
                let span = |(x, z): (i32, i32), (u, v): (i32, i32)| u - x > 12 || v - z > 12;
                let (mut a, mut c) = (cell(lo), cell(hi));
                let target = if span(a, c) {
                    a = broad(lo);
                    c = broad(hi);
                    // A huge merged district must never retire unrelated buildings.
                    // Leave this one shell to the original source ranges instead.
                    if span(a, c) {
                        continue;
                    }
                    &mut coarse
                } else {
                    &mut bins
                };
                for x in a.0..=c.0 {
                    for z in a.1..=c.1 {
                        target.entry((x, z)).or_default().push(id);
                    }
                }
            }
            Some(Footprints {
                bins,
                bounds,
                review: Some(Self {
                    raw: raw.to_vec(),
                    coarse,
                }),
            })
        }
        pub(super) fn contains(&self, p: Vec3) -> bool {
            !self.coarse.is_empty() && self.coarse.contains_key(&broad(p))
        }
        pub(super) fn owner(&self, fine: &Bins, p: [Vec3; 3]) -> Option<usize> {
            let mut best = None;
            let mut rank = (u8::MAX, f32::INFINITY, f32::INFINITY, usize::MAX);
            let options = fine
                .get(&cell(p[0]))
                .into_iter()
                .flatten()
                .chain(self.coarse.get(&broad(p[0])).into_iter().flatten());
            for &i in options {
                let b = self.raw[i];
                let d = p.map(|q| outside(b, q));
                if d.iter().any(|v| v.max_element() > OVERHANG) {
                    continue;
                }
                let gaps = p.map(|q| gap2(b, q));
                let closest = gaps[0].min(gaps[1]).min(gaps[2]);
                let attached = closest <= CONTACT2;
                // A wider extent is allowed only for genuinely attached geometry.
                // A free-standing triangle at the same distance is not a canopy.
                if !attached && d.iter().any(|v| !v.cmple(PAD).all()) {
                    continue;
                }
                // A recessed window may run from floor to ceiling. A vertex
                // on a neighbour's wall is not evidence of strict inclusion.
                // For all-boundary triangles, test the centroid against all
                // three slabs in f64 so world-coordinate rounding cannot turn
                // contact into penetration. All points still need to fit.
                let inside = d.iter().all(|v| v.max_element() <= 0.0001)
                    && (d.iter().any(|v| v.max_element() < -0.0001) || {
                        let sum = p[0].as_dvec3() + p[1].as_dvec3() + p[2].as_dvec3();
                        (b.lo.as_dvec3() * 3. - sum)
                            .max(sum - b.hi.as_dvec3() * 3.)
                            .max_element() < -0.0003
                    });
                let tier = if inside {
                    0
                } else if attached {
                    1
                } else {
                    2
                };
                let candidate = (tier, gaps.iter().sum::<f32>(), closest, i);
                if candidate < rank {
                    best = Some(i);
                    rank = candidate;
                }
            }
            best
        }
    }
    pub(super) fn focal(vp: Mat4, dim: [u32; 2]) -> Option<f32> {
        if !vp.is_finite() || dim.contains(&0) {
            return None;
        }
        let r = vp.transpose();
        let w = r.w_axis.truncate();
        let norm = w.length();
        if !norm.is_finite() || norm < 1e-6 {
            return None;
        }
        let dir = w / norm;
        let lens = |v: Vec3| (v - dir * dir.dot(v)) / norm;
        let x = lens(r.x_axis.truncate());
        let y = lens(r.y_axis.truncate());
        let (lx, ly) = (x.length(), y.length());
        if lx < 1e-5 || ly < 1e-5 || x.dot(y).abs() > 0.001 * lx * ly {
            return None;
        }
        let f = (0.5 * dim[0] as f32 * lx).max(0.5 * dim[1] as f32 * ly);
        (f.is_finite() && f > 0.).then_some(f)
    }
}
fn pane(k: f32) -> bool {
    matches!(k, 32. | 32.25 | 37. | 37.25 | 49. | 59. | 63.)
}
fn lining(k: f32) -> bool {
    matches!(k, 0. | 33. | 34. | 35.)
}
fn backing(k: f32) -> bool {
    lining(k) || Mode::Blocks.shell(k) || matches!(k, 38. | 39. | 40. | 41. | 42. | 64.)
}
fn material(m: &Mesh, at: usize) -> Option<(f32, [Vec3; 3])> {
    let a = m.vertices.get(*m.indices.get(at)? as usize)?;
    if a.part != 3.5 {
        return None;
    }
    let k = a.paint[3];
    let b = m.vertices.get(*m.indices.get(at + 1)? as usize)?;
    let c = m.vertices.get(*m.indices.get(at + 2)? as usize)?;
    if b.part != 3.5 || c.part != 3.5 || b.paint[3] != k || c.paint[3] != k || !k.is_finite() {
        return None;
    }
    Some((k, [a, b, c].map(|v| Vec3::from(v.p))))
}
fn bounded(t: &Tile, m: &Mesh) -> bool {
    t.reach.is_finite() && m.casters.contains(&t.far.start) && t.far.end <= m.casters.end
}
fn qualified(m: &Mesh, s: &Footprints) -> Option<Vec<bool>> {
    let mut area = vec![0.; s.bounds.len()];
    let mut windows = vec![false; s.bounds.len()];
    for t in m.scenery.iter().filter(|t| bounded(t, m)) {
        for j in (t.far.start as usize..t.far.end as usize).step_by(3) {
            let a = m.vertices.get(m.indices[j] as usize)?;
            let k = a.paint[3];
            if a.part != 3.5 || !(pane(k) || backing(k)) || !s.contains(Vec3::from(a.p)) {
                continue;
            }
            let Some((k, p)) = material(m, j) else {
                continue;
            };
            if !p.iter().copied().all(finite) {
                return None;
            }
            let Some(id) = s.owner(p) else {
                continue;
            };
            windows[id] |= pane(k);
            if t.reach == SHORT && (pane(k) || matches!(k, 0. | 38. | 39. | 40. | 41. | 42. | 64.))
            {
                let n = (p[1] - p[0]).cross(p[2] - p[0]);
                if n.y * n.y < 0.58 * 0.58 * n.length_squared() {
                    area[id] += n.length() * 0.5;
                }
            }
        }
    }
    for (has, a) in windows.iter_mut().zip(area) {
        *has &= a >= 4.;
    }
    Some(windows)
}
#[derive(Debug)]
struct Piece {
    id: usize,
    ix: Range<u32>,
}
fn append(pieces: &mut Vec<Piece>, base: usize, id: usize, ix: Range<u32>) {
    if pieces.len() > base {
        let last = pieces.last_mut().unwrap();
        if last.id == id && last.ix.end == ix.start {
            last.ix.end = ix.end;
            return;
        }
    }
    pieces.push(Piece { id, ix });
}
#[derive(Clone, Copy)]
struct Gate {
    c: Vec3,
    r2: f32,
}
fn include(slot: &mut Option<Bounds>, q: Bounds) {
    if let Some(b) = slot {
        b.include(q)
    } else {
        *slot = Some(q)
    }
}
struct Schedule {
    pieces: Vec<Piece>,
    offsets: Vec<usize>,
    gates: Vec<Gate>,
    revised: bool,
}
impl Schedule {
    fn build(m: &Mesh, kind: Kind, _limit: u64) -> Option<Self> {
        let revised = kind == Kind::Anchored;
        if !m.tiles.is_empty()
            || m.atlas.is_none()
            || m.casters.is_empty()
            || m.scenery.len() > MAX
            || m.indices.len() > u32::MAX as usize
            || m.casters.end as usize > m.indices.len()
        {
            return None;
        }
        let mut end = 0;
        for t in &m.scenery {
            if t.far.start < end
                || t.far.is_empty()
                || t.far.end as usize > m.indices.len()
                || t.far.start % 3 != 0
                || t.far.end % 3 != 0
                || !t.center.is_finite()
                || !t.radius.is_finite()
                || t.radius <= 0.
                || !(matches!(t.reach, 2500. | 5000. | 10000.) || t.reach == f32::INFINITY)
            {
                return None;
            }
            end = t.far.end;
        }
        let marked = Footprints::make_for(&buildings(m, Mode::Marked)?, revised)?;
        let ready = qualified(m, &marked)?;
        let town = Footprints::make_for(&buildings(m, Mode::Town)?, revised)?;
        let mut extents = vec![None; town.bounds.len() + m.scenery.len()];
        let mut pieces = Vec::new();
        let mut offsets = Vec::with_capacity(m.scenery.len() + 1);
        for (i, t) in m.scenery.iter().enumerate() {
            let base = pieces.len();
            offsets.push(base);
            if t.reach != SHORT || !bounded(t, m) {
                continue;
            }
            for j in (t.far.start as usize..t.far.end as usize).step_by(3) {
                let Some((k, p)) = material(m, j) else {
                    continue;
                };
                if !(pane(k) || backing(k) || matches!(k, 43. | 44. | 45.)) {
                    continue;
                }
                if !p.iter().copied().all(finite) {
                    return None;
                }
                if lining(k) && !marked.owner(p).is_some_and(|id| ready[id]) {
                    continue;
                }
                let id = town.owner(p).unwrap_or(town.bounds.len() + i);
                for v in p {
                    include(&mut extents[id], Bounds::point(v));
                }
                append(&mut pieces, base, id, j as u32..j as u32 + 3);
            }
        }
        offsets.push(pieces.len());
        if pieces.is_empty() {
            return None;
        }
        let mut counts = vec![0usize; extents.len()];
        let mut dominant = vec![(usize::MAX, 0usize); extents.len()];
        for (ti, r) in offsets.windows(2).enumerate() {
            for piece in &pieces[r[0]..r[1]] {
                counts[piece.id] += piece.ix.len();
            }
            for piece in &pieces[r[0]..r[1]] {
                let n = std::mem::take(&mut counts[piece.id]);
                if n > dominant[piece.id].1 {
                    dominant[piece.id] = (ti, n);
                }
            }
        }
        let mut batches = vec![None; m.scenery.len()];
        for ((i, n), bounds) in dominant.iter().copied().zip(extents.iter().copied()) {
            if n > 0 {
                include(&mut batches[i], bounds?);
            }
        }
        let mut gates = batches
            .into_iter()
            .map(|b| {
                b.map_or(
                    Gate {
                        c: Vec3::ZERO,
                        r2: 0.,
                    },
                    |v| {
                        let d = (5000. - v.size().length() * 0.5 - 0.25).max(0.);
                        Gate {
                            c: v.center(),
                            r2: d * d,
                        }
                    },
                )
            })
            .collect::<Vec<_>>();
        separate_invalid(
            &m.scenery,
            &mut pieces,
            &offsets,
            &mut gates,
            &dominant,
            &extents,
            revised,
        )?;
        #[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
        if kind == Kind::Clipped && _limit > 0 {
            match paired_liners(m, &town, &gates, &mut pieces, &mut offsets, _limit) {
                Some(n) if cfg!(test) => eprintln!("[WINDOW] edge liners core, additional triangles={n}"),
                None if cfg!(test) => eprintln!("[WINDOW] rejected edge supplement, keeping original schedule"),
                _ => {}
            }
        }
        Some(Self {
            pieces,
            offsets,
            gates,
            revised,
        })
    }
    fn pack(&mut self, stream: &[u32], limit: u64) -> Option<Vec<u32>> {
        let count = self
            .pieces
            .iter()
            .filter(|p| self.gates[p.id].r2 > 0.)
            .map(|p| p.ix.len())
            .sum::<usize>();
        if count == 0 || count > u32::MAX as usize || count as u64 * 4 > limit {
            return None;
        }
        let mut ix = Vec::new();
        ix.try_reserve_exact(count).ok()?;
        let mut compact = Vec::new();
        let mut offsets = Vec::with_capacity(self.offsets.len());
        for r in self.offsets.windows(2) {
            let base = compact.len();
            offsets.push(base);
            for p in &self.pieces[r[0]..r[1]] {
                if self.gates[p.id].r2 <= 0. {
                    continue;
                }
                let start = ix.len() as u32;
                ix.extend_from_slice(stream.get(p.ix.start as usize..p.ix.end as usize)?);
                append(&mut compact, base, p.id, start..ix.len() as u32);
            }
        }
        offsets.push(compact.len());
        self.pieces = compact;
        self.offsets = offsets;
        Some(ix)
    }
    fn mask(&self, origin: Vec3, offset: Vec3) -> [u64; MAX / 64] {
        let mut mask = [0u64; MAX / 64];
        for (i, g) in self.gates.iter().enumerate() {
            let d = if self.revised {
                g.c - origin - offset
            } else {
                g.c - (origin + offset)
            };
            if g.r2 > 0. && d.length_squared() <= g.r2 {
                mask[i / 64] |= 1u64 << (i % 64);
            }
        }
        mask
    }
    fn runs(
        &self,
        tiles: &[Tile],
        pure: &[bool],
        mask: &[u64; MAX / 64],
        visible: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        mut draw: impl FnMut(bool, bool, Range<u32>),
    ) -> (u64, u64) {
        let mut pending: Option<(bool, bool, Range<u32>)> = None;
        let mut n = 0;
        let mut add = 0;
        let mut accept = |extra: bool, fast: bool, ix: Range<u32>| {
            n += ix.len() as u64;
            if extra {
                add += ix.len() as u64;
            }
            if let Some((old, all, r)) = &mut pending {
                if extra == *old && r.end == ix.start {
                    r.end = ix.end;
                    *all &= fast;
                    return;
                }
            }
            if let Some((old, all, r)) = pending.replace((extra, fast, ix)) {
                draw(old, all, r);
            }
        };
        for (i, t) in tiles.iter().enumerate() {
            if !visible(t) {
                continue;
            }
            if near(t) {
                accept(false, pure[i], t.far.clone());
                continue;
            }
            for p in &self.pieces[self.offsets[i]..self.offsets[i + 1]] {
                if mask[p.id / 64] & (1u64 << (p.id % 64)) != 0 {
                    accept(true, true, p.ix.clone());
                }
            }
        }
        if let Some((old, all, r)) = pending {
            draw(old, all, r);
        }
        (n, add)
    }
}
// Keep the compact CPU stream private until B has published or replayed.
// A rejected mixed-page candidate must not invalidate the fallback windows.
pub(super) struct Pending {
    clip: Option<ClipList>,
    kind: Kind,
    schedule: Schedule,
    indices: Vec<u32>,
    layout: (u64, u32, Range<u32>),
    tiles: Vec<Stamp>,
    log: bool,
}
#[derive(Debug, Clone, PartialEq, Eq)]
struct Stamp(usize, [u32; 5], Range<u32>);
fn stamp(t: &Tile) -> Stamp {
    Stamp(
        t.id,
        [t.center.x, t.center.y, t.center.z, t.radius, t.reach].map(f32::to_bits),
        t.far.clone(),
    )
}
pub(super) struct Plan {
    clip: Option<ClipList>,
    schedule: Schedule,
    packed: w::Buffer,
    log: bool,
}
impl Pending {
    fn build(m: &Mesh, kind: Kind, limit: u64, log: bool) -> Option<Self> {
        let Some(mut schedule) = Schedule::build(m, kind, limit) else {
            eprintln!("[WINDOW] rejected {kind:?} source");
            return None;
        };
        let Some(indices) = schedule.pack_for_publish(m, kind, limit) else {
            eprintln!("[WINDOW] rejected {kind:?} index extent");
            return None;
        };
        let clip = if kind == Kind::Clipped { ClipList::build(m, &indices) } else { None };
        let n = u32::try_from(m.indices.len()).ok()?;
        let layout = (
            u64::try_from(m.vertices.len())
                .ok()?
                .checked_mul(super::SURVEY_STRIDE)?,
            n,
            m.casters.clone(),
        );
        if log {
            eprintln!(
                "[WINDOW] {kind:?} 00 prepared {} indices {} pieces",
                indices.len(),
                schedule.pieces.len()
            );
        }
        Some(Self {
            clip,
            kind,
            schedule,
            indices,
            layout,
            tiles: m.scenery.iter().map(stamp).collect(),
            log,
        })
    }
    // Called only when settle() regenerates page 00 from its source, as
    // opposed to keeping the existing untouched page. Never reread policy.
    pub(super) fn replay(self, d: &w::Device, m: &Mesh) -> Option<Self> {
        let (kind, log) = (self.kind, self.log);
        drop(self);
        Self::build(m, kind, d.limits().max_buffer_size, log)
    }
    fn accept(
        &self,
        owned: bool,
        v_bytes: u64,
        i_bytes: u64,
        n: u32,
        casters: &Range<u32>,
        tiles: &[Tile],
        pure_len: usize,
    ) -> bool {
        !owned
            && v_bytes == self.layout.0
            && i_bytes == u64::from(self.layout.1) * 4
            && n == self.layout.1
            && *casters == self.layout.2
            && tiles.len() + 1 == self.schedule.offsets.len()
            && pure_len == tiles.len()
            && self.tiles.len() == tiles.len()
            && self.tiles.iter().zip(tiles).all(|(a, t)| *a == stamp(t))
    }
    pub(super) fn publish(self, places: &[Geometry], d: &w::Device, owned: bool) -> Option<Plan> {
        if owned {
            eprintln!(
                "[WINDOW] B published 00, independent {:?} standby discarded",
                self.kind
            );
            return None;
        }
        if !places.first().is_some_and(|p| {
            !p.facade
                && p.index_format == w::IndexFormat::Uint32
                && self.accept(
                    owned,
                    p.v.size(),
                    p.i.size(),
                    p.len,
                    &p.casters,
                    &p.scenery,
                    p.pure35.len(),
                )
        }) {
            eprintln!("[WINDOW] rejected changed 00 layout, using original page");
            return None;
        }
        let packed = super::array(
            d,
            "Mixed page window extension",
            &self.indices,
            w::BufferUsages::INDEX,
        );
        if self.log {
            eprintln!("[WINDOW] mixed page published");
        }
        Some(Plan {
            clip: self.clip,
            schedule: self.schedule,
            packed,
            log: self.log,
        })
    }
}
impl Plan {
    pub(super) fn new(d: &w::Device, m: &Mesh, flight: bool) -> Option<Pending> {
        if !flight || !cfg!(all(target_os = "macos", not(feature = "survey143"))) {
            return None;
        }
        Pending::build(m, selected()?, d.limits().max_buffer_size, logging())
    }
    pub(super) fn draw(
        &self,
        renderer: &Renderer,
        page: &Geometry,
        p: &mut w::RenderPass,
        vp: Mat4,
        origin: Vec3,
        offset: Vec3,
        visible: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        _time: f32,
    ) -> Option<u64> {
        if !std::ptr::eq(page, renderer.places.first()?) || !(origin + offset).is_finite() {
            return None;
        }
        if self.schedule.revised {
            review::focal(vp, renderer.dim)?;
        } else {
            let rows = vp.transpose();
            let f = (0.5 * renderer.dim[0] as f32 * rows.x_axis.truncate().length())
                .max(0.5 * renderer.dim[1] as f32 * rows.y_axis.truncate().length());
            if !vp.is_finite()
                || renderer.dim.contains(&0)
                || !f.is_finite()
                || f <= 0.
                || (rows.w_axis.truncate().length_squared() - 1.).abs() > 1e-3
            {
                return None;
            }
        }
        let mask = self.schedule.mask(origin, offset);
        let mut packed = false;
        let mut fast = false;
        let (mut n, mut add) = (0u64, 0u64);
        let view = self.clip.as_ref().and_then(|_| ClipView::new(vp, origin));
        self.schedule.runs(
            &page.scenery,
            &page.pure35,
            &mask,
            visible,
            near,
            |extra, pure, ix| {
                let mut emit = |ix: Range<u32>| {
                    n += ix.len() as u64;
                    if extra { add += ix.len() as u64; }
                    if extra != packed {
                        let buffer = if extra { &self.packed } else { &page.i };
                        p.set_index_buffer(buffer.slice(..), w::IndexFormat::Uint32);
                        packed = extra;
                    }
                    if let Some(special) = &renderer.city_pure35 {
                        if pure != fast {
                            p.set_pipeline(if pure {
                                &special.main
                            } else {
                                &renderer.city[0].main
                            });
                            fast = pure;
                        }
                    }
                    p.draw_indexed(ix, 0, 0..1);
                };
                if let (Some(list), Some(view)) = (&self.clip, &view) {
                    list.submit(extra, ix, view, &mut emit);
                } else {
                    emit(ix);
                }
            },
        );
        if self.log {
            eprintln!(
                "[WINDOW] 00 t={_time:.4} source_tri={} extra_tri={}",
                (n - add) / 3,
                add / 3
            );
        }
        Some(n)
    }
}

// AN56 reviewed
// Split only an unsafe shared gate back into its constituent owners.
// The original mixed page is always authoritative for each near range.
fn separate_invalid(
    tiles: &[Tile],
    pieces: &mut [Piece],
    offsets: &[usize],
    gates: &mut Vec<Gate>,
    dominant: &[(usize, usize)],
    extents: &[Option<Bounds>],
    revised: bool,
) -> Option<()> {
    let bad = |t: &Tile, g: &Gate| SHORT + t.radius + t.center.distance(g.c) + 0.1 >= g.r2.sqrt();
    let mut failed = vec![false; gates.len()];
    for (ti, r) in offsets.windows(2).enumerate() {
        for p in &pieces[r[0]..r[1]] {
            let i = dominant[p.id].0;
            if bad(&tiles[ti], &gates[i]) {
                if !revised {
                    return None;
                }
                failed[i] = true;
                gates[i].r2 = 0.;
            }
        }
    }
    let mut single = if failed.iter().any(|&q| q) {
        vec![None; extents.len()]
    } else {
        Vec::new()
    };
    for (ti, r) in offsets.windows(2).enumerate() {
        for p in &mut pieces[r[0]..r[1]] {
            let owner = p.id;
            let i = dominant[owner].0;
            p.id = i;
            if !failed[i] {
                continue;
            }
            if single[owner].is_none() && gates.len() < MAX {
                let b = extents[owner]?;
                let d = (5000. - b.size().length() * 0.5 - 0.25).max(0.);
                single[owner] = Some(gates.len());
                gates.push(Gate {
                    c: b.center(),
                    r2: d * d,
                });
            }
            if let Some(k) = single[owner] {
                p.id = k;
                if bad(&tiles[ti], &gates[k]) {
                    gates[k].r2 = 0.;
                }
            }
        }
    }
    Some(())
}

// A main-view refinement of the original ordered draw list. No occlusion,
// temporal state, mesh substitution, vertex remapping or added GPU buffers.
const CLIP_INDICES: usize = 384 * 3;
const CLIP_MIN_SPLIT: usize = 6144 * 3;

struct ClipBlock {
    ix: Range<u32>,
    center: Vec3,
    half: Vec3,
}
struct ClipView {
    origin: Vec3,
    sides: [(Vec3, Vec3, f32); 4],
}
impl ClipView {
    fn new(vp: Mat4, origin: Vec3) -> Option<Self> {
        if !vp.is_finite() || !finite(origin) {
            return None;
        }
        let r = vp.transpose();
        let mut sides = [(Vec3::ZERO, Vec3::ZERO, 0.); 4];
        for (side, axis) in sides.iter_mut().zip([r.x_axis, -r.x_axis, r.y_axis, -r.y_axis]) {
            // The shader evaluates w and x/y separately. Allow for their
            // individual rounding, even for a highly asymmetric projection.
            let plane = r.w_axis + axis;
            let normal = plane.truncate();
            let len = normal.length();
            if !plane.is_finite() || !len.is_finite() || len < 1e-5 {
                return None;
            }
            let bound = (r.w_axis.abs() + axis.abs()).dot(Vec3::splat(131072.).extend(1.));
            let guard = len + 64. * f32::EPSILON * bound;
            if !guard.is_finite() || !(plane.w + guard).is_finite() {
                return None;
            }
            *side = (normal, normal.abs(), plane.w + guard);
        }
        Some(Self { origin, sides })
    }
    #[inline]
    fn outside(&self, b: &ClipBlock) -> bool {
        let delta = b.center - self.origin;
        self.sides.iter().any(|&(n, an, w)| n.dot(delta) + an.dot(b.half) + w < 0.)
    }
}
struct ClipList {
    ordinary: Vec<ClipBlock>,
    extra: Vec<ClipBlock>,
}
impl ClipList {
    fn build(m: &Mesh, packed: &[u32]) -> Option<Self> {
        // Schedule::build already checked lengths, alignment and disjoint
        // ranges. A missing/animated corner leaves the entire chunk intact.
        let mut ordinary = Vec::new();
        let mut extra = Vec::new();
        let eligible = || m.scenery.iter().filter(|t| t.reach == SHORT && bounded(t, m));
        ordinary.try_reserve_exact(eligible().map(|t| t.far.len().div_ceil(CLIP_INDICES)).sum()).ok()?;
        extra.try_reserve_exact(packed.len().div_ceil(CLIP_INDICES)).ok()?;
        let collect = |dst: &mut Vec<ClipBlock>, ix: &[u32], start: u32| {
            'block: for (i, chunk) in ix.chunks(CLIP_INDICES).enumerate() {
                let mut lo = Vec3::splat(f32::INFINITY);
                let mut hi = Vec3::splat(f32::NEG_INFINITY);
                for &id in chunk {
                    let Some(v) = m.vertices.get(id as usize) else { continue 'block };
                    let p = Vec3::from(v.p);
                    if v.part != 3.5 || !finite(p) { continue 'block; }
                    lo = lo.min(p);
                    hi = hi.max(p);
                }
                let first = start + (i * CLIP_INDICES) as u32;
                dst.push(ClipBlock {
                    ix: first..first + chunk.len() as u32,
                    center: (lo + hi) * 0.5,
                    half: (hi - lo) * 0.5,
                });
            }
        };
        for t in eligible() {
            collect(&mut ordinary, &m.indices[t.far.start as usize..t.far.end as usize], t.far.start);
        }
        collect(&mut extra, packed, 0);
        Some(Self { ordinary, extra })
    }
    #[inline]
    fn submit(&self, extra: bool, mut ix: Range<u32>, view: &ClipView, mut emit: impl FnMut(Range<u32>)) {
        let blocks = if extra { &self.extra } else { &self.ordinary };
        let start = blocks.partition_point(|v| v.ix.end <= ix.start);
        let mut best = 0..0;
        let mut gap = 0..0;
        for b in &blocks[start..] {
            if b.ix.start >= ix.end { break; }
            if !view.outside(b) { continue; }
            let first = b.ix.start.max(ix.start);
            let end = b.ix.end.min(ix.end);
            if first == ix.start {
                ix.start = end;
            } else if first == gap.end {
                gap.end = end;
            } else {
                if gap.len() > best.len() { best = gap; }
                gap = first..end;
            }
        }
        // Prefix and suffix cost no additional submission. Pay for a single
        // interior split only when a sufficiently large contiguous span goes.
        if gap.end == ix.end { ix.end = gap.start; }
        else if gap.len() > best.len() { best = gap; }
        if best.len() >= CLIP_MIN_SPLIT {
            emit(ix.start..best.start);
            ix.start = best.end;
        }
        if !ix.is_empty() { emit(ix); }
    }
}

// Whole authored quads only. Match one complete perimeter edge against a
// real window in the same source tile and use that window's original gate.
#[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
fn paired_liners(
    m: &Mesh, town: &Footprints, gates: &[Gate], pieces: &mut Vec<Piece>,
    offsets: &mut Vec<usize>, limit: u64,
) -> Option<usize> {
    // Maximum added source triangles for a page. A rejection drops the
    // supplement as one unit, never preferentially shortening later tiles.
    const MAX_EXTRA: usize = 49_152;
    const MIN_BODY: f32 = 8.0;
    const MIN_METAL: f32 = 6.0;

    // Both authored triangles must share their source diagonal by index.
    // No recomposition, winding change or test against the flight direction.
    fn face(m: &Mesh, j: usize, window: bool) -> Option<(f32, [Vec3; 4])> {
        let ix = m.indices.get(j..j + 6)?;
        if ix[0] != ix[3] || ix[2] != ix[4] || ix[1] == ix[5] { return None; }
        let (k, p) = material(m, j)?;
        if window {
            if !matches!(k, 32. | 32.25 | 37. | 37.25) { return None; }
        } else if !matches!(k, 0. | 33. | 34.) { return None; }
        let (other, q) = material(m, j + 3)?;
        if other != k { return None; }
        let a = (p[1] - p[0]).cross(p[2] - p[0]);
        let b = (q[1] - q[0]).cross(q[2] - q[0]);
        let (u, v) = (a.length(), b.length());
        let tilt = if window { 0.35 } else { 0.25 };
        if !(a.y.abs() < tilt * u && b.y.abs() < tilt * v) { return None; }
        if !window {
            let min_area = if k == 0. { MIN_BODY } else if k == 33. { MIN_METAL } else { 1.2 };
            if !((u + v) * 0.5 >= min_area && a.dot(b) >= 0.995 * u * v) { return None; }
        }
        Some((k, [p[0], p[1], p[2], q[2]]))
    }
    fn building(town: &Footprints, v: [Vec3; 4]) -> Option<usize> {
        let who = town.owner([v[0], v[1], v[2]])?;
        if town.owner([v[0], v[2], v[3]]) != Some(who) { return None; }
        let shell = town.bounds[who];
        (shell.size().y - 2. * PAD.y <= 36.).then_some(who)
    }
    fn touches(q: [Vec3; 4], window: [Vec3; 4], max2: f32) -> bool {
        for i in 0..4 {
            for j in 0..4 {
                if q[i].distance_squared(window[j]) > max2 { continue; }
                let next = q[(i + 1) % 4];
                if next.distance_squared(window[(j + 1) % 4]) <= max2
                    || next.distance_squared(window[(j + 3) % 4]) <= max2 {
                    return true;
                }
            }
        }
        false
    }
    let mut links = Vec::new();
    links.try_reserve_exact(town.bounds.len()).ok()?;
    links.resize(town.bounds.len(), None::<(usize, usize, usize)>);
    let mut windows = Vec::<([Vec3; 4], Option<usize>)>::new();
    let mut merged = Vec::new();
    merged.try_reserve_exact(pieces.len()).ok()?;
    let mut next = Vec::new();
    next.try_reserve_exact(offsets.len()).ok()?;
    let mut added = 0usize;
    for (ti, pair) in offsets.windows(2).enumerate() {
        let base = merged.len();
        next.push(base);
        let old = &pieces[pair[0]..pair[1]];
        if old.is_empty() { continue; }
        let tile = &m.scenery[ti];
        windows.clear();
        for item in old {
            for j in (item.ix.start..item.ix.end.saturating_sub(3)).step_by(3) {
                let Some((_, q)) = face(m, j as usize, true) else { continue };
                let Some(owner) = building(town, q) else { continue };
                let previous = links[owner].filter(|s| s.0 == ti);
                if previous.is_some_and(|s| s.1 != item.id) { return None; }
                windows.try_reserve(1).ok()?;
                links[owner] = Some((ti, item.id, windows.len()));
                windows.push((q, previous.map(|s| s.2)));
            }
        }
        let mut at = tile.far.start;
        for item in old.iter().map(Some).chain(std::iter::once(None)) {
            let stop = item.map_or(tile.far.end, |p| p.ix.start);
            if !windows.is_empty() {
                let mut consumed = at;
                for j in (at..stop.saturating_sub(3)).step_by(3) {
                    if j < consumed { continue; }
                    let Some((k, q)) = face(m, j as usize, false) else { continue };
                    let Some(owner) = building(town, q) else { continue };
                    let Some((stamp, id, start)) = links[owner] else { continue };
                    if stamp != ti { continue; }
                    // The original ownership search allows a 2.4 m pad.
                    // A supplemental face must hug the unpadded shell.
                    let b = town.bounds[owner];
                    let inset = PAD - Vec3::splat(0.26);
                    let tight = Bounds { lo: b.lo + inset, hi: b.hi - inset };
                    if !q.iter().all(|&v| tight.contains(v)) { continue; }
                    let g = gates[id];
                    let r = g.r2.sqrt();
                    let budget = 5000.0 - r - 0.25;
                    if !(budget > 0.0 && SHORT + tile.radius + tile.center.distance(g.c) + 0.1 < r
                        && q.iter().all(|v| v.distance_squared(g.c) <= budget*budget)) { continue; }
                    let gap = if k == 34. { 0.03 } else { 0.24 };
                    let mut link = Some(start);
                    while let Some(i) = link {
                        let (window, tail) = windows[i];
                        if touches(q, window, gap * gap) {
                            if added + 2 > MAX_EXTRA { return None; }
                            merged.try_reserve(1).ok()?;
                            append(&mut merged, base, id, j..j+6);
                            consumed = j + 6;
                            added += 2;
                            break;
                        }
                        link = tail;
                    }
                }
            }
            if let Some(item) = item {
                merged.try_reserve(1).ok()?;
                append(&mut merged, base, item.id, item.ix.clone());
                at = item.ix.end;
            }
        }
    }
    next.push(merged.len());
    let count = merged.iter().map(|p| p.ix.len() as u64).sum::<u64>();
    if count > u32::MAX as u64 || count * 4 > limit { return None; }
    if added > 0 {
        *pieces = merged;
        *offsets = next;
    }
    Some(added)
}

impl Schedule {
    fn pack_for_publish(&mut self, m: &Mesh, _kind: Kind, limit: u64) -> Option<Vec<u32>> {
        if let Some(indices) = self.pack(&m.indices, limit) {
            return Some(indices);
        }
        #[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
        if _kind == Kind::Clipped {
            if cfg!(test) { eprintln!("[WINDOW] retry original schedule after index packing failure"); }
            self.pieces = Vec::new();
            self.offsets = Vec::new();
            self.gates = Vec::new();
            *self = Self::build(m, _kind, 0)?;
            return self.pack(&m.indices, limit);
        }
        None
    }
}
