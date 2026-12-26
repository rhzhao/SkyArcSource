//! Index streams for a shader that takes normal, material and colour from the
//! FIRST corner of each triangle (the provoking vertex of WGSL `flat`).
//! Standard library only. Vertex bytes, the order of corners and every range
//! stay as they are, without `-order` also that of the triangles.
//!
//! BOUND  The first corner, and all corners of a road: the very same 24 bytes.
//! FREE   The other two: any vertex of the tile at the same place, bit by bit.
//!        With `first-plane` only one with the same normal and material whose
//!        triangle lies in the same plane.
//!
//! No vertex is made or changed. What a corner reads is always a vertex of the
//! page with its own attributes, so there is no second table that could
//! disagree with the vertex, as `source` did in the D04 prototype.
use super::order::{self, Facet, Opt, Tally};
use std::{collections::HashMap, ops::Range};

pub type V = [u32; 6];
const NONE: u32 = u32::MAX;
/// Materials whose colour words run along the face: `road` of the shader.
pub const ROADS: std::ops::RangeInclusive<i8> = 24..=27;

/// Materials 28 and 31 can carry such words too. A page on which they do keeps
/// the shipping shader (`flat` refuses it), none of the 22 pages has one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// Numbers as loaded: shows what the shader alone costs or saves.
    Same,
    /// Equal bytes share a number.
    Weld,
    First,
    /// `First` that borrows neither across a fold nor from another material.
    FirstPlane,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mode {
    pub share: Share,
    /// Then order-safe locality.
    pub order: bool,
    /// Then upload only the vertices that are used, by first use.
    pub pack: bool,
}
impl Mode {
    /// SKY261_C6_KEY: `same`, `weld`, `first` or `first-plane`, then `-order`,
    /// then `-pack`, both optional.
    pub fn parse(s: &str) -> Option<Self> {
        let (s, pack) = s.strip_suffix("-pack").map_or((s, false), |s| (s, true));
        let (s, order) = s.strip_suffix("-order").map_or((s, false), |s| (s, true));
        let share = match s {
            "same" => Share::Same,
            "weld" => Share::Weld,
            "first" => Share::First,
            "first-plane" => Share::FirstPlane,
            _ => return None,
        };
        Some(Self { share, order, pack })
    }
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Report {
    pub triangles: usize,
    pub roads: usize,
    /// No area. Same rules as all others.
    pub slivers: usize,
    /// Corners that read another vertex than loaded, counted before `-order`
    /// moves triangles and lets free corners choose again.
    pub redirected: usize,
    /// Free corners that chose once more after `-order`, in tiles where the
    /// model gets better by it. `order.after` counts them.
    pub again: usize,
    /// Corners that read a vertex with other attributes than their triangle
    /// has. All are free.
    pub borrowed: usize,
    /// Different vertices of each tile, added up. One that two tiles use counts
    /// twice: this is work for the vertex stage, not memory.
    pub used: [usize; 2],
    /// Different vertices of the page. With `-pack` the second is what is
    /// uploaded, without it all of them are.
    pub distinct: [usize; 2],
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
}
/// A queue of the last vertices, so that a free corner can tell what is still
/// at hand from what has to be computed again anyway. A model, as in order.rs.
struct Recent {
    came: Vec<u32>,
    clock: u32,
}
impl Recent {
    const SIZE: u32 = 16;
    fn new(vertices: usize) -> Self {
        Self { came: vec![0; vertices], clock: Self::SIZE }
    }
    fn hot(&self, i: u32) -> bool {
        self.clock - self.came[i as usize] < Self::SIZE
    }
    fn touch(&mut self, i: u32) {
        if !self.hot(i) {
            self.clock += 1;
            self.came[i as usize] = self.clock;
        }
    }
}
/// For each corner the group of corners whose vertices it may read.
fn groups(v: &[V], ix: &[u32], plane: bool) -> (Vec<u32>, usize) {
    let mut n = 0;
    let mut new = || { n += 1; n - 1 };
    let mut out = Vec::with_capacity(ix.len());
    if !plane {
        let mut at: HashMap<[u32; 3], u32> = HashMap::with_capacity(ix.len() / 3);
        out.extend(ix.iter().map(|&i| *at.entry(place(&v[i as usize])).or_insert_with(&mut new)));
        return (out, n as usize);
    }
    let mut at: HashMap<([u32; 3], u32), Vec<(Facet, u32)>> = HashMap::with_capacity(ix.len() / 3);
    for t in ix.chunks_exact(3) {
        let c = [0, 1, 2].map(|k| v[t[k] as usize]);
        let facet = Facet::new(c.map(|v| [place(&v).map(f32::from_bits); 2]));
        for v in &c {
            // Nobody can tell where a sliver looks: it borrows nothing.
            let Some(f) = facet else { out.push(new()); continue };
            let list = at.entry((place(v), v[3])).or_default();
            out.push(match list.iter().find(|(g, _)| g.holds(&f, true)) {
                Some(&(_, id)) => id,
                None => { let id = new(); list.push((f, id)); id }
            });
        }
    }
    (out, n as usize)
}
fn first(v: &[V], ix: &mut [u32], plane: bool, recent: &mut Recent) {
    let (group, n) = groups(v, ix, plane);
    // 1. Every vertex a bound corner needs. No layout can do with fewer.
    let mut bound: HashMap<(V, u32), u32> = HashMap::with_capacity(ix.len() / 3);
    let mut at: Vec<Vec<Choice>> = Vec::new();
    at.resize_with(n, Vec::new);
    let fixed: Vec<bool> = ix.chunks_exact(3).flat_map(|t| { let r = is_road(&v[t[0] as usize]); [true, r, r] }).collect();
    for (k, i) in ix.iter_mut().enumerate().filter(|(k, _)| fixed[*k]) {
        let id = *bound.entry((v[*i as usize], group[k])).or_insert(*i);
        let list = &mut at[group[k] as usize];
        match list.iter_mut().find(|c| c.id == id) {
            Some(c) => c.uses.push(k as u32),
            None => list.push(Choice { uses: vec![k as u32], id, next: 0 }),
        }
        *i = id;
    }
    // 2. Free corners: what is still at hand, the latest first. Else what will
    // be needed next, it has to be computed anyway. Else what came last. A
    // group without any bound corner gets one vertex.
    for k in 0..ix.len() {
        let list = &mut at[group[k] as usize];
        if fixed[k] {
            list.iter_mut().find(|c| c.id == ix[k]).unwrap().next += 1;
        } else {
            if list.is_empty() {
                list.push(Choice { uses: vec![], id: ix[k], next: 0 });
            }
            ix[k] = list.iter().max_by_key(|c| match c.uses.get(c.next) {
                _ if recent.hot(c.id) => (2, recent.came[c.id as usize]),
                Some(n) => (1, NONE - n),
                None => (0, recent.came[c.id as usize]),
            }).unwrap().id;
        }
        recent.touch(ix[k]);
    }
}
/// New indices, and with `-pack` the old number of each vertex.
pub type Made = (Vec<u32>, Option<Vec<u32>>, Report);
/// `tiles`: every range that is ever drawn on its own. Checked before it is
/// returned. An error means: this page keeps the shipping shader and indices.
pub fn stream(v: &[V], now: &[u32], tiles: &[Range<u32>], mode: Mode, threads: usize) -> Result<Made, String> {
    if now.len() % 3 != 0 || v.len() >= NONE as usize {
        return Err("no list of triangles".into());
    }
    let tiles = order::whole(tiles, now.len())?;
    let mut at = 0;
    for r in &tiles {
        // Gaps are never drawn, but nobody checks that later: insist on none.
        if r.start != at {
            return Err(format!("tile range {r:?} leaves a gap"));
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
    let borrow = matches!(mode.share, Share::First | Share::FirstPlane);
    let choose = |ix: &mut [u32]| {
        let mut recent = Recent::new(v.len());
        for r in &tiles {
            // Any tile may be drawn without the one before it: start cold.
            recent.clock += Recent::SIZE;
            first(v, &mut ix[r.start as usize..r.end as usize], mode.share == Share::FirstPlane, &mut recent);
        }
    };
    let mut ix = now.to_vec();
    if borrow {
        choose(&mut ix);
    } else if mode.share == Share::Weld {
        for r in &tiles {
            let part = &mut ix[r.start as usize..r.end as usize];
            let mut ids: HashMap<V, u32> = HashMap::with_capacity(part.len() / 2);
            part.iter_mut().for_each(|i| *i = *ids.entry(v[*i as usize]).or_insert(*i));
        }
    }
    prove(v, now, &ix)?;
    report.redirected = now.iter().zip(&ix).filter(|(a, b)| a != b).count();
    if mode.order {
        let hull = |i: u32| v.get(i as usize).map(|v| [place(v).map(f32::from_bits); 2]);
        let was = ix.clone();
        report.order = order::reorder(&hull, &mut ix, &tiles, Opt::default(), threads)?;
        order::verify(&hull, &was, &ix, &tiles, Opt::default().gap)?;
        if borrow && report.order.changed > 0 {
            // The neighbours are others now: free corners choose once more.
            // Places stay, so the order is as safe as it was.
            // Tile by tile, since any of them may be drawn on its own, and
            // only where neither queue gets worse.
            let mut again = ix.clone();
            choose(&mut again);
            prove(v, &ix, &again)?;
            let mut came = vec![];
            for r in &tiles {
                let r = r.start as usize..r.end as usize;
                let (old, new) = (&mut ix[r.clone()], &again[r]);
                if old == new {
                    continue;
                }
                let [was, is] = [&*old, new].map(|t| [16, 32].map(|k| order::misses(t, k, &mut came, v.len())));
                if is[0] > was[0] || is[1] > was[1] || is == was {
                    continue;
                }
                report.again += old.iter().zip(new).filter(|(a, b)| a != b).count();
                report.order.after = report.order.after + is[0] + is[1] - was[0] - was[1];
                old.copy_from_slice(new);
            }
        }
    }
    // Of the order they are in now. Only free corners read other attributes.
    report.used = [now, &ix].map(|ix| {
        let mut seen = vec![0u32; v.len()];
        tiles.iter().enumerate().map(|(n, r)| ix[r.start as usize..r.end as usize].iter().filter(|&&i| std::mem::replace(&mut seen[i as usize], n as u32 + 1) != n as u32 + 1).count()).sum()
    });
    report.distinct = [now, &ix].map(|ix| {
        let mut seen = vec![false; v.len()];
        ix.iter().filter(|&&i| !std::mem::replace(&mut seen[i as usize], true)).count()
    });
    report.borrowed = ix.chunks_exact(3).flat_map(|t| [(t[0], t[1]), (t[0], t[2])]).filter(|&(a, b)| !is_road(&v[a as usize]) && v[a as usize][3..] != v[b as usize][3..]).count();
    let source = if mode.pack { Some(order::pack(v.len(), &mut ix)?) } else { None };
    Ok((ix, source, report))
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
