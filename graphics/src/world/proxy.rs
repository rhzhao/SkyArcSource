//! 0.10.20 · 05 — distant building/terrain proxies.
//!
//! Self-contained (std only) so it builds inside `graphics` and on its own
//! with `rustc --test`. Four layers:
//!
//! 1. [`build`]: proxy geometry from engine positions + triangle indices.
//!    `Mode::Exact` only removes vertices whose whole 1-ring is planar and of
//!    one material, so the surface is unchanged (bound = planarity residual).
//!    `Mode::Bounded` runs QEM half-edge collapses and certifies the two-sided
//!    Hausdorff distance by Lipschitz sampling (sample max + cover radius).
//!    Boundary, non-manifold, multi-material and caller-locked (seam)
//!    vertices are never moved or removed, so neighbouring tiles stay sealed.
//!    Proxy vertices are original vertices (`corners` maps back to source
//!    indices) so the caller can copy normals/paint.
//! 2. [`Selector`]: per (object, view, effect) choice, ported from
//!    bench/render019/detail.rs. Native and Map always draw Full. Ray, Shadow
//!    and Reflection never use screen occlusion (no Hidden tier) and require
//!    receivers both inside and outside the frustum.
//! 3. [`Registry::apply`]: dynamic invalidation. Old and new bounds, the
//!    swept region, sun-extruded shadow volumes, reflectors and indirect
//!    radius. Returns every affected (object, effect, reason) and what was
//!    reused and why.
//! 4. [`Registry::publish`]: one snapshot for raster, shadow and RT. Build
//!    jobs carry the object revision; stale jobs are refused. Shadow, Ray and
//!    Reflection of one object switch together.
use std::collections::{BinaryHeap, HashMap, HashSet};
use std::sync::Arc;

pub const ALGORITHM: u32 = 2020_05;
/// Accumulated deviation allowed for `Mode::Exact`, metres.
pub const EXACT_TOL: f64 = 1e-4;

// ───────────────────────────── geometry ─────────────────────────────

#[derive(Clone, Copy, Debug)]
pub struct Source<'a> {
    pub positions: &'a [[f32; 3]],
    /// Triangle list. Use `&mesh.indices[tile.far.start as usize..tile.far.end as usize]`
    /// for a sub-range: indices still address the full `positions`.
    pub indices: &'a [u32],
    /// One id per triangle (e.g. `Vertex::part` of the first corner). None = one material.
    pub materials: Option<&'a [u32]>,
    /// Source vertex indices that must survive exactly (tile seams, joints).
    pub locked: &'a [u32],
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Mode {
    /// Strictly equivalent surface. `max_error_m` is ignored.
    Exact,
    /// QEM with a certified two-sided Hausdorff bound ≤ `max_error_m`.
    Bounded { max_error_m: f32, target_ratio: f32 },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Exact,
    Bounded,
}

#[derive(Clone, Debug)]
pub struct Proxy {
    pub positions: Vec<[f32; 3]>,
    pub indices: Vec<u32>,
    /// Source vertex index for each proxy vertex (copy normals/paint from it).
    pub source_vertex: Vec<u32>,
    /// Source vertex index for every triangle corner (3 per triangle). Prefer
    /// this over `source_vertex` for hard-edged meshes.
    pub corners: Vec<u32>,
    pub materials: Vec<u32>,
    pub kind: Kind,
    /// Certified two-sided distance in metres. Normal/UV changes are *not*
    /// included; the asset audit must add them before use in Visual/Texture.
    pub error_m: f32,
    /// Largest distance actually observed at samples (diagnostic).
    pub sampled_m: f32,
    pub source_hash: u64,
    /// Hash of the locked + boundary vertex positions; equal before/after.
    pub seam_hash: u64,
    pub source_triangles: u32,
}

#[derive(Clone, Debug, PartialEq)]
pub enum BuildError {
    NotTriangles,
    IndexOutOfRange(u32),
    NonFinite(u32),
    MaterialCount,
    Empty,
    /// Bounded path could not meet the requested error; keep Full.
    OverBudget {
        certified_m: f32,
    },
}

pub fn grid_indices(nx: usize, nz: usize) -> Vec<u32> {
    let mut out = Vec::with_capacity((nx - 1) * (nz - 1) * 6);
    for z in 0..nz - 1 {
        for x in 0..nx - 1 {
            let a = (z * nx + x) as u32;
            let b = a + 1;
            let c = a + nx as u32;
            let d = c + 1;
            out.extend_from_slice(&[a, c, b, b, c, d]);
        }
    }
    out
}

fn fnv(h: &mut u64, bytes: &[u8]) {
    for b in bytes {
        *h ^= *b as u64;
        *h = h.wrapping_mul(0x100000001b3);
    }
}

pub fn source_hash(s: &Source) -> u64 {
    let mut h = 0xcbf29ce484222325u64;
    fnv(&mut h, &ALGORITHM.to_le_bytes());
    for p in s.positions {
        for c in p {
            fnv(&mut h, &c.to_bits().to_le_bytes());
        }
    }
    for i in s.indices {
        fnv(&mut h, &i.to_le_bytes());
    }
    if let Some(m) = s.materials {
        for i in m {
            fnv(&mut h, &i.to_le_bytes());
        }
    }
    for i in s.locked {
        fnv(&mut h, &i.to_le_bytes());
    }
    h
}

type V3 = [f64; 3];
fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn add(a: V3, b: V3) -> V3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn mul(a: V3, s: f64) -> V3 {
    [a[0] * s, a[1] * s, a[2] * s]
}
fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V3, b: V3) -> V3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn len(a: V3) -> f64 {
    dot(a, a).sqrt()
}
fn v3(p: [f32; 3]) -> V3 {
    [p[0] as f64, p[1] as f64, p[2] as f64]
}

struct Work {
    p: Vec<V3>,
    canon_src: Vec<u32>, // welded vertex -> first source index
    tris: Vec<[u32; 3]>,
    corner_src: Vec<[u32; 3]>,
    mat: Vec<u32>,
    alive: Vec<bool>,
    star: Vec<Vec<u32>>,
    frozen: Vec<bool>,
    dead: Vec<bool>,
    acc: Vec<f64>, // exact path: accumulated planarity bound
}

impl Work {
    fn normal(&self, t: [u32; 3]) -> V3 {
        let (a, b, c) = (
            self.p[t[0] as usize],
            self.p[t[1] as usize],
            self.p[t[2] as usize],
        );
        cross(sub(b, a), sub(c, a))
    }
    fn ring(&self, v: u32) -> Vec<u32> {
        let mut r: Vec<u32> = self.star[v as usize]
            .iter()
            .flat_map(|&t| self.tris[t as usize])
            .filter(|&x| x != v)
            .collect();
        r.sort_unstable();
        r.dedup();
        r
    }
    /// Topology + orientation checks for collapsing v onto u. Returns the
    /// minimum cosine between old and new normals of moved triangles.
    fn collapse_ok(&self, v: u32, u: u32, min_cos: f64) -> bool {
        if self.frozen[v as usize] || self.dead[u as usize] || u == v {
            return false;
        }
        let rv = self.ring(v);
        if rv.binary_search(&u).is_err() {
            return false;
        }
        let ru = self.ring(u);
        // Link condition: common neighbours == apexes of triangles on edge uv.
        let shared: Vec<u32> = rv
            .iter()
            .copied()
            .filter(|x| ru.binary_search(x).is_ok())
            .collect();
        let mut apex = vec![];
        for &t in &self.star[v as usize] {
            let tri = self.tris[t as usize];
            if tri.contains(&u) {
                apex.extend(tri.iter().copied().filter(|&x| x != u && x != v));
            }
        }
        apex.sort_unstable();
        if apex.len() != 2 || apex != shared {
            return false;
        }
        for &t in &self.star[v as usize] {
            let tri = self.tris[t as usize];
            if tri.contains(&u) {
                continue;
            }
            let old = self.normal(tri);
            let mut moved = tri;
            for x in &mut moved {
                if *x == v {
                    *x = u
                }
            }
            let new = self.normal(moved);
            let (lo, ln) = (len(old), len(new));
            if !(ln > 1e-12 && lo > 0.) || dot(old, new) / (lo * ln) < min_cos {
                return false;
            }
        }
        true
    }
    fn collapse(&mut self, v: u32, u: u32) {
        let star = std::mem::take(&mut self.star[v as usize]);
        for t in star {
            let tri = self.tris[t as usize];
            if tri.contains(&u) {
                self.alive[t as usize] = false;
                for &x in &tri {
                    if x != v {
                        self.star[x as usize].retain(|&s| s != t);
                    }
                }
            } else {
                let k = tri.iter().position(|&x| x == v).unwrap();
                self.tris[t as usize][k] = u;
                self.corner_src[t as usize][k] = self.canon_src[u as usize];
                self.star[u as usize].push(t);
            }
        }
        self.dead[v as usize] = true;
    }
}

