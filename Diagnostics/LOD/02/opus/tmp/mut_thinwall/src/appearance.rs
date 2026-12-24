//! Keep the look when geometry goes away.
//!
//! Removing windows from a wall must leave a wall of the average colour, not
//! a bare wall. After every reduction, rays run onto each new face from the
//! outside. Whatever the old geometry showed there is averaged into the new
//! face. Areas covered by another new face are skipped, because that face
//! already represents them.
use crate::simplify::{Face, Tri};
use crate::vec::V3;

const LEAF: usize = 4;

struct Node {
    lo: V3,
    hi: V3,
    /// Leaf: first item and count. Inner: right child, count 0.
    at: u32,
    n: u32,
}
/// Small static tree over one group.
pub struct Tree {
    nodes: Vec<Node>,
    /// Corner, two edges and the index in the source list.
    items: Vec<(V3, V3, V3, u32)>,
}
impl Tree {
    /// `others` are numbered after `tris`.
    pub fn new(tris: &[Tri], position: &dyn Fn(u32) -> V3, others: &[[V3; 3]]) -> Self {
        let mut items: Vec<(V3, V3, V3, u32)> = tris
            .iter()
            .map(|t| t.v.map(position))
            .chain(others.iter().copied())
            .enumerate()
            .map(|(i, [a, b, c])| (a, b - a, c - a, i as u32))
            .collect();
        let mut nodes = vec![];
        let n = items.len();
        if n > 0 {
            Self::split(&mut items, 0, n, &mut nodes);
        }
        Self { nodes, items }
    }
    fn split(items: &mut [(V3, V3, V3, u32)], first: usize, end: usize, nodes: &mut Vec<Node>) {
        let (mut lo, mut hi) = (V3(1e30, 1e30, 1e30), V3(-1e30, -1e30, -1e30));
        for t in &items[first..end] {
            for p in [t.0, t.0 + t.1, t.0 + t.2] {
                lo = lo.min(p);
                hi = hi.max(p);
            }
        }
        let me = nodes.len();
        nodes.push(Node { lo, hi, at: first as u32, n: (end - first) as u32 });
        if end - first <= LEAF {
            return;
        }
        let d = hi - lo;
        let axis = if d.0 >= d.1 && d.0 >= d.2 { 0 } else if d.1 >= d.2 { 1 } else { 2 };
        let mid = (first + end) / 2;
        let key = |t: &(V3, V3, V3, u32)| (t.0 * 3. + t.1 + t.2).axis(axis);
        items[first..end].select_nth_unstable_by(mid - first, |a, b| key(a).total_cmp(&key(b)).then(a.3.cmp(&b.3)));
        Self::split(items, first, mid, nodes);
        let right = nodes.len() as u32;
        Self::split(items, mid, end, nodes);
        nodes[me].at = right;
        nodes[me].n = 0;
    }
    /// Nearest hit in 0..=limit along unit `d`. Both sides count.
    pub fn hit(&self, o: V3, d: V3, limit: f64) -> Option<(f64, u32)> {
        self.hit_if(o, d, limit, &|_| true)
    }
    pub fn hit_if(&self, o: V3, d: V3, limit: f64, take: &dyn Fn(u32) -> bool) -> Option<(f64, u32)> {
        let mut best: Option<(f64, u32)> = None;
        let mut stack = [0u32; 48];
        let mut n = usize::from(!self.nodes.is_empty());
        let inv = [1. / d.0, 1. / d.1, 1. / d.2];
        while n > 0 {
            n -= 1;
            let id = stack[n] as usize;
            let node = &self.nodes[id];
            let far = best.map_or(limit, |b| b.0);
            let (mut a, mut b) = (-1e-9, far);
            for (k, inv) in inv.iter().enumerate() {
                let (p, lo, hi) = (o.axis(k), node.lo.axis(k), node.hi.axis(k));
                if inv.is_finite() {
                    let (x, y) = ((lo - 1e-9 - p) * inv, (hi + 1e-9 - p) * inv);
                    a = f64::max(a, x.min(y));
                    b = f64::min(b, x.max(y));
                } else if p < lo - 1e-9 || p > hi + 1e-9 {
                    b = -1.;
                }
            }
            if a > b {
                continue;
            }
            if node.n == 0 {
                stack[n] = id as u32 + 1;
                stack[n + 1] = node.at;
                n += 2;
                continue;
            }
            for &(p, e, f, i) in &self.items[node.at as usize..(node.at + node.n) as usize] {
                let h = d.cross(f);
                let det = e.dot(h);
                if det.abs() < 1e-14 {
                    continue;
                }
                let s = o - p;
                let u = s.dot(h) / det;
                let q = s.cross(e);
                let v = d.dot(q) / det;
                let t = f.dot(q) / det;
                if u >= -1e-9 && v >= -1e-9 && u + v <= 1. + 1e-9 && t >= 0. && t <= limit && take(i) {
                    // Ties go to the later triangle, as in the depth test.
                    if best.is_none_or(|(b, k)| t < b - 1e-9 || (t <= b + 1e-9 && i > k)) {
                        best = Some((t, i));
                    }
                }
            }
        }
        best
    }
}

