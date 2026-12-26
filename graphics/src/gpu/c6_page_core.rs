//! Which numbers the triangles of one district page read, and in what order.
//! Standard library only. The vertex buffer is not touched: other experiments
//! may keep their vertex numbers, their ranges and their own index buffers.
use super::order::{self, Hull, Opt, Tally};
use std::ops::Range;

pub type V = [u32; 6];
const NONE: u32 = u32::MAX;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// As it came in.
    None,
    /// Equal bytes within one tile, and only triangles of one orientation:
    /// no new common corner across a fold, which screen derivatives could see.
    Plane,
    /// Equal bytes within one tile.
    Bytes,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Order {
    Kept,
    /// Triangles closer than 5 cm keep their relative order.
    Safe,
    /// Timing only. Best order the model finds if equal depth did not matter.
    Ceiling,
    /// Timing only. Neighbours in the stream are far apart in the tile.
    Scatter,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mode {
    pub share: Share,
    pub order: Order,
    /// Upload only what is used, numbered by first use.
    pub pack: bool,
}
impl Mode {
    /// SKY261_C6_PAGE. `timing`: also what may never be shown to a reviewer.
    pub fn parse(s: &str, timing: bool) -> Option<Self> {
        let (s, pack) = s.strip_suffix("-pack").map_or((s, false), |s| (s, true));
        let m = |share, order| Some(Self { share, order, pack });
        match s {
            "keep" => m(Share::None, Order::Kept),
            "order" => m(Share::None, Order::Safe),
            "plane" => m(Share::Plane, Order::Kept),
            "plane-order" => m(Share::Plane, Order::Safe),
            "weld" => m(Share::Bytes, Order::Kept),
            "weld-order" => m(Share::Bytes, Order::Safe),
            "ceiling" if timing => m(Share::Bytes, Order::Ceiling),
            "scatter" if timing => m(Share::Bytes, Order::Scatter),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Report {
    pub corners: usize,
    /// Corners that read another number than before.
    pub redirected: usize,
    pub order: Tally,
    /// Pairs of the old order that the check looked at again.
    pub swapped: u64,
}

fn xyz(v: &[V], i: u32) -> Option<[f32; 3]> {
    v.get(i as usize).map(|w| [w[0], w[1], w[2]].map(f32::from_bits))
}
fn still(v: &[V], i: u32) -> Option<Hull> {
    xyz(v, i).map(|p| [p, p])
}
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
type Key = [u32; 10];
fn hash(k: &Key) -> usize {
    k.iter().fold(0x9e37_79b9_7f4a_7c15u64, |h, &w| {
        let h = (h ^ u64::from(w)).wrapping_mul(0xff51_afd7_ed55_8ccd);
        h ^ h >> 32
    }) as usize
}
/// Equal vertices of one tile get the number that is used first. What lies in
/// no tile, and a number that several tiles use, stays as it is.
fn share(v: &[V], ix: &mut [u32], tiles: &[Range<u32>], how: Share) {
    if how == Share::None {
        return;
    }
    const FREE: u32 = NONE;
    const OWN: u32 = NONE - 1;
    let mut home = vec![FREE; v.len()];
    let mut inside = vec![false; ix.len() / 3];
    for (n, r) in tiles.iter().enumerate() {
        inside[r.start as usize / 3..r.end as usize / 3].fill(true);
        for &i in &ix[r.start as usize..r.end as usize] {
            let h = &mut home[i as usize];
            *h = if *h == FREE || *h == n as u32 { n as u32 } else { OWN };
        }
    }
    for (t, _) in ix.chunks_exact(3).zip(&inside).filter(|(_, i)| !**i) {
        t.iter().for_each(|&i| home[i as usize] = OWN);
    }
    // 0: not met, 1: one orientation, 2: several, keeps its own number.
    let mut side = vec![([0u32; 3], 0u8); if how == Share::Plane { v.len() } else { 0 }];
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
    let key = |i: u32| -> Option<Key> {
        let w = v[i as usize];
        let s = match side.get(i as usize) {
            None => [0; 3],
            Some((f, 1)) => *f,
            Some(_) => return None,
        };
        (home[i as usize] < OWN).then(|| [w[0], w[1], w[2], w[3], w[4], w[5], s[0], s[1], s[2], home[i as usize]])
    };
    let mut table = vec![NONE; (v.len() * 2).max(16).next_power_of_two()];
    let mask = table.len() - 1;
    let mut to = vec![NONE; v.len()];
    for i in ix {
        let old = *i as usize;
        if to[old] == NONE {
            to[old] = *i;
            if let Some(mine) = key(*i) {
                let mut at = hash(&mine) & mask;
                while table[at] != NONE && key(table[at]) != Some(mine) {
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
fn scatter(ix: &mut [u32], tiles: &[Range<u32>]) {
    for r in tiles {
        let part = &mut ix[r.start as usize..r.end as usize];
        let was = part.to_vec();
        let n = was.len() / 3;
        // A step near the golden section that meets every triangle once.
        let gcd = |mut a: usize, mut b: usize| { while b > 0 { (a, b) = (b, a % b); } a };
        let Some(step) = (n * 618 / 1000..=n).find(|&s| s > 0 && gcd(s, n) == 1) else { continue };
        for (k, t) in part.chunks_exact_mut(3).enumerate() {
            let from = k * step % n * 3;
            t.copy_from_slice(&was[from..from + 3]);
        }
    }
}
/// The vertices behind a stream made by somebody else, whatever numbers it
/// uses: number `other[k]` has to hold what corner `k` of the page holds. A
/// number that would have to hold two things proves that the streams do not
/// belong together. Numbers nobody uses come back as zeros.
pub fn table(v: &[V], page: &[u32], other: &[u32]) -> Result<Vec<V>, String> {
    if page.len() != other.len() {
        return Err("the other stream has another length".into());
    }
    let n = other.iter().max().map_or(0, |&m| m as usize + 1);
    if n > v.len() {
        return Err("the other stream has more vertices than the page".into());
    }
    let mut out: Vec<Option<V>> = vec![None; n];
    for (k, (&a, &b)) in page.iter().zip(other).enumerate() {
        let mine = *v.get(a as usize).ok_or("an index outside the page")?;
        match &mut out[b as usize] {
            Some(there) if *there != mine => return Err(format!("corner {k}: the other stream is not one of this page")),
            slot => *slot = Some(mine),
        }
    }
    Ok(out.into_iter().map(|v| v.unwrap_or_default()).collect())
}
/// Numbers by first use, and the old number of each. Every corner is read
/// again through the final numbers.
pub fn pack(v: &[V], ix: &mut Vec<u32>) -> Result<Vec<u32>, String> {
    let mut new = ix.clone();
    let source = order::renumber(v.len(), &mut new)?;
    if new.len() != ix.len() || ix.iter().zip(&new).any(|(&a, &b)| source.get(b as usize) != Some(&a)) {
        return Err("numbers and vertices disagree".into());
    }
    *ix = new;
    Ok(source)
}
/// `now`: the stream that would be uploaded. `tiles`: every range that is ever
/// drawn on its own. Checked before it is returned. On error nothing changes.
pub fn stream(v: &[V], now: &[u32], tiles: &[Range<u32>], mode: Mode, threads: usize) -> Result<(Vec<u32>, Report), String> {
    if now.len() % 3 != 0 || v.len() >= NONE as usize - 1 || now.iter().any(|&i| i as usize >= v.len()) {
        return Err("no list of triangles of this page".into());
    }
    let mut order: Vec<_> = tiles.iter().filter(|r| r.start != r.end).cloned().collect();
    order.sort_unstable_by_key(|r| r.start);
    let mut at = 0;
    for r in &order {
        if r.start < at || r.end < r.start || r.start % 3 != 0 || r.end % 3 != 0 || r.end as usize > now.len() {
            return Err(format!("tile range {r:?} overlaps, or holds no whole triangles"));
        }
        at = r.end;
    }
    let tiles = order;
    let mut ix = now.to_vec();
    share(v, &mut ix, &tiles, mode.share);
    if now.iter().zip(&ix).any(|(&a, &b)| v[a as usize] != v[b as usize]) {
        return Err("a corner would read other bytes".into());
    }
    let mut report = Report { corners: ix.len(), redirected: now.iter().zip(&ix).filter(|(a, b)| a != b).count(), ..Report::default() };
    let place = |i: u32| still(v, i);
    match mode.order {
        Order::Kept => {}
        Order::Safe => {
            let was = ix.clone();
            report.order = order::reorder(&place, &mut ix, &tiles, Opt::default(), threads)?;
            report.swapped = order::verify(&place, &was, &ix, &tiles, Opt::default().gap)?;
        }
        Order::Ceiling => report.order = order::reorder(&place, &mut ix, &tiles, Opt { free: true, window: 1 << 14, ..Opt::default() }, threads)?,
        Order::Scatter => scatter(&mut ix, &tiles),
    }
    Ok((ix, report))
}
