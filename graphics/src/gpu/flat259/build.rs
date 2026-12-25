//! Offline: finds the flat parts and makes the patches. Only in test builds,
//! run by `make_pages`. Whatever it makes has to pass `plane::certify`.
//!
//! Level 1 grows from single triangles, every further level from the patches of
//! the one before. So a higher patch always covers whole lower ones. A piece
//! that cannot be improved is handed upwards as it is.
//!
//! With the outline locked, V corners on it, H holes and K corners kept inside,
//! a patch has V - 2 + 2H + 2K triangles. What can be saved is exactly two
//! triangles for each corner inside that nobody else uses, never more.
use super::plane::{allowed, at, certify, frame, key, place, Key, Patch, Place, LEVELS, LIMITS};
use crate::world::{Tile, Vertex};
use glam::DVec3;
use std::collections::{HashMap, HashSet, VecDeque};

const NONE: u32 = u32::MAX;
/// Nothing else may lie this close to a patch, on top of its error. Otherwise
/// a sticker or a pane could sink into the wall.
const CLEAR: f64 = 0.02;
/// Square metres of such a neighbour that do not count: shared edges.
const TOUCH: f64 = 1e-4;
/// Corners of an outline. Larger regions are cut in two.
const OUTLINE: usize = 1500;
/// Shipping triangles and metres of one cell.
const CELL: usize = 1024;
const SPAN: f64 = 160.;
const GRID: f64 = 4.;

type Flat2 = (i64, i64);
/// Twice the area, exact.
fn turn(a: Flat2, b: Flat2, c: Flat2) -> i128 {
    let d = |p: i64, q: i64| i128::from(p) - i128::from(q);
    d(b.0, a.0) * d(c.1, a.1) - d(b.1, a.1) * d(c.0, a.0)
}

struct World<'a> {
    vertices: &'a [Vertex],
    indices: &'a [u32],
    /// Corners by place.
    tri: Vec<[u32; 3]>,
    at: Vec<DVec3>,
    normal: Vec<DVec3>,
    /// Across each edge, where exactly two triangles meet that may be joined.
    link: Vec<[u32; 3]>,
    /// Triangles of the page around a place, and places used by other pages.
    around: Vec<u32>,
    locked: Vec<bool>,
    good: Vec<bool>,
    grid: HashMap<[i32; 3], Vec<u32>>,
}
/// A slope to measure from.
#[derive(Clone, Copy)]
struct Plane {
    normal: DVec3,
    axis: usize,
    slope: [f32; 2],
    side: f64,
    middle: f64,
}
/// Part of a region, with its patches for all levels so far.
#[derive(Default)]
struct Unit {
    tris: Vec<u32>,
    stack: Vec<Vec<Patch>>,
}
impl Unit {
    /// Triangles that it has at its highest level.
    fn count(&self) -> usize {
        self.stack.last().map_or(self.tris.len(), |s| s.iter().map(|p| p.corners.len() / 3).sum())
    }
}

fn cells(lo: DVec3, hi: DVec3) -> Option<[std::ops::RangeInclusive<i32>; 3]> {
    let r: [_; 3] = std::array::from_fn(|k| (lo[k] / GRID).floor() as i32..=(hi[k] / GRID).floor() as i32);
    let n: i64 = r.iter().map(|r| i64::from(r.end() - r.start()) + 1).product();
    (n <= 4096).then_some(r)
}
const EVERYWHERE: [i32; 3] = [i32::MIN; 3];

