//! C6 round four. What all routes of C6 need to know about a list of
//! triangles: which numbers may become one, and which triangles may change
//! places. Standard library only.
//!
//! KEPT  Every triangle, its corners in the same order (the first one provides
//!       flat values), every range, every vertex byte.
//! KEPT  The relative order of any two triangles of a range whose boxes are not
//!       more than `gap` apart on some axis. Decals, touching faces and
//!       intersections win equal depth as before.
//!
//! A vertex has a hull, both ends of a movement.
use std::hash::{Hash, Hasher};
use std::ops::Range;

const NONE: u32 = u32::MAX;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Opt {
    /// Vertices taken to be still at hand. A model, see README.
    pub cache: u32,
    /// How many triangles ahead one may be fetched from.
    pub window: usize,
    /// Metres between two boxes before their triangles may change places.
    pub gap: f32,
    /// Ceiling for tests: ignore `gap`. Equal depth may then change hands.
    pub free: bool,
    /// Candidates that have to wait for a neighbour before the search gives up.
    pub tries: usize,
}
impl Default for Opt {
    fn default() -> Self {
        Self { cache: 16, window: 512, gap: 0.05, free: false, tries: 32 }
    }
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Tally {
    pub ranges: u64,
    pub changed: u64,
    pub moved: u64,
    /// Model misses (FIFO 16 + FIFO 32) of the ranges, before and after.
    pub before: u64,
    pub after: u64,
}
impl Tally {
    pub fn add(&mut self, o: &Self) {
        self.ranges += o.ranges;
        self.changed += o.changed;
        self.moved += o.moved;
        self.before += o.before;
        self.after += o.after;
    }
}
type Box6 = [f32; 6];

/// Both ends of whatever a vertex does. The same point twice if it rests.
pub type Hull = [[f32; 3]; 2];
fn bounds(p: [Hull; 3]) -> Option<Box6> {
    let mut b = [0.; 6];
    for a in 0..3 {
        let v = [p[0][0][a], p[1][0][a], p[2][0][a], p[0][1][a], p[1][1][a], p[2][1][a]];
        if !v.iter().all(|v| v.is_finite()) {
            return None;
        }
        b[a] = v.into_iter().fold(f32::INFINITY, f32::min);
        b[a + 3] = v.into_iter().fold(f32::NEG_INFINITY, f32::max);
    }
    Some(b)
}
/// Boxes closer than `gap` on all three axes. A missing box touches all.
#[inline]
fn near(a: &Box6, b: &Box6, gap: f32) -> bool {
    // Not short-circuit: the compiler turns this into a few vector compares.
    (a[0] - b[3] <= gap) & (b[0] - a[3] <= gap) & (a[1] - b[4] <= gap) & (b[1] - a[4] <= gap) & (a[2] - b[5] <= gap) & (b[2] - a[5] <= gap)
}
fn sound(gap: f32) -> Result<(), String> {
    if gap >= 0. && gap.is_finite() { Ok(()) } else { Err(format!("a gap of {gap} m keeps nothing apart")) }
}
const EVERYWHERE: Box6 = [f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY, f32::INFINITY, f32::INFINITY, f32::INFINITY];

/// Vertices a queue of the last `size` would compute again, over `ix` alone.
pub fn misses(ix: &[u32], size: u32, came: &mut Vec<u32>, vertices: usize) -> u64 {
    came.clear();
    came.resize(vertices, 0);
    let mut clock = size;
    let mut n = 0;
    for &i in ix {
        let c = &mut came[i as usize];
        if clock - *c >= size {
            clock += 1;
            *c = clock;
            n += 1;
        }
    }
    n
}
/// Scratch, so that a page allocates once per thread.
#[derive(Default)]
pub struct Scratch {
    local: Vec<u32>,
    keys: Vec<u32>,
    start: Vec<u32>,
    users: Vec<u32>,
    came: Vec<u32>,
    boxes: Vec<Box6>,
    done: Vec<bool>,
    out: Vec<u32>,
    recent: Vec<u32>,
}

/// One range. Writes the new order only if the model says it is better for
/// both queue sizes. Returns what happened.
pub fn range(place: &(impl Fn(u32) -> Option<Hull> + ?Sized), ix: &mut [u32], opt: Opt, s: &mut Scratch) -> Result<Tally, String> {
    let mut tally = Tally { ranges: 1, ..Tally::default() };
    if ix.len() % 3 != 0 || ix.len() / 3 >= NONE as usize {
        return Err("not a list of triangles".into());
    }
    if opt.cache < 3 || opt.window == 0 {
        return Err("impossible options".into());
    }
    sound(opt.gap)?;
    // Before any early way out: "nothing to do" is no answer to a bad index.
    if ix.iter().any(|&i| place(i).is_none()) {
        return Err("an index outside the page".into());
    }
    let n = ix.len() / 3;
    // Dense local numbers, in the order of the page numbers.
    s.keys.clear();
    s.keys.extend_from_slice(ix);
    s.keys.sort_unstable();
    s.keys.dedup();
    let nv = s.keys.len();
    s.local.clear();
    {
        // A direct table when numbers are close together, else a search.
        let low = s.keys.first().copied().unwrap_or(0);
        let span = s.keys.last().map_or(0, |h| (h - low) as usize + 1);
        if span <= nv * 8 {
            s.came.clear();
            s.came.resize(span, 0);
            for (k, &v) in s.keys.iter().enumerate() {
                s.came[(v - low) as usize] = k as u32;
            }
            s.local.extend(ix.iter().map(|&i| s.came[(i - low) as usize]));
        } else {
            s.local.extend(ix.iter().map(|i| s.keys.binary_search(i).unwrap() as u32));
        }
    }
    let was = [16, 32].map(|k| misses(&s.local, k, &mut s.came, nv));
    tally.before = was[0] + was[1];
    tally.after = tally.before;
    // Nothing to win: every vertex is already computed exactly once.
    if n < 3 || was[0] as usize == nv {
        return Ok(tally);
    }
    s.boxes.clear();
    for t in ix.chunks_exact(3) {
        let p = [place(t[0]), place(t[1]), place(t[2])];
        let [Some(a), Some(b), Some(c)] = p else { return Err("an index outside the page".into()) };
        s.boxes.push(bounds([a, b, c]).unwrap_or(EVERYWHERE));
    }
    // Users of each vertex, in the order of the stream.
    s.start.clear();
    s.start.resize(nv + 1, 0);
    for &v in &s.local {
        s.start[v as usize + 1] += 1;
    }
    for k in 0..nv {
        s.start[k + 1] += s.start[k];
    }
    s.users.clear();
    s.users.resize(ix.len(), 0);
    for (k, &v) in s.local.iter().enumerate() {
        let at = &mut s.start[v as usize];
        s.users[*at as usize] = (k / 3) as u32;
        *at += 1;
    }
    // `start` now holds ends. Shift back by one place.
    for k in (1..=nv).rev() {
        s.start[k] = s.start[k - 1];
    }
    s.start[0] = 0;

    s.done.clear();
    s.done.resize(n, false);
    s.out.clear();
    s.out.reserve(n);
    s.came.clear();
    s.came.resize(nv, 0);
    s.recent.clear();
    let mut clock = opt.cache;
    let mut head = 0;
    let hits = |t: usize, came: &[u32], clock: u32, local: &[u32]| -> u32 {
        local[t * 3..t * 3 + 3].iter().map(|&v| u32::from(clock - came[v as usize] < opt.cache)).sum()
    };
    while s.out.len() < n {
        while s.done[head] {
            head += 1;
        }
        let mut best = (hits(head, &s.came, clock, &s.local), head);
        if best.0 < 3 {
            // Only triangles that use something still at hand can do better.
            let mut tried = [usize::MAX; 64];
            let tried = &mut tried[..opt.tries.clamp(1, 64)];
            loop {
                let mut found = (best.0, usize::MAX);
                for &v in s.recent.iter().rev().take(opt.cache as usize) {
                    if clock - s.came[v as usize] >= opt.cache {
                        continue;
                    }
                    let users = &s.users[s.start[v as usize] as usize..s.start[v as usize + 1] as usize];
                    let from = users.partition_point(|&t| t as usize <= head);
                    for &t in &users[from..] {
                        let t = t as usize;
                        if t >= head + opt.window {
                            break;
                        }
                        if s.done[t] || tried.contains(&t) {
                            continue;
                        }
                        let h = hits(t, &s.came, clock, &s.local);
                        if h > found.0 || (h == found.0 && found.1 != usize::MAX && t < found.1) {
                            found = (h, t);
                        }
                    }
                }
                if found.1 == usize::MAX {
                    break;
                }
                let t = found.1;
                let blocked = !opt.free && (head..t).any(|e| !s.done[e] && near(&s.boxes[e], &s.boxes[t], opt.gap));
                if !blocked {
                    best = found;
                    break;
                }
                match tried.iter_mut().find(|t| **t == usize::MAX) {
                    Some(slot) => *slot = t,
                    None => break,
                }
            }
        }
        let t = best.1;
        s.done[t] = true;
        s.out.push(t as u32);
        for k in 0..3 {
            let v = s.local[t * 3 + k];
            if clock - s.came[v as usize] >= opt.cache {
                clock += 1;
                s.came[v as usize] = clock;
                s.recent.push(v);
            }
        }
    }
    // The model decides, for both sizes. Never worse than what came in.
    let mut new = Vec::with_capacity(ix.len());
    for &t in &s.out {
        new.extend_from_slice(&s.local[t as usize * 3..t as usize * 3 + 3]);
    }
    let is = [16, 32].map(|k| misses(&new, k, &mut s.came, nv));
    if is[0] > was[0] || is[1] > was[1] || is == was {
        return Ok(tally);
    }
    tally.after = is[0] + is[1];
    tally.changed = 1;
    tally.moved = s.out.iter().enumerate().filter(|(k, &t)| *k != t as usize).count() as u64;
    for (to, v) in ix.iter_mut().zip(new) {
        *to = s.keys[v as usize];
    }
    Ok(tally)
}

/// The one rule for ranges, shared by everybody who takes any. None may run
/// backwards or past the end, an empty one neither. What is left is not empty,
/// ascending, apart, and made of whole triangles.
pub fn whole(ranges: &[Range<u32>], corners: usize) -> Result<Vec<Range<u32>>, String> {
    if let Some(r) = ranges.iter().find(|r| r.end < r.start || r.end as usize > corners) {
        return Err(format!("range {r:?} is not one of a stream of {corners}"));
    }
    let mut list: Vec<_> = ranges.iter().filter(|r| r.start != r.end).cloned().collect();
    list.sort_unstable_by_key(|r| r.start);
    let mut at = 0;
    for r in &list {
        if r.start < at || r.start % 3 != 0 || r.end % 3 != 0 {
            return Err(format!("range {r:?} overlaps another, or holds no whole triangles"));
        }
        at = r.end;
    }
    Ok(list)
}
/// All ranges of one stream. On any error the caller keeps its own copy.
pub fn reorder(place: &(impl Fn(u32) -> Option<Hull> + Sync + ?Sized), ix: &mut [u32], ranges: &[Range<u32>], opt: Opt, threads: usize) -> Result<Tally, String> {
    sound(opt.gap)?;
    let mut parts: Vec<&mut [u32]> = Vec::with_capacity(ranges.len());
    let order = whole(ranges, ix.len())?;
    let beyond = |ix: &[u32]| if ix.iter().any(|&i| place(i).is_none()) { Err("an index outside the page") } else { Ok(()) };
    let (mut rest, mut at) = (ix, 0u32);
    for r in order {
        let (gap, tail) = rest.split_at_mut((r.start - at) as usize);
        beyond(gap)?;
        let (mine, tail) = tail.split_at_mut((r.end - r.start) as usize);
        parts.push(mine);
        rest = tail;
        at = r.end;
    }
    // Also what no range covers. `range` looks at the rest.
    beyond(rest)?;
    let jobs = std::sync::Mutex::new(parts.into_iter());
    let work = || -> Result<Tally, String> {
        let (mut s, mut sum) = (Scratch::default(), Tally::default());
        loop {
            let Some(part) = jobs.lock().map_err(|_| "a worker failed")?.next() else { return Ok(sum) };
            sum.add(&range(place, part, opt, &mut s)?);
        }
    };
    let mut sum = Tally::default();
    let results: Vec<_> = std::thread::scope(|scope| {
        let list: Vec<_> = (0..threads.max(1)).map(|_| scope.spawn(work)).collect();
        list.into_iter().map(|h| h.join().unwrap_or_else(|_| Err("a worker failed".into()))).collect()
    });
    for r in results {
        sum.add(&r?);
    }
    Ok(sum)
}

/// Both promises, for every triangle. Independent of the search above: it only
/// sees two streams. Returns how many pairs changed places.
pub fn verify(place: &(impl Fn(u32) -> Option<Hull> + ?Sized), old: &[u32], new: &[u32], ranges: &[Range<u32>], gap: f32) -> Result<u64, String> {
    if old.len() != new.len() {
        return Err("another number of corners".into());
    }
    // Nothing is `near` with a gap that is no number: every swap would pass.
    sound(gap)?;
    let ranges = whole(ranges, old.len())?;
    // All of it, also what no range covers and what did not change.
    if old.iter().chain(new).any(|&i| place(i).is_none()) {
        return Err("an index outside the page".into());
    }
    let mut covered = vec![false; old.len()];
    let mut swapped = 0;
    for r in ranges {
        let r = r.start as usize..r.end as usize;
        covered[r.clone()].fill(true);
        let (a, b) = (&old[r.clone()], &new[r.clone()]);
        if a == b {
            continue;
        }
        // Where each new triangle stood. Equal triples pair up in order.
        let sorted = |ix: &[u32]| {
            let mut l: Vec<([u32; 3], u32)> = ix.chunks_exact(3).enumerate().map(|(k, t)| ([t[0], t[1], t[2]], k as u32)).collect();
            l.sort_unstable();
            l
        };
        let (sa, sb) = (sorted(a), sorted(b));
        let mut from = vec![0u32; sa.len()];
        for (x, y) in sa.iter().zip(&sb) {
            if x.0 != y.0 {
                return Err(format!("triangle {:?} was lost, turned or invented", x.0));
            }
            from[y.1 as usize] = x.1;
        }
        let boxes = a
            .chunks_exact(3)
            .map(|t| match [place(t[0]), place(t[1]), place(t[2])] {
                [Some(a), Some(b), Some(c)] => Ok(bounds([a, b, c]).unwrap_or(EVERYWHERE)),
                _ => Err("an index outside the page".to_string()),
            })
            .collect::<Result<Vec<_>, _>>()?;
        // least[k]: the oldest triangle at k or later.
        let mut least = from.clone();
        for k in (1..least.len()).rev() {
            least[k - 1] = least[k - 1].min(least[k]);
        }
        for k in 0..from.len() {
            let me = from[k];
            for j in k + 1..from.len() {
                if least[j] > me {
                    break;
                }
                if from[j] < me {
                    swapped += 1;
                    if near(&boxes[me as usize], &boxes[from[j] as usize], gap) {
                        return Err(format!("triangles {} and {me} are close and changed places", from[j]));
                    }
                }
            }
        }
    }
    if covered.iter().zip(old.iter().zip(new)).any(|(c, (a, b))| !c && a != b) {
        return Err("something outside the ranges changed".into());
    }
    Ok(swapped)
}

/// Numbers in the order of first use: `source[new] == old`. Nothing merges.
/// For whoever owns the vertex buffer; the whole buffer must follow.
pub fn renumber(vertices: usize, ix: &mut [u32]) -> Result<Vec<u32>, String> {
    let mut to = vec![NONE; vertices];
    let mut source = Vec::with_capacity(vertices);
    if ix.iter().any(|&i| i as usize >= vertices) {
        return Err("an index outside the page".into());
    }
    for i in ix {
        let n = &mut to[*i as usize];
        if *n == NONE {
            *n = source.len() as u32;
            source.push(*i);
        }
        *i = *n;
    }
    Ok(source)
}
/// `renumber` for a caller who keeps only what is used. Every corner is read
/// again through the final numbers. On an error `ix` is as it was.
pub fn pack(vertices: usize, ix: &mut Vec<u32>) -> Result<Vec<u32>, String> {
    let mut new = ix.clone();
    let source = renumber(vertices, &mut new)?;
    if new.len() != ix.len() || ix.iter().zip(&new).any(|(&a, &b)| source.get(b as usize) != Some(&a)) {
        return Err("numbers and vertices disagree".into());
    }
    *ix = new;
    Ok(source)
}

struct Mix(u64);
impl Hasher for Mix {
    fn finish(&self) -> u64 {
        self.0 ^ self.0 >> 31
    }
    fn write(&mut self, b: &[u8]) {
        for c in b.chunks(8) {
            let mut w = [0; 8];
            w[..c.len()].copy_from_slice(c);
            self.0 = (self.0.rotate_left(23) ^ u64::from_le_bytes(w)).wrapping_mul(0x9E37_79B9_7F4A_7C15);
            self.0 ^= self.0 >> 29;
        }
    }
}
/// Vertices with an equal key get the number that is used first, if `join`
/// also lets the second one in with the first. No key: keeps its number.
pub fn share<K: Eq + Hash>(vertices: usize, ix: &mut [u32], key: impl Fn(u32) -> Option<K>, join: impl Fn(u32, u32) -> bool) {
    let mut table = vec![NONE; (vertices * 2).max(16).next_power_of_two()];
    let mask = table.len() - 1;
    let mut to = vec![NONE; vertices];
    for i in ix {
        let old = *i as usize;
        if to[old] == NONE {
            to[old] = *i;
            if let Some(mine) = key(*i) {
                let mut h = Mix(0);
                mine.hash(&mut h);
                let mut at = h.finish() as usize & mask;
                while table[at] != NONE && !(key(table[at]).as_ref() == Some(&mine) && join(table[at], *i)) {
                    at = (at + 1) & mask;
                }
                if table[at] == NONE {
                    table[at] = *i;
                }
                to[old] = table[at];
            }
        }
        *i = to[old];
    }
}

type Vec3 = [f64; 3];
fn dot(a: Vec3, b: Vec3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: Vec3, b: Vec3) -> Vec3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn three(f: impl Fn(usize) -> f64) -> Vec3 {
    [f(0), f(1), f(2)]
}
fn long(a: Vec3) -> f64 {
    dot(a, a).sqrt()
}
/// Distance to the next f32, at least that of the smallest normal number.
fn ulp(x: f32) -> f64 {
    let e = (x.to_bits() >> 23 & 255).max(1) as i32;
    2f64.powi(e - 150)
}
/// Which way a triangle looks, with its sign, while its corners go from one
/// end of their hulls to the other together. That is a quadratic in time, held
/// as its three control vectors: whatever half space holds them holds it all
/// the way. All three are equal for a triangle at rest.
#[derive(Clone, Copy, Debug)]
pub struct Facet {
    c: [Vec3; 3],
    /// Unit vector of their sum.
    way: Vec3,
    /// Never shorter than this.
    least: f64,
}
/// Two triangles of one plane look at most this far from the first one, so
/// any two of them at most 0.256 degrees apart: `|cos| <= 0.99999` of C1.
const TURN: f64 = 0.128 * std::f64::consts::PI / 180.;
impl Facet {
    /// None if there is no way to tell: at some moment the triangle is lower
    /// than a millionth of its longest edge, or than 16 steps of its largest
    /// coordinate, or it has turned over.
    pub fn new(p: [Hull; 3]) -> Option<Self> {
        let all = || p.iter().flatten().flatten();
        // `max` drops a NaN, so ask every coordinate first.
        if !all().all(|v| v.is_finite()) {
            return None;
        }
        let far = all().fold(0f32, |m, v| m.max(v.abs()));
        let q = p.map(|h| h.map(|e| e.map(f64::from)));
        let side = |a: usize, b: usize, e: usize| three(|k| q[b][e][k] - q[a][e][k]);
        let [u, w] = [1, 2].map(|k| [side(0, k, 0), side(0, k, 1)]);
        let edge = [0, 1].iter().flat_map(|&e| [u[e], w[e], side(1, 2, e)]).fold(0f64, |m, v| m.max(long(v)));
        let (m, n) = (cross(u[0], w[1]), cross(u[1], w[0]));
        let c = [cross(u[0], w[0]), three(|k| (m[k] + n[k]) / 2.), cross(u[1], w[1])];
        let sum = three(|k| c[0][k] + c[1][k] + c[2][k]);
        let way = three(|k| sum[k] / long(sum));
        let least = c.iter().fold(f64::INFINITY, |m, &v| m.min(dot(v, way)));
        // Without a sum `way` is NaN, and `min` would pass over it.
        (long(sum) > 0. && least > edge * (1e-6 * edge).max(16. * ulp(far))).then_some(Self { c, way, least })
    }
    /// Does `o` look the same way as this one, the first of its plane, at every
    /// moment? `together`: both are at the same moment of their movement. Else
    /// each may be anywhere on its way.
    pub fn holds(&self, o: &Self, together: bool) -> bool {
        let near = |v: &Vec3| dot(*v, self.way) >= TURN.cos() * long(*v);
        if self.c.iter().chain(&o.c).all(near) {
            return true;
        }
        // Turning together: one net is the other, but for its size.
        let sum = |f: &Self| f.c.iter().map(|&v| dot(v, f.way)).sum::<f64>();
        let s = sum(o) / sum(self);
        together && (0..3).all(|i| long(three(|k| s * self.c[i][k] - o.c[i][k])) <= TURN.sin() * o.least)
    }
}
/// The triangles around each vertex.
pub struct Around<'a, P: ?Sized> {
    place: &'a P,
    ix: &'a [u32],
    start: Vec<u32>,
    list: Vec<u32>,
}
impl<'a, P: Fn(u32) -> Option<Hull> + ?Sized> Around<'a, P> {
    /// All of `ix` lies below `vertices`.
    pub fn new(vertices: usize, ix: &'a [u32], place: &'a P) -> Self {
        let mut start = vec![0u32; vertices + 2];
        ix.iter().for_each(|&i| start[i as usize + 2] += 1);
        for k in 2..start.len() {
            start[k] += start[k - 1];
        }
        let mut list = vec![0; ix.len()];
        for (k, &i) in ix.iter().enumerate() {
            let at = &mut start[i as usize + 1];
            list[*at as usize] = k as u32 / 3;
            *at += 1;
        }
        Self { place, ix, start, list }
    }
    fn facets(&self, i: u32) -> impl Iterator<Item = Option<Facet>> + '_ {
        self.list[self.start[i as usize] as usize..self.start[i as usize + 1] as usize].iter().map(|&t| {
            let t = &self.ix[t as usize * 3..t as usize * 3 + 3];
            Facet::new([(self.place)(t[0])?, (self.place)(t[1])?, (self.place)(t[2])?])
        })
    }
    /// Is everything around `a` and `i` in the plane of the first triangle
    /// around `a`? For `share`: asked only if both have an equal key.
    pub fn fits(&self, a: u32, i: u32, together: bool) -> bool {
        let Some(Some(first)) = self.facets(a).next() else { return false };
        [i, a].iter().all(|&v| self.facets(v).all(|f| f.is_some_and(|f| first.holds(&f, together))))
    }
}

