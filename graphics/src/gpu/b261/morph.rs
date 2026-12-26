//! Gradual change between levels of the city hierarchy. CPU side, no wgpu.
//!
//! A cluster is replaced when the error of its group shrinks below the
//! tolerance. Up to that distance its corners travel towards the replacement,
//! so that both shapes agree at the switch. The state is a function of the
//! camera alone: no history, flying back retraces the same shapes.
//!
//! Clusters, triangle order and index ranges of [`Data`] stay as they are.
//! Selection (cpu.rs, compute.wgsl) needs no change and may even disagree with
//! [`amounts`] in the last bit, both sides of a switch look the same there.
use super::{Cluster, Cut, Data};
use std::collections::HashMap;
#[path = "seams.rs"]
mod seams;
use std::hash::{BuildHasherDefault, Hasher};

/// Corner ids from here on index the table of end positions.
const MOVED: u32 = 1 << 31;
const NONE: u32 = u32::MAX;
/// `start` of a group that must not be seen half way, for instance because
/// paving would pass through a mound. It switches at once.
pub(super) const SNAP: f32 = 1.;
/// A change takes at least the last fifth of the distance to the switch.
const EARLY: f32 = 0.8;
const GROWTH: f32 = 1.25;
/// B1 stores infinite errors as 1e30, B3 and B4 never accept from 1e29 on.
const NEVER: f32 = 1e29;
/// FacadeVertex. Position first, then normal and material, then colour.
const STRIDE: usize = 24;

/// Second vertex stream, `Uint32x3`, same index as the vertex.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash, bytemuck::Pod, bytemuck::Zeroable)]
pub(super) struct Move {
    /// Half floats, metres.
    pub step: [u16; 3],
    /// Slot in the amounts of the page. 0 never changes.
    pub group: u16,
    /// Three times 10 bits, square root of the colour in 1/512. Bit 30: used.
    pub tint: u32,
}
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(super) struct Group {
    pub sphere: [f32; 4],
    pub error: f32,
    pub start: f32,
}
pub(super) struct Morph {
    /// One per vertex of [`Data`] after [`attach`].
    pub moves: Vec<Move>,
    /// Slot 0 is reserved.
    pub groups: Vec<Group>,
    /// Slot that replaces each cluster and slot that made it, 0 for none.
    pub up: Vec<u16>,
    pub down: Vec<u16>,
    /// Pairs of groups that had to be put in order, see [`mend`], and groups
    /// whose record changed for it.
    pub mended: [usize; 2],
    /// Groups that must have switched before each one begins.
    pub before: Vec<Vec<u16>>,
}

/// What `unpack2x16float` makes of it.
fn unhalf(h: u16) -> f32 {
    let (s, e, m) = (h >> 15, (h >> 10 & 31) as i32, f32::from(h & 1023));
    let v = if e == 0 { 0. } else { (1. + m / 1024.) * 2f32.powi(e - 15) };
    if s == 1 { -v } else { v }
}
/// Nearest half float. Below 6e-5 m it becomes zero, the builder pays for it.
fn half(x: f32) -> u16 {
    let b = x.to_bits();
    let sign = (b >> 16 & 0x8000) as u16;
    let e = (b >> 23 & 255) as i32 - 112;
    if e <= 0 {
        return 0;
    }
    let v = ((e as u32) << 10) + ((b & 0x7f_ffff) + 0x1000 >> 13);
    sign | v.min(0x7bff) as u16
}

#[derive(Default)]
struct Mix(u64);
impl Hasher for Mix {
    fn finish(&self) -> u64 {
        self.0 ^ self.0 >> 29
    }
    fn write(&mut self, b: &[u8]) {
        for c in b.chunks(8) {
            let mut w = [0; 8];
            w[..c.len()].copy_from_slice(c);
            self.0 = (self.0.rotate_left(23) ^ u64::from_le_bytes(w)).wrapping_mul(0x9E37_79B9_7F4A_7C15);
        }
    }
}
type Map<K, V> = HashMap<K, V, BuildHasherDefault<Mix>>;