impl<'a> World<'a> {
    fn new(vertices: &'a [Vertex], indices: &'a [u32], tiles: &[Tile], elsewhere: &HashSet<Place>) -> Self {
        let mut ids = HashMap::<Place, u32>::new();
        let mut keys = HashMap::<Key, u32>::new();
        let (mut at_, mut locked) = (vec![], vec![]);
        let mut spot = Vec::with_capacity(vertices.len());
        let mut look = Vec::with_capacity(vertices.len());
        for v in vertices {
            let p = place(v);
            spot.push(*ids.entry(p).or_insert_with(|| {
                at_.push(at(v));
                locked.push(elsewhere.contains(&p));
                at_.len() as u32 - 1
            }));
            let next = keys.len() as u32;
            let k = key(v);
            look.push(if allowed(&k) { *keys.entry(k).or_insert(next) } else { NONE });
        }
        let count = indices.len() / 3;
        let mut home = vec![NONE; count];
        for (k, t) in tiles.iter().enumerate() {
            home[t.far.start as usize / 3..t.far.end as usize / 3].fill(k as u32);
        }
        let mut w = Self {
            vertices,
            indices,
            tri: Vec::with_capacity(count),
            around: vec![0; at_.len()],
            at: at_,
            normal: Vec::with_capacity(count),
            link: vec![[NONE; 3]; count],
            locked,
            good: Vec::with_capacity(count),
            grid: HashMap::new(),
        };
        // Lower place, higher place, triangle, side, whether it runs upwards.
        let mut edges: Vec<(u32, u32, u32, u8, bool)> = Vec::with_capacity(count * 3);
        for t in 0..count {
            let v = [indices[t * 3], indices[t * 3 + 1], indices[t * 3 + 2]];
            let c = v.map(|i| spot[i as usize]);
            let q = c.map(|c| w.at[c as usize]);
            let n = (q[1] - q[0]).cross(q[2] - q[0]).normalize_or_zero();
            let same = v.iter().all(|&i| look[i as usize] == look[v[0] as usize]);
            w.good.push(same && look[v[0] as usize] != NONE && home[t] != NONE && n != DVec3::ZERO);
            for k in 0..3 {
                w.around[c[k] as usize] += 1;
                let (a, b) = (c[k], c[(k + 1) % 3]);
                edges.push((a.min(b), a.max(b), t as u32, k as u8, a < b));
            }
            let (lo, hi) = (q[0].min(q[1]).min(q[2]), q[0].max(q[1]).max(q[2]));
            match cells(lo, hi) {
                Some([x, y, z]) => {
                    for i in x {
                        for j in y.clone() {
                            for k in z.clone() {
                                w.grid.entry([i, j, k]).or_default().push(t as u32);
                            }
                        }
                    }
                }
                None => w.grid.entry(EVERYWHERE).or_default().push(t as u32),
            }
            w.tri.push(c);
            w.normal.push(n);
        }
        edges.sort_unstable();
        for e in edges.chunk_by(|a, b| (a.0, a.1) == (b.0, b.1)) {
            let &[a, b] = e else { continue };
            let (s, t) = (a.2 as usize, b.2 as usize);
            let look_of = |t: usize| look[indices[t * 3] as usize];
            if s != t && a.4 != b.4 && w.good[s] && w.good[t] && home[s] == home[t] && look_of(s) == look_of(t) {
                w.link[s][a.3 as usize] = b.2;
                w.link[t][b.3 as usize] = a.2;
            }
        }
        w
    }
    fn corners(&self, t: u32) -> [DVec3; 3] {
        self.tri[t as usize].map(|c| self.at[c as usize])
    }
    fn area(&self, t: u32) -> f64 {
        let q = self.corners(t);
        (q[1] - q[0]).cross(q[2] - q[0]).length() * 0.5
    }
    /// Through the largest triangle.
    fn plane(&self, tris: &[u32]) -> Plane {
        let &t = tris.iter().max_by(|&&a, &&b| self.area(a).total_cmp(&self.area(b))).unwrap();
        let n = self.normal[t as usize];
        let axis = (0..3).max_by(|&a, &b| n[a].abs().total_cmp(&n[b].abs())).unwrap();
        let slope = [1, 2].map(|k| (-n[(axis + k) % 3] / n[axis]) as f32);
        let middle = frame(self.corners(t)[0], axis, slope).z;
        Plane { normal: n, axis, slope, side: n[axis].signum(), middle }
    }
    fn fits(&self, tris: &[u32], p: &Plane, limit: (f64, f64)) -> bool {
        let least = (limit.1 * 0.45).to_radians().cos();
        tris.iter().all(|&t| {
            self.normal[t as usize].dot(p.normal) >= least
                && self.corners(t).iter().all(|&q| {
                    (frame(q, p.axis, p.slope).z - p.middle).abs() <= limit.0 * 0.45
                })
        })
    }
    /// Kept coordinates in steps of 2^-24 m. The triangles keep their sense.
    fn drop(&self, c: u32, p: &Plane) -> Flat2 {
        let f = frame(self.at[c as usize], p.axis, p.slope);
        let step = |x: f64| (x * 16_777_216.).round() as i64;
        (step(f.x), step(f.y * p.side))
    }