/// Mac test build with SKY261_C6_TRACE=1: every page. Otherwise only what is off,
/// and that once for each reason: with another mode in the same process the log
/// speaks again.
#[allow(dead_code)]
pub fn say(on: bool, reason: &str, text: impl FnOnce() -> String) {
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C6_TRACE").as_deref() == Ok("1") {
        eprintln!("{}", text());
        return;
    }
    static SAID: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(vec![]);
    let mut said = SAID.lock().unwrap_or_else(|e| e.into_inner());
    if !on && said.len() < 32 && !said.iter().any(|s| s == reason) {
        said.push(reason.into());
        eprintln!("{} (further pages are not listed)", text());
    }
}
/// The six ways to say no, those of C1/r4, C4/r4 and C5/r4.
fn no(v: &str) -> bool {
    matches!(v.trim().to_ascii_lowercase().as_str(), "" | "0" | "off" | "base" | "false" | "none")
}
/// The value of a switch as it was written, None if it is off. Blanks count for
/// nothing in a no only: C1, C2, C4 and C5 take a mode by its exact name. If we
/// were kinder, `" d04 "` would be C1's for us and nobody's for C1 (CE-CN9-3).
#[allow(dead_code)]
pub fn asked(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|v| !no(v))
}
/// The same in a tree with C1, C4 or C5 of round three. They take `false` and
/// `none` for a mode of ours and stand back. If it was off for us, nobody would
/// have the page and nobody would say so. So it becomes an unknown mode.
#[allow(dead_code)]
pub fn asked_among_old(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|v| !matches!(v.trim(), "" | "0" | "off" | "OFF" | "base"))
}
/// Who else is switched on that C6 has not been tried with, for every one of
/// its four switches (CE-CN11-5). A6's far layers have a new name each round,
/// SKY261_A6R, _A6R2 and so on: every number counts, also those to come. Not
/// _A6R8_TRACE and the like. `me`: the switch that asks.
#[allow(dead_code)]
pub fn rival(me: &str) -> Option<String> {
    let far = |n: &str| n.strip_prefix("SKY261_A6R").is_some_and(|r| r.bytes().all(|b| b.is_ascii_digit()));
    // Names that are no text are none of ours, and `vars` would panic there.
    let mut all: Vec<_> = std::env::vars_os()
        .filter_map(|(n, v)| Some((n.into_string().ok()?, v.to_string_lossy().into_owned())))
        .filter(|(n, v)| (far(n) || n == "SKY261_C6_B6" && n != me) && !no(v))
        .collect();
    all.sort();
    all.first().map(|(n, v)| format!("not together with {n}={v}"))
}
