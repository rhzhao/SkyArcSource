//! Reduce one group of triangles to a target count and report how far the
//! surface moved.
//!
//! The city is not one clean surface. It is hundreds of thousands of
//! separate boxes, panels and strips, each face with its own colour and
//! material. The rules below are written for that:
//!
//! - half-edge collapses only, so every new corner is an original position
//! - the recorded error is a visual price in metres: measured distances at
//!   sample points, width times contrast for parts that disappear, added up
//!   along chains of collapses. It is not a strict geometric bound
//! - outlines (open borders, colour and material changes) move only as far
//!   as the error says, weighted by how visible the change is
//! - corners shared with a neighbouring group are locked, which keeps
//!   neighbouring groups sealed at any mix of levels
//! - a small part may vanish early only when a larger surface lies directly
//!   behind it. A wall built from loose strips must not turn into a hole
//! - shadow rays keep hitting the source model. A face may not end up so far
//!   behind its own source that it loses the sun
//! - flattening a small part costs the outline it loses, not only the short
//!   way its surface moved
use crate::appearance::Tree;
use crate::vec::{on_segment, on_triangle, V3};
use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashMap};

/// Attributes that are constant over a face.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    /// Linear RGB as stored by the engine.
    pub rgb: [f32; 3],
    pub material: u8,
    /// Packed facing used by procedural window courses, 0 when unused.
    pub normal: [i8; 3],
    /// Mirrors its surroundings. The picture in a pane turns twice as far as
    /// the pane, so it must stay in its plane until it is dropped.
    pub gloss: bool,
    /// Geometry that must never change, such as road ribbons with UVs.
    pub fixed: bool,
}

