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

/// Faces that shine by themselves once the sun is down.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Glow {
    #[default]
    None,
    /// Panes of single rooms. Their red says whether somebody is in: the
    /// shader reads it as a switch, not as a colour.
    Rooms,
    /// Lamps and light strips. Their colour is light.
    Lamp,
}
/// Attributes that are constant over a face.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    /// Linear RGB as stored by the engine.
    pub rgb: [f32; 3],
    pub material: u16,
    /// Packed facing used by procedural window courses, 0 when unused.
    pub normal: [i8; 3],
    /// Mirrors its surroundings. The picture in a pane turns twice as far as
    /// the pane, so it must stay in its plane until it is dropped.
    pub gloss: bool,
    pub glow: Glow,
    /// Geometry that must never change, such as road ribbons with UVs.
    pub fixed: bool,
}

impl Face {
    /// Red below which a room is dark, and above which it is fully lit.
    const SWITCH: [f32; 2] = [0.103, 0.131];
    /// Light of its own, 0 to 1.
    pub fn shine(&self) -> f32 {
        match self.glow {
            Glow::None => 0.,
            Glow::Lamp => 1.,
            Glow::Rooms => {
                let [lo, hi] = Self::SWITCH;
                let t = ((self.rgb[0] - lo) / (hi - lo)).clamp(0., 1.);
                t * t * (3. - 2. * t)
            }
        }
    }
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
        Self { bare: 3., turn: 0.2, shade: 0.5, retreat: 1., outline: 1., drop: true, samples: 8 }
    }
}

#[derive(Clone, Debug)]
pub struct Reduced {
    pub tris: Vec<Tri>,
    /// Every input triangle as it looks when the reduction is complete, for
    /// a gradual change of shape. Corner ids at or above [`MOVED`] index
    /// `spots`. `heir` is the output triangle it turns into, u32::MAX for
    /// one that shrinks to nothing. Several may end up as the same one:
    /// `lives` marks the one that was kept.
    pub next: Vec<[u32; 3]>,
    pub heir: Vec<u32>,
    pub lives: Vec<bool>,
    pub spots: Vec<V3>,
    /// Largest accumulated deviation of an accepted step, metres.
    pub error: f64,
    /// True when the grid fallback was needed.
    pub cells: bool,
}

/// Trees over the untouched group and its surroundings, relative to `origin`.
pub struct Near {
    pub origin: V3,
    pub group: Tree,
    pub rest: Tree,
}
/// First id of a corner target that is not a welded position of the page.
pub const MOVED: u32 = 1 << 31;
/// Contrast between a mirroring face and a dull one.
const GLASS: f64 = 0.8;
/// How much sooner a tilt shows in a mirroring face than in a dull one.
const GLOSS: f64 = 50.;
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
    /// [`Work::clock`] when the full price was computed: it is exact as long
    /// as nothing at all has changed since. [`ROUGH`] marks a lower bound
    /// that still lacks the expensive terms.
    stamp: u32,
}
const ROUGH: u32 = u32::MAX;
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