    /// Fewer than `most` triangles for this region, or None.
    fn simplify(&self, tris: &[u32], p: &Plane, level: usize, most: usize) -> Option<Patch> {
        if tris.len() < 4 {
            return None;
        }
        let inside: HashSet<u32> = tris.iter().copied().collect();
        // Places, and the shipping vertex that stands for each.
        let mut vertex = HashMap::<u32, u32>::new();
        let mut used = HashMap::<u32, u32>::new();
        let mut ways = HashSet::<(u32, u32)>::new();
        for &t in tris {
            let c = self.tri[t as usize];
            for k in 0..3 {
                vertex.entry(c[k]).or_insert(self.indices[t as usize * 3 + k]);
                *used.entry(c[k]).or_default() += 1;
                if !ways.insert((c[k], c[(k + 1) % 3])) {
                    return None;
                }
            }
        }
        let mut next = HashMap::<u32, u32>::new();
        for &t in tris {
            let c = self.tri[t as usize];
            for k in 0..3 {
                let (a, b) = (c[k], c[(k + 1) % 3]);
                let other = self.link[t as usize][k];
                if other != NONE && inside.contains(&other) {
                    continue;
                }
                // A slit, or a corner where the outline touches itself.
                if ways.contains(&(b, a)) || next.insert(a, b).is_some() {
                    return None;
                }
            }
        }
        if next.len() < 3 || next.len() > OUTLINE {
            return None;
        }
        let mut kept: Vec<u32> = used
            .iter()
            .filter(|(c, &n)| {
                !next.contains_key(*c) && (self.locked[**c as usize] || self.around[**c as usize] != n)
            })
            .map(|(&c, _)| c)
            .collect();
        kept.sort_unstable();
        if used.len() - next.len() == kept.len() {
            return None; // Nothing inside to take away.
        }
        let flat: HashMap<u32, Flat2> = used.keys().map(|&c| (c, self.drop(c, p))).collect();
        let mut starts: Vec<u32> = next.keys().copied().collect();
        starts.sort_unstable();
        let mut done = HashSet::new();
        let (mut outer, mut holes) = (vec![], vec![]);
        for s in starts {
            if done.contains(&s) {
                continue;
            }
            let mut ring = vec![];
            let mut c = s;
            while done.insert(c) {
                ring.push(c);
                c = *next.get(&c)?;
            }
            if c != s {
                return None;
            }
            let area: i128 = (1..ring.len().saturating_sub(1))
                .map(|k| turn(flat[&ring[0]], flat[&ring[k]], flat[&ring[k + 1]]))
                .sum();
            if area < 0 {
                holes.push(ring);
            } else if area > 0 && outer.is_empty() {
                outer = ring;
            } else {
                return None;
            }
        }
        if outer.is_empty() {
            return None;
        }
        let new = triangulate(outer, holes, &kept, &flat)?;
        if new.len() >= most {
            return None;
        }
        let patch = Patch {
            level: level as u32,
            axis: p.axis as u32,
            slope: p.slope,
            source: {
                let mut s = tris.to_vec();
                s.sort_unstable();
                s
            },
            corners: new.iter().flatten().map(|c| vertex[c]).collect(),
            ..Patch::default()
        };
        let error = certify(self.vertices, self.indices, &patch).ok()?;
        self.clear(tris, &inside, p, CLEAR + f64::from(error)).then_some(patch)
    }
    /// Nothing else lies in the space the surface may move through.
    fn clear(&self, tris: &[u32], inside: &HashSet<u32>, p: &Plane, gap: f64) -> bool {
        // All heights of the region lie between these.
        let (mut low, mut high) = (f64::INFINITY, f64::NEG_INFINITY);
        for q in tris.iter().flat_map(|&t| self.corners(t)) {
            let h = frame(q, p.axis, p.slope).z;
            (low, high) = (low.min(h), high.max(h));
        }
        let flat = |t: u32| self.corners(t).map(|q| frame(q, p.axis, p.slope));
        let near = |t: u32, own: &[DVec3; 3], lo: DVec3, hi: DVec3| {
            let q = self.corners(t);
            if inside.contains(&t)
                || q[0].min(q[1]).min(q[2]).cmpgt(hi).any()
                || q[0].max(q[1]).max(q[2]).cmplt(lo).any()
            {
                return false;
            }
            // The part of it that is close, seen along the dropped axis.
            let mut piece = flat(t).to_vec();
            cut(&mut piece, |q| q.z - (low - gap));
            cut(&mut piece, |q| high + gap - q.z);
            for k in 0..3 {
                let (a, b) = (own[k], own[(k + 1) % 3]);
                cut(&mut piece, |q| ((b.x - a.x) * (q.y - a.y) - (b.y - a.y) * (q.x - a.x)) * p.side);
            }
            let area: f64 = (1..piece.len().saturating_sub(1))
                .map(|k| (piece[k] - piece[0]).cross(piece[k + 1] - piece[0]).z * 0.5)
                .sum();
            area.abs() > TOUCH
        };
        // The gap is measured along the axis, at most 45 degrees off the normal.
        tris.iter().all(|&t| {
            let (own, q) = (flat(t), self.corners(t));
            let lo = q[0].min(q[1]).min(q[2]) - 2. * gap - (high - low);
            let hi = q[0].max(q[1]).max(q[2]) + 2. * gap + (high - low);
            let hit = |list: Option<&Vec<u32>>| list.is_some_and(|l| l.iter().any(|&o| near(o, &own, lo, hi)));
            if hit(self.grid.get(&EVERYWHERE)) {
                return false;
            }
            match cells(lo, hi) {
                Some([x, y, z]) => !x.into_iter().any(|i| {
                    y.clone().any(|j| z.clone().any(|k| hit(self.grid.get(&[i, j, k]))))
                }),
                None => !(0..self.tri.len() as u32).any(|o| near(o, &own, lo, hi)),
            }
        })
    }
    /// Connected parts of a set of triangles.
    fn parts(&self, tris: &[u32]) -> Vec<Vec<u32>> {
        let mut left: HashSet<u32> = tris.iter().copied().collect();
        let mut out = vec![];
        for &t in tris {
            if !left.remove(&t) {
                continue;
            }
            let mut part = vec![t];
            let mut k = 0;
            while k < part.len() {
                for n in self.link[part[k] as usize] {
                    if n != NONE && left.remove(&n) {
                        part.push(n);
                    }
                }
                k += 1;
            }
            out.push(part);
        }
        out
    }
    /// Level 1. A region that fails as a whole may still do in halves.
    fn halves(&self, tris: Vec<u32>, p: &Plane, depth: usize, out: &mut Vec<Unit>) {
        if let Some(patch) = self.simplify(&tris, p, 0, tris.len()) {
            out.push(Unit { tris, stack: vec![vec![patch]] });
            return;
        }
        if depth == 0 || tris.len() < 8 {
            return;
        }
        let middle = |t: u32| frame(self.corners(t).iter().sum::<DVec3>() / 3., p.axis, p.slope);
        let (mut lo, mut hi) = (DVec3::MAX, DVec3::MIN);
        for &t in &tris {
            (lo, hi) = (lo.min(middle(t)), hi.max(middle(t)));
        }
        let along = usize::from(hi.y - lo.y > hi.x - lo.x);
        let at = (lo[along] + hi[along]) * 0.5;
        let (a, b): (Vec<u32>, Vec<u32>) = tris.iter().partition(|&&t| middle(t)[along] < at);
        if a.is_empty() || b.is_empty() {
            return;
        }
        for part in self.parts(&a).into_iter().chain(self.parts(&b)) {
            self.halves(part, p, depth - 1, out);
        }
    }
    /// Joins units that fit one slope. Every unit ends up in one group.
    fn grow(&self, units: &[Unit], limit: (f64, f64)) -> Vec<(Plane, Vec<usize>)> {
        let mut of = HashMap::<u32, usize>::new();
        for (k, u) in units.iter().enumerate() {
            of.extend(u.tris.iter().map(|&t| (t, k)));
        }
        let size: Vec<f64> = units.iter().map(|u| u.tris.iter().map(|&t| self.area(t)).sum()).collect();
        let mut order: Vec<usize> = (0..units.len()).collect();
        order.sort_by(|&a, &b| size[b].total_cmp(&size[a]).then(a.cmp(&b)));
        let mut taken = vec![false; units.len()];
        let mut out = vec![];
        for s in order {
            if std::mem::replace(&mut taken[s], true) {
                continue;
            }
            let plane = self.plane(&units[s].tris);
            let mut group = vec![s];
            let mut asked = HashSet::from([s]);
            let mut queue = VecDeque::from([s]);
            while let Some(u) = queue.pop_front() {
                for n in units[u].tris.iter().flat_map(|&t| self.link[t as usize]).filter(|&n| n != NONE) {
                    let Some(&k) = of.get(&n) else { continue };
                    if taken[k] || !asked.insert(k) || !self.fits(&units[k].tris, &plane, limit) {
                        continue;
                    }
                    taken[k] = true;
                    group.push(k);
                    queue.push_back(k);
                }
            }
            out.push((plane, group));
        }
        out
    }
}
/// Keeps the side of a convex piece where `f` is not negative.
fn cut(piece: &mut Vec<DVec3>, f: impl Fn(DVec3) -> f64) {
    let old = std::mem::take(piece);
    for (k, &a) in old.iter().enumerate() {
        let b = old[(k + 1) % old.len()];
        let (x, y) = (f(a), f(b));
        if x >= 0. {
            piece.push(a);
        }
        if (x < 0.) != (y < 0.) {
            piece.push(a + (b - a) * (x / (x - y)));
        }
    }
}

