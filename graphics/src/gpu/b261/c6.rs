//! SKY261_C6. Order-safe locality for index streams that already share vertices.
//! Standard library only. Used by the renderer and by the offline tool.
//!
//! Sharing is somebody else's work (C1 on whole pages, B2 inside clusters).
//! This module takes the finished index stream and moves whole triangles
//! closer to the triangles that use the same vertices.
//!
//! KEPT      Every triangle, its three corners in the same order (so the first
//!           corner still provides flat values), every range, every vertex byte.
//! KEPT      The relative order of any two triangles of a range whose boxes are
//!           not at least `gap` apart on some axis. Coplanar decals, touching
//!           faces and intersections therefore win equal depth as before.
//! CHANGED   Only the relative order of triangles that are apart.
//!
//! `verify` checks both promises without any knowledge of how `reorder` works.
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
    /// Offline bound only: ignore `gap`. Never used by the renderer.
    pub free: bool,
}
impl Default for Opt {
    fn default() -> Self {
        Self { cache: 16, window: 512, gap: 0.05, free: false }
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

fn bounds(p: [[f32; 3]; 3]) -> Option<Box6> {
    let mut b = [0.; 6];
    for a in 0..3 {
        let v = [p[0][a], p[1][a], p[2][a]];
        if !v.iter().all(|v| v.is_finite()) {
            return None;
        }
        b[a] = v[0].min(v[1]).min(v[2]);
        b[a + 3] = v[0].max(v[1]).max(v[2]);
    }
    Some(b)
}
/// Boxes closer than `gap` on all three axes. A missing box touches all.
#[inline]
fn near(a: &Box6, b: &Box6, gap: f32) -> bool {
    // Not short-circuit: the compiler turns this into a few vector compares.
    (a[0] - b[3] <= gap) & (b[0] - a[3] <= gap) & (a[1] - b[4] <= gap) & (b[1] - a[4] <= gap) & (a[2] - b[5] <= gap) & (b[2] - a[5] <= gap)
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
pub fn range(place: &(impl Fn(u32) -> Option<[f32; 3]> + ?Sized), ix: &mut [u32], opt: Opt, s: &mut Scratch) -> Result<Tally, String> {
    let mut tally = Tally { ranges: 1, ..Tally::default() };
    if ix.len() % 3 != 0 || ix.len() / 3 >= NONE as usize {
        return Err("not a list of triangles".into());
    }
    if opt.cache < 3 || opt.window == 0 || !(opt.gap >= 0. && opt.gap.is_finite()) {
        return Err("impossible options".into());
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
            let mut tried = [usize::MAX; 8];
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

/// All ranges of one stream. On any error the caller keeps its own copy.
pub fn reorder(place: &(impl Fn(u32) -> Option<[f32; 3]> + Sync + ?Sized), ix: &mut [u32], ranges: &[Range<u32>], opt: Opt, threads: usize) -> Result<Tally, String> {
    let mut parts: Vec<&mut [u32]> = Vec::with_capacity(ranges.len());
    let mut order: Vec<_> = ranges.iter().filter(|r| !r.is_empty()).cloned().collect();
    order.sort_unstable_by_key(|r| r.start);
    let (mut rest, mut at) = (ix, 0u32);
    for r in order {
        if r.start < at || r.start % 3 != 0 || r.end % 3 != 0 || (r.end - at) as usize > rest.len() {
            return Err("ranges overlap, or are no triangles of the stream".into());
        }
        let (_, tail) = rest.split_at_mut((r.start - at) as usize);
        let (mine, tail) = tail.split_at_mut((r.end - r.start) as usize);
        parts.push(mine);
        rest = tail;
        at = r.end;
    }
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
pub fn verify(place: &(impl Fn(u32) -> Option<[f32; 3]> + ?Sized), old: &[u32], new: &[u32], ranges: &[Range<u32>], gap: f32) -> Result<u64, String> {
    if old.len() != new.len() {
        return Err("another number of corners".into());
    }
    let mut covered = vec![false; old.len()];
    let mut swapped = 0;
    for r in ranges {
        let r = r.start as usize..r.end as usize;
        if r.end > old.len() || r.len() % 3 != 0 {
            return Err("a range outside the stream".into());
        }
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

/// How far vertices of different faces may become one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// As loaded.
    None,
    /// Equal bytes, and only triangles of one orientation use them. No new
    /// common corner across a fold, which screen derivatives could see.
    Plane,
    /// Equal bytes.
    Bytes,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mode {
    pub share: Share,
    pub order: bool,
}
impl Mode {
    /// SKY261_C6. Anything else means: stay as loaded.
    pub fn parse(s: &str) -> Option<Self> {
        let m = |share, order| Some(Self { share, order });
        match s {
            "order" => m(Share::None, true),
            "plane" => m(Share::Plane, false),
            "plane-order" => m(Share::Plane, true),
            "weld" => m(Share::Bytes, false),
            "weld-order" => m(Share::Bytes, true),
            _ => None,
        }
    }
}
pub const STRIDE: usize = 24;
type Key = [u32; 9];
/// Orientation without sign, in steps of 1/1024. None for a sliver.
fn facing(p: [[f32; 3]; 3]) -> Option<[u32; 3]> {
    let p = p.map(|p| p.map(f64::from));
    let [u, w] = [1, 2].map(|k| [0, 1, 2].map(|a| p[k][a] - p[0][a]));
    let n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    let long = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
    if !(long.is_finite() && long > 1e-9) {
        return None;
    }
    let q = n.map(|c| (c / long * 1024.).round() as i32);
    let sign = if q.iter().find(|c| **c != 0).is_some_and(|c| *c < 0) { -1 } else { 1 };
    Some(q.map(|c| (c * sign) as u32))
}
fn word(v: &[u8], i: u32) -> Option<[u32; 6]> {
    let b = v.get(i as usize * STRIDE..(i as usize + 1) * STRIDE)?;
    Some(std::array::from_fn(|k| u32::from_le_bytes([b[k * 4], b[k * 4 + 1], b[k * 4 + 2], b[k * 4 + 3]])))
}
fn xyz(v: &[u8], i: u32) -> Option<[f32; 3]> {
    word(v, i).map(|w| [w[0], w[1], w[2]].map(f32::from_bits))
}
/// Index stream in which equal vertices have one number, the first one used.
pub fn share(v: &[u8], ix: &[u32], how: Share) -> Result<Vec<u32>, String> {
    let nv = v.len() / STRIDE;
    if v.len() % STRIDE != 0 || ix.len() % 3 != 0 || nv >= NONE as usize || ix.iter().any(|&i| i as usize >= nv) {
        return Err("not triangles of 24 byte vertices".into());
    }
    if how == Share::None {
        return Ok(ix.to_vec());
    }
    // 0: not met, 1: one orientation, 2: several, keeps its own number.
    let mut side = vec![([0u32; 3], 0u8); if how == Share::Plane { nv } else { 0 }];
    if how == Share::Plane {
        for t in ix.chunks_exact(3) {
            let f = facing([0, 1, 2].map(|k| xyz(v, t[k]).unwrap()));
            for &i in t {
                let s = &mut side[i as usize];
                *s = match (f, *s) {
                    (Some(f), (_, 0)) => (f, 1),
                    (Some(f), (g, 1)) if f == g => (f, 1),
                    _ => ([0; 3], 2),
                };
            }
        }
    }
    let key = |i: u32| -> Key {
        let w = word(v, i).unwrap();
        // The last word sets apart what must not merge.
        let s = match side.get(i as usize) {
            None => [0; 3],
            Some((f, 1)) => *f,
            Some(_) => [i, NONE, NONE],
        };
        [w[0], w[1], w[2], w[3], w[4], w[5], s[0], s[1], s[2]]
    };
    let hash = |k: &Key| {
        let h = k.iter().fold(0x9e37_79b9_7f4a_7c15u64, |h, &w| {
            let h = (h ^ u64::from(w)).wrapping_mul(0xff51_afd7_ed55_8ccd);
            h ^ h >> 32
        });
        h as usize
    };
    let mut table = vec![NONE; (nv * 2).max(16).next_power_of_two()];
    let mask = table.len() - 1;
    let mut to = vec![NONE; nv];
    Ok(ix
        .iter()
        .map(|&i| {
            if to[i as usize] == NONE {
                let mine = key(i);
                let mut at = hash(&mine) & mask;
                while table[at] != NONE && key(table[at]) != mine {
                    at = (at + 1) & mask;
                }
                if table[at] == NONE {
                    table[at] = i;
                }
                to[i as usize] = table[at];
            }
            to[i as usize]
        })
        .collect())
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Report {
    pub vertices: [usize; 2],
    pub order: Tally,
    pub swapped: u64,
}
/// Vertices and indices of one page of clusters. `clusters`: index ranges.
/// Checked before anything is replaced: on error the page is as it was.
/// Call before upload and before anyone keeps a vertex number.
pub fn overlay(vertices: &mut Vec<u8>, indices: &mut Vec<u32>, clusters: &[Range<u32>], mode: Mode, threads: usize) -> Result<Report, String> {
    let shared = share(vertices, indices, mode.share)?;
    // Every corner reads the same 24 bytes as before.
    if indices.iter().zip(&shared).any(|(&a, &b)| word(vertices, a) != word(vertices, b)) {
        return Err("a corner would read other bytes".into());
    }
    let mut report = Report { vertices: [vertices.len() / STRIDE, 0], ..Report::default() };
    let mut ix = shared.clone();
    if mode.order {
        let place = |i: u32| xyz(vertices, i);
        report.order = reorder(&place, &mut ix, clusters, Opt::default(), threads)?;
        report.swapped = verify(&place, &shared, &ix, clusters, Opt::default().gap)?;
    }
    let was = ix.clone();
    let source = renumber(vertices.len() / STRIDE, &mut ix)?;
    let mut out = Vec::with_capacity(source.len() * STRIDE);
    for &s in &source {
        out.extend_from_slice(&vertices[s as usize * STRIDE..(s as usize + 1) * STRIDE]);
    }
    if was.iter().zip(&ix).any(|(&a, &b)| word(vertices, a) != word(&out, b)) {
        return Err("numbers and vertices disagree".into());
    }
    report.vertices[1] = source.len();
    *vertices = out;
    *indices = ix;
    Ok(report)
}
