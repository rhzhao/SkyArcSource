//! Module 2 · a continuous hierarchy of small triangle clusters.
//!
//! Build (offline, once per immutable page):
//!   weld by position → clusters of ≤128 triangles → groups of ~16 clusters
//!   → lock corners shared between groups → halve each group → split into
//!   new clusters → repeat with different group borders.
//! Draw (every frame, any number of views): a cluster is drawn exactly when
//! its own error is invisible and its parent's error is not. Both tests use
//! data stored in the cluster, so they can run in any order and in parallel.
//!
//! Every member of a group shares one error and one sphere. The whole group
//! therefore switches at the same instant, and its border is identical on
//! both sides of the switch. That is what keeps the surface closed.
use crate::appearance::bake;
use crate::simplify::{cells, reduce, Face, Options, Tri};
use crate::vec::V3;
use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;

pub const CLUSTER: usize = 128;
/// Clusters per group. Larger groups lock fewer corners, smaller groups
/// adapt to distance more finely.
pub const GROUP: usize = 16;
pub const ROOT: f32 = f32::INFINITY;

/// One input page. Triangles index `positions` and `faces` separately.
pub struct Page<'a> {
    pub positions: &'a [[f32; 3]],
    /// Position index per corner, three per triangle.
    pub corners: &'a [u32],
    /// Face index per triangle.
    pub face: &'a [u32],
    pub faces: &'a [Face],
    /// Triangles of other meshes inside a box, such as terrain. Reduced
    /// faces may not pass through them.
    pub around: Option<Around<'a>>,
}
pub type Around<'a> = &'a (dyn Fn(V3, V3, &mut Vec<[V3; 3]>) + Sync);

