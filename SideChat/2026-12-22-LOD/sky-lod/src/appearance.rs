//! Keep the look when geometry goes away.
//!
//! Removing windows from a wall must leave a wall of the average colour, not
//! a bare wall. After every reduction, rays run onto each new face from the
//! outside. Whatever the old geometry showed there is averaged into the new
//! face. Areas covered by another new face are skipped, because that face
//! already represents them.
use crate::simplify::{Face, Glow, Tri};
use crate::vec::V3;

const LEAF: usize = 4;
const NONE: u32 = u32::MAX;

/// Four children, tested together. `at` is a node for `n` = 0, otherwise the
/// first of `n` items. Unused slots have an empty box.
#[derive(Clone, Copy)]
struct Node {
    lo: [[f32; 4]; 3],
    hi: [[f32; 4]; 3],
    at: [u32; 4],
    n: [u8; 4],
}
/// Small static tree over one group.
#[derive(Clone, Default)]
pub struct Tree {
    nodes: Vec<Node>,
    /// Corner, two edges and the index in the source list.
    items: Vec<(V3, V3, V3, u32)>,
}
/// One triangle while the tree is built: centre, box, index.
type Item = ([f32; 3], [f32; 3], [f32; 3], u32);

impl Tree {
    pub fn new(list: impl Iterator<Item = [V3; 3]>) -> Self {
        let source: Vec<[V3; 3]> = list.collect();
        let mut keys: Vec<Item> = source
            .iter()
            .enumerate()
            .map(|(i, [a, b, c])| {
                let (lo, hi) = (a.min(*b).min(*c).f32(), a.max(*b).max(*c).f32());
                // Room for rounding to f32 and for touching rays.
                let pad = |k: usize| (lo[k].abs().max(hi[k].abs()) + 1.) * 3e-7;
                ([0, 1, 2].map(|k| lo[k] + hi[k]), [0, 1, 2].map(|k| lo[k] - pad(k)), [0, 1, 2].map(|k| hi[k] + pad(k)), i as u32)
            })
            .collect();
        let mut nodes = Vec::with_capacity(keys.len() / 4 + 1);
        if !keys.is_empty() {
            let n = keys.len();
            Self::split(&mut keys, 0, n, &mut nodes);
        }
        let items = keys
            .iter()
            .map(|k| {
                let [a, b, c] = source[k.3 as usize];
                (a, b - a, c - a, k.3)
            })
            .collect();
        Self { nodes, items }
    }
    /// Order `items` so that both halves are apart. Returns the middle.
    fn halve(items: &mut [Item]) -> usize {
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for i in items.iter() {
            for k in 0..3 {
                lo[k] = lo[k].min(i.0[k]);
                hi[k] = hi[k].max(i.0[k]);
            }
        }
        let axis = (0..3).max_by(|&a, &b| (hi[a] - lo[a]).total_cmp(&(hi[b] - lo[b]))).unwrap();
        let mid = items.len().div_ceil(2).next_multiple_of(LEAF).min(items.len() - 1);
        items.select_nth_unstable_by(mid, |a, b| a.0[axis].total_cmp(&b.0[axis]).then(a.3.cmp(&b.3)));
        mid
    }
    fn split(items: &mut [Item], first: usize, end: usize, nodes: &mut Vec<Node>) -> u32 {
        let me = nodes.len();
        nodes.push(Node { lo: [[f32::MAX; 4]; 3], hi: [[f32::MIN; 4]; 3], at: [0; 4], n: [0; 4] });
        let mut cuts = [first, end, end, end, end];
        if end - first > LEAF {
            let m = first + Self::halve(&mut items[first..end]);
            let l = if m - first > LEAF { first + Self::halve(&mut items[first..m]) } else { m };
            let r = if end - m > LEAF { m + Self::halve(&mut items[m..end]) } else { end };
            cuts = [first, l, m, r, end];
        }
        for k in 0..4 {
            let (a, b) = (cuts[k], cuts[k + 1]);
            if a == b {
                continue;
            }
            for i in &items[a..b] {
                for x in 0..3 {
                    let node = &mut nodes[me];
                    node.lo[x][k] = node.lo[x][k].min(i.1[x]);
                    node.hi[x][k] = node.hi[x][k].max(i.2[x]);
                }
            }
            if b - a <= LEAF {
                nodes[me].at[k] = a as u32;
                nodes[me].n[k] = (b - a) as u8;
            } else {
                let child = Self::split(items, a, b, nodes);
                nodes[me].at[k] = child;
            }
        }
        me as u32
    }
    /// Nearest hit in 0..=limit along unit `d`. Both sides count.
    pub fn hit(&self, o: V3, d: V3, limit: f64) -> Option<(f64, u32)> {
        self.hit_if(o, d, limit, |_| true)
    }
    pub fn hit_if(&self, o: V3, d: V3, limit: f64, take: impl Fn(u32) -> bool) -> Option<(f64, u32)> {
        if self.nodes.is_empty() {
            return None;
        }
        let mut best: Option<(f64, u32)> = None;
        let mut far = limit as f32 * (1. + 1e-6) + 1e-6;
        let start = o.f32();
        // A finite slope keeps 0 times infinity out of the box test.
        let inv = d.f32().map(|d| if d.abs() < 1e-30 { 1e30f32.copysign(d) } else { 1. / d });
        let mut stack = [(0f32, 0u32); 64];
        let mut top = 1;
        while top > 0 {
            top -= 1;
            let (near, id) = stack[top];
            if near > far {
                continue;
            }
            let node = &self.nodes[id as usize];
            let (mut a, mut b) = ([0f32; 4], [far; 4]);
            for x in 0..3 {
                for k in 0..4 {
                    let p = (node.lo[x][k] - start[x]) * inv[x];
                    let q = (node.hi[x][k] - start[x]) * inv[x];
                    a[k] = a[k].max(p.min(q));
                    b[k] = b[k].min(p.max(q));
                }
            }
            let base = top;
            for k in 0..4 {
                // The bounds are padded, and so is the comparison.
                if a[k] > b[k] + 1e-6 * (1. + b[k].abs()) || node.lo[0][k] > node.hi[0][k] {
                    continue;
                }
                if node.n[k] == 0 {
                    // Nearest child on top of the stack.
                    let mut j = top;
                    while j > base && stack[j - 1].0 < a[k] {
                        stack[j] = stack[j - 1];
                        j -= 1;
                    }
                    stack[j] = (a[k], node.at[k]);
                    top += 1;
                    continue;
                }
                let first = node.at[k] as usize;
                for &(p, e, f, i) in &self.items[first..first + node.n[k] as usize] {
                    let h = d.cross(f);
                    let det = e.dot(h);
                    if det.abs() < 1e-14 {
                        continue;
                    }
                    let inv = 1. / det;
                    let s = o - p;
                    let u = s.dot(h) * inv;
                    if !(-1e-9..=1. + 1e-9).contains(&u) {
                        continue;
                    }
                    let q = s.cross(e);
                    let v = d.dot(q) * inv;
                    let t = f.dot(q) * inv;
                    if v >= -1e-9 && u + v <= 1. + 1e-9 && t >= 0. && t <= limit {
                        // Ties go to the later triangle, as in the depth test.
                        if best.is_none_or(|(b, k)| t < b - 1e-9 || (t <= b + 1e-9 && i > k)) && take(i) {
                            best = Some((t, i));
                            far = far.min(t as f32 * (1. + 1e-6) + 1e-6);
                        }
                    }
                }
            }
        }
        best
    }
    /// Does any item whose box meets lo..hi satisfy `take`?
    pub fn any_in(&self, lo: V3, hi: V3, take: impl Fn(u32) -> bool) -> bool {
        if self.nodes.is_empty() {
            return false;
        }
        let (lo, hi) = (lo.f32(), hi.f32());
        let mut stack = [0u32; 64];
        let mut top = 1;
        while top > 0 {
            top -= 1;
            let node = &self.nodes[stack[top] as usize];
            for k in 0..4 {
                if (0..3).any(|x| node.lo[x][k] > hi[x] || node.hi[x][k] < lo[x]) {
                    continue;
                }
                if node.n[k] == 0 {
                    stack[top] = node.at[k];
                    top += 1;
                    continue;
                }
                let first = node.at[k] as usize;
                if self.items[first..first + node.n[k] as usize].iter().any(|i| take(i.3)) {
                    return true;
                }
            }
        }
        false
    }
    /// Smallest index among the items near a point that satisfies `take`.
    pub fn first_near(&self, q: V3, reach: f64, take: impl Fn(u32) -> bool) -> Option<u32> {
        let mut best = NONE;
        if self.nodes.is_empty() {
            return None;
        }
        let (q, r) = (q.f32(), reach as f32 * (1. + 1e-6) + 1e-6);
        let mut stack = [0u32; 64];
        let mut top = 1;
        while top > 0 {
            top -= 1;
            let node = &self.nodes[stack[top] as usize];
            for k in 0..4 {
                if (0..3).any(|x| node.lo[x][k] - r > q[x] || node.hi[x][k] + r < q[x]) {
                    continue;
                }
                if node.n[k] == 0 {
                    stack[top] = node.at[k];
                    top += 1;
                    continue;
                }
                let first = node.at[k] as usize;
                for i in &self.items[first..first + node.n[k] as usize] {
                    if i.3 < best && take(i.3) {
                        best = i.3;
                    }
                }
            }
        }
        (best != NONE).then_some(best)
    }
}