fn prepare(s: &Source) -> Result<Work, BuildError> {
    if s.indices.len() % 3 != 0 {
        return Err(BuildError::NotTriangles);
    }
    let n_tris = s.indices.len() / 3;
    if n_tris == 0 {
        return Err(BuildError::Empty);
    }
    if let Some(m) = s.materials {
        if m.len() != n_tris {
            return Err(BuildError::MaterialCount);
        }
    }
    for &i in s.indices.iter().chain(s.locked) {
        let Some(p) = s.positions.get(i as usize) else {
            return Err(BuildError::IndexOutOfRange(i));
        };
        if !p.iter().all(|c| c.is_finite()) {
            return Err(BuildError::NonFinite(i));
        }
    }
    // Weld bitwise-identical positions: geometry is unchanged.
    let mut weld: HashMap<[u32; 3], u32> = HashMap::new();
    let mut map = vec![u32::MAX; s.positions.len()];
    let mut w = Work {
        p: vec![],
        canon_src: vec![],
        tris: vec![],
        corner_src: vec![],
        mat: vec![],
        alive: vec![],
        star: vec![],
        frozen: vec![],
        dead: vec![],
        acc: vec![],
    };
    let mut seen_tri = HashSet::new();
    for (t, c) in s.indices.chunks_exact(3).enumerate() {
        let mut tri = [0u32; 3];
        for k in 0..3 {
            let i = c[k] as usize;
            if map[i] == u32::MAX {
                let key = s.positions[i].map(|x| (x + 0.0).to_bits());
                map[i] = *weld.entry(key).or_insert_with(|| {
                    w.p.push(v3(s.positions[i]));
                    w.canon_src.push(i as u32);
                    (w.p.len() - 1) as u32
                });
            }
            tri[k] = map[i];
        }
        let m = s.materials.map_or(0, |m| m[t]);
        if tri[0] == tri[1] || tri[1] == tri[2] || tri[0] == tri[2] {
            continue;
        }
        // Same cyclic order + material = exact duplicate.
        let r = (0..3).min_by_key(|&k| tri[k]).unwrap();
        let key = (tri[r], tri[(r + 1) % 3], tri[(r + 2) % 3], m);
        if !seen_tri.insert(key) {
            continue;
        }
        w.tris.push(tri);
        w.corner_src.push([c[0], c[1], c[2]]);
        w.mat.push(m);
    }
    let nv = w.p.len();
    w.alive = vec![true; w.tris.len()];
    w.star = vec![vec![]; nv];
    w.frozen = vec![false; nv];
    w.dead = vec![false; nv];
    w.acc = vec![0.; nv];
    let mut edges: HashMap<(u32, u32), u32> = HashMap::new();
    let mut vmat: Vec<Option<u32>> = vec![None; nv];
    for (t, tri) in w.tris.iter().enumerate() {
        if len(w.normal(*tri)) == 0. {
            // Zero-area triangles carry no surface, but keep their vertices.
            for &x in tri {
                w.frozen[x as usize] = true;
            }
        }
        for k in 0..3 {
            let (a, b) = (tri[k], tri[(k + 1) % 3]);
            *edges.entry((a.min(b), a.max(b))).or_default() += 1;
            w.star[tri[k] as usize].push(t as u32);
            let vm = &mut vmat[tri[k] as usize];
            match *vm {
                None => *vm = Some(w.mat[t]),
                Some(x) if x != w.mat[t] => w.frozen[tri[k] as usize] = true,
                _ => {}
            }
        }
    }
    for ((a, b), n) in edges {
        if n != 2 {
            w.frozen[a as usize] = true;
            w.frozen[b as usize] = true;
        }
    }
    for &i in s.locked {
        if let Some(&m) = map.get(i as usize).filter(|m| **m != u32::MAX) {
            w.frozen[m as usize] = true;
        }
    }
    Ok(w)
}

fn seam_hash(w: &Work) -> u64 {
    let mut h = 0xcbf29ce484222325u64;
    for (i, p) in w.p.iter().enumerate() {
        if w.frozen[i] {
            for c in p {
                fnv(&mut h, &c.to_bits().to_le_bytes());
            }
        }
    }
    h
}

/// Lossless collapses. v → u keeps the surface identical when u lies on the
/// plane of every triangle around v, no triangle flips and the link
/// condition holds: each coplanar sector around v is bounded by straight
/// edges through v, and moving v along them to u re-tiles the same polygon.
/// Covers flat interiors and straight creases between planes (the relief is
/// piecewise planar). Deviation accumulates in `acc` and is capped at `eps`.
fn exact_pass(w: &mut Work, eps: f64) {
    loop {
        let mut changed = false;
        for v in 0..w.p.len() as u32 {
            if w.dead[v as usize] || w.frozen[v as usize] || w.star[v as usize].is_empty() {
                continue;
            }
            let star = &w.star[v as usize];
            let m0 = w.mat[star[0] as usize];
            if star.iter().any(|&t| w.mat[t as usize] != m0) {
                continue;
            }
            let planes: Option<Vec<(V3, V3)>> = star
                .iter()
                .map(|&t| {
                    let tri = w.tris[t as usize];
                    let n = w.normal(tri);
                    let l = len(n);
                    (l > 0.).then(|| (mul(n, 1. / l), w.p[tri[0] as usize]))
                })
                .collect();
            let Some(planes) = planes else { continue };
            let ring = w.ring(v);
            let base = ring
                .iter()
                .map(|&x| w.acc[x as usize])
                .fold(w.acc[v as usize], f64::max);
            let pick = ring.iter().copied().find_map(|u| {
                let pu = w.p[u as usize];
                let r = planes
                    .iter()
                    .map(|(n, o)| dot(sub(pu, *o), *n).abs())
                    .fold(0., f64::max);
                (base + r <= eps && w.collapse_ok(v, u, 1. - 1e-9)).then_some((u, r))
            });
            if let Some((u, r)) = pick {
                w.collapse(v, u);
                for x in ring {
                    w.acc[x as usize] = w.acc[x as usize].max(base + r);
                }
                changed = true;
            }
        }
        if !changed {
            break;
        }
    }
}

#[derive(Clone, Copy, Default)]
struct Quadric([f64; 10]);
impl Quadric {
    fn plane(n: V3, d: f64, wgt: f64) -> Self {
        let [a, b, c] = n;
        Quadric(
            [
                a * a,
                a * b,
                a * c,
                a * d,
                b * b,
                b * c,
                b * d,
                c * c,
                c * d,
                d * d,
            ]
            .map(|x| x * wgt),
        )
    }
    fn add(&mut self, o: &Quadric) {
        for i in 0..10 {
            self.0[i] += o.0[i];
        }
    }
    fn eval(&self, p: V3) -> f64 {
        let q = &self.0;
        let [x, y, z] = p;
        q[0] * x * x
            + 2. * q[1] * x * y
            + 2. * q[2] * x * z
            + 2. * q[3] * x
            + q[4] * y * y
            + 2. * q[5] * y * z
            + 2. * q[6] * y
            + q[7] * z * z
            + 2. * q[8] * z
            + q[9]
    }
}

