//! DYN (Metal217) · one world revision applied inside `Scene::build_world`.
//!
//! The revision edits the source meshes *before* any consumer is derived.
//! The main view, the planar mirror, district depth, the hardware BLAS, the
//! sun corridor bounds, reflection shells, street lamps and beacons are all
//! built from the edited meshes in one call, so they share one snapshot.
//! Nothing is cached here: every revision is a complete rebuild, checked
//! against another complete rebuild of the same revision. Anything that
//! cannot be resolved is an `Err`, and the caller keeps its previous scene.
use super::{reflection::Shell, Mesh, Vertex};
use crate::period::TimeOfDay;
use glam::{Vec2, Vec3};

/// Tower walls reuse Kovik curtain glass (material 1). The crown and two
/// protruding bands are saturated orange (material 13), so the test object
/// is recognisable in the main view, in reflections and as a BLAS hit.
const SHAFT: [f32; 4] = [0.62, 0.05, 0.38, 1.];
const CROWN: [f32; 4] = [0.95, 0.42, 0.02, 13.];
/// Tolerance around a reflection shell when cutting a building's faces.
const MARGIN: f32 = 2.5;
const ABOVE: f32 = 6.;
pub(crate) const HEADER: &str =
    "revision,op,label,object,old_min,old_max,new_min,new_max,triangles,shadow_day,shadow_dusk";

#[derive(Clone, Copy, Debug)]
pub(crate) enum Target {
    /// Tallest reflection shell (one real building) within `radius` of `near`.
    Tallest { near: Vec3, radius: f32, min_height: f32 },
    /// Shell nearest to `near`, for a manual pick from a screenshot.
    Nearest { near: Vec3 },
}

