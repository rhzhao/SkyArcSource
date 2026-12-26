//! Restore whole source window sets, optionally backed by R2 groups, across page-00
//! distance boundaries. Original index *slots* are reused in original order.
//! Optional compact index-only stream, no repeated triangles and no new vertices.
use super::{w, Geometry, Mesh, Renderer, Tile};
use glam::{Mat4, Vec3};
use std::{collections::HashMap, ops::Range};

const MAX: usize = 8192;
// Outside all valid indices. Statically held pieces never enter the projected mask.
const HELD: usize = MAX;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Windows {
    Off,
    Glass,
    Coat,
    Frame,
    Bounded,
    Anchored,
}
impl Windows {
    fn parse(v: &str) -> Option<Self> {
        match v {
            "" | "0" | "off" => Some(Self::Off),
            "glass" => Some(Self::Glass),
            "coat" => Some(Self::Coat),
            "frame" => Some(Self::Frame),
            "bounded" => Some(Self::Bounded),
            "anchored" => Some(Self::Anchored),
            _ => None,
        }
    }
    fn glass(self, k: f32) -> bool {
        self != Self::Off && matches!(k, 32. | 32.25 | 37. | 37.25 | 49. | 59. | 63.)
    }
    fn coated(self) -> bool {
        matches!(self, Self::Coat | Self::Frame)
    }
    fn backing(self, k: f32) -> bool {
        self == Self::Frame && matches!(k, 33. | 34. | 35.)
            || self.coated()
                && (Mode::Blocks.shell(k) || matches!(k, 0. | 38. | 39. | 40. | 41. | 42. | 64.))
    }
}
const SHORT: f32 = 2500.;
const PAD: Vec3 = Vec3::new(2.4, 2.5, 2.4);
const CELL: f32 = 32.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Marked,
    Blocks,
    Town,
}

