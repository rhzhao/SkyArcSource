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
    /// Equal bytes within one tile, and only triangles of one plane that look
    /// the same way, with their sign: no new common corner across a fold or
    /// between front and back. Any two are at most 0.256 degrees apart. Two
    /// faces that lie on each other and look the same way may share.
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
    let key = |i: u32| (home[i as usize] < OWN).then(|| (v[i as usize], home[i as usize]));
    if how == Share::Bytes {
        return order::share(v.len(), ix, key, |_, _| true);
    }
    let (was, place) = (ix.to_vec(), |i: u32| still(v, i));
    let around = order::Around::new(v.len(), &was, &place);
    order::share(v.len(), ix, key, |a, i| around.fits(a, i, true));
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
/// `now`: the stream that would be uploaded. `tiles`: every range that is ever
/// drawn on its own. Checked before it is returned. On error nothing changes.
pub fn stream(v: &[V], now: &[u32], tiles: &[Range<u32>], mode: Mode, threads: usize) -> Result<(Vec<u32>, Report), String> {
    if now.len() % 3 != 0 || v.len() >= NONE as usize - 1 || now.iter().any(|&i| i as usize >= v.len()) {
        return Err("no list of triangles of this page".into());
    }
    let tiles = order::whole(tiles, now.len())?;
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