/// What the change of shape needs from a `SKYLOD04` file.
pub(super) struct Recipe {
    pub clusters: Vec<Record>,
    /// Three welded corners and a face per triangle.
    pub tris: Vec<[u32; 4]>,
    /// The same when its group has fully changed.
    pub next: Vec<[u32; 4]>,
    pub groups: Vec<Group>,
    pub spots: Vec<[f32; 3]>,
    pub positions: Vec<[f32; 3]>,
    pub faces: usize,
    pub page: usize,
}
/// Words of a cluster record: three spheres, two errors, first, count, level,
/// up, down.
pub(super) type Record = [u32; 19];
fn key(r: &Record) -> [u32; 15] {
    let mut k = [0; 15];
    k[..14].copy_from_slice(&r[..14]);
    k[14] = r[15];
    k
}

impl Recipe {
    pub fn read(b: &[u8], id: usize) -> Result<Self, String> {
        let word = |o: usize| b.get(o..o + 4).map(|w| u32::from_le_bytes(w.try_into().unwrap()));
        if b.get(..8) != Some(b"SKYLOD04") {
            return Err("not a SKYLOD04 file".into());
        }
        let mut n = [0usize; 9];
        for (k, n) in n.iter_mut().enumerate() {
            *n = word(8 + 4 * k).ok_or("short header")? as usize;
        }
        let [clusters, tris, positions, samples, _, page, tints, groups, spots] = n;
        if page != id {
            return Err(format!("file is for page {page}, not {id}"));
        }
        let mut at = 44;
        // Sizes come from the file: check before anything is allocated.
        let mut part = |count: usize, size: usize| -> Result<&[u8], String> {
            let end = count.checked_mul(size).and_then(|l| l.checked_add(at)).filter(|&e| e <= b.len()).ok_or("file is cut off")?;
            let s = &b[at..end];
            at = end;
            Ok(s)
        };
        fn all<T: bytemuck::Pod>(b: &[u8]) -> Vec<T> {
            b.chunks_exact(std::mem::size_of::<T>()).map(bytemuck::pod_read_unaligned).collect()
        }
        let r = Self {
            clusters: all(part(clusters, 76)?),
            tris: all(part(tris, 16)?),
            next: all(part(tris, 16)?),
            groups: std::iter::once(Group { start: SNAP, ..Default::default() })
                .chain(all::<[f32; 6]>(part(groups, 24)?).iter().map(|g| Group { sphere: [g[0], g[1], g[2], g[3]], error: g[4], start: g[5] }))
                .collect(),
            spots: all(part(spots, 12)?),
            positions: all(part(positions, 12)?),
            faces: samples.saturating_add(tints),
            page: id,
        };
        part(samples, 4)?;
        part(tints, 16)?;
        if at != b.len() {
            return Err("file is longer than its header says".into());
        }
        if r.groups.len() > usize::from(u16::MAX) {
            return Err("too many groups".into());
        }
        r.verify().map(|()| r)
    }
    fn end(&self, id: u32) -> Option<[f32; 3]> {
        if id >= MOVED { self.spots.get((id - MOVED) as usize) } else { self.positions.get(id as usize) }.copied()
    }
    /// All ids in range, groups finite, and the order of errors that makes a
    /// cluster look original when it appears.
    fn verify(&self) -> Result<(), String> {
        for g in &self.groups[1..] {
            if !(g.error > 0. && g.error < NEVER && (EARLY..=SNAP).contains(&g.start) && g.sphere.iter().all(|x| x.is_finite())) {
                return Err("bad group".into());
            }
        }
        for c in &self.clusters {
            let (first, count, up, down) = (c[14] as usize, c[15] as usize, c[17], c[18]);
            let slots = self.groups.len() as u32 - 1;
            if first + count > self.tris.len() || (up != NONE && up >= slots) || (down != NONE && down >= slots) {
                return Err("cluster out of range".into());
            }
            let same = |g: &Group, s: &[u32], e: u32| g.sphere.map(f32::to_bits) == *s && g.error.to_bits() == e;
            if up != NONE {
                let g = &self.groups[up as usize + 1];
                if !same(g, &c[8..12], c[13]) {
                    return Err("group differs from its clusters".into());
                }
                if f32::from_bits(c[12]) > g.start * g.error * (1. + 1e-6) {
                    return Err("a cluster changes before it appears".into());
                }
            }
            if down != NONE && !same(&self.groups[down as usize + 1], &c[4..8], c[12]) {
                return Err("cluster differs from the group that made it".into());
            }
        }
        Ok(())
    }
}

