//! Offline only. Frozen Dev294 gpu/house261.rs specialized to Kind::Clipped.
//! No Anchored ownership, alternate gates or runtime policy switches.
use super::*;
use std::collections::HashMap;

mod pair305;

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
        Some(Self { bins, bounds })
    }
    fn contains(&self, p: Vec3) -> bool {
        self.bins.contains_key(&cell(p))
    }
    fn owner(&self, p: [Vec3; 3]) -> Option<usize> {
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
fn append(pieces: &mut Vec<Piece>, base: usize, id: usize, ix: Range<u32>) {
    if pieces.len() > base {
        let last = pieces.last_mut().unwrap();
        if last.id == id && last.ix.end == ix.start {
            last.ix.end = ix.end;
            return;
        }
    }
    pieces.push(Piece {
        id,
        ix,
        paired: 0..0,
    });
}
fn include(slot: &mut Option<Bounds>, q: Bounds) {
    if let Some(b) = slot {
        b.include(q)
    } else {
        *slot = Some(q)
    }
}

impl Schedule {
    fn build(m: &Mesh, limit: u64) -> Option<Self> {
        if !valid_page(m) {
            return None;
        }
        let marked = Footprints::make(&buildings(m, Mode::Marked)?)?;
        let ready = qualified(m, &marked)?;
        let town = Footprints::make(&buildings(m, Mode::Town)?)?;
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
        let gates = batches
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
        // Dev294 rejects the whole Clipped schedule when a shared gate is
        // unsafe. Only Anchored may replace that gate with individual gates.
        for (ti, r) in offsets.windows(2).enumerate() {
            for p in &mut pieces[r[0]..r[1]] {
                let t = &m.scenery[ti];
                p.id = dominant[p.id].0;
                let g = &gates[p.id];
                if SHORT + t.radius + t.center.distance(g.c) + 0.1 >= g.r2.sqrt() {
                    return None;
                }
            }
        }
        if limit > 0 {
            match paired_liners(m, &town, &gates, &mut pieces, &mut offsets, limit) {
                Some(n) if cfg!(test) => {
                    eprintln!("[WINDOW] edge liners rim, additional triangles={n}")
                }
                None if cfg!(test) => {
                    eprintln!("[WINDOW] rejected edge supplement, keeping original schedule")
                }
                _ => {}
            }
        }
        Some(Self {
            pieces,
            offsets,
            gates,
        })
    }
    fn pack(&mut self, stream: &[u32], limit: u64) -> Option<Vec<u32>> {
        let count = self
            .pieces
            .iter()
            .filter(|p| self.gates[p.id & !PAIRED].r2 > 0.)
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
                if self.gates[p.id & !PAIRED].r2 <= 0. {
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
}

impl ClipList {
    fn build(m: &Mesh, packed: &[u32]) -> Option<Self> {
        // Schedule::build already checked lengths, alignment and disjoint
        // ranges. A missing/animated corner leaves the entire chunk intact.
        let mut ordinary = Vec::new();
        let mut extra = Vec::new();
        let eligible = || {
            m.scenery
                .iter()
                .filter(|t| t.reach == SHORT && bounded(t, m))
        };
        ordinary
            .try_reserve_exact(eligible().map(|t| t.far.len().div_ceil(CLIP_INDICES)).sum())
            .ok()?;
        extra
            .try_reserve_exact(packed.len().div_ceil(CLIP_INDICES))
            .ok()?;
        let collect = |dst: &mut Vec<ClipBlock>, ix: &[u32], start: u32| {
            'block: for (i, chunk) in ix.chunks(CLIP_INDICES).enumerate() {
                let mut lo = Vec3::splat(f32::INFINITY);
                let mut hi = Vec3::splat(f32::NEG_INFINITY);
                for &id in chunk {
                    let Some(v) = m.vertices.get(id as usize) else {
                        continue 'block;
                    };
                    let p = Vec3::from(v.p);
                    if v.part != 3.5 || !finite(p) {
                        continue 'block;
                    }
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
            collect(
                &mut ordinary,
                &m.indices[t.far.start as usize..t.far.end as usize],
                t.far.start,
            );
        }
        collect(&mut extra, packed, 0);
        Some(Self { ordinary, extra })
    }
}

// Whole authored quads only. Match one complete perimeter edge against a
// real window in the same source tile and use that window's original gate.
fn paired_liners(
    m: &Mesh,
    town: &Footprints,
    gates: &[Gate],
    pieces: &mut Vec<Piece>,
    offsets: &mut Vec<usize>,
    limit: u64,
) -> Option<usize> {
    // Maximum added source triangles for a page. A rejection drops the
    // supplement as one unit, never preferentially shortening later tiles.
    const MAX_EXTRA: usize = 98_304;
    const MIN_BODY: f32 = 6.0;
    const MIN_METAL: f32 = 4.0;

    // Both authored triangles must share their source diagonal by index.
    // No recomposition, winding change or test against the flight direction.
    fn face(m: &Mesh, j: usize, window: bool) -> Option<(f32, [Vec3; 4])> {
        let ix = m.indices.get(j..j + 6)?;
        if ix[0] != ix[3] || ix[2] != ix[4] || ix[1] == ix[5] {
            return None;
        }
        let (k, p) = material(m, j)?;
        if window {
            if !matches!(k, 32. | 32.25 | 37. | 37.25) {
                return None;
            }
        } else if !matches!(k, 0. | 33. | 34.) {
            return None;
        }
        let (other, q) = material(m, j + 3)?;
        if other != k {
            return None;
        }
        let a = (p[1] - p[0]).cross(p[2] - p[0]);
        let b = (q[1] - q[0]).cross(q[2] - q[0]);
        let (u, v) = (a.length(), b.length());
        let tilt = if window { 0.35 } else { 0.25 };
        if !(a.y.abs() < tilt * u && b.y.abs() < tilt * v) {
            return None;
        }
        if !window {
            let min_area = if k == 0. {
                MIN_BODY
            } else if k == 33. {
                MIN_METAL
            } else {
                1.2
            };
            if !((u + v) * 0.5 >= min_area && a.dot(b) >= 0.995 * u * v) {
                return None;
            }
        }
        Some((k, [p[0], p[1], p[2], q[2]]))
    }
    fn building(town: &Footprints, v: [Vec3; 4]) -> Option<usize> {
        let who = town.owner([v[0], v[1], v[2]])?;
        if town.owner([v[0], v[2], v[3]]) != Some(who) {
            return None;
        }
        let shell = town.bounds[who];
        (shell.size().y - 2. * PAD.y <= 36.).then_some(who)
    }
    fn touches(q: [Vec3; 4], window: [Vec3; 4], max2: f32) -> bool {
        for i in 0..4 {
            for j in 0..4 {
                if q[i].distance_squared(window[j]) > max2 {
                    continue;
                }
                let next = q[(i + 1) % 4];
                if next.distance_squared(window[(j + 1) % 4]) <= max2
                    || next.distance_squared(window[(j + 3) % 4]) <= max2
                {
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
        if old.is_empty() {
            continue;
        }
        let tile = &m.scenery[ti];
        windows.clear();
        for item in old {
            for j in (item.ix.start..item.ix.end.saturating_sub(3)).step_by(3) {
                let Some((_, q)) = face(m, j as usize, true) else {
                    continue;
                };
                let Some(owner) = building(town, q) else {
                    continue;
                };
                let previous = links[owner].filter(|s| s.0 == ti);
                if previous.is_some_and(|s| s.1 != item.id) {
                    return None;
                }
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
                    if j < consumed {
                        continue;
                    }
                    let Some((k, q)) = face(m, j as usize, false) else {
                        continue;
                    };
                    let Some(owner) = building(town, q) else {
                        continue;
                    };
                    let Some((stamp, id, start)) = links[owner] else {
                        continue;
                    };
                    if stamp != ti {
                        continue;
                    }
                    // The original ownership search allows a 2.4 m pad.
                    // A supplemental face must hug the unpadded shell.
                    let b = town.bounds[owner];
                    let inset = PAD - Vec3::splat(0.26);
                    let tight = Bounds {
                        lo: b.lo + inset,
                        hi: b.hi - inset,
                    };
                    if !q.iter().all(|&v| tight.contains(v)) {
                        continue;
                    }
                    let g = gates[id];
                    let r = g.r2.sqrt();
                    let budget = 5000.0 - r - 0.25;
                    if !(budget > 0.0
                        && SHORT + tile.radius + tile.center.distance(g.c) + 0.1 < r
                        && q.iter().all(|v| v.distance_squared(g.c) <= budget * budget))
                    {
                        continue;
                    }
                    let gap = if k == 34. { 0.03 } else { 0.24 };
                    let mut link = Some(start);
                    while let Some(i) = link {
                        let (window, tail) = windows[i];
                        if touches(q, window, gap * gap) {
                            if added + 2 > MAX_EXTRA {
                                return None;
                            }
                            merged.try_reserve(1).ok()?;
                            append(&mut merged, base, id, j..j + 6);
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
    if count > u32::MAX as u64 || count * 4 > limit {
        return None;
    }
    if added > 0 {
        *pieces = merged;
        *offsets = next;
    }
    Some(added)
}

pub(super) fn prepare(m: &Mesh) -> Result<(Schedule, Vec<u32>, ClipList), String> {
    // The packer has no device. Use the stream's 32-bit limit here, and
    // check the actual Metal device limit before allocating at load time.
    const LIMIT: u64 = u32::MAX as u64 * 4;
    let mut schedule = Schedule::build(m, LIMIT).ok_or("rim294 invalid page 00 source")?;
    // Failure to certify leaves the legacy schedule unchanged.
    let _ = pair305::tag(m, &mut schedule);
    let packed = if let Some(indices) = schedule.pack(&m.indices, LIMIT) {
        indices
    } else {
        // As in pack_for_publish, retry the original schedule without liners.
        drop(schedule);
        schedule = Schedule::build(m, 0).ok_or("rim294 invalid original schedule")?;
        schedule
            .pack(&m.indices, LIMIT)
            .ok_or("rim294 cannot pack original schedule")?
    };
    let clip = ClipList::build(m, &packed).ok_or("rim294 cannot prepare clip blocks")?;
    Ok((schedule, packed, clip))
}