impl Mode {
    fn parse(s: &str) -> Option<Self> {
        match s {
            "marked" => Some(Self::Marked),
            "blocks" => Some(Self::Blocks),
            "town" => Some(Self::Town),
            _ => None,
        }
    }
    fn shell(self, k: f32) -> bool {
        matches!(
            k,
            1.25 | 2.25 | 3.25 | 4.25 | 5.25 | 1.375 | 2.375 | 3.375 | 4.375 | 5.375
        ) || (self != Self::Marked && matches!(k, 1. | 2. | 3. | 4. | 5.))
            || (self == Self::Town && matches!(k, 43. | 44.))
    }
}
// A window-only draw split into raw slots can generate tens of thousands
// of extra submissions. In a non-packed R2 experiment preserve R2 as-is.
fn supported(mode: Option<Mode>, windows: Windows, packed: bool) -> Option<Windows> {
    let use_windows = if packed { windows } else { Windows::Off };
    (mode.is_some() || use_windows != Windows::Off).then_some(use_windows)
}
// Decide against the scopes used by the actual upload and main loop. The
// mixed survey uses original vertex IDs and base_vertex=0. District-only
// renumbering and district-only B/C6 cuts do not touch its buffers.
#[derive(Default, Debug)]
struct Routing {
    blocked: Vec<String>,
    districts: Vec<String>,
    slots: Option<String>,
}
fn route(mut option: impl FnMut(&str) -> Option<String>) -> Routing {
    let mut out = Routing::default();
    let b = option("SKY261_B").unwrap_or_default();
    let b_on = b == "1"
        || b.strip_prefix('g')
            .or_else(|| b.strip_prefix('c'))
            .and_then(|x| x.parse::<f32>().ok())
            .is_some_and(|t| t == 0. || (0.001..=10000.).contains(&t));
    let base = b_on && matches!(option("SKY261_B_BASE").as_deref(), Some("1" | "only"));
    for key in [
        "SKY261_A",
        "SKY261_A1",
        "SKY261_A2",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_D2",
        "SKY261_B_BASE",
        "SKY261_B_MEMORY",
        "SKY261_C",
        "SKY261_C_SURVEY",
        "SKY261_C4",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_B6",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
    ] {
        let Some(raw) = option(key) else {
            continue;
        };
        let lower = raw.trim().to_ascii_lowercase();
        let v = lower.as_str();
        if matches!(v, "" | "off" | "0" | "false" | "base") {
            continue;
        }
        let head = v.split(':').next().unwrap_or("");
        let label = format!("{key}={raw}");
        let changes_base = head.ends_with("_all")
            || head.ends_with("-all")
            || head.contains("survey")
            || head == "all";
        let block = match key {
            "SKY261_A" | "SKY261_A1" => matches!(v, "glass" | "frame" | "skin" | "full"),
            "SKY261_A2" => matches!(v, "1" | "finish" | "lit" | "smooth" | "warm" | "ordinary"),
            "SKY261_A5" => matches!(
                v,
                "1" | "chunk"
                    | "chunk_tight"
                    | "facade"
                    | "facade_framed"
                    | "null"
                    | "fault_invert"
            ),
            "SKY261_A6" | "SKY261_A6R2" => matches!(
                v.split('+').next(),
                Some("glass" | "skin" | "pane" | "group" | "wide")
            ),
            "SKY261_D2" => matches!(v, "1" | "roof" | "small"),
            "SKY261_B_BASE" => base,
            "SKY261_C_SURVEY" if matches!(v, "d04" | "plane" | "plane_strict" | "near") => {
                out.slots = Some(label);
                continue;
            }
            "SKY261_C_SURVEY" => true,
            // C6 on cluster data and B1 shared vertices are incompatible
            // only if the B base span itself is used.
            "SKY261_B_MEMORY" | "SKY261_C6" | "SKY261_C6_B6" => {
                if !b_on {
                    continue;
                }
                if base || changes_base {
                    true
                } else {
                    out.districts.push(label);
                    continue;
                }
            }
            // C1 compact, C4(IO), C5 without _all and C6 page/key
            // explicitly guard on facade=true. 00 is always facade=false.
            "SKY261_C" | "SKY261_C4" | "SKY261_C4_IO" | "SKY261_C5" | "SKY261_C6_PAGE"
            | "SKY261_C6_KEY" => {
                if changes_base {
                    true
                } else {
                    out.districts.push(label);
                    continue;
                }
            }
            _ => false,
        };
        if block {
            out.blocked.push(label);
        }
    }
    out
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
fn finite(p: Vec3) -> bool {
    p.is_finite() && p.abs().max_element() < 65536.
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
    review:Option<review::Index>,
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
        Some(Self { bins, bounds, review:None })
    }
    fn make_for(shells:&[Bounds],revised:bool)->Option<Self> {
        if revised {review::Index::make(shells)} else {Self::make(shells)}
    }
    fn contains(&self,p:Vec3)->bool{
        self.bins.contains_key(&cell(p)) || self.review.as_ref().is_some_and(|r|r.contains(p))
    }
    fn owner(&self, p: [Vec3; 3]) -> Option<usize> {
        if let Some(r)=&self.review {return r.owner(&self.bins,p);}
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

struct Piece {
    id: usize,
    ix: Range<u32>,
    coat: bool,
    zero: u32,
}
// A held strip is recorded once per tile in compact mode even if many
// disjoint source slots were needed. Preserve the slot path for C1.
fn append(pieces: &mut Vec<Piece>, base: usize, p: Piece) {
    if pieces.len() > base {
        if let Some(prev) = pieces.last_mut() {
            if prev.id == p.id && prev.coat == p.coat && prev.ix.end == p.ix.start {
                prev.ix.end = p.ix.end;
                prev.zero += p.zero;
                return;
            }
        }
    }
    pieces.push(p);
}
struct Volume {
    c: Vec3,
    r2: f32,
}
#[derive(Clone, Debug)]
struct Layout {
    vbytes: u64,
    n: u32,
    casters: Range<u32>,
}
impl Layout {
    fn agrees(
        &self,
        vbytes: u64,
        ibytes: u64,
        n: u32,
        u32_indices: bool,
        casters: &Range<u32>,
    ) -> bool {
        self.vbytes == vbytes
            && u32_indices
            && self.n == n
            && ibytes == n as u64 * 4
            && &self.casters == casters
    }
}
pub(super) struct Plan {
    bounded:bool,
    revised:bool,
    factors:Vec<Vec3>,
    layout: Layout,
    volumes: Vec<Volume>,
    compact: Option<w::Buffer>,
    offsets: Vec<usize>,
    pieces: Vec<Piece>,
    packed_offsets: Vec<usize>,
    packed_pieces: Vec<Piece>,
    // A held glass plane can itself be the only near piece of a distant
    // R2 owner. Keep its ownership separately from the compacted stream.
    force: Vec<(usize, usize)>,
    min: f32,
    #[cfg(all(test, target_os = "macos"))]
    log: bool,
}
impl Plan {
    // Last ownership check after upload and B1 publication, before exposing
    // any draw. Reads only immutable buffer descriptors, never GPU contents.
    pub(super) fn publish(self, places: &[Geometry]) -> Option<Self> {
        let ok = places.first().is_some_and(|p| {
            !p.facade
                && self.layout.agrees(
                    p.v.size(),
                    p.i.size(),
                    p.len,
                    p.index_format == w::IndexFormat::Uint32,
                    &p.casters,
                )
        });
        if ok {
            Some(self)
        } else {
            eprintln!(
                "[HOUSE] SKY261_HOUSE / SKY261_WINDOW off, page-00 vertex/index layout changed"
            );
            None
        }
    }
    pub(super) fn new(d: &w::Device, m: &Mesh, flight: bool) -> Option<Self> {
        if !flight || cfg!(feature = "survey143") || !cfg!(target_os = "macos") {
            return None;
        }
        let request=std::env::var("SKY261_HOUSE");
        let meter=request.as_deref().is_ok_and(|s|s.starts_with("meter-"));
        let mode = match request.as_deref() {
            Err(_) | Ok("" | "0" | "off") => None,
            Ok(s) => Some(Mode::parse(s.strip_prefix("meter-").unwrap_or(s))?),
        };
        let windows = Windows::parse(&std::env::var("SKY261_WINDOW").unwrap_or_default())?;
        if mode.is_none() && windows == Windows::Off {
            return None;
        }
        let routing = route(|k| std::env::var(k).ok());
        if !routing.blocked.is_empty() {
            eprintln!("[HOUSE] SKY261_HOUSE / SKY261_WINDOW off, conflicting main-view or page-00 options {}",routing.blocked.join(", "));
            return None;
        }
        let min = match std::env::var("SKY261_HOUSE_MIN") {
            Ok(v) => v.parse::<f32>().ok()?,
            Err(_) => 12.,
        };
        let pack = match std::env::var("SKY261_HOUSE_PACK").as_deref() {
            Ok("0") => false,
            Ok("1") | Err(_) => true,
            _ => return None,
        };
        if meter && windows!=Windows::Off {
            eprintln!("[HOUSE] meter-* and WINDOW are separate experiments");
            return None;
        }
        let remapped = routing.slots.is_some();
        if windows != Windows::Off && (!pack || remapped) {
            let mut why = routing.slots.into_iter().collect::<Vec<_>>();
            if !pack {
                why.push("SKY261_HOUSE_PACK=0".into());
            }
            eprintln!("[HOUSE] SKY261_WINDOW off, compact indices required, conflicting options {}, SKY261_HOUSE={mode:?}", why.join(", "));
        }
        #[cfg(all(test, target_os = "macos"))]
        if !routing.districts.is_empty() && std::env::var("SKY261_HOUSE_LOG").as_deref() == Ok("1")
        {
            eprintln!(
                "[HOUSE] page-00 independent of district options {}",
                routing.districts.join(", ")
            );
        }
        let windows = supported(mode, windows, pack && !remapped)?;
        let mut plan = if matches!(windows,Windows::Bounded|Windows::Anchored) {
            if mode.is_some() {
                eprintln!("[HOUSE] SKY261_WINDOW=bounded owns grouping, unset SKY261_HOUSE");
                return None;
            }
            if windows==Windows::Anchored {bound261::assemble(m,min,true)?} else {bound261::build(m,min)?}
        } else {Self::compose_kind(m, mode, windows, min, meter)?};
        if pack && !remapped {
            if let Some(ix) = plan.packed_indices(m, d.limits().max_buffer_size) {
                #[cfg(all(test, target_os = "macos"))]
                if plan.log {
                    eprintln!("HOUSE packed index_bytes={}", ix.len() * 4);
                }
                plan.compact = Some(super::array(
                    d,
                    "Arc07 building facade indices",
                    &ix,
                    w::BufferUsages::INDEX,
                ));
                // Packed path never needs the source-slot schedule again.
                plan.pieces = Vec::new();
                plan.offsets = Vec::new();
            } else if windows != Windows::Off {
                eprintln!("[HOUSE] SKY261_HOUSE / SKY261_WINDOW off, compact buffer unavailable");
                return None;
            }
        }
        Some(plan)
    }
    fn packed_indices(&mut self, m: &Mesh, limit: u64) -> Option<Vec<u32>> {
        let n = self
            .pieces
            .iter()
            .filter(|p| p.id == HELD || self.volumes[p.id].r2 > 0.)
            .map(|p| p.ix.len())
            .sum::<usize>();
        if n == 0 || n > u32::MAX as usize || n as u64 * 4 > limit {
            return None;
        }
        let mut ix = Vec::new();
        ix.try_reserve_exact(n).ok()?;
        let mut offsets = Vec::with_capacity(self.offsets.len());
        let mut compact = Vec::new();
        for tile in self.offsets.windows(2) {
            let base = compact.len();
            offsets.push(base);
            for p in &self.pieces[tile[0]..tile[1]] {
                if p.id == HELD || self.volumes[p.id].r2 > 0. {
                    let start = ix.len() as u32;
                    ix.extend_from_slice(m.indices.get(p.ix.start as usize..p.ix.end as usize)?);
                    append(
                        &mut compact,
                        base,
                        Piece {
                            id: p.id,
                            ix: start..ix.len() as u32,
                            zero: p.zero,
                            coat: false,
                        },
                    );
                }
            }
        }
        offsets.push(compact.len());
        self.packed_pieces = compact;
        self.packed_offsets = offsets;
        Some(ix)
    }
    #[cfg(test)]
    fn build(m: &Mesh, mode: Mode, min: f32) -> Option<Self> {
        Self::compose(m, Some(mode), Windows::Off, min)
    }
    fn compose(m: &Mesh, mode: Option<Mode>, windows: Windows, min: f32) -> Option<Self> {
        Self::compose_kind(m,mode,windows,min,false)
    }
    fn compose_kind(m:&Mesh,mode:Option<Mode>,windows:Windows,min:f32,revised:bool)->Option<Self>{
        if mode.is_none() && windows == Windows::Off {
            return None;
        }
        if !(1.0..=120.).contains(&min)
            || !m.tiles.is_empty()
            || m.atlas.is_none()
            || m.casters.is_empty()
            || m.indices.len() > u32::MAX as usize
            || m.casters.end as usize > m.indices.len()
        {
            return None;
        }
        let mut end = 0;
        for t in &m.scenery {
            if t.far.start < end
                || t.far.start >= t.far.end
                || t.far.end as usize > m.indices.len()
                || t.far.start % 3 != 0
                || t.far.end % 3 != 0
                || !t.center.is_finite()
                || !t.radius.is_finite()
                || t.radius <= 0.
                || !(matches!(t.reach, 2500. | 5000. | 10000.) || t.reach == f32::INFINITY)
            {
                return None;
            }
            end = t.far.end;
        }
        let shells = match mode {
            Some(modes) => buildings(m, modes)?,
            None if windows.coated() => buildings(m, Mode::Marked)?,
            None => Vec::new(),
        };
        let space = Footprints::make_for(&shells,revised)?;
        let mut pieces = Vec::<Piece>::new();
        let mut offsets = Vec::with_capacity(m.scenery.len() + 1);
        let mut evidence = vec![0f32; shells.len()];
        let mut panes = vec![false; shells.len()];
        let mut force = Vec::new();
        let mut last = vec![usize::MAX; shells.len()];

        for t in &m.scenery {
            let base = pieces.len();
            offsets.push(base);
            if !t.reach.is_finite()
                || !m.casters.contains(&t.far.start)
                || t.far.end > m.casters.end
            {
                continue;
            }
            for (j, tri) in m.indices[t.far.start as usize..t.far.end as usize]
                .chunks_exact(3)
                .enumerate()
            {
                let a = m.vertices.get(tri[0] as usize)?;
                let k = a.paint[3];
                if a.part != 3.5
                    || !k.is_finite()
                    || (24.0..=31.).contains(&k)
                    || matches!(k, 46. | 48. | 50. | 51. | 52. | 65. | 66. | 67.)
                {
                    continue;
                }
                let p0 = Vec3::from(a.p);
                let pane = windows.glass(k);
                let backing = windows.backing(k);
                // Glass-only mode needs neither a spatial index nor a group pass.
                if !pane && ((mode.is_none() && !backing) || !space.contains(p0)) {
                    continue;
                }
                let b = m.vertices.get(tri[1] as usize)?;
                let c = m.vertices.get(tri[2] as usize)?;
                if b.part != 3.5 || c.part != 3.5 || b.paint[3] != k || c.paint[3] != k {
                    continue;
                }
                let p = [p0, Vec3::from(b.p), Vec3::from(c.p)];
                if !p.iter().copied().all(finite) {
                    return None;
                }
                let owner = if shells.is_empty() {
                    None
                } else {
                    space.owner(p)
                };
                let at = t.far.start + j as u32 * 3;
                if pane {
                    append(
                        &mut pieces,
                        base,
                        Piece {
                            id: HELD,
                            ix: at..at + 3,
                            coat: false,
                            zero: 0,
                        },
                    );
                }
                let Some(id) = owner else {
                    continue;
                };
                panes[id] |= pane;
                if mode.is_some() && t.reach == SHORT && last[id] != offsets.len() - 1 {
                    last[id] = offsets.len() - 1;
                    force.push((last[id], id));
                }
                // Require actual short-range vertical facade surface on the
                // building, including untagged k=0 wall planes. No winding test.
                if t.reach == SHORT
                    && (matches!(k, 0. | 32. | 32.25 | 37. | 37.25 | 49. | 59. | 63. | 64.)
                        || (38.0..=45.).contains(&k))
                {
                    let n = (p[1] - p[0]).cross(p[2] - p[0]);
                    if n.y * n.y < 0.58 * 0.58 * n.length_squared() {
                        evidence[id] += n.length() * 0.5;
                    }
                }
                if !pane {
                    append(
                        &mut pieces,
                        base,
                        Piece {
                            id,
                            ix: at..at + 3,
                            coat: backing,
                            zero: u32::from(k == 0.),
                        },
                    );
                }
            }
        }
        offsets.push(pieces.len());
        let volumes: Vec<_> = space
            .bounds
            .iter()
            .enumerate()
            .map(|(i, b)| Volume {
                c: b.center(),
                r2: if evidence[i] >= 4. {
                    if revised {review::safe_radius(shells[i])} else {0.25 * b.size().length_squared()}
                } else {
                    0.
                },
            })
            .collect();
        // Freeze backing as one group only where the source actually has a
        // window. No new clock, distance, heading or exposure transition.
        let mut held = 0;
        for p in &mut pieces {
            if p.coat && panes[p.id] && volumes[p.id].r2 > 0. {
                p.id = HELD;
            }
            if p.id == HELD {
                held += p.ix.len() / 3;
            }
        }
        if held == 0 && (mode.is_none() || volumes.iter().all(|b| b.r2 <= 0.)) {
            return None;
        }
        let volumes = if mode.is_none() {
            // Orphan coating beside a non-window shell never becomes active.
            if windows.coated() {
                let mut src = 0;
                let mut dst = 0;
                for at in &mut offsets {
                    dst += pieces[src..*at].iter().filter(|p| p.id == HELD).count();
                    src = *at;
                    *at = dst;
                }
                pieces.retain(|p| p.id == HELD);
            }
            vec![]
        } else {
            volumes
        };
        #[cfg(all(test, target_os = "macos"))]
        let log = std::env::var("SKY261_HOUSE_LOG").as_deref() == Ok("1");
        #[cfg(all(test, target_os = "macos"))]
        if log {
            eprintln!("HOUSE build mode={mode:?} windows={windows:?} held={held} min={min} boxes={} qualified={} pieces={} geo_k0={} extra_vertices=0",
            volumes.len(),volumes.iter().filter(|g|g.r2>0.).count(),pieces.len(),pieces.iter().map(|p|p.zero).sum::<u32>());
        }
        Some(Self {
            bounded:false,
            revised,
            factors:if revised && mode.is_some() {shells.iter().copied().map(review::factors).collect()} else {Vec::new()},
            layout: Layout {
                vbytes: m.vertices.len() as u64 * super::SURVEY_STRIDE,
                n: m.indices.len() as u32,
                casters: m.casters.clone(),
            },
            volumes,
            offsets,
            pieces,
            packed_pieces: Vec::new(),
            packed_offsets: Vec::new(),
            force,
            min,
            compact: None,
            #[cfg(all(test, target_os = "macos"))]
            log,
        })
    }

    /// Compare the centered angular diameter of a bounding sphere against
    /// the actual focal length in render samples. Camera yaw alone cannot
    /// change membership. A near original owner always wins this comparison.
    fn mask(
        &self,
        tiles: &[Tile],
        eye: Vec3,
        focal: f32,
        near: impl Fn(&Tile) -> bool,
    ) -> [u64; MAX / 64] {
        self.mask_pose(tiles,eye,Vec3::ZERO,focal,near)
    }
    fn mask_pose(&self,tiles:&[Tile],origin:Vec3,offset:Vec3,focal:f32,near:impl Fn(&Tile)->bool)->[u64;MAX/64] {
        let eye=origin+offset;
        let mut active = [0; MAX / 64];
        if self.volumes.is_empty() {
            return active;
        }
        let scale = if self.bounded {1.} else {1. + (2. * focal / self.min).powi(2)};
        for (id, b) in self.volumes.iter().enumerate() {
            let on=if self.revised {
                let delta=b.c-origin-offset;
                if self.bounded {b.r2>0. && delta.length_squared()<=b.r2}
                else {review::measured(b,delta,self.factors[id],focal,self.min)}
            } else {b.r2>0. && eye.distance_squared(b.c)<=scale*b.r2};
            if on {
                active[id / 64] |= 1u64 << (id % 64);
            }
        }
        let mut tile = usize::MAX;
        let mut close = false;
        for &(i, id) in &self.force {
            if i != tile {
                tile = i;
                close = near(&tiles[i]);
            }
            if close && self.volumes[id].r2 > 0. && (!self.revised || review::can_force(&self.volumes[id],self.volumes[id].c-origin-offset)) {
                active[id / 64] |= 1u64 << (id % 64);
            }
        }
        active
    }

    fn runs(
        &self,
        packed: bool,
        tiles: &[Tile],
        pure35: &[bool],
        active: &[u64; MAX / 64],
        in_view: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        mut submit: impl FnMut(bool, bool, Range<u32>),
    ) -> Metrics {
        let (pieces, offsets) = if packed {
            (&self.packed_pieces, &self.packed_offsets)
        } else {
            (&self.pieces, &self.offsets)
        };
        let mut current: Option<(bool, bool, Range<u32>)> = None;
        let mut metrics = Metrics::default();
        let mut accept = |pure: bool, range: Range<u32>, extra: bool, zero: u32| {
            let compact = packed && extra;
            metrics.add_zero += zero;
            metrics.count += range.len() as u64;
            if extra {
                metrics.add += range.len() as u64;
            }
            if let Some((source, all, ix)) = &mut current {
                if compact == *source && ix.end == range.start {
                    ix.end = range.end;
                    *all &= pure;
                    return;
                }
            }
            if let Some((source, all, ix)) = current.replace((compact, pure, range)) {
                submit(source, all, ix);
                metrics.draws += 1;
            }
        };
        for (i, t) in tiles.iter().enumerate() {
            if !in_view(t) {
                continue;
            }
            let pure = pure35[i];
            if near(t) {
                accept(pure, t.far.clone(), false, 0);
            } else {
                for piece in &pieces[offsets[i]..offsets[i + 1]] {
                    if piece.id == HELD || active[piece.id / 64] & (1u64 << (piece.id % 64)) != 0 {
                        accept(self.revised || self.bounded || pure, piece.ix.clone(), true, piece.zero);
                    }
                }
            }
        }
        if let Some((source, all, ix)) = current {
            submit(source, all, ix);
            metrics.draws += 1;
        }
        metrics
    }

    pub(super) fn draw(
        &self,
        renderer: &Renderer,
        page: &Geometry,
        p: &mut w::RenderPass,
        vp: Mat4,
        origin: Vec3, offset:Vec3,
        in_view: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        _time: f32,
    ) -> Option<u64> {
        let eye=origin+offset;
        if page.facade
            || !std::ptr::eq(page, renderer.places.first()?)
            || page.pure35.len() != page.scenery.len()
            || (if self.compact.is_some() {
                self.packed_offsets.len()
            } else {
                self.offsets.len()
            }) != page.scenery.len() + 1
            || !eye.is_finite()
            || !vp.is_finite()
            || renderer.dim.contains(&0)
        {
            return None;
        }
        let rows = vp.transpose();
        let fx = 0.5 * renderer.dim[0] as f32 * rows.x_axis.truncate().length();
        let fy = 0.5 * renderer.dim[1] as f32 * rows.y_axis.truncate().length();
        let focal = if self.revised {review::focal(vp,renderer.dim)?} else {fx.max(fy)};
        if !focal.is_finite()
            || focal <= 0.
            || (!self.revised && (rows.w_axis.truncate().length_squared() - 1.).abs() > 1e-3)
        {
            return None;
        }
        let mask = self.mask_pose(&page.scenery, origin,offset,focal,&near);
        let mut bound = false;
        let mut packed_bound = false;
        let counters = self.runs(
            self.compact.is_some(),
            &page.scenery,
            &page.pure35,
            &mask,
            in_view,
            near,
            |packed, pure, ix| {
                if packed_bound != packed {
                    if packed {
                        p.set_index_buffer(
                            self.compact.as_ref().unwrap().slice(..),
                            w::IndexFormat::Uint32,
                        );
                    } else {
                        p.set_index_buffer(page.i.slice(..), page.index_format);
                    }
                    packed_bound = packed;
                }
                if let Some(fast) = &renderer.city_pure35 {
                    if pure != bound {
                        p.set_pipeline(if pure {
                            &fast.main
                        } else {
                            &renderer.city[0].main
                        });
                        bound = pure;
                    }
                }
                p.draw_indexed(ix, 0, 0..1);
            },
        );
        #[cfg(all(test, target_os = "macos"))]
        if self.log {
            eprintln!("HOUSE main t={_time:.6} base_tri={} add_tri={} add_k0={} draws={} groups={} focal={focal:.2} packed={}",
            (counters.count-counters.add)/3,counters.add/3,counters.add_zero,counters.draws,mask.iter().map(|x|x.count_ones()).sum::<u32>(), self.compact.is_some());
        }
        Some(counters.count)
    }
}
#[derive(Default)]
struct Metrics {
    count: u64,
    add: u64,
    add_zero: u32,
    draws: u32,
}

mod bound261 {
//! Optional window extension to the next native distance band.
//! The unchanged R3 Frame plan selects all marked-only microdetails.
//! Only 2500 m source slots are extended. No new 5/10 km geometry is
//! duplicated, and original visibility always has priority.
use super::*;
const NEXT: f32 = 5000.;
fn include(slot: &mut Option<Bounds>, b: Bounds) {
    if let Some(full) = slot {
        full.include(b);
    } else {
        *slot = Some(b);
    }
}
fn band(c: Vec3, r: f32) -> Volume {
    // Conservative distance to the farthest point in the padded group.
    // Wrap all of the group into the eligibility radius, never its centre alone.
    let d = (NEXT - r - 0.25).max(0.);
    Volume { c, r2: d * d }
}
fn extra(k: f32) -> bool {
    Mode::Blocks.shell(k) || matches!(k, 38. | 39. | 40. | 41. | 42. | 43. | 44. | 45. | 64.)
}
pub(super) fn build(m: &Mesh, min: f32) -> Option<Plan> {
    assemble(m,min,false)
}
pub(super) fn assemble(m:&Mesh,min:f32,revised:bool)->Option<Plan>{
    let mut plan = Plan::compose_kind(m,None,Windows::Frame,min,revised)?;
    let space = Footprints::make_for(&buildings(m, Mode::Town)?,revised)?;
    let mut extents = vec![None; space.bounds.len()];
    let mut pieces = Vec::new();
    let mut offsets = Vec::new();

    let mut counts = [0usize; 6]; // original panes, regular supports, wood, loose, k0, frames
    for (ti, t) in m.scenery.iter().enumerate() {
        let base = pieces.len();
        offsets.push(base);
        if t.reach != SHORT || !m.casters.contains(&t.far.start) || t.far.end > m.casters.end {
            continue;
        }
        let loose = extents.len();
        extents.push(None);
        let selected = &plan.pieces[plan.offsets[ti]..plan.offsets[ti + 1]];
        let mut idx = 0usize;
        for (j, tri) in m
            .indices
            .get(t.far.start as usize..t.far.end as usize)?
            .chunks_exact(3)
            .enumerate()
        {
            let at = t.far.start + 3 * j as u32;
            while idx < selected.len() && selected[idx].ix.end <= at {
                idx += 1;
            }
            let retained = selected.get(idx).is_some_and(|p| p.ix.contains(&at));
            let a = m.vertices.get(tri[0] as usize)?;
            let k = a.paint[3];
            if !retained && !extra(k) {
                continue;
            }
            let b = m.vertices.get(tri[1] as usize)?;
            let c = m.vertices.get(tri[2] as usize)?;
            if [a, b, c].iter().any(|q| q.part != 3.5 || q.paint[3] != k) {
                continue;
            }
            let p = [a, b, c].map(|v| Vec3::from(v.p));
            if !p.into_iter().all(finite) {
                return None;
            }
            let id = space.owner(p).unwrap_or(loose);
            for q in p {
                include(&mut extents[id], Bounds::point(q));
            }
            counts[0] += usize::from(Windows::Glass.glass(k));
            counts[1] += usize::from(Mode::Blocks.shell(k));
            counts[2] += usize::from(matches!(k, 43. | 44. | 45.));
            counts[3] += usize::from(id == loose);
            counts[4] += usize::from(k == 0.);
            counts[5] += usize::from(matches!(k, 33. | 34. | 35.));
            append(
                &mut pieces,
                base,
                Piece {
                    id,
                    ix: at..at + 3,
                    coat: false,
                    zero: u32::from(k == 0.),
                },
            );
        }
    }
    if pieces.is_empty() {
        return None;
    }
    offsets.push(pieces.len());
    // Assign a complete building to the source tile carrying most of its
    // original triangles. This is a visibility key only. Index slots and order
    // never move across tiles. AABB from all pieces, including cross-tile ones.
    let mut counts_by_owner = vec![0usize; extents.len()];
    let mut dominant = vec![(usize::MAX, 0usize); extents.len()];
    for (ti, range) in offsets.windows(2).enumerate() {
        let tile = &pieces[range[0]..range[1]];
        for p in tile {
            counts_by_owner[p.id] += p.ix.len();
        }
        for p in tile {
            let count = std::mem::take(&mut counts_by_owner[p.id]);
            if count > dominant[p.id].1 {
                dominant[p.id] = (ti, count);
            }
        }
    }
    if m.scenery.len() > MAX {
        return None;
    }
    let mut batches = vec![None; m.scenery.len()];
    for ((ti, n), b) in dominant.iter().copied().zip(extents) {
        if n > 0 {
            include(&mut batches[ti], b?);
        }
    }
    let mut volumes = batches
        .into_iter()
        .map(|b| {
            b.map(|b| band(b.center(), b.size().length() * 0.5))
                .unwrap_or(Volume {
                    c: Vec3::ZERO,
                    r2: 0.,
                })
        })
        .collect::<Vec<_>>();
    for (ti, range) in offsets.windows(2).enumerate() {
        let t = &m.scenery[ti];
        for p in &mut pieces[range[0]..range[1]] {
            let id = dominant[p.id].0;
            let gate = volumes.get(id)?;
            // Entire near source ball is inside this gate. Extra runs
            // neither need a near-owner override nor exceed the far gate.
            if SHORT + t.radius + t.center.distance(gate.c) + 0.1 >= gate.r2.sqrt() {
                if !revised {return None;}
                // Reject just this connected batch, not the full mixed page.
                volumes[id].r2=0.;
            }
            p.id = id;
        }
    }

    #[cfg(all(test, target_os = "macos"))]
    if plan.log {
        eprintln!("HOUSE bounded groups={} active_batches={} pieces={} panes={} base={} wood={} loose={} k0={} frames={}",
        space.bounds.len(), volumes.iter().filter(|v|v.r2>0.).count(), pieces.len(),counts[0],counts[1],counts[2],counts[3],counts[4],counts[5]);
    }
    let _ = counts;
    plan.pieces = pieces;
    plan.offsets = offsets;
    plan.volumes = volumes;
    plan.force.clear();
    plan.bounded = true;
    Some(plan)
}

}

mod review {
// Optional AN4 proof path. Localized large shells and measured façade attachment.
use super::*;
const OVERHANG: f32 = 3.2;
const CONTACT2: f32 = 0.04; // 20 cm at any vertex
const LIMIT: f32 = 4999.75;

type Bins = HashMap<(i32, i32), Vec<usize>>;
pub(super) struct Index {
    raw: Vec<Bounds>,
    coarse: Bins,
}
fn broad(p: Vec3) -> (i32, i32) {
    let (x, z) = cell(p);
    (x.div_euclid(4), z.div_euclid(4))
}
fn outside(b: Bounds, p: Vec3) -> Vec3 {
    (b.lo - p).max(p - b.hi)
}
// Squared distance to the nearest face of the unpadded box. Inside
// the box use the nearest face, outside use the closest clamped point.
fn gap2(b: Bounds, p: Vec3) -> f32 {
    let d = outside(b, p);
    let inward = d.max_element().min(0.);
    d.max(Vec3::ZERO).length_squared() + inward * inward
}
impl Index {
    pub(super) fn make(raw: &[Bounds]) -> Option<Footprints> {
        if raw.len() > MAX {
            return None;
        }
        let mut bins = Bins::new();
        let mut coarse = Bins::new();
        let bounds = raw.iter().map(|b| b.expanded()).collect::<Vec<_>>();
        for (id, &b) in raw.iter().enumerate() {
            if !finite(b.lo) || !finite(b.hi) || b.size().min_element() <= 0. {
                continue;
            }
            let lo = b.lo - Vec3::splat(OVERHANG);
            let hi = b.hi + Vec3::splat(OVERHANG);
            let span = |(x, z): (i32, i32), (u, v): (i32, i32)| u - x > 12 || v - z > 12;
            let (mut a, mut c) = (cell(lo), cell(hi));
            let target = if span(a, c) {
                a = broad(lo);
                c = broad(hi);
                // A huge merged district must never retire unrelated buildings.
                // Leave this one shell to the original source ranges instead.
                if span(a, c) {
                    continue;
                }
                &mut coarse
            } else {
                &mut bins
            };
            for x in a.0..=c.0 {
                for z in a.1..=c.1 {
                    target.entry((x, z)).or_default().push(id);
                }
            }
        }
        Some(Footprints {
            bins,
            bounds,
            review: Some(Self {
                raw: raw.to_vec(),
                coarse,
            }),
        })
    }
    pub(super) fn contains(&self, p: Vec3) -> bool {
        !self.coarse.is_empty() && self.coarse.contains_key(&broad(p))
    }
    pub(super) fn owner(&self, fine: &Bins, p: [Vec3; 3]) -> Option<usize> {
        let mut best = None;
        let mut rank = (u8::MAX, f32::INFINITY, f32::INFINITY, usize::MAX);
        let options = fine
            .get(&cell(p[0]))
            .into_iter()
            .flatten()
            .chain(self.coarse.get(&broad(p[0])).into_iter().flatten());
        for &i in options {
            let b = self.raw[i];
            let d = p.map(|q| outside(b, q));
            if d.iter().any(|v| v.max_element() > OVERHANG) {
                continue;
            }
            let gaps = p.map(|q| gap2(b, q));
            let closest = gaps[0].min(gaps[1]).min(gaps[2]);
            let attached = closest <= CONTACT2;
            // A wider extent is allowed only for genuinely attached geometry.
            // A free-standing triangle at the same distance is not a canopy.
            if !attached && d.iter().any(|v| !v.cmple(PAD).all()) {
                continue;
            }
            let candidate = (u8::from(!attached), gaps.iter().sum::<f32>(), closest, i);
            if candidate < rank {
                best = Some(i);
                rank = candidate;
            }
        }
        best
    }
}
pub(super) fn focal(vp: Mat4, dim: [u32; 2]) -> Option<f32> {
    if !vp.is_finite() || dim.contains(&0) {
        return None;
    }
    let r = vp.transpose();
    let w = r.w_axis.truncate();
    let norm = w.length();
    if !norm.is_finite() || norm < 1e-6 {
        return None;
    }
    let dir = w / norm;
    let lens = |v: Vec3| (v - dir * dir.dot(v)) / norm;
    let x = lens(r.x_axis.truncate());
    let y = lens(r.y_axis.truncate());
    let (lx, ly) = (x.length(), y.length());
    if lx < 1e-5 || ly < 1e-5 || x.dot(y).abs() > 0.001 * lx * ly {
        return None;
    }
    let f = (0.5 * dim[0] as f32 * lx).max(0.5 * dim[1] as f32 * ly);
    (f.is_finite() && f > 0.).then_some(f)
}
pub(super) fn factors(b: Bounds) -> Vec3 {
    let d = b.size();
    Vec3::new(d.y * d.z, d.x * d.z, d.x * d.y)
}
// Area of an orthographic projection of an axis-aligned box, as viewed
// from the current eye, scaled by nearest possible perspective depth.
// Use a real 5 km envelope independent of the angular threshold.
pub(super) fn measured(b: &Volume, delta: Vec3, factors: Vec3, focal: f32, min: f32) -> bool {
    if b.r2 <= 0. || !delta.is_finite() {
        return false;
    }
    let r = b.r2.sqrt();
    let d = delta.length();
    if d + r > LIMIT {
        return false;
    }
    if d <= r {
        return true;
    }
    let area = factors.dot(delta.abs()) / d;
    focal * focal * area >= ((d - r) * min).powi(2)
}
pub(super) fn safe_radius(b: Bounds) -> f32 {
    (b.size() * 0.5 + Vec3::splat(OVERHANG)).length_squared()
}
pub(super) fn can_force(b: &Volume, del: Vec3) -> bool {
    b.r2 > 0. && del.length() + b.r2.sqrt() <= LIMIT
}

}