impl Face {
    /// 0 when nobody could see the seam, 1 for a hard contrast.
    fn contrast(&self, o: &Face) -> f64 {
        if self == o {
            return 0.;
        }
        // Stored colour is squared display colour. Compare what is seen.
        let d = (0..3)
            .map(|i| (self.rgb[i].max(0.).sqrt() - o.rgb[i].max(0.).sqrt()).abs())
            .fold(0f32, f32::max) as f64;
        // A pane shows the sky. No colour baked into a dull wall replaces that.
        let material = if self.gloss != o.gloss { GLASS } else if self.material != o.material { 0.5 } else { 0. };
        (d * 2.).max(material).clamp(0.05, 1.)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Tri {
    /// Welded position ids.
    pub v: [u32; 3],
    /// Index into the face table.
    pub face: u32,
}

#[derive(Clone, Copy, Debug)]
pub struct Options {
    /// A part with nothing behind it must be this many times thinner than
    /// the allowed error before it may disappear.
    pub bare: f64,
    /// Smallest cosine between a face before and after a collapse.
    pub turn: f64,
    /// Weight of wrong shading. A face of width w lit as if tilted by a
    /// small angle counts like an outline that is off by w * angle * shade.
    pub shade: f64,
    /// Contrast of a false shadow. Rays keep hitting the source model, so a
    /// face that ends up behind its own source loses the sun. 0 ignores it.
    pub retreat: f64,
    /// Price a small part by the outline it loses, as a share of what losing
    /// all of it would cost. 0 ignores it.
    pub outline: f64,
    /// Remove whole small parts at once and fold their colour into the
    /// surface behind them.
    pub drop: bool,
    /// Rays per new face for that colour, 0 keeps the old colours.
    pub samples: usize,
}
impl Default for Options {
    fn default() -> Self {
        Self { bare: 3., turn: 0.2, shade: 0.5, retreat: 0.8, outline: 1., drop: true, samples: 8 }
    }
}

#[derive(Clone, Debug)]
pub struct Reduced {
    pub tris: Vec<Tri>,
    /// Largest accumulated deviation of an accepted step, metres.
    pub error: f64,
    /// True when the grid fallback was needed.
    pub cells: bool,
}

/// Contrast between a mirroring face and a dull one.
const GLASS: f64 = 0.8;
/// How much sooner a tilt shows in a mirroring face than in a dull one.
const GLOSS: f64 = 50.;
/// Shadow rays of the engine start this far along the ray, and this much
/// above the surface (`town_sun`, `city_query`), metres.
const BIAS: f64 = 0.58;
const LIFT: f64 = 0.12;
/// Sine and cosine of the sun's height and its strength, for every period
/// with direct light (`period::look`: day, dusk). A new period belongs here.
const SUNS: [(f64, f64, f64); 2] = [(0.772, 0.636, 1.), (0.146, 0.989, 0.24)];
/// Shadow rays fade out at 3250 m, where a pixel is about this large. No
/// tolerance beyond it needs to avoid a false shadow.
const FADE: f64 = 2.1;
/// Directions from which small parts are judged, (sin, cos) of the height
/// above the horizon and how many around. Mostly low, as in flight.
const LOOKS: [(f64, f64, usize); 2] = [(0.208, 0.978, 8), (0.574, 0.819, 4)];
const VIEWS: usize = 12;
/// Area seen from every direction, once for each side.
type Seen = [[f64; 2]; VIEWS];

/// Outline of a small part.
struct Small {
    list: Vec<u32>,
    /// When the group was opened, summed over all directions.
    open: f64,
    now: Seen,
    /// Price of losing all of it.
    whole: f64,
}

/// Marks a step that removes all of part `a`.
const WHOLE: u32 = u32::MAX;
#[derive(Clone, Copy, PartialEq)]
struct Step {
    cost: f64,
    a: u32,
    b: u32,
}
impl Eq for Step {}
impl PartialOrd for Step {
    fn partial_cmp(&self, o: &Self) -> Option<Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Step {
    fn cmp(&self, o: &Self) -> Ordering {
        // Smallest cost first. Ids break ties so that builds are repeatable.
        (o.cost.total_cmp(&self.cost)).then(o.a.cmp(&self.a)).then(o.b.cmp(&self.b))
    }
}

struct Work<'a> {
    p: Vec<V3>,
    locked: Vec<bool>,
    tris: Vec<Tri>,
    alive: Vec<bool>,
    /// Triangles around each corner. May contain dead entries.
    fan: Vec<Vec<u32>>,
    /// Deviation already spent by corners merged into this one.
    spent: Vec<f64>,
    /// Connected part of each corner and number of living triangles in it.
    part: Vec<u32>,
    /// Facing of each triangle when the group was opened, unit length, then
    /// of the triangles around the group.
    facing: Vec<V3>,
    count: usize,
    faces: &'a [Face],
    /// By part: 1 when its triangles are wound outwards, -1 inwards, 0 for a
    /// flat sheet, which has two outsides.
    side: Vec<f64>,
    /// Triangles of small parts that something else covers.
    hidden: Vec<bool>,
    /// By part: contrast to what covers one of its sides.
    cover: Vec<f64>,
    /// By part: index into `small`, or u32::MAX.
    slot: Vec<u32>,
    small: Vec<Small>,
    looks: [V3; VIEWS],
    /// Everything nearby as it stood when the group was opened, own
    /// triangles first, then terrain and neighbouring groups.
    scene: Tree,
    o: Options,
}

impl<'a> Work<'a> {
    fn has(&self, t: u32, v: u32) -> bool {
        self.tris[t as usize].v.contains(&v)
    }
    fn live(&self, v: u32) -> impl Iterator<Item = u32> + '_ {
        self.fan[v as usize].iter().copied().filter(|&t| self.alive[t as usize])
    }
    fn normal(&self, t: Tri) -> V3 {
        let [a, b, c] = t.v.map(|i| self.p[i as usize]);
        (b - a).cross(c - a)
    }
    /// Visibility of the outline running along edge a–u, 0 for a smooth seam.
    fn outline(&self, a: u32, u: u32) -> f64 {
        let mut first: Option<u32> = None;
        let mut n = 0;
        let mut k = 0f64;
        for t in self.live(a).filter(|&t| self.has(t, u)) {
            n += 1;
            let f = self.tris[t as usize].face;
            match first {
                None => first = Some(f),
                Some(g) => k = k.max(self.faces[f as usize].contrast(&self.faces[g as usize])),
            }
        }
        if n == 1 {
            1.
        } else {
            k
        }
    }
    /// Cost of moving corner `a` onto `b`, or None when it would fold the
    /// surface. Distances only: comparable with a pixel size.
    fn cost(&self, a: u32, b: u32) -> Option<f64> {
        if self.locked[a as usize] {
            return None;
        }
        let (pa, pb) = (self.p[a as usize], self.p[b as usize]);
        let mut near = f64::INFINITY;
        let mut shared = false;
        let mut shade = 0f64;
        let mut e_cross = 0f64;
        let mut far = 0f64;
        let mut around: [u32; 48] = [0; 48];
        let mut n = 0;
        for t in self.live(a) {
            let tri = self.tris[t as usize];
            if self.faces[tri.face as usize].fixed {
                return None;
            }
            for v in tri.v {
                if v != a && !around[..n].contains(&v) {
                    if n == around.len() {
                        return None; // hub of a very large fan: leave it
                    }
                    around[n] = v;
                    n += 1;
                }
            }
            if tri.v.contains(&b) {
                shared = true;
                continue;
            }
            let next = Tri { v: tri.v.map(|v| if v == a { b } else { v }), ..tri };
            let (old, new) = (self.normal(tri), self.normal(next));
            let l = (old.len2() * new.len2()).sqrt();
            // A face that shrinks to a line is a legal way to disappear.
            if new.len2() > 1e-20 && old.len2() > 1e-20 && old.dot(new) < self.o.turn * l {
                return None;
            }
            if new.len2() > 1e-20 {
                e_cross = e_cross.max(self.crossing(a, next, new));
            }
            if self.o.shade > 0. && new.len2() > 1e-20 {
                let l = new.len();
                let off = (new * (1. / l) - self.facing[t as usize]).len().min(1.);
                let off = if self.faces[tri.face as usize].gloss { (off * GLOSS).min(1.) } else { off };
                shade = shade.max(off * (l * 0.5).sqrt());
            }
            let [x, y, z] = next.v.map(|i| self.p[i as usize]);
            near = near.min((on_triangle(pa, x, y, z) - pa).len());
            // The other direction: no new face may lie far from old ones.
            if new.len2() > 1e-20 {
                // Sampled at the centre and on the edges, not a strict bound.
                for m in [(x + y + z) * (1. / 3.), (x + y) * 0.5, (y + z) * 0.5, (z + x) * 0.5] {
                    let d = self.live(a).map(|t| {
                        let [x, y, z] = self.tris[t as usize].v.map(|i| self.p[i as usize]);
                        (on_triangle(m, x, y, z) - m).len()
                    });
                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
                // Skipped only where its size alone rules out a higher price.
                if !self.hidden[t as usize] && (new.len() * 0.5).sqrt() * self.o.retreat > far.max(e_cross) {
                    e_cross = e_cross.max(self.retreat(a, next, new));
                }
            }
        }
        if !shared {
            return None;
        }
        // Everything around `a` collapses: what remains is a line.
        let gone = near == f64::INFINITY;
        let mut e = if gone { (pa - pb).len() } else { near.max(far) };
        // The outline through `a` will run through `b` instead.
        let mut line = 0f64;
        let mut strong = 0f64;
        let mut best = f64::INFINITY;
        let mut rim: [(u32, f64); 48] = [(0, 0.); 48];
        let mut r = 0;
        for &u in &around[..n] {
            let k = self.outline(a, u);
            if k > 0. {
                strong = strong.max(k);
                rim[r] = (u, k);
                r += 1;
                if u != b {
                    best = best.min((on_segment(pa, self.p[u as usize], pb) - pa).len());
                }
            }
        }
        if strong > 0. {
            let d = if best.is_finite() { best } else { (pa - pb).len() };
            line = d * strong;
        }
        // And the new outline measured against the old one.
        for &(u, k) in rim[..r].iter().filter(|x| x.0 != b) {
            let pu = self.p[u as usize];
            for q in [(pu + pb) * 0.5, pb] {
                let old = rim[..r].iter().map(|&(w, _)| (on_segment(q, pa, self.p[w as usize]) - q).len());
                line = line.max(old.fold(f64::INFINITY, f64::min) * k);
            }
        }
        e = e.max(line).max(shade * self.o.shade).max(e_cross);
        e = e.max(self.fading(a, b, e));
        Some(self.spent[a as usize] + e)
    }
    /// Signed distance along unit `n` from `q` to the present surface around
    /// `a`. `same`: only to triangles that face the same way.
    fn gap(&self, a: u32, q: V3, n: V3, same: bool) -> Option<f64> {
        let mut from: Option<f64> = None;
        for t in self.live(a) {
            let [p, r, s] = self.tris[t as usize].v.map(|i| self.p[i as usize]);
            let (e, f) = (r - p, s - p);
            let m = e.cross(f);
            let det = m.dot(n);
            if det.abs() < 1e-12 || (same && det < 0.3 * m.len()) {
                continue;
            }
            let h = (p - q).dot(m) / det;
            let c = q + n * h - p;
            let (u, v) = (c.cross(f).dot(m) / m.len2(), e.cross(c).dot(m) / m.len2());
            if u >= -1e-6 && v >= -1e-6 && u + v <= 1. + 1e-6 && from.is_none_or(|k| h.abs() < k.abs()) {
                from = Some(h);
            }
        }
        from
    }
    /// Does another part lie against the outside of this triangle, like the
    /// wall behind a cornice? Then nobody sees it and no sun reaches it.
    /// Returns how much the two differ in colour.
    fn covered(&self, t: u32) -> Option<f64> {
        let tri = self.tris[t as usize];
        let id = self.part[tri.v[0] as usize];
        let n = self.facing[t as usize] * self.side[id as usize];
        if n.len2() < 0.5 {
            return None;
        }
        let [x, y, z] = tri.v.map(|i| self.p[i as usize]);
        let q = (x + y + z) * (1. / 3.);
        let along = |i: u32| self.facing[i as usize].dot(n);
        let other = |i: u32| self.tris.get(i as usize).is_none_or(|t| self.part[t.v[0] as usize] != id);
        // Something touches it, or it lies inside something: then the next
        // surface behind it looks the other way. A thin wall shows its near
        // side first.
        let touch = self.scene.hit_if(q, n, 0.05, &|i| other(i) && along(i) < -0.7);
        let inside = || self.scene.hit_if(q, -n, 0.4, &|i| other(i) && along(i).abs() > 0.7).filter(|h| along(h.1) < 0.);
        let (_, i) = touch.or_else(inside)?;
        let face = |t: Tri| self.faces[t.face as usize];
        Some(self.tris.get(i as usize).map_or(1., |o| face(*o).contrast(&face(tri))))
    }
    /// A face behind the surface it replaces lies in the shadow of that
    /// surface, because shadow rays still see the source. Returns the size
    /// of the false shadow times its contrast, for the worst compass
    /// direction of every sun height.
    fn retreat(&self, a: u32, next: Tri, normal: V3) -> f64 {
        let l = normal.len();
        let [x, y, z] = next.v.map(|i| self.p[i as usize]);
        let n = normal * (1. / l);
        let id = self.part[a as usize] as usize;
        let mut worst = 0f64;
        for q in [(x + y + z) * (1. / 3.), (x + y) * 0.5, (y + z) * 0.5, (z + x) * 0.5] {
            let Some(h) = self.gap(a, q, n, true) else { continue };
            for side in [1., -1.] {
                if h * side < 0.01 || self.side[id] * side < 0. {
                    continue;
                }
                let up = n.1 * side;
                // The source shades this point while the sun stands lower
                // over the face than `reach`, as a cosine.
                let reach = (h * side - LIFT * up) / BIAS;
                for (sin, cos, light) in SUNS {
                    let flat = cos * (1. - up * up).max(0.).sqrt();
                    if reach > sin * up - flat {
                        worst = worst.max(reach.min(sin * up + flat) * light);
                    }
                }
            }
        }
        ((l * 0.5).sqrt() * worst * self.o.retreat).min(FADE)
    }
    fn seen(&self, id: u32, t: Tri, sign: f64, into: &mut Seen) {
        if self.hidden[id as usize] {
            return;
        }
        let n = self.normal(t) * 0.5;
        for (s, d) in into.iter_mut().zip(&self.looks) {
            let k = n.dot(*d);
            s[usize::from(k < 0.)] += sign * k.abs();
        }
    }
    /// The larger side is the outline of a closed body and of a sheet alike.
    fn total(s: &Seen) -> f64 {
        s.iter().map(|s| s[0].max(s[1])).sum()
    }
    /// Flattening a lath hardly moves its surface, yet seen from the side
    /// most of it is gone. A row of them then turns into gaps.
    /// Returns 0 when it cannot exceed `floor`.
    fn fading(&self, a: u32, b: u32, floor: f64) -> f64 {
        let Some(k) = self.small.get(self.slot[self.part[a as usize] as usize] as usize) else { return 0. };
        if k.whole * self.o.outline <= floor {
            return 0.;
        }
        let mut now = k.now;
        for t in self.live(a) {
            let tri = self.tris[t as usize];
            self.seen(t, tri, -1., &mut now);
            if !tri.v.contains(&b) {
                self.seen(t, Tri { v: tri.v.map(|v| if v == a { b } else { v }), ..tri }, 1., &mut now);
            }
        }
        let share = (1. - Self::total(&now) / k.open).clamp(0., 1.);
        // Up to a quarter is an outline that moved. From one half on the
        // part is vanishing.
        k.whole * share * ((share - 0.25) * 4.).clamp(0., 1.) * self.o.outline
    }
    /// Moving a face through something that lies close to it swaps what is
    /// visible: a pane sinks into its wall, terrain comes up through paving.
    /// Returns the visible size of the swap, 0 when nothing is in between.
    fn crossing(&self, a: u32, next: Tri, normal: V3) -> f64 {
        const SPOTS: [[f64; 3]; 7] = [
            [0.334, 0.333, 0.333],
            [0.7, 0.15, 0.15],
            [0.15, 0.7, 0.15],
            [0.15, 0.15, 0.7],
            [0.48, 0.48, 0.04],
            [0.48, 0.04, 0.48],
            [0.04, 0.48, 0.48],
        ];
        let area = normal.len() * 0.5;
        let n = normal * (0.5 / area);
        let [x, y, z] = next.v.map(|i| self.p[i as usize]);
        let id = self.part[a as usize];
        let mut worst = 0f64;
        for w in &SPOTS[..if area > 1. { 7 } else { 4 }] {
            let q = x * w[0] + y * w[1] + z * w[2];
            // Where was the old surface along the normal?
            let Some(h) = self.gap(a, q, n, false).filter(|h| h.abs() > 2e-4) else { continue };
            let take = |i: u32| match self.tris.get(i as usize) {
                Some(t) => self.alive[i as usize] && self.part[t.v[0] as usize] != id,
                None => true,
            };
            let Some((_, i)) = self.scene.hit_if(q, n * h.signum(), h.abs(), &take) else { continue };
            let (other, k) = match self.tris.get(i as usize) {
                Some(t) => {
                    let k = self.faces[t.face as usize].contrast(&self.faces[next.face as usize]);
                    (self.normal(*t).len() * 0.5, k)
                }
                None => (area, 1.),
            };
            worst = worst.max(area.min(other).sqrt() * k);
        }
        worst
    }
    /// True when every living triangle of the part touches edge ab.
    fn vanishes(&self, a: u32, b: u32) -> bool {
        self.live(a).all(|t| self.has(t, b)) && self.live(b).all(|t| self.has(t, a)) && {
            // Corners left over must have no other triangles either.
            self.live(a).all(|t| {
                self.tris[t as usize].v.iter().all(|&v| self.live(v).all(|s| self.has(s, a) && self.has(s, b)))
            })
        }
    }
    /// Is there a larger surface directly behind the part that is about to
    /// disappear? Side by side neighbours do not count.
    fn hosted(&self, a: u32, b: u32, reach: f64) -> bool {
        let list: Vec<u32> = self.live(a).filter(|&t| self.has(t, b)).collect();
        self.host(&list, self.part[a as usize], (self.p[a as usize] + self.p[b as usize]) * 0.5, reach).is_some()
    }
    fn host(&self, list: &[u32], id: u32, middle: V3, reach: f64) -> Option<u32> {
        let mut n = V3::default();
        let mut c = V3::default();
        let mut w = 0.;
        for &t in list {
            let tri = self.tris[t as usize];
            let m = self.normal(tri);
            let l = m.len();
            // Opposite sides of a thin sheet must not cancel.
            n = if n.dot(m) < 0. { n - m } else { n + m };
            let [x, y, z] = tri.v.map(|i| self.p[i as usize]);
            c = c + (x + y + z) * (l / 3.);
            w += l;
        }
        let mid = if w > 0. {
            c * (1. / w)
        } else {
            middle
        };
        let ln = n.len();
        self.tris.iter().zip(&self.alive).position(|(t, &alive)| {
            if !alive || self.part[t.v[0] as usize] == id {
                return false;
            }
            let [x, y, z] = t.v.map(|i| self.p[i as usize]);
            if self.normal(*t).len() <= w {
                return false; // not larger than the vanishing part
            }
            let d = on_triangle(mid, x, y, z) - mid;
            let l = d.len();
            l <= reach && (l < 1e-3 || ln == 0. || d.dot(n).abs() >= 0.7 * l * ln)
        })
        .map(|i| i as u32)
    }
    /// Cost of removing a whole loose part: its visible width times its
    /// contrast against what appears instead.
    fn drop_cost(&self, id: u32, list: &[u32]) -> Option<f64> {
        let mut spent = 0f64;
        let (mut lo, mut hi) = (V3(1e30, 1e30, 1e30), V3(-1e30, -1e30, -1e30));
        let (mut area, mut long) = (0., 0f64);
        let live: Vec<u32> = list.iter().copied().filter(|&t| self.alive[t as usize]).collect();
        let face = self.tris[*live.first()? as usize].face;
        for &t in &live {
            let tri = self.tris[t as usize];
            if self.faces[tri.face as usize].fixed {
                return None;
            }
            for (k, &v) in tri.v.iter().enumerate() {
                if self.locked[v as usize] {
                    return None;
                }
                let p = self.p[v as usize];
                spent = spent.max(self.spent[v as usize]);
                long = long.max((p - self.p[tri.v[(k + 1) % 3] as usize]).len());
                lo = lo.min(p);
                hi = hi.max(p);
            }
            area += self.normal(tri).len() * 0.5;
        }
        // An open panel shows one side, a closed box about half its skin.
        let width = (area / long.max(1e-9)).min(long);
        let host = self.host(&live, id, (lo + hi) * 0.5, width.max(0.05) * 2.);
        let host = host.map(|h| self.faces[face as usize].contrast(&self.faces[self.tris[h as usize].face as usize]));
        // What presses against it from the side shows as well.
        let k = host.map_or(self.o.bare, |k| k.max(0.25)).max(self.cover[id as usize]);
        Some(spent + width * k)
    }
    fn outline_of(&self, list: &[u32]) -> Seen {
        let mut s = Seen::default();
        for &t in list.iter().filter(|&&t| self.alive[t as usize]) {
            self.seen(t, self.tris[t as usize], 1., &mut s);
        }
        s
    }
    fn collapse(&mut self, a: u32, b: u32, cost: f64) {
        let list = std::mem::take(&mut self.fan[a as usize]);
        for t in list {
            if !self.alive[t as usize] {
                continue;
            }
            if self.has(t, b) {
                self.alive[t as usize] = false;
                self.count -= 1;
                continue;
            }
            for v in &mut self.tris[t as usize].v {
                if *v == a {
                    *v = b
                }
            }
            self.fan[b as usize].push(t);
        }
        // Both sides of a flattened box describe the same sheet. The engine
        // draws without back-face culling, so one side is enough.
        let mut fan: Vec<u32> = std::mem::take(&mut self.fan[b as usize]);
        fan.retain(|&t| self.alive[t as usize]);
        fan.sort_unstable();
        fan.dedup();
        let mut seen: Vec<([u32; 3], u32)> = Vec::with_capacity(fan.len());
        for &t in &fan {
            let mut key = self.tris[t as usize].v;
            key.sort_unstable();
            if seen.iter().any(|(k, _)| *k == key) {
                self.alive[t as usize] = false;
                self.count -= 1;
            } else {
                seen.push((key, t));
            }
        }
        fan.retain(|&t| self.alive[t as usize]);
        self.fan[b as usize] = fan;
        self.spent[b as usize] = self.spent[b as usize].max(cost);
        let k = self.slot[self.part[b as usize] as usize] as usize;
        if k < self.small.len() {
            self.small[k].now = self.outline_of(&self.small[k].list);
        }
    }
}

fn find(root: &mut [u32], mut i: u32) -> u32 {
    while root[i as usize] != i {
        root[i as usize] = root[root[i as usize] as usize];
        i = root[i as usize];
    }
    i
}

/// Connected parts by shared welded corners.
pub fn parts(vertices: usize, tris: &[Tri]) -> Vec<u32> {
    let mut root: Vec<u32> = (0..vertices as u32).collect();
    for t in tris {
        let a = find(&mut root, t.v[0]);
        for &v in &t.v[1..] {
            let b = find(&mut root, v);
            root[b as usize] = a;
        }
    }
    (0..vertices as u32).map(|i| find(&mut root, i)).collect()
}

/// Reduce `tris` to at most `target`. `position` and `locked` are indexed by
/// welded id. Input triangles are never modified in place.
pub fn reduce(
    tris: &[Tri],
    position: &dyn Fn(u32) -> V3,
    locked: &dyn Fn(u32) -> bool,
    faces: &[Face],
    target: usize,
    others: &[[V3; 3]],
    o: Options,
) -> Reduced {
    // Compact ids. Coordinates relative to the group keep full precision.
    let mut map: HashMap<u32, u32> = HashMap::with_capacity(tris.len());
    let mut ids: Vec<u32> = Vec::with_capacity(tris.len());
    let mut local = Vec::with_capacity(tris.len());
    for t in tris {
        let v = t.v.map(|v| {
            *map.entry(v).or_insert_with(|| {
                ids.push(v);
                ids.len() as u32 - 1
            })
        });
        local.push(Tri { v, face: t.face });
    }
    let origin = position(ids[0]);
    let p: Vec<V3> = ids.iter().map(|&i| position(i) - origin).collect();
    let lock: Vec<bool> = ids.iter().map(|&i| locked(i)).collect();
    let mut fan = vec![vec![]; ids.len()];
    let mut alive = vec![true; local.len()];
    let mut count = 0;
    for (i, t) in local.iter().enumerate() {
        if t.v[0] == t.v[1] || t.v[1] == t.v[2] || t.v[2] == t.v[0] {
            alive[i] = false;
            continue;
        }
        count += 1;
        for v in t.v {
            fan[v as usize].push(i as u32);
        }
    }
    let part = parts(ids.len(), &local);
    // Which way do the parts face? Volume against their own middle.
    let mut middle = vec![(V3::default(), 0.); ids.len()];
    let corners = |t: &Tri| t.v.map(|i| p[i as usize]);
    for t in &local {
        let m = &mut middle[part[t.v[0] as usize] as usize];
        let [a, b, c] = corners(t);
        *m = (m.0 + a + b + c, m.1 + 3.);
    }
    let mut volume = vec![(0f64, 0f64); ids.len()];
    for t in &local {
        let id = part[t.v[0] as usize] as usize;
        let [a, b, c] = corners(t);
        let n = (b - a).cross(c - a);
        volume[id].0 += (a - middle[id].0 * (1. / middle[id].1)).dot(n) / 6.;
        volume[id].1 += n.len() * 0.5;
    }
    let side = volume.iter().map(|&(v, a)| if v.abs() < 1e-3 * a.powf(1.5) { 0. } else { v.signum() }).collect();
    let mut looks = [V3::default(); VIEWS];
    let around = LOOKS.iter().flat_map(|&(s, c, n)| {
        (0..n).map(move |i| {
            let a = (i as f64 + 0.5) / n as f64 * std::f64::consts::TAU;
            V3(c * a.cos(), s, c * a.sin())
        })
    });
    looks.iter_mut().zip(around).for_each(|(l, d)| *l = d);
    let near: Vec<[V3; 3]> = others.iter().map(|t| t.map(|p| p - origin)).collect();
    let facing = (local.iter().map(|t| t.v.map(|i| p[i as usize])))
        .chain(near.iter().copied())
        .map(|[a, b, c]| {
            let n = (b - a).cross(c - a);
            n * (1. / n.len().max(1e-30))
        })
        .collect();
    let scene = Tree::new(&local, &|i| p[i as usize], &near);
    let local_count = local.len();
    let mut w = Work {
        scene,
        facing,
        side,
        hidden: vec![false; local_count],
        cover: vec![0.; ids.len()],
        slot: vec![u32::MAX; ids.len()],
        small: vec![],
        looks,
        spent: vec![0.; ids.len()],
        locked: lock,
        tris: local,
        p,
        alive,
        fan,
        part,
        count,
        faces,
        o,
    };
    let mut heap = BinaryHeap::new();
    // Loose parts of at most 64 triangles, by part id.
    let mut crowd: std::collections::BTreeMap<u32, Vec<u32>> = Default::default();
    if o.drop {
        for (i, t) in w.tris.iter().enumerate().filter(|(i, _)| w.alive[*i]) {
            crowd.entry(w.part[t.v[0] as usize]).or_default().push(i as u32);
        }
        crowd.retain(|_, l| l.len() <= 64);
        for (&id, list) in &crowd {
            if w.o.outline > 0. {
                for &t in list {
                    let k = w.covered(t);
                    w.hidden[t as usize] = k.is_some();
                    w.cover[id as usize] = w.cover[id as usize].max(k.unwrap_or(0.));
                }
            }
            let Some(cost) = w.drop_cost(id, list) else { continue };
            heap.push(Step { cost, a: id, b: WHOLE });
            if w.o.outline > 0. {
                let now = w.outline_of(list);
                w.slot[id as usize] = w.small.len() as u32;
                w.small.push(Small { list: list.clone(), open: Work::total(&now).max(1e-12), now, whole: cost });
            }
        }
    }
    let push = |heap: &mut BinaryHeap<Step>, w: &Work, a: u32, b: u32| {
        if let Some(cost) = w.cost(a, b) {
            heap.push(Step { cost, a, b });
        }
    };
    for t in w.tris.iter().zip(&w.alive).filter(|(_, &l)| l).map(|(t, _)| t) {
        for (a, b) in [(0, 1), (1, 2), (2, 0)] {
            push(&mut heap, &w, t.v[a], t.v[b]);
            push(&mut heap, &w, t.v[b], t.v[a]);
        }
    }
    let mut error = 0f64;
    while w.count > target {
        let Some(s) = heap.pop() else { break };
        if s.b == WHOLE {
            let list = &crowd[&s.a];
            let Some(now) = w.drop_cost(s.a, list) else { continue };
            if now > s.cost * 1.0001 + 1e-9 {
                heap.push(Step { cost: now, ..s });
                continue;
            }
            for &t in list {
                if std::mem::replace(&mut w.alive[t as usize], false) {
                    w.count -= 1;
                }
            }
            error = error.max(now);
            continue;
        }
        // The neighbourhood may have changed since this was queued.
        let Some(mut now) = w.cost(s.a, s.b) else { continue };
        if w.vanishes(s.a, s.b) && !w.hosted(s.a, s.b, now.max(0.02) * 2.) {
            now *= w.o.bare;
        }
        if now > s.cost * 1.0001 + 1e-9 {
            heap.push(Step { cost: now, ..s });
            continue;
        }
        w.collapse(s.a, s.b, now);
        error = error.max(now);
        let mut ring: Vec<u32> = w.live(s.b).flat_map(|t| w.tris[t as usize].v).collect();
        ring.sort_unstable();
        ring.dedup();
        for v in ring {
            if v != s.b {
                push(&mut heap, &w, s.b, v);
                push(&mut heap, &w, v, s.b);
            }
        }
    }
    let tris = w
        .tris
        .iter()
        .zip(&w.alive)
        .filter(|(_, &l)| l)
        .map(|(t, _)| Tri { v: t.v.map(|v| ids[v as usize]), face: t.face })
        .collect();
    Reduced { tris, error, cells: false }
}

/// Last resort for a crowd of loose parts that no collapse can reduce any
/// further. Corners in one grid cell merge into the corner nearest to their
/// mean. Coverage survives on average, connectivity does not matter.
pub fn cells(
    tris: &[Tri],
    position: &dyn Fn(u32) -> V3,
    locked: &dyn Fn(u32) -> bool,
    faces: &[Face],
    target: usize,
) -> Reduced {
    let mut ids: Vec<u32> = tris.iter().flat_map(|t| t.v).collect();
    ids.sort_unstable();
    ids.dedup();
    let mut hold: HashMap<u32, bool> = ids.iter().map(|&v| (v, locked(v))).collect();
    for t in tris.iter().filter(|t| faces[t.face as usize].fixed) {
        for v in t.v {
            hold.insert(v, true);
        }
    }
    let (mut lo, mut hi) = (V3(f64::MAX, f64::MAX, f64::MAX), V3(f64::MIN, f64::MIN, f64::MIN));
    for &v in &ids {
        lo = lo.min(position(v));
        hi = hi.max(position(v));
    }
    let try_at = |size: f64| -> Reduced {
        let key = |p: V3| {
            let q = (p - lo) * (1. / size);
            (q.0.floor() as i32, q.1.floor() as i32, q.2.floor() as i32)
        };
        let mut sum: HashMap<(i32, i32, i32), (V3, f64)> = HashMap::new();
        for &v in ids.iter().filter(|v| !hold[v]) {
            let e = sum.entry(key(position(v))).or_default();
            e.0 = e.0 + position(v);
            e.1 += 1.;
        }
        let mut rep: HashMap<(i32, i32, i32), (f64, u32)> = HashMap::new();
        for &v in ids.iter().filter(|v| !hold[v]) {
            let k = key(position(v));
            let (s, n) = sum[&k];
            let d = (position(v) - s * (1. / n)).len2();
            let r = rep.entry(k).or_insert((d, v));
            if d < r.0 {
                *r = (d, v);
            }
        }
        let mut error = 0f64;
        let to: HashMap<u32, u32> = ids
            .iter()
            .map(|&v| {
                let u = if hold[&v] { v } else { rep[&key(position(v))].1 };
                error = error.max((position(u) - position(v)).len());
                (v, u)
            })
            .collect();
        let mut seen = std::collections::HashSet::new();
        let tris = tris
            .iter()
            .filter_map(|t| {
                let v = t.v.map(|v| to[&v]);
                let mut k = v;
                k.sort_unstable();
                (k[0] != k[1] && k[1] != k[2] && seen.insert(k)).then_some(Tri { v, face: t.face })
            })
            .collect();
        Reduced { tris, error, cells: true }
    };
    let span = (hi - lo).len().max(1e-3);
    let (mut fine, mut coarse) = (span * 1e-4, span);
    let mut best = try_at(coarse);
    for _ in 0..14 {
        let mid = (fine * coarse).sqrt();
        let r = try_at(mid);
        if r.tris.len() > target {
            fine = mid;
        } else {
            coarse = mid;
            best = r;
        }
    }
    best
}

#[cfg(test)]
mod tests {
    use super::*;

    fn paint(k: u8) -> Face {
        Face { rgb: [0.2; 3], material: k, normal: [0; 3], gloss: false, fixed: false }
    }
    struct Soup {
        p: Vec<V3>,
        t: Vec<Tri>,
    }
    impl Soup {
        fn id(&mut self, p: V3) -> u32 {
            if let Some(i) = self.p.iter().position(|q| *q == p) {
                return i as u32;
            }
            self.p.push(p);
            self.p.len() as u32 - 1
        }
        fn quad(&mut self, q: [V3; 4], face: u32) {
            let v = q.map(|p| self.id(p));
            self.t.push(Tri { v: [v[0], v[1], v[2]], face });
            self.t.push(Tri { v: [v[0], v[2], v[3]], face });
        }
        fn block(&mut self, a: V3, d: V3, face: u32) {
            let c = |i: usize| {
                a + V3(
                    if i & 1 > 0 { d.0 } else { 0. },
                    if i & 2 > 0 { d.1 } else { 0. },
                    if i & 4 > 0 { d.2 } else { 0. },
                )
            };
            for q in [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]] {
                self.quad(q.map(c), face);
            }
        }
    }
    fn soup() -> Soup {
        Soup { p: vec![], t: vec![] }
    }
    fn run(s: &Soup, faces: &[Face], target: usize) -> Reduced {
        reduce(&s.t, &|i| s.p[i as usize], &|_| false, faces, target, &[], Options::default())
    }

    #[test]
    fn a_flat_grid_becomes_one_quad_without_error() {
        let mut s = soup();
        for i in 0..8 {
            for j in 0..8 {
                let (x, y) = (i as f64, j as f64);
                s.quad([V3(x, y, 0.), V3(x + 1., y, 0.), V3(x + 1., y + 1., 0.), V3(x, y + 1., 0.)], 0);
            }
        }
        let r = run(&s, &[paint(0)], 2);
        assert_eq!(r.tris.len(), 2);
        assert!(r.error < 1e-9, "{}", r.error);
    }

    #[test]
    fn a_mullion_on_glass_goes_before_the_glass_and_costs_its_own_size() {
        let mut s = soup();
        s.quad([V3(0., 0., 0.), V3(4., 0., 0.), V3(4., 3., 0.), V3(0., 3., 0.)], 0);
        s.block(V3(2., 0.2, 0.01), V3(0.1, 2.6, 0.06), 1);
        let faces = [paint(32), paint(0)];
        let r = run(&s, &faces, 2);
        assert_eq!(r.tris.len(), 2);
        assert!(r.tris.iter().all(|t| t.face == 0), "the wall must survive");
        assert!((0.05..0.35).contains(&r.error), "{}", r.error);
    }

    #[test]
    fn loose_strips_do_not_open_a_hole_as_early_as_attached_trim() {
        // The same strip, once with a wall behind it and once alone.
        let strip = |s: &mut Soup| {
            s.quad([V3(0., 0., 0.02), V3(5., 0., 0.02), V3(5., 0.3, 0.02), V3(0., 0.3, 0.02)], 1)
        };
        let faces = [paint(0), paint(0)];
        let mut wall = soup();
        wall.quad([V3(-1., -1., 0.), V3(6., -1., 0.), V3(6., 2., 0.), V3(-1., 2., 0.)], 0);
        strip(&mut wall);
        let mut alone = soup();
        strip(&mut alone);
        // A coplanar neighbour is no backing.
        alone.quad([V3(0., 0.31, 0.02), V3(9., 0.31, 0.02), V3(9., 1.31, 0.02), V3(0., 1.31, 0.02)], 0);
        let (a, b) = (run(&wall, &faces, 2), run(&alone, &faces, 2));
        assert!(b.error > 2.5 * a.error, "{} {}", a.error, b.error);
    }

    #[test]
    fn strong_colour_edges_hold_longer_than_faint_ones() {
        let grid = |other: Face| {
            let mut s = soup();
            for i in 0..6 {
                let x = i as f64;
                let step = |k: f64| if (k as i32) % 2 == 0 { 0.4 } else { 0. };
                let (l, r) = (1. + step(x), 1. + step(x + 1.));
                s.quad([V3(x, 0., 0.), V3(x + 1., 0., 0.), V3(x + 1., r, 0.), V3(x, l, 0.)], 0);
                s.quad([V3(x, l, 0.), V3(x + 1., r, 0.), V3(x + 1., 3., 0.), V3(x, 3., 0.)], 1);
            }
            run(&s, &[paint(0), other], 8).error
        };
        let faint = grid(Face { rgb: [0.201; 3], ..paint(0) });
        let hard = grid(Face { rgb: [0.9; 3], ..paint(0) });
        assert!(hard > 3. * faint, "{hard} {faint}");
    }

    /// A thin pane in front of a wall may lose its depth, but only by
    /// keeping the visible side. Sinking into the wall costs its width.
    #[test]
    fn a_pane_does_not_sink_into_its_wall() {
        let mut p = vec![];
        let mut t = vec![];
        let mut quad = |q: [V3; 4], face: u32| {
            let n = p.len() as u32;
            p.extend(q);
            t.push(Tri { v: [n, n + 1, n + 2], face });
            t.push(Tri { v: [n, n + 2, n + 3], face });
        };
        quad([V3(0., 0., 0.), V3(9., 0., 0.), V3(9., 9., 0.), V3(0., 9., 0.)], 0);
        // Pane 1 m wide, front 4 cm before and back 2 cm behind the wall.
        let c = |x: f64, y: f64, z: f64| V3(4. + x, 4. + y, z);
        let (f, b) = (0.04, -0.02);
        quad([c(0., 0., f), c(1., 0., f), c(1., 1., f), c(0., 1., f)], 1);
        let (mut q, mut u) = (p.clone(), t.clone());
        let back = q.len() as u32;
        q.extend([c(0., 0., b), c(1., 0., b), c(1., 1., b), c(0., 1., b)]);
        for k in 0..4u32 {
            let (x, y) = (4 + k, 4 + (k + 1) % 4);
            let (z, w) = (back + (k + 1) % 4, back + k);
            u.push(Tri { v: [x, w, z], face: 1 });
            u.push(Tri { v: [x, z, y], face: 1 });
        }
        let faces = [paint(0), Face { rgb: [0.; 3], material: 9, ..paint(0) }];
        let r = reduce(&u, &|i| q[i as usize], &|_| false, &faces, 4, &[], Options::default());
        assert!(r.error < 0.1, "flattening is cheap, {}", r.error);
        let pane: Vec<_> = r.tris.iter().filter(|t| t.face == 1).collect();
        assert_eq!(pane.len(), 2);
        assert!(pane.iter().flat_map(|t| t.v).all(|v| q[v as usize].2 == f), "front side kept");
        // Nothing but the pane left to give: now its size is the price.
        let r = reduce(&t, &|i| p[i as usize], &|_| false, &faces, 2, &[], Options::default());
        assert!(r.error > 0.4, "{}", r.error);
    }
    /// Paving 5 cm above terrain with a gentle hump under its middle.
    #[test]
    fn terrain_does_not_come_up_through_paving() {
        let h = |x: f64| 0.3 * (1. - ((x - 5.) / 5.).abs());
        let mut p = vec![];
        for i in 0..=10 {
            for z in [0., -10.] {
                p.push(V3(i as f64, h(i as f64) + 0.05, z));
            }
        }
        let t: Vec<Tri> = (0..10u32)
            .flat_map(|i| {
                let a = i * 2;
                [Tri { v: [a, a + 2, a + 3], face: 0 }, Tri { v: [a, a + 3, a + 1], face: 0 }]
            })
            .collect();
        let ground: Vec<[V3; 3]> = t.iter().map(|t| t.v.map(|v| p[v as usize] - V3(0., 0.05, 0.))).collect();
        let free = reduce(&t, &|i| p[i as usize], &|_| false, &[paint(0)], 2, &[], Options::default());
        let held = reduce(&t, &|i| p[i as usize], &|_| false, &[paint(0)], 2, &ground, Options::default());
        assert!(free.error < 0.7, "{}", free.error);
        assert!(held.error > 3., "a visible hole ten metres wide, {}", held.error);
    }
    /// Two pavings share a border with a kink. Pulling the kink into the
    /// interior of one of them moves the whole border.
    #[test]
    fn a_border_is_not_dragged_sideways() {
        let p = [V3(0., 0., 0.), V3(10., 0., 0.), V3(20., 0., 0.), V3(0., 0., 10.), V3(20., 0., 10.), V3(0., 0., -10.), V3(20., 0., -10.), V3(10., 0., 9.)];
        // Upper sheet around corner 1, with an interior corner 7.
        let t = [[0u32, 7, 1], [1, 7, 2], [0, 3, 7], [3, 4, 7], [7, 4, 2]].map(|v| Tri { v, face: 0 });
        let u = [[0u32, 1, 5], [1, 6, 5], [1, 2, 6]].map(|v| Tri { v, face: 1 });
        let all: Vec<Tri> = t.into_iter().chain(u).collect();
        let faces = [paint(0), Face { rgb: [0.; 3], material: 9, ..paint(0) }];
        let r = reduce(&all, &|i| p[i as usize], &|_| false, &faces, 1, &[], Options::default());
        assert!(r.error > 3., "{}", r.error);
        // What is free is still free: the kink is on a straight line.
        let r = reduce(&all, &|i| p[i as usize], &|_| false, &faces, 4, &[], Options::default());
        assert!(r.error < 1e-6, "{}", r.error);
        assert_eq!(r.tris.len(), 4);
    }
    #[test]
    fn locked_corners_and_fixed_faces_are_untouched() {
        let mut s = soup();
        for i in 0..10 {
            let x = i as f64;
            s.quad([V3(x, 0., 0.), V3(x + 1., 0., 0.), V3(x + 1., 1., 0.), V3(x, 1., 0.)], 0);
        }
        let lock = |i: u32| s.p[i as usize].1 == 0.;
        let r = reduce(&s.t, &|i| s.p[i as usize], &lock, &[paint(0)], 1, &[], Options::default());
        let left: std::collections::HashSet<u32> = r.tris.iter().flat_map(|t| t.v).collect();
        assert!((0..s.p.len() as u32).filter(|&i| lock(i)).all(|i| left.contains(&i)));
        let fixed = [Face { fixed: true, ..paint(24) }];
        assert_eq!(run(&s, &fixed, 1).tris.len(), 20);
        let c = cells(&s.t, &|i| s.p[i as usize], &|_| false, &fixed, 1);
        assert_eq!(c.tris.len(), 20);
    }

    #[test]
    fn the_grid_fallback_reaches_the_target_and_reports_its_reach() {
        let mut s = soup();
        for i in 0..200 {
            let f = i as f64;
            s.block(V3((f * 7.31) % 40., (f * 3.17) % 9., (f * 5.77) % 40.), V3(0.3, 0.2, 0.25), 0);
        }
        let r = cells(&s.t, &|i| s.p[i as usize], &|_| false, &[paint(0)], 400);
        assert!(r.tris.len() <= 400 && !r.tris.is_empty());
        assert!(r.error > 0.1 && r.error < 20.);
    }

    /// Walls along a line in plan, 10 m high, without top and bottom.
    fn walls(plan: &[(f64, f64)]) -> Soup {
        let mut s = soup();
        for (i, a) in plan.iter().enumerate() {
            let b = plan[(i + 1) % plan.len()];
            s.quad([V3(a.0, 0., a.1), V3(b.0, 0., b.1), V3(b.0, 10., b.1), V3(a.0, 10., a.1)], 0);
        }
        s
    }
    /// A chord across a bulge runs behind the source, which then takes its
    /// sun. A chord across a hollow runs in front and stays lit.
    #[test]
    fn a_bulge_holds_longer_than_a_hollow() {
        let drum = |bulge: f64| {
            let arc = (0..=10).map(|i| {
                let a = (i as f64 / 5. - 1.) * 0.35;
                (30. * a.sin(), bulge * 30. * (a.cos() - 0.35f64.cos()))
            });
            walls(&arc.chain([(10.3, -20.), (-10.3, -20.)]).collect::<Vec<_>>())
        };
        let price = |s: &Soup, retreat: f64| {
            reduce(&s.t, &|i| s.p[i as usize], &|_| false, &[paint(0)], 10, &[], Options { retreat, ..Options::default() }).error
        };
        let (out, hollow) = (drum(1.), drum(-1.));
        assert!((price(&out, 0.) - price(&hollow, 0.)).abs() < 0.1, "alike by distance alone");
        assert!(price(&out, 0.8) > 2. * price(&out, 0.), "{} {}", price(&out, 0.8), price(&out, 0.));
        assert!(price(&hollow, 0.8) < 1.2 * price(&hollow, 0.), "{} {}", price(&hollow, 0.8), price(&hollow, 0.));
    }
    /// Area of the faces of one kind towards `d`.
    fn towards(s: &Soup, r: &Reduced, face: u32, d: V3) -> f64 {
        let area = |t: &Tri| {
            let [a, b, c] = t.v.map(|v| s.p[v as usize]);
            (b - a).cross(c - a).dot(d) * 0.5
        };
        r.tris.iter().filter(|t| t.face == face).map(|t| area(t).max(0.)).sum()
    }
    /// A slat of an awning: long, as high as deep, open below, all by itself.
    /// Two faces may stay as a slanted sheet, not as a flat one.
    #[test]
    fn a_free_slat_keeps_its_height() {
        let mut s = soup();
        s.block(V3(0., 3., 0.), V3(6., 0.21, 0.22), 0);
        let p = &s.p;
        s.t.retain(|t| t.v.iter().any(|&v| p[v as usize].1 > 3.));
        assert_eq!(s.t.len(), 10);
        let left = |outline: f64| {
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &[paint(0)], 2, &[], Options { outline, ..Options::default() });
            let side = |z: f64| towards(&s, &r, 0, V3(0., 0.208, 0.978 * z));
            (side(1.).max(side(-1.)), r.error)
        };
        let ((flat, cheap), (held, price)) = (left(0.), left(1.));
        // The whole slat shows 1.5 square metres from 12 degrees.
        assert!(flat < 0.4 && cheap < 0.25, "{flat} {cheap}");
        assert!(held > 1.4 && price > 1.5 * cheap, "{held} {price}");
    }
    /// A band just before a wall: the side on the wall is never seen and must
    /// not be the one that is left. A wall as thin as a gable is no reason to
    /// take the front of the band for hidden.
    #[test]
    fn a_band_on_a_wall_keeps_its_outer_side() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(0) }];
        for thick in [3., 0.15] {
            let mut s = soup();
            s.block(V3(0., 0., -thick), V3(20., 12., thick), 0);
            let wall = s.t.len();
            s.block(V3(4., 6., 0.02), V3(9., 0.2, 0.2), 1);
            let left = |outline: f64| {
                let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &faces, wall + 2, &[], Options { outline, ..Options::default() });
                (towards(&s, &r, 1, V3(0., 0., 1.)) / 1.8, r.error)
            };
            let ((none, cheap), (front, price)) = (left(0.), left(1.));
            println!("wall {thick}: {none} at {cheap}, {front} at {price}");
            assert!(none < 0.1, "wall {thick}: {none} at {cheap}");
            assert!(front > 0.45 && price > 1.5 * cheap, "wall {thick}: {front} at {price}, without {cheap}");
        }
    }
    #[test]
    fn a_pane_outlasts_a_dull_panel_of_the_same_colour() {
        let price = |gloss: bool| {
            let mut s = soup();
            s.quad([V3(0., 0., 0.), V3(9., 0., 0.), V3(9., 9., 0.), V3(0., 9., 0.)], 0);
            s.quad([V3(3., 3., 0.05), V3(5., 3., 0.05), V3(5., 4., 0.05), V3(3., 4., 0.05)], 1);
            run(&s, &[paint(0), Face { gloss, ..paint(32) }], 2).error
        };
        assert!(price(true) > 1.5 * price(false), "{} {}", price(true), price(false));
    }

    #[test]
    fn look() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(0) }];
        let mut sum = std::collections::BTreeMap::new();
        for thick in [3., 0.15] { for gap in [-0.03, 0.02] { for h in [0.2, 0.3, 0.4, 0.5] { for d in [0.1, 0.2, 0.3] { for left in [6, 4, 2] { for open in [false, true] {
          let mut row = vec![];
          for outline in [0., 1.] {
            let mut s = soup();
            s.block(V3(0., 0., -thick), V3(20., 12., thick), 0);
            let wall = s.t.len();
            s.block(V3(4., 6., gap), V3(9., h, d - gap), 1);
            if open { let p = s.p.clone(); s.t.retain(|t| t.face == 0 || t.v.iter().any(|&v| p[v as usize].1 > 6.)); }
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &faces, wall + left, &[], Options { outline, ..Options::default() });
            let r2 = Reduced { tris: r.tris.iter().copied().filter(|t| t.v.iter().any(|&v| s.p[v as usize].2 > 0.05)).collect(), ..r };
            row.push((towards(&s, &r2, 1, V3(0., 0.208, 0.978)) / towards(&s, &Reduced { tris: s.t.clone(), error: 0., cells: false }, 1, V3(0., 0.208, 0.978)), r2.error));
          }
          let e = sum.entry((format!("gap {gap} left {left}"), thick < 1.)).or_insert((0., 0., 0., 0., 0));
          e.0 += row[0].0; e.1 += row[0].1; e.2 += row[1].0; e.3 += row[1].1; e.4 += 1;
          if gap > 0. && left == 2 && !open { println!("{thick} h {h} d {d} open {open}: {:.2} at {:.3} -> {:.2} at {:.3}", row[0].0, row[0].1, row[1].0, row[1].1); }
        }}}}}}
        for (k, e) in sum { let n = e.4 as f64; println!("{k:?} n {}: visible {:.2} at {:.3} -> {:.2} at {:.3}", e.4, e.0 / n, e.1 / n, e.2 / n, e.3 / n); }
    }
}