/// New look of one reduced face. `base` lends its material.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tint {
    pub tri: u32,
    pub base: u32,
    pub rgb: [f32; 3],
}

/// Display steps per channel. Coarse enough that corners can be shared.
const STEPS: f32 = 64.;

/// Average what `old` showed onto each face of `new`. `reach` is how far a
/// removed detail may have stood in front of or behind the new face.
pub fn bake(
    old: &[Tri],
    new: &[Tri],
    position: &dyn Fn(u32) -> V3,
    faces: &dyn Fn(u32) -> Face,
    others: &[[V3; 3]],
    error: f64,
    samples: usize,
) -> Vec<Tint> {
    let reach = 1. + 2. * error;
    let (before, after) = (Tree::new(old, position, others), Tree::new(new, position, others));
    let mut out = vec![];
    // Per quarter of the face: source face and number of rays.
    let mut seen: [Vec<(u32, u32)>; 4] = Default::default();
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
        // A face about as small as the error shows one colour. On a larger
        // one, removed trim along an edge must not tint the middle.
        let wide = l * 0.5 > (3. * error).powi(2);
        let samples = if wide { samples * 8 } else { samples };
        for k in 0..samples {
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
            let p = a + (b - a) * u + (c - a) * v;
            let o = p + n * reach;
            if after.hit(o, -n, reach * 0.999).is_some_and(|h| h.1 != i as u32 && h.0 < reach - 1e-4) {
                continue;
            }
            let Some((_, s)) = before.hit(o, -n, reach * 2.) else { continue };
            // Terrain or a neighbouring group shows here, not this face.
            let Some(f) = old.get(s as usize).map(|t| t.face) else { continue };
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
        let mut kinds: Vec<(u8, u32, u32)> = vec![];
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
        let rgb = rgb.map(|c| {
            let q = (c.max(0.).sqrt() * STEPS).round() / STEPS;
            q * q
        });
        out.push(Tint { tri: i as u32, base, rgb });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn face(rgb: [f32; 3], material: u8) -> Face {
        Face { rgb, material, normal: [0; 3], gloss: false, fixed: false }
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
    fn a_removed_window_darkens_its_wall() {
        let (p, t, f) = wall();
        let got = bake(&t, &t[..2], &|i| p[i as usize], &|i| f[i as usize], &[], 0., 64);
        // The window sits in the middle, so the corners stay bare.
        assert!(got.iter().all(|g| g.rgb[0] > 0.9), "{got:?}");
        // Seen from far away the same wall is one spot.
        let got = bake(&t, &t[..2], &|i| p[i as usize], &|i| f[i as usize], &[], 2., 256);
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
        assert_eq!(bake(&t, &t[..1], &|i| p[i as usize], &|i| f[i as usize], &[], 0.1, 32), vec![]);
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
        let got = bake(&t, &t[..2], &|i| p[i as usize], &|i| f[i as usize], &[], 0.1, 32);
        assert_eq!(got.len(), 2);
        for g in got {
            assert!((g.rgb[0] - 0.5).abs() < 0.12, "{:?}", g.rgb);
        }
    }
    #[test]
    fn a_kept_window_is_not_counted_twice() {
        let (p, t, f) = wall();
        assert_eq!(bake(&t, &t, &|i| p[i as usize], &|i| f[i as usize], &[], 0., 64), vec![]);
    }
    #[test]
    fn something_behind_the_wall_is_ignored() {
        let (mut p, t, f) = wall();
        for q in &mut p[4..] {
            q.2 = -0.1;
        }
        assert_eq!(bake(&t, &t[..2], &|i| p[i as usize], &|i| f[i as usize], &[], 0., 64), vec![]);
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
        let all = Tree::new(&t, &|i| p[i as usize], &[]);
        let one: Vec<Tree> = t.iter().map(|t| Tree::new(&[*t], &|i| p[i as usize], &[])).collect();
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