/// Split the vertices of `data` where neighbours change differently and return
/// how each one moves. Existing vertices keep their number and their bytes,
/// extra ones are appended. `data` is untouched when this fails. Without `fade`
/// nothing moves and no vertex is added, only the order of switches is mended.
pub(super) fn attach(recipe: &Recipe, data: &mut Data, fade: bool) -> Result<Morph, String> {
    if data.vertices.len() % STRIDE != 0 {
        return Err("not a facade page".into());
    }
    let count = data.vertices.len() / STRIDE;
    let vertex = |i: u32| -> Option<&[u8]> { data.vertices.get(i as usize * STRIDE..(i as usize + 1) * STRIDE) };
    let xyz = |v: &[u8]| -> [u32; 3] { bytemuck::pod_read_unaligned(&v[..12]) };

    // The loader may have reordered or dropped clusters. Pair them by their
    // record, then insist on every single corner.
    let mut known: Map<[u32; 15], Vec<u32>> = Map::default();
    for (i, r) in recipe.clusters.iter().enumerate().rev() {
        known.entry(key(r)).or_default().push(i as u32);
    }
    let mut pair = Vec::with_capacity(data.clusters.len());
    // Look of each face, from the packed vertices themselves. Whatever light
    // or period the loader prepared is therefore also what a face turns into.
    let mut look: Vec<Option<[u8; 12]>> = vec![None; recipe.faces];
    for c in &data.clusters {
        let mut k = [0u32; 15];
        k[..12].copy_from_slice(bytemuck::cast_slice(&[c.bounds, c.own, c.parent]));
        k[12] = c.error.to_bits();
        k[13] = if c.parent_error >= NEVER { f32::INFINITY.to_bits() } else { c.parent_error.to_bits() };
        k[14] = c.count;
        let range = c.first as usize * 3..(c.first as usize + c.count as usize) * 3;
        let corners = data.indices.get(range).ok_or("cluster outside the index list")?;
        let fits = |&i: &u32| {
            let first = recipe.clusters[i as usize][14] as usize;
            corners.chunks_exact(3).zip(&recipe.tris[first..]).all(|(ix, t)| {
                t[3] == NONE || (0..3).all(|k| {
                    let place = recipe.positions.get(t[k] as usize).map(|p| p.map(f32::to_bits));
                    place.is_some() && vertex(ix[k]).map(xyz) == place
                })
            })
        };
        let list = known.get_mut(&k).ok_or("cluster is not in the file")?;
        let at = list.iter().rposition(fits).ok_or("corners differ from the file")?;
        let i = list.remove(at);
        let first = recipe.clusters[i as usize][14] as usize;
        for (ix, t) in corners.chunks_exact(3).zip(&recipe.tris[first..]).filter(|(_, t)| t[3] != NONE) {
            for &v in ix {
                let v: [u8; 12] = vertex(v).ok_or("vertex out of range")?[12..].try_into().unwrap();
                match look.get_mut(t[3] as usize).ok_or("bad face number")? {
                    Some(l) if *l != v => return Err("a face with two looks".into()),
                    l => *l = Some(v),
                }
            }
        }
        pair.push(i);
    }

    let colour = |l: &[u8; 12]| -> [f32; 3] {
        let u: f32 = bytemuck::pod_read_unaligned(&l[4..8]);
        let vw: [i16; 2] = bytemuck::pod_read_unaligned(&l[8..]);
        [u, f32::from(vw[0]) / 1024., f32::from(vw[1]) / 1024.]
    };
    let goal = |from: u32, to: u32| -> u32 {
        let find = |f: u32| look.get(f as usize).copied().flatten();
        let (Some(a), Some(b)) = (find(from), find(to)) else { return 0 };
        if a[4..] == b[4..] {
            return 0;
        }
        let q = colour(&b).map(|c| ((c.max(0.).sqrt() * 512.).round() as u32).min(1023));
        q[0] | q[1] << 10 | q[2] << 20 | 1 << 30
    };

    let mut moves: Vec<Option<Move>> = vec![None; count];
    let mut extra: Map<(u32, Move), u32> = Map::default();
    let mut indices = data.indices.clone();
    let mut bounds: Vec<f32> = data.clusters.iter().map(|c| c.bounds[3]).collect();
    let mut copies: Vec<u32> = vec![];
    let slot = |g: u32| if g == NONE { 0 } else { g as u16 + 1 };
    let (mut ups, mut downs) = (Vec::with_capacity(pair.len()), Vec::with_capacity(pair.len()));
    for ((c, &i), radius) in data.clusters.iter().zip(&pair).zip(&mut bounds) {
        let r = &recipe.clusters[i as usize];
        let (group, first) = (slot(r[17]), r[14] as usize);
        ups.push(group);
        downs.push(slot(r[18]));
        for n in 0..c.count as usize {
            let (t, next) = (&recipe.tris[first + n], &recipe.next[first + n]);
            let still = !fade || group == 0 || t[3] == NONE;
            let tint = if still { 0 } else { goal(t[3], next[3]) };
            for k in 0..3 {
                let at = (c.first as usize + n) * 3 + k;
                let v = indices[at];
                let mut m = Move::default();
                if !still {
                    let from = recipe.positions[t[k] as usize];
                    let to = recipe.end(next[k]).ok_or("end position out of range")?;
                    m = Move { step: std::array::from_fn(|a| half(to[a] - from[a])), group, tint };
                    // Where the shader ends, not where the builder meant it to.
                    let far = (0..3).map(|a| f64::from(from[a] + unhalf(m.step[a])) - f64::from(c.bounds[a])).map(|d| d * d).sum::<f64>().sqrt();
                    *radius = radius.max((far * (1. + 1e-6) + 1e-4) as f32);
                    if m.step == [0; 3] && tint == 0 {
                        m = Move::default(); // shared by neighbours of any group
                    }
                }
                let own = moves.get_mut(v as usize).ok_or("vertex out of range")?;
                match own {
                    None => *own = Some(m),
                    Some(o) if *o == m => {}
                    Some(_) => {
                        indices[at] = *extra.entry((v, m)).or_insert_with(|| {
                            copies.push(v);
                            moves.push(Some(m));
                            moves.len() as u32 - 1
                        });
                    }
                }
            }
        }
    }
    data.vertices.reserve_exact(copies.len() * STRIDE);
    for v in copies {
        let at = v as usize * STRIDE;
        data.vertices.extend_from_within(at..at + STRIDE);
    }
    data.indices = indices;
    for (c, r) in data.clusters.iter_mut().zip(bounds) {
        c.bounds[3] = r;
    }
    let moves = moves.into_iter().map(Option::unwrap_or_default).collect();
    let mut morph = Morph { moves, groups: recipe.groups.clone(), up: ups, down: downs, mended: [0; 2], before: vec![] };
    mend(recipe, &pair, &mut morph);
    morph.publish(&mut data.clusters);
    Ok(morph)
}

