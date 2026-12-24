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
//!
//! L12 additions (opt-in `Target::Lit`, `Op::Relight`, swap proof). LIGHT09
//! found no lamp inside any footprint, and its lamps-only edit on #2210 was
//! invisible: those lamps light only walls that the dome camera cannot see.
//! L12 owns lamps by frontage instead: a lamp belongs to the nearest shell
//! when that shell is within `OWN_GAP` (second, recorded tier `OWN_GAP_WIDE`
//! only if nothing is visible) and every other shell or screen is at least
//! `OWN_CLEAR` farther away. A `Lit` target is the shell whose owned
//! lamp lights one of its own lamp-receiving walls (part 3.5 or 1) that is
//! on screen, faces the given night camera and has a clear line of sight.
//! The cameras only choose the test object; they never cull anything.
//! Every cut also records the exact BLAS census change it implies, using the
//! trace builder's own class, tier, solidity and centroid-cell rules.
use super::{reflection::Shell, Mesh, Vertex};
use crate::period::TimeOfDay;
use glam::{Mat4, Vec2, Vec3, Vec4};
use std::collections::BTreeMap;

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
/// L12: a frontage lamp stands within this horizontal gap of its owner.
pub(crate) const OWN_GAP: f32 = 12.;
/// L12: second, deterministic tier when no 12 m frontage lamp is visible.
/// At 24 m `lamp_irradiance` still gives a wall about 0.8x the 20 m value
/// (LIGHT09's #2210 lamps stood 17.6-21.9 m from their wall).
pub(crate) const OWN_GAP_WIDE: f32 = 24.;
/// L12: every other shell or screen is at least this much farther away.
pub(crate) const OWN_CLEAR: f32 = 8.;
/// L12: smallest projected lit-wall area (pixels) that counts as visible.
const MIN_PX: f32 = 24.;
/// L12: chase aircraft bounding radius around `pose.p` for line of sight.
const PLANE_R: f32 = 9.;
/// L12: vertical field of view of `nora::camera` (39°), for pixel estimates.
const FOV_Y: f32 = 39.;
/// L12: census grid of the trace builder (64 m cells, 768 per side).
pub(crate) const CENSUS_SIDE: usize = 768;

/// L12: one night camera of the offscreen test, identical to the shot
/// camera: `clip = vp · (world − origin)`, `origin = pose.p`.
#[allow(dead_code)] // Read by the offscreen L12 test.
#[derive(Clone, Copy, Debug)]
pub(crate) struct LitView {
    pub(crate) name: &'static str,
    /// Index of this camera's shot in the test's shot list.
    pub(crate) shot: usize,
    /// World position of the eye (`pose.p + camera eye`).
    pub(crate) eye: Vec3,
    pub(crate) origin: Vec3,
    pub(crate) vp: Mat4,
    pub(crate) size: Vec2,
}

/// L12: the chosen real building and the evidence for choosing it.
#[allow(dead_code)] // Read by the offscreen L12 test.
#[derive(Clone, Debug, Default)]
pub(crate) struct LitPick {
    pub(crate) shell: usize,
    /// Every lamp owned by the shell (frontage rule), in map order.
    pub(crate) lamps: Vec<usize>,
    /// Owned lamps whose lit wall is visible in the chosen view.
    pub(crate) seen: Vec<usize>,
    pub(crate) view: &'static str,
    pub(crate) shot: usize,
    /// Outward normal (xz) of the lit wall and a point on it.
    pub(crate) face: Vec2,
    pub(crate) lit: Vec3,
    pub(crate) street: f32,
    /// Estimated projected area (px) of the lit walls in the chosen view.
    pub(crate) px: f32,
    /// No other shell or screen within `LAMP_REACH` of a seen lamp.
    pub(crate) sole: bool,
    /// Structural triangles of the shell, and those in classes 0, 1, 2.
    pub(crate) tris: usize,
    pub(crate) blas_classes: [usize; 4],
    /// Lamp-receiving wall triangles (part 3.5 or 1) facing a seen lamp.
    pub(crate) walls: usize,
    /// World AABB of the shell (footprint corners, base to roof).
    pub(crate) lo: Vec3,
    pub(crate) hi: Vec3,
}

