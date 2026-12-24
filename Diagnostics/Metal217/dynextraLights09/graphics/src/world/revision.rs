//! DYN (Metal217) · one world revision applied inside `Scene::build_world`.
//!
//! The revision edits the source meshes *before* any consumer is derived.
//! The main view, the planar mirror, district depth, the hardware BLAS, the
//! sun corridor bounds, reflection shells, street lamps and beacons are all
//! built from the edited meshes in one call, so they share one snapshot.
//! Nothing is cached here: every revision is a complete rebuild, checked
//! against another complete rebuild of the same revision. Anything that
//! cannot be resolved is an `Err`, and the caller keeps its previous scene.
//!
//! LIGHT09 additions (opt-in ops only; the DYN ops above behave exactly as
//! before). What the 217 world actually has:
//! - `Mesh::lights` are aviation obstruction beacons. They are emissive
//!   billboards drawn once, in the main pass (`obstruction_vs/fs`). They are
//!   not in the planar mirror, not in the BLAS and do not light any surface.
//!   They have no building id: the only link is position over a roof.
//! - `Mesh::lamps` are street lamps on the street network. They are the only
//!   local light that reaches surfaces (`lamp_irradiance`, night only, 34 m
//!   horizontal reach) through the reflection grid. They belong to streets.
//! - Night windows are procedural self-illumination of the facade material.
//!   They travel with the faces; there is no light object behind them.
//!   A lit cut owns the beacons and lamps held by its footprint from its base
//!   to roof + `LIGHT_ABOVE`; a beacon owned by two shells is never chosen.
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
/// LIGHT09: masts and parapet beacons may stand above the shell top.
pub(crate) const LIGHT_ABOVE: f32 = 40.;
/// LIGHT09: horizontal reach of one street lamp in `lamp_irradiance` (√1156).
pub(crate) const LAMP_REACH: f32 = 34.;
/// LIGHT09: beacon phases inside the range of the shipped beacon lists.
const PHASE: [f32; 4] = [0.70, 0.75, 0.70, 0.75];