/// Ear clipping with exact signs. The rings run so that the inside is on the
/// left. A wrong result cannot get through, `certify` compares the outline.
fn triangulate(
    mut ring: Vec<u32>,
    mut holes: Vec<Vec<u32>>,
    kept: &[u32],
    at: &HashMap<u32, Flat2>,
) -> Option<Vec<[u32; 3]>> {
    let left = |a: u32, b: u32, c: u32| turn(at[&a], at[&b], at[&c]);
    let far = |a: u32, b: u32| {
        let (p, q) = (at[&a], at[&b]);
        let (x, y) = ((p.0 - q.0) as f64, (p.1 - q.1) as f64);
        x * x + y * y
    };
    let mut walls: Vec<(u32, u32)> = vec![];
    for r in holes.iter().chain([&ring]) {
        walls.extend((0..r.len()).map(|k| (r[k], r[(k + 1) % r.len()])));
    }
    // Does the straight line a-b touch nothing but its ends?
    let open = |a: u32, b: u32, walls: &[(u32, u32)]| {
        let on = |p: u32| {
            p != a && p != b && left(a, b, p) == 0 && {
                let (a, b, p) = (at[&a], at[&b], at[&p]);
                (p.0 >= a.0.min(b.0) && p.0 <= a.0.max(b.0)) && (p.1 >= a.1.min(b.1) && p.1 <= a.1.max(b.1))
            }
        };
        walls.iter().all(|&(c, d)| {
            if on(c) || on(d) {
                return false;
            }
            if [c, d].iter().any(|&x| x == a || x == b) {
                return true;
            }
            !((left(a, b, c) > 0) != (left(a, b, d) > 0) && (left(c, d, a) > 0) != (left(c, d, b) > 0))
        })
    };
    // Does a line from ring[k] to p start into the inside?
    let enters = |ring: &[u32], k: usize, p: u32| {
        let n = ring.len();
        let (c, before, after) = (ring[k], ring[(k + n - 1) % n], ring[(k + 1) % n]);
        if left(before, c, after) >= 0 {
            left(c, p, before) > 0 && left(p, c, after) > 0
        } else {
            !(left(c, p, after) >= 0 && left(p, c, before) >= 0)
        }
    };
    // Tie each hole to the ring, the rightmost first.
    let right = |h: &Vec<u32>| h.iter().map(|c| at[c]).max();
    holes.sort_by_key(|h| std::cmp::Reverse(right(h)));
    for hole in holes {
        let from = (0..hole.len()).max_by_key(|&k| at[&hole[k]])?;
        let m = hole[from];
        let mut ends: Vec<usize> = (0..ring.len()).collect();
        ends.sort_by(|&a, &b| far(m, ring[a]).total_cmp(&far(m, ring[b])).then(a.cmp(&b)));
        let k = ends.into_iter().find(|&k| {
            ring[k] != m && enters(&ring, k, m) && enters(&hole, from, ring[k]) && open(ring[k], m, &walls)
        })?;
        walls.push((ring[k], m));
        let bridge: Vec<u32> =
            hole[from..].iter().chain(&hole[..=from]).copied().chain([ring[k]]).collect();
        drop(ring.splice(k + 1..k + 1, bridge));
    }

    let ear = |ring: &[u32], k: usize| -> Option<f64> {
        let n = ring.len();
        let (a, b, c) = (ring[(k + n - 1) % n], ring[k], ring[(k + 1) % n]);
        let area = left(a, b, c);
        if area <= 0 || a == c {
            return None;
        }
        let blocked = ring.iter().any(|&p| {
            p != a && p != b && p != c && left(a, b, p) >= 0 && left(b, c, p) >= 0 && left(c, a, p) >= 0
        });
        // Thin triangles last, they take their slope from rounding.
        (!blocked).then(|| area as f64 / far(a, b).max(far(b, c)).max(far(c, a)))
    };
    let mut worth: Vec<Option<f64>> = (0..ring.len()).map(|k| ear(&ring, k)).collect();
    let mut out: Vec<[u32; 3]> = vec![];
    while ring.len() > 3 {
        let best = |w: &[Option<f64>]| {
            (0..w.len()).filter(|&k| w[k].is_some()).max_by(|&a, &b| w[a].unwrap().total_cmp(&w[b].unwrap()))
        };
        let k = match best(&worth) {
            Some(k) => k,
            None => {
                // Corners that stood in the way may be gone by now.
                worth = (0..ring.len()).map(|k| ear(&ring, k)).collect();
                best(&worth)?
            }
        };
        let n = ring.len();
        out.push([ring[(k + n - 1) % n], ring[k], ring[(k + 1) % n]]);
        ring.remove(k);
        worth.remove(k);
        let n = ring.len();
        for j in [(k + n - 1) % n, k % n] {
            worth[j] = ear(&ring, j);
        }
    }
    if left(ring[0], ring[1], ring[2]) <= 0 {
        return None;
    }
    out.push([ring[0], ring[1], ring[2]]);

    // Corners inside that somebody else stands on.
    for &p in kept {
        let k = out.iter().position(|&[a, b, c]| left(a, b, p) >= 0 && left(b, c, p) >= 0 && left(c, a, p) >= 0)?;
        let t = out[k];
        let flat: Vec<usize> = (0..3).filter(|&e| left(t[e], t[(e + 1) % 3], p) == 0).collect();
        match flat[..] {
            [] => {
                out[k] = [t[0], t[1], p];
                out.extend([[t[1], t[2], p], [t[2], t[0], p]]);
            }
            [e] => {
                let (a, b, c) = (t[e], t[(e + 1) % 3], t[(e + 2) % 3]);
                let (o, f) = out.iter().enumerate().find_map(|(o, u)| {
                    (0..3).find(|&f| u[f] == b && u[(f + 1) % 3] == a).map(|f| (o, f))
                })?;
                let d = out[o][(f + 2) % 3];
                out[k] = [a, p, c];
                out[o] = [b, p, d];
                out.extend([[p, b, c], [p, a, d]]);
            }
            _ => return None,
        }
    }
    Some(out)
}