#[derive(Clone, Copy, Debug)]
pub(crate) enum Target {
    /// Tallest reflection shell (one real building) within `radius` of `near`.
    Tallest { near: Vec3, radius: f32, min_height: f32 },
    /// Shell nearest to `near`, for a manual pick from a screenshot.
    Nearest { near: Vec3 },
    /// LIGHT09: shell nearest to `near` (within `radius`) that is the only
    /// owner of at least one obstruction beacon. Makes the cut a lit cut.
    Beacon { near: Vec3, radius: f32 },
    /// L12: the real building whose owned street lamp visibly lights its own
    /// wall in one of `Revision::views` (lamps within `radius` of an eye).
    Lit { radius: f32 },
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
    /// L12: `Swap` that records why every candidate was rejected. With
    /// `fallback`, a failed exchange becomes a chain of two real moves: `a`
    /// to the first free dry site, the nearest fitting partner onto `a`'s
    /// old site. Without a fitting partner it is an error with the proof.
    SwapOr { label: &'static str, a: Target, radius: f32, fallback: bool },
    /// L12: keep the building; retire its owned lamps and install two new
    /// lamps in front of the lit wall (same street level, 6 m poles).
    Relight { label: &'static str, target: Target },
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
    /// L12: night cameras for `Target::Lit` (empty for every other target).
    pub(crate) views: Vec<LitView>,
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
    /// L12: the chosen lit building, when a `Lit` target was resolved.
    pub(crate) lit: Option<LitPick>,
    /// L12: expected BLAS census change: (cell, desktop tier, mobile tier,
    /// triangles). Cells are 64 m on the trace builder's 768² grid.
    pub(crate) blas: Vec<(u32, u8, u8, i64)>,
    /// L12: `Some("chain")` when a failed exchange was replaced.
    pub(crate) substitute: Option<&'static str>,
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
    /// L12: footprint point nearest to `p` (xz) and the outward normal of
    /// that wall. `p` must lie outside the footprint.
    fn nearest_face(&self, p: Vec3) -> (Vec2, Vec2) {
        let side = Vec2::new(self.a.y, -self.a.x);
        let d = Vec2::new(p.x - self.c.x, p.z - self.c.z);
        let (u, v) = (d.dot(self.a), d.dot(side));
        let q = Vec2::new(self.c.x, self.c.z)
            + self.a * u.clamp(-self.e.x, self.e.x)
            + side * v.clamp(-self.e.z, self.e.z);
        let n = if u.abs() - self.e.x >= v.abs() - self.e.z { self.a * u.signum() } else { side * v.signum() };
        (q, n)
    }
    /// L12: half length of the wall whose outward normal is `n`.
    fn half_wall(&self, n: Vec2) -> f32 {
        if n.dot(self.a).abs() > 0.5 {
            self.e.z
        } else {
            self.e.x
        }
    }
    /// L12: the open segment `from → to` passes through the box (shrunk by
    /// `inset` metres), in the box frame (slab test).
    fn blocks(&self, from: Vec3, to: Vec3, inset: f32) -> bool {
        let side = Vec2::new(self.a.y, -self.a.x);
        let local = |p: Vec3| {
            let d = Vec2::new(p.x - self.c.x, p.z - self.c.z);
            Vec3::new(d.dot(self.a), p.y - self.c.y, d.dot(side))
        };
        let (o, t) = (local(from), local(to));
        let dir = t - o;
        let half = (self.e - Vec3::splat(inset)).max(Vec3::splat(0.01));
        let (mut lo, mut hi) = (1.0e-3f32, 1. - 1.0e-3);
        for k in 0..3 {
            if dir[k].abs() < 1.0e-6 {
                if o[k].abs() > half[k] {
                    return false;
                }
                continue;
            }
            let (a, b) = ((-half[k] - o[k]) / dir[k], (half[k] - o[k]) / dir[k]);
            lo = lo.max(a.min(b));
            hi = hi.min(a.max(b));
            if lo > hi {
                return false;
            }
        }
        true
    }
    /// L12: world AABB from the footprint corners, base to roof.
    fn aabb(&self) -> (Vec3, Vec3) {
        let c = self.corners();
        let lo = c.iter().fold(Vec2::splat(f32::INFINITY), |a, p| a.min(*p));
        let hi = c.iter().fold(Vec2::splat(f32::NEG_INFINITY), |a, p| a.max(*p));
        (Vec3::new(lo.x, self.bottom(), lo.y), Vec3::new(hi.x, self.c.y + self.e.y, hi.y))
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
    /// L12: lamps owned by frontage (indices into the unedited lamp list).
    /// `None` keeps the LIGHT09/DYN positional rule for this cut.
    own_lamps: Option<Vec<usize>>,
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
    /// L12: remove exactly these lamps (unedited indices) instead of every
    /// lamp in reach; `relight` lamps are installed afterwards.
    owned: Option<Vec<usize>>,
    relight: Vec<Vec4>,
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
    /// L12: resolved once per revision; every `Lit` op uses the same pick.
    lit: Option<LitPick>,
    /// L12: frontage owner of every lamp (unedited indices).
    owner: Vec<Option<usize>>,
    /// L12: expected census change keyed by (cell, desktop tier, mobile tier).
    blas: BTreeMap<(u32, u8, u8), i64>,
    substitute: Option<&'static str>,
    lit_lines: Vec<String>,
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
// L12: LIGHT09 `fits` is replaced by `fits_why` (same rule, with a reason).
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
        // L12: needs cameras and pages; resolved by `Plan::lit_target`.
        Target::Lit { .. } => None,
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

// ---------------------------------------------------------------- L12 ---
// The next five functions mirror `apple::trace` exactly (class_of,
// add_buildings' scenery-only range lookup, trace_tier, solid and the
// centroid cell), so the expected BLAS census can be compared cell by cell
// with the census of the real trace set.

/// `trace::class_of`.
fn rt_class_of(reach: f32) -> usize {
    if !reach.is_finite() {
        0
    } else if reach > 7500. {
        1
    } else if reach > 3750. {
        2
    } else {
        3
    }
}
/// `TraceBuilder::add_buildings`: only `scenery` ranges carry a class, and
/// class-0 ranges are dropped from the lookup.
fn rt_class(m: &Mesh, first: u32) -> usize {
    m.scenery
        .iter()
        .map(|t| (t, rt_class_of(t.reach)))
        .filter(|(t, c)| *c != 0 && t.far.contains(&first))
        .min_by_key(|(t, _)| t.far.start)
        .map_or(0, |(_, c)| c)
}
/// `trace::trace_tier` for a cap below 7.5 M (mobile). Desktop tier = class.
fn rt_tier_low(class: usize, v: &Vertex) -> usize {
    if class < 2 {
        return class;
    }
    if class == 2 && (3.495..3.535).contains(&v.part) && matches!(v.paint[3], 6. | 35. | 39. | 43. | 44.) {
        return 2;
    }
    class + 1
}
/// `trace::solid`.
fn rt_solid(v: &[Vertex; 3]) -> bool {
    let p = v.map(|a| Vec3::from(a.p));
    p.iter().all(|q| q.is_finite()) && (p[1] - p[0]).cross(p[2] - p[0]).length_squared() > 1e-10
}
/// Census cell of a triangle: centroid on the 64 m reflection grid.
pub(crate) fn census_cell(a: Vec3, b: Vec3, c: Vec3) -> u32 {
    let m = (a + b + c) / 3.;
    let bin = |x: f32| (((x + 24576.) / 64.).floor() as i64).clamp(0, CENSUS_SIDE as i64 - 1) as u32;
    bin(m.x) + CENSUS_SIDE as u32 * bin(m.z)
}

/// L12: why a footprint does not fit at a site (`fits` with a reason).
fn fits_why(city: &Mesh, b: &OBox, skip: &[usize]) -> Result<f32, String> {
    let pts = b.corners();
    let centre = Vec2::new(b.c.x, b.c.z);
    if !pts.iter().copied().chain(std::iter::once(centre)).all(dry) {
        return Err("wet-or-reserved".into());
    }
    let hs = pts.map(ground);
    let lo = hs.iter().copied().fold(f32::INFINITY, f32::min);
    let hi = hs.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    if hi - lo > 15. {
        return Err(format!("slope {:.1}m", hi - lo));
    }
    let reach = b.radius() + 2.;
    let blocked = city.shells.iter().enumerate().find(|(i, s)| {
        let o = OBox::of(s);
        !skip.contains(i) && Vec2::new(o.c.x - b.c.x, o.c.z - b.c.z).length() < reach + o.radius() && b.overlaps(&o, 1.)
    });
    match blocked {
        Some((i, _)) => Err(format!("blocked-by#{i}")),
        None => Ok(lo),
    }
}

/// L12: frontage owner of every lamp, or `None` when ambiguous or far.
fn frontage_owners(city: &Mesh, own_gap: f32) -> Vec<Option<usize>> {
    let boxes: Vec<OBox> = city.shells.iter().map(OBox::of).collect();
    let screens: Vec<OBox> = city.screens.iter().map(OBox::of).collect();
    city.lamps
        .iter()
        .map(|l| {
            let p = l.truncate();
            if !p.is_finite() {
                return None;
            }
            let (mut best, mut first, mut second) = (usize::MAX, f32::INFINITY, f32::INFINITY);
            for (i, b) in boxes.iter().enumerate() {
                // Cheap reject before the exact gap.
                if Vec2::new(b.c.x - p.x, b.c.z - p.z).length() - b.radius() > LAMP_REACH + OWN_CLEAR {
                    continue;
                }
                let g = b.gap(p);
                if g < first {
                    (second, first, best) = (first, g, i);
                } else if g < second {
                    second = g;
                }
            }
            let screen = screens.iter().map(|b| b.gap(p)).fold(f32::INFINITY, f32::min);
            (best != usize::MAX && first > 0.5 && first <= own_gap && second >= first + OWN_CLEAR && screen >= first + OWN_CLEAR)
                .then_some(best)
        })
        .collect()
}

/// L12: other shells and screens within `LAMP_REACH` of a lamp.
fn receivers(city: &Mesh, p: Vec3, skip: usize) -> usize {
    let near = |o: &OBox| o.gap(p) < LAMP_REACH;
    city.shells.iter().enumerate().filter(|&(i, s)| i != skip && near(&OBox::of(s))).count()
        + city.screens.iter().filter(|s| near(&OBox::of(s))).count()
}

struct Seen {
    lamp: usize,
    shell: usize,
    view: usize,
    q: Vec2,
    face: Vec2,
    street: f32,
    px: f32,
    sole: bool,
}

/// L12: choose the `Lit` building. Every stage is counted, so a failure
/// carries its proof. `pages` are the decoded district pages and the base
/// mesh is scanned too; both are only read.
fn survey_lit(
    city: &Mesh,
    pages: &[Mesh],
    views: &[LitView],
    radius: f32,
    owner: &[Option<usize>],
) -> Result<(LitPick, Vec<String>), String> {
    if views.is_empty() {
        return Err("Lit target without a night view".into());
    }
    if pages.is_empty() {
        return Err("Lit target without decoded pages".into());
    }
    let boxes: Vec<OBox> = city.shells.iter().chain(&city.screens).map(OBox::of).collect();
    let focal = |v: &LitView| v.size.y * 0.5 / (FOV_Y.to_radians() * 0.5).tan();
    let clear = |v: &LitView, q: Vec3, skip: usize| -> bool {
        // Chase aircraft in front of the lens.
        let seg = q - v.eye;
        let t = ((v.origin - v.eye).dot(seg) / seg.length_squared()).clamp(0., 1.);
        if (v.eye + seg * t).distance(v.origin) < PLANE_R {
            return false;
        }
        // Terrain along the sight line.
        for s in 1..48 {
            let r = v.eye + seg * (s as f32 / 48.);
            if r.y < ground(Vec2::new(r.x, r.z)) - 0.5 {
                return false;
            }
        }
        // Every other shell and screen (the owner itself is the target).
        !boxes.iter().enumerate().any(|(i, b)| {
            i != skip
                && Vec2::new(b.c.x - (v.eye.x + q.x) * 0.5, b.c.z - (v.eye.z + q.z) * 0.5).length()
                    <= b.radius() + seg.length() * 0.5 + 1.
                && b.blocks(v.eye, q, 0.5)
        })
    };
    // stages: lamps, near an eye, owned, wall at street level, faces a
    // camera, on screen, clear sight, big enough, lamp-lit wall faces.
    let mut n = [0usize; 9];
    let mut seen: Vec<Seen> = vec![];
    for (k, l) in city.lamps.iter().enumerate() {
        n[0] += 1;
        let p = l.truncate();
        if !views.iter().any(|v| Vec2::new(p.x - v.eye.x, p.z - v.eye.z).length() <= radius) {
            continue;
        }
        n[1] += 1;
        let Some(i) = owner.get(k).copied().flatten() else { continue };
        n[2] += 1;
        let b = OBox::of(&city.shells[i]);
        let street = l.w;
        if b.bottom() > street + 3. || b.c.y + b.e.y < street + 6. {
            continue;
        }
        n[3] += 1;
        let (q, face) = b.nearest_face(p);
        let mut best: Option<Seen> = None;
        let mut stage = [false; 3];
        for (vi, v) in views.iter().enumerate() {
            if face.dot(Vec2::new(v.eye.x - q.x, v.eye.z - q.y)) <= 0. {
                continue;
            }
            stage[0] = true;
            for h in [3f32, 9.] {
                let w = Vec3::new(q.x + face.x * 0.3, street + h, q.y + face.y * 0.3);
                let c = v.vp * (w - v.origin).extend(1.);
                if c.w <= 0.5 || (c.x / c.w).abs() > 0.92 || (c.y / c.w).abs() > 0.92 {
                    continue;
                }
                stage[1] = true;
                if !clear(v, w, i) {
                    continue;
                }
                stage[2] = true;
                let d = w.distance(v.eye);
                let cos = face.dot(Vec2::new(v.eye.x - w.x, v.eye.z - w.z).normalize_or_zero()).max(0.);
                let lit_w = (2. * b.half_wall(face)).min(24.);
                let px = (focal(v) / d).powi(2) * lit_w * 12. * cos;
                if best.as_ref().map_or(true, |s| px > s.px) {
                    let sole = receivers(city, p, i) == 0;
                    best = Some(Seen { lamp: k, shell: i, view: vi, q, face, street, px, sole });
                }
            }
        }
        n[4] += usize::from(stage[0]);
        n[5] += usize::from(stage[1]);
        n[6] += usize::from(stage[2]);
        if let Some(s) = best.filter(|s| s.px >= MIN_PX) {
            n[7] += 1;
            seen.push(s);
        }
    }
    // Faces of every candidate shell: structural triangles held by the box
    // (the same rule that cuts them), their trace classes, and the
    // lamp-receiving walls (part 3.5 or 1) facing each seen lamp.
    let shells: Vec<usize> = {
        let mut v: Vec<usize> = seen.iter().map(|s| s.shell).collect();
        v.sort_unstable();
        v.dedup();
        v
    };
    let mut grid: std::collections::HashMap<u32, Vec<usize>> = Default::default();
    for (ci, &i) in shells.iter().enumerate() {
        let (lo, hi) = OBox::of(&city.shells[i]).aabb();
        let (lo, hi) = (lo - Vec3::splat(MARGIN), hi + Vec3::splat(MARGIN));
        let (a, b) = (census_cell(lo, lo, lo), census_cell(hi, hi, hi));
        let side = CENSUS_SIDE as u32;
        for z in a / side..=b / side {
            for x in a % side..=b % side {
                grid.entry(x + side * z).or_default().push(ci);
            }
        }
    }
    let mut tris = vec![0usize; shells.len()];
    let mut classes = vec![[0usize; 4]; shells.len()];
    let mut walls = vec![0usize; seen.len()];
    for m in pages.iter().chain(std::iter::once(city)) {
        for (t, tri) in m.indices.chunks_exact(3).enumerate() {
            let Some(v) = corners(m, tri) else { continue };
            let p = v.map(|x| Vec3::from(x.p));
            let Some(list) = grid.get(&census_cell(p[0], p[0], p[0])) else { continue };
            if !structural(&v[0]) {
                continue;
            }
            let top = p[0].y.max(p[1].y).max(p[2].y);
            for &ci in list {
                let b = OBox::of(&city.shells[shells[ci]]);
                if !(top > b.bottom() + 1. && p.iter().all(|&q| b.holds(q, MARGIN, ABOVE))) {
                    continue;
                }
                tris[ci] += 1;
                if rt_solid(&v) {
                    classes[ci][rt_class(m, 3 * t as u32).min(3)] += 1;
                }
                let part = v[0].part;
                if !((3.495..3.535).contains(&part) || part == 1.) {
                    break;
                }
                let nn = (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero();
                let mid = (p[0] + p[1] + p[2]) / 3.;
                for (si, s) in seen.iter().enumerate() {
                    if s.shell == shells[ci]
                        && nn.y.abs() < 0.7
                        && Vec2::new(nn.x, nn.z).dot(s.face).abs() > 0.6
                        && Vec2::new(mid.x - s.q.x, mid.z - s.q.y).length() < 14.
                        && p.iter().any(|q| q.y < s.street + 20.)
                        && p.iter().any(|q| q.y > s.street)
                    {
                        walls[si] += 1;
                    }
                }
                break;
            }
        }
    }
    for (si, w) in walls.iter().enumerate() {
        n[8] += usize::from(*w > 0 && seen[si].px >= MIN_PX);
    }
    // Score per shell and view; prefer a BLAS member, then a sole receiver.
    let mut best: Option<(bool, bool, f32, usize, usize)> = None; // blas, sole, px, shell, view
    let mut table: Vec<(f32, String)> = vec![];
    for (ci, &i) in shells.iter().enumerate() {
        for vi in 0..views.len() {
            let mine: Vec<usize> =
                (0..seen.len()).filter(|&s| seen[s].shell == i && seen[s].view == vi && walls[s] > 0).collect();
            if mine.is_empty() {
                continue;
            }
            let px: f32 = mine.iter().map(|&s| seen[s].px).sum();
            let sole = mine.iter().any(|&s| seen[s].sole);
            let blas = classes[ci][..3].iter().sum::<usize>() > 0;
            table.push((
                px,
                format!(
                    "shell#{i};{};px={px:.0};sole={sole};tris={};classes={:?};lamps={}",
                    views[vi].name,
                    tris[ci],
                    classes[ci],
                    mine.iter().map(|&s| seen[s].lamp.to_string()).collect::<Vec<_>>().join("+")
                ),
            ));
            let key = (blas, sole, px, i, vi);
            let better = match best {
                None => true,
                Some(b) => (key.0, key.1).cmp(&(b.0, b.1)).then(key.2.total_cmp(&b.2)).then(b.3.cmp(&key.3)).is_gt(),
            };
            if better {
                best = Some(key);
            }
        }
    }
    let survey = format!(
        "lamps={};near={};owned={};street-wall={};facing={};on-screen={};clear={};large={};lit-walls={};candidates={}",
        n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7], n[8], table.len()
    );
    let Some((_, sole, px, shell, vi)) = best else {
        return Err(format!("no real building with a visible owned street lamp: {survey}"));
    };
    let ci = shells.binary_search(&shell).unwrap_or(0);
    let mine: Vec<usize> = (0..seen.len())
        .filter(|&s| seen[s].shell == shell && seen[s].view == vi && walls[s] > 0)
        .collect();
    let top = mine.iter().copied().max_by(|&a, &b| seen[a].px.total_cmp(&seen[b].px)).unwrap_or(0);
    let b = OBox::of(&city.shells[shell]);
    let (lo, hi) = b.aabb();
    let pick = LitPick {
        shell,
        lamps: (0..owner.len()).filter(|&k| owner[k] == Some(shell)).collect(),
        seen: mine.iter().map(|&s| seen[s].lamp).collect(),
        view: views[vi].name,
        shot: views[vi].shot,
        face: seen[top].face,
        lit: Vec3::new(seen[top].q.x, seen[top].street + 3., seen[top].q.y),
        street: seen[top].street,
        px,
        sole,
        tris: tris[ci],
        blas_classes: classes[ci],
        walls: mine.iter().map(|&s| walls[s]).sum(),
        lo,
        hi,
    };
    table.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut lines = vec![survey];
    lines.extend(table.into_iter().take(12).map(|(_, t)| t));
    Ok((pick, lines))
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
    #[cfg_attr(not(test), allow(dead_code))] // The scene calls `resolve_with`.
    pub(crate) fn resolve(&self, city: &Mesh) -> Result<Plan, String> {
        self.resolve_with(city, &[])
    }
    /// L12: `pages` are the decoded district pages (read only). Only
    /// `Target::Lit` reads them; every other target behaves as before.
    pub(crate) fn resolve_with(&self, city: &Mesh, pages: &[Mesh]) -> Result<Plan, String> {
        let mut plan = Plan { id: self.id, ..Default::default() };
        let mut taken: Vec<OBox> = vec![];
        let views = &self.views[..];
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
                    plan.swap(city, pages, views, &mut taken, label, a, radius, None)?;
                }
                Op::SwapOr { label, a, radius, fallback } => {
                    plan.swap(city, pages, views, &mut taken, label, a, radius, Some(fallback))?;
                }
                Op::BeaconsOnly { label, target } | Op::LampsOnly { label, target } | Op::Relight { label, target } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    if plan.lights_only.iter().any(|e| e.index == index) {
                        return Err(format!("{label}: shell {index} already has a light edit"));
                    }
                    let beacons = matches!(op, Op::BeaconsOnly { .. });
                    let relight = matches!(op, Op::Relight { .. });
                    let lit = matches!(target, Target::Lit { .. });
                    if relight && !lit {
                        return Err(format!("{label}: relight needs a Lit target"));
                    }
                    plan.picks.push((label, index));
                    let b = OBox::of(&city.shells[index]);
                    let owned = (lit && !beacons).then(|| plan.lit.as_ref().map(|p| p.lamps.clone()).unwrap_or_default());
                    let relight = if relight { plan.relight_lamps(&b) } else { vec![] };
                    plan.lights_only.push(LightEdit { label, index, b, beacons, hits: 0, owned, relight });
                }
                Op::Remove { label, target } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    let b = OBox::of(&city.shells[index]);
                    taken.push(b);
                    let mut cut = Cut::new(label, index, b, None);
                    plan.mark(&mut cut, target);
                    plan.cuts.push(cut);
                }
                Op::Move { label, target, along } => {
                    let index = plan.take(city, pages, views, label, target)?;
                    // L12: a zero axis on a Lit target slides along the lit wall.
                    let along = match (&plan.lit, along == Vec3::ZERO) {
                        (Some(p), true) if matches!(target, Target::Lit { .. }) => Vec3::new(-p.face.y, 0., p.face.x),
                        _ => along,
                    };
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
                    plan.mark(&mut cut, target);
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
            own_lamps: None,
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
    /// L12: `claim`, with `Target::Lit` resolved once per revision.
    fn take(&mut self, city: &Mesh, pages: &[Mesh], views: &[LitView], label: &str, target: Target) -> Result<usize, String> {
        let Target::Lit { radius } = target else {
            return self.claim(city, label, target);
        };
        if self.lit.is_none() {
            // Strict frontage first; the wide tier only when nothing is seen.
            let mut proof = vec![];
            let mut found = None;
            for gap in [OWN_GAP, OWN_GAP_WIDE] {
                let owner = frontage_owners(city, gap);
                match survey_lit(city, pages, views, radius, &owner) {
                    Ok(r) => {
                        found = Some((gap, owner, r));
                        break;
                    }
                    Err(e) => proof.push(format!("gap {gap} m: {e}")),
                }
            }
            let Some((gap, owner, (pick, lines))) = found else {
                return Err(format!("{label}: {}", proof.join(" | ")));
            };
            self.owner = owner;
            for p in proof {
                self.lit_lines.push(format!("{},lit-survey,{label},{},-,-,-,-,-,-,-", self.id, p.replace(',', ";")));
            }
            self.lit_lines.push(format!("{},lit-ownership,{label},frontage gap<={gap}m clear>={OWN_CLEAR}m,-,-,-,-,-,-,-", self.id));
            for line in lines {
                self.lit_lines.push(format!("{},lit-survey,{label},{},-,-,-,-,-,-,-", self.id, line.replace(',', ";")));
            }
            self.lit_lines.push(format!(
                "{},lit-pick,{label},shell#{} view={} shot={},{},{},-,-,{},px={:.0} sole={},lamps={} seen={} walls={} classes={:?}",
                self.id,
                pick.shell,
                pick.view,
                pick.shot,
                v3(pick.lo),
                v3(pick.hi),
                pick.tris,
                pick.px,
                pick.sole,
                pick.lamps.iter().map(|k| k.to_string()).collect::<Vec<_>>().join("+"),
                pick.seen.iter().map(|k| k.to_string()).collect::<Vec<_>>().join("+"),
                pick.walls,
                pick.blas_classes
            ));
            self.lit = Some(pick);
        }
        let index = self.lit.as_ref().map_or(usize::MAX, |p| p.shell);
        if self.cuts.iter().any(|c| c.index == index) {
            return Err(format!("{label}: shell {index} is already edited in this revision"));
        }
        Ok(index)
    }
    /// LIGHT09 beacon cuts keep their rule; L12 lit cuts own frontage lamps.
    fn mark(&mut self, cut: &mut Cut, target: Target) {
        match target {
            Target::Beacon { .. } => {
                cut.lit = true;
                cut.need_beacon = true;
            }
            Target::Lit { .. } => {
                cut.lit = true;
                cut.own_lamps = Some(self.owned_by(cut.index));
            }
            _ => return,
        }
        self.picks.push((cut.label, cut.index));
    }
    /// L12: frontage lamps of shell `i` (empty before any `Lit` survey).
    fn owned_by(&self, i: usize) -> Vec<usize> {
        (0..self.owner.len()).filter(|&k| self.owner[k] == Some(i)).collect()
    }
    /// L12: two new 6 m lamps, 5 m in front of the lit wall, ±10 m from its
    /// centre (one centred lamp on a short wall), at the old street level.
    fn relight_lamps(&self, b: &OBox) -> Vec<Vec4> {
        let Some(p) = &self.lit else { return vec![] };
        let along = Vec2::new(-p.face.y, p.face.x);
        let depth = if p.face.dot(b.a).abs() > 0.5 { b.e.x } else { b.e.z };
        let centre = Vec2::new(b.c.x, b.c.z) + p.face * (depth + 5.);
        let off = (b.half_wall(p.face) - 3.).min(10.);
        let spots: Vec<f32> = if off < 2. { vec![0.] } else { vec![-off, off] };
        spots
            .into_iter()
            .map(|s| {
                let q = centre + along * s;
                Vec4::new(q.x, p.street + 6., q.y, p.street)
            })
            .collect()
    }
    /// LIGHT09 `Swap` (no proof, same error) and L12 `SwapOr` (proof lines,
    /// optional chain substitute). Lit cuts carry their frontage lamps.
    #[allow(clippy::too_many_arguments)]
    fn swap(
        &mut self,
        city: &Mesh,
        pages: &[Mesh],
        views: &[LitView],
        taken: &mut Vec<OBox>,
        label: &'static str,
        a: Target,
        radius: f32,
        proof: Option<bool>,
    ) -> Result<(), String> {
        let ia = self.take(city, pages, views, label, a)?;
        let ba = OBox::of(&city.shells[ia]);
        let beacon_rule = matches!(a, Target::Beacon { .. });
        let lit = beacon_rule || matches!(a, Target::Lit { .. });
        let flat = |o: &OBox| Vec2::new(o.c.x - ba.c.x, o.c.z - ba.c.z).length();
        // shells, not edited, footprint ratio, distance band, beacon-free,
        // sites untaken, `a` fits at the partner, partner fits at `a`.
        let mut n = [0usize; 8];
        let mut why: Vec<(f32, usize, String)> = vec![];
        let mut order: Vec<usize> = vec![];
        for j in 0..city.shells.len() {
            n[0] += 1;
            if j == ia || self.cuts.iter().any(|c| c.index == j) {
                continue;
            }
            n[1] += 1;
            let o = OBox::of(&city.shells[j]);
            let (r, d) = (o.radius() / ba.radius(), flat(&o));
            if !(0.75..=1.33).contains(&r) {
                if d <= radius.min(250.) {
                    why.push((d, j, format!("footprint-ratio {r:.2}")));
                }
                continue;
            }
            n[2] += 1;
            if d < ba.radius() + o.radius() + 10. || d > radius {
                if d <= radius {
                    why.push((d, j, format!("too-close {d:.0}m")));
                }
                continue;
            }
            n[3] += 1;
            order.push(j);
        }
        order.sort_by(|&x, &y| {
            flat(&OBox::of(&city.shells[x]))
                .total_cmp(&flat(&OBox::of(&city.shells[y])))
                .then(x.cmp(&y))
        });
        let mut found: Option<(usize, OBox, Vec3, Vec3)> = None;
        let mut chain: Option<(usize, OBox, Vec3)> = None;
        for &j in &order {
            let bb = OBox::of(&city.shells[j]);
            let d = flat(&bb);
            // A beacon partner must not carry a beacon of its own (LIGHT09).
            if beacon_rule && city.lights.iter().any(|l| bb.owns_light(beacon_at(l))) {
                why.push((d, j, "owns-beacon".into()));
                continue;
            }
            n[4] += 1;
            let dv = Vec3::new(bb.c.x - ba.c.x, 0., bb.c.z - ba.c.z);
            let (to_b, to_a) = (ba.shifted(dv), bb.shifted(-dv));
            if taken.iter().any(|t| t.overlaps(&to_b, 1.) || t.overlaps(&to_a, 1.)) {
                why.push((d, j, "site-taken".into()));
                continue;
            }
            n[5] += 1;
            let there = fits_why(city, &to_b, &[ia, j]);
            let here = fits_why(city, &to_a, &[ia, j]);
            n[6] += usize::from(there.is_ok());
            n[7] += usize::from(here.is_ok());
            if let (Ok(lo_b), Ok(lo_a)) = (&there, &here) {
                found = Some((j, bb, Vec3::new(dv.x, lo_b - lowest(&ba), dv.z), Vec3::new(-dv.x, lo_a - lowest(&bb), -dv.z)));
                break;
            }
            if let (None, Ok(lo_a)) = (&chain, &here) {
                chain = Some((j, bb, Vec3::new(-dv.x, lo_a - lowest(&bb), -dv.z)));
            }
            let text = |r: &Result<f32, String>| r.as_ref().map_or_else(|e| e.clone(), |_| "ok".to_string());
            why.push((d, j, format!("a-at-partner:{} partner-at-a:{}", text(&there), text(&here))));
        }
        why.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1.cmp(&y.1)));
        let summary = format!(
            "shells={} other={} ratio={} band={} beacon-free={} untaken={} a-fits-there={} partner-fits-here={}",
            n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7]
        );
        if proof.is_some() {
            self.lit_lines.push(format!("{},swap-proof,{label},shell#{ia},-,-,-,-,-,{summary},radius={radius}", self.id));
            for (d, j, w) in why.iter().take(10) {
                self.lit_lines.push(format!("{},swap-reject,{label},shell#{j},-,-,-,-,{d:.0}m,{},-", self.id, w.replace(',', ";")));
            }
        }
        let own = |plan: &Plan, i: usize| if matches!(a, Target::Lit { .. }) { Some(plan.owned_by(i)) } else { None };
        let (j, bb, by_a, by_b) = match (found, chain, proof) {
            (Some(f), _, _) => f,
            (None, Some((j, bb, by_b)), Some(true)) => {
                // Chain substitute: `a` to the first free dry site (searched
                // towards the partner), the partner onto `a`'s old site.
                let mut avoid = taken.clone();
                avoid.extend([ba, bb, bb.shifted(by_b)]);
                let along = Vec3::new(bb.c.x - ba.c.x, 0., bb.c.z - ba.c.z);
                let step = 2. * ba.radius() + 16.;
                let (dest, lo) = search(city, &avoid, ba, along, step, Some(ia), true).ok_or_else(|| {
                    format!("{label}: no exchange partner and no free site for shell {ia} within the search: {summary}")
                })?;
                self.substitute = Some("chain");
                self.lit_lines.push(format!(
                    "{},swap-substitute,{label},chain shell#{ia}->free site; shell#{j}->site of #{ia},-,-,-,-,-,{summary},-",
                    self.id
                ));
                (j, bb, Vec3::new(dest.c.x - ba.c.x, lo - lowest(&ba), dest.c.z - ba.c.z), by_b)
            }
            _ => {
                let extra = if proof.is_some() { format!(": {summary}") } else { String::new() };
                return Err(format!("{label}: no exchange partner within {radius} m of shell {ia}{extra}"));
            }
        };
        for b in [ba, bb, ba.shifted(by_a), bb.shifted(by_b)] {
            taken.push(b);
        }
        let mut first = Cut::new(label, ia, ba, Some(by_a));
        first.lit = lit;
        first.need_beacon = beacon_rule;
        first.own_lamps = own(self, ia);
        let mut second = Cut::new(label, j, bb, Some(by_b));
        second.lit = lit;
        second.own_lamps = own(self, j);
        self.picks.push((label, ia));
        self.picks.push((label, j));
        self.cuts.push(first);
        self.cuts.push(second);
        Ok(())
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
            // L12: the trace builder would have held this face here.
            if rt_solid(&v) {
                let class = rt_class(&m, 3 * t as u32);
                let p = v.map(|x| Vec3::from(x.p));
                self.census(census_cell(p[0], p[1], p[2]), class, &v[0], -1);
            }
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
        // L12: a lit cut also owns its frontage lamps; the positional rule
        // still applies to every cut (identical to LIGHT09/DYN without them).
        let lamp_of: Vec<Option<usize>> = city
            .lamps
            .iter()
            .enumerate()
            .map(|(k, l)| {
                cuts.iter()
                    .position(|c| c.own_lamps.as_ref().is_some_and(|v| v.contains(&k)))
                    .or_else(|| first(l.truncate(), true))
            })
            .collect();
        let light_of: Vec<Option<usize>> = city.lights.iter().map(|l| first(beacon_at(l), true)).collect();
        // L12: owned-lamp light edits, decided on the unedited lamp list.
        let lamp_edit: Vec<Option<usize>> = (0..city.lamps.len())
            .map(|k| {
                if lamp_of[k].is_some() {
                    return None;
                }
                self.lights_only.iter().position(|e| e.owned.as_ref().is_some_and(|v| v.contains(&k)))
            })
            .collect();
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
        if lamp_edit.iter().all(Option::is_none) {
            edit(&mut city.lamps, &lamp_of, &cuts, |l, by| *l += by.extend(by.y));
        } else {
            // Same as `edit`, plus the owned-lamp light edits in one pass.
            let old = std::mem::take(&mut city.lamps);
            for (k, mut l) in old.into_iter().enumerate() {
                if let Some(ci) = lamp_of[k] {
                    if let Some(by) = cuts[ci].by {
                        l += by.extend(by.y);
                        city.lamps.push(l);
                    }
                    continue;
                }
                if let Some(ei) = lamp_edit[k] {
                    let e = &mut self.lights_only[ei];
                    e.hits += 1;
                    let p = l.truncate();
                    self.count.lamps_removed += 1;
                    self.lamps_old.push(p);
                    self.light_lines.push(format!(
                        "{},lamp,{},shell#{} lamp#{k} owned street={:.1},{},-,-,-,-,-,-",
                        self.id, e.label, e.index, l.w, v3(p)
                    ));
                    continue;
                }
                city.lamps.push(l);
            }
        }
        edit(&mut city.lights, &light_of, &cuts, |l, by| {
            let q = beacon_at(l) + by;
            [l[0], l[1], l[2]] = q.to_array();
        });
        self.cuts = cuts;
        let mut edits = std::mem::take(&mut self.lights_only);
        for e in &mut edits {
            if e.owned.is_some() {
                // L12: owned lamps were removed above; install the new ones.
                for (j, l) in e.relight.iter().enumerate() {
                    let p = l.truncate();
                    self.light_lines.push(format!(
                        "{},lamp,{},shell#{} relight#{j} lamp#{} street={:.1},-,-,{},-,-,-,-",
                        self.id, e.label, e.index, city.lamps.len(), l.w, v3(p)
                    ));
                    city.lamps.push(*l);
                    self.lamps_new.push(p);
                    self.count.lamps_added += 1;
                }
                continue;
            }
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
        // L12: what the trace builder will hold from the new pages.
        for m in &out {
            for (t, tri) in m.indices.chunks_exact(3).enumerate() {
                let Some(v) = corners(m, tri) else { continue };
                if !structural(&v[0]) || !rt_solid(&v) {
                    continue;
                }
                let p = v.map(|x| Vec3::from(x.p));
                self.census(census_cell(p[0], p[1], p[2]), rt_class(m, 3 * t as u32), &v[0], 1);
            }
        }
        out
    }
    /// L12: one expected census entry, with both tier rules.
    fn census(&mut self, cell: u32, class: usize, v: &Vertex, delta: i64) {
        let key = (cell, class.min(255) as u8, rt_tier_low(class, v).min(255) as u8);
        *self.blas.entry(key).or_insert(0) += delta;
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
            if e.hits == 0 && e.owned.is_some() {
                return Err(format!("{}: shell {} has no owned street lamp to edit", e.label, e.index));
            }
            if e.hits == 0 && e.owned.is_none() {
                return Err(format!("{}: shell {} has no {} to edit", e.label, e.index, if e.beacons { "beacon" } else { "street lamp in reach" }));
            }
        }
        lines.extend(self.notes);
        lines.extend(self.light_lines);
        lines.extend(self.lit_lines);
        let blas: Vec<(u32, u8, u8, i64)> =
            self.blas.iter().filter(|(_, d)| **d != 0).map(|(&(c, hi, lo), &d)| (c, hi, lo, d)).collect();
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
            lit: self.lit,
            blas,
            substitute: self.substitute,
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
            views: vec![],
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
            views: vec![],
            ops: vec![Op::Remove { label: "t", target: Target::Nearest { near: Vec3::ZERO } }],
        };
        let plan = rev.resolve(&city).unwrap();
        assert!(plan.finish().is_err());
        let none = Revision {
            id: 9,
            views: vec![],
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
            views: vec![],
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
        let rev = Revision { id: 22, views: vec![], ops: vec![Op::Remove { label: "p", target: Target::Nearest { near: Vec3::ZERO } }] };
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
            views: vec![],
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
            views: vec![],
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

    // L12 · CPU-only checks. The synthetic buildings stand on the real map
    // at the old-town street of shell #2210 (about 22 m), because the sight
    // line, `dry` and slope checks read the real terrain.
    fn l12_city(partner: f32) -> (Mesh, Mesh, LitView, f32) {
        let base = Vec2::new(2381., -3666.);
        let street = ground(base);
        let mut city = Mesh::default();
        let mut page = Mesh::default();
        for (dx, w) in [(0f32, 20f32), (100., partner)] {
            let c = Vec3::new(base.x + dx, street - 2., base.y);
            page.block(c, Vec3::new(w, 40., w), [0.5, 0.5, 0.5, 1.], 3.5);
            city.reflector(c + Vec3::Y * 20., Vec3::new(w, 40., w), Vec3::X, [0.5, 0.5, 0.5, 1.]);
        }
        page.cluster(0);
        page.casters = 0..page.indices.len() as u32;
        // Lamp 0: 6 m in front of building 0's +z wall (owned, sole).
        // Lamp 1: 64 m from both buildings (no owner).
        city.lamps.push(Vec4::new(base.x, street + 6., base.y + 16., street));
        city.lamps.push(Vec4::new(base.x + 50., street + 6., base.y + 60., street));
        // Camera 80 m out on +z, 30 m up; the chase aircraft (origin) sits
        // 25 m below the eye, off the sight line.
        let target = Vec3::new(base.x, street + 6., base.y + 10.);
        let eye = Vec3::new(base.x + 10., street + 30., base.y + 80.);
        let origin = eye - Vec3::new(0., 25., 0.);
        let size = Vec2::new(1536., 1081.);
        let vp = Mat4::perspective_infinite_reverse_rh(FOV_Y.to_radians(), size.x / size.y, 0.55)
            * Mat4::look_at_rh(eye - origin, target - origin, Vec3::Y);
        (city, page, LitView { name: "test-night", shot: 2, eye, origin, vp, size }, street)
    }
    fn l12_rev(id: u64, op: Op, view: LitView) -> Revision {
        Revision { id, ops: vec![op], views: vec![view] }
    }
    const LIT: Target = Target::Lit { radius: 2000. };

    #[test]
    fn l12_frontage_owner_needs_a_clear_margin() {
        let (city, ..) = l12_city(20.);
        assert_eq!(frontage_owners(&city, OWN_GAP), vec![Some(0), None]);
        assert_eq!(frontage_owners(&city, OWN_GAP_WIDE), vec![Some(0), None]);
        let (mut crowded, ..) = l12_city(20.);
        // A second shell 6 m from the lamp makes the owner ambiguous.
        crowded.reflector(Vec3::new(2381. + 14., 40., -3666. + 22.), Vec3::new(4., 40., 4.), Vec3::X, [0.5; 4]);
        assert_eq!(frontage_owners(&crowded, OWN_GAP)[0], None);
    }

    #[test]
    fn l12_lit_target_and_lamps_only() {
        let (mut city, page, view, _) = l12_city(20.);
        let rev = l12_rev(40, Op::LampsOnly { label: "off", target: LIT }, view);
        let mut plan = rev.resolve_with(&city, std::slice::from_ref(&page)).unwrap();
        let n = page.indices.len();
        assert_eq!(plan.page(page).indices.len(), n);
        plan.base(&mut city);
        assert!(plan.extra().is_empty());
        let l = plan.finish().unwrap();
        let pick = l.lit.clone().unwrap();
        assert_eq!((pick.shell, pick.lamps.clone(), pick.seen.clone(), pick.sole), (0, vec![0], vec![0], true));
        assert!(pick.walls > 0 && pick.px > MIN_PX && pick.blas_classes[0] == 10);
        assert_eq!((l.lights.lamps_removed, l.lights.lamps_added, city.lamps.len()), (1, 0, 1));
        assert!(l.blas.is_empty());
        assert!(l.lines.iter().any(|x| x.contains(",lit-pick,off,shell#0 view=test-night shot=2")));
        // Without views the same revision is an error, not a silent pick.
        let (city, page, ..) = l12_city(20.);
        let bad = Revision { id: 41, ops: vec![Op::LampsOnly { label: "off", target: LIT }], views: vec![] };
        assert!(bad.resolve_with(&city, &[page]).is_err());
    }

    #[test]
    fn l12_relight_replaces_owned_lamps_in_front_of_the_lit_wall() {
        let (mut city, page, view, street) = l12_city(20.);
        let rev = l12_rev(42, Op::Relight { label: "re", target: LIT }, view);
        let mut plan = rev.resolve_with(&city, std::slice::from_ref(&page)).unwrap();
        let _ = plan.page(page);
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!((l.lights.lamps_removed, l.lights.lamps_added, city.lamps.len()), (1, 2, 3));
        for v in &city.lamps[1..] {
            assert!((v.z - (-3666. + 15.)).abs() < 0.01 && (v.x - 2381.).abs() > 6.9 && v.w == street && v.y == street + 6.);
        }
        assert_eq!(l.lamps_old.len(), 1);
        assert_eq!(l.lamps_new.len(), 2);
    }

    #[test]
    fn l12_lit_remove_retires_faces_lamp_and_census() {
        let (mut city, page, view, _) = l12_city(20.);
        let rev = l12_rev(43, Op::Remove { label: "rm", target: LIT }, view);
        let mut plan = rev.resolve_with(&city, std::slice::from_ref(&page)).unwrap();
        let page = plan.page(page);
        assert_eq!(page.indices.len(), 30);
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!((l.lights.lamps_removed, city.lamps.len(), city.shells.len()), (1, 1, 1));
        assert_eq!(l.blas.iter().map(|e| e.3).sum::<i64>(), -10);
        assert!(l.blas.iter().all(|e| e.1 == 0 && e.2 == 0));
    }

    #[test]
    fn l12_swap_carries_owned_lamps_and_keeps_census_total() {
        let (mut city, page, view, _) = l12_city(20.);
        let rev = l12_rev(44, Op::SwapOr { label: "sw", a: LIT, radius: 700., fallback: true }, view);
        let mut plan = rev.resolve_with(&city, std::slice::from_ref(&page)).unwrap();
        let _ = plan.page(page);
        plan.base(&mut city);
        assert_eq!(plan.extra().len(), 1);
        let l = plan.finish().unwrap();
        assert_eq!(l.substitute, None);
        assert_eq!(l.lights.lamps_moved, 1);
        assert_eq!(l.blas.iter().map(|e| e.3).sum::<i64>(), 0);
        assert!(l.lines.iter().any(|x| x.contains(",swap-proof,sw,shell#0,")));
        let xs: Vec<f32> = city.shells.iter().map(|s| s.center.x - 2381.).collect();
        assert!((xs[0] - 100.).abs() < 0.01 && xs[1].abs() < 0.01, "{xs:?}");
        assert!((city.lamps.iter().filter(|v| (v.x - 2481.).abs() < 0.01).count()) == 1);
    }

    #[test]
    fn l12_failed_swap_has_proof_and_chain_substitute() {
        // Partner 16 m wide; a thin blocker 1.5 m east of it lets the
        // partner stand there but not the 20 m building.
        let blocked = || {
            let (mut city, page, view, street) = l12_city(16.);
            city.reflector(Vec3::new(2381. + 100. + 8. + 1.5 + 2., street + 18., -3666.), Vec3::new(4., 40., 20.), Vec3::X, [0.5; 4]);
            (city, page, view)
        };
        let (city, page, view) = blocked();
        let strict = l12_rev(45, Op::SwapOr { label: "sw", a: LIT, radius: 700., fallback: false }, view);
        let err = strict.resolve_with(&city, &[page]).err().unwrap();
        assert!(err.contains("no exchange partner") && err.contains("a-fits-there=0") && err.contains("partner-fits-here=1"), "{err}");
        let (mut city, page, view) = blocked();
        let rev = l12_rev(46, Op::SwapOr { label: "sw", a: LIT, radius: 700., fallback: true }, view);
        let mut plan = rev.resolve_with(&city, std::slice::from_ref(&page)).unwrap();
        let _ = plan.page(page);
        plan.base(&mut city);
        let l = plan.finish().unwrap();
        assert_eq!(l.substitute, Some("chain"));
        assert!(l.lines.iter().any(|x| x.contains(",swap-substitute,sw,chain shell#0->free site; shell#1->site of #0")));
        assert!((city.shells[1].center.x - 2381.).abs() < 0.01, "partner on the old site");
        let c0 = city.shells[0].center;
        assert!(Vec2::new(c0.x - 2381., c0.z + 3666.).length() > 30., "building 0 moved away");
        assert_eq!(l.lights.lamps_moved, 1);
    }
}