impl Morph {
    /// Copy the records of the groups into the clusters they concern.
    fn publish(&self, clusters: &mut [Cluster]) {
        for (i, c) in clusters.iter_mut().enumerate() {
            if self.down[i] != 0 {
                let g = &self.groups[self.down[i] as usize];
                (c.own, c.error) = (g.sphere, g.error);
            }
            if self.up[i] != 0 {
                let g = &self.groups[self.up[i] as usize];
                (c.parent, c.parent_error) = (g.sphere, g.error);
            }
        }
    }
    /// Restore the order of errors after some have grown: a group is judged
    /// at a sphere that holds those of all `before` it, with a larger error.
    /// The builder numbers groups level by level, children before parents.
    fn settle(&mut self, before: &[Vec<u16>]) -> usize {
        let mut changed = 0;
        for g in 1..self.groups.len() {
            let old = self.groups[g];
            let mut q = old;
            let mut worst = 0f32;
            for &b in &before[g] {
                let b = self.groups[b as usize];
                worst = worst.max(b.error);
                q.sphere = around(q.sphere, b.sphere);
            }
            q.error = q.error.max(worst * GROWTH);
            if q.start < SNAP {
                q.start = (worst / q.error).max(EARLY);
            }
            self.groups[g] = q;
            changed += usize::from(q != old);
        }
        changed
    }
    /// For each group, those that made the clusters it replaces.
    fn children(&self) -> Vec<Vec<u16>> {
        let mut before = vec![vec![]; self.groups.len()];
        for (&up, &down) in self.up.iter().zip(&self.down) {
            if up != 0 && down != 0 && !before[up as usize].contains(&down) {
                before[up as usize].push(down);
            }
        }
        // The order in which spheres are joined must not depend on the loader.
        before.iter_mut().for_each(|b| b.sort_unstable());
        before
    }
}
/// `a` if it already holds `b`, otherwise the smallest sphere around both.
fn around(a: [f32; 4], b: [f32; 4]) -> [f32; 4] {
    let [p, q] = [a, b].map(|s| s.map(f64::from));
    let d = (0..3).map(|k| (p[k] - q[k]).powi(2)).sum::<f64>().sqrt();
    if d + q[3] <= p[3] * (1. + 1e-5) + 1e-3 {
        return a;
    }
    if d + p[3] <= q[3] {
        return b;
    }
    let r = (d + p[3] + q[3]) * 0.5;
    let c: [f64; 3] = std::array::from_fn(|k| p[k] + (q[k] - p[k]) * ((r - p[3]) / d));
    [c[0] as f32, c[1] as f32, c[2] as f32, (r * (1. + 1e-6) + 1e-2) as f32]
}

