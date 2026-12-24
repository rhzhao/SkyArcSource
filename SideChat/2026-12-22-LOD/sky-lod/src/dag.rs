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
use crate::simplify::{cells, reduce, Face, Near, Options, Reduced, Tri, MOVED};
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
    /// Every triangle of `tris` as it looks when its cluster is about to be
    /// replaced: the shape and face of the coarser level. Corner ids at or
    /// above [`MOVED`] index `spots`. Equal to `tris` for roots.
    pub next: Vec<Tri>,
    pub spots: Vec<[f32; 3]>,
    pub groups: Vec<Group>,
}

/// One replacement step, shared by all clusters that take part in it.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Group {
    /// Same values as `parent` and `parent_error` of its clusters.
    pub sphere: Sphere,
    pub error: f32,
    /// The change of shape runs from this fraction of the switching distance
    /// to the switching distance itself.
    pub start: f32,
}
impl Group {
    /// How far the change of shape has come, 0 to 1. At 0 the clusters look
    /// original, at 1 they equal their replacement. Linear in distance, so
    /// the visible error never exceeds the tolerance on the way.
    pub fn morph(&self, eye: &Eye) -> f32 {
        if self.start >= SNAP {
            return 0.;
        }
        let d = (0..3).map(|i| (self.sphere.c[i] - eye.p[i]).powi(2)).sum::<f32>().sqrt() - self.sphere.r;
        let x = d.max(eye.near) / (self.error * eye.gain);
        ((x - self.start) / (1. - self.start)).clamp(0., 1.)
    }
}
/// A step begins no earlier than this fraction of its switching distance.
const EARLY: f32 = 0.8;
/// Start of a change that is not gradual at all: it happens at the switch.
pub const SNAP: f32 = 1.;
/// Steps are stored as half floats. Largest error per metre of the step, and
/// of a step so small that it is stored as zero.
const HALF: f64 = 1. / 2048.;
const TINY: f64 = 1.1e-4;
/// An error is at least this much larger than those below it. Leaves room
/// for a gradual change between two switches.
const GROWTH: f32 = 1.25;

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

static WORKER: std::sync::OnceLock<fn()> = std::sync::OnceLock::new();
/// Called first by every thread [`parallel`] starts, for instance to lower
/// its priority. The first caller decides.
pub fn on_worker(f: fn()) {
    let _ = WORKER.set(f);
}
/// Run `f` over `items` on `threads` workers, results in input order.
pub fn parallel<T: Sync, R: Send>(items: &[T], threads: usize, f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let next = AtomicUsize::new(0);
    let done = Mutex::new((0..items.len()).map(|_| None).collect::<Vec<Option<R>>>());
    std::thread::scope(|s| {
        for _ in 0..threads.clamp(1, items.len().max(1)) {
            s.spawn(|| {
                if let Some(f) = WORKER.get() {
                    f();
                }
                loop {
                    let i = next.fetch_add(1, Ordering::Relaxed);
                    let Some(x) = items.get(i) else { break };
                    let r = f(x);
                    done.lock().unwrap()[i] = Some(r);
                }
            });
        }
    });
    done.into_inner().unwrap().into_iter().map(Option::unwrap).collect()
}

/// Would the ground, or whatever else lies below, come up through a floor
/// on the way, although it does not at either end? Corners travel in straight
/// lines and the ground is not straight. Looks at four points of a face and
/// three moments, so a narrow ridge can go unnoticed.
fn dips(tris: &[Tri], r: &Reduced, position: &impl Fn(u32) -> V3, near: &Near) -> bool {
    const SPOTS: [[f64; 3]; 4] = [[0.334, 0.333, 0.333], [0.7, 0.15, 0.15], [0.15, 0.7, 0.15], [0.15, 0.15, 0.7]];
    let up = V3(0., 1., 0.);
    let reach = r.error * 2. + 0.5;
    let end = |v: u32| if v >= MOVED { r.spots[(v - MOVED) as usize] } else { position(v) };
    tris.iter().zip(&r.next).filter(|(t, next)| t.v != **next).any(|(t, next)| {
        let from = t.v.map(|v| position(v) - near.origin);
        let to = next.map(|v| end(v) - near.origin);
        let normal = |p: [V3; 3]| (p[1] - p[0]).cross(p[2] - p[0]);
        let stage = |k: f64| -> [V3; 3] { std::array::from_fn(|i| from[i] * (1. - k) + to[i] * k) };
        // Floors, and only where a quarter of the face could be noticed.
        let n = normal(stage(0.5));
        if n.1.abs() < 0.5 * n.len() || (n.len() * 0.125).sqrt() < 0.7 * r.error {
            return false;
        }
        SPOTS.iter().any(|w| {
            let under = |k: f64| {
                let [x, y, z] = stage(k);
                near.rest.hit(x * w[0] + y * w[1] + z * w[2] + up * 1e-3, up, reach).is_some()
            };
            [0.25, 0.5, 0.75].into_iter().any(under) && !under(0.) && !under(1.)
        })
    })
}