#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub struct Sphere {
    pub c: [f32; 3],
    pub r: f32,
}
impl Sphere {
    fn holds(&self, o: &Sphere) -> bool {
        let d = (V3::of(self.c) - V3::of(o.c)).len();
        d + o.r as f64 <= self.r as f64 * (1. + 1e-5) + 1e-3
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub struct Cluster {
    /// Encloses this cluster's own triangles. For frustum and occlusion.
    pub bounds: Sphere,
    /// Error of these triangles against the original, and the sphere at
    /// which it is judged. Zero for original triangles.
    pub own: Sphere,
    pub error: f32,
    /// Same for the coarser replacement. ROOT when there is none.
    pub parent: Sphere,
    pub parent_error: f32,
    pub first: u32,
    pub count: u32,
    pub level: u32,
    /// Group that replaces this cluster, and the group that made it.
    pub up: u32,
    pub down: u32,
}

#[derive(Default, Debug, Clone)]
pub struct Dag {
    pub clusters: Vec<Cluster>,
    /// Three welded corner ids and one face id per triangle, all levels.
    pub tris: Vec<Tri>,
    /// Averaged faces, numbered after those of the page, and for each the
    /// page face that lends its material.
    pub tints: Vec<Face>,
    pub base: Vec<u32>,
    pub levels: Vec<Level>,
    pub groups: u32,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Level {
    pub clusters: usize,
    pub triangles: usize,
    pub groups: usize,
    /// Groups that had to fall back to the coarse grid, or could not shrink.
    pub cells: usize,
    pub stuck: usize,
    pub error_median: f32,
    pub error_max: f32,
}

struct Leaf {
    tris: Vec<Tri>,
    index: usize,
}

/// Sort by position along the widest axis and cut at a multiple of `leaf`.
/// `skew` moves the cut so that consecutive levels do not share borders.
fn split<T: Copy>(
    items: &mut [T],
    leaf: usize,
    skew: f64,
    at: &dyn Fn(&T) -> (V3, u32),
    out: &mut dyn FnMut(&[T]),
) {
    if items.len() <= leaf {
        if !items.is_empty() {
            out(items);
        }
        return;
    }
    let (mut lo, mut hi) = (V3(f64::MAX, f64::MAX, f64::MAX), V3(f64::MIN, f64::MIN, f64::MIN));
    for i in items.iter() {
        let p = at(i).0;
        lo = lo.min(p);
        hi = hi.max(p);
    }
    let d = hi - lo;
    let axis = (0..3).max_by(|&a, &b| d.axis(a).total_cmp(&d.axis(b))).unwrap();
    items.sort_unstable_by(|a, b| {
        let ((p, i), (q, j)) = (at(a), at(b));
        p.axis(axis).total_cmp(&q.axis(axis)).then(i.cmp(&j))
    });
    let blocks = items.len().div_ceil(leaf);
    let cut = ((blocks as f64 * skew).round() as usize).clamp(1, blocks - 1) * leaf;
    let (a, b) = items.split_at_mut(cut);
    split(a, leaf, skew, at, out);
    split(b, leaf, skew, at, out);
}

fn enclose(points: impl Iterator<Item = V3> + Clone) -> Sphere {
    let (mut lo, mut hi) = (V3(f64::MAX, f64::MAX, f64::MAX), V3(f64::MIN, f64::MIN, f64::MIN));
    for p in points.clone() {
        lo = lo.min(p);
        hi = hi.max(p);
    }
    let c = ((lo + hi) * 0.5).f32();
    let r = points.map(|p| (p - V3::of(c)).len()).fold(0., f64::max);
    Sphere { c, r: (r * (1. + 1e-6) + 1e-4) as f32 }
}

fn enclose_spheres(s: &[Sphere]) -> Sphere {
    let (mut lo, mut hi) = (V3(f64::MAX, f64::MAX, f64::MAX), V3(f64::MIN, f64::MIN, f64::MIN));
    for a in s {
        let r = V3(a.r as f64, a.r as f64, a.r as f64);
        lo = lo.min(V3::of(a.c) - r);
        hi = hi.max(V3::of(a.c) + r);
    }
    let c = ((lo + hi) * 0.5).f32();
    let r = s
        .iter()
        .map(|a| (V3::of(a.c) - V3::of(c)).len() + a.r as f64)
        .fold(0., f64::max);
    Sphere { c, r: (r * (1. + 1e-6) + 1e-3) as f32 }
}

/// Split one triangle set into clusters. Small loose parts stay whole.
fn clusters(tris: Vec<Tri>, position: &(dyn Fn(u32) -> V3 + Sync)) -> Vec<Vec<Tri>> {
    if tris.len() <= CLUSTER {
        return vec![tris];
    }
    // Key by the centre of the connected part when that part is small.
    let mut local: HashMap<u32, u32> = HashMap::with_capacity(tris.len());
    let compact: Vec<Tri> = tris
        .iter()
        .map(|t| Tri {
            v: t.v.map(|v| {
                let n = local.len() as u32;
                *local.entry(v).or_insert(n)
            }),
            face: t.face,
        })
        .collect();
    let part = crate::simplify::parts(local.len(), &compact);
    let mut sum: HashMap<u32, (V3, f64)> = HashMap::new();
    let centre = |t: &Tri| {
        let [a, b, c] = t.v.map(position);
        (a + b + c) * (1. / 3.)
    };
    for (t, c) in tris.iter().zip(&compact) {
        let e = sum.entry(part[c.v[0] as usize]).or_default();
        e.0 = e.0 + centre(t);
        e.1 += 1.;
    }
    let mut items: Vec<(Tri, V3, u32)> = tris
        .iter()
        .zip(&compact)
        .map(|(t, c)| {
            let id = part[c.v[0] as usize];
            let (s, n) = sum[&id];
            (*t, if n <= 32. { s * (1. / n) } else { centre(t) }, id)
        })
        .collect();
    let mut out = vec![];
    split(&mut items, CLUSTER, 0.5, &|i| (i.1, i.2), &mut |s| {
        out.push(s.iter().map(|i| i.0).collect())
    });
    out
}

/// Weld exactly equal positions. Never merges merely close ones: that would
/// change the original level, which must stay bit-identical.
pub fn weld(positions: &[[f32; 3]]) -> (Vec<u32>, Vec<[f32; 3]>) {
    let mut map: HashMap<[u32; 3], u32> = HashMap::with_capacity(positions.len() / 3);
    let mut unique = vec![];
    let ids = positions
        .iter()
        .map(|p| {
            *map.entry(p.map(|c| (c + 0.).to_bits())).or_insert_with(|| {
                unique.push(*p);
                unique.len() as u32 - 1
            })
        })
        .collect();
    (ids, unique)
}

/// Run `f` over `items` on `threads` workers, results in input order.
pub fn parallel<T: Sync, R: Send>(items: &[T], threads: usize, f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let next = AtomicUsize::new(0);
    let done = Mutex::new((0..items.len()).map(|_| None).collect::<Vec<Option<R>>>());
    std::thread::scope(|s| {
        for _ in 0..threads.clamp(1, items.len().max(1)) {
            s.spawn(|| loop {
                let i = next.fetch_add(1, Ordering::Relaxed);
                let Some(x) = items.get(i) else { break };
                let r = f(x);
                done.lock().unwrap()[i] = Some(r);
            });
        }
    });
    done.into_inner().unwrap().into_iter().map(Option::unwrap).collect()
}

/// Build the hierarchy. `corners` must already be welded.
pub fn build(page: &Page, threads: usize, o: Options) -> Dag {
    let position = |v: u32| V3::of(page.positions[v as usize]);
    let source: Vec<Tri> = page
        .corners
        .chunks_exact(3)
        .zip(page.face)
        .map(|(c, &face)| Tri { v: [c[0], c[1], c[2]], face })
        .collect();
    // Fixed geometry forms clusters of its own that are roots at once.
    let (fixed, free): (Vec<Tri>, Vec<Tri>) =
        source.into_iter().partition(|t| page.faces[t.face as usize].fixed);
    let mut dag = Dag::default();
    let add = |dag: &mut Dag, tris: Vec<Tri>, own: Option<(Sphere, f32)>, level: u32, down: u32| {
        let bounds = enclose(tris.iter().flat_map(|t| t.v).map(position));
        let (own, error) = own.unwrap_or((bounds, 0.));
        dag.clusters.push(Cluster {
            bounds,
            own,
            error,
            parent: Sphere::default(),
            parent_error: ROOT,
            first: dag.tris.len() as u32,
            count: tris.len() as u32,
            level,
            up: u32::MAX,
            down,
        });
        dag.tris.extend_from_slice(&tris);
        Leaf { tris, index: dag.clusters.len() - 1 }
    };
    if !fixed.is_empty() {
        for c in clusters(fixed, &position) {
            add(&mut dag, c, None, 0, u32::MAX);
        }
    }
    let rigid = dag.clusters.len();
    let mut live: Vec<Leaf> = vec![];
    if !free.is_empty() {
        for c in clusters(free, &position) {
            live.push(add(&mut dag, c, None, 0, u32::MAX));
        }
    }
    // Triangles outside `live` still touch shared corners. Count them as a
    // permanent neighbour so that seams with roads and roots stay locked.
    let mut outside: Vec<bool> = vec![false; page.positions.len()];
    for t in &dag.tris[..dag.clusters.iter().take_while(|_| true).map(|c| c.count as usize).sum::<usize>()] {
        if page.faces[t.face as usize].fixed {
            for v in t.v {
                outside[v as usize] = true;
            }
        }
    }
    let mut faces: Vec<Face> = page.faces.to_vec();
    // Same colour and material: same face, so that corners can be shared.
    let mut known: HashMap<([u32; 3], u8, [i8; 3]), u32> = HashMap::new();
    for level in 1..=24u32 {
        if live.len() < 2 {
            break;
        }
        let before = live.iter().map(|l| l.tris.len()).sum::<usize>();
        // Borders move every level: a different cut ratio each time.
        let skew = [0.5, 0.37, 0.58, 0.42, 0.65][level as usize % 5];
        let mut order: Vec<usize> = (0..live.len()).collect();
        let mut groups: Vec<Vec<usize>> = vec![];
        split(
            &mut order,
            GROUP,
            skew,
            &|&i| (V3::of(dag.clusters[live[i].index].bounds.c), i as u32),
            &mut |g| groups.push(g.to_vec()),
        );
        // A corner used by two groups is shared and must not move.
        const NONE: u32 = u32::MAX;
        const MANY: u32 = u32::MAX - 1;
        let mut owner = vec![NONE; page.positions.len()];
        for (g, members) in groups.iter().enumerate() {
            for v in members.iter().flat_map(|&i| &live[i].tris).flat_map(|t| t.v) {
                let o = &mut owner[v as usize];
                *o = match *o {
                    NONE => g as u32,
                    x if x == g as u32 => x,
                    _ => MANY,
                };
            }
        }
        let locked = |v: u32| owner[v as usize] == MANY || outside[v as usize];
        let made = parallel(&groups, threads, |g| {
            let tris: Vec<Tri> = g.iter().flat_map(|&i| live[i].tris.iter().copied()).collect();
            let target = tris.len() / 2;
            // What stands around the group: neighbours, roads, terrain.
            let (mut lo, mut hi) = (V3(1e30, 1e30, 1e30), V3(-1e30, -1e30, -1e30));
            for p in tris.iter().flat_map(|t| t.v).map(position) {
                lo = lo.min(p);
                hi = hi.max(p);
            }
            let m = V3(1., 1., 1.);
            let (lo, hi) = (lo - m, hi + m);
            let mut mine = g.clone();
            mine.sort_unstable();
            let mut others: Vec<[V3; 3]> = vec![];
            let mut close = |s: &Sphere, list: &[Tri]| {
                let c = V3::of(s.c);
                if (c - c.max(lo).min(hi)).len() > s.r as f64 {
                    return;
                }
                for t in list {
                    let t = t.v.map(position);
                    let (a, b) = (t[0].min(t[1]).min(t[2]), t[0].max(t[1]).max(t[2]));
                    if (0..3).all(|k| a.axis(k) <= hi.axis(k) && b.axis(k) >= lo.axis(k)) {
                        others.push(t);
                    }
                }
            };
            for (i, l) in live.iter().enumerate() {
                if mine.binary_search(&i).is_err() {
                    close(&dag.clusters[l.index].bounds, &l.tris);
                }
            }
            for c in &dag.clusters[..rigid] {
                close(&c.bounds, &dag.tris[c.first as usize..(c.first + c.count) as usize]);
            }
            if let Some(ground) = page.around {
                ground(lo, hi, &mut others);
            }
            let mut r = reduce(&tris, &position, &locked, &faces, target, &others, o);
            // The grid keeps coverage where collapses are too expensive or
            // impossible. Take whichever hurts less for the same count.
            if r.tris.len() * 4 > tris.len() * 3 {
                let c = cells(&tris, &position, &locked, &faces, target);
                if c.tris.len() * 20 < r.tris.len() * 19 {
                    r = c;
                }
            }
            // Nothing may vanish without a replacement: the last level of a
            // group always leaves at least one triangle to draw.
            let ok = !r.tris.is_empty() && r.tris.len() * 20 <= tris.len() * 17;
            ok.then(|| {
                let tint = if o.samples > 0 {
                    bake(&tris, &r.tris, &position, &|f| faces[f as usize], &others, r.error, o.samples)
                } else {
                    vec![]
                };
                (r, tint)
            })
        });
        // Faces first, one after the other, so that ids are repeatable.
        let made: Vec<_> = made
            .into_iter()
            .map(|m| {
                m.map(|(mut r, tint)| {
                    for t in tint {
                        let b = faces[t.base as usize];
                        let key = (t.rgb.map(f32::to_bits), b.material, b.normal);
                        r.tris[t.tri as usize].face = *known.entry(key).or_insert_with(|| {
                            faces.push(Face { rgb: t.rgb, ..b });
                            let base = dag.base.get((t.base as usize).wrapping_sub(page.faces.len())).copied();
                            dag.base.push(base.unwrap_or(t.base));
                            faces.len() as u32 - 1
                        });
                    }
                    r
                })
            })
            .collect();
        let made = parallel(&made, threads, |r| {
            r.as_ref().map(|r| {
                let parts = if r.tris.is_empty() { vec![] } else { clusters(r.tris.clone(), &position) };
                (parts, r.error, r.cells)
            })
        });
        let mut stats = Level { groups: groups.len(), ..Default::default() };
        let mut next = vec![];
        let mut errors = vec![];
        for (g, result) in groups.iter().zip(made) {
            let Some((parts, e, grid)) = result else {
                stats.stuck += 1;
                for &i in g {
                    next.push(Leaf { tris: std::mem::take(&mut live[i].tris), index: live[i].index });
                }
                continue;
            };
            stats.cells += usize::from(grid);
            let id = dag.groups;
            dag.groups += 1;
            let old: Vec<Sphere> = g.iter().map(|&i| dag.clusters[live[i].index].own).collect();
            let sphere = enclose_spheres(&old);
            let worst = g.iter().map(|&i| dag.clusters[live[i].index].error).fold(0f32, f32::max);
            // Distances add up along the chain. Strictly larger than the
            // children, so that a threshold can never select both.
            let error = (worst + e as f32).max(worst * 1.0001 + 1e-5);
            errors.push(error);
            for &i in g {
                let c = &mut dag.clusters[live[i].index];
                c.parent = sphere;
                c.parent_error = error;
                c.up = id;
            }
            for p in parts {
                stats.triangles += p.len();
                stats.clusters += 1;
                next.push(add(&mut dag, p, Some((sphere, error)), level, id));
            }
        }
        errors.sort_unstable_by(f32::total_cmp);
        stats.error_median = errors.get(errors.len() / 2).copied().unwrap_or(0.);
        stats.error_max = errors.last().copied().unwrap_or(0.);
        dag.levels.push(stats);
        live = next;
        let after = live.iter().map(|l| l.tris.len()).sum::<usize>();
        if after * 50 > before * 49 {
            break;
        }
    }
    dag.tints = faces.split_off(page.faces.len());
    dag
}

/// One camera for selection. Distances are world metres.
#[derive(Clone, Copy, Debug)]
pub struct Eye {
    pub p: [f32; 3],
    /// [`crate::footprint::Lens::scale`] divided by the tolerance in pixels.
    pub gain: f32,
    pub near: f32,
}
impl Eye {
    /// Projected error in units of the tolerance. 1 is exactly acceptable.
    pub fn seen(&self, s: &Sphere, error: f32) -> f32 {
        // Untouched geometry has no error, however strict the view is.
        if error == 0. {
            return 0.;
        }
        let d = (0..3).map(|i| (s.c[i] - self.p[i]).powi(2)).sum::<f32>().sqrt() - s.r;
        error * self.gain / d.max(self.near)
    }
    pub fn takes(&self, c: &Cluster) -> bool {
        self.seen(&c.own, c.error) <= 1. && !(self.seen(&c.parent, c.parent_error) <= 1.)
    }
}

impl Dag {
    /// Selection by error only. Culling is a separate, independent test.
    pub fn cut<'a>(&'a self, eye: &'a Eye) -> impl Iterator<Item = &'a Cluster> + 'a {
        self.clusters.iter().filter(move |c| eye.takes(c))
    }
    /// Uniform world-space error, for ray tracing and shadow geometry.
    pub fn level(&self, error: f32) -> impl Iterator<Item = &Cluster> + '_ {
        self.clusters.iter().filter(move |c| c.error <= error && c.parent_error > error)
    }
    pub fn triangles(&self, c: &Cluster) -> &[Tri] {
        &self.tris[c.first as usize..(c.first + c.count) as usize]
    }
    /// Structural promises the draw-time test relies on.
    pub fn check(&self) -> Result<(), String> {
        let mut up: HashMap<u32, (Sphere, f32)> = HashMap::new();
        let made: std::collections::HashSet<u32> = self.clusters.iter().map(|c| c.down).collect();
        if let Some(c) = self.clusters.iter().find(|c| c.up != u32::MAX && !made.contains(&c.up)) {
            return Err(format!("group {} replaces its clusters with nothing", c.up));
        }
        for (i, c) in self.clusters.iter().enumerate() {
            if c.count == 0 || c.count as usize > CLUSTER {
                return Err(format!("cluster {i} has {} triangles", c.count));
            }
            if !(c.parent_error > c.error) {
                return Err(format!("cluster {i}: parent error {} ≤ {}", c.parent_error, c.error));
            }
            if c.up != u32::MAX {
                if !c.parent.holds(&c.own) {
                    return Err(format!("cluster {i}: parent sphere does not enclose its own"));
                }
                let e = *up.entry(c.up).or_insert((c.parent, c.parent_error));
                if e != (c.parent, c.parent_error) {
                    return Err(format!("group {} disagrees with itself", c.up));
                }
            }
        }
        for (i, c) in self.clusters.iter().enumerate() {
            if c.down != u32::MAX && up.get(&c.down) != Some(&(c.own, c.error)) {
                return Err(format!("cluster {i} does not match the group that made it"));
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    /// Rolling terrain with boxes on it, welded.
    fn scene(n: usize) -> (Vec<[f32; 3]>, Vec<u32>, Vec<u32>, Vec<Face>) {
        let h = |x: f32, z: f32| (x * 0.13).sin() * 2. + (z * 0.17).cos() * 1.5;
        let (mut p, mut face) = (vec![], vec![]);
        for i in 0..n {
            for j in 0..n {
                let (x, z) = (i as f32, j as f32);
                let q = [(x, z), (x, z + 1.), (x + 1., z + 1.), (x + 1., z)].map(|(x, z)| [x, h(x, z), z]);
                p.extend([q[0], q[1], q[2], q[0], q[2], q[3]]);
                face.extend([0, 0]);
                if (i * 7 + j * 3) % 11 == 0 {
                    let y = h(x, z) + 1.;
                    let q = [[x, y, z], [x + 0.4, y, z], [x + 0.4, y + 0.5, z], [x, y + 0.5, z]];
                    p.extend([q[0], q[1], q[2], q[0], q[2], q[3]]);
                    face.extend([1, 1]);
                }
            }
        }
        let faces = vec![
            Face { rgb: [0.1, 0.3, 0.1], material: 0, normal: [0; 3], gloss: false, fixed: false },
            Face { rgb: [0.6; 3], material: 32, normal: [0; 3], gloss: false, fixed: false },
        ];
        let (ids, unique) = weld(&p);
        (unique, ids, face, faces)
    }
    fn make(n: usize) -> (Dag, Vec<[f32; 3]>) {
        let (p, c, f, faces) = scene(n);
        let page = Page { positions: &p, corners: &c, face: &f, faces: &faces, around: None };
        (build(&page, 4, Options::default()), p)
    }

    #[test]
    fn levels_shrink_and_promises_hold() {
        let (d, _) = make(96);
        d.check().unwrap();
        assert!(d.levels.len() >= 5, "{:#?}", d.levels);
        let full: u32 = d.level(0.).map(|c| c.count).sum();
        let coarse: u32 = d.level(1e6).map(|c| c.count).sum();
        assert_eq!(full as usize, d.clusters.iter().filter(|c| c.level == 0).map(|c| c.count as usize).sum());
        assert!(coarse * 20 < full, "{coarse} of {full}");
    }

    /// Fewest and most selected clusters on any way from `c` to a root.
    fn along(d: &Dag, eye: &Eye, made: &HashMap<u32, Vec<usize>>, c: usize, memo: &mut HashMap<usize, (u32, u32)>) -> (u32, u32) {
        if let Some(&r) = memo.get(&c) {
            return r;
        }
        let k = &d.clusters[c];
        let here = u32::from(eye.takes(k));
        let mut r = (here, here);
        if let Some(next) = made.get(&k.up) {
            let all: Vec<_> = next.iter().map(|&n| along(d, eye, made, n, memo)).collect();
            r = (here + all.iter().map(|x| x.0).min().unwrap(), here + all.iter().map(|x| x.1).max().unwrap());
        }
        memo.insert(c, r);
        r
    }

    #[test]
    fn every_original_triangle_is_represented_exactly_once_at_any_distance() {
        let (d, _) = make(64);
        let mut made: HashMap<u32, Vec<usize>> = HashMap::new();
        for (i, c) in d.clusters.iter().enumerate().filter(|(_, c)| c.down != u32::MAX) {
            made.entry(c.down).or_default().push(i);
        }
        for (p, gain) in [([0., 3., 0.], 40.), ([30., 9., 30.], 250.), ([-90., 40., 200.], 3000.), ([32., 2., 60.], 1.)] {
            let eye = Eye { p, gain, near: 0.5 };
            let mut memo = HashMap::new();
            for i in (0..d.clusters.len()).filter(|&i| d.clusters[i].level == 0) {
                assert_eq!(along(&d, &eye, &made, i, &mut memo), (1, 1), "cluster {i} gain {gain}");
            }
        }
    }

    #[test]
    fn a_mixed_cut_has_no_cracks() {
        // Any interior edge of the terrain sheet must still have two sides
        // after selection, for cameras that mix several levels.
        let (d, p) = make(96);
        let mut most = 0;
        for (at, gain) in [([10., 4., 10.], 60.), ([48., 6., 48.], 200.), ([0., 2., 96.], 500.), ([90., 3., 5.], 1200.)] {
            let eye = Eye { p: at, gain, near: 0.5 };
            let mut levels = HashSet::new();
            let mut edges: HashMap<(u32, u32), u32> = HashMap::new();
            for c in d.cut(&eye) {
                levels.insert(c.level);
                for t in d.triangles(c).iter().filter(|t| t.face == 0) {
                    for (a, b) in [(0, 1), (1, 2), (2, 0)] {
                        let (a, b) = (t.v[a], t.v[b]);
                        *edges.entry((a.min(b), a.max(b))).or_default() += 1;
                    }
                }
            }
            most = most.max(levels.len());
            for ((a, b), n) in edges {
                let rim = |v: u32| {
                    let q = p[v as usize];
                    q[0] == 0. || q[2] == 0. || q[0] == 96. || q[2] == 96.
                };
                assert!(n >= 2 || (rim(a) && rim(b)), "open edge {:?} {:?}", p[a as usize], p[b as usize]);
            }
        }
        assert!(most >= 3, "the cameras above must mix levels, saw {most}");
    }

    #[test]
    fn an_infinitely_strict_view_gets_the_source_and_a_blind_one_still_gets_something() {
        // Loose panes only: the case where everything could be dropped.
        let mut p = vec![];
        let mut c = vec![];
        for i in 0..400u32 {
            let (x, y) = ((i % 20) as f32 * 3., (i / 20) as f32 * 3.);
            let n = p.len() as u32;
            p.extend([[x, y, 0.], [x + 1., y, 0.], [x + 1., y + 1., 0.], [x, y + 1., 0.]]);
            c.extend([n, n + 1, n + 2, n, n + 2, n + 3]);
        }
        let faces = [Face { rgb: [0.5; 3], material: 1, normal: [0; 3], gloss: false, fixed: false }];
        let page = Page { positions: &p, corners: &c, face: &vec![0; 800], faces: &faces, around: None };
        let d = build(&page, 2, Options::default());
        d.check().unwrap();
        let count = |gain: f32| d.cut(&Eye { p: [0., 0., 50.], gain, near: 0.5 }).map(|c| c.count).sum::<u32>();
        assert_eq!(count(f32::INFINITY), 800);
        assert!(count(1e-30) > 0);
    }
    #[test]
    fn builds_are_repeatable() {
        let (a, _) = make(48);
        let (b, _) = make(48);
        assert_eq!(a.clusters, b.clusters);
        assert_eq!(a.tris, b.tris);
    }
}