#[derive(PartialEq)]
struct Cand(f64, u32, u32, u32);
impl Eq for Cand {}
impl PartialOrd for Cand {
    fn partial_cmp(&self, o: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Cand {
    fn cmp(&self, o: &Self) -> std::cmp::Ordering {
        o.0.total_cmp(&self.0)
            .then(o.1.cmp(&self.1))
            .then(o.2.cmp(&self.2))
    }
}

fn bounded_pass(w: &mut Work, qem_limit: f64, target: usize) {
    let nv = w.p.len();
    let mut q = vec![Quadric::default(); nv];
    for (t, tri) in w.tris.iter().enumerate() {
        if !w.alive[t] {
            continue;
        }
        let n = w.normal(*tri);
        let l = len(n);
        if l == 0. {
            continue;
        }
        let n = mul(n, 1. / l);
        let d = -dot(n, w.p[tri[0] as usize]);
        let pq = Quadric::plane(n, d, 1.);
        for &x in tri {
            q[x as usize].add(&pq);
        }
    }
    let mut version = vec![0u32; nv];
    let mut heap = BinaryHeap::new();
    let push = |w: &Work, q: &[Quadric], heap: &mut BinaryHeap<Cand>, v: u32, ver: u32| {
        if w.frozen[v as usize] || w.dead[v as usize] {
            return;
        }
        for u in w.ring(v) {
            let c = q[v as usize].eval(w.p[u as usize]).max(0.);
            heap.push(Cand(c, v, u, ver));
        }
    };
    for v in 0..nv as u32 {
        push(w, &q, &mut heap, v, 0);
    }
    let mut live = w.alive.iter().filter(|a| **a).count();
    while live > target {
        let Some(Cand(c, v, u, ver)) = heap.pop() else {
            break;
        };
        if c > qem_limit {
            break;
        }
        if ver != version[v as usize] || w.dead[v as usize] || w.dead[u as usize] {
            continue;
        }
        if !w.collapse_ok(v, u, 0.35) {
            continue;
        }
        let ring = w.ring(v);
        let before = w.star[v as usize]
            .iter()
            .filter(|&&t| w.tris[t as usize].contains(&u))
            .count();
        w.collapse(v, u);
        live -= before;
        let qv = q[v as usize];
        q[u as usize].add(&qv);
        for x in ring.into_iter().chain([u]) {
            version[x as usize] += 1;
            push(w, &q, &mut heap, x, version[x as usize]);
        }
    }
}

// ── certified distance: BVH nearest-point, Lipschitz cover radius ──

struct Node {
    lo: V3,
    hi: V3,
    kids: Option<(u32, u32)>,
    start: u32,
    count: u32,
}
struct Bvh {
    tris: Vec<[V3; 3]>,
    nodes: Vec<Node>,
    order: Vec<u32>,
    /// Edge neighbours whose union with the triangle is a convex planar quad.
    pair: Vec<Vec<u32>>,
}
impl Bvh {
    fn new(tris: Vec<[V3; 3]>) -> Self {
        let mut b = Bvh {
            order: (0..tris.len() as u32).collect(),
            pair: vec![vec![]; tris.len()],
            tris,
            nodes: vec![],
        };
        let n = b.order.len();
        if n > 0 {
            b.split(0, n);
        }
        let key = |p: V3| p.map(|c| (c + 0.).to_bits());
        let mut edges: HashMap<([u64; 3], [u64; 3]), Vec<(u32, V3)>> = HashMap::new();
        for (t, tri) in b.tris.iter().enumerate() {
            for k in 0..3 {
                let (p, q, r) = (tri[k], tri[(k + 1) % 3], tri[(k + 2) % 3]);
                let (kp, kq) = (key(p), key(q));
                edges
                    .entry(if kp < kq { (kp, kq) } else { (kq, kp) })
                    .or_default()
                    .push((t as u32, r));
            }
        }
        for (_, list) in edges {
            let [(t1, r), (t2, s)] = list[..] else {
                continue;
            };
            let tri = b.tris[t1 as usize];
            let n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]));
            let n2 = {
                let u = b.tris[t2 as usize];
                cross(sub(u[1], u[0]), sub(u[2], u[0]))
            };
            let (l, l2) = (len(n), len(n2));
            if !(l > 0. && l2 > 0.) {
                continue;
            }
            // Exactly coplanar (to rounding) and same facing.
            if dot(n, n2) < (1. - 1e-12) * l * l2
                || dot(sub(s, tri[0]), n).abs() > 1e-12 * l * (1. + len(tri[0]))
            {
                continue;
            }
            // Shared edge p–q must cross segment r–s: convex quad.
            let (p, q) = tri.iter().copied().filter(|x| key(*x) != key(r)).fold(
                (None, None),
                |(a, b), x| {
                    if a.is_none() {
                        (Some(x), b)
                    } else {
                        (a, Some(x))
                    }
                },
            );
            let (Some(p), Some(q)) = (p, q) else { continue };
            let side = |a: V3, b: V3, c: V3| dot(cross(sub(b, a), sub(c, a)), n);
            if side(r, s, p) * side(r, s, q) <= 0. && side(p, q, r) * side(p, q, s) < 0. {
                b.pair[t1 as usize].push(t2);
                b.pair[t2 as usize].push(t1);
            }
        }
        b
    }
    fn split(&mut self, s: usize, e: usize) -> u32 {
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        for &t in &self.order[s..e] {
            for p in &self.tris[t as usize] {
                for k in 0..3 {
                    lo[k] = lo[k].min(p[k]);
                    hi[k] = hi[k].max(p[k]);
                }
            }
        }
        let id = self.nodes.len() as u32;
        self.nodes.push(Node {
            lo,
            hi,
            kids: None,
            start: s as u32,
            count: (e - s) as u32,
        });
        if e - s > 4 {
            let ax = (0..3)
                .max_by(|&a, &b| (hi[a] - lo[a]).total_cmp(&(hi[b] - lo[b])))
                .unwrap();
            let tris = &self.tris;
            let c = |t: &u32| tris[*t as usize].iter().map(|p| p[ax]).sum::<f64>();
            self.order[s..e].sort_by(|a, b| c(a).total_cmp(&c(b)));
            let m = (s + e) / 2;
            let l = self.split(s, m);
            let r = self.split(m, e);
            self.nodes[id as usize].kids = Some((l, r));
        }
        id
    }
    fn dist(&self, p: V3, t: u32) -> f64 {
        let [x, y, z] = self.tris[t as usize];
        len(sub(p, closest(p, x, y, z)))
    }
    fn nearest(&self, p: V3) -> (f64, u32) {
        let mut best = f64::INFINITY;
        let mut id = u32::MAX;
        if self.nodes.is_empty() {
            return (best, id);
        }
        let mut stack = vec![0u32];
        while let Some(i) = stack.pop() {
            let n = &self.nodes[i as usize];
            let mut d2 = 0.;
            for k in 0..3 {
                let d = (n.lo[k] - p[k]).max(p[k] - n.hi[k]).max(0.);
                d2 += d * d;
            }
            if d2 >= best {
                continue;
            }
            if let Some((l, r)) = n.kids {
                stack.push(l);
                stack.push(r);
            } else {
                for &t in &self.order[n.start as usize..(n.start + n.count) as usize] {
                    let [x, y, z] = self.tris[t as usize];
                    let c = closest(p, x, y, z);
                    let d2 = dot(sub(p, c), sub(p, c));
                    if d2 < best {
                        best = d2;
                        id = t;
                    }
                }
            }
        }
        (best.sqrt(), id)
    }
}