/// Note for each replaced triangle what it turns into. The bounds grow to
/// hold it all the way: a corner may end up in another cluster of the group.
fn inherit(dag: &mut Dag, members: impl Iterator<Item = usize>, r: &Reduced, position: &impl Fn(u32) -> V3) {
    assert!(dag.spots.len() + r.spots.len() < MOVED as usize);
    let moved = MOVED + dag.spots.len() as u32;
    dag.spots.extend(r.spots.iter().map(|p| p.f32()));
    let mut k = 0;
    for m in members {
        let c = dag.clusters[m];
        for t in &mut dag.next[c.first as usize..(c.first + c.count) as usize] {
            t.v = r.next[k].map(|v| if v >= MOVED { v - MOVED + moved } else { v });
            if let Some(h) = r.tris.get(r.heir[k] as usize) {
                t.face = h.face;
            }
            k += 1;
        }
        let range = c.first as usize..(c.first + c.count) as usize;
        let spots = &dag.spots;
        let at = |v: u32| if v >= MOVED { V3::of(spots[(v - MOVED) as usize]) } else { position(v) };
        let all = dag.tris[range.clone()].iter().chain(&dag.next[range]).flat_map(|t| t.v).map(at);
        dag.clusters[m].bounds = enclose(all);
    }
    debug_assert_eq!(k, r.next.len());
}