/// Patches in the order that `Flat::build` asks for. `elsewhere`: places that
/// vertices of other pages use.
pub(super) fn build(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    elsewhere: &HashSet<Place>,
) -> Vec<Patch> {
    let w = World::new(vertices, indices, tiles, elsewhere);
    let single: Vec<Unit> = (0..w.tri.len() as u32)
        .filter(|&t| w.good[t as usize])
        .map(|t| Unit { tris: vec![t], stack: vec![] })
        .collect();
    let mut units = vec![];
    for (plane, group) in w.grow(&single, LIMITS[0]) {
        if group.len() >= 4 {
            let tris = group.iter().map(|&k| single[k].tris[0]).collect();
            w.halves(tris, &plane, 10, &mut units);
        }
    }
    drop(single);
    for level in 1..LEVELS {
        let groups = w.grow(&units, LIMITS[level]);
        let mut old: Vec<Option<Unit>> = units.into_iter().map(Some).collect();
        units = vec![];
        for (plane, group) in groups {
            let own: Vec<Unit> = group.iter().map(|&k| old[k].take().unwrap()).collect();
            let tris: Vec<u32> = own.iter().flat_map(|u| u.tris.iter().copied()).collect();
            let most = own.iter().map(Unit::count).sum();
            let joined = if own.len() > 1 { w.simplify(&tris, &plane, level, most) } else { None };
            match joined {
                Some(patch) => {
                    let mut stack: Vec<Vec<Patch>> = vec![vec![]; level];
                    for u in own {
                        for (all, one) in stack.iter_mut().zip(u.stack) {
                            all.extend(one);
                        }
                    }
                    stack.push(vec![patch]);
                    units.push(Unit { tris, stack });
                }
                // As it was. The error stays that of the lower level.
                None => units.extend(own.into_iter().map(|mut u| {
                    let mut same = u.stack[level - 1].clone();
                    same.iter_mut().for_each(|p| p.level = level as u32);
                    u.stack.push(same);
                    u
                })),
            }
        }
    }

    // Neighbours into one cell, one tile at a time.
    let mut placed: Vec<(usize, u64, DVec3, DVec3, Unit)> = units
        .into_iter()
        .map(|u| {
            let first = u.tris[0] * 3;
            let tile = tiles.iter().position(|t| t.far.contains(&first)).unwrap();
            let (mut lo, mut hi) = (DVec3::MAX, DVec3::MIN);
            for q in u.tris.iter().flat_map(|&t| w.corners(t)) {
                (lo, hi) = (lo.min(q), hi.max(q));
            }
            let c = (lo + hi) * 0.5;
            // Along a curve that keeps near things near.
            let (x, z) = ((c.x / 16.).floor() as i64 + 32768, (c.z / 16.).floor() as i64 + 32768);
            let curve = (0..16).fold(0u64, |s, b| s | ((x >> b & 1) as u64) << (2 * b) | ((z >> b & 1) as u64) << (2 * b + 1));
            (tile, curve, lo, hi, u)
        })
        .collect();
    placed.sort_by_key(|p| (p.0, p.1, p.4.tris[0]));
    let mut out = vec![];
    let mut cell = 0;
    let mut now: Option<(usize, DVec3, DVec3, usize)> = None;
    for (tile, _, lo, hi, u) in placed {
        now = Some(match now {
            Some((t, a, b, n)) if t == tile && n < CELL && (b.max(hi) - a.min(lo)).length() <= SPAN => {
                (t, a.min(lo), b.max(hi), n + u.tris.len())
            }
            old => {
                cell += u32::from(old.is_some());
                (tile, lo, hi, u.tris.len())
            }
        });
        for mut p in u.stack.into_iter().flatten() {
            (p.tile, p.cell) = (tile as u32, cell);
            out.push(p);
        }
    }
    out.sort_by_key(|p| (p.tile, p.cell, p.level, p.source[0]));
    out
}