/// The builder locks a corner only while two groups of the same level use it.
/// Suppose group A drops a sliver and with it a corner on its border. One
/// level up only the neighbour B still uses that corner and may move it. If B
/// was not made from A nothing orders their switches, and a view may show the
/// old A beside the moving or replaced B: a hole, with or without gradual
/// changes. Make B wait for A, as if B had been made from it.
fn mend(recipe: &Recipe, pair: &[u32], morph: &mut Morph) {
    let mut level = vec![0u32; morph.groups.len()];
    let (mut used, mut kept) = (Vec::<u64>::new(), Vec::<u64>::new());
    for (n, &i) in pair.iter().enumerate() {
        let r = &recipe.clusters[i as usize];
        let (up, down) = (morph.up[n], morph.down[n]);
        level[down as usize] = r[16];
        for t in &recipe.tris[r[14] as usize..(r[14] + r[15]) as usize] {
            for &v in t[..3].iter().filter(|_| t[3] != NONE) {
                if up != 0 { used.push(u64::from(v) << 16 | u64::from(up)); }
                if down != 0 { kept.push(u64::from(v) << 16 | u64::from(down)); }
            }
        }
    }
    for list in [&mut used, &mut kept] {
        list.sort_unstable();
        list.dedup();
    }
    let mut before = morph.children();
    let mut pairs = 0;
    for users in used.chunk_by(|a, b| a >> 16 == b >> 16).filter(|u| u.len() > 1) {
        for &b in users.iter().filter(|b| kept.binary_search(b).is_err()) {
            let b = b as u16;
            for a in users.iter().map(|&a| a as u16).filter(|&a| level[a as usize] < level[b as usize]) {
                if !before[b as usize].contains(&a) {
                    before[b as usize].push(a);
                    pairs += 1;
                }
            }
        }
    }
    // Where no order helps, the group waits until the hole fits the tolerance.
    for &(_, g, width) in seams::SEAMS.iter().filter(|s| usize::from(s.0) == recipe.page) {
        if let Some(g) = morph.groups.get_mut(usize::from(g)) {
            g.error = g.error.max(width);
        }
    }
    morph.mended = [pairs, morph.settle(&before)];
    morph.before = before;
}

/// Trial: a step that cannot be gradual is taken `factor` times farther away,
/// where it is that much smaller on screen. Errors only grow and stay ordered,
/// so any cut is still complete and at least as accurate as before.
pub(super) fn postpone_snaps(factor: f32, morph: &mut Morph, clusters: &mut [Cluster]) {
    if !(factor > 1. && factor.is_finite()) {
        return;
    }
    for g in morph.groups[1..].iter_mut().filter(|g| g.start >= SNAP) {
        g.error *= factor;
    }
    let before = std::mem::take(&mut morph.before);
    morph.settle(&before);
    morph.before = before;
    morph.publish(clusters);
}

/// How far a group has changed, 0 original to 1 replaced. The distance is
/// measured as in cpu.rs and compute.wgsl.
pub(super) fn amount(g: &Group, cut: &Cut) -> f32 {
    let gain = cut.eye[3];
    if g.start >= SNAP || g.error >= NEVER || gain > NEVER {
        return 0.;
    }
    let d: [f32; 3] = std::array::from_fn(|k| g.sphere[k] - cut.eye[k]);
    let away = ((d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt() - g.sphere[3]).max(cut.origin[3]);
    let x = away / (g.error * gain);
    ((x - g.start) / (1. - g.start)).clamp(0., 1.)
}
/// Storage buffer of the page, one value per slot.
pub(super) fn amounts(groups: &[Group], cut: &Cut, out: &mut Vec<f32>) {
    out.clear();
    out.extend(groups.iter().map(|g| amount(g, cut)));
}