pub static FIX: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(MODE);
pub static CHECK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// kind, paid, price with 1, with 2, with 8, with 16, width or area
pub static LOG: std::sync::Mutex<Vec<[f32; 7]>> = std::sync::Mutex::new(vec![]);
fn check() -> bool { CHECK.load(std::sync::atomic::Ordering::Relaxed) }
const MODE: u32 = parse(option_env!("PROBE_MODE"));
const fn parse(s: Option<&str>) -> u32 { match s { Some(s) => (s.as_bytes()[0] - b'0') as u32, None => 0 } }
struct Work<'a> {
    left: Vec<u32>,
    fix: std::cell::Cell<u32>,
    p: Vec<V3>,
    locked: Vec<bool>,
    tris: Vec<Tri>,
    alive: Vec<bool>,
    /// Triangles around each corner. May contain dead entries.
    fan: Vec<Vec<u32>>,
    /// Where a merged corner went.
    to: Vec<u32>,
    /// Counts all changes. Prices depend on more than their own corners: on
    /// what stands behind, and on what was removed meanwhile.
    clock: u32,
    /// The triangle that made this one redundant, u32::MAX for none.
    twin: Vec<u32>,
    /// Twice the area of each triangle, kept current.
    size: Vec<f64>,
    /// Deviation already spent by corners merged into this one.
    spent: Vec<f64>,
    /// Connected part of each corner and number of living triangles in it.
    part: Vec<u32>,
    /// Facing of each triangle when the group was opened, unit length, then
    /// of the triangles around the group.
    facing: Vec<V3>,
    count: usize,
    /// Largest price paid so far.
    moved: f64,
    faces: &'a [Face],
    /// By part: 1 when its triangles are wound outwards, -1 inwards, 0 for a
    /// flat sheet, which has two outsides.
    side: Vec<f64>,
    /// Triangles of small parts: is the front seen, or covered by something
    /// else? And does it stand for a back that is seen?
    shown: Vec<[bool; 2]>,
    /// By part: contrast to what covers one of its sides.
    cover: Vec<f64>,
    /// The wall each triangle belongs to: same part, same plane.
    wall: Vec<u32>,
    /// By wall: area that has moved behind its source so far.
    lost: Vec<f64>,
    /// By triangle: its share of that.
    dark: Vec<f64>,
    /// By part: index into `small`, or u32::MAX.
    slot: Vec<u32>,
    small: Vec<Small>,
    looks: [V3; VIEWS],
    /// The group as it stood when it was opened, and everything around it:
    /// terrain, roads, neighbouring groups.
    scene: Tree,
    rest: Tree,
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
    /// surface. Distances only: comparable with a pixel size. Without `full`
    /// a lower bound that skips what is expensive to measure.
    fn cost(&self, a: u32, b: u32, full: bool) -> Option<f64> {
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
            if full && new.len2() > 1e-20 {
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
            if full && new.len2() > 1e-20 {
                // Sampled at the centre and on the edges, not a strict bound.
                for m in [(x + y + z) * (1. / 3.), (x + y) * 0.5, (y + z) * 0.5, (z + x) * 0.5] {
                    let d = self.live(a).map(|t| {
                        let [x, y, z] = self.tris[t as usize].v.map(|i| self.p[i as usize]);
                        (on_triangle(m, x, y, z) - m).len()
                    });
                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
            }
        }
        if full {
            e_cross = e_cross.max(self.darkened(a, b) * self.o.retreat);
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
        if full {
            e = e.max(self.fading(a, b, e));
        }
        Some(self.spent[a as usize] + e)
    }
    /// Triangle `t` after `a` has moved onto `b`: how far that is behind the
    /// surface, and its area. Nothing is left of one that has both corners.
    fn moved(&self, t: u32, a: u32, b: u32) -> (f64, f64) {
        if self.has(t, b) {
            return (0., 0.);
        }
        let tri = self.tris[t as usize];
        let old = self.normal(tri);
        let next = Tri { v: tri.v.map(|v| if v == a { b } else { v }), ..tri };
        ((self.p[a as usize] - self.p[b as usize]).dot(old) / old.len().max(1e-30), self.normal(next).len() * 0.5)
    }
    /// The largest false shadow when `a` moves onto `b`. A wall cut up by its
    /// windows goes dark as a whole: what went back before counts, and so do
    /// all pieces that go back in this very step. Copies that `collapse` then
    /// throws away are counted too, so this is never less than what follows.
    fn darkened(&self, a: u32, b: u32) -> f64 {
        let mut most = 0f64;
        for t in self.live(a) {
            let (depth, _) = self.moved(t, a, b);
            if depth <= SHALLOW {
                continue;
            }
            let wall = self.wall[t as usize];
            let mut area = self.lost[wall as usize];
            for u in self.live(a).filter(|&u| self.wall[u as usize] == wall) {
                let (d, new) = self.moved(u, a, b);
                let was = self.dark[u as usize];
                area += if d > SHALLOW || was > 0. { new - was } else { 0. };
            }
            most = most.max(sunk(depth, area));
        }
        most
    }
    /// Signed distance along unit `n` from `q` to the present surface around
    /// `a`.
    fn gap(&self, a: u32, q: V3, n: V3) -> Option<f64> {
        let mut from: Option<f64> = None;
        for t in self.live(a) {
            let [p, r, s] = self.tris[t as usize].v.map(|i| self.p[i as usize]);
            let (e, f) = (r - p, s - p);
            let m = e.cross(f);
            let det = m.dot(n);
            if det.abs() < 1e-12 {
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
        let touch = self.around(q, n, 0.05, &|i| other(i) && along(i) < -0.7);
        let inside = || self.around(q, -n, 0.4, &|i| other(i) && along(i).abs() > 0.7).filter(|h| along(h.1) < 0.);
        let (_, i) = touch.or_else(inside)?;
        let face = |t: Tri| self.faces[t.face as usize];
        Some(self.tris.get(i as usize).map_or(1., |o| face(*o).contrast(&face(tri))))
    }
    fn seen(&self, shown: [bool; 2], t: Tri, sign: f64, into: &mut Seen) {
        if shown == [false; 2] {
            return;
        }
        let n = self.normal(t) * 0.5;
        for (s, d) in into.iter_mut().zip(&self.looks) {
            let k = n.dot(*d);
            for (side, _) in shown.iter().enumerate().filter(|x| *x.1) {
                s[side ^ usize::from(k < 0.)] += sign * k.abs();
            }
        }
    }
    /// What triangle `kept` shows once it stands for `gone` as well, which
    /// has the same corners.
    fn joined(&self, kept: (Tri, [bool; 2]), gone: (Tri, [bool; 2])) -> [bool; 2] {
        let turned = usize::from(self.normal(kept.0).dot(self.normal(gone.0)) < 0.);
        std::array::from_fn(|i| kept.1[i] || gone.1[i ^ turned])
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
        let now = self.outline_after(a, b).unwrap_or(k.open);
        let share = (1. - now / k.open).clamp(0., 1.);
        // Up to a quarter is an outline that moved. From one half on the
        // part is vanishing.
        k.whole * share * ((share - 0.25) * 4.).clamp(0., 1.) * self.o.outline
    }
    /// The outline that a small part would have after a collapse.
    fn outline_after(&self, a: u32, b: u32) -> Option<f64> {
        let mut now = self.small.get(self.slot[self.part[a as usize] as usize] as usize)?.now;
        // The same faces that `collapse` leaves around `b`.
        let mut fan: Vec<(u32, Tri, [bool; 2])> = vec![];
        for (from, t) in self.live(a).map(|t| (a, t)).chain(self.live(b).map(|t| (b, t))) {
            let (tri, shown) = (self.tris[t as usize], self.shown[t as usize]);
            let both = tri.v.contains(&a) && tri.v.contains(&b);
            if both && from == b {
                continue;
            }
            self.seen(shown, tri, -1., &mut now);
            if !both {
                fan.push((t, Tri { v: tri.v.map(|v| if v == a { b } else { v }), ..tri }, shown));
            }
        }
        fan.sort_unstable_by_key(|f| f.0);
        let key = |t: &Tri| {
            let mut v = t.v;
            v.sort_unstable();
            v
        };
        for i in 0..fan.len() {
            if let Some(k) = (0..i).find(|&k| key(&fan[k].1) == key(&fan[i].1)) {
                fan[k].2 = self.joined((fan[k].1, fan[k].2), (fan[i].1, fan[i].2));
                fan[i].2 = [false; 2];
            }
        }
        for (_, tri, shown) in fan {
            self.seen(shown, tri, 1., &mut now);
        }
        Some(Self::total(&now))
    }
    /// Nearest hit in the group and around it. Triangles outside the group
    /// are numbered after its own, as in `facing`.
    fn around(&self, o: V3, d: V3, limit: f64, take: &dyn Fn(u32) -> bool) -> Option<(f64, u32)> {
        let n = self.tris.len() as u32;
        let own = self.scene.hit_if(o, d, limit, take);
        let rest = self.rest.hit_if(o, d, own.map_or(limit, |h| h.0), |i| take(i + n));
        rest.map(|(t, i)| (t, i + n)).or(own)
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
            let Some(h) = self.gap(a, q, n).filter(|h| h.abs() > 2e-4) else { continue };
            let d = n * h.signum();
            let on = self.fix.get() & 2 > 0;
            let take = |i: u32| { let p = self.part[self.tris[i as usize].v[0] as usize]; p != id && if on { self.left[p as usize] > 0 } else { self.alive[i as usize] } };
            let own = self.scene.hit_if(q, d, h.abs(), take);
            let foreign = self.rest.hit(q, d, own.map_or(h.abs(), |h| h.0));
            let (other, k) = match (own, foreign) {
                (_, Some(_)) => (area, 1.),
                (Some((_, i)), None) => {
                    let t = self.tris[i as usize];
                    let k = self.faces[t.face as usize].contrast(&self.faces[next.face as usize]);
                    (if on && !self.alive[i as usize] { area } else { self.size[i as usize] * 0.5 }, k)
                }
                (None, None) => continue,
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
        // The tree holds the original shapes. Corners have moved since, but
        // no farther than the price paid so far.
        self.scene.first_near(mid, reach + self.moved, |i| {
            let i = i as usize;
            let size = self.size[i];
            // Not larger than the vanishing part. Dead ones have size zero.
            if size <= w || !self.alive[i] {
                return false;
            }
            let t = &self.tris[i];
            if self.part[t.v[0] as usize] == id {
                return false;
            }
            let [x, y, z] = t.v.map(|i| self.p[i as usize]);
            // Farther from the plane than the reach: farther from the face.
            if (mid - x).dot((y - x).cross(z - x)).abs() > reach * size * (1. + 1e-9) {
                return false;
            }
            let d = on_triangle(mid, x, y, z) - mid;
            let l = d.len();
            l <= reach && (l < 1e-3 || ln == 0. || d.dot(n).abs() >= 0.7 * l * ln)
        })
    }
    /// Contrast of a part to what shows in its place once it is gone, over
    /// its whole face. The nearest wall alone can be the wrong one: a band of
    /// brick may lie on more brick here and on lit windows there.
    fn revealed(&self, list: &[u32], id: u32, reach: f64) -> Option<f64> {
        const SPOTS: [[f64; 3]; 3] = [[0.6, 0.25, 0.15], [0.15, 0.6, 0.25], [0.25, 0.15, 0.6]];
        let (mut sum, mut all) = (0., 0.);
        for &t in list {
            let tri = self.tris[t as usize];
            let n = self.normal(tri);
            let l = n.len();
            if l < 1e-9 {
                continue;
            }
            let n = n * (1. / l);
            let [x, y, z] = tri.v.map(|i| self.p[i as usize]);
            let on = self.fix.get();
            let other = |i: u32| self.tris.get(i as usize).is_none_or(|t| { let p = self.part[t.v[0] as usize]; p != id && if on & 1 > 0 { self.left[p as usize] > 0 } else { self.alive[i as usize] } });
            let main = list.iter().map(|&t| self.normal(self.tris[t as usize])).fold(V3::default(), |m, n| if n.len2() > m.len2() { n } else { m });
            let main = n.dot(main).abs() > 0.7 * main.len();
            for s in SPOTS {
                let q = x * s[0] + y * s[1] + z * s[2];
                let hit = [n, -n].into_iter().filter_map(|d| self.around(q - d * 1e-3, d, reach, &other)).min_by(|a, b| a.0.total_cmp(&b.0));
                let Some((_, i)) = hit else { if on & 8 > 0 && main { sum += l; all += l; } continue };
                let k = self.tris.get(i as usize).map_or(if on & 16 > 0 { 0.05 } else { 1. }, |o| self.faces[o.face as usize].contrast(&self.faces[tri.face as usize]));
                sum += l * k;
                all += l;
            }
        }
        (all > 0.).then(|| sum / all)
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
        let host = host.map(|h| {
            let k = self.faces[face as usize].contrast(&self.faces[self.tris[h as usize].face as usize]);
            self.revealed(&live, id, width.max(0.05) * 2.).map_or(k, |r| r.max(k))
        });
        // What presses against it from the side shows as well.
        let k = host.map_or(self.o.bare, |k| k.max(0.25)).max(self.cover[id as usize]);
        Some(spent + width * k)
    }
    fn outline_of(&self, list: &[u32]) -> Seen {
        let mut s = Seen::default();
        for &t in list.iter().filter(|&&t| self.alive[t as usize]) {
            self.seen(self.shown[t as usize], self.tris[t as usize], 1., &mut s);
        }
        s
    }
    fn kill(&mut self, t: u32) {
        self.alive[t as usize] = false;
        self.left[self.part[self.tris[t as usize].v[0] as usize] as usize] -= 1;
        self.size[t as usize] = 0.;
        self.shaded(t, 0.);
        self.count -= 1;
        self.clock += 1;
    }
    /// Triangle `t` now lies behind its source with this much area.
    fn shaded(&mut self, t: u32, area: f64) {
        self.lost[self.wall[t as usize] as usize] += area - self.dark[t as usize];
        self.dark[t as usize] = area;
    }
    fn collapse(&mut self, a: u32, b: u32, cost: f64) {
        // Tests compare every price with what then happens.
        let expected = if check() { self.outline_after(a, b) } else { None };
        let shadow = if check() { self.darkened(a, b) } else { 0. };
        let mut back = vec![];
        self.to[a as usize] = b;
        self.clock += 1;
        let list = std::mem::take(&mut self.fan[a as usize]);
        for t in list {
            if !self.alive[t as usize] {
                continue;
            }
            if self.has(t, b) {
                self.kill(t);
                continue;
            }
            let (depth, area) = self.moved(t, a, b);
            for v in &mut self.tris[t as usize].v {
                if *v == a {
                    *v = b
                }
            }
            self.size[t as usize] = area * 2.;
            if depth > SHALLOW || self.dark[t as usize] > 0. {
                self.shaded(t, area);
            }
            if check() {
                back.push((depth, self.wall[t as usize]));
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
            if let Some(&(_, first)) = seen.iter().find(|(k, _)| *k == key) {
                let of = |t: u32| (self.tris[t as usize], self.shown[t as usize]);
                self.shown[first as usize] = self.joined(of(first), of(t));
                let was = if self.fix.get() & 4 > 0 { self.dark[t as usize] } else { 0. };
                self.kill(t);
                self.lost[self.wall[t as usize] as usize] += was;
                self.twin[t as usize] = first;
            } else {
                seen.push((key, t));
            }
        }
        fan.retain(|&t| self.alive[t as usize]);
        self.fan[b as usize] = fan;
        for (depth, wall) in back {
            let due = sunk(depth, self.lost[wall as usize].max(0.));
            assert!(due <= shadow + 1e-6, "went dark for {shadow}, not {due}");
        }
        self.spent[b as usize] = self.spent[b as usize].max(cost);
        let k = self.slot[self.part[b as usize] as usize] as usize;
        if k < self.small.len() {
            self.small[k].now = self.outline_of(&self.small[k].list);
            if let Some(e) = expected {
                assert!((e - Self::total(&self.small[k].now)).abs() < 1e-6 * (1. + e), "priced {e}");
            }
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
) -> (Reduced, Near) {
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
    let size = local
        .iter()
        .map(|t| {
            let [a, b, c] = t.v.map(|i| p[i as usize]);
            (b - a).cross(c - a).len()
        })
        .collect();
    let scene = Tree::new(local.iter().map(|t| t.v.map(|v| p[v as usize])));
    let rest = Tree::new(near.iter().copied());
    // Same part, same facing, same plane to 5 cm: one wall.
    let mut walls: HashMap<(u32, [i32; 3], i64), u32> = HashMap::new();
    let facing: Vec<V3> = facing;
    let wall: Vec<u32> = (local.iter().zip(&facing))
        .map(|(t, n)| {
            let flat = (p[t.v[0] as usize].dot(*n) * 20.).round() as i64;
            let key = (part[t.v[0] as usize], [n.0, n.1, n.2].map(|x| (x * 16.).round() as i32), flat);
            let next = walls.len() as u32;
            *walls.entry(key).or_insert(next)
        })
        .collect();
    let mut w = Work {
        lost: vec![0.; walls.len()],
        dark: vec![0.; local.len()],
        wall,
        scene,
        rest,
        size,
        to: (0..ids.len() as u32).collect(),
        clock: 0,
        twin: vec![u32::MAX; local.len()],
        facing,
        side,
        shown: vec![[true, false]; local.len()],
        cover: vec![0.; ids.len()],
        slot: vec![u32::MAX; ids.len()],
        left: { let mut n = vec![0; ids.len()]; for (t, _) in local.iter().zip(&alive).filter(|x| *x.1) { n[part[t.v[0] as usize] as usize] += 1; } n },
        fix: std::cell::Cell::new(FIX.load(std::sync::atomic::Ordering::Relaxed)),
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
        moved: 0.,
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
                    w.shown[t as usize][0] = k.is_none();
                    w.cover[id as usize] = w.cover[id as usize].max(k.unwrap_or(0.));
                }
            }
            let Some(cost) = w.drop_cost(id, list) else { continue };
            heap.push(Step { cost, a: id, b: WHOLE, stamp: ROUGH });
            if w.o.outline > 0. {
                let now = w.outline_of(list);
                w.slot[id as usize] = w.small.len() as u32;
                w.small.push(Small { list: list.clone(), open: Work::total(&now).max(1e-12), now, whole: cost });
            }
        }
    }
    let push = |heap: &mut BinaryHeap<Step>, w: &Work, a: u32, b: u32| {
        if let Some(cost) = w.cost(a, b, false) {
            heap.push(Step { cost, a, b, stamp: ROUGH });
        }
    };
    let mut edges: Vec<(u32, u32)> = vec![];
    for t in w.tris.iter().zip(&w.alive).filter(|(_, &l)| l).map(|(t, _)| t) {
        for (a, b) in [(0, 1), (1, 2), (2, 0)] {
            edges.push((t.v[a], t.v[b]));
            edges.push((t.v[b], t.v[a]));
        }
    }
    edges.sort_unstable();
    edges.dedup();
    for (a, b) in edges {
        push(&mut heap, &w, a, b);
    }
    let mut error = 0f64;
    let mut log: Vec<[f32; 7]> = vec![];
    let mut dropped: Vec<Vec<u32>> = vec![];
    while w.count > target {
        let Some(s) = heap.pop() else { break };
        if s.b == WHOLE {
            let list = &crowd[&s.a];
            let Some(now) = w.drop_cost(s.a, list) else { continue };
            if now > s.cost * 1.0001 + 1e-9 {
                heap.push(Step { cost: now, ..s });
                continue;
            }
            let mine = w.fix.get();
            let with = |k: u32| { w.fix.set(mine | k); let c = w.drop_cost(s.a, list).unwrap(); w.fix.set(mine); c as f32 };
            if check() { let row = [0., now as f32, with(1), 0., with(9), with(17), 0.]; log.push(row); }
            let list: Vec<u32> = list.iter().copied().filter(|&t| w.alive[t as usize]).collect();
            for &t in &list {
                w.kill(t);
            }
            dropped.push(list);
            error = error.max(now);
            continue;
        }
        // The neighbourhood may have changed since this was priced.
        let mut now = s.cost;
        if s.stamp != w.clock {
            let Some(cost) = w.cost(s.a, s.b, true) else { continue };
            now = cost;
            if w.vanishes(s.a, s.b) && !w.hosted(s.a, s.b, now.max(0.02) * 2.) {
                now *= w.o.bare;
            }
            if now > s.cost * 1.0001 + 1e-9 {
                heap.push(Step { cost: now, stamp: w.clock, ..s });
                continue;
            }
        }
        if check() {
            let mine = w.fix.get();
            w.fix.set(mine | 2);
            let mut c = w.cost(s.a, s.b, true).unwrap();
            w.fix.set(mine);
            if w.vanishes(s.a, s.b) && !w.hosted(s.a, s.b, now.max(0.02) * 2.) { c *= w.o.bare; }
            log.push([1., now as f32, 0., c as f32, 0., 0., 0.]);
        }
        w.collapse(s.a, s.b, now);
        error = error.max(now);
        w.moved = error;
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
    if check() { LOG.lock().unwrap().append(&mut log); }
    // Every corner of the input and where it ends up.
    let mut end: Vec<u32> = (0..w.to.len() as u32).map(|v| find(&mut w.to, v)).map(|v| ids[v as usize]).collect();
    let mut spots = vec![];
    // Parts removed as a whole narrow to the line along their longest side:
    // their width goes to zero, just as it was priced.
    for list in &dropped {
        let mut mine: Vec<u32> = list.iter().flat_map(|&t| w.tris[t as usize].v).collect();
        mine.sort_unstable();
        mine.dedup();
        let (mut c, mut long) = (V3::default(), V3::default());
        for &v in &mine {
            c = c + w.p[v as usize] * (1. / mine.len() as f64);
        }
        for &t in list {
            let [x, y, z] = w.tris[t as usize].v.map(|v| w.p[v as usize]);
            for e in [y - x, z - y, x - z] {
                if e.len2() > long.len2() {
                    long = e;
                }
            }
        }
        let l = long.len2().max(1e-30);
        for &v in &mine {
            let q = w.p[v as usize] - c;
            end[v as usize] = MOVED + spots.len() as u32;
            spots.push(c + long * (q.dot(long) / l) + origin);
        }
    }
    // Corners merged into a part that was dropped later follow it.
    let next = tris
        .iter()
        .map(|t| t.v.map(|v| {
            let last = find(&mut w.to, map[&v]);
            end[last as usize]
        }))
        .collect();
    let mut heir = vec![u32::MAX; tris.len()];
    let mut out = vec![];
    let lives = w.alive.clone();
    for (i, t) in w.tris.iter().enumerate().filter(|(i, _)| w.alive[*i]) {
        heir[i] = out.len() as u32;
        out.push(Tri { v: t.v.map(|v| ids[v as usize]), face: t.face });
    }
    // Redundant ones take the look of the one that was kept. Otherwise two
    // colours would share a place just before the change is complete.
    for i in 0..heir.len() {
        let mut k = i;
        while w.twin[k] != u32::MAX {
            k = w.twin[k] as usize;
        }
        heir[i] = heir[k];
    }
    (Reduced { tris: out, next, heir, lives, spots, error, cells: false }, Near { origin, group: w.scene, rest: w.rest })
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
        let mut seen: HashMap<[u32; 3], u32> = HashMap::new();
        let next: Vec<[u32; 3]> = tris.iter().map(|t| t.v.map(|v| to[&v])).collect();
        let mut heir = vec![u32::MAX; tris.len()];
        let mut lives = vec![false; tris.len()];
        let mut out = vec![];
        for (i, (t, &v)) in tris.iter().zip(&next).enumerate() {
            let mut k = v;
            k.sort_unstable();
            if k[0] == k[1] || k[1] == k[2] {
                continue;
            }
            heir[i] = *seen.entry(k).or_insert_with(|| {
                lives[i] = true;
                out.push(Tri { v, face: t.face });
                out.len() as u32 - 1
            });
        }
        Reduced { tris: out, next, heir, lives, spots: vec![], error, cells: true }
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

/// Metres behind the source at which nothing is shaded yet.
const SHALLOW: f64 = 0.02;
/// Shadow rays meet the untouched source. A surface that moves back behind it
/// is shaded by its own original wherever the sun stands low enough. Rays skip
/// their first `BIAS` metres (`city_query`), so the share of sun heights for
/// which that happens grows with the depth, and so does the light that is lost
/// there. The price starts long before a single step casts a shadow, because
/// steps add up, also from level to level. It holds for any time of day.
/// `area` is all that has gone back on the same wall. Averaged over the sun's
/// heights, not an upper bound. Returns the visible size of the false shadow.
fn sunk(depth: f64, area: f64) -> f64 {
    const BIAS: f64 = 0.58;
    if depth <= SHALLOW {
        return 0.;
    }
    (area.max(0.).sqrt() * (depth / BIAS).min(1.).powi(2)).min(FADE)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn paint(k: u16) -> Face {
        Face { rgb: [0.2; 3], material: k, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false }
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
        reduce(&s.t, &|i| s.p[i as usize], &|_| false, faces, target, &[], Options::default()).0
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
        let r = reduce(&u, &|i| q[i as usize], &|_| false, &faces, 4, &[], Options::default()).0;
        assert!(r.error < 0.1, "flattening is cheap, {}", r.error);
        let pane: Vec<_> = r.tris.iter().filter(|t| t.face == 1).collect();
        assert_eq!(pane.len(), 2);
        assert!(pane.iter().flat_map(|t| t.v).all(|v| q[v as usize].2 == f), "front side kept");
        // Nothing but the pane left to give: now its size is the price.
        let r = reduce(&t, &|i| p[i as usize], &|_| false, &faces, 2, &[], Options::default()).0;
        assert!(r.error > 0.4, "{}", r.error);
    }
    /// Paving 5 cm above terrain with a gentle hump under its middle.
    #[test]
    fn terrain_does_not_come_up_through_paving() {
        let h = |x: f64| 0.12 * (1. - ((x - 5.) / 5.).abs());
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
        let free = reduce(&t, &|i| p[i as usize], &|_| false, &[paint(0)], 2, &[], Options::default()).0;
        let held = reduce(&t, &|i| p[i as usize], &|_| false, &[paint(0)], 2, &ground, Options::default()).0;
        assert!(free.error < 1.5, "{}", free.error);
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
        let r = reduce(&all, &|i| p[i as usize], &|_| false, &faces, 1, &[], Options::default()).0;
        assert!(r.error > 3., "{}", r.error);
        // What is free is still free: the kink is on a straight line.
        let r = reduce(&all, &|i| p[i as usize], &|_| false, &faces, 4, &[], Options::default()).0;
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
        let r = reduce(&s.t, &|i| s.p[i as usize], &lock, &[paint(0)], 1, &[], Options::default()).0;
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

    #[test]
    fn a_wall_folded_behind_its_source_costs_its_false_shadow() {
        // Only corner 0 moves. The cheap edge leads across the thickness.
        let fold = |z| {
            let p = [V3(0., 0., 0.), V3(4., 0., 0.), V3(0., 6., 0.), V3(0., 0., z)];
            let t = [Tri { v: [0, 1, 2], face: 0 }, Tri { v: [0, 3, 1], face: 0 }];
            reduce(&t, &|i| p[i as usize], &|i| i != 0, &[paint(0)], 1, &[], Options::default()).0.error
        };
        assert!(fold(-0.34) > 1.1, "{}", fold(-0.34));
        assert!(fold(0.34) < 0.6, "{}", fold(0.34));
        assert_eq!(sunk(-1., 9.), 0.);
        assert!(sunk(0.1, 9.) < sunk(0.2, 9.));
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
            reduce(&s.t, &|i| s.p[i as usize], &|_| false, &[paint(0)], 10, &[], Options { retreat, ..Options::default() }).0.error
        };
        let (out, hollow) = (drum(1.), drum(-1.));
        assert!((price(&out, 0.) - price(&hollow, 0.)).abs() < 0.1, "alike by distance alone");
        let now = Options::default().retreat;
        assert!(price(&out, now) > 2. * price(&out, 0.), "{} {}", price(&out, now), price(&out, 0.));
        assert!(price(&hollow, now) < 1.2 * price(&hollow, 0.), "{} {}", price(&hollow, now), price(&hollow, 0.));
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
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &[paint(0)], 2, &[], Options { outline, ..Options::default() }).0;
            let side = |z: f64| towards(&s, &r, 0, V3(0., 0.208, 0.978 * z));
            (side(1.).max(side(-1.)), r.error)
        };
        let ((flat, cheap), (held, price)) = (left(0.), left(Options::default().outline));
        // The whole slat shows 1.5 square metres from 12 degrees.
        assert!(flat < 0.4 && cheap < 0.25, "{flat} {cheap}");
        assert!(held > 1.4 && price > 1.5 * cheap, "{held} {price}");
    }
    /// A band just before a wall. Two faces may be too few to keep its front,
    /// but then the price is the height that was lost. A wall as thin as a
    /// gable is no reason to take that front for hidden.
    #[test]
    fn a_band_on_a_wall_does_not_lose_its_front_for_less_than_its_height() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(0) }];
        for (thick, high, deep) in [3., 0.15].iter().flat_map(|&t| [(0.2, 0.1), (0.3, 0.2), (0.4, 0.2), (0.5, 0.1), (0.5, 0.2)].map(|(h, d)| (t, h, d))) {
            let mut s = soup();
            s.block(V3(0., 0., -thick), V3(20., 12., thick), 0);
            let wall = s.t.len();
            s.block(V3(4., 6., 0.02), V3(9., high, deep - 0.02), 1);
            let r = run(&s, &faces, wall + 2);
            // Drawn from both sides, so a merged sheet counts whichever way
            // it is wound.
            let side = |z: f64| towards(&s, &r, 1, V3(0., 0., z)) / (9. * high);
            let front = side(1.).max(side(-1.));
            assert!(front > 0.45 || r.error >= high, "wall {thick}, band {high} x {deep}: {front} at {}", r.error);
        }
    }
    /// A band of brick hides lit windows. More brick behind its middle does
    /// not make it worthless. (Found in the sunset survey.)
    #[test]
    fn a_band_is_worth_what_it_hides() {
        let faces = [Face { gloss: true, ..paint(16) }, paint(160)];
        let price = |patch: f64| {
            let mut s = soup();
            let mut sheet = |x: f64, y: f64, w: f64, h: f64, z: f64, f: u32| s.quad([V3(x, y, z), V3(x + w, y, z), V3(x + w, y + h, z), V3(x, y + h, z)], f);
            sheet(20. - patch / 2., 5., patch, 8., 0.05, 1);
            sheet(0., 0., 40., 20., 0., 0);
            sheet(12., 8., 16., 0.6, 0.16, 1);
            run(&s, &faces, 4).error
        };
        // A patch of 3 m behind 16 m of band, then one that is wider.
        assert!(price(3.) > 0.35 && price(18.) < 0.2, "{} {}", price(3.), price(18.));
    }
    /// Sheets in both windings, stacked copies, random triangles and a wall
    /// that covers some of them. `collapse` asserts that the outline that was
    /// priced is the one that follows. (Found by the review of round 3.)
    #[test]
    fn what_was_priced_is_what_happens() {
        let mut seed = 0x9e37_79b9_7f4a_7c15u64;
        let mut dice = |n: usize| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed % n as u64) as usize
        };
        let mut removed = 0;
        for round in 0..1500 {
            let flat = dice(3) == 0;
            let mut p: Vec<V3> = (0..4 + dice(6)).map(|_| V3(dice(4) as f64, dice(4) as f64, if flat { 0.1 } else { dice(3) as f64 * 0.3 })).collect();
            p.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1)).then(a.2.total_cmp(&b.2)));
            p.dedup();
            let mut t = vec![];
            for _ in 0..3 + dice(20) {
                let v = [0; 3].map(|_| dice(p.len()) as u32);
                if v[0] == v[1] || v[1] == v[2] || v[0] == v[2] {
                    continue;
                }
                let face = 1 + dice(2) as u32;
                t.push(Tri { v, face });
                for _ in 0..dice(4) {
                    let k = dice(3);
                    let mut v = [v[k], v[(k + 1) % 3], v[(k + 2) % 3]];
                    if dice(2) == 0 {
                        v.swap(0, 1);
                    }
                    t.push(Tri { v, face });
                }
            }
            let b = p.len() as u32;
            p.extend([V3(-9., -9., 0.), V3(19., -9., 0.), V3(19., 19., 0.), V3(-9., 19., 0.)]);
            t.extend([[b, b + 1, b + 2], [b, b + 2, b + 3]].map(|v| Tri { v, face: 0 }));
            for i in (1..t.len()).rev() {
                t.swap(i, dice(i + 1));
            }
            let faces = [paint(0), paint(1), paint(2)];
            let r = reduce(&t, &|i| p[i as usize], &|_| false, &faces, 1 + round % 3, &[], Options { bare: 1., ..Options::default() }).0;
            removed += t.len() - r.tris.len();
        }
        assert!(removed > 10_000, "{removed}");
    }
    /// A front cut into small pieces by its windows. Every piece alone would
    /// be a small false shadow, together they are the whole wall. (Found by
    /// the cross-check of the merged version.)
    #[test]
    fn a_wall_of_small_pieces_goes_dark_as_one() {
        const DEEP: f64 = 0.27;
        let faces = [paint(0), Face { rgb: [0.03; 3], ..paint(32) }];
        let mut most = 0f64;
        for (cols, rows) in [(4, 3), (8, 6)] {
            let mut s = soup();
            for i in 0..cols {
                for j in 0..rows {
                    // A pier, its reveals and the window beside it.
                    let (x, y) = (i as f64 * 1.2, j as f64 * 1.5);
                    let mut strip = |x0: f64, z0: f64, x1: f64, z1: f64, face: u32| s.quad([V3(x0, y, z0), V3(x1, y, z1), V3(x1, y + 1.5, z1), V3(x0, y + 1.5, z0)], face);
                    strip(x, 0., x + 0.7, 0., 0);
                    strip(x + 0.7, 0., x + 0.7, -DEEP, 0);
                    strip(x + 0.7, -DEEP, x + 1.2, -DEEP, 1);
                    strip(x + 1.2, -DEEP, x + 1.2, 0., 0);
                }
            }
            for part in [2, 4, 8, 16] {
                let r = run(&s, &faces, s.t.len() / part);
                // Everything that looks at the street and has gone back.
                let mut dark = 0.;
                for t in r.tris.iter().filter(|t| t.face == 0) {
                    let [a, b, c] = t.v.map(|v| s.p[v as usize]);
                    let n = (b - a).cross(c - a);
                    let back = -a.2.min(b.2).min(c.2);
                    if n.2 > 0.8 * n.len() && back > 0.99 * DEEP {
                        dark += n.len() * 0.5;
                    }
                }
                most = most.max(dark);
                let due = sunk(DEEP, dark);
                assert!(r.error >= due * 0.9, "{cols}x{rows}/{part}: {dark} m2 went dark for {}, not {due}", r.error);
            }
        }
        assert!(most > 5., "nothing tested: {most}");
    }
    /// Behind the front of a trim on a gable lies a thin wall and then its far
    /// side. That does not put the front inside a solid.
    #[test]
    fn a_trim_on_a_thin_wall_keeps_its_whole_front() {
        for (high, deep) in [(0.2, 0.2), (0.3, 0.1), (0.4, 0.2), (0.5, 0.1), (0.5, 0.2)] {
            let mut s = soup();
            s.block(V3(0., 0., -0.15), V3(20., 12., 0.15), 0);
            let wall = s.t.len();
            s.block(V3(4., 6., -0.03), V3(9., high, deep + 0.03), 1);
            let p = &s.p;
            s.t.retain(|t| t.face == 0 || t.v.iter().any(|&v| p[v as usize].2 > 0.));
            let r = run(&s, &[paint(0), Face { rgb: [0.9; 3], ..paint(0) }], wall + 2);
            let front = towards(&s, &r, 1, V3(0., 0., 1.)) / (9. * high);
            assert!(front > 0.99 && r.error < deep + 0.05, "{high} x {deep}: {front} at {}", r.error);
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
// Appended inside `mod tests` of the private copy of simplify.rs.
    const LIT: Face = Face { rgb: [0.2; 3], material: 16, normal: [0; 3], gloss: true, glow: Glow::None, fixed: false };
    fn sheet(s: &mut Soup, x: f64, y: f64, w: f64, h: f64, z: f64, f: u32) {
        s.quad([V3(x, y, z), V3(x + w, y, z), V3(x + w, y + h, z), V3(x, y + h, z)], f);
    }
    fn grid(s: &mut Soup, x: f64, y: f64, w: f64, h: f64, z: f64, f: u32, n: usize, m: usize) {
        for i in 0..n { for j in 0..m {
            sheet(s, x + w * i as f64 / n as f64, y + h * j as f64 / m as f64, w / n as f64, h / m as f64, z, f);
        } }
    }
    #[test]
    fn probe_revealed() {
        let faces = [LIT, paint(160)];
        // The wall of glass in one piece, or as the city has it: in many.
        for (n, m) in [(1, 1), (2, 2), (4, 2), (8, 4), (16, 8), (32, 16)] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., 0.05, 1); // patch of brick
            grid(&mut s, 0., 0., 40., 20., 0., 0, n, m);
            sheet(&mut s, 12., 8., 16., 0.6, 0.16, 1); // band
            let r = run(&s, &faces, 4);
            println!("REV glass wall {n}x{m}: band goes at {:.3}, left {:?}", r.error, r.tris.iter().map(|t| t.face).collect::<Vec<_>>());
        }
        // The window plane lies deeper than twice the width of the band.
        for (high, deep) in [(0.6, 0.16), (0.6, 1.0), (0.6, 1.1), (0.6, 1.5), (0.1, 0.1), (0.1, 0.25), (0.2, 0.3), (0.2, 0.45)] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., deep - 0.05, 1);
            sheet(&mut s, 0., 0., 40., 20., 0., 0);
            sheet(&mut s, 12., 8., 16., high, deep, 1);
            println!("REV band {high} high, windows {deep} behind: {:.3} = {:.2} x width", run(&s, &faces, 4).error, run(&s, &faces, 4).error / high);
        }
        // The same band, brick behind the middle and nothing at all elsewhere.
        let mut s = soup();
        sheet(&mut s, 18.5, 5., 3., 8., 0.05, 1);
        sheet(&mut s, 12., 8., 16., 0.6, 0.16, 1);
        println!("REV open air beside the patch: {:.3} (bare would be {:.3})", run(&s, &faces, 2).error, 0.6 * 3.);
        // A closed box on brick, its top 5 cm below a pane, and a band between two posts.
        for lid in [false, true] {
            let mut s = soup();
            sheet(&mut s, 0., 0., 40., 20., 0., 1);
            s.block(V3(12., 8., 0.02), V3(8., 0.3, 0.6), 1);
            let n = s.t.len();
            if lid { s.block(V3(11., 8.35, 0.01), V3(10., 0.1, 0.8), 0); }
            let all = s.t.len();
            let w = |id: usize| s.t[id];
            let _ = w;
            let r = run(&s, &faces, all - 12);
            println!("REV ledge on brick, glass over it {lid}: {:.3} left {} of {all} ({n})", r.error, r.tris.len());
        }
        // The wall behind belongs to the neighbouring group.
        for own in [true, false] {
            let mut s = soup();
            sheet(&mut s, 18.5, 5., 3., 8., 0., 1);
            if own { sheet(&mut s, 0., 0., 18.5, 20., 0., 1); sheet(&mut s, 21.5, 0., 18.5, 20., 0., 1); }
            sheet(&mut s, 12., 8., 16., 0.3, 0.1, 1);
            let rest: Vec<[V3; 3]> = if own { vec![] } else {
                [[V3(0., 0., 0.), V3(18.5, 0., 0.), V3(18.5, 20., 0.)], [V3(0., 0., 0.), V3(18.5, 20., 0.), V3(0., 20., 0.)], [V3(21.5, 0., 0.), V3(40., 0., 0.), V3(40., 20., 0.)], [V3(21.5, 0., 0.), V3(40., 20., 0.), V3(21.5, 20., 0.)]].to_vec()
            };
            let r = reduce(&s.t, &|i| s.p[i as usize], &|_| false, &faces, s.t.len() - 2, &rest, Options::default()).0;
            println!("REV same brick behind, in this group {own}: {:.3}", r.error);
        }
    }
    /// A slab whose front and back are cut into cells: folding one side onto
    /// the other leaves one sheet, dark from the side that went back.
    #[test]
    fn probe_slab() {
        for d in [0.1, 0.27, 0.5] { for (n, m) in [(1, 1), (4, 3), (8, 6), (12, 8)] { for flip in [false, true] {
            let mut s = soup();
            let (w, h) = (n as f64 * 1.2, m as f64 * 1.5);
            let front = |s: &mut Soup| for i in 0..n { for j in 0..m { sheet(s, i as f64 * 1.2, j as f64 * 1.5, 1.2, 1.5, 0., 0); } };
            let back = |s: &mut Soup| for i in 0..n { for j in 0..m { let (x, y) = (i as f64 * 1.2, j as f64 * 1.5); s.quad([V3(x, y, -d), V3(x, y + 1.5, -d), V3(x + 1.2, y + 1.5, -d), V3(x + 1.2, y, -d)], 0); } };
            if flip { back(&mut s); front(&mut s); } else { front(&mut s); back(&mut s); }
            for i in 0..n { let x = i as f64 * 1.2; for y in [0., h] { s.quad([V3(x, y, 0.), V3(x + 1.2, y, 0.), V3(x + 1.2, y, -d), V3(x, y, -d)], 0); } }
            for j in 0..m { let y = j as f64 * 1.5; for x in [0., w] { s.quad([V3(x, y, 0.), V3(x, y + 1.5, 0.), V3(x, y + 1.5, -d), V3(x, y, -d)], 0); } }
            // Every corner may only move straight across: lock nothing, stop when flat.
            let r = run(&s, &[paint(0)], n * m * 2);
            // What a viewer in front sees, and how much of it lies back, and the reverse.
            let (mut f, mut b) = (0., 0.);
            for t in &r.tris {
                let [p, q, o] = t.v.map(|v| s.p[v as usize]);
                let c = (q - p).cross(o - p);
                if c.2.abs() < 0.8 * c.len() { continue; }
                if p.2.max(q.2).max(o.2) < -0.99 * d { f += c.len() * 0.5; }
                if p.2.min(q.2).min(o.2) > -0.01 * d { b += c.len() * 0.5; }
            }
            // A sheet at the back plane is dark from the front only if no front is left there.
            let flat = r.tris.iter().all(|t| { let z = t.v.map(|v| s.p[v as usize].2); z[0] == z[1] && z[1] == z[2] });
            let due = sunk(d, f.max(b));
            println!("SLAB {d} {n}x{m} back first {flip}: {} -> {}, error {:.3}, flat {flat}, back {f:.1} m2 front {b:.1} m2, whole wall due {:.3}{}", s.t.len(), r.tris.len(), r.error, due, if flat && r.error < due * 0.9 { "  UNDER" } else { "" });
        } } }
    }
    /// As `probe_slab`, but strong colours keep the cells apart in their plane.
    #[test]
    fn probe_checker() {
        let faces = [paint(0), Face { rgb: [0.9; 3], ..paint(9) }];
        for d in [0.15, 0.27, 0.4] { for (n, m) in [(4, 3), (8, 6)] { for flip in [false, true] { for part in [0, 1, 2] {
            let mut s = soup();
            let (w, h) = (n as f64 * 1.2, m as f64 * 1.5);
            let front = |s: &mut Soup| for i in 0..n { for j in 0..m { sheet(s, i as f64 * 1.2, j as f64 * 1.5, 1.2, 1.5, 0., (i + j) as u32 % 2); } };
            let back = |s: &mut Soup| for i in 0..n { for j in 0..m { let (x, y) = (i as f64 * 1.2, j as f64 * 1.5); s.quad([V3(x, y, -d), V3(x, y + 1.5, -d), V3(x + 1.2, y + 1.5, -d), V3(x + 1.2, y, -d)], (i + j) as u32 % 2); } };
            if flip { back(&mut s); front(&mut s); } else { front(&mut s); back(&mut s); }
            for i in 0..n { let x = i as f64 * 1.2; for y in [0., h] { s.quad([V3(x, y, 0.), V3(x + 1.2, y, 0.), V3(x + 1.2, y, -d), V3(x, y, -d)], i as u32 % 2); } }
            for j in 0..m { let y = j as f64 * 1.5; for x in [0., w] { s.quad([V3(x, y, 0.), V3(x, y + 1.5, 0.), V3(x, y + 1.5, -d), V3(x, y, -d)], j as u32 % 2); } }
            let target = n * m * [4, 3, 2][part];
            let r = run(&s, &faces, target);
            // Lines of sight from the front and from the back over the slab:
            // where the first sheet lies at the far plane, the near source shades it.
            let tree = Tree::new(r.tris.iter().map(|t| t.v.map(|v| s.p[v as usize])));
            let (mut f, mut b, mut all) = (0., 0., 0.);
            for i in 0..n * 8 { for j in 0..m * 8 {
                let (x, y) = ((i as f64 + 0.47) * w / (n as f64 * 8.), (j as f64 + 0.41) * h / (m as f64 * 8.));
                all += 1.;
                if let Some((t, _)) = tree.hit(V3(x, y, 1.), V3(0., 0., -1.), 9.) { if t > 1. + 0.95 * d { f += 1.; } }
                if let Some((t, _)) = tree.hit(V3(x, y, -d - 1.), V3(0., 0., 1.), 9.) { if t > 1. + 0.95 * d { b += 1.; } }
            } }
            let area = f64::max(f, b) / all * w * h;
            let due = sunk(d, area);
            println!("CHK {d} {n}x{m} back first {flip} target {target}: {} -> {}, error {:.3}, dark {area:.1} of {:.1} m2, due {due:.3}{}", s.t.len(), r.tris.len(), r.error, w * h, if r.error < due * 0.9 { "  UNDER" } else { "" });
        } } } }
    }
    /// The pane of `a_pane_does_not_sink_into_its_wall`, wall in one or many pieces.
    #[test]
    fn probe_sink() {
        let faces = [paint(0), Face { rgb: [0.; 3], material: 9, ..paint(0) }];
        for n in [1, 2, 4, 8] { for (f, b) in [(0.04, -0.02), (0.05, -0.05), (0.02, -0.04)] {
            let mut s = soup();
            grid(&mut s, 0., 0., 9., 9., 0., 0, n, n);
            s.block(V3(4.1, 4.2, b), V3(1., 1., f - b), 1);
            let p = &s.p;
            s.t.retain(|t| t.face == 0 || !t.v.iter().all(|&v| p[v as usize].2 == b));
            let r = run(&s, &faces, 4);
            let z: Vec<f64> = r.tris.iter().filter(|t| t.face == 1).flat_map(|t| t.v).map(|v| s.p[v as usize].2).collect();
            println!("SINK wall {n}x{n}, front {f} back {b}: error {:.3}, pane corners at {z:?}", r.error);
        } }
    }
}