/// Build the hierarchy. `corners` must already be welded.
pub fn build(page: &Page, threads: usize, o: Options) -> Dag {
    assert!(page.positions.len() < MOVED as usize, "corner ids carry a flag");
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
        dag.next.extend_from_slice(&tris);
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
    let mut known: HashMap<([u32; 3], u16, [i8; 3]), u32> = HashMap::new();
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
            let (mut r, near) = reduce(&tris, &position, &locked, &faces, target, &others, o);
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
                    let at = |v| position(v) - near.origin;
                    let changed = |i: u32| !r.lives[i as usize] || r.next[i as usize] != tris[i as usize].v;
                    let mut fresh = vec![false; r.tris.len()];
                    for i in (0..tris.len()).filter(|&i| r.lives[i]) {
                        fresh[r.heir[i] as usize] = r.next[i] != tris[i].v;
                    }
                    bake(&tris, &changed, &r.tris, &|i| fresh[i as usize], &at, &|f| faces[f as usize], &near.group, &near.rest, r.error, o.samples)
                } else {
                    vec![]
                };
                let dips = dips(&tris, &r, &position, &near);
                (r, tint, dips)
            })
        });
        // Faces first, one after the other, so that ids are repeatable.
        let made: Vec<_> = made
            .into_iter()
            .map(|m| {
                m.map(|(mut r, tint, dips)| {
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
                    (r, dips)
                })
            })
            .collect();
        let pieces = parallel(&made, threads, |r| r.as_ref().map(|r| clusters(r.0.tris.clone(), &position)));
        let mut stats = Level { groups: groups.len(), ..Default::default() };
        let mut next = vec![];
        let mut errors = vec![];
        for (g, (parts, r)) in groups.iter().zip(pieces.into_iter().zip(&made)) {
            let (Some(parts), Some((r, dips))) = (parts, r) else {
                stats.stuck += 1;
                for &i in g {
                    next.push(Leaf { tris: std::mem::take(&mut live[i].tris), index: live[i].index });
                }
                continue;
            };
            stats.cells += usize::from(r.cells);
            let id = dag.groups.len() as u32;
            let old: Vec<Sphere> = g.iter().map(|&i| dag.clusters[live[i].index].own).collect();
            let sphere = enclose_spheres(&old);
            // A corner may glide far within its plane, which costs nothing in
            // shape, but it must also arrive where the replacement has it.
            let end = |v: u32| if v >= MOVED { r.spots[(v - MOVED) as usize] } else { position(v) };
            let source = g.iter().flat_map(|&i| &live[i].tris);
            let step = source.zip(&r.next).flat_map(|(t, n)| [0, 1, 2].map(|k| (end(n[k]) - position(t.v[k])).len())).fold(0., f64::max);
            let worst = g.iter().map(|&i| dag.clusters[live[i].index].error).fold(0f32, f32::max);
            // Distances add up along the chain. Strictly larger than the
            // children, so that a threshold can never select both.
            let error = (worst + (r.error + step * HALF + TINY) as f32).max(worst * GROWTH + 1e-5);
            errors.push(error);
            dag.groups.push(Group { sphere, error, start: if *dips { SNAP } else { (worst / error).max(EARLY) } });
            inherit(&mut dag, g.iter().map(|&i| live[i].index), r, &position);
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
    /// Something changed in the original triangles of the clusters for which
    /// `touched` holds. Every coarser cluster made from them is wrong from
    /// now on. Their error becomes infinite, so the same test that picks
    /// levels falls back to the finest cluster that is still right, at once
    /// and without cracks. Rebuild the page later to get its levels back.
    /// Returns the clusters and groups whose records changed. `touched` gets
    /// cluster numbers. What else the edited geometry had an influence on,
    /// for instance colours or the price of steps in neighbouring groups, is
    /// up to the caller: rebuild every page the edit reaches.
    pub fn invalidate(&mut self, touched: impl Fn(usize, &Cluster) -> bool) -> (Vec<u32>, Vec<u32>) {
        let mut bad = vec![false; self.groups.len()];
        let mut changed = vec![];
        // Clusters are stored level by level: children before parents.
        for (i, c) in self.clusters.iter_mut().enumerate() {
            let own = c.down != u32::MAX && bad[c.down as usize];
            let hit = own || (c.level == 0 && touched(i, c));
            if own && c.error != f32::INFINITY {
                c.error = f32::INFINITY;
                changed.push(i as u32);
            }
            if hit && c.up != u32::MAX {
                bad[c.up as usize] = true;
            }
        }
        for (i, c) in self.clusters.iter_mut().enumerate() {
            if c.up != u32::MAX && bad[c.up as usize] && c.parent_error != f32::INFINITY {
                c.parent_error = f32::INFINITY;
                changed.push(i as u32);
            }
        }
        changed.sort_unstable();
        changed.dedup();
        let groups: Vec<u32> = (0..bad.len() as u32).filter(|&g| bad[g as usize] && self.groups[g as usize].error != f32::INFINITY).collect();
        for &g in &groups {
            self.groups[g as usize].error = f32::INFINITY;
        }
        (changed, groups)
    }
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
            let void = c.error == f32::INFINITY && c.parent_error == f32::INFINITY;
            if !(c.parent_error > c.error) && !void {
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
        for (i, g) in self.groups.iter().enumerate() {
            if up.get(&(i as u32)) != Some(&(g.sphere, g.error)) || !(g.start >= EARLY && g.start <= SNAP) {
                return Err(format!("group {i} differs from its clusters"));
            }
        }
        for (i, c) in self.clusters.iter().enumerate().filter(|(_, c)| c.up != u32::MAX) {
            // A cluster must look original at the moment it appears.
            if c.error != f32::INFINITY && c.error > self.groups[c.up as usize].start * c.parent_error * (1. + 1e-6) {
                return Err(format!("cluster {i} starts to change before it appears"));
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
    use crate::simplify::Glow;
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
            Face { rgb: [0.1, 0.3, 0.1], material: 0, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false },
            Face { rgb: [0.6; 3], material: 32, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false },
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
        let (d, _) = panes();
        d.check().unwrap();
        let count = |gain: f32| d.cut(&Eye { p: [0., 0., 50.], gain, near: 0.5 }).map(|c| c.count).sum::<u32>();
        assert_eq!(count(f32::INFINITY), 800);
        assert!(count(1e-30) > 0);
    }
    /// Loose panes only: the case where everything could be dropped.
    fn panes() -> (Dag, Vec<[f32; 3]>) {
        let mut p = vec![];
        let mut c = vec![];
        for i in 0..400u32 {
            let (x, y) = ((i % 20) as f32 * 3., (i / 20) as f32 * 3.);
            let n = p.len() as u32;
            p.extend([[x, y, 0.], [x + 1., y, 0.], [x + 1., y + 1., 0.], [x, y + 1., 0.]]);
            c.extend([n, n + 1, n + 2, n, n + 2, n + 3]);
        }
        let faces = [Face { rgb: [0.5; 3], material: 1, normal: [0; 3], gloss: false, glow: Glow::None, fixed: false }];
        let page = Page { positions: &p, corners: &c, face: &vec![0; 800], faces: &faces, around: None };
        (build(&page, 2, Options::default()), p)
    }
    #[test]
    fn an_edit_reaches_every_level_at_once_and_nothing_else() {
        let (mut d, _) = make(96);
        let before = d.clone();
        // One original cluster in the middle loses its triangles.
        let hit = d.clusters.iter().position(|c| c.level == 0 && c.bounds.c[0] > 40. && c.bounds.c[2] > 40.).unwrap();
        let (changed, groups) = d.invalidate(|i, _| i == hit);
        assert!(groups.len() >= 4 && changed.len() < d.clusters.len() / 2, "{} {}", groups.len(), changed.len());
        let mut made: HashMap<u32, Vec<usize>> = HashMap::new();
        for (i, c) in d.clusters.iter().enumerate().filter(|(_, c)| c.down != u32::MAX) {
            made.entry(c.down).or_default().push(i);
        }
        let mut coarse = 0;
        for (p, gain) in [([0., 3., 0.], 40.), ([48., 9., 48.], 250.), ([-90., 40., 200.], 300.), ([48., 900., 48.], 1.)] {
            let eye = Eye { p, gain, near: 0.5 };
            // The edited cluster itself is always what is drawn there.
            assert!(eye.takes(&d.clusters[hit]));
            let mut memo = HashMap::new();
            for i in (0..d.clusters.len()).filter(|&i| d.clusters[i].level == 0) {
                assert_eq!(along(&d, &eye, &made, i, &mut memo), (1, 1), "cluster {i} gain {gain}");
            }
            coarse += d.cut(&eye).filter(|c| c.level > 1).count();
            for g in &d.groups {
                assert!(g.morph(&eye).is_finite());
            }
        }
        assert!(coarse > 0, "the rest of the page keeps its levels");
        d.check().unwrap();
        assert_eq!(d.clone().invalidate(|i, _| i == hit), (vec![], vec![]), "nothing left to change");
        assert_eq!(d.clone().invalidate(|_, _| false), (vec![], vec![]));
        // Untouched records stay as they were.
        for i in (0..d.clusters.len() as u32).filter(|i| changed.binary_search(i).is_err()) {
            assert_eq!(d.clusters[i as usize], before.clusters[i as usize]);
        }
    }
    #[test]
    fn a_finished_change_of_shape_equals_the_replacement() {
        // Triangle by triangle: what is left of the old clusters at 1 is
        // exactly the new clusters at 0, and nothing with an area besides.
        for (d, p) in [make(96), panes()] {
            d.check().unwrap();
            let at = |v: u32| if v >= MOVED { d.spots[(v - MOVED) as usize] } else { p[v as usize] };
            let mut seen = 0;
            for g in 0..d.groups.len() as u32 {
                let key = |t: &Tri| (t.v, t.face);
                let mut new: Vec<_> = d.clusters.iter().filter(|c| c.down == g).flat_map(|c| d.triangles(c)).map(key).collect();
                let old = d.clusters.iter().filter(|c| c.up == g);
                let mut left = vec![];
                for t in old.flat_map(|c| &d.next[c.first as usize..(c.first + c.count) as usize]) {
                    let [a, b, c] = t.v.map(|v| V3::of(at(v)));
                    if (b - a).cross(c - a).len() > 1e-3 * (b - a).len().max((c - a).len()) {
                        left.push(key(t));
                    }
                }
                // Two sides of a flattened sheet coincide: one of them stays.
                let flat = |k: &([u32; 3], u32)| { let mut v = k.0; v.sort_unstable(); v };
                // It lends its look to all of them.
                let kept: HashSet<_> = new.iter().map(|k| (flat(k), k.1)).collect();
                assert!(left.iter().all(|k| kept.contains(&(flat(k), k.1))), "group {g} leaves something behind");
                let have: HashSet<_> = left.iter().copied().collect();
                new.retain(|k| {
                    let [a, b, c] = k.0.map(|v| V3::of(at(v)));
                    (b - a).cross(c - a).len() > 1e-3 * (b - a).len().max((c - a).len())
                });
                assert!(new.iter().all(|k| have.contains(k)), "group {g} is not reached");
                seen += new.len();
            }
            assert!(seen > 100);
        }
    }
    #[test]
    fn a_path_that_dips_under_the_ground_is_not_animated() {
        // A piece of paving travels across a mound.
        let p = [-5., 2.].map(|x| [V3(x, 0.05, 0.), V3(x, 0.05, 3.), V3(x + 3., 0.05, 0.)]).concat();
        let mound = |h: f64| vec![[V3(-1., h, -9.), V3(1., h, -9.), V3(1., h, 9.)], [V3(-1., h, -9.), V3(1., h, 9.), V3(-1., h, 9.)]];
        let tris = [Tri { v: [0, 1, 2], face: 0 }];
        let r = |h: f64| {
            let near = Near { origin: V3::default(), group: Default::default(), rest: crate::appearance::Tree::new(mound(h).into_iter()) };
            let r = Reduced { tris: vec![], next: vec![[3, 4, 5]], heir: vec![0], lives: vec![true], spots: vec![], error: 0.3, cells: false };
            dips(&tris, &r, &|v| p[v as usize], &near)
        };
        assert!(r(0.4) && !r(-0.4));
    }
    #[test]
    fn bounds_hold_every_stage_of_a_change() {
        for (d, p) in [make(96), panes()] {
            let at = |v: u32| V3::of(if v >= MOVED { d.spots[(v - MOVED) as usize] } else { p[v as usize] });
            for (i, c) in d.clusters.iter().enumerate() {
                let r = c.first as usize..(c.first + c.count) as usize;
                for q in d.tris[r.clone()].iter().chain(&d.next[r]).flat_map(|t| t.v).map(at) {
                    let far = (q - V3::of(c.bounds.c)).len();
                    assert!(far <= c.bounds.r as f64 * (1. + 1e-5) + 1e-4, "cluster {i}: {far} > {}", c.bounds.r);
                }
            }
        }
    }
    #[test]
    fn shared_corners_move_together() {
        // In any mixed cut, one welded corner has one position. Otherwise a
        // crack would open while shapes change.
        let (d, p) = make(96);
        let at = |v: u32| if v >= MOVED { V3::of(d.spots[(v - MOVED) as usize]) } else { V3::of(p[v as usize]) };
        let mut moving = 0;
        for k in 0..24 {
            let e = [(k * 37 % 97) as f32, 2. + (k % 5) as f32, (k * 53 % 97) as f32];
            let eye = Eye { p: e, gain: 40. * 1.18f32.powi(k), near: 0.5 };
            let mut now: HashMap<u32, [u64; 3]> = HashMap::new();
            for c in d.cut(&eye) {
                let t = if c.up == u32::MAX { 0. } else { d.groups[c.up as usize].morph(&eye) } as f64;
                moving += u32::from(t > 0. && t < 1.);
                for n in c.first as usize..(c.first + c.count) as usize {
                    for (a, b) in d.tris[n].v.into_iter().zip(d.next[n].v) {
                        let q = at(a) + (at(b) - at(a)) * t;
                        let q = [q.0, q.1, q.2].map(f64::to_bits);
                        assert_eq!(*now.entry(a).or_insert(q), q, "corner {a} is torn");
                    }
                }
            }
        }
        assert!(moving > 50, "{moving}");
    }
    #[test]
    fn shapes_change_without_steps() {
        // Walk away from each group, through the start of its change and
        // through its switch.
        let (d, _) = make(64);
        // The value of every group just before and after its own switch.
        for (i, g) in d.groups.iter().enumerate() {
            let gain = 300.;
            let away = |f: f32| Eye { p: [g.sphere.c[0], g.sphere.c[1] + g.sphere.r + g.error * gain * f, g.sphere.c[2]], gain, near: 1e-6 };
            let snaps = Group { start: SNAP, ..*g };
            assert!([0.5, 0.99992, 0.99997, 1.].iter().all(|&f| snaps.morph(&away(f)) == 0.));
            assert!(g.start < SNAP);
            assert!(g.morph(&away(0.9999)) > 0.999, "group {i}");
            assert_eq!(g.morph(&away(g.start * 0.999)), 0.);
            for c in d.clusters.iter().filter(|c| c.down == i as u32 && c.up != u32::MAX) {
                // The replacement appears unchanged at that very moment.
                let e = away(1.0001);
                assert!(e.takes(c), "group {i}");
                assert!(d.groups[c.up as usize].morph(&e) < 2e-3, "group {i}");
            }
        }
    }
    #[test]
    fn builds_are_repeatable() {
        let (a, _) = make(48);
        let (b, _) = make(48);
        assert_eq!(a.clusters, b.clusters);
        assert_eq!(a.tris, b.tris);
    }
}