#[derive(Clone, Debug)]
pub(crate) enum Op {
    /// Add a recognisable test tower on dry, free, gently sloped ground
    /// near `near`, searching along `along` and across it.
    Tower { label: &'static str, near: Vec3, along: Vec3, size: Vec3 },
    /// Remove one real building: faces, shell, lamps and beacons.
    Remove { label: &'static str, target: Target },
    /// Move one real building to the first free dry site along `along`.
    Move { label: &'static str, target: Target, along: Vec3 },
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Revision {
    pub(crate) id: u64,
    pub(crate) ops: Vec<Op>,
}

#[allow(dead_code)] // Read by the offscreen test and the live log.
#[derive(Clone, Debug, Default)]
pub(crate) struct Ledger {
    pub(crate) id: u64,
    pub(crate) lines: Vec<String>,
    /// Raster triangles removed from existing pages (moved ones included).
    pub(crate) removed: usize,
    /// Raster triangles in the added pages (towers and moved buildings).
    pub(crate) added: usize,
    pub(crate) moved: usize,
    pub(crate) towers: usize,
    pub(crate) shells_removed: usize,
    pub(crate) shells_moved: usize,
    pub(crate) shells_added: usize,
    /// World AABBs of every old and new object, before shadow growth.
    pub(crate) boxes: Vec<(Vec3, Vec3)>,
}

#[derive(Clone, Copy)]
struct OBox {
    c: Vec3,
    e: Vec3,
    a: Vec2,
}
impl OBox {
    fn of(s: &Shell) -> Self {
        Self { c: s.center, e: s.extent, a: s.axis }
    }
    fn holds(&self, p: Vec3, margin: f32, above: f32) -> bool {
        let d = Vec2::new(p.x - self.c.x, p.z - self.c.z);
        let u = d.dot(self.a).abs();
        let v = (d.x * self.a.y - d.y * self.a.x).abs();
        u <= self.e.x + margin
            && v <= self.e.z + margin
            && p.y >= self.c.y - self.e.y - margin
            && p.y <= self.c.y + self.e.y + above
    }
    fn radius(&self) -> f32 {
        Vec2::new(self.e.x, self.e.z).length()
    }
    fn bottom(&self) -> f32 {
        self.c.y - self.e.y
    }
    fn corners(&self) -> [Vec2; 4] {
        let u = self.a * self.e.x;
        let v = Vec2::new(-self.a.y, self.a.x) * self.e.z;
        let c = Vec2::new(self.c.x, self.c.z);
        [c + u + v, c + u - v, c - u - v, c - u + v]
    }
    fn shifted(self, by: Vec3) -> Self {
        Self { c: self.c + by, ..self }
    }
}

struct Cut {
    label: &'static str,
    index: usize,
    b: OBox,
    by: Option<Vec3>,
    removed: usize,
    lo: Vec3,
    hi: Vec3,
}
struct Placed {
    label: &'static str,
    b: OBox,
    base: f32,
    height: f32,
}

#[derive(Default)]
pub(crate) struct Plan {
    id: u64,
    cuts: Vec<Cut>,
    towers: Vec<Placed>,
    moved: Vec<([Vertex; 3], f32)>,
    moved_count: usize,
    added: usize,
    shells_removed: usize,
    shells_moved: usize,
    shells_added: usize,
    notes: Vec<String>,
}

fn ground(p: Vec2) -> f32 {
    sky_world::ground(p.x as f64, p.y as f64) as f32
}
fn dry(p: Vec2) -> bool {
    p.x.abs().max(p.y.abs()) < super::SPAN - 1024.
        && !sky_world::airfield_reserve(p.x, p.y)
        && sky_world::ground(p.x as f64, p.y as f64)
            > sky_world::water(p.x as f64, p.y as f64) + 0.5
}
/// Lowest corner height when the footprint is dry, gently sloped and clear of
/// every existing shell (except `skip`) and every earlier placement.
fn clear(city: &Mesh, taken: &[OBox], b: &OBox, skip: Option<usize>) -> Option<f32> {
    let pts = b.corners();
    let centre = Vec2::new(b.c.x, b.c.z);
    if !pts.iter().copied().chain(std::iter::once(centre)).all(dry) {
        return None;
    }
    let hs = pts.map(ground);
    let lo = hs.iter().copied().fold(f32::INFINITY, f32::min);
    let hi = hs.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    if hi - lo > 15. {
        return None;
    }
    let reach = b.radius() + 8.;
    let near = |o: &OBox| Vec2::new(o.c.x - b.c.x, o.c.z - b.c.z).length() < reach + o.radius();
    if city
        .shells
        .iter()
        .enumerate()
        .any(|(i, s)| Some(i) != skip && near(&OBox::of(s)))
    {
        return None;
    }
    if taken.iter().any(|o| near(o)) {
        return None;
    }
    Some(lo)
}
/// Deterministic search around `b0`: along the axis first, then across it.
fn search(
    city: &Mesh,
    taken: &[OBox],
    b0: OBox,
    axis: Vec3,
    step: f32,
    skip: Option<usize>,
    must_move: bool,
) -> Option<(OBox, f32)> {
    const ALONG: [f32; 9] = [0., -1., 1., -2., 2., -3., 3., -4., 4.];
    const ACROSS: [f32; 5] = [0., 1., -1., 2., -2.];
    let along = Vec2::new(axis.x, axis.z).try_normalize()?;
    let across = Vec2::new(-along.y, along.x);
    for a in ALONG {
        for s in ACROSS {
            if must_move && a == 0. && s == 0. {
                continue;
            }
            let off = (along * a + across * s) * step;
            let b = b0.shifted(Vec3::new(off.x, 0., off.y));
            if let Some(lo) = clear(city, taken, &b, skip) {
                return Some((b, lo));
            }
        }
    }
    None
}
fn pick(city: &Mesh, t: Target) -> Option<usize> {
    let flat = |s: &Shell, p: Vec3| Vec2::new(s.center.x - p.x, s.center.z - p.z).length();
    match t {
        Target::Nearest { near } => city
            .shells
            .iter()
            .enumerate()
            .min_by(|a, b| flat(a.1, near).total_cmp(&flat(b.1, near)))
            .map(|(i, _)| i),
        Target::Tallest { near, radius, min_height } => city
            .shells
            .iter()
            .enumerate()
            .filter(|&(_, s)| flat(s, near) <= radius && s.extent.y * 2. >= min_height)
            .max_by(|a, b| {
                a.1.extent
                    .y
                    .total_cmp(&b.1.extent.y)
                    .then(flat(b.1, near).total_cmp(&flat(a.1, near)))
            })
            .map(|(i, _)| i),
    }
}
/// Same acceptance as the hardware building table: district faces except
/// roads, water and paving; architecture parts. Trees and props stay.
fn structural(v: &Vertex) -> bool {
    let (part, k) = (v.part, v.paint[3]);
    if (3.495..3.535).contains(&part) {
        let road = (23.5..28.5).contains(&k);
        let water = k == 31. || k == 51. || k == 52.;
        return !(road || water || k == 46. || k == 47.);
    }
    matches!(part, 1. | 3. | 8. | 9. | 85. | 90.) && !(part == 90. && k == 4.)
}
fn corners(m: &Mesh, tri: &[u32]) -> Option<[Vertex; 3]> {
    let get = |i: u32| m.vertices.get(i as usize).copied();
    Some([get(tri[0])?, get(tri[1])?, get(tri[2])?])
}
fn reach_of(m: &Mesh, first: u32) -> f32 {
    m.scenery
        .iter()
        .chain(&m.tiles)
        .find(|t| t.far.contains(&first))
        .map_or(f32::INFINITY, |t| t.reach)
}
/// Drop triangles in place. Ranges keep their order and conservative
/// bounds; every index boundary is remapped by the kept prefix.
fn compact(m: &mut Mesh, keep: &[bool]) {
    let mut prefix = Vec::with_capacity(keep.len() + 1);
    let mut n = 0u32;
    prefix.push(0);
    for &k in keep {
        n += 3 * u32::from(k);
        prefix.push(n);
    }
    let old = std::mem::take(&mut m.indices);
    let len = old.len() as u32;
    let map = |i: u32| prefix[(i.min(len) / 3) as usize];
    m.indices = old
        .chunks_exact(3)
        .zip(keep)
        .filter(|(_, k)| **k)
        .flat_map(|(t, _)| t.iter().copied())
        .collect();
    for t in m.scenery.iter_mut().chain(m.tiles.iter_mut()) {
        t.far = map(t.far.start)..map(t.far.end);
    }
    m.casters = map(m.casters.start)..map(m.casters.end);
    if m.cut % 3 == 0 && m.cut <= len {
        m.cut = map(m.cut);
    }
}
fn tower(t: &Placed) -> Mesh {
    let mut m = Mesh::default();
    let (w, d, h) = (t.b.e.x * 2., t.b.e.z * 2., t.height);
    let p = Vec3::new(t.b.c.x, t.base, t.b.c.z);
    m.block(p, Vec3::new(w, h * 0.86, d), SHAFT, 3.5);
    m.block(p + Vec3::Y * (h * 0.86), Vec3::new(w * 0.78, h * 0.14, d * 0.78), CROWN, 3.5);
    for y in [0.34, 0.62] {
        m.block(p + Vec3::Y * (h * y), Vec3::new(w + 1.2, 3.2, d + 1.2), CROWN, 3.5);
    }
    // Same as a streamed Kovik page: one always-visible caster range per cell.
    m.cluster(0);
    m.casters = 0..m.indices.len() as u32;
    m
}
fn moved_page(mut tris: Vec<([Vertex; 3], f32)>) -> Mesh {
    // Keep each source triangle's reach, hence its LOD and RT class.
    tris.sort_by(|a, b| a.1.total_cmp(&b.1));
    let mut m = Mesh::default();
    let mut i = 0;
    while i < tris.len() {
        let reach = tris[i].1;
        let start = m.indices.len();
        while i < tris.len() && tris[i].1 == reach {
            let base = m.vertices.len() as u32;
            m.vertices.extend(tris[i].0);
            m.indices.extend([base, base + 1, base + 2]);
            i += 1;
        }
        m.sector(start, None, 0.);
        if let Some(t) = m.scenery.last_mut() {
            t.reach = reach;
        }
    }
    m.casters = 0..m.indices.len() as u32;
    m
}
fn v3(p: Vec3) -> String {
    format!("{:.1};{:.1};{:.1}", p.x, p.y, p.z)
}
/// Flat-ground receiver box for one sun, extended 30 m below the object and
/// by one 64 m cell. Slopes and lower receivers need the real terrain.
fn shadow(lo: Vec3, hi: Vec3, time: TimeOfDay) -> String {
    let sun = time.sun();
    if !time.direct_sun() || sun.y <= 0.02 {
        return "none".into();
    }
    let floor = lo.y - 30.;
    let off = Vec3::new(-sun.x, 0., -sun.z) * ((hi.y - floor) / sun.y);
    let a = lo.min(lo + off) - Vec3::splat(64.);
    let b = hi.max(hi + off) + Vec3::splat(64.);
    format!(
        "{:.0};{:.0};{:.0};{:.0}|len={:.0}m",
        a.x,
        a.z,
        b.x,
        b.z,
        Vec2::new(off.x, off.z).length()
    )
}

impl Revision {
    pub(crate) fn resolve(&self, city: &Mesh) -> Result<Plan, String> {
        let mut plan = Plan { id: self.id, ..Default::default() };
        let mut taken: Vec<OBox> = vec![];
        for op in self.ops.iter().cloned() {
            match op {
                Op::Tower { label, near, along, size } => {
                    if size.min_element() < 3. || size.max_element() > 600. {
                        return Err(format!("{label}: tower size {size:?} outside shell limits"));
                    }
                    let b0 = OBox {
                        c: Vec3::new(near.x, 0., near.z),
                        e: size * 0.5,
                        a: Vec2::X,
                    };
                    let step = size.x.max(size.z) + 24.;
                    let (b, lo) = search(city, &taken, b0, along, step, None, false)
                        .ok_or_else(|| format!("{label}: no dry free site near {near:?}"))?;
                    let base = lo - 2.;
                    let b = OBox { c: Vec3::new(b.c.x, base + size.y * 0.5, b.c.z), ..b };
                    taken.push(b);
                    plan.towers.push(Placed { label, b, base, height: size.y });
                }
                Op::Remove { label, target } => {
                    let index = plan.claim(city, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    plan.cuts.push(Cut::new(label, index, b, None));
                }
                Op::Move { label, target, along } => {
                    let index = plan.claim(city, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    let mut avoid = taken.clone();
                    avoid.push(b);
                    let step = 2. * b.radius() + 16.;
                    let (dest, lo) = search(city, &avoid, b, along, step, Some(index), true)
                        .ok_or_else(|| format!("{label}: no dry free destination for shell {index}"))?;
                    let src = b.corners().map(ground).into_iter().fold(f32::INFINITY, f32::min);
                    let by = Vec3::new(dest.c.x - b.c.x, lo - src, dest.c.z - b.c.z);
                    taken.push(b);
                    taken.push(b.shifted(by));
                    plan.cuts.push(Cut::new(label, index, b, Some(by)));
                }
            }
        }
        Ok(plan)
    }
}
impl Cut {
    fn new(label: &'static str, index: usize, b: OBox, by: Option<Vec3>) -> Self {
        Self {
            label,
            index,
            b,
            by,
            removed: 0,
            lo: Vec3::splat(f32::INFINITY),
            hi: Vec3::splat(f32::NEG_INFINITY),
        }
    }
}
impl Plan {
    fn claim(&self, city: &Mesh, label: &str, target: Target) -> Result<usize, String> {
        let index = pick(city, target).ok_or_else(|| format!("{label}: no building matches {target:?}"))?;
        if self.cuts.iter().any(|c| c.index == index) {
            return Err(format!("{label}: shell {index} is already edited in this revision"));
        }
        Ok(index)
    }
    fn hit(&self, v: &[Vertex; 3]) -> Option<usize> {
        if !structural(&v[0]) {
            return None;
        }
        let p = v.map(|x| Vec3::from(x.p));
        let top = p[0].y.max(p[1].y).max(p[2].y);
        self.cuts.iter().position(|c| {
            top > c.b.bottom() + 1. && p.iter().all(|&q| c.b.holds(q, MARGIN, ABOVE))
        })
    }
    /// Cut removed and moved buildings out of one page before its upload.
    pub(crate) fn page(&mut self, mut m: Mesh) -> Mesh {
        if self.cuts.is_empty() {
            return m;
        }
        if m.indices.len() % 3 != 0 {
            self.notes.push(format!("{},note,page,-,-,-,-,-,{} indices not triangles,-,-", self.id, m.indices.len()));
            return m;
        }
        let n = m.indices.len() / 3;
        let mut keep = vec![true; n];
        let mut any = false;
        for t in 0..n {
            let Some(v) = corners(&m, &m.indices[3 * t..3 * t + 3]) else {
                continue;
            };
            let Some(ci) = self.hit(&v) else {
                continue;
            };
            keep[t] = false;
            any = true;
            let c = &mut self.cuts[ci];
            c.removed += 1;
            for q in v {
                c.lo = c.lo.min(Vec3::from(q.p));
                c.hi = c.hi.max(Vec3::from(q.p));
            }
            if let Some(by) = c.by {
                let reach = reach_of(&m, 3 * t as u32);
                let shifted = v.map(|mut q| {
                    q.p = (Vec3::from(q.p) + by).to_array();
                    q
                });
                self.moved.push((shifted, reach));
            }
        }
        if any {
            compact(&mut m, &keep);
        }
        m
    }
    /// Edit the base mesh: its own faces, shared shells, lamps and beacons,
    /// then register a shell for every new tower.
    pub(crate) fn base(&mut self, city: &mut Mesh) {
        for c in &self.cuts {
            let inside = |p: Vec3| c.b.holds(p, MARGIN, ABOVE + 6.);
            match c.by {
                None => {
                    let before = city.shells.len() + city.screens.len();
                    city.shells.retain(|s| !inside(s.center));
                    city.screens.retain(|s| !inside(s.center));
                    let (lamps, lights) = (city.lamps.len(), city.lights.len());
                    city.lamps.retain(|l| !inside(l.truncate()));
                    city.lights.retain(|l| !inside(Vec3::new(l[0], l[1], l[2])));
                    self.shells_removed += before - city.shells.len() - city.screens.len();
                    self.notes.push(format!(
                        "{},lights,{},shell#{},-,-,-,-,lamps -{} beacons -{},-,-",
                        self.id,
                        c.label,
                        c.index,
                        lamps - city.lamps.len(),
                        lights - city.lights.len()
                    ));
                }
                Some(by) => {
                    let (mut lamps, mut lights) = (0, 0);
                    for s in city.shells.iter_mut().chain(city.screens.iter_mut()) {
                        if inside(s.center) {
                            s.center += by;
                            self.shells_moved += 1;
                        }
                    }
                    for l in city.lamps.iter_mut() {
                        if inside(l.truncate()) {
                            *l += by.extend(by.y);
                            lamps += 1;
                        }
                    }
                    for l in city.lights.iter_mut() {
                        let p = Vec3::new(l[0], l[1], l[2]);
                        if inside(p) {
                            let q = p + by;
                            [l[0], l[1], l[2]] = q.to_array();
                            lights += 1;
                        }
                    }
                    self.notes.push(format!(
                        "{},lights,{},shell#{},-,-,-,-,lamps moved {lamps} beacons moved {lights},-,-",
                        self.id, c.label, c.index
                    ));
                }
            }
            let trees = city
                .street_trees
                .iter()
                .filter(|v| inside(Vec3::from(v.p)))
                .count();
            if trees > 0 {
                self.notes.push(format!(
                    "{},note,{},shell#{},-,-,-,-,{trees} street trees inside footprint kept,-,-",
                    self.id, c.label, c.index
                ));
            }
        }
        let m = std::mem::take(city);
        *city = self.page(m);
        for t in &self.towers {
            let before = city.shells.len();
            city.reflector(
                Vec3::new(t.b.c.x, t.base + t.height * 0.5, t.b.c.z),
                Vec3::new(t.b.e.x * 2., t.height, t.b.e.z * 2.),
                Vec3::X,
                SHAFT,
            );
            if city.shells.len() == before {
                self.notes.push(format!("{},note,{},tower,-,-,-,-,shell rejected,-,-", self.id, t.label));
            } else {
                self.shells_added += 1;
            }
        }
    }
    /// New pages: one per tower, plus one page holding every moved face.
    pub(crate) fn extra(&mut self) -> Vec<Mesh> {
        let mut out: Vec<Mesh> = self.towers.iter().map(tower).collect();
        if !self.moved.is_empty() {
            self.moved_count = self.moved.len();
            out.push(moved_page(std::mem::take(&mut self.moved)));
        }
        self.added = out.iter().map(|m| m.indices.len() / 3).sum();
        out
    }
    pub(crate) fn finish(self) -> Result<Ledger, String> {
        let mut lines = vec![];
        let mut boxes = vec![];
        let mut removed = 0;
        for c in &self.cuts {
            if c.removed == 0 {
                return Err(format!("{}: shell {} matched no faces", c.label, c.index));
            }
            removed += c.removed;
            let (kind, lo2, hi2) = match c.by {
                Some(by) => ("move", c.lo + by, c.hi + by),
                None => ("remove", c.lo, c.hi),
            };
            boxes.push((c.lo, c.hi));
            if c.by.is_some() {
                boxes.push((lo2, hi2));
            }
            let (new_lo, new_hi) = if c.by.is_some() { (v3(lo2), v3(hi2)) } else { ("-".into(), "-".into()) };
            lines.push(format!(
                "{},{kind},{},shell#{} c={},{},{},{new_lo},{new_hi},{},{}/{},{}/{}",
                self.id,
                c.label,
                c.index,
                v3(c.b.c),
                v3(c.lo),
                v3(c.hi),
                c.removed,
                shadow(c.lo, c.hi, TimeOfDay::Day),
                if c.by.is_some() { shadow(lo2, hi2, TimeOfDay::Day) } else { "-".into() },
                shadow(c.lo, c.hi, TimeOfDay::Dusk),
                if c.by.is_some() { shadow(lo2, hi2, TimeOfDay::Dusk) } else { "-".into() },
            ));
        }
        for t in &self.towers {
            let lo = Vec3::new(t.b.c.x - t.b.e.x - 0.6, t.base, t.b.c.z - t.b.e.z - 0.6);
            let hi = Vec3::new(t.b.c.x + t.b.e.x + 0.6, t.base + t.height, t.b.c.z + t.b.e.z + 0.6);
            boxes.push((lo, hi));
            lines.push(format!(
                "{},tower,{},tower,-,-,{},{},{},{},{}",
                self.id,
                t.label,
                v3(lo),
                v3(hi),
                4 * 10,
                shadow(lo, hi, TimeOfDay::Day),
                shadow(lo, hi, TimeOfDay::Dusk)
            ));
        }
        lines.extend(self.notes);
        for line in &lines {
            eprintln!("DYN ledger {line}");
        }
        Ok(Ledger {
            id: self.id,
            lines,
            removed,
            added: self.added,
            moved: self.moved_count,
            towers: self.towers.len(),
            shells_removed: self.shells_removed,
            shells_moved: self.shells_moved,
            shells_added: self.shells_added,
            boxes,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn two_buildings() -> (Mesh, Mesh) {
        let mut city = Mesh::default();
        let mut page = Mesh::default();
        for x in [0., 100.] {
            page.block(Vec3::new(x, 0., 0.), Vec3::new(20., 40., 20.), [0.5, 0.5, 0.5, 1.], 3.5);
            city.reflector(Vec3::new(x, 20., 0.), Vec3::new(20., 40., 20.), Vec3::X, [0.5, 0.5, 0.5, 1.]);
        }
        page.cluster(0);
        page.casters = 0..page.indices.len() as u32;
        (city, page)
    }

    #[test]
    fn removal_cuts_one_building_and_remaps_every_range() {
        let (mut city, page) = two_buildings();
        let rev = Revision {
            id: 7,
            ops: vec![Op::Remove { label: "t", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let mut plan = rev.resolve(&city).unwrap();
        let before = page.indices.len();
        let page = plan.page(page);
        assert_eq!(page.indices.len() * 2, before);
        let mut last = 0;
        for t in &page.scenery {
            assert!(t.far.start >= last && t.far.end <= page.indices.len() as u32);
            last = t.far.end;
        }
        assert_eq!(last as usize, page.indices.len());
        assert_eq!(page.casters, 0..page.indices.len() as u32);
        // The survivor is the building at x = 100.
        assert!(page.indices.iter().all(|&i| page.vertices[i as usize].p[0] >= 89.));
        plan.base(&mut city);
        assert_eq!(city.shells.len(), 1);
        assert!(plan.extra().is_empty());
        let ledger = plan.finish().unwrap();
        assert_eq!((ledger.removed, ledger.added, ledger.shells_removed), (10, 0, 1));
    }

    #[test]
    fn unmatched_cut_is_an_error_not_a_silent_no_op() {
        let (city, _) = two_buildings();
        let rev = Revision {
            id: 8,
            ops: vec![Op::Remove { label: "t", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let plan = rev.resolve(&city).unwrap();
        assert!(plan.finish().is_err());
        let none = Revision {
            id: 9,
            ops: vec![Op::Remove {
                label: "x",
                target: Target::Tallest { near: Vec3::ZERO, radius: 1., min_height: 1.0e4 },
            }],
        };
        assert!(none.resolve(&city).is_err());
    }

    #[test]
    fn tower_page_is_a_facade_caster_page() {
        let t = Placed {
            label: "t",
            b: OBox { c: Vec3::new(5., 75., 5.), e: Vec3::new(18., 75., 18.), a: Vec2::X },
            base: 0.,
            height: 150.,
        };
        let m = tower(&t);
        assert!(crate::world::survey::FacadeVertex::supports(&m));
        assert_eq!(m.indices.len(), 4 * 10 * 3);
        assert_eq!(m.casters, 0..m.indices.len() as u32);
        assert!(m.scenery.iter().all(|s| s.reach == f32::INFINITY));
        assert!(m.vertices.iter().all(|v| structural(v)));
    }

    #[test]
    fn moved_faces_keep_their_reach_classes() {
        let mut v = Vertex { p: [0.; 3], n: [0.6, -0.8, 0.], paint: [0.5, 0.5, 0.5, 1.], part: 3.5 };
        let mut tris = vec![];
        for (k, reach) in [f32::INFINITY, 2500., f32::INFINITY, 5000.].into_iter().enumerate() {
            v.p = [k as f32, 0., 0.];
            let mut w = v;
            w.p[1] = 10.;
            let mut u = v;
            u.p[2] = 10.;
            tris.push(([v, w, u], reach));
        }
        let m = moved_page(tris);
        let reaches: Vec<f32> = m.scenery.iter().map(|t| t.reach).collect();
        assert_eq!(reaches, vec![2500., 5000., f32::INFINITY]);
        assert_eq!(m.scenery.last().unwrap().far.len(), 6);
        assert_eq!(m.casters, 0..12);
    }
}