/// New look of one reduced face. `base` lends its material.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tint {
    pub tri: u32,
    pub base: u32,
    pub rgb: [f32; 3],
}

/// The red closest to `red` that makes a pane shine as much as `share` of
/// it did.
fn switch(pane: &Face, red: f32, share: f32) -> f32 {
    let at = |k: i32| (k as f32 / STEPS).powi(2);
    let shine = |k: i32| Face { rgb: [at(k), 0., 0.], ..*pane }.shine();
    let far = |k: i32| (shine(k) - share).abs();
    let least = (0..=STEPS as i32).map(far).fold(f32::INFINITY, f32::min);
    let fits = (0..=STEPS as i32).filter(|&k| far(k) <= least + 0.02);
    at(fits.min_by(|&a, &b| (at(a) - red).abs().total_cmp(&(at(b) - red).abs())).unwrap())
}

/// Display steps per channel. Coarse enough that corners can be shared.
const STEPS: f32 = 64.;

/// Average what `old` showed onto each face of `new`. `reach` is how far a
/// removed detail may have stood in front of or behind the new face.
/// `changed` marks old triangles that are gone or have moved, `fresh` new ones
/// that have moved. A face at its old place without any change near it keeps
/// its look and needs no rays.
/// `before` holds `old`, `others` whatever else stands nearby. `position`
/// uses the same coordinates as both trees.
#[allow(clippy::too_many_arguments)]
pub fn bake(
    old: &[Tri],
    changed: &dyn Fn(u32) -> bool,
    new: &[Tri],
    fresh: &dyn Fn(u32) -> bool,
    position: &dyn Fn(u32) -> V3,
    faces: &dyn Fn(u32) -> Face,
    before: &Tree,
    others: &Tree,
    error: f64,
    samples: usize,
) -> Vec<Tint> {
    let reach = 1. + 2. * error;
    // Built on first use: many groups keep every colour.
    let mut after: Option<Tree> = None;
    let mut out = vec![];
    // Per quarter of the face: source face and number of rays.
    let mut seen: [Vec<(u32, u32)>; 4] = Default::default();
    let mut spots: Vec<(usize, V3, f64, u32)> = vec![];
    for (i, t) in new.iter().enumerate() {
        let [a, b, c] = t.v.map(position);
        let m = (b - a).cross(c - a);
        let l = m.len();
        if l < 1e-9 {
            continue;
        }
        let n = m * (1. / l);
        for q in &mut seen {
            q.clear();
        }
        let r = V3(n.0.abs(), n.1.abs(), n.2.abs()) * reach;
        let moved = fresh(i as u32);
        let beside = |j: u32| {
            (moved || changed(j)) && old[j as usize].face != t.face && {
                let h = old[j as usize].v.map(|v| (position(v) - a).dot(n));
                h.iter().any(|&h| h >= -reach) && h.iter().any(|&h| h <= reach)
            }
        };
        if !before.any_in(a.min(b).min(c) - r, a.max(b).max(c) + r, beside) {
            continue;
        }
        // A face about as small as the error shows one colour. On a larger
        // one, removed trim along an edge must not tint the middle.
        let wide = l * 0.5 > (3. * error).powi(2);
        let most = if wide { samples * 8 } else { samples };
        spots.clear();
        let mut same = true;
        for k in 0..most {
            // A large face that shows nothing but itself in a quarter of all
            // samples is left alone.
            if same && k == samples * 2 {
                break;
            }
            // Additive recurrence, rotated per face. Repeatable.
            let r = (k as f64 + 0.5) + i as f64 * 0.137;
            let (mut u, mut v) = ((r * 0.754_877_666).fract(), (r * 0.569_840_291).fract());
            if u + v > 1. {
                (u, v) = (1. - u, 1. - v);
            }
            let quarter = match () {
                _ if !wide => 0,
                _ if u > 0.5 => 1,
                _ if v > 0.5 => 2,
                _ if u + v < 0.5 => 3,
                _ => 0,
            };
            let o = a + (b - a) * u + (c - a) * v + n * reach;
            let (d, f) = before.hit(o, -n, reach * 2.).map_or((0., NONE), |h| (h.0, old[h.1 as usize].face));
            same &= f == t.face || f == NONE;
            spots.push((quarter, o, d, f));
        }
        // Only its own colour is visible: nothing to average.
        if same {
            continue;
        }
        let after = after.get_or_insert_with(|| Tree::new(new.iter().map(|t| t.v.map(position))));
        for &(quarter, o, d, f) in &spots {
            // Terrain or a neighbouring group may show here, not this face.
            if f == NONE
                || after.hit(o, -n, reach * 0.999).is_some_and(|h| h.1 != i as u32 && h.0 < reach - 1e-4)
                || others.hit(o, -n, d.max(reach - 1e-4)).is_some()
            {
                continue;
            }
            match seen[quarter].iter_mut().find(|x| x.0 == f) {
                Some(x) => x.1 += 1,
                None => seen[quarter].push((f, 1)),
            }
        }
        let own = faces(t.face);
        let look = |q: &[(u32, u32)]| {
            let total: u32 = q.iter().map(|x| x.1).sum();
            let mut rgb = [0f32; 3];
            for &(f, w) in q {
                for (c, x) in rgb.iter_mut().zip(faces(f).rgb) {
                    *c += x * w as f32 / total as f32;
                }
            }
            // What the eye would see change, per channel.
            let d: [f32; 3] = std::array::from_fn(|k| rgb[k].max(0.).sqrt() - own.rgb[k].max(0.).sqrt());
            (d, rgb)
        };
        let dot = |a: [f32; 3], b: [f32; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        if wide && seen.iter().filter(|q| q.iter().map(|x| x.1).sum::<u32>() >= 3).count() < 3 {
            continue; // too little of the face is visible to judge all of it
        }
        // Only a change that all quarters agree on is a change of the face.
        let Some((q, (least, rgb))) = seen
            .iter()
            .filter(|q| !q.is_empty())
            .map(|q| (q, look(q)))
            .min_by(|a, b| dot(a.1 .0, a.1 .0).total_cmp(&dot(b.1 .0, b.1 .0)))
        else {
            continue;
        };
        if q.len() == 1 && q[0].0 == t.face {
            continue;
        }
        // One quarter turning blue and another red is no change of the face.
        if seen.iter().any(|q| !q.is_empty() && dot(look(q).0, least) < 0.5 * dot(least, least)) {
            continue;
        }
        let mut kinds: Vec<(u16, u32, u32)> = vec![];
        for &(f, w) in q {
            let m = faces(f).material;
            match kinds.iter_mut().find(|k| k.0 == m) {
                Some(k) => k.1 += w,
                None => kinds.push((m, w, f)),
            }
        }
        let best = kinds.iter().map(|k| k.1).max().unwrap();
        // On a tie the face keeps what it was.
        // A large face changes its material only if every quarter says so.
        let kept = wide && seen.iter().any(|q| q.iter().any(|x| faces(x.0).material == own.material));
        let base = if kept || kinds.iter().any(|k| k.0 == own.material && k.1 == best) {
            t.face
        } else {
            kinds.iter().find(|k| k.1 == best).unwrap().2
        };
        let mut rgb = rgb.map(|c| {
            let q = (c.max(0.).sqrt() * STEPS).round() / STEPS;
            q * q
        });
        // Light of its own does not follow from a mean colour.
        let of = faces(base);
        let total = q.iter().map(|x| x.1).sum::<u32>() as f32;
        let share = |k: &dyn Fn(&Face) -> f32| q.iter().map(|x| k(&faces(x.0)) * x.1 as f32).sum::<f32>() / total;
        match of.glow {
            Glow::None | Glow::Place => {}
            Glow::Rooms => rgb[0] = switch(&of, rgb[0], share(&Face::shine)),
            Glow::Lamp => {
                let own: [f32; 3] = std::array::from_fn(|k| share(&|f| if f.glow == Glow::Lamp { f.rgb[k] } else { 0. }));
                rgb = own.map(|c| ((c.max(0.).sqrt() * STEPS).round() / STEPS).powi(2));
            }
        }
        out.push(Tint { tri: i as u32, base, rgb });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn face(rgb: [f32; 3], material: u16) -> Face {
        Face { rgb, material, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false }
    }
    fn whole(t: &[Tri], p: &[V3]) -> Tree {
        Tree::new(t.iter().map(|t| t.v.map(|v| p[v as usize])))
    }
    /// Wall in the xy plane facing +z, with a window over a quarter of it.
    fn wall() -> (Vec<V3>, Vec<Tri>, Vec<Face>) {
        let mut p = vec![];
        let mut t = vec![];
        let mut quad = |x0: f64, y0: f64, x1: f64, y1: f64, z: f64, face: u32| {
            let n = p.len() as u32;
            p.extend([V3(x0, y0, z), V3(x1, y0, z), V3(x1, y1, z), V3(x0, y1, z)]);
            t.push(Tri { v: [n, n + 1, n + 2], face });
            t.push(Tri { v: [n, n + 2, n + 3], face });
        };
        quad(0., 0., 4., 4., 0., 0);
        quad(1., 1., 3., 3., 0.1, 1);
        (p, t, vec![face([1.; 3], 1), face([0.; 3], 2)])
    }
    #[test]
    fn a_face_that_moves_in_front_of_another_is_looked_at_again() {
        // White comes forward through a black sheet that stays where it was.
        let p = [V3(0., 0., -0.2), V3(1., 0., -0.2), V3(0., 1., -0.2), V3(0., 0., -0.1), V3(1., 0., -0.1), V3(0., 1., -0.1), V3(0., 0., 0.), V3(1., 0., 0.), V3(0., 1., 0.)];
        let t = [Tri { v: [0, 1, 2], face: 0 }, Tri { v: [3, 4, 5], face: 1 }];
        let new = [Tri { v: [6, 7, 8], face: 0 }, t[1]];
        let f = [[1.; 3], [0.; 3]].map(|rgb| Face { rgb, material: 0, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false });
        let got = bake(&t, &|i| i == 0, &new, &|i| i == 0, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0.2, 8);
        assert!(got.iter().any(|t| t.tri == 0 && t.rgb[0] < 0.1), "{got:?}");
    }
    #[test]
    fn a_ray_along_an_axis_meets_the_edge_from_any_distance() {
        let p = [V3(0., 0., 0.), V3(-1., 0., 0.), V3(0., 1., 0.)];
        let tree = Tree::new([p].into_iter());
        for h in [1., 1e3, 1e6] {
            assert!(tree.hit(V3(0., 0.5, h), V3(0., 0., -1.), 2. * h).is_some(), "{h}");
        }
    }
    #[test]
    fn a_dark_pane_stays_dark_when_it_takes_in_its_frame() {
        let pane = Face { glow: Glow::Rooms, ..face([0.08, 0.2, 0.2], 37) };
        let lit = Face { rgb: [0.17, 0.2, 0.2], ..pane };
        assert!(pane.shine() == 0. && lit.shine() == 1.);
        // Whatever colour comes in, light comes only from lit rooms.
        for red in [0.02f32, 0.08, 0.12, 0.3, 0.6] {
            assert_eq!(Face { rgb: [switch(&pane, red, 0.), 0., 0.], ..pane }.shine(), 0., "{red}");
            assert!(Face { rgb: [switch(&pane, red, 1.), 0., 0.], ..pane }.shine() > 0.98, "{red}");
            let half = Face { rgb: [switch(&pane, red, 0.5), 0., 0.], ..pane }.shine();
            assert!((half - 0.5).abs() < 0.1, "{red}: {half}");
        }
        assert!((switch(&pane, 0.02, 0.) - 0.02).abs() < 0.005 && (switch(&pane, 0.6, 1.) - 0.6).abs() < 0.02);
        // The same through the whole step: a pane with a bright frame before it.
        let (p, t, _) = wall();
        for (glass, bright) in [(pane, false), (lit, true)] {
            let f = [glass, face([0.9; 3], 1)];
            let got = bake(&t, &|_| true, &t[..2], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 2., 256);
            assert_eq!(got.len(), 2);
            for g in got {
                assert_eq!(Face { rgb: g.rgb, ..glass }.shine() > 0.5, bright, "{g:?}");
                assert!(g.rgb[1] > 0.3, "the frame still shows");
            }
        }
    }
    #[test]
    fn a_removed_window_darkens_its_wall() {
        let (p, t, f) = wall();
        let got = bake(&t, &|_| true, &t[..2], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0., 64);
        // The window sits in the middle, so the corners stay bare.
        assert!(got.iter().all(|g| g.rgb[0] > 0.9), "{got:?}");
        // Seen from far away the same wall is one spot.
        let got = bake(&t, &|_| true, &t[..2], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 2., 256);
        assert_eq!(got.len(), 2);
        for g in got {
            assert_eq!(g.base, 0, "three quarters are still wall");
            assert!((g.rgb[0] - 0.75).abs() < 0.04, "{:?}", g.rgb);
        }
    }
    #[test]
    fn quarters_that_disagree_leave_the_wall_alone() {
        let (p, mut t, _) = wall();
        let f = [face([0.25; 3], 1), face([1., 0.25, 0.25], 1), face([0.25, 0.25, 1.], 1), face([0.25, 1., 0.25], 1)];
        let mut p = p[..4].to_vec();
        t.truncate(1);
        // The four quarters of the first triangle, one of them split colours.
        let c = [V3(0., 0., 0.1), V3(4., 0., 0.1), V3(4., 4., 0.1)];
        let m = [(c[0] + c[1]) * 0.5, (c[1] + c[2]) * 0.5, (c[2] + c[0]) * 0.5];
        for (q, k) in [([c[0], m[0], m[2]], 1), ([m[0], c[1], m[1]], 2), ([m[2], m[1], c[2]], 3), ([m[0], m[1], m[2]], 1)] {
            let n = p.len() as u32;
            p.extend(q);
            t.push(Tri { v: [n, n + 1, n + 2], face: k });
        }
        assert_eq!(bake(&t, &|_| true, &t[..1], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0.1, 32), vec![]);
    }
    #[test]
    fn a_window_grid_tints_even_a_large_wall() {
        let (p, mut t, f) = wall();
        // Sixty-four small windows over half of each cell.
        let mut p = p[..4].to_vec();
        t.truncate(2);
        for k in 0..64 {
            let (x, y) = ((k % 8) as f64 * 0.5, (k / 8) as f64 * 0.5);
            let n = p.len() as u32;
            p.extend([V3(x, y, 0.1), V3(x + 0.25, y, 0.1), V3(x + 0.25, y + 0.5, 0.1), V3(x, y + 0.5, 0.1)]);
            t.extend([Tri { v: [n, n + 1, n + 2], face: 1 }, Tri { v: [n, n + 2, n + 3], face: 1 }]);
        }
        let got = bake(&t, &|_| true, &t[..2], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0.1, 32);
        assert_eq!(got.len(), 2);
        for g in got {
            assert!((g.rgb[0] - 0.5).abs() < 0.12, "{:?}", g.rgb);
        }
    }
    #[test]
    fn a_kept_window_is_not_counted_twice() {
        let (p, t, f) = wall();
        assert_eq!(bake(&t, &|_| true, &t, &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0., 64), vec![]);
    }
    #[test]
    fn something_behind_the_wall_is_ignored() {
        let (mut p, t, f) = wall();
        for q in &mut p[4..] {
            q.2 = -0.1;
        }
        assert_eq!(bake(&t, &|_| true, &t[..2], &|_| false, &|i| p[i as usize], &|i| f[i as usize], &whole(&t, &p), &Tree::default(), 0., 64), vec![]);
    }
    #[test]
    fn the_tree_agrees_with_testing_everything() {
        let mut s = 7u64;
        let mut r = || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 40) as f64 / (1u64 << 24) as f64
        };
        let p: Vec<V3> = (0..900).map(|_| V3(r() * 9., r() * 9., r() * 9.)).collect();
        let t: Vec<Tri> = (0..300).map(|i| Tri { v: [i * 3, i * 3 + 1, i * 3 + 2], face: 0 }).collect();
        let all = whole(&t, &p);
        let one: Vec<Tree> = t.iter().map(|t| whole(&[*t], &p)).collect();
        let mut hits = 0;
        for k in 0..400 {
            let o = V3(r() * 9., r() * 9., -1.);
            let d = if k % 3 == 0 { V3(0., 0., 1.) } else { V3(r() - 0.5, r() - 0.5, 1.) };
            let d = d * (1. / d.len());
            let slow = one.iter().filter_map(|x| x.hit(o, d, 20.)).map(|x| x.0).fold(f64::INFINITY, f64::min);
            let fast = all.hit(o, d, 20.).map_or(f64::INFINITY, |x| x.0);
            hits += usize::from(fast.is_finite());
            assert!(slow == fast || (slow - fast).abs() < 1e-9, "{slow} {fast}");
        }
        assert!(hits > 200);
    }
}
