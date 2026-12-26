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
/// Errors grow at least this much from a group to the next one.
const GROWTH: f32 = 1.25;
/// A group starts to change only this much after everything it was made from
/// has switched. Rounding must not let the later one begin first.
const REST: f32 = 1.005;
/// B1 stores infinite errors as 1e30, B3 and B4 never accept from 1e29 on.
const NEVER: f32 = 1e29;
/// FacadeVertex, or SurveyVertex on page 00. Both begin with the position,
/// normal and material, colour. Only the last word of the longer one differs.
pub(super) fn stride(page: usize) -> usize {
    if page == 0 { 28 } else { 24 }
}
/// Largest value of [`Move::step`].
const FULL: f32 = 32767.;
/// See [`postpone_snaps`]. Room for 25 more steps of [`GROWTH`] to [`LARGEST`].
const FARTHEST: f32 = 3e5;
/// Groups B1 would refuse: checked here before anything is handed over.
const LARGEST: f32 = 1e8;

/// Second vertex stream, `Uint32x3`, same index as the vertex.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash, bytemuck::Pod, bytemuck::Zeroable)]
pub(super) struct Move {
    /// In units of the group's [`Morph::scale`].
    pub step: [i16; 3],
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
    /// Metres per unit of [`Move::step`], one per group. The finest that still
    /// holds its longest step, so the end is met equally well at any size.
    pub scale: Vec<f32>,
    /// Slot that replaces each cluster and slot that made it, 0 for none.
    pub up: Vec<u16>,
    pub down: Vec<u16>,
    /// Pairs of groups that had to be put in order, see [`mend`], and groups
    /// whose record changed for it.
    pub mended: [usize; 2],
    /// Groups that must have switched before each one begins.
    pub before: Vec<Vec<u16>>,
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

/// What the change of shape needs from a `SKYLOD04` file. It only borrows: the
/// words that were verified are the words that are used.
pub(super) struct Recipe<'a> {
    pub clusters: &'a [Record],
    /// Three welded corners and a face per triangle.
    pub tris: &'a [[u32; 4]],
    /// The same when its group has fully changed.
    pub next: &'a [[u32; 4]],
    pub groups: Vec<Group>,
    pub spots: &'a [[f32; 3]],
    pub positions: &'a [[f32; 3]],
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

impl<'a> Recipe<'a> {
    /// `words` must come from loader::pinned, which has compared the file with
    /// the pin of the page. A wrong end position cannot be told from a right
    /// one by looking at it, so nothing here replaces that check.
    /// `pin` is the one that was compared. The tables in seams.rs name groups
    /// by number and hold for the files they were made from, no others.
    pub fn read(words: &'a [u32], id: usize, pin: (usize, u32)) -> Result<Self, String> {
        if seams::PINS.get(id) != Some(&pin) || words.len() * 4 != pin.0 {
            return Err("seams.rs was made for another hierarchy, run B6/r4/tables.sh again".into());
        }
        let (h, mut rest) = words.split_at_checked(11).ok_or("short header")?;
        if bytemuck::cast_slice::<_, u8>(&h[..2]) != b"SKYLOD04" {
            return Err("not a SKYLOD04 file".into());
        }
        let [clusters, tris, positions, samples, _, page, tints, groups, spots] = std::array::from_fn(|k| h[k + 2] as usize);
        if page != id {
            return Err(format!("file is for page {page}, not {id}"));
        }
        let mut part = |count: usize, size: usize| -> Result<&'a [u32], String> {
            let (a, b) = count.checked_mul(size).and_then(|n| rest.split_at_checked(n)).ok_or("file is cut off")?;
            rest = b;
            Ok(a)
        };
        let r = Self {
            clusters: bytemuck::cast_slice(part(clusters, 19)?),
            tris: bytemuck::cast_slice(part(tris, 4)?),
            next: bytemuck::cast_slice(part(tris, 4)?),
            groups: std::iter::once(Group { start: SNAP, ..Default::default() })
                .chain(part(groups, 6)?.chunks_exact(6).map(|g| {
                    let g: [f32; 6] = std::array::from_fn(|k| f32::from_bits(g[k]));
                    Group { sphere: [g[0], g[1], g[2], g[3]], error: g[4], start: g[5] }
                }))
                .collect(),
            spots: bytemuck::cast_slice(part(spots, 3)?),
            positions: bytemuck::cast_slice(part(positions, 3)?),
            faces: samples.saturating_add(tints),
            page: id,
        };
        part(samples, 1)?;
        part(tints, 4)?;
        if !rest.is_empty() {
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
        for c in self.clusters {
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
        // Every id before any use, including those of clusters never drawn.
        let solid = |p: &[[f32; 3]]| p.iter().flatten().all(|x| x.is_finite());
        if !solid(self.positions) || !solid(self.spots) {
            return Err("position is not finite".into());
        }
        for (t, n) in self.tris.iter().zip(self.next) {
            // Fixed triangles never move: their second record is not read.
            let good = t[3] == NONE || (t[3] as usize) < self.faces && (n[3] as usize) < self.faces && t[..3].iter().all(|&v| (v as usize) < self.positions.len()) && n[..3].iter().all(|&v| self.end(v).is_some());
            if !good {
                return Err("corner or face out of range".into());
            }
        }
        Ok(())
    }
}

fn sum(b: &[u8]) -> (usize, u32) {
    let mut c = flate2::Crc::new();
    c.update(b);
    (b.len(), c.sum())
}
/// Length and checksum of vertices and indices, the geometry, no picture.
pub(super) fn seal(data: &Data) -> [(usize, u32); 2] {
    [sum(&data.vertices), sum(bytemuck::cast_slice(&data.indices))]
}
/// Whether the stream of [`Move`]s still belongs to `data`. All indices of the
/// clusters stay below its length, see [`Change::check`], and are the same as
/// then. Vertices may follow behind it, as SKY261_B_MEMORY=share appends some
/// for the original city: no cluster names them and no pipeline that reads the
/// stream draws them.
pub(super) fn sealed(seal: &[(usize, u32); 2], data: &Data) -> bool {
    data.vertices.get(..seal[0].0).is_some_and(|b| sum(b) == seal[0]) && sum(bytemuck::cast_slice(&data.indices)) == seal[1]
}
/// Entries of the two tables for one page and for all: seams, folds. Goes into
/// the log, so that a run shows which tables it was made with.
pub(super) fn tables(page: usize) -> [usize; 4] {
    let here = |p: u8| usize::from(usize::from(p) == page);
    [seams::SEAMS.iter().map(|s| here(s.0)).sum(), seams::FOLDS.iter().map(|f| here(f.0)).sum(), seams::COUNT[0], seams::COUNT[1]]
}

/// The entries themselves, for the tests.
#[cfg(test)]
pub(super) fn folds(page: usize) -> impl Iterator<Item = usize> {
    seams::FOLDS.iter().filter(move |f| usize::from(f.0) == page).map(|f| usize::from(f.1))
}
#[cfg(test)]
pub(super) fn seams(page: usize) -> impl Iterator<Item = (usize, f32)> {
    seams::SEAMS.iter().filter(move |f| usize::from(f.0) == page).map(|f| (usize::from(f.1), f.2))
}

/// Everything [`attach`] wants to change. The page is not touched before
/// [`Change::commit`], so that limits can be checked in between.
pub(super) struct Change {
    pub morph: Morph,
    extra: Vec<u8>,
    indices: Vec<u32>,
    clusters: Vec<Cluster>,
    stride: usize,
    /// Lengths of the page it was made for.
    made_for: [usize; 3],
}
impl Change {
    /// Bytes of vertices once committed.
    pub fn vertices(&self) -> usize {
        self.made_for[0] + self.extra.len()
    }
    /// What B1 will ask of the clusters. Failing there would cost the page its
    /// clusters altogether, failing here only the change of shape.
    pub fn check(&self) -> Result<(), String> {
        let fine = |s: &[f32; 4]| s[3] >= 0. && s.iter().all(|x| x.abs() <= LARGEST);
        let good = |c: &Cluster| fine(&c.bounds) && fine(&c.own) && fine(&c.parent) && (0. ..=LARGEST).contains(&c.error) && c.parent_error > c.error && (c.parent_error <= LARGEST || c.parent_error >= NEVER);
        if !self.clusters.iter().all(good) {
            return Err("a cluster leaves the accepted range".into());
        }
        // One Move for every vertex there is now, and no index beyond them.
        let moves = self.morph.moves.len();
        if moves * self.stride != self.vertices() || self.indices.iter().any(|&i| i as usize >= moves) {
            return Err("vertices and moves differ in number".into());
        }
        Ok(())
    }
    pub fn commit(self, data: &mut Data) -> Result<Morph, String> {
        if self.made_for != [data.vertices.len(), data.indices.len(), data.clusters.len()] {
            return Err("made for another page".into());
        }
        data.vertices.extend_from_slice(&self.extra);
        (data.indices, data.clusters) = (self.indices, self.clusters);
        Ok(self.morph)
    }
}

/// [`Move::tint`] from one look to another, 0 where it changes at the switch.
fn tint(a: &[u8; 12], b: &[u8; 12]) -> u32 {
    let colour = |l: &[u8; 12]| -> [f32; 3] {
        let u: f32 = bytemuck::pod_read_unaligned(&l[4..8]);
        let vw: [i16; 2] = bytemuck::pod_read_unaligned(&l[8..]);
        [u, f32::from(vw[0]) / 1024., f32::from(vw[1]) / 1024.]
    };
    // Channels below zero mean something else to the shader: not mixed.
    if a[4..] == b[4..] || colour(a).into_iter().chain(colour(b)).any(|c| c < 0. || !c.is_finite()) {
        return 0;
    }
    let q = colour(b).map(|c| (c.sqrt() * 512.).round() as u32);
    // Brighter than 3.99 does not fit.
    if q.iter().any(|&c| c > 1023) { 0 } else { q[0] | q[1] << 10 | q[2] << 20 | 1 << 30 }
}

/// Split the vertices of `data` where neighbours change differently and return
/// how each one moves. Existing vertices keep their number and their bytes,
/// extra ones are appended. Without `fade` nothing moves and no vertex is added,
/// only the order of switches is mended. `snap`: see [`postpone_snaps`].
pub(super) fn attach(recipe: &Recipe, data: &Data, fade: bool, snap: f32) -> Result<Change, String> {
    let stride = stride(recipe.page);
    if data.vertices.len() % stride != 0 {
        return Err("not a page of this format".into());
    }
    let count = data.vertices.len() / stride;
    let vertex = |i: u32| -> Option<&[u8]> { data.vertices.get(i as usize * stride..(i as usize + 1) * stride) };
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
                let v: [u8; 12] = vertex(v).ok_or("vertex out of range")?[12..24].try_into().unwrap();
                match look.get_mut(t[3] as usize).ok_or("bad face number")? {
                    Some(l) if *l != v => return Err("a face with two looks".into()),
                    l => *l = Some(v),
                }
            }
        }
        pair.push(i);
    }

    let goal = |from: u32, to: u32| -> u32 {
        let find = |f: u32| look.get(f as usize).copied().flatten();
        find(from).zip(find(to)).map_or(0, |(a, b)| tint(&a, &b))
    };

    // Groups that must not be seen half way, by the builder or by our own look.
    let mut groups = recipe.groups.clone();
    for &(_, g) in seams::FOLDS.iter().filter(|f| usize::from(f.0) == recipe.page) {
        groups.get_mut(usize::from(g)).ok_or("table is for another hierarchy")?.start = SNAP;
    }
    let slot = |g: u32| if g == NONE { 0 } else { g as u16 + 1 };
    let ends = |f: usize, k: usize| -> [[f32; 3]; 2] {
        [recipe.positions[recipe.tris[f][k] as usize], recipe.end(recipe.next[f][k]).unwrap()] // checked by verify
    };
    let still = |r: &Record, f: usize| !fade || groups[usize::from(slot(r[17]))].start >= SNAP || recipe.tris[f][3] == NONE;
    let mut scale = vec![0f32; groups.len()];
    for &i in &pair {
        let r = &recipe.clusters[i as usize];
        for f in (r[14] as usize..(r[14] + r[15]) as usize).filter(|&f| !still(r, f)) {
            for [from, to] in (0..3).map(|k| ends(f, k)) {
                let s = &mut scale[usize::from(slot(r[17]))];
                *s = (0..3).fold(*s, |s, a| s.max((to[a] - from[a]).abs() / FULL));
            }
        }
    }

    let mut moves: Vec<Option<Move>> = vec![None; count];
    let mut extra: Map<(u32, Move), u32> = Map::default();
    let mut indices = data.indices.clone();
    let mut bounds: Vec<f32> = data.clusters.iter().map(|c| c.bounds[3]).collect();
    let mut copies: Vec<u32> = vec![];
    let (mut ups, mut downs) = (Vec::with_capacity(pair.len()), Vec::with_capacity(pair.len()));
    for ((c, &i), radius) in data.clusters.iter().zip(&pair).zip(&mut bounds) {
        let r = &recipe.clusters[i as usize];
        let (group, first) = (slot(r[17]), r[14] as usize);
        ups.push(group);
        downs.push(slot(r[18]));
        for n in 0..c.count as usize {
            let still = still(r, first + n);
            let tint = if still { 0 } else { goal(recipe.tris[first + n][3], recipe.next[first + n][3]) };
            for k in 0..3 {
                let at = (c.first as usize + n) * 3 + k;
                let v = indices[at];
                let mut m = Move::default();
                if !still {
                    let ([from, to], unit) = (ends(first + n, k), scale[usize::from(group)]);
                    let step = std::array::from_fn(|a| if unit > 0. { ((to[a] - from[a]) / unit).round().clamp(-FULL, FULL) as i16 } else { 0 });
                    m = Move { step, group, tint };
                    // Where the shader ends, not where the builder meant it to.
                    let far = (0..3).map(|a| f64::from(from[a] + f32::from(m.step[a]) * unit) - f64::from(c.bounds[a])).map(|d| d * d).sum::<f64>().sqrt();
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
    let mut added = Vec::with_capacity(copies.len() * stride);
    for v in copies {
        added.extend_from_slice(vertex(v).ok_or("vertex out of range")?);
    }
    let mut clusters = data.clusters.clone();
    for (c, r) in clusters.iter_mut().zip(bounds) {
        c.bounds[3] = r;
    }
    let moves = moves.into_iter().map(Option::unwrap_or_default).collect();
    let mut morph = Morph { moves, groups, scale, up: ups, down: downs, mended: [0; 2], before: vec![] };
    mend(recipe, &pair, &mut morph)?;
    morph.publish(&mut clusters);
    postpone_snaps(snap, &mut morph, &mut clusters)?;
    Ok(Change { morph, stride, extra: added, indices, clusters, made_for: [data.vertices.len(), data.indices.len(), data.clusters.len()] })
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
    /// One pass is enough because groups are numbered children first, which is
    /// checked here for every single dependency.
    fn settle(&mut self, before: &[Vec<u16>]) -> Result<usize, String> {
        let mut changed = 0;
        for g in 1..self.groups.len() {
            let old = self.groups[g];
            let mut q = old;
            let mut worst = 0f32;
            for &b in &before[g] {
                if usize::from(b) >= g {
                    return Err("groups are not numbered children first".into());
                }
                let b = self.groups[usize::from(b)];
                worst = worst.max(b.error);
                q.sphere = around(q.sphere, b.sphere);
            }
            q.error = q.error.max(worst * GROWTH);
            // Never earlier than the builder wanted.
            q.start = q.start.max(worst / q.error * REST).max(EARLY).min(SNAP);
            self.groups[g] = q;
            changed += usize::from(q.sphere != old.sphere || q.error != old.error);
        }
        Ok(changed)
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
/// `a` if it holds `b` without any allowance, otherwise the smallest sphere
/// around both. In the cockpit the near plane is at 0.025 m and leaves 5 mm.
fn around(a: [f32; 4], b: [f32; 4]) -> [f32; 4] {
    let [p, q] = [a, b].map(|s| s.map(f64::from));
    let apart = |s: &[f64; 4], o: &[f64; 4]| (0..3).map(|k| (s[k] - o[k]).powi(2)).sum::<f64>().sqrt();
    let d = apart(&p, &q);
    if d + q[3] <= p[3] {
        return a;
    }
    if d + p[3] <= q[3] {
        return b;
    }
    let r = (d + p[3] + q[3]) * 0.5;
    let c: [f32; 3] = std::array::from_fn(|k| (p[k] + (q[k] - p[k]) * ((r - p[3]) / d)) as f32);
    // The centre has been rounded: measure from where it is, then round up.
    let s = [c[0].into(), c[1].into(), c[2].into(), 0.];
    let r = (apart(&s, &p) + p[3]).max(apart(&s, &q) + q[3]) * (1. + 1e-12);
    let mut near = r as f32;
    while f64::from(near) < r {
        near = near.next_up();
    }
    [c[0], c[1], c[2], near]
}

/// The builder locks a corner only while two groups of the same level use it.
/// Suppose group A drops a sliver and with it a corner on its border. One
/// level up only the neighbour B still uses that corner and may move it. If B
/// was not made from A nothing orders their switches, and a view may show the
/// old A beside the moving or replaced B: a hole, with or without gradual
/// changes. Make B wait for A, as if B had been made from it.
fn mend(recipe: &Recipe, pair: &[u32], morph: &mut Morph) -> Result<(), String> {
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
        let g = morph.groups.get_mut(usize::from(g)).ok_or("table is for another hierarchy")?;
        g.error = g.error.max(width);
    }
    morph.mended = [pairs, morph.settle(&before)?];
    morph.before = before;
    Ok(())
}

/// Trial: a step that cannot be gradual is taken `factor` times farther away,
/// where it is that much smaller on screen. Errors only grow and stay ordered,
/// so any cut is still complete and at least as accurate as before.
fn postpone_snaps(factor: f32, morph: &mut Morph, clusters: &mut [Cluster]) -> Result<(), String> {
    if !(factor > 1. && factor.is_finite()) {
        return Ok(());
    }
    for g in morph.groups[1..].iter_mut().filter(|g| g.start >= SNAP) {
        // Farther than anybody flies it makes no difference, and B1 has a limit.
        if g.error * factor < FARTHEST {
            g.error *= factor;
        }
    }
    let before = std::mem::take(&mut morph.before);
    morph.settle(&before)?;
    morph.before = before;
    morph.publish(clusters);
    Ok(())
}
/// Whether clusters are chosen by plain distance, the only rule [`amount`]
/// knows. B5 puts its horizon term into `extra.y`, edge_accepts.wgsl of B4 a
/// direction into `extra.yzw`. Either moves the switches away from here.
pub(super) fn plain(cut: &Cut) -> bool {
    cut.extra[1..] == [0.; 3]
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
/// Storage buffer of the page: the amount of each slot, and the same in metres
/// per unit of [`Move::step`].
pub(super) fn amounts(groups: &[Group], scale: &[f32], cut: &Cut, out: &mut Vec<[f32; 2]>) {
    out.clear();
    out.extend(groups.iter().zip(scale).map(|(g, s)| {
        let t = amount(g, cut);
        [t, t * s]
    }));
}