#[derive(Clone, Copy, Debug)]
pub(crate) enum Target {
    /// Tallest reflection shell (one real building) within `radius` of `near`.
    Tallest { near: Vec3, radius: f32, min_height: f32 },
    /// Shell nearest to `near`, for a manual pick from a screenshot.
    Nearest { near: Vec3 },
    /// LIGHT09: shell nearest to `near` (within `radius`) that is the only
    /// owner of at least one obstruction beacon. Makes the cut a lit cut.
    Beacon { near: Vec3, radius: f32 },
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
    /// LIGHT09: `Tower` plus four roof beacons and two street lamps.
    LitTower { label: &'static str, near: Vec3, along: Vec3, size: Vec3 },
    /// LIGHT09: exchange building `a` with the nearest building that owns no
    /// beacon, has a similar footprint and fits at the other's site.
    Swap { label: &'static str, a: Target, radius: f32 },
    /// LIGHT09 control: remove only the beacons owned by the target.
    BeaconsOnly { label: &'static str, target: Target },
    /// LIGHT09 control: remove only street lamps within `LAMP_REACH` of the
    /// target footprint. Faces, shell and beacons stay.
    LampsOnly { label: &'static str, target: Target },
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
    /// LIGHT09: old (removed or source) and new (added or destination) AABBs.
    pub(crate) old_boxes: Vec<(Vec3, Vec3)>,
    pub(crate) new_boxes: Vec<(Vec3, Vec3)>,
    pub(crate) lights: LightCount,
    /// LIGHT09: label and shell index of every chosen real building.
    pub(crate) picks: Vec<(&'static str, usize)>,
    /// LIGHT09: beacon centres before and after the revision.
    pub(crate) beacons_old: Vec<Vec3>,
    pub(crate) beacons_new: Vec<Vec3>,
    /// LIGHT09: lamp centres removed or moved away, and added or moved in.
    pub(crate) lamps_old: Vec<Vec3>,
    pub(crate) lamps_new: Vec<Vec3>,
}

/// LIGHT09 light bookkeeping, per revision.
#[allow(dead_code)] // Read by the offscreen LIGHT09 test.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct LightCount {
    pub(crate) beacons_removed: usize,
    pub(crate) beacons_moved: usize,
    pub(crate) beacons_added: usize,
    pub(crate) lamps_removed: usize,
    pub(crate) lamps_moved: usize,
    pub(crate) lamps_added: usize,
    /// Street lamps that are not owned but light the walls of an edited
    /// building (old or new site). They stay; their receivers change.
    pub(crate) lamp_receivers: usize,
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
    /// LIGHT09: horizontal distance from `p` to the footprint (0 inside).
    fn gap(&self, p: Vec3) -> f32 {
        let d = Vec2::new(p.x - self.c.x, p.z - self.c.z);
        let u = (d.dot(self.a).abs() - self.e.x).max(0.);
        let v = ((d.x * self.a.y - d.y * self.a.x).abs() - self.e.z).max(0.);
        Vec2::new(u, v).length()
    }
    /// LIGHT09: footprints overlap or come closer than `margin` (2D SAT).
    fn overlaps(&self, o: &OBox, margin: f32) -> bool {
        let (p, q) = (self.corners(), o.corners());
        let axes = [self.a, Vec2::new(-self.a.y, self.a.x), o.a, Vec2::new(-o.a.y, o.a.x)];
        axes.iter().all(|&ax| {
            let span = |c: &[Vec2; 4]| {
                c.iter().fold((f32::INFINITY, f32::NEG_INFINITY), |(lo, hi), v| {
                    let t = v.dot(ax);
                    (lo.min(t), hi.max(t))
                })
            };
            let ((a0, a1), (b0, b1)) = (span(&p), span(&q));
            a0 <= b1 + margin && b0 <= a1 + margin
        })
    }
    /// LIGHT09: ownership of a beacon or lamp by a lit cut.
    fn owns_light(&self, p: Vec3) -> bool {
        self.holds(p, MARGIN, LIGHT_ABOVE)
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
    /// LIGHT09: lights are owned up to roof + LIGHT_ABOVE, and recorded.
    lit: bool,
    /// LIGHT09: chosen for its beacon; owning none is an error.
    need_beacon: bool,
    beacons: usize,
}
struct Placed {
    label: &'static str,
    b: OBox,
    base: f32,
    height: f32,
    /// LIGHT09: four roof beacons and two street lamps.
    lit: bool,
}
/// LIGHT09: lights-only control on one real building.
struct LightEdit {
    label: &'static str,
    index: usize,
    b: OBox,
    beacons: bool,
    hits: usize,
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
    lights_only: Vec<LightEdit>,
    count: LightCount,
    picks: Vec<(&'static str, usize)>,
    beacons_old: Vec<Vec3>,
    beacons_new: Vec<Vec3>,
    lamps_old: Vec<Vec3>,
    lamps_new: Vec<Vec3>,
    light_lines: Vec<String>,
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
fn beacon_at(l: &[f32; 4]) -> Vec3 {
    Vec3::new(l[0], l[1], l[2])
}
/// LIGHT09: indices of beacons owned by shell `i`, if it is their only owner.
fn sole_beacons(city: &Mesh, i: usize) -> Option<Vec<usize>> {
    let b = OBox::of(&city.shells[i]);
    let own: Vec<usize> = (0..city.lights.len())
        .filter(|&k| b.owns_light(beacon_at(&city.lights[k])))
        .collect();
    let sole = |k: &usize| {
        let p = beacon_at(&city.lights[*k]);
        city.shells.iter().filter(|s| OBox::of(s).owns_light(p)).count() == 1
    };
    (!own.is_empty() && own.iter().all(sole)).then_some(own)
}
/// LIGHT09: dry, gently sloped, and no other shell within 1 m (`skip` aside).
fn fits(city: &Mesh, b: &OBox, skip: &[usize]) -> Option<f32> {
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
    let reach = b.radius() + 2.;
    let blocked = city.shells.iter().enumerate().any(|(i, s)| {
        let o = OBox::of(s);
        !skip.contains(&i)
            && Vec2::new(o.c.x - b.c.x, o.c.z - b.c.z).length() < reach + o.radius()
            && b.overlaps(&o, 1.)
    });
    (!blocked).then_some(lo)
}
fn lowest(b: &OBox) -> f32 {
    b.corners().map(ground).into_iter().fold(f32::INFINITY, f32::min)
}
fn pick(city: &Mesh, t: Target) -> Option<usize> {
    let flat = |s: &Shell, p: Vec3| Vec2::new(s.center.x - p.x, s.center.z - p.z).length();
    match t {
        Target::Beacon { near, radius } => city
            .shells
            .iter()
            .enumerate()
            .filter(|&(_, s)| flat(s, near) <= radius)
            .filter(|&(i, _)| sole_beacons(city, i).is_some())
            .min_by(|a, b| flat(a.1, near).total_cmp(&flat(b.1, near)).then(a.0.cmp(&b.0)))
            .map(|(i, _)| i),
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

/// LIGHT09: drop or shift members of a cut, keeping the order of the rest.
fn edit<T: Copy>(items: &mut Vec<T>, of: &[Option<usize>], cuts: &[Cut], shift: impl Fn(&mut T, Vec3)) {
    let old = std::mem::take(items);
    for (mut x, o) in old.into_iter().zip(of) {
        match o.map(|i| cuts[i].by) {
            None => items.push(x),
            Some(None) => {}
            Some(Some(by)) => {
                shift(&mut x, by);
                items.push(x);
            }
        }
    }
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
                    plan.towers.push(Placed { label, b, base, height: size.y, lit: false });
                }
                Op::LitTower { label, near, along, size } => {
                    if size.min_element() < 3. || size.max_element() > 600. {
                        return Err(format!("{label}: tower size {size:?} outside shell limits"));
                    }
                    let b0 = OBox { c: Vec3::new(near.x, 0., near.z), e: size * 0.5, a: Vec2::X };
                    // Room for the two foot lamps outside the walls.
                    let step = size.x.max(size.z) + 24.;
                    let (b, lo) = search(city, &taken, b0, along, step, None, false)
                        .ok_or_else(|| format!("{label}: no dry free site near {near:?}"))?;
                    let base = lo - 2.;
                    let b = OBox { c: Vec3::new(b.c.x, base + size.y * 0.5, b.c.z), ..b };
                    taken.push(b);
                    plan.towers.push(Placed { label, b, base, height: size.y, lit: true });
                }
                Op::Swap { label, a, radius } => {
                    let ia = plan.claim(city, label, a)?;
                    let ba = OBox::of(&city.shells[ia]);
                    let lit = matches!(a, Target::Beacon { .. });
                    let flat = |o: &OBox| Vec2::new(o.c.x - ba.c.x, o.c.z - ba.c.z).length();
                    let mut order: Vec<usize> = (0..city.shells.len())
                        .filter(|&j| j != ia && !plan.cuts.iter().any(|c| c.index == j))
                        .filter(|&j| {
                            let o = OBox::of(&city.shells[j]);
                            let r = o.radius() / ba.radius();
                            let d = flat(&o);
                            (0.75..=1.33).contains(&r) && d >= ba.radius() + o.radius() + 10. && d <= radius
                        })
                        .collect();
                    order.sort_by(|&x, &y| {
                        flat(&OBox::of(&city.shells[x]))
                            .total_cmp(&flat(&OBox::of(&city.shells[y])))
                            .then(x.cmp(&y))
                    });
                    let found = order.into_iter().find_map(|j| {
                        let bb = OBox::of(&city.shells[j]);
                        // A partner must not carry a beacon of its own.
                        if city.lights.iter().any(|l| bb.owns_light(beacon_at(l))) {
                            return None;
                        }
                        let d = Vec3::new(bb.c.x - ba.c.x, 0., bb.c.z - ba.c.z);
                        let (to_b, to_a) = (ba.shifted(d), bb.shifted(-d));
                        if taken.iter().any(|t| t.overlaps(&to_b, 1.) || t.overlaps(&to_a, 1.)) {
                            return None;
                        }
                        let lo_b = fits(city, &to_b, &[ia, j])?;
                        let lo_a = fits(city, &to_a, &[ia, j])?;
                        Some((j, bb, Vec3::new(d.x, lo_b - lowest(&ba), d.z), Vec3::new(-d.x, lo_a - lowest(&bb), -d.z)))
                    });
                    let (j, bb, by_a, by_b) =
                        found.ok_or_else(|| format!("{label}: no exchange partner within {radius} m of shell {ia}"))?;
                    for b in [ba, bb, ba.shifted(by_a), bb.shifted(by_b)] {
                        taken.push(b);
                    }
                    let mut first = Cut::new(label, ia, ba, Some(by_a));
                    first.lit = lit;
                    first.need_beacon = lit;
                    let mut second = Cut::new(label, j, bb, Some(by_b));
                    second.lit = lit;
                    plan.picks.push((label, ia));
                    plan.picks.push((label, j));
                    plan.cuts.push(first);
                    plan.cuts.push(second);
                }
                Op::BeaconsOnly { label, target } | Op::LampsOnly { label, target } => {
                    let index = plan.claim(city, label, target)?;
                    if plan.lights_only.iter().any(|e| e.index == index) {
                        return Err(format!("{label}: shell {index} already has a light edit"));
                    }
                    let beacons = matches!(op, Op::BeaconsOnly { .. });
                    plan.picks.push((label, index));
                    let b = OBox::of(&city.shells[index]);
                    plan.lights_only.push(LightEdit { label, index, b, beacons, hits: 0 });
                }
                Op::Remove { label, target } => {
                    let index = plan.claim(city, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    let mut cut = Cut::new(label, index, b, None);
                    cut.lit = matches!(target, Target::Beacon { .. });
                    cut.need_beacon = cut.lit;
                    if cut.lit {
                        plan.picks.push((label, index));
                    }
                    plan.cuts.push(cut);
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
                    let mut cut = Cut::new(label, index, b, Some(by));
                    cut.lit = matches!(target, Target::Beacon { .. });
                    cut.need_beacon = cut.lit;
                    if cut.lit {
                        plan.picks.push((label, index));
                    }
                    plan.cuts.push(cut);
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
            lit: false,
            need_beacon: false,
            beacons: 0,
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
    /// LIGHT09: membership is decided once, on unedited positions, so an
    /// exchange never carries an element twice. For one plain cut (every DYN
    /// case) this keeps the DYN result, order and ledger lines.
    pub(crate) fn base(&mut self, city: &mut Mesh) {
        let mut cuts = std::mem::take(&mut self.cuts);
        let band = |c: &Cut, light: bool| if light && c.lit { LIGHT_ABOVE } else { ABOVE + 6. };
        let first = |p: Vec3, light: bool| cuts.iter().position(|c| c.b.holds(p, MARGIN, band(c, light)));
        let shell_of: Vec<Option<usize>> = city.shells.iter().map(|s| first(s.center, false)).collect();
        let screen_of: Vec<Option<usize>> = city.screens.iter().map(|s| first(s.center, false)).collect();
        let lamp_of: Vec<Option<usize>> = city.lamps.iter().map(|l| first(l.truncate(), true)).collect();
        let light_of: Vec<Option<usize>> = city.lights.iter().map(|l| first(beacon_at(l), true)).collect();
        for (ci, c) in cuts.iter_mut().enumerate() {
            let n = |of: &[Option<usize>]| of.iter().filter(|o| **o == Some(ci)).count();
            let (shells, lamps, lights) = (n(&shell_of) + n(&screen_of), n(&lamp_of), n(&light_of));
            match c.by {
                None => {
                    self.shells_removed += shells;
                    self.notes.push(format!(
                        "{},lights,{},shell#{},-,-,-,-,lamps -{lamps} beacons -{lights},-,-",
                        self.id, c.label, c.index
                    ));
                }
                Some(_) => {
                    self.shells_moved += shells;
                    self.notes.push(format!(
                        "{},lights,{},shell#{},-,-,-,-,lamps moved {lamps} beacons moved {lights},-,-",
                        self.id, c.label, c.index
                    ));
                }
            }
            let trees = city
                .street_trees
                .iter()
                .filter(|v| c.b.holds(Vec3::from(v.p), MARGIN, ABOVE + 6.))
                .count();
            if trees > 0 {
                self.notes.push(format!(
                    "{},note,{},shell#{},-,-,-,-,{trees} street trees inside footprint kept,-,-",
                    self.id, c.label, c.index
                ));
            }
            if !c.lit {
                continue;
            }
            c.beacons = lights;
            let to = |p: Vec3| c.by.map_or("-".to_string(), |by| v3(p + by));
            for (k, l) in city.lights.iter().enumerate().filter(|(k, _)| light_of[*k] == Some(ci)) {
                let p = beacon_at(l);
                self.light_lines.push(format!(
                    "{},beacon,{},shell#{} light#{k} phase={:.2},{},-,{},-,-,-,-",
                    self.id, c.label, c.index, l[3], v3(p), to(p)
                ));
                self.beacons_old.push(p);
                match c.by {
                    Some(by) => {
                        self.count.beacons_moved += 1;
                        self.beacons_new.push(p + by);
                    }
                    None => self.count.beacons_removed += 1,
                }
            }
            for (k, l) in city.lamps.iter().enumerate() {
                let p = l.truncate();
                if lamp_of[k] == Some(ci) {
                    self.light_lines.push(format!(
                        "{},lamp,{},shell#{} lamp#{k},{},-,{},-,-,-,-",
                        self.id, c.label, c.index, v3(p), to(p)
                    ));
                    self.lamps_old.push(p);
                    match c.by {
                        Some(by) => {
                            self.count.lamps_moved += 1;
                            self.lamps_new.push(p + by);
                        }
                        None => self.count.lamps_removed += 1,
                    }
                } else if lamp_of[k].is_none()
                    && (c.b.gap(p) <= LAMP_REACH || c.by.is_some_and(|by| c.b.shifted(by).gap(p) <= LAMP_REACH))
                {
                    // The lamp stays; the walls it lights are removed, moved in or out.
                    self.count.lamp_receivers += 1;
                    self.light_lines.push(format!(
                        "{},lamp-receiver,{},shell#{} lamp#{k},{},-,-,-,-,-,-",
                        self.id, c.label, c.index, v3(p)
                    ));
                }
            }
        }
        edit(&mut city.shells, &shell_of, &cuts, |s, by| s.center += by);
        edit(&mut city.screens, &screen_of, &cuts, |s, by| s.center += by);
        edit(&mut city.lamps, &lamp_of, &cuts, |l, by| *l += by.extend(by.y));
        edit(&mut city.lights, &light_of, &cuts, |l, by| {
            let q = beacon_at(l) + by;
            [l[0], l[1], l[2]] = q.to_array();
        });
        self.cuts = cuts;
        let mut edits = std::mem::take(&mut self.lights_only);
        for e in &mut edits {
            if e.beacons {
                let mut keep = Vec::with_capacity(city.lights.len());
                for (k, l) in city.lights.iter().enumerate() {
                    let p = beacon_at(l);
                    if e.b.owns_light(p) {
                        e.hits += 1;
                        self.count.beacons_removed += 1;
                        self.beacons_old.push(p);
                        self.light_lines.push(format!(
                            "{},beacon,{},shell#{} light#{k} phase={:.2},{},-,-,-,-,-,-",
                            self.id, e.label, e.index, l[3], v3(p)
                        ));
                    } else {
                        keep.push(*l);
                    }
                }
                city.lights = keep;
            } else {
                let mut keep = Vec::with_capacity(city.lamps.len());
                for (k, l) in city.lamps.iter().enumerate() {
                    let p = l.truncate();
                    if e.b.gap(p) <= LAMP_REACH {
                        e.hits += 1;
                        self.count.lamps_removed += 1;
                        self.lamps_old.push(p);
                        self.light_lines.push(format!(
                            "{},lamp,{},shell#{} lamp#{k} gap={:.1},{},-,-,-,-,-,-",
                            self.id, e.label, e.index, e.b.gap(p), v3(p)
                        ));
                    } else {
                        keep.push(*l);
                    }
                }
                city.lamps = keep;
            }
        }
        self.lights_only = edits;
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
            if !t.lit {
                continue;
            }
            // Four beacons on the crown corners, two lamps at the foot.
            let top = t.base + t.height;
            let (hx, hz) = (t.b.e.x * 0.78 - 1., t.b.e.z * 0.78 - 1.);
            for (j, (sx, sz)) in [(1., 1.), (1., -1.), (-1., -1.), (-1., 1.)].into_iter().enumerate() {
                let p = Vec3::new(t.b.c.x + sx * hx, top + 0.6, t.b.c.z + sz * hz);
                self.light_lines.push(format!(
                    "{},beacon,{},tower light#{},-,-,{},-,-,-,-",
                    self.id, t.label, city.lights.len(), v3(p)
                ));
                city.lights.push([p.x, p.y, p.z, PHASE[j]]);
                self.beacons_new.push(p);
                self.count.beacons_added += 1;
            }
            for s in [1f32, -1.] {
                let x = t.b.c.x + s * (t.b.e.x + 6.);
                let g = ground(Vec2::new(x, t.b.c.z));
                let p = Vec3::new(x, g + 6., t.b.c.z);
                self.light_lines.push(format!(
                    "{},lamp,{},tower lamp#{},-,-,{},-,-,-,-",
                    self.id, t.label, city.lamps.len(), v3(p)
                ));
                city.lamps.push(p.extend(g));
                self.lamps_new.push(p);
                self.count.lamps_added += 1;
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
        let (mut old_boxes, mut new_boxes) = (vec![], vec![]);
        for c in &self.cuts {
            if c.removed == 0 {
                return Err(format!("{}: shell {} matched no faces", c.label, c.index));
            }
            if c.need_beacon && c.beacons == 0 {
                return Err(format!("{}: lit cut on shell {} owns no beacon", c.label, c.index));
            }
            old_boxes.push((c.lo, c.hi));
            if let Some(by) = c.by {
                new_boxes.push((c.lo + by, c.hi + by));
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
            new_boxes.push((lo, hi));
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
        for e in &self.lights_only {
            if e.hits == 0 {
                return Err(format!("{}: shell {} has no {} to edit", e.label, e.index, if e.beacons { "beacon" } else { "street lamp in reach" }));
            }
        }
        lines.extend(self.notes);
        lines.extend(self.light_lines);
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
            old_boxes,
            new_boxes,
            lights: self.count,
            picks: self.picks,
            beacons_old: self.beacons_old,
            beacons_new: self.beacons_new,
            lamps_old: self.lamps_old,
            lamps_new: self.lamps_new,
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
            lit: false,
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

    // LIGHT09 · CPU-only checks on synthetic meshes (no terrain lookups for placement).
    fn lit_city() -> (Mesh, Mesh) {
        let (mut city, page) = two_buildings();
        // Building 0 (x = 0) carries a roof beacon and a mast beacon 20 m up.
        city.lights.push([3., 40.8, 2., 0.7]);
        city.lights.push([0., 60., 0., 0.75]);
        // Street lamps: one 10 m from building 0, one far from both.
        city.lamps.push(glam::Vec4::new(20., 6., 0., 0.));
        city.lamps.push(glam::Vec4::new(50., 6., 60., 0.));
        (city, page)
    }

    #[test]
    fn light09_beacon_target_needs_a_sole_owner() {
        let (mut city, _) = lit_city();
        let pick0 = pick(&city, Target::Beacon { near: Vec3::new(100., 0., 0.), radius: 500. });
        assert_eq!(pick0, Some(0), "building 100 owns no beacon, building 0 does");
        // A beacon shared by two footprints is not a usable link.
        city.reflector(Vec3::new(1., 20., 1.), Vec3::new(10., 40., 10.), Vec3::X, [0.5; 4]);
        assert_eq!(pick(&city, Target::Beacon { near: Vec3::ZERO, radius: 500. }), None);
    }

    #[test]
    fn light09_lit_remove_counts_beacons_and_receivers_plain_remove_unchanged() {
        let (mut city, page) = lit_city();
        let rev = Revision {
            id: 21,
            ops: vec![Op::Remove { label: "lit", target: Target::Beacon { near: Vec3::ZERO, radius: 50. } }],
        };
        let mut plan = rev.resolve(&city).unwrap();
        let _ = plan.page(page);
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!(l.lights.beacons_removed, 2);
        assert_eq!(l.lights.lamp_receivers, 1);
        assert_eq!(city.lights.len(), 0);
        assert_eq!(l.picks, vec![("lit", 0)]);
        assert_eq!(l.beacons_old.len(), 2);
        // The DYN plain remove keeps the 12 m band: the mast beacon stays.
        let (mut city, page) = lit_city();
        let rev = Revision { id: 22, ops: vec![Op::Remove { label: "p", target: Target::Nearest { near: Vec3::ZERO } }] };
        let mut plan = rev.resolve(&city).unwrap();
        let _ = plan.page(page);
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!(city.lights.len(), 1);
        assert_eq!(l.lights, LightCount::default());
        assert!(l.lines.iter().any(|x| x == "22,lights,p,shell#0,-,-,-,-,lamps -0 beacons -1,-,-"));
    }

    #[test]
    fn light09_exchange_moves_each_member_once() {
        let (mut city, page) = lit_city();
        let (a, b) = (OBox::of(&city.shells[0]), OBox::of(&city.shells[1]));
        let d = Vec3::new(100., 0., 0.);
        let mut plan = Plan { id: 23, ..Default::default() };
        let mut first = Cut::new("x", 0, a, Some(d));
        first.lit = true;
        first.need_beacon = true;
        let mut second = Cut::new("x", 1, b, Some(-d));
        second.lit = true;
        plan.cuts = vec![first, second];
        let page = plan.page(page);
        assert!(page.indices.is_empty());
        plan.base(&mut city);
        let moved = plan.extra();
        assert_eq!(moved.len(), 1);
        let l = plan.finish().unwrap();
        let xs: Vec<f32> = city.shells.iter().map(|s| s.center.x).collect();
        assert_eq!(xs, vec![100., 0.]);
        assert_eq!(l.lights.beacons_moved, 2);
        assert!(city.lights.iter().all(|p| p[0] >= 100.));
        assert_eq!((l.removed, l.added), (20, 20));
    }

    #[test]
    fn light09_controls_touch_only_lights() {
        let (mut city, page) = lit_city();
        let rev = Revision {
            id: 24,
            ops: vec![Op::BeaconsOnly { label: "b", target: Target::Beacon { near: Vec3::ZERO, radius: 50. } }],
        };
        let mut plan = rev.resolve(&city).unwrap();
        let n = page.indices.len();
        assert_eq!(plan.page(page).indices.len(), n);
        plan.base(&mut city);
        assert!(plan.extra().is_empty());
        let l = plan.finish().unwrap();
        assert_eq!((l.lights.beacons_removed, city.lights.len(), city.shells.len(), city.lamps.len()), (2, 0, 2, 2));
        let (mut city, _) = lit_city();
        let rev = Revision {
            id: 25,
            ops: vec![Op::LampsOnly { label: "l", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let mut plan = rev.resolve(&city).unwrap();
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!((l.lights.lamps_removed, city.lamps.len(), city.lights.len()), (1, 1, 2));
        // No lamp in reach is an error, not a silent no-op.
        let (mut city, _) = lit_city();
        city.lamps.clear();
        let mut plan = rev.resolve(&city).unwrap();
        plan.base(&mut city);
        assert!(plan.finish().is_err());
    }

    #[test]
    fn light09_lit_tower_adds_four_beacons_two_lamps() {
        let mut city = Mesh::default();
        let mut plan = Plan { id: 26, ..Default::default() };
        plan.towers.push(Placed {
            label: "t",
            b: OBox { c: Vec3::new(5., 75., 5.), e: Vec3::new(18., 75., 18.), a: Vec2::X },
            base: 0.,
            height: 150.,
            lit: true,
        });
        plan.base(&mut city);
        let pages = plan.extra();
        let l = plan.finish().unwrap();
        assert_eq!((l.lights.beacons_added, l.lights.lamps_added), (4, 2));
        assert_eq!((city.lights.len(), city.lamps.len(), pages.len()), (4, 2, 1));
        assert!(city.lights.iter().all(|b| b[1] > 150. && OBox::of(&city.shells[0]).owns_light(beacon_at(b))));
        assert!(city.lamps.iter().all(|v| (3.5..7.).contains(&(v.y - v.w))));
    }
}
