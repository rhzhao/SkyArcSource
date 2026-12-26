//! Index streams for a shader that takes normal, material and colour from the
//! FIRST corner of each triangle (the provoking vertex of WGSL `flat`).
//! Standard library only. Vertex bytes, triangle order, the order of corners
//! and every range stay as they are.
//!
//! BOUND  The first corner, and all corners of a road: the very same 24 bytes.
//! FREE   The other two: any vertex of the tile at the same place, bit by bit.
//!
//! No vertex is made or changed. What a corner reads is always a vertex of the
//! page with its own attributes, so there is no second table that could
//! disagree with the vertex, as `source` did in the D04 prototype.
use super::order::{self, Opt, Tally};
use std::{collections::HashMap, ops::Range};

pub type V = [u32; 6];
const NONE: u32 = u32::MAX;
/// Materials whose colour words run along the face: `road` of the shader.
pub const ROADS: std::ops::RangeInclusive<i8> = 24..=27;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Indices as loaded: shows what the shader alone costs or saves.
    Same,
    /// Equal bytes share a number. Same shader.
    Weld,
    First,
    /// `First`, and only the vertices that are used are uploaded.
    FirstPack,
    /// `First`, then order-safe locality.
    FirstOrder,
}
impl Mode {
    pub fn parse(s: &str) -> Option<Self> {
        Some(match s {
            "same" => Self::Same,
            "weld" => Self::Weld,
            "first" => Self::First,
            "first-pack" => Self::FirstPack,
            "first-order" => Self::FirstOrder,
            _ => return None,
        })
    }
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Report {
    pub triangles: usize,
    pub roads: usize,
    /// No area. Same rules as all others.
    pub slivers: usize,
    pub redirected: usize,
    /// Corners that now read a vertex with other attributes. All are free.
    pub borrowed: usize,
    /// Different vertices that the tiles use, before and after.
    pub used: [usize; 2],
    pub order: Tally,
}
fn place(v: &V) -> [u32; 3] {
    [v[0], v[1], v[2]]
}
fn is_road(v: &V) -> bool {
    ROADS.contains(&((v[3] >> 24) as u8 as i8))
}
/// Can the shader draw this triangle from its first corner? For a road, u and
/// v (word 4, low half of word 5) come from every corner, the width does not.
fn flat(c: [&V; 3]) -> Result<bool, &'static str> {
    if is_road(c[0]) {
        if c.iter().any(|v| v[3] != c[0][3] || v[5] >> 16 != c[0][5] >> 16) {
            return Err("a road with several normals, materials or widths");
        }
        return Ok(true);
    }
    if c.iter().any(|v| v[3..] != c[0][3..]) {
        return Err("a face whose attributes are not constant");
    }
    Ok(false)
}
fn corners<'a>(v: &'a [V], t: &[u32]) -> Result<[&'a V; 3], String> {
    match [v.get(t[0] as usize), v.get(t[1] as usize), v.get(t[2] as usize)] {
        [Some(a), Some(b), Some(c)] => Ok([a, b, c]),
        _ => Err("an index outside the page".into()),
    }
}
struct Choice {
    /// Position of each use of this vertex as a bound corner, ascending.
    uses: Vec<u32>,
    id: u32,
    next: usize,
    last: Option<u32>,
}
fn first(v: &[V], ix: &mut [u32]) {
    // 1. Every vertex a bound corner needs. No layout can do with fewer.
    let mut bound: HashMap<V, u32> = HashMap::with_capacity(ix.len() / 3);
    let mut at: HashMap<[u32; 3], Vec<Choice>> = HashMap::with_capacity(ix.len() / 3);
    let fixed: Vec<bool> = ix.chunks_exact(3).flat_map(|t| { let r = is_road(&v[t[0] as usize]); [true, r, r] }).collect();
    for (k, i) in ix.iter_mut().enumerate().filter(|(k, _)| fixed[*k]) {
        let b = v[*i as usize];
        let id = *bound.entry(b).or_insert(*i);
        let list = at.entry(place(&b)).or_default();
        match list.iter_mut().find(|c| c.id == id) {
            Some(c) => c.uses.push(k as u32),
            None => list.push(Choice { uses: vec![k as u32], id, next: 0, last: None }),
        }
        *i = id;
    }
    // 2. Free corners: what was read last at this place, else what will be read
    // next. A place without any bound corner gets one vertex.
    for k in 0..ix.len() {
        let list = at.entry(place(&v[ix[k] as usize])).or_default();
        if fixed[k] {
            let c = list.iter_mut().find(|c| c.id == ix[k]).unwrap();
            c.last = Some(k as u32);
            c.next += 1;
            continue;
        }
        if list.is_empty() {
            list.push(Choice { uses: vec![], id: ix[k], next: 0, last: None });
        }
        let best = list.iter_mut().max_by_key(|c| match (c.last, c.uses.get(c.next)) {
            (Some(l), _) => (2, l),
            (None, Some(n)) => (1, NONE - n),
            (None, None) => (0, 0),
        }).unwrap();
        best.last = Some(k as u32);
        ix[k] = best.id;
    }
}
/// `tiles`: every range that is ever drawn on its own. Checked before it is
/// returned. An error means: this page keeps the shipping shader and indices.
pub fn stream(v: &[V], now: &[u32], tiles: &[Range<u32>], mode: Mode, threads: usize) -> Result<(Vec<u32>, Report), String> {
    if now.len() % 3 != 0 || v.len() >= NONE as usize {
        return Err("no list of triangles".into());
    }
    let mut tiles: Vec<_> = tiles.iter().filter(|r| r.start != r.end).cloned().collect();
    tiles.sort_unstable_by_key(|r| r.start);
    let mut at = 0;
    for r in &tiles {
        // Gaps are never drawn, but nobody checks that later: insist on none.
        if r.start != at || r.end < r.start || r.end % 3 != 0 || r.end as usize > now.len() {
            return Err(format!("tile range {r:?} leaves a gap, overlaps, or holds no whole triangles"));
        }
        at = r.end;
    }
    if at as usize != now.len() {
        return Err("triangles outside every tile".into());
    }
    let mut report = Report { triangles: now.len() / 3, ..Report::default() };
    for (n, t) in now.chunks_exact(3).enumerate() {
        let c = corners(v, t)?;
        report.roads += usize::from(flat(c).map_err(|e| format!("triangle {n}: {e}"))?);
        report.slivers += usize::from(place(c[0]) == place(c[1]) || place(c[1]) == place(c[2]) || place(c[2]) == place(c[0]));
    }
    let mut ix = now.to_vec();
    for r in &tiles {
        let part = &mut ix[r.start as usize..r.end as usize];
        match mode {
            Mode::Same => {}
            Mode::Weld => {
                let mut ids: HashMap<V, u32> = HashMap::with_capacity(part.len() / 2);
                part.iter_mut().for_each(|i| *i = *ids.entry(v[*i as usize]).or_insert(*i));
            }
            Mode::First | Mode::FirstPack | Mode::FirstOrder => first(v, part),
        }
    }
    prove(v, now, &ix)?;
    report.redirected = now.iter().zip(&ix).filter(|(a, b)| a != b).count();
    report.borrowed = now.iter().zip(&ix).filter(|(&a, &b)| v[a as usize] != v[b as usize]).count();
    let used = |ix: &[u32]| {
        let mut seen = vec![0u32; v.len()];
        tiles.iter().enumerate().map(|(n, r)| ix[r.start as usize..r.end as usize].iter().filter(|&&i| std::mem::replace(&mut seen[i as usize], n as u32 + 1) != n as u32 + 1).count()).sum()
    };
    report.used = [used(now), used(&ix)];
    if mode == Mode::FirstOrder {
        let hull = |i: u32| v.get(i as usize).map(|v| [place(v).map(f32::from_bits); 2]);
        let was = ix.clone();
        report.order = order::reorder(&hull, &mut ix, &tiles, Opt::default(), threads)?;
        order::verify(&hull, &was, &ix, &tiles, Opt::default().gap)?;
    }
    Ok((ix, report))
}
/// Numbers in the order of first use, and where each vertex comes from.
/// `old`: the page as loaded, for the same proof on the final numbers.
pub fn pack(v: &[V], old: &[u32], ix: &mut Vec<u32>) -> Result<Vec<u32>, String> {
    let mut new = ix.clone();
    let source = order::renumber(v.len(), &mut new)?;
    let through: Option<Vec<u32>> = new.iter().map(|&i| source.get(i as usize).copied()).collect();
    prove(v, old, &through.ok_or("a number without a vertex")?)?;
    *ix = new;
    Ok(source)
}
/// What the shader reads for each corner, against the page as loaded. Uses the
/// final numbers only.
pub fn prove(v: &[V], old: &[u32], new: &[u32]) -> Result<(), String> {
    if old.len() != new.len() || old.len() % 3 != 0 {
        return Err("another number of corners".into());
    }
    for (n, (a, b)) in old.chunks_exact(3).zip(new.chunks_exact(3)).enumerate() {
        let (a, b) = (corners(v, a)?, corners(v, b)?);
        if (0..3).any(|k| place(a[k]) != place(b[k])) {
            return Err(format!("triangle {n}: another place"));
        }
        // Normal, material, width and colour as the first corner has them.
        if a[0] != b[0] {
            return Err(format!("triangle {n}: another first corner"));
        }
        if is_road(b[0]) && (1..3).any(|k| a[k] != b[k]) {
            return Err(format!("triangle {n}: another road corner"));
        }
    }
    Ok(())
}
