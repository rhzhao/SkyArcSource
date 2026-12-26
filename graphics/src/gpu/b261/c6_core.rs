//! SKY261_C6: clusters of B1, shared vertices and order-safe locality.
//! Standard library only. The search is that of round one: eight tries.
use super::order::{self, Opt, Tally};
use std::ops::Range;

const NONE: u32 = u32::MAX;

/// How far vertices of different faces may become one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// As loaded.
    None,
    /// Equal bytes, and only triangles of one plane that look the same way,
    /// with their sign. No new common corner across a fold.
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
const OPT: Opt = Opt { cache: 16, window: 512, gap: 0.05, free: false, tries: 8 };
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
    if v.len() % STRIDE != 0 || ix.len() % 3 != 0 || nv >= u32::MAX as usize || ix.iter().any(|&i| i as usize >= nv) {
        return Err("not triangles of 24 byte vertices".into());
    }
    if how == Share::None {
        return Ok(ix.to_vec());
    }
    let mut out = ix.to_vec();
    let key = |i: u32| word(v, i);
    if how == Share::Bytes {
        order::share(nv, &mut out, key, |_, _| true);
        return Ok(out);
    }
    let place = |i: u32| xyz(v, i).map(|p| [p, p]);
    let around = order::Around::new(nv, ix, &place);
    order::share(nv, &mut out, key, |a, i| around.fits(a, i, true));
    Ok(out)
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Report {
    pub vertices: [usize; 2],
    /// Bytes of the index source as B1 packs it (B_PACK=1), before and after.
    pub packed: [u64; 2],
    /// Clusters that need fewer bytes for each corner than before.
    pub narrower: usize,
    /// Vertices kept twice, so that no cluster needs wider numbers.
    pub copies: usize,
    pub order: Tally,
    pub swapped: u64,
    /// B1's numbers kept their order, see `keep`.
    pub kept: bool,
}
/// Bytes of a cluster in B1's packed source: `span` is last minus first vertex
/// number. B1 rounds the first one down to four, and a batch moves all numbers,
/// so up to three more may be needed. `spare` 3: holds wherever the page ends
/// up. `spare` 0: no place gives less, for what we compare with.
fn packed(span: u32, spare: u32, corners: usize) -> u64 {
    4 * match span as u64 + spare as u64 {
        0..=0xffff => corners.div_ceil(2),
        0x1_0000..=0x1f_ffff => corners / 3 * 2,
        _ => corners,
    } as u64
}
fn span(ix: &[u32]) -> u32 {
    let (lo, hi) = ix.iter().fold((u32::MAX, 0), |(l, h), &i| (l.min(i), h.max(i)));
    hi.saturating_sub(lo)
}
/// New numbers in the order of use, cluster by cluster. A vertex that is needed
/// again by a cluster far behind gets a second number there, wherever one
/// number would make the cluster wider than `old` had it, and with `buy` also
/// where the copies cost less than the narrower numbers save. Within a cluster every vertex has
/// one number, so what the cache sees of a cluster does not change.
/// Returns the old number of each new vertex, and the first new of each old.
fn number(vertices: usize, old: &[u32], ix: &mut [u32], clusters: &[Range<u32>], buy: bool, report: &mut Report) -> (Vec<u32>, Vec<u32>) {
    let (mut source, mut first, mut last) = (Vec::with_capacity(vertices), vec![NONE; vertices], vec![NONE; vertices]);
    // `mine[v]`: the last cluster that looked at v.
    let mut mine = vec![NONE; vertices];
    let mut held: Vec<u32> = vec![];
    for (n, r) in clusters.iter().enumerate() {
        let r = r.start as usize..r.end as usize;
        let (was, ix) = (packed(span(&old[r.clone()]), 0, r.len()), &mut ix[r]);
        held.clear();
        let mut fresh = 0;
        for &i in ix.iter() {
            if std::mem::replace(&mut mine[i as usize], n as u32) != n as u32 {
                match last[i as usize] {
                    NONE => fresh += 1,
                    at => held.push(at),
                }
            }
        }
        held.sort_unstable();
        // With the k lowest numbers given up: what does the cluster cost?
        let next = source.len() as u32;
        let cost = |k: usize| {
            let new = fresh + k as u32;
            let low = held.get(k).copied().unwrap_or(next);
            let high = if new > 0 { next + new - 1 } else { *held.last().unwrap() };
            packed(high - low, 3, ix.len())
        };
        let mut best = None;
        for k in 0..=held.len() {
            let c = cost(k);
            let all = c + (k * STRIDE) as u64;
            if c <= was && best.is_none_or(|(a, _)| all < a) {
                best = Some((all, k));
            }
            if best.is_some() && !buy || c == packed(0, 0, ix.len()) {
                break;
            }
        }
        // All of them given up: at most three numbers for each triangle, always narrow.
        let k = best.map_or(held.len(), |(_, k)| k);
        let floor = held.get(k).copied().unwrap_or(next);
        report.copies += k;
        for i in ix.iter_mut() {
            let v = *i as usize;
            if last[v] == NONE || last[v] < floor {
                last[v] = source.len() as u32;
                if first[v] == NONE {
                    first[v] = last[v];
                }
                source.push(*i);
            }
            *i = last[v];
        }
        let now = packed(span(ix), 3, ix.len());
        report.narrower += usize::from(now < was);
        report.packed[0] += was;
        report.packed[1] += now;
    }
    (source, first)
}
/// Does B1 need more for a cluster that had `old` for its lowest and highest
/// number and has `new` now, in any of the four places a page can have in a batch?
fn wider(old: [u32; 2], new: [u32; 2]) -> bool {
    let kind = |[lo, hi]: [u32; 2], s: u32| match hi as u64 + s as u64 - ((lo as u64 + s as u64) & !3) {
        0..=0xffff => 0,
        0x1_0000..=0x1f_ffff => 1,
        _ => 2,
    };
    (0..4).any(|s| kind(new, s) > kind(old, s))
}
fn ends(ix: &[u32]) -> [u32; 2] {
    ix.iter().fold([u32::MAX, 0], |[l, h], &i| [l.min(i), h.max(i)])
}
/// The other way: the numbers of B1 keep their order and only close up over
/// what nobody reads any more. A cluster shares with another one where that has
/// a number between its own first and last, and always within itself; its first
/// stays the first. So no number grows, no cluster reaches further, no vertex is
/// there twice for more than B1 had it: this always fits. It finds fewer
/// vertices to share, therefore it comes last.
/// Returns the old number of each new vertex, and the new one of each old
/// that a cluster reads.
fn keep(vertices: usize, old: &[u32], shared: &[u32], ix: &mut [u32], original: Option<&[u32]>, clusters: &[Range<u32>], report: &mut Report) -> Result<(Vec<u32>, Vec<u32>), String> {
    let (mut mine, mut low) = (vec![NONE; vertices], vec![NONE; vertices]);
    let (mut to, mut used) = (vec![NONE; vertices], vec![false; vertices]);
    for (n, r) in clusters.iter().enumerate() {
        let r = r.start as usize..r.end as usize;
        let [lo, hi] = ends(&old[r.clone()]);
        for (&i, &s) in old[r.clone()].iter().zip(&shared[r.clone()]) {
            let s = s as usize;
            low[s] = if std::mem::replace(&mut mine[s], n as u32) == n as u32 { low[s].min(i) } else { i };
        }
        let pick = |s: u32| if low[s as usize] != lo && (lo..=hi).contains(&s) { s } else { low[s as usize] };
        for (&i, &s) in old[r.clone()].iter().zip(&shared[r.clone()]) {
            if to[i as usize] == NONE {
                to[i as usize] = pick(s);
            }
        }
        for i in &mut ix[r] {
            *i = pick(*i);
            used[*i as usize] = true;
        }
    }
    for &i in original.unwrap_or_default() {
        if to[i as usize] == NONE {
            to[i as usize] = i;
            used[i as usize] = true;
        }
    }
    // B1 rounds the lowest number of a cluster down to four. One that only just
    // fits could need more after a gap of one, two or three before it. Then only
    // gaps of whole fours go: every number keeps its place in its four.
    for four in [1, 4] {
        let (mut source, mut rank) = (vec![], vec![NONE; vertices]);
        for v in 0..vertices {
            let (a, b) = (v / four * four, (v / four * four + four).min(vertices));
            if used[a..b].contains(&true) {
                rank[v] = source.len() as u32;
                source.push(v as u32);
            }
        }
        let now: Vec<_> = clusters.iter().map(|r| ends(&ix[r.start as usize..r.end as usize]).map(|i| rank[i as usize])).collect();
        let was = |r: &Range<u32>| ends(&old[r.start as usize..r.end as usize]);
        if clusters.iter().zip(&now).any(|(r, &now)| now[0] > was(r)[0] || wider(was(r), now)) {
            continue;
        }
        for (r, now) in clusters.iter().zip(now) {
            let bytes = [was(r), now].map(|e| packed(e[1] - e[0], 0, r.len()));
            report.narrower += usize::from(bytes[1] < bytes[0]);
            report.packed[0] += bytes[0];
            report.packed[1] += bytes[1];
        }
        ix.iter_mut().for_each(|i| *i = rank[*i as usize]);
        to.iter_mut().filter(|t| **t != NONE).for_each(|t| *t = rank[*t as usize]);
        return Ok((source, to));
    }
    Err("a cluster would reach further".into())
}
pub struct Made {
    pub vertices: Vec<u8>,
    pub indices: Vec<u32>,
    pub original: Option<Vec<u32>>,
}
#[cfg(test)]
pub fn overlay(vertices: &[u8], indices: &[u32], original: Option<&[u32]>, clusters: &[Range<u32>], mode: Mode, threads: usize) -> Result<(Made, Report), String> {
    overlay_at(0, vertices, indices, original, clusters, mode, threads)
}
/// Vertices and indices of one page of clusters. `clusters`: index ranges, one
/// behind the other and without a gap, as B1 checks them.
/// `original`: the index stream of the page as Dev draws it in the shadow, the
/// mirror and wherever clusters stand back, if B1 lets it use the same vertices
/// (B_MEMORY=share). It has no say in what the clusters share. Its corners stay
/// where they are and read a vertex with the same 24 bytes.
/// The input is only read. Everything is checked before it is returned.
/// `before`: how many vertices may stand before this page in its batch.
pub fn overlay_at(before: usize, vertices: &[u8], indices: &[u32], original: Option<&[u32]>, clusters: &[Range<u32>], mode: Mode, threads: usize) -> Result<(Made, Report), String> {
    let mut at = 0;
    for r in clusters {
        if r.start != at || r.end <= at || r.end % 3 != 0 || r.end as usize > indices.len() {
            return Err(format!("cluster {r:?} does not follow the one before it"));
        }
        at = r.end;
    }
    let nv = vertices.len() / STRIDE;
    if at as usize != indices.len() || original.is_some_and(|o| o.len() % 3 != 0 || o.iter().any(|&i| i as usize >= nv)) {
        return Err("corners outside of every cluster, or an original stream of another page".into());
    }
    let shared = share(vertices, indices, mode.share)?;
    // Every corner reads the same 24 bytes as before.
    if indices.iter().zip(&shared).any(|(&a, &b)| word(vertices, a) != word(vertices, b)) {
        return Err("a corner would read other bytes".into());
    }
    let mut report = Report { vertices: [nv, 0], ..Report::default() };
    let mut ix = shared.clone();
    if mode.order {
        let place = |i: u32| xyz(vertices, i).map(|p| [p, p]);
        report.order = order::reorder(&place, &mut ix, clusters, OPT, threads)?;
        report.swapped = order::verify(&place, &shared, &ix, clusters, OPT.gap)?;
    }
    if mode.share == Share::None {
        // Nothing is joined, so no number changes: the widths of the clusters,
        // the vertices and the original stream are those of B1.
        report.vertices[1] = nv;
        let bytes = clusters.iter().map(|r| packed(span(&ix[r.start as usize..r.end as usize]), 0, r.len())).sum();
        report.packed = [bytes; 2];
        return Ok((Made { vertices: vertices.to_vec(), indices: ix, original: original.map(<[u32]>::to_vec) }, report));
    }
    let was = ix.clone();
    let blank = report;
    // Vertices that only the original stream uses come behind all others. They
    // take their room from the copies (OT4).
    let tail = original.map_or(0, |o| {
        let mut used = vec![false; nv];
        indices.iter().for_each(|&i| used[i as usize] = true);
        o.iter().filter(|&&i| !std::mem::replace(&mut used[i as usize], true)).count()
    });
    // From 2^24 on B1 cannot pack a cluster any more. Another order of the
    // vertices could take one across that had been before it (CE-CN9-2).
    let far = before as u64 + nv as u64 > 1 << 24;
    let mut made = None;
    for buy in [true, false] {
        if far || made.is_some() {
            break;
        }
        (ix, report) = (was.clone(), blank);
        let (source, first) = number(nv, indices, &mut ix, clusters, buy, &mut report);
        if source.len() + tail <= nv && report.packed[1] <= report.packed[0] {
            // Old vertices whose corners in the clusters were joined follow them.
            let mut to = vec![NONE; nv];
            for (&i, &s) in indices.iter().zip(&shared) {
                if to[i as usize] == NONE {
                    to[i as usize] = first[s as usize];
                }
            }
            made = Some((source, to));
        }
    }
    let (mut source, mut to) = match made {
        Some(made) => made,
        // B1 itself shares between clusters far apart, and there is no room for
        // the copies (CE-CN9-1).
        None => {
            (ix, report) = (was.clone(), Report { kept: true, ..blank });
            keep(nv, indices, &shared, &mut ix, original, clusters, &mut report)?
        }
    };
    let original = original.map(|o| {
        // What no cluster uses keeps a vertex of its own, behind all others.
        o.iter().map(|&i| {
            let n = &mut to[i as usize];
            if *n == NONE {
                *n = source.len() as u32;
                source.push(i);
            }
            *n
        }).collect::<Vec<_>>()
    }).zip(Some(original.unwrap_or_default()));
    let mut out = Vec::with_capacity(source.len() * STRIDE);
    for &s in &source {
        out.extend_from_slice(&vertices[s as usize * STRIDE..(s as usize + 1) * STRIDE]);
    }
    let same = |a: &[u32], b: &[u32]| a.len() == b.len() && a.iter().zip(b).all(|(&a, &b)| word(vertices, a).is_some_and(|a| Some(a) == word(&out, b)));
    if !same(&was, &ix) || original.as_ref().is_some_and(|(n, o)| !same(o, n)) {
        return Err("numbers and vertices disagree".into());
    }
    report.vertices[1] = source.len();
    if source.len() > nv || report.packed[1] > report.packed[0] {
        return Err(format!("the page would grow: {report:?}"));
    }
    Ok((Made { vertices: out, indices: ix, original: original.map(|(n, _)| n) }, report))
}