// Ericson, Real-Time Collision Detection 5.1.5.
fn closest(p: V3, a: V3, b: V3, c: V3) -> V3 {
    let (ab, ac, ap) = (sub(b, a), sub(c, a), sub(p, a));
    let (d1, d2) = (dot(ab, ap), dot(ac, ap));
    if d1 <= 0. && d2 <= 0. {
        return a;
    }
    let bp = sub(p, b);
    let (d3, d4) = (dot(ab, bp), dot(ac, bp));
    if d3 >= 0. && d4 <= d3 {
        return b;
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0. && d1 >= 0. && d3 <= 0. {
        return add(a, mul(ab, d1 / (d1 - d3)));
    }
    let cp = sub(p, c);
    let (d5, d6) = (dot(ab, cp), dot(ac, cp));
    if d6 >= 0. && d5 <= d6 {
        return c;
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0. && d2 >= 0. && d6 <= 0. {
        return add(a, mul(ac, d2 / (d2 - d6)));
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0. && d4 - d3 >= 0. && d5 - d6 >= 0. {
        return add(b, mul(sub(c, b), (d4 - d3) / ((d4 - d3) + (d5 - d6))));
    }
    let den = 1. / (va + vb + vc);
    add(a, add(mul(ab, vb * den), mul(ac, vc * den)))
}

/// One-sided certificate sup_{x∈from} d(x, to) ≤ tau, rigorous:
/// * distance to one fixed triangle T is convex, so on a (sub)triangle it
///   peaks at a corner: max_k d(corner_k, T) bounds the piece, and
///   d(x, to) ≤ d(x, T). Witnesses T = nearest triangles of the corners.
/// * fallback, distance is 1-Lipschitz: max corner distance + L/√3.
/// Subdivide 4-way until each piece is proven; None as soon as a corner
/// exceeds tau or depth runs out. Returns (bound, max observed distance).
fn one_sided(from: &[[V3; 3]], to: &Bvh, tau: f64, budget: &mut u64) -> Option<(f64, f64)> {
    type D = (f64, u32);
    fn rec(
        to: &Bvh,
        t: [V3; 3],
        d: [D; 3],
        tau: f64,
        depth: u32,
        seen: &mut f64,
        budget: &mut u64,
    ) -> Option<f64> {
        *budget = budget.checked_sub(1)?;
        let [a, b, c] = t;
        let m = d[0].0.max(d[1].0).max(d[2].0);
        *seen = seen.max(m);
        if m > tau {
            return None;
        }
        let l = len(sub(b, a)).max(len(sub(c, b))).max(len(sub(a, c)));
        let mut bound = m + l / 3f64.sqrt();
        for w in [d[0].1, d[1].1, d[2].1] {
            if w != u32::MAX {
                bound = bound.min(t.iter().map(|&p| to.dist(p, w)).fold(0., f64::max));
                // Convex planar quad (w ∪ neighbour): distance still convex.
                for &o in &to.pair[w as usize] {
                    let q = t
                        .iter()
                        .map(|&p| to.dist(p, w).min(to.dist(p, o)))
                        .fold(0., f64::max);
                    bound = bound.min(q);
                }
            }
        }
        if bound <= tau {
            return Some(bound);
        }
        if depth == 0 {
            return None;
        }
        let (ab, bc, ca) = (
            mul(add(a, b), 0.5),
            mul(add(b, c), 0.5),
            mul(add(c, a), 0.5),
        );
        let (dab, dbc, dca) = (to.nearest(ab), to.nearest(bc), to.nearest(ca));
        let x = rec(
            to,
            [a, ab, ca],
            [d[0], dab, dca],
            tau,
            depth - 1,
            seen,
            budget,
        )?;
        let y = rec(
            to,
            [ab, b, bc],
            [dab, d[1], dbc],
            tau,
            depth - 1,
            seen,
            budget,
        )?;
        let z = rec(
            to,
            [ca, bc, c],
            [dca, dbc, d[2]],
            tau,
            depth - 1,
            seen,
            budget,
        )?;
        let w = rec(
            to,
            [ab, bc, ca],
            [dab, dbc, dca],
            tau,
            depth - 1,
            seen,
            budget,
        )?;
        Some(x.max(y).max(z).max(w))
    }
    let (mut bound, mut seen) = (0f64, 0f64);
    for &t in from {
        let d = t.map(|p| to.nearest(p));
        bound = bound.max(rec(to, t, d, tau, 14, &mut seen, budget)?);
    }
    Some((bound, seen))
}

fn tri_list(w: &Work) -> Vec<[V3; 3]> {
    (0..w.tris.len())
        .filter(|&t| w.alive[t])
        .map(|t| w.tris[t].map(|x| w.p[x as usize]))
        .collect()
}
fn up(x: f64) -> f32 {
    let f = x as f32;
    if (f as f64) < x {
        f32::from_bits(f.to_bits() + 1)
    } else {
        f
    }
}
fn tri_list_from(k: &HashSet<[u32; 3]>, p: &[V3]) -> Vec<[V3; 3]> {
    k.iter().map(|t| t.map(|x| p[x as usize])).collect()
}
fn tri_keys(w: &Work) -> HashSet<[u32; 3]> {
    (0..w.tris.len())
        .filter(|&t| w.alive[t])
        .map(|t| {
            let x = w.tris[t];
            let r = (0..3).min_by_key(|&k| x[k]).unwrap();
            [x[r], x[(r + 1) % 3], x[(r + 2) % 3]]
        })
        .collect()
}
/// Triangles of `a` not present (same corners, same winding) in `b`.
fn only_in(w_a: &HashSet<[u32; 3]>, b: &HashSet<[u32; 3]>, p: &[V3]) -> Vec<[V3; 3]> {
    w_a.iter()
        .filter(|k| !b.contains(*k))
        .map(|k| k.map(|x| p[x as usize]))
        .collect()
}

/// Build a proxy. Pure function of `source` and `mode`; safe on any thread.
pub fn build(source: &Source, mode: Mode) -> Result<Proxy, BuildError> {
    let hash = source_hash(source);
    let n_src = (source.indices.len() / 3) as u32;
    let mut w = prepare(source)?;
    let original = tri_list(&w);
    let scale = original
        .iter()
        .flatten()
        .map(|p| p.iter().map(|c| c.abs()).fold(1f64, f64::max))
        .fold(1f64, f64::max);
    // "Exact" = total surface deviation ≤ EXACT_TOL (f32 noise), absolute,
    // never scaled by world coordinates.
    let eps = EXACT_TOL;
    let seam = seam_hash(&w);
    let (kind, error, sampled);
    match mode {
        Mode::Exact => {
            exact_pass(&mut w, eps);
            kind = Kind::Exact;
            error = w.acc.iter().copied().fold(0., f64::max);
            sampled = 0.;
        }
        Mode::Bounded {
            max_error_m,
            target_ratio,
        } => {
            if !(max_error_m.is_finite() && max_error_m > 0.) {
                return Err(BuildError::OverBudget {
                    certified_m: f32::INFINITY,
                });
            }
            exact_pass(&mut w, eps);
            // The post-exact mesh equals the source within `e0` (structural
            // proof), so certify the bounded step against it and add e0.
            let e0 = w.acc.iter().copied().fold(0., f64::max);
            let base_keys = tri_keys(&w);
            let target = ((original.len() as f32 * target_ratio.clamp(0., 1.)) as usize).max(1);
            let max = max_error_m as f64;
            let tau = max - e0;
            let snapshot = (
                w.tris.clone(),
                w.corner_src.clone(),
                w.alive.clone(),
                w.star.clone(),
                w.dead.clone(),
            );
            let mut limit = max * max * 0.0625;
            let mut result = None;
            for _ in 0..5 {
                bounded_pass(&mut w, limit, target);
                let keys = tri_keys(&w);
                let gone = only_in(&base_keys, &keys, &w.p);
                let new = only_in(&keys, &base_keys, &w.p);
                // Work cap: subdivisions per changed triangle.
                let base_bvh = Bvh::new(tri_list_from(&base_keys, &w.p));
                let proxy_bvh = Bvh::new(tri_list(&w));
                // Try a tighter certificate first; the bound reported is the
                // first level proven, never the observed sample maximum.
                let cert = [tau * 0.25, tau].into_iter().find_map(|t| {
                    let mut budget = 64 * (gone.len() + new.len()) as u64 + 4096;
                    let (b1, s1) = one_sided(&gone, &proxy_bvh, t, &mut budget)?;
                    Some((b1, s1, one_sided(&new, &base_bvh, t, &mut budget)?))
                });
                if let Some((b1, s1, (b2, s2))) = cert {
                    result = Some((e0 + b1.max(b2), s1.max(s2)));
                    break;
                }
                let s = snapshot.clone();
                (w.tris, w.corner_src, w.alive, w.star, w.dead) = s;
                limit *= 0.25;
            }
            let Some((b, s)) = result else {
                return Err(BuildError::OverBudget {
                    certified_m: f32::INFINITY,
                });
            };
            kind = Kind::Bounded;
            error = b;
            sampled = s;
        }
    }
    let seam_after = seam_hash(&w);
    debug_assert_eq!(seam, seam_after);
    let mut remap = vec![u32::MAX; w.p.len()];
    let mut out = Proxy {
        positions: vec![],
        indices: vec![],
        source_vertex: vec![],
        corners: vec![],
        materials: vec![],
        kind,
        // Round up to f32: positions are copied bit-exact, so only f64
        // arithmetic noise (≪1e-9 relative) needs padding.
        error_m: up(error * (1. + 1e-9) + 1e-12 * scale),
        sampled_m: sampled as f32,
        source_hash: hash,
        seam_hash: seam_after,
        source_triangles: n_src,
    };
    for t in 0..w.tris.len() {
        if !w.alive[t] {
            continue;
        }
        for k in 0..3 {
            let x = w.tris[t][k] as usize;
            if remap[x] == u32::MAX {
                remap[x] = out.positions.len() as u32;
                let p = w.p[x];
                out.positions.push([p[0] as f32, p[1] as f32, p[2] as f32]);
                out.source_vertex.push(w.canon_src[x]);
            }
            out.indices.push(remap[x]);
            out.corners.push(w.corner_src[t][k]);
        }
        out.materials.push(w.mat[t]);
    }
    Ok(out)
}

/// Independent two-sided check of any proxy against its source: Some(bound)
/// if both directions are proven ≤ `tau` metres within `budget` subdivision
/// steps, else None. Use in audits and tests; `build` already certifies.
pub fn verify(source: &Source, proxy: &Proxy, tau: f32, budget: u64) -> Option<f32> {
    let a: Vec<[V3; 3]> = source
        .indices
        .chunks_exact(3)
        .map(|t| {
            [0, 1, 2].map(|k| {
                v3(*source
                    .positions
                    .get(t[k] as usize)
                    .unwrap_or(&[f32::NAN; 3]))
            })
        })
        .filter(|t| len(cross(sub(t[1], t[0]), sub(t[2], t[0]))) > 0.)
        .collect();
    let b: Vec<[V3; 3]> = proxy
        .indices
        .chunks_exact(3)
        .map(|t| [0, 1, 2].map(|k| v3(proxy.positions[t[k] as usize])))
        .collect();
    let mut left = budget;
    let (x, _) = one_sided(&a, &Bvh::new(b.clone()), tau as f64, &mut left)?;
    let (y, _) = one_sided(&b, &Bvh::new(a), tau as f64, &mut left)?;
    Some(up(x.max(y)))
}

// ───────────────────────────── selection ─────────────────────────────

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum View {
    Native,
    UpscaledFlight,
    Map,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash, PartialOrd, Ord)]
pub enum Effect {
    Visual,
    Texture,
    Ray,
    Reflection,
    Shadow,
    /// Impact reporting only; never selected through a proxy here.
    Indirect,
}
impl Effect {
    pub const SELECTABLE: [Effect; 5] = [
        Effect::Visual,
        Effect::Texture,
        Effect::Ray,
        Effect::Reflection,
        Effect::Shadow,
    ];
    pub fn traced(self) -> bool {
        matches!(self, Effect::Ray | Effect::Reflection | Effect::Shadow)
    }
}
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Tier {
    Full,
    Proxy,
    /// Visual/Texture only, with per-frame proof. Never for traced effects.
    Hidden,
}

/// Projection parameters for the receiver closest to the error.
#[derive(Clone, Copy, Debug)]
pub struct Projection {
    pub focal_in_px: f32,
    pub focal_out_px: f32,
    /// Bound on transverse motion divided by depth over the receiver.
    pub off_axis: f32,
}
impl Projection {
    /// focal = height / (2 tan(fov_y / 2)), for render and output heights.
    pub fn from_fov(fov_y_rad: f32, height_in_px: f32, height_out_px: f32, off_axis: f32) -> Self {
        let t = (fov_y_rad * 0.5).tan();
        Projection {
            focal_in_px: height_in_px * 0.5 / t,
            focal_out_px: height_out_px * 0.5 / t,
            off_axis,
        }
    }
}

/// Distance to the nearest possible receiver of this effect, never the
/// caster centre. Traced effects must report both sets.
#[derive(Clone, Copy, Debug, Default)]
pub struct Receivers {
    pub in_frustum_m: Option<f32>,
    pub out_frustum_m: Option<f32>,
}

/// Recorded with the measurement. A previous frame or world snapshot
/// must never acquire a current timestamp just because a job completed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Observation {
    pub object: u64,
    pub revision: u64,
    pub change: u64,
    pub view_id: u64,
    pub effect: Effect,
    pub frame: u64,
}

#[derive(Clone, Copy, Debug)]
pub struct Evidence {
    pub key: Observation,
    pub view: View,
    pub projection: Projection,
    pub receivers: Receivers,
    pub footprint_px: f32,
    pub sun_y: f32,
    /// ≥1 receiver-plane gain for traced effects (shadow/reflection audit).
    pub projection_gain: Option<f32>,
    pub uncovered: f32,
    pub transmittance: f32,
    pub contrast: f32,
    pub protected: bool,
    /// Visual/Texture only: proof for this exact frame and key revision.
    pub hidden_proof: Option<u64>,
    /// Added normal/UV error (asset audit) for Visual/Texture, metres.
    pub attribute_error_m: Option<f32>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Decision {
    pub tier: Tier,
    pub error_px: f32,
    pub score: f32,
    pub eligible: bool,
}
const FULL: Decision = Decision {
    tier: Tier::Full,
    error_px: f32::INFINITY,
    score: f32::INFINITY,
    eligible: false,
};

#[derive(Default, Clone)]
struct Hyst {
    stamp: Option<(u64, u64)>, // revision, frame
    safe: u8,
    lowered: bool,
    covered: u8,
}

/// Per-effect state for one object. `revision` is the object revision of the
/// published snapshot; `proxy` is what the snapshot would draw.
fn decide(
    h: &mut Hyst,
    e: &Evidence,
    revision: u64,
    proxy: Option<(&Proxy, u64)>,
    seam_locked: bool,
) -> Decision {
    if let Some((_, last)) = h.stamp {
        if e.key.frame <= last {
            return FULL;
        }
    }
    let continuous = h.stamp == e.key.frame.checked_sub(1).map(|f| (revision, f));
    h.stamp = Some((revision, e.key.frame));
    if !continuous {
        *h = Hyst {
            stamp: h.stamp,
            ..Hyst::default()
        };
    }
    let reset = |h: &mut Hyst| {
        h.safe = 0;
        h.covered = 0;
        h.lowered = false;
        FULL
    };
    if e.view != View::UpscaledFlight
        || e.protected
        || seam_locked
        || e.key.effect == Effect::Indirect
    {
        return reset(h);
    }
    if !(0.0..=1.0).contains(&e.uncovered)
        || !(0.0..=1.0).contains(&e.transmittance)
        || !(e.contrast.is_finite() && e.contrast >= 0.)
    {
        return reset(h);
    }
    if !e.key.effect.traced()
        && e.hidden_proof == Some(e.key.frame)
        && (e.transmittance == 0. || e.uncovered == 0.)
    {
        h.lowered = false;
        h.safe = 0;
        h.covered = h.covered.saturating_add(1);
        return if h.covered < 8 {
            FULL
        } else {
            Decision {
                tier: Tier::Hidden,
                error_px: 0.,
                score: 0.,
                eligible: false,
            }
        };
    }
    h.covered = 0;
    // Proxy must be built from this exact revision.
    let Some((proxy, _)) = proxy.filter(|(_, r)| *r == revision) else {
        return reset(h);
    };
    let near = match (
        e.key.effect.traced(),
        e.receivers.in_frustum_m,
        e.receivers.out_frustum_m,
    ) {
        (false, Some(a), _) => a,
        (true, Some(a), Some(b)) if a.is_finite() && b.is_finite() => a.min(b),
        _ => return reset(h),
    };
    let attr = if e.key.effect.traced() {
        0.
    } else {
        match e.attribute_error_m {
            Some(a) if a.is_finite() && a >= 0. => a,
            _ => return reset(h),
        }
    };
    if !(proxy.error_m >= 0.) {
        return reset(h);
    }
    let err = proxy.error_m + attr;
    let p = e.projection;
    if ![p.focal_in_px, p.focal_out_px, near, e.footprint_px]
        .iter()
        .all(|x| x.is_finite() && *x > 0.)
        || !(p.off_axis.is_finite() && p.off_axis >= 0.)
        || !err.is_finite()
    {
        return reset(h);
    }
    let gain = if e.key.effect.traced() {
        let Some(g) = e.projection_gain.filter(|x| x.is_finite() && *x >= 1.) else {
            return reset(h);
        };
        if e.key.effect == Effect::Shadow {
            if !(e.sun_y > 0. && e.sun_y <= 1.) {
                return reset(h);
            }
            g.max(1. / e.sun_y)
        } else {
            g
        }
    } else {
        1.
    };
    let delta = err * gain;
    if delta >= near - 0.55 {
        return reset(h);
    }
    let px = delta * p.focal_in_px.max(p.focal_out_px) * (1. + p.off_axis) / (near - delta);
    let importance = (e.footprint_px / 32.).clamp(0.25, 1.).sqrt();
    let score = px * (1. + importance * e.uncovered * e.transmittance * e.contrast.max(1.));
    if !score.is_finite() {
        return reset(h);
    }
    if score >= 1. {
        h.lowered = false
    }
    h.safe = if score < 0.5 {
        h.safe.saturating_add(1)
    } else {
        0
    };
    let eligible = h.safe >= 8;
    if eligible {
        h.lowered = true
    }
    Decision {
        tier: if h.lowered { Tier::Proxy } else { Tier::Full },
        error_px: px,
        score,
        eligible,
    }
}

// ───────────────────────── registry / snapshots ─────────────────────────

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Aabb {
    pub min: [f32; 3],
    pub max: [f32; 3],
}
// Unknown directions must never trim the set of affected receivers or
// contribute a frame of evidence towards a cheaper traced representation.
fn valid_sun(sun: [f32; 3]) -> bool {
    let norm2 = sun.iter().map(|&v| f64::from(v).powi(2)).sum::<f64>();
    (norm2 - 1.).abs() <= 8. * f64::from(f32::EPSILON) && sun[1].abs() <= 1.
}

impl Aabb {
    pub fn of(points: &[[f32; 3]]) -> Self {
        let mut b = Aabb {
            min: [f32::INFINITY; 3],
            max: [f32::NEG_INFINITY; 3],
        };
        for p in points {
            for k in 0..3 {
                b.min[k] = b.min[k].min(p[k]);
                b.max[k] = b.max[k].max(p[k]);
            }
        }
        b
    }
    pub fn union(self, o: Aabb) -> Aabb {
        let mut b = self;
        for k in 0..3 {
            b.min[k] = b.min[k].min(o.min[k]);
            b.max[k] = b.max[k].max(o.max[k]);
        }
        b
    }
    pub fn grow(self, r: f32) -> Aabb {
        Aabb {
            min: self.min.map(|x| x - r),
            max: self.max.map(|x| x + r),
        }
    }
    pub fn hits(&self, o: &Aabb) -> bool {
        (0..3).all(|k| self.min[k] <= o.max[k] && o.min[k] <= self.max[k])
    }
    /// Conservative shadow volume: the box swept away from the sun down to
    /// `floor_y` (lowest possible receiver), plus a filter margin.
    pub fn shadow(self, sun: [f32; 3], floor_y: f32, margin: f32) -> Aabb {
        let sy = sun[1];
        if !valid_sun(sun) {
            return Aabb {
                min: [f32::NEG_INFINITY; 3],
                max: [f32::INFINITY; 3],
            };
        }
        if sy <= 1e-3 {
            // Near the horizon the footprint can be arbitrarily long.
            return Aabb {
                min: [f32::NEG_INFINITY, floor_y, f32::NEG_INFINITY],
                max: [f32::INFINITY, self.max[1], f32::INFINITY],
            };
        }
        let drop = (self.max[1] - floor_y).max(0.);
        let t = drop / sy;
        let mut far = self;
        for k in [0, 2] {
            far.min[k] -= sun[k] * t;
            far.max[k] -= sun[k] * t;
        }
        far.min[1] = floor_y;
        self.union(far).grow(margin)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Class {
    Building,
    Terrain,
}

#[derive(Clone, Copy, Debug)]
pub struct Object {
    pub id: u64,
    pub class: Class,
    pub bounds: Aabb,
    /// Glass/water: reflection receiver.
    pub reflective: bool,
    /// Positions passed to `build` are object-local (rigid moves reuse the proxy).
    pub local_space: bool,
    /// Shares a sealed edge with a neighbour whose proxy is not on the same revision.
    pub seam_group: Option<u64>,
}

#[derive(Clone, Copy, Debug)]
pub enum Change {
    Add(Object),
    Remove(u64),
    /// Rigid transform; new world bounds.
    Move {
        id: u64,
        bounds: Aabb,
    },
    /// Geometry edited; new world bounds.
    Deform {
        id: u64,
        bounds: Aabb,
    },
    /// Opaque albedo only. Coverage and per-face boundaries are unchanged.
    Tint(u64),
    /// General material edits can change opacity, cutouts and surface groups.
    Material {
        id: u64,
        reflective: bool,
    },
    Sun([f32; 3]),
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Reason {
    Changed,
    Removed,
    InOldShadow(u64),
    InNewShadow(u64),
    Reflects(u64),
    IndirectNear(u64),
    SeamNeighbour(u64),
    SunMoved,
}

#[derive(Clone, Debug, Default)]
pub struct Impact {
    pub change: u64,
    pub old_revision: HashMap<u64, u64>,
    pub new_revision: HashMap<u64, u64>,
    pub affected: Vec<(u64, Effect, Reason)>,
    /// (object, what, why) reused without rebuild.
    pub reused: Vec<(u64, &'static str, &'static str)>,
    /// Proxy geometry dropped; object draws Full until a fresh build lands.
    pub invalidated: Vec<u64>,
    pub region: Option<Aabb>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Ticket {
    pub object: u64,
    pub revision: u64,
    pub change: u64,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Landing {
    Accepted,
    Stale { current: Option<u64> },
    Failed,
}

#[derive(Clone)]
struct Entry {
    obj: Object,
    revision: u64,
    proxy: Option<(Arc<Proxy>, u64)>,
    states: HashMap<(u64, Effect), Hyst>,
}

#[derive(Clone, Copy, Debug)]
pub struct Reach {
    pub floor_y: f32,
    pub shadow_margin_m: f32,
    pub reflection_m: f32,
    pub indirect_m: f32,
}
impl Default for Reach {
    fn default() -> Self {
        Reach {
            floor_y: -60.,
            shadow_margin_m: 8.,
            reflection_m: 4000.,
            indirect_m: 120.,
        }
    }
}

pub struct Registry {
    objects: HashMap<u64, Entry>,
    removed: HashSet<u64>,
    sun: [f32; 3],
    sun_revision: u64,
    reach: Reach,
    change: u64,
    snapshot: u64,
}

/// What one frame may draw. Raster, shadow maps and the RT acceleration
/// structure must all read this one value.
#[derive(Clone, Debug)]
pub struct Snapshot {
    pub id: u64,
    pub change: u64,
    pub sun: [f32; 3],
    pub sun_revision: u64,
    pub items: Vec<Item>,
}
#[derive(Clone, Debug)]
pub struct Item {
    pub object: u64,
    pub revision: u64,
    pub tiers: [(Effect, Tier); 5],
    /// Set when any effect uses Proxy; same geometry for every such effect.
    pub proxy: Option<Arc<Proxy>>,
}
impl Item {
    pub fn tier(&self, e: Effect) -> Tier {
        self.tiers
            .iter()
            .find(|(x, _)| *x == e)
            .map_or(Tier::Full, |x| x.1)
    }
}

impl Registry {
    pub fn new(sun: [f32; 3], reach: Reach) -> Self {
        Registry {
            objects: HashMap::new(),
            removed: HashSet::new(),
            sun,
            sun_revision: 0,
            reach,
            change: 0,
            snapshot: 0,
        }
    }
    pub fn revision(&self, id: u64) -> Option<u64> {
        self.objects.get(&id).map(|e| e.revision)
    }
    pub fn change_id(&self) -> u64 {
        self.change
    }

    /// Record a change and return its full impact list. Never uses the
    /// camera: impact is world-space only.
    pub fn apply(&mut self, c: Change) -> Impact {
        self.change += 1;
        let mut imp = Impact {
            change: self.change,
            ..Impact::default()
        };
        let r = self.reach;
        let sun = self.sun;
        // A removal or a replacement must still invalidate its old seam.
        let prev_group = match c {
            Change::Remove(id) | Change::Add(Object { id, .. }) => {
                self.objects.get(&id).and_then(|e| e.obj.seam_group)
            }
            _ => None,
        };
        let (id, old, new): (Option<u64>, Option<Aabb>, Option<Aabb>) = match c {
            Change::Add(o) => {
                self.removed.remove(&o.id);
                // On re-add, never give a late worker the removed object's revision.
                let rev = self.change;
                let old = self.objects.get(&o.id).map(|prev| {
                    imp.old_revision.insert(o.id, prev.revision);
                    prev.obj.bounds
                });
                self.objects.insert(
                    o.id,
                    Entry {
                        obj: o,
                        revision: rev,
                        proxy: None,
                        states: HashMap::new(),
                    },
                );
                (Some(o.id), old, Some(o.bounds))
            }
            Change::Remove(id) => {
                let old = self.objects.remove(&id).map(|e| {
                    imp.old_revision.insert(id, e.revision);
                    e.obj.bounds
                });
                self.removed.insert(id);
                imp.affected
                    .extend(Effect::SELECTABLE.iter().map(|&e| (id, e, Reason::Removed)));
                imp.invalidated.push(id);
                (None, old, None)
            }
            Change::Move { id, bounds } | Change::Deform { id, bounds } => {
                let Some(e) = self.objects.get_mut(&id) else {
                    return imp;
                };
                let old = e.obj.bounds;
                imp.old_revision.insert(id, e.revision);
                e.revision += 1;
                e.obj.bounds = bounds;
                let keep = matches!(c, Change::Move { .. }) && e.obj.local_space;
                if keep && e.proxy.is_some() {
                    let rev = e.revision;
                    if let Some(p) = &mut e.proxy {
                        p.1 = rev;
                    }
                    imp.reused.push((id, "proxy geometry", "rigid move of object-local mesh: source hash unchanged, instance transform updates TLAS"));
                } else {
                    e.proxy = None;
                    imp.invalidated.push(id);
                }
                e.states.clear();
                (Some(id), Some(old), Some(bounds))
            }
            Change::Material { id, reflective } => {
                // A changed cutout can alter silhouettes and the underlying
                // acceleration geometry, even when bounds themselves are fixed.
                let Some(e) = self.objects.get_mut(&id) else {
                    return imp;
                };
                imp.old_revision.insert(id, e.revision);
                e.revision += 1;
                e.obj.reflective = reflective;
                e.proxy = None;
                e.states.clear();
                imp.invalidated.push(id);
                (Some(id), Some(e.obj.bounds), Some(e.obj.bounds))
            }
            Change::Tint(id) => {
                let Some(e) = self.objects.get_mut(&id) else {
                    return imp;
                };
                imp.old_revision.insert(id, e.revision);
                e.revision += 1;
                let rev = e.revision;
                if let Some(p) = &mut e.proxy {
                    p.1 = rev;
                    imp.reused.push((id, "proxy geometry", "material-only change: positions/indices hash unchanged; hit material table republished"));
                }
                e.states.clear();
                imp.new_revision.insert(id, rev);
                for eff in [
                    Effect::Texture,
                    Effect::Visual,
                    Effect::Reflection,
                    Effect::Ray,
                    Effect::Indirect,
                ] {
                    imp.affected.push((id, eff, Reason::Changed));
                }
                let b = e.obj.bounds;
                imp.region = Some(b);
                self.neighbours(&mut imp, id, b, true, None);
                imp.affected.sort();
                return imp;
            }
            Change::Sun(d) => {
                self.sun = d;
                self.sun_revision = self.change;
                for (&id, e) in self.objects.iter_mut() {
                    // Geometry stays fixed, but reflected radiance changes even
                    // for a ray that still hits the very same triangle.
                    e.states.retain(|(_, eff), _| !eff.traced());
                    if e.obj.reflective {
                        imp.affected
                            .push((id, Effect::Reflection, Reason::SunMoved));
                    }
                    imp.affected.push((id, Effect::Shadow, Reason::SunMoved));
                    imp.affected.push((id, Effect::Indirect, Reason::SunMoved));
                    imp.reused.push((id, "proxy geometry", "sun-only change: geometry revision unchanged; shadow selection re-evaluated with new sun_y"));
                }
                imp.affected.sort();
                return imp;
            }
        };
        if let Some(id) = id {
            let rev = self.objects[&id].revision;
            imp.new_revision.insert(id, rev);
            for &e in &Effect::SELECTABLE {
                imp.affected.push((id, e, Reason::Changed));
            }
            imp.affected.push((id, Effect::Indirect, Reason::Changed));
        }
        let src = id.or(match c {
            Change::Remove(x) => Some(x),
            _ => None,
        });
        let swept = match (old, new) {
            (Some(a), Some(b)) => Some(a.union(b)),
            (a, b) => a.or(b),
        };
        imp.region = swept;
        if let (Some(src), Some(_)) = (src, swept) {
            // A previous Sun transition already invalidated any old direct
            // shadows. Never extrapolate a below-horizon shadow to infinity.
            // Only a known, valid direction can prove there is no direct sun.
            let casts = !valid_sun(sun) || sun[1] > 0.;
            if let Some(o) = old.filter(|_| casts) {
                let vol = o.shadow(sun, r.floor_y, r.shadow_margin_m);
                self.shadow_receivers(&mut imp, src, vol, Reason::InOldShadow(src));
            }
            if let Some(n) = new.filter(|_| casts) {
                let vol = n.shadow(sun, r.floor_y, r.shadow_margin_m);
                self.shadow_receivers(&mut imp, src, vol, Reason::InNewShadow(src));
            }
            self.neighbours(&mut imp, src, swept.unwrap(), false, prev_group);
        }
        imp.affected.sort();
        imp.affected.dedup();
        imp
    }

    fn shadow_receivers(&mut self, imp: &mut Impact, src: u64, vol: Aabb, why: Reason) {
        // A reflected or bounced ray can hit a changed receiver even if the
        // edited building is far beyond its range. Include a single diffuse
        // bounce before a specular lookup. Test old and new cones separately.
        let indirect = vol.grow(self.reach.indirect_m);
        let reflected = indirect.grow(self.reach.reflection_m);
        for (&oid, e) in self.objects.iter_mut() {
            if oid == src {
                continue;
            }
            if vol.hits(&e.obj.bounds) {
                imp.affected.push((oid, Effect::Shadow, why.clone()));
                imp.affected.push((oid, Effect::Ray, why.clone()));
                e.states.retain(|(_, eff), _| !eff.traced());
            }
            if indirect.hits(&e.obj.bounds) {
                imp.affected.push((oid, Effect::Indirect, why.clone()));
            }
            if e.obj.reflective && reflected.hits(&e.obj.bounds) {
                imp.affected.push((oid, Effect::Reflection, why.clone()));
                e.states.retain(|(_, eff), _| *eff != Effect::Reflection);
            }
        }
    }

    fn neighbours(
        &mut self,
        imp: &mut Impact,
        src: u64,
        region: Aabb,
        material_only: bool,
        prev_group: Option<u64>,
    ) {
        let r = self.reach;
        let seam_of = self.objects.get(&src).and_then(|e| e.obj.seam_group);
        let ind = region.grow(r.indirect_m);
        let refl = ind.grow(r.reflection_m);
        for (&oid, e) in self.objects.iter_mut() {
            if oid == src {
                continue;
            }
            if e.obj.reflective && refl.hits(&e.obj.bounds) {
                imp.affected
                    .push((oid, Effect::Reflection, Reason::Reflects(src)));
                e.states.retain(|(_, eff), _| *eff != Effect::Reflection);
            }
            if ind.hits(&e.obj.bounds) {
                imp.affected
                    .push((oid, Effect::Indirect, Reason::IndirectNear(src)));
            }
            let seam = e.obj.seam_group;
            if !material_only
                && seam.is_some()
                && (seam == seam_of || seam == prev_group)
                && region.grow(1.).hits(&e.obj.bounds)
            {
                e.states.clear();
                imp.affected
                    .push((oid, Effect::Visual, Reason::SeamNeighbour(src)));
            }
        }
    }

    /// Ask for a proxy build of the current revision.
    pub fn request(&self, id: u64) -> Option<Ticket> {
        let e = self.objects.get(&id)?;
        if e.proxy.as_ref().is_some_and(|p| p.1 == e.revision) {
            return None;
        }
        Some(Ticket {
            object: id,
            revision: e.revision,
            change: self.change,
        })
    }

    /// Land a finished build. Refused unless the object still exists at the
    /// ticket's revision; a stale job never overwrites newer state.
    pub fn land(&mut self, t: Ticket, result: Result<Proxy, BuildError>) -> Landing {
        if self.removed.contains(&t.object) && !self.objects.contains_key(&t.object) {
            return Landing::Stale { current: None };
        }
        let Some(e) = self.objects.get_mut(&t.object) else {
            return Landing::Stale { current: None };
        };
        if e.revision != t.revision || e.proxy.is_some() {
            return Landing::Stale {
                current: Some(e.revision),
            };
        }
        match result {
            Ok(p) => {
                e.proxy = Some((Arc::new(p), t.revision));
                Landing::Accepted
            }
            Err(_) => Landing::Failed,
        }
    }

    /// Decide every effect of every object against one snapshot.
    /// `evidence(observation)` supplies this frame's measurements (None ⇒
    /// Full). Traced effects of one object are coupled: if any of Shadow,
    /// Ray, Reflection is Full, all three are Full, so shadow maps and the
    /// RT acceleration structure never disagree. Seam groups whose members
    /// are not all on proxies of their current revision stay Full.
    pub fn publish(
        &mut self,
        frame: u64,
        view_id: u64,
        mut evidence: impl FnMut(Observation) -> Option<Evidence>,
    ) -> Snapshot {
        self.snapshot += 1;
        // 1 / sin(elevation) assumes a unit sun. Reject non-unit vectors
        // before all visibility decisions. Keep the authored snapshot intact.
        let direction_ok = valid_sun(self.sun);
        let mut seam_ok: HashMap<u64, bool> = HashMap::new();
        for e in self.objects.values() {
            if let Some(g) = e.obj.seam_group {
                let ok = e.proxy.as_ref().is_some_and(|p| p.1 == e.revision);
                *seam_ok.entry(g).or_insert(true) &= ok;
            }
        }
        let mut ids: Vec<u64> = self.objects.keys().copied().collect();
        ids.sort_unstable();
        let mut items = vec![];
        for id in ids {
            let e = self.objects.get_mut(&id).unwrap();
            let rev = e.revision;
            let locked = e.obj.seam_group.is_some_and(|g| !seam_ok[&g]);
            let proxy = e.proxy.clone();
            let mut tiers = Effect::SELECTABLE.map(|eff| (eff, Tier::Full));
            for (eff, tier) in tiers.iter_mut() {
                if eff.traced() && !direction_ok {
                    e.states.remove(&(view_id, *eff));
                    continue;
                }
                let h = e.states.entry((view_id, *eff)).or_default();
                let key = Observation {
                    object: id,
                    revision: rev,
                    change: self.change,
                    view_id,
                    effect: *eff,
                    frame,
                };
                let Some(ev) = evidence(key)
                    .filter(|v| v.key == key && (*eff != Effect::Shadow || v.sun_y == self.sun[1]))
                else {
                    *h = Hyst::default();
                    continue;
                };
                *tier = decide(
                    h,
                    &ev,
                    rev,
                    proxy.as_ref().map(|(p, r)| (p.as_ref(), *r)),
                    locked,
                )
                .tier;
            }
            // A below-horizon sun does not launch shadow rays. An inactive
            // channel must not force the two remaining consumers back to Full.
            let traced_full = !direction_ok
                || tiers.iter().any(|(eff, t)| {
                    eff.traced()
                        && (*eff != Effect::Shadow || self.sun[1] > 0.)
                        && *t != Tier::Proxy
                });
            for (eff, t) in tiers.iter_mut() {
                if eff.traced() {
                    *t = if traced_full { Tier::Full } else { Tier::Proxy };
                }
            }
            let any = tiers.iter().any(|x| x.1 == Tier::Proxy);
            items.push(Item {
                object: id,
                revision: rev,
                tiers,
                proxy: if any { proxy.map(|p| p.0) } else { None },
            });
        }
        Snapshot {
            id: self.snapshot,
            change: self.change,
            sun: self.sun,
            sun_revision: self.sun_revision,
            items,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plane(n: usize, bump: impl Fn(f32, f32) -> f32) -> (Vec<[f32; 3]>, Vec<u32>) {
        let mut p = vec![];
        for z in 0..n {
            for x in 0..n {
                let (fx, fz) = (x as f32 * 4., z as f32 * 4.);
                p.push([fx, bump(fx, fz), fz]);
            }
        }
        (p, grid_indices(n, n))
    }

    #[test]
    fn exact_flat_tile_keeps_border() {
        let (p, i) = plane(17, |_, _| 10.);
        let s = Source {
            positions: &p,
            indices: &i,
            materials: None,
            locked: &[],
        };
        let r = build(&s, Mode::Exact).unwrap();
        assert_eq!(r.kind, Kind::Exact);
        assert!(
            r.indices.len() / 3 < i.len() / 3 / 4,
            "{}",
            r.indices.len() / 3
        );
        assert!(r.error_m <= 1e-4);
        // all 64 border vertices survive exactly
        let border: Vec<_> = p
            .iter()
            .filter(|q| q[0] == 0. || q[2] == 0. || q[0] == 64. || q[2] == 64.)
            .collect();
        for b in border {
            assert!(r.positions.contains(b));
        }
    }

    #[test]
    fn exact_never_touches_curved_or_locked() {
        let (p, i) = plane(9, |x, z| (x * 0.3).sin() * 3. + z * 0.01 * x);
        let s = Source {
            positions: &p,
            indices: &i,
            materials: None,
            locked: &[],
        };
        let r = build(&s, Mode::Exact).unwrap();
        assert_eq!(r.indices.len(), i.len());
        let (p, i) = plane(9, |_, _| 0.);
        let locked: Vec<u32> = (0..81).collect();
        let r = build(
            &Source {
                positions: &p,
                indices: &i,
                materials: None,
                locked: &locked,
            },
            Mode::Exact,
        )
        .unwrap();
        assert_eq!(r.indices.len(), i.len());
    }

    #[test]
    fn bounded_respects_certified_error() {
        let (p, i) = plane(33, |x, z| ((x * 0.05).sin() + (z * 0.07).cos()) * 2.);
        let s = Source {
            positions: &p,
            indices: &i,
            materials: None,
            locked: &[],
        };
        let r = build(
            &s,
            Mode::Bounded {
                max_error_m: 0.5,
                target_ratio: 0.1,
            },
        )
        .unwrap();
        assert!(r.error_m <= 0.5 + 1e-4 && r.sampled_m <= r.error_m);
        assert!(r.indices.len() < i.len());
        assert!(matches!(
            build(
                &s,
                Mode::Bounded {
                    max_error_m: f32::NAN,
                    target_ratio: 0.1
                }
            ),
            Err(BuildError::OverBudget { .. })
        ));
    }

    #[test]
    fn exact_crease_is_lossless_and_verified() {
        // Two planes meeting on the straight crease x = 32 (a roof ridge).
        let (p, i) = plane(17, |x, _| 10. + (32. - (x - 32.).abs()) * 0.5);
        let s = Source {
            positions: &p,
            indices: &i,
            materials: None,
            locked: &[],
        };
        let r = build(&s, Mode::Exact).unwrap();
        assert!(r.indices.len() / 3 <= 64, "{}", r.indices.len() / 3);
        assert!(r.error_m <= EXACT_TOL as f32);
        let v = verify(&s, &r, 0.01, 10_000_000).expect("certified");
        assert!(v <= 0.01);
        // A genuinely curved patch is not "exact".
        let (p, i) = plane(9, |x, z| (x * z) * 0.01);
        let s = Source {
            positions: &p,
            indices: &i,
            materials: None,
            locked: &[],
        };
        assert_eq!(build(&s, Mode::Exact).unwrap().indices.len(), i.len());
    }

    #[test]
    fn bad_input() {
        let p = [[0.; 3]; 3];
        assert_eq!(
            build(
                &Source {
                    positions: &p,
                    indices: &[0, 1, 3],
                    materials: None,
                    locked: &[]
                },
                Mode::Exact
            )
            .unwrap_err(),
            BuildError::IndexOutOfRange(3)
        );
        assert_eq!(
            build(
                &Source {
                    positions: &p,
                    indices: &[0, 1],
                    materials: None,
                    locked: &[]
                },
                Mode::Exact
            )
            .unwrap_err(),
            BuildError::NotTriangles
        );
    }
}
