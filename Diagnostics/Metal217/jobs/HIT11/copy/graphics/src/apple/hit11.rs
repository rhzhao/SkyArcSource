//! HIT11 (Metal217) · test-only hardware RT witness for DYN revisions.
//!
//! Off unless `HIT11` is set inside the offscreen `dyn_world_rebuild` test.
//! Nothing here runs in the app, and nothing changes any frame: the probe
//! uses its own render targets and only reads the snapshot's structures.
//!
//! * Counts and digests come from the exact shared point buffer that built
//!   this snapshot's city BLAS (retained by `TraceBuilder::finish_fleet`)
//!   and from the surface table bound at fragment buffer(3).
//! * The affected set is the multiset difference between the A stream and
//!   the edited stream: original faces that left (old) and faces that
//!   appeared (new, e.g. the translated copy). Ledger boxes only bound it.
//! * Hardware answers come from the byte-copied AA `nativeAny`, `nativeHit`
//!   and `reflectedHit`, through `Trace::bind_for`, so primitive ids and the
//!   coplanar tie-break are the shipped ones. Origins, directions and limits
//!   come from geometry only: never from the SS07 occupancy table, the
//!   camera, or a time-of-day other than the production `TimeOfDay::sun()`.
//! * Every hardware answer is compared with a CPU intersection over the same
//!   generation's raw triangles. Ambiguous CPU cases (edge, bound, grazing
//!   within 1 cm) are counted, never silently passed as positives.

use super::super::Scene;
use crate::apple::route::nora;
use crate::period::TimeOfDay;
use crate::session::Session;
use glam::{Mat4, Vec3};
use metal::{
    CommandQueueRef, CompileOptions, DeviceRef, MTLBlitOption, MTLClearColor,
    MTLCommandBufferStatus, MTLLoadAction, MTLOrigin, MTLPixelFormat, MTLPrimitiveType,
    MTLResourceOptions, MTLSize, MTLStorageMode, MTLStoreAction, MTLTextureType,
    MTLTextureUsage, RenderPassDescriptor, RenderPipelineDescriptor, RenderPipelineState,
    TextureDescriptor,
};
use std::collections::{HashMap, HashSet};
use std::fs::File;
use std::io::Write;
use std::path::Path;
use std::sync::Arc;
use std::time::Instant;

/// AA town_sun → city_query(shadow): receiver +Y 0.12, bias 0.58, bound 1150.
const SUN_MIN: f32 = 0.58;
const SUN_MAX: f32 = 1150.;
const SUN_LIFT: f32 = 0.12;
/// AA city_query(reflection) → reflectedHit: bias 0.11. Bound fixed at 1150.
const REFL_MIN: f32 = 0.11;
const REFL_MAX: f32 = 1150.;
/// CPU ambiguity band in metres (edge distance, bounds) and the coplanar
/// window used by AA reflectedHit (±0.002 around the hardware distance).
const AMBIG: f64 = 0.01;
const TIE: f64 = 0.006;
const SAMPLE: usize = 24;
const CONTROL: usize = 12;
/// Control faces lie at least this far (xz) from every ledger box, beyond
/// the 1150 m query bound, so they cannot be affected by the edit.
const FAR: f32 = 1300.;
const WIDTH: u32 = 256;
const MISS: u32 = u32::MAX;
const TAG: u32 = 0x3131_4948;
const A: usize = 0;
const X: usize = 1;

fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}
fn tol(t: f64) -> f64 {
    2e-3 + 4e-6 * t.abs()
}
fn smoothstep(a: f64, b: f64, x: f64) -> f64 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
/// AA town_sun attenuation from a city_query(shadow) distance.
fn shadow(d: f64, bound: f64) -> f64 {
    0.94 * (1. - smoothstep(0.84 * bound, bound, d))
}
/// (material id, linear rgb bits). Encoded building faces carry k = id + 2
/// in bits 16..; w = -1 is coral/rock (−101), w = 0 elevation colour (−100).
fn mat_key(s: &[f32; 4]) -> (i32, [u32; 3]) {
    let id = if s[3] > 0. { ((s[3] as u32) >> 16) as i32 - 2 } else { s[3] as i32 - 100 };
    (id, [s[0].to_bits(), s[1].to_bits(), s[2].to_bits()])
}

/// One snapshot's city RT stream, copied from the buffers that built it.
struct Snap {
    pts: Vec<[f32; 3]>,
    surf: Vec<[f32; 4]>,
    levels: Vec<usize>,
    keys: Vec<(u64, u32)>,
    ordered: u64,
    multiset: u64,
}
impl Snap {
    fn take(s: &Scene) -> Result<Self, String> {
        let tr = &s.rt.as_ref().ok_or("no RT trace in this snapshot")?.1;
        let (buf, levels) = tr.hit11_points().ok_or("HIT11 point buffer was not retained")?;
        let table = tr.surface_buffer();
        let n = (table.length() / 16) as usize;
        if buf.length() != (n * 36) as u64 {
            return Err(format!("point buffer {} B for {n} surfaces", buf.length()));
        }
        if levels.iter().sum::<usize>() != n {
            return Err(format!("tiers {levels:?} do not sum to {n}"));
        }
        let blas = (tr.sizes_for(0, false, false)[1] / 16) as usize;
        if blas != n {
            return Err(format!("city BLAS has {blas} triangles, stream {n}"));
        }
        // SAFETY: both are shared, immutable after the synchronous build;
        // the scene is idle while the test thread copies them.
        let pts = unsafe { std::slice::from_raw_parts(buf.contents() as *const [f32; 3], n * 3) }.to_vec();
        let surf = unsafe { std::slice::from_raw_parts(table.contents() as *const [f32; 4], n) }.to_vec();
        let mut this = Self { pts, surf, levels: levels.to_vec(), keys: Vec::with_capacity(n), ordered: 0x4849_5431, multiset: 0 };
        for i in 0..n {
            let k = this.key(i);
            this.ordered = mix(this.ordered ^ k);
            this.multiset = this.multiset.wrapping_add(mix(k ^ 0x9E37_79B9_7F4A_7C15));
            this.keys.push((k, i as u32));
        }
        this.keys.sort_unstable();
        Ok(this)
    }
    fn n(&self) -> usize {
        self.surf.len()
    }
    fn tri(&self, i: usize) -> [Vec3; 3] {
        [0, 1, 2].map(|j| Vec3::from(self.pts[3 * i + j]))
    }
    fn raw(&self, i: usize) -> [u32; 13] {
        let mut r = [0u32; 13];
        for j in 0..9 {
            r[j] = self.pts[3 * i + j / 3][j % 3].to_bits();
        }
        for j in 0..4 {
            r[9 + j] = self.surf[i][j].to_bits();
        }
        r
    }
    fn key(&self, i: usize) -> u64 {
        self.raw(i).iter().fold(0x4849_5431_u64, |h, &w| mix(h ^ u64::from(w)))
    }
    fn tier(&self, i: usize) -> usize {
        let mut end = 0;
        for (t, &l) in self.levels.iter().enumerate() {
            end += l;
            if i < end {
                return t;
            }
        }
        usize::MAX
    }
    fn centroid(&self, i: usize) -> Vec3 {
        let p = self.tri(i);
        (p[0] + p[1] + p[2]) / 3.
    }
}

/// Multiset difference: (indices only in `a`, indices only in `b`).
fn diff(a: &Snap, b: &Snap) -> (Vec<u32>, Vec<u32>) {
    let (mut i, mut j) = (0, 0);
    let (mut ra, mut rb) = (vec![], vec![]);
    while i < a.keys.len() && j < b.keys.len() {
        let (ka, ia) = a.keys[i];
        let (kb, ib) = b.keys[j];
        if ka == kb {
            if a.raw(ia as usize) != b.raw(ib as usize) {
                // 64-bit collision: keep both, never merge different faces.
                ra.push(ia);
                rb.push(ib);
            }
            i += 1;
            j += 1;
        } else if ka < kb {
            ra.push(ia);
            i += 1;
        } else {
            rb.push(ib);
            j += 1;
        }
    }
    ra.extend(a.keys[i..].iter().map(|k| k.1));
    rb.extend(b.keys[j..].iter().map(|k| k.1));
    ra.sort_unstable();
    rb.sort_unstable();
    (ra, rb)
}

#[derive(Clone, Copy, Debug)]
struct Ray {
    o: Vec3,
    d: Vec3,
    tmin: f32,
    tmax: f32,
}

#[derive(Clone, Default)]
struct Cpu {
    solid: Vec<(f64, u32)>,
    ambig: Vec<(f64, u32)>,
}

fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn len(a: [f64; 3]) -> f64 {
    dot(a, a).sqrt()
}

/// f64 Möller–Trumbore on the f32 inputs the hardware received.
/// Some((t, solid)); `solid == false` marks the 1 cm ambiguity band.
fn intersect(r: &Ray, p: [Vec3; 3]) -> Option<(f64, bool)> {
    let f = |v: Vec3| [v.x as f64, v.y as f64, v.z as f64];
    let (o, d) = (f(r.o), f(r.d));
    let (a, b, c) = (f(p[0]), f(p[1]), f(p[2]));
    let (e1, e2) = (sub(b, a), sub(c, a));
    let n = cross(e1, e2);
    let nn = len(n);
    if !(nn > 0.) {
        return None;
    }
    let pv = cross(d, e2);
    let det = dot(e1, pv);
    if det.abs() <= 1e-12 * nn {
        return None;
    }
    let inv = 1. / det;
    let s = sub(o, a);
    let u = dot(s, pv) * inv;
    let q = cross(s, e1);
    let v = dot(d, q) * inv;
    let t = dot(e2, q) * inv;
    let w = 1. - u - v;
    // Signed distance of the crossing point to the nearest edge, metres.
    let margin = (w * nn / len(sub(c, b)))
        .min(u * nn / len(sub(a, c)))
        .min(v * nn / len(sub(b, a)));
    let (lo, hi) = (r.tmin as f64, r.tmax as f64);
    if margin < -AMBIG || t < lo - AMBIG || t > hi + AMBIG {
        return None;
    }
    let grazing = det.abs() / (nn * len(d)) < 1e-3;
    Some((t, margin > AMBIG && t > lo + AMBIG && t < hi - AMBIG && !grazing))
}

/// Brute force over every triangle of the snapshot (AABB prefilter only).
fn trace_cpu(s: &Snap, rays: &[Ray]) -> Vec<Cpu> {
    if rays.is_empty() {
        return vec![];
    }
    let n = s.n();
    let bounds: Vec<(Vec3, Vec3)> = rays
        .iter()
        .map(|r| {
            let a = r.o + r.d * (r.tmin - 0.05).max(0.);
            let b = r.o + r.d * (r.tmax + 0.05);
            (a.min(b) - Vec3::splat(0.05), a.max(b) + Vec3::splat(0.05))
        })
        .collect();
    let threads = std::thread::available_parallelism().map_or(4, |v| v.get()).clamp(1, 16);
    let chunk = n.div_ceil(threads).max(1);
    let parts: Vec<Vec<Cpu>> = std::thread::scope(|sc| {
        let bounds = &bounds;
        let handles: Vec<_> = (0..threads)
            .map(|k| {
                sc.spawn(move || {
                    let mut out = vec![Cpu::default(); rays.len()];
                    let (first, last) = ((k * chunk).min(n), ((k + 1) * chunk).min(n));
                    for i in first..last {
                        let p = s.tri(i);
                        let lo = p[0].min(p[1]).min(p[2]);
                        let hi = p[0].max(p[1]).max(p[2]);
                        for (j, r) in rays.iter().enumerate() {
                            let (bl, bh) = bounds[j];
                            if hi.x < bl.x || lo.x > bh.x || hi.y < bl.y || lo.y > bh.y || hi.z < bl.z || lo.z > bh.z {
                                continue;
                            }
                            match intersect(r, p) {
                                Some((t, true)) => out[j].solid.push((t, i as u32)),
                                Some((t, false)) => out[j].ambig.push((t, i as u32)),
                                None => {}
                            }
                        }
                    }
                    out
                })
            })
            .collect();
        handles.into_iter().map(|h| h.join().expect("HIT11 CPU worker")).collect()
    });
    let mut all = vec![Cpu::default(); rays.len()];
    for part in parts {
        for (dst, src) in all.iter_mut().zip(part) {
            dst.solid.extend(src.solid);
            dst.ambig.extend(src.ambig);
        }
    }
    for c in &mut all {
        c.solid.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1.cmp(&y.1)));
        c.ambig.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1.cmp(&y.1)));
    }
    all
}

struct Verdict {
    /// None: only ambiguous intersections.
    any: Option<bool>,
    closest: Option<(f64, u32)>,
    closest_ambig: bool,
    /// Solid hits inside the coplanar window of the closest one.
    cands: Vec<u32>,
}
fn verdict(c: &Cpu) -> Verdict {
    let ts = c.solid.first().copied();
    let ta = c.ambig.first().copied();
    let any = if ts.is_some() {
        Some(true)
    } else if ta.is_some() {
        None
    } else {
        Some(false)
    };
    let closest_ambig = match (ts, ta) {
        (Some((t, _)), Some((u, _))) => u <= t + AMBIG,
        (None, Some(_)) => true,
        _ => false,
    };
    let cands = ts.map_or(vec![], |(t, _)| c.solid.iter().filter(|h| h.0 <= t + TIE).map(|h| h.1).collect());
    Verdict { any, closest: ts, closest_ambig, cands }
}
/// The probe is a positive sample for `target` if the CPU closest answer is
/// unambiguous, inside the bounds, every coplanar candidate is target
/// geometry and they all carry one material.
fn accept(v: &Verdict, s: &Snap, target: &HashSet<u64>, r: &Ray) -> Option<(f64, u32)> {
    if v.any != Some(true) || v.closest_ambig {
        return None;
    }
    let (t, i) = v.closest?;
    if t < r.tmin as f64 + 0.05 || t > r.tmax as f64 - 0.05 {
        return None;
    }
    let m = mat_key(&s.surf[i as usize]);
    v.cands
        .iter()
        .all(|&j| target.contains(&s.key(j as usize)) && mat_key(&s.surf[j as usize]) == m)
        .then_some((t, i))
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Hw {
    any_d: u32,
    any_p: u32,
    hit_d: u32,
    hit_p: u32,
    refl_d: u32,
    refl_p: u32,
    idx: u32,
    tag: u32,
}

/// Hardware against CPU on one snapshot. Returns the failed rules.
fn check(r: &Ray, h: &Hw, v: &Verdict, c: &Cpu, n: usize, k: u32) -> Vec<String> {
    let mut e = vec![];
    if h.tag != TAG || h.idx != k {
        e.push(format!("probe slot {} tag {:08x}", h.idx, h.tag));
        return e;
    }
    let (a, b, f) = (h.any_p != MISS, h.hit_p != MISS, h.refl_p != MISS);
    if a != b || b != f {
        e.push(format!("presence any={a} closest={b} reflected={f}"));
    }
    for p in [h.any_p, h.hit_p, h.refl_p] {
        if p != MISS && p as usize >= n {
            e.push(format!("primitive {p} outside snapshot of {n}"));
        }
    }
    if !e.is_empty() {
        return e;
    }
    if let Some(x) = v.any {
        if x != a {
            e.push(format!("presence hardware={a} cpu={x}"));
        }
    }
    let dist = |bits: u32| f32::from_bits(bits) as f64;
    if !a {
        // AA returns (bound, -1) on a miss.
        for bits in [h.any_d, h.hit_d, h.refl_d] {
            if f32::from_bits(bits) != r.tmax {
                e.push(format!("miss distance {} != bound {}", f32::from_bits(bits), r.tmax));
            }
        }
        return e;
    }
    let real = |p: u32, d: f64| c.solid.iter().chain(c.ambig.iter()).any(|&(t, i)| i == p && (t - d).abs() <= tol(t));
    for (name, p, d) in [("any", h.any_p, h.any_d), ("closest", h.hit_p, h.hit_d), ("reflected", h.refl_p, h.refl_d)] {
        if !real(p, dist(d)) {
            e.push(format!("{name} primitive {p} at {:.4} is not a CPU intersection", dist(d)));
        }
    }
    if let (Some((t, _)), false) = (v.closest, v.closest_ambig) {
        for (name, p, d) in [("closest", h.hit_p, h.hit_d), ("reflected", h.refl_p, h.refl_d)] {
            if (dist(d) - t).abs() > tol(t) {
                e.push(format!("{name} distance hw {:.4} cpu {t:.4}", dist(d)));
            }
            if !v.cands.contains(&p) {
                e.push(format!("{name} primitive {p} not among CPU closest {:?}", v.cands));
            }
        }
        if dist(h.any_d) < t - tol(t) {
            e.push(format!("any-hit {:.4} before CPU closest {t:.4}", dist(h.any_d)));
        }
        let bound = r.tmax as f64;
        let sd = if dist(h.any_d) <= 0.84 * bound { dist(h.any_d) } else { dist(h.hit_d) };
        if (shadow(sd, bound) - shadow(t, bound)).abs() > 1e-3 {
            e.push(format!("city_query shadow hw {:.4} cpu {:.4}", shadow(sd, bound), shadow(t, bound)));
        }
    }
    e
}

#[derive(Clone)]
struct Cand {
    set: &'static str,
    kind: &'static str,
    ray: Ray,
    focus: Vec3,
    receiver: Vec3,
    src: u32,
}

#[derive(Clone)]
struct Probe {
    origin: String,
    case: String,
    set: &'static str,
    kind: &'static str,
    ray: Ray,
    target: Arc<HashSet<u64>>,
    /// Required hardware hit of target geometry on [A, X].
    positive: [bool; 2],
    expect: (i32, [u32; 3]),
    expect_t: f64,
    focus: Vec3,
    receiver: Vec3,
    views: (u16, u16),
}

fn suns() -> [(&'static str, Vec3); 2] {
    [("sun-day", TimeOfDay::Day.sun()), ("sun-dusk", TimeOfDay::Dusk.sun())]
}
fn reflect_rays(p: [Vec3; 3]) -> [Ray; 2] {
    let n = (p[1] - p[0]).cross(p[2] - p[0]).normalize();
    let g = (p[0] + p[1] + p[2]) / 3.;
    let t = (p[1] - p[0]).normalize();
    [1f32, -1.].map(|sgn| {
        let d = (-n * sgn + t * 0.25).normalize();
        Ray { o: g - d * 6., d, tmin: REFL_MIN, tmax: REFL_MAX }
    })
}
/// Real ground or water receiver whose AA shadow query passes the centroid.
fn sun_ray(g: Vec3, sun: Vec3) -> Option<(Ray, Vec3)> {
    let line = |s: f32| g - Vec3::Y * SUN_LIFT - sun * s;
    let below = |p: Vec3| p.y <= sky_world::floor(p.x as f64, p.z as f64) as f32;
    if sun.y <= 0. || below(line(0.)) {
        return None;
    }
    let (mut lo, mut hi) = (0f32, 1f32);
    while !below(line(hi)) {
        lo = hi;
        hi += 1.;
        if hi > 1100. {
            return None;
        }
    }
    for _ in 0..30 {
        let m = 0.5 * (lo + hi);
        if below(line(m)) {
            hi = m;
        } else {
            lo = m;
        }
    }
    if lo < 1. {
        return None;
    }
    let receiver = line(lo);
    Some((Ray { o: receiver + Vec3::Y * SUN_LIFT, d: sun, tmin: SUN_MIN, tmax: SUN_MAX }, receiver))
}
fn sample(s: &Snap, idx: &[u32], k: usize) -> Vec<u32> {
    let big: Vec<u32> = idx
        .iter()
        .copied()
        .filter(|&i| {
            let p = s.tri(i as usize);
            (p[1] - p[0]).cross(p[2] - p[0]).length() * 0.5 >= 1.
        })
        .collect();
    if big.len() <= k {
        return big;
    }
    (0..k).map(|j| big[j * big.len() / k]).collect()
}
fn candidates(s: &Snap, set: &'static str, idx: &[u32], k: usize, sun: bool) -> Vec<Cand> {
    let mut out = vec![];
    for i in sample(s, idx, k) {
        let g = s.centroid(i as usize);
        for ray in reflect_rays(s.tri(i as usize)) {
            out.push(Cand { set, kind: "refl", ray, focus: g, receiver: ray.o, src: i });
        }
        if sun {
            for (kind, dir) in suns() {
                if let Some((ray, receiver)) = sun_ray(g, dir) {
                    out.push(Cand { set, kind, ray, focus: g, receiver, src: i });
                }
            }
        }
    }
    out
}
fn within(p: [Vec3; 3], b: &(Vec3, Vec3)) -> bool {
    let (lo, hi) = (b.0 - Vec3::splat(0.01), b.1 + Vec3::splat(0.01));
    p.iter().all(|q| q.cmpge(lo).all() && q.cmple(hi).all())
}
fn far(p: Vec3, boxes: &[(Vec3, Vec3)]) -> bool {
    boxes.iter().all(|(lo, hi)| {
        let dx = (lo.x - p.x).max(p.x - hi.x).max(0.);
        let dz = (lo.z - p.z).max(p.z - hi.z).max(0.);
        dx * dx + dz * dz > FAR * FAR
    })
}
fn hist<I: Iterator<Item = i64>>(it: I) -> String {
    let mut m: HashMap<i64, u64> = HashMap::new();
    for k in it {
        *m.entry(k).or_default() += 1;
    }
    let mut v: Vec<_> = m.into_iter().collect();
    v.sort_unstable();
    v.iter().map(|(k, n)| format!("{k}:{n}")).collect::<Vec<_>>().join(";")
}
fn aabb(s: &Snap, idx: &[u32]) -> String {
    if idx.is_empty() {
        return "-".into();
    }
    let (mut lo, mut hi) = (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY));
    for &i in idx {
        for q in s.tri(i as usize) {
            lo = lo.min(q);
            hi = hi.max(q);
        }
    }
    format!("{:.3};{:.3};{:.3}>{:.3};{:.3};{:.3}", lo.x, lo.y, lo.z, hi.x, hi.y, hi.z)
}
fn v3(p: Vec3) -> String {
    format!("{:.4};{:.4};{:.4}", p.x, p.y, p.z)
}

/// Old faces of a move must reappear translated, same material and colour.
fn match_moved(base: &Snap, old: &[u32], snap: &Snap, new: &[u32], by: Vec3) -> (usize, usize, usize) {
    let cell = |p: Vec3| ((p.x * 2.).round() as i64, (p.y * 2.).round() as i64, (p.z * 2.).round() as i64);
    let mut grid: HashMap<(i64, i64, i64), Vec<u32>> = HashMap::new();
    for &j in new {
        grid.entry(cell(snap.centroid(j as usize))).or_default().push(j);
    }
    let mut used: HashSet<u32> = HashSet::new();
    let (mut lost, mut tier) = (0, 0);
    for &i in old {
        let want = base.tri(i as usize).map(|q| q + by);
        let (cx, cy, cz) = cell((want[0] + want[1] + want[2]) / 3.);
        let mut found = None;
        'search: for dx in -1..=1 {
            for dy in -1..=1 {
                for dz in -1..=1 {
                    for &j in grid.get(&(cx + dx, cy + dy, cz + dz)).map_or(&[][..], |v| v.as_slice()) {
                        if used.contains(&j) {
                            continue;
                        }
                        let got = snap.tri(j as usize);
                        let close = (0..3).all(|k| (got[k] - want[k]).abs().max_element() <= 0.01);
                        if close && mat_key(&snap.surf[j as usize]) == mat_key(&base.surf[i as usize]) {
                            found = Some(j);
                            break 'search;
                        }
                    }
                }
            }
        }
        match found {
            Some(j) => {
                used.insert(j);
                tier += usize::from(snap.tier(j as usize) != base.tier(i as usize));
            }
            None => lost += 1,
        }
    }
    (lost, new.len() - used.len(), tier)
}

fn pipeline(d: &DeviceRef) -> Result<RenderPipelineState, String> {
    let lib = d.new_library_with_source(include_str!("hit11.metal"), &CompileOptions::new())?;
    let p = RenderPipelineDescriptor::new();
    p.set_label("HIT11 hardware probe");
    p.set_vertex_function(Some(&*lib.get_function("hit11_vs", None)?));
    p.set_fragment_function(Some(&*lib.get_function("hit11_fs", None)?));
    for i in 0..2u64 {
        p.color_attachments().object_at(i).ok_or("color attachment")?.set_pixel_format(MTLPixelFormat::RGBA32Uint);
    }
    d.new_render_pipeline_state(&p)
}

/// One full-screen draw; pixel i answers probe i. Binds exactly what the
/// shipped fragment passes bind (`Trace::bind_for`), plus slots 10 and 11.
fn hardware(d: &DeviceRef, q: &CommandQueueRef, pipe: &RenderPipelineState, s: &Scene, rays: &[Ray]) -> Result<Vec<Hw>, String> {
    if rays.is_empty() {
        return Ok(vec![]);
    }
    let tr = &s.rt.as_ref().ok_or("no RT trace")?.1;
    let n = rays.len();
    let w = u64::from(WIDTH);
    let h = (n as u64).div_ceil(w);
    let packed: Vec<[f32; 8]> = rays.iter().map(|r| [r.o.x, r.o.y, r.o.z, r.tmin, r.d.x, r.d.y, r.d.z, r.tmax]).collect();
    let input = crate::apple::render::buffer(d, bytemuck::cast_slice::<[f32; 8], u8>(&packed)).ok_or("HIT11 ray buffer")?;
    let meta = crate::apple::render::buffer(d, bytemuck::cast_slice::<u32, u8>(&[n as u32, WIDTH, 0, 0][..])).ok_or("HIT11 meta buffer")?;
    let td = TextureDescriptor::new();
    td.set_texture_type(MTLTextureType::D2);
    td.set_pixel_format(MTLPixelFormat::RGBA32Uint);
    td.set_width(w);
    td.set_height(h);
    td.set_storage_mode(MTLStorageMode::Private);
    td.set_usage(MTLTextureUsage::RenderTarget);
    let tex = [d.new_texture(&td), d.new_texture(&td)];
    let plane = w * h * 16;
    let out = d.new_buffer(plane * 2, MTLResourceOptions::StorageModeShared);
    objc::rc::autoreleasepool(|| -> Result<(), String> {
        let cmd = q.new_command_buffer();
        cmd.set_label("HIT11 hardware probe");
        let rp = RenderPassDescriptor::new();
        for (i, t) in tex.iter().enumerate() {
            let a = rp.color_attachments().object_at(i as u64).ok_or("pass attachment")?;
            a.set_texture(Some(t));
            a.set_load_action(MTLLoadAction::Clear);
            a.set_clear_color(MTLClearColor::new(0., 0., 0., 0.));
            a.set_store_action(MTLStoreAction::Store);
        }
        let e = cmd.new_render_command_encoder(rp);
        e.set_render_pipeline_state(pipe);
        tr.bind_for(e, false, false);
        e.set_fragment_buffer(10, Some(&input), 0);
        e.set_fragment_buffer(11, Some(&meta), 0);
        e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        e.end_encoding();
        let blit = cmd.new_blit_command_encoder();
        for (i, t) in tex.iter().enumerate() {
            blit.copy_from_texture_to_buffer(
                t,
                0,
                0,
                MTLOrigin { x: 0, y: 0, z: 0 },
                MTLSize { width: w, height: h, depth: 1 },
                &out,
                i as u64 * plane,
                w * 16,
                plane,
                MTLBlitOption::None,
            );
        }
        blit.end_encoding();
        cmd.commit();
        cmd.wait_until_completed();
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(format!("HIT11 probe command {:?}", cmd.status()));
        }
        Ok(())
    })?;
    // SAFETY: shared buffer, command completed.
    let words = unsafe { std::slice::from_raw_parts(out.contents() as *const u32, (plane / 2) as usize) };
    let second = (plane / 4) as usize;
    Ok((0..n)
        .map(|i| {
            let (a, b) = (&words[4 * i..4 * i + 4], &words[second + 4 * i..second + 4 * i + 4]);
            Hw { any_d: a[0], any_p: a[1], hit_d: a[2], hit_p: a[3], refl_d: b[0], refl_p: b[1], idx: b[2], tag: b[3] }
        })
        .collect())
}

pub(super) struct State {
    out: std::path::PathBuf,
    pipe: Option<RenderPipelineState>,
    views: Vec<(Vec3, Mat4)>,
    scenes: File,
    sets: File,
    probes: File,
    base: Option<Snap>,
    pending: Vec<Probe>,
    last: Option<(String, Vec<Ray>, Vec<Hw>)>,
    cases: Vec<String>,
    a2: bool,
    tally: HashMap<String, [u64; 6]>,
    notes: Vec<String>,
}
impl State {
    /// None (the original path) unless HIT11 is set.
    pub(super) fn from_env(out: &Path, aspect: f32, shots: &[(&'static str, f32, bool)]) -> Option<Self> {
        std::env::var_os("HIT11")?;
        let file = |n: &str| File::create_new(out.join(n)).expect("HIT11 output exists");
        let mut notes: Vec<String> = vec![];
        let dome = std::env::var("SKYARC_DYN_PICK_DOME").ok();
        let east = std::env::var("SKYARC_DYN_PICK_EAST").ok();
        eprintln!("HIT11 on · pick dome {dome:?} east {east:?}");
        if dome.is_none() || east.is_none() {
            notes.push("HIT11: SKYARC_DYN_PICK_DOME and SKYARC_DYN_PICK_EAST must name the test building".into());
        }
        if dome != east {
            notes.push("HIT11: remove and move must target the same building".into());
        }
        // Same pose construction as Run::one, for on/off-screen flags only.
        let views = shots
            .iter()
            .map(|&(_, time, flip)| {
                let mut session = Session::new(10, true);
                session.set_weather(0);
                session.visibility = 0;
                let mut pose = nora::fly(&mut session, time);
                if flip {
                    pose.yaw += 180.;
                }
                let (_, vp) = nora::camera(pose, aspect);
                (pose.p, vp)
            })
            .collect();
        let mut this = Self {
            out: out.to_path_buf(),
            pipe: None,
            views,
            scenes: file("hit11-scenes.csv"),
            sets: file("hit11-sets.csv"),
            probes: file("hit11-probes.csv"),
            base: None,
            pending: vec![],
            last: None,
            cases: vec![],
            a2: false,
            tally: HashMap::new(),
            notes,
        };
        writeln!(this.scenes, "scene,case,tris,tiers,ordered,multiset,copy_ms").unwrap();
        writeln!(this.sets, "scene,case,item,value").unwrap();
        writeln!(
            this.probes,
            "scene,side,origin,case,set,kind,positive,status,origin_xyz,dir_xyz,tmin,tmax,\
             any_d,any_p,hit_d,hit_p,refl_d,refl_p,hw_mat,hw_tier,hw_pos,cpu_t,cpu_p,cpu_cands,cpu_ambig,\
             expect_mat,expect_t,target_hit,hw_shadow,focus,focus_views,receiver,receiver_views,errors"
        )
        .unwrap();
        Some(this)
    }
    fn views_of(&self, p: Vec3) -> u16 {
        let mut m = 0u16;
        for (i, (at, vp)) in self.views.iter().enumerate() {
            let c = *vp * (p - *at).extend(1.);
            if c.w > 0. && (c.x / c.w).abs() <= 1. && (c.y / c.w).abs() <= 1. {
                m |= 1 << i;
            }
        }
        m
    }
    fn set_row(&mut self, label: &str, case: &str, item: &str, value: String) {
        writeln!(self.sets, "{label},{case},{item},{}", value.replace(',', ";")).unwrap();
    }

    /// Called once per built snapshot, before any frame of it is rendered.
    pub(super) fn scene(&mut self, d: &DeviceRef, q: &CommandQueueRef, label: &str, case: &str, s: &Scene, fails: &mut Vec<String>) {
        let started = Instant::now();
        let snap = match Snap::take(s) {
            Ok(x) => x,
            Err(e) => {
                fails.push(format!("HIT11 {label}: {e}"));
                return;
            }
        };
        writeln!(
            self.scenes,
            "{label},{case},{},{},{:016x},{:016x},{}",
            snap.n(),
            snap.levels.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(";"),
            snap.ordered,
            snap.multiset,
            started.elapsed().as_millis()
        )
        .unwrap();
        if label == "A" {
            self.base = Some(snap);
            return;
        }
        let Some(base) = self.base.take() else {
            fails.push(format!("HIT11 {label}: no A snapshot"));
            return;
        };
        if matches!(label, "S0" | "A2") {
            if (snap.ordered, snap.multiset, &snap.levels) != (base.ordered, base.multiset, &base.levels) {
                fails.push(format!(
                    "HIT11 {label}: RT stream {:016x}/{:016x} {:?} != A {:016x}/{:016x} {:?}",
                    snap.ordered, snap.multiset, snap.levels, base.ordered, base.multiset, base.levels
                ));
            }
            if label == "A2" {
                let probes = std::mem::take(&mut self.pending);
                self.run(d, q, label, s, &snap, &probes, A, fails);
                self.a2 = true;
            }
        } else if label != "B2" {
            self.edited(d, q, label, case, s, &base, &snap, fails);
        }
        self.base = Some(base);
    }

    #[allow(clippy::too_many_arguments)]
    fn edited(&mut self, d: &DeviceRef, q: &CommandQueueRef, label: &str, case: &str, s: &Scene, base: &Snap, snap: &Snap, fails: &mut Vec<String>) {
        let Some(ledger) = s.revision.as_ref() else {
            fails.push(format!("HIT11 {label}: edited snapshot without ledger"));
            return;
        };
        self.cases.push(case.to_string());
        let boxes = ledger.boxes.clone();
        for line in &ledger.lines {
            self.set_row(label, case, "ledger", line.clone());
        }
        let (old, new) = diff(base, snap);
        let out_old = old.iter().filter(|&&i| !boxes.iter().any(|b| within(base.tri(i as usize), b))).count();
        let out_new = new.iter().filter(|&&i| !boxes.iter().any(|b| within(snap.tri(i as usize), b))).count();
        for (item, value) in [
            ("old_faces", old.len().to_string()),
            ("new_faces", new.len().to_string()),
            ("old_outside_ledger_boxes", out_old.to_string()),
            ("new_outside_ledger_boxes", out_new.to_string()),
            ("old_tiers", hist(old.iter().map(|&i| base.tier(i as usize) as i64))),
            ("new_tiers", hist(new.iter().map(|&i| snap.tier(i as usize) as i64))),
            ("old_materials", hist(old.iter().map(|&i| mat_key(&base.surf[i as usize]).0 as i64))),
            ("new_materials", hist(new.iter().map(|&i| mat_key(&snap.surf[i as usize]).0 as i64))),
            ("old_aabb", aabb(base, &old)),
            ("new_aabb", aabb(snap, &new)),
            ("rt_delta", (snap.n() as i64 - base.n() as i64).to_string()),
            ("ledger_removed_added_moved", format!("{}/{}/{}", ledger.removed, ledger.added, ledger.moved)),
        ] {
            self.set_row(label, case, item, value);
        }
        if out_old + out_new > 0 {
            fails.push(format!("HIT11 {label} {case}: {out_old} old / {out_new} new RT faces changed outside the ledger boxes"));
        }
        if case == "remove" && !new.is_empty() {
            fails.push(format!("HIT11 {label} remove: {} RT faces appeared", new.len()));
        }
        if matches!(case, "remove" | "move") && old.is_empty() {
            fails.push(format!("HIT11 {label} {case}: the target has no RT-resident face in this budget, no positive sample"));
        }
        if case == "move" {
            if boxes.len() < 2 {
                fails.push(format!("HIT11 {label} move: ledger lacks old/new boxes"));
            } else {
                let by = boxes[1].0 - boxes[0].0;
                let (lost, extra, tier) = match_moved(base, &old, snap, &new, by);
                self.set_row(label, case, "move_by", v3(by));
                self.set_row(label, case, "move_unmatched_old_new_tierchanged", format!("{lost}/{extra}/{tier}"));
                if lost + extra + tier > 0 {
                    fails.push(format!("HIT11 {label} move: {lost} old faces not translated, {extra} unexpected new, {tier} changed tier"));
                }
            }
        }
        // Residents fully inside each ledger box, before and after.
        for (k, b) in boxes.iter().enumerate() {
            for (side, sn) in [("A", base), ("X", snap)] {
                let inside: Vec<u32> = (0..sn.n() as u32).filter(|&i| within(sn.tri(i as usize), b)).collect();
                let value = format!(
                    "{} tiers {} mats {}",
                    inside.len(),
                    hist(inside.iter().map(|&i| sn.tier(i as usize) as i64)),
                    hist(inside.iter().map(|&i| mat_key(&sn.surf[i as usize]).0 as i64))
                );
                self.set_row(label, case, &format!("box{k}_{side}_resident"), value);
            }
        }

        let old_keys = Arc::new(old.iter().map(|&i| base.key(i as usize)).collect::<HashSet<u64>>());
        let new_keys = Arc::new(new.iter().map(|&i| snap.key(i as usize)).collect::<HashSet<u64>>());
        let old_set: HashSet<u32> = old.iter().copied().collect();
        let pool: Vec<u32> = (0..base.n() as u32)
            .step_by((base.n() / 4096).max(1))
            .filter(|&i| !old_set.contains(&i) && far(base.centroid(i as usize), &boxes))
            .collect();
        let c_old = candidates(base, "old", &old, SAMPLE, true);
        let c_new = candidates(snap, "new", &new, SAMPLE, true);
        let c_ctl = candidates(base, "control", &pool, CONTROL, false);
        let ra: Vec<Ray> = c_old.iter().chain(&c_ctl).map(|c| c.ray).collect();
        let rx: Vec<Ray> = c_new.iter().chain(&c_ctl).map(|c| c.ray).collect();
        let started = Instant::now();
        let ca = trace_cpu(base, &ra);
        let cx = trace_cpu(snap, &rx);
        self.set_row(label, case, "selection_cpu_ms", started.elapsed().as_millis().to_string());

        let mut probes: Vec<Probe> = vec![];
        let mut taken: HashSet<(&'static str, &'static str, u32)> = HashSet::new();
        let make = |c: &Cand, target: Arc<HashSet<u64>>, positive: [bool; 2], expect: (i32, [u32; 3]), t: f64, views: (u16, u16)| Probe {
            origin: label.to_string(),
            case: case.to_string(),
            set: c.set,
            kind: c.kind,
            ray: c.ray,
            target,
            positive,
            expect,
            expect_t: t,
            focus: c.focus,
            receiver: c.receiver,
            views,
        };
        for (k, c) in c_old.iter().enumerate() {
            if let Some((t, i)) = accept(&verdict(&ca[k]), base, &old_keys, &c.ray) {
                if taken.insert((c.set, c.kind, c.src)) {
                    let views = (self.views_of(c.focus), self.views_of(c.receiver));
                    probes.push(make(c, old_keys.clone(), [true, false], mat_key(&base.surf[i as usize]), t, views));
                }
            }
        }
        for (k, c) in c_new.iter().enumerate() {
            if let Some((t, i)) = accept(&verdict(&cx[k]), snap, &new_keys, &c.ray) {
                if taken.insert((c.set, c.kind, c.src)) {
                    let views = (self.views_of(c.focus), self.views_of(c.receiver));
                    probes.push(make(c, new_keys.clone(), [false, true], mat_key(&snap.surf[i as usize]), t, views));
                }
            }
        }
        let mut control_moved = 0;
        for (k, c) in c_ctl.iter().enumerate() {
            let va = verdict(&ca[c_old.len() + k]);
            let vx = verdict(&cx[c_new.len() + k]);
            let keys: HashSet<u64> = va.cands.iter().map(|&j| base.key(j as usize)).collect();
            let Some((t, i)) = accept(&va, base, &keys, &c.ray) else { continue };
            match accept(&vx, snap, &keys, &c.ray) {
                Some((tx, _)) if (tx - t).abs() <= tol(t) => {}
                _ => {
                    control_moved += 1;
                    continue;
                }
            }
            if taken.insert((c.set, c.kind, c.src)) {
                let views = (self.views_of(c.focus), self.views_of(c.receiver));
                probes.push(make(c, Arc::new(keys), [true, true], mat_key(&base.surf[i as usize]), t, views));
            }
        }
        if control_moved > 0 {
            fails.push(format!("HIT11 {label} {case}: {control_moved} far control faces changed on CPU"));
        }
        for (set, need) in [("old", !old.is_empty()), ("new", !new.is_empty()), ("control", true)] {
            let refl = probes.iter().filter(|p| p.set == set && p.kind == "refl").count();
            let sun = probes.iter().filter(|p| p.set == set && p.kind != "refl").count();
            self.set_row(label, case, &format!("{set}_positive_refl_sun"), format!("{refl}/{sun}"));
            if need && (refl == 0 || (set != "control" && sun == 0)) {
                fails.push(format!("HIT11 {label} {case}: {set} set has {refl} reflection / {sun} sun positives"));
            }
        }
        self.run(d, q, label, s, snap, &probes, X, fails);
        self.pending.extend(probes);
    }

    #[allow(clippy::too_many_arguments)]
    fn run(&mut self, d: &DeviceRef, q: &CommandQueueRef, label: &str, s: &Scene, snap: &Snap, probes: &[Probe], side: usize, fails: &mut Vec<String>) {
        if probes.is_empty() {
            return;
        }
        if self.pipe.is_none() {
            match objc::rc::autoreleasepool(|| pipeline(d)) {
                Ok(p) => self.pipe = Some(p),
                Err(e) => {
                    fails.push(format!("HIT11 probe pipeline: {e}"));
                    return;
                }
            }
        }
        let pipe = self.pipe.clone().unwrap();
        let rays: Vec<Ray> = probes.iter().map(|p| p.ray).collect();
        let (first, second) = match (hardware(d, q, &pipe, s, &rays), hardware(d, q, &pipe, s, &rays)) {
            (Ok(a), Ok(b)) => (a, b),
            (Err(e), _) | (_, Err(e)) => {
                fails.push(format!("HIT11 {label}: {e}"));
                return;
            }
        };
        if first != second {
            fails.push(format!("HIT11 {label}: two identical hardware batches differ"));
        }
        let cpu = trace_cpu(snap, &rays);
        let side_name = ["A", "X"][side];
        let mut bad = 0;
        for (k, p) in probes.iter().enumerate() {
            let (h, c) = (first[k], &cpu[k]);
            let v = verdict(c);
            let mut errs = check(&p.ray, &h, &v, c, snap.n(), k as u32);
            let hit = h.refl_p != MISS && (h.refl_p as usize) < snap.n();
            let hw_mat = hit.then(|| mat_key(&snap.surf[h.refl_p as usize]));
            let target_hit = hit && p.target.contains(&snap.key(h.refl_p as usize));
            let positive = p.positive[side];
            if positive {
                if p.kind != "refl" && h.any_p == MISS {
                    errs.push("positive sun probe without hardware any-hit".into());
                }
                if !hit {
                    errs.push("positive probe without hardware closest hit".into());
                } else {
                    if !target_hit {
                        errs.push("hardware closest is not target geometry".into());
                    }
                    if hw_mat != Some(p.expect) {
                        errs.push(format!("closest material {:?} != expected {:?}", hw_mat.map(|m| m.0), p.expect.0));
                    }
                    let dist = f32::from_bits(h.refl_d) as f64;
                    if (dist - p.expect_t).abs() > tol(p.expect_t) {
                        errs.push(format!("closest distance {dist:.4} != expected {:.4}", p.expect_t));
                    }
                }
            }
            let ambiguous = v.any.is_none() || v.closest_ambig;
            let status = if !errs.is_empty() {
                "FAIL"
            } else if positive {
                "positive-ok"
            } else if target_hit {
                // Same key still present in this stream (duplicate face).
                "duplicate-geometry"
            } else if ambiguous {
                "ambiguous"
            } else {
                "match"
            };
            let key = format!("{side_name}:{}:{}:{}", p.case, p.set, p.kind);
            let t = self.tally.entry(key).or_insert([0; 6]);
            t[0] += 1;
            t[1] += u64::from(positive);
            t[2] += u64::from(positive && errs.is_empty());
            t[3] += u64::from(!errs.is_empty());
            t[4] += u64::from(ambiguous);
            t[5] += u64::from(target_hit);
            let fd = |b: u32| f32::from_bits(b);
            let bound = p.ray.tmax as f64;
            let sd = if h.any_p == MISS {
                bound
            } else if fd(h.any_d) as f64 <= 0.84 * bound {
                fd(h.any_d) as f64
            } else {
                fd(h.hit_d) as f64
            };
            writeln!(
                self.probes,
                "{label},{side_name},{},{},{},{},{positive},{status},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{target_hit},{:.4},{},{:04x},{},{:04x},{}",
                p.origin,
                p.case,
                p.set,
                p.kind,
                v3(p.ray.o),
                v3(p.ray.d),
                p.ray.tmin,
                p.ray.tmax,
                fd(h.any_d),
                h.any_p as i64 - i64::from(h.any_p == MISS) * (1 + i64::from(u32::MAX)),
                fd(h.hit_d),
                h.hit_p as i64 - i64::from(h.hit_p == MISS) * (1 + i64::from(u32::MAX)),
                fd(h.refl_d),
                h.refl_p as i64 - i64::from(h.refl_p == MISS) * (1 + i64::from(u32::MAX)),
                hw_mat.map_or("-".into(), |m| m.0.to_string()),
                if hit { snap.tier(h.refl_p as usize).to_string() } else { "-".into() },
                if hit { v3(p.ray.o + p.ray.d * fd(h.refl_d)) } else { "-".into() },
                v.closest.map_or("-".into(), |(t, _)| format!("{t:.4}")),
                v.closest.map_or("-".into(), |(_, i)| i.to_string()),
                v.cands.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(";"),
                c.ambig.len(),
                p.expect.0,
                p.expect_t,
                shadow(sd, bound),
                v3(p.focus),
                p.views.0,
                v3(p.receiver),
                p.views.1,
                errs.join(" | ").replace(',', ";")
            )
            .unwrap();
            if !errs.is_empty() {
                bad += 1;
                if bad <= 8 {
                    fails.push(format!("HIT11 {label} {side_name} {} {} {}: {}", p.case, p.set, p.kind, errs.join(" | ")));
                }
            }
        }
        if bad > 8 {
            fails.push(format!("HIT11 {label}: {} more probe failures in hit11-probes.csv", bad - 8));
        }
        self.last = Some((label.to_string(), rays, first));
    }

    /// After every frame of the snapshot (light switch, flip, cache reset):
    /// the same batch must return the same hardware answers.
    pub(super) fn recheck(&mut self, d: &DeviceRef, q: &CommandQueueRef, label: &str, s: &Scene, fails: &mut Vec<String>) {
        let Some((owner, rays, before)) = self.last.take() else { return };
        if owner != label {
            return;
        }
        let Some(pipe) = self.pipe.clone() else { return };
        match hardware(d, q, &pipe, s, &rays) {
            Ok(after) if after == before => {
                writeln!(self.sets, "{label},-,recheck_after_frames,{} identical", rays.len()).unwrap();
            }
            Ok(_) => fails.push(format!("HIT11 {label}: hardware answers changed after rendering the shots")),
            Err(e) => fails.push(format!("HIT11 {label} recheck: {e}")),
        }
    }

    pub(super) fn finish(&mut self, fails: &mut Vec<String>) {
        fails.append(&mut self.notes);
        if self.base.is_none() {
            fails.push("HIT11: no A snapshot".into());
        }
        if !self.a2 || !self.pending.is_empty() {
            fails.push(format!("HIT11: A2 full rebuild missing, {} A-side probes unverified", self.pending.len()));
        }
        for case in ["remove", "move"] {
            if !self.cases.iter().any(|c| c == case) {
                fails.push(format!("HIT11: case {case} did not run"));
            }
        }
        let mut keys: Vec<_> = self.tally.keys().cloned().collect();
        keys.sort();
        let mut summary = String::from("side,case,set,kind,probes,positive,positive_ok,fail,ambiguous,target_hit\n");
        for k in keys {
            let t = self.tally[&k];
            summary += &format!("{},{},{},{},{},{},{}\n", k.replace(':', ","), t[0], t[1], t[2], t[3], t[4], t[5]);
        }
        let positive_ok = |side: &str, case: &str, set: &str, kind: &str| {
            self.tally.get(&format!("{side}:{case}:{set}:{kind}")).map_or(0, |t| t[2])
        };
        for (side, case, set) in [("A", "remove", "old"), ("A", "move", "old"), ("X", "move", "new")] {
            let refl = positive_ok(side, case, set, "refl");
            let sun = positive_ok(side, case, set, "sun-day") + positive_ok(side, case, set, "sun-dusk");
            if refl == 0 || sun == 0 {
                fails.push(format!("HIT11: {case} {set}-site on {side}: {refl} reflection / {sun} sun positives with a hardware hit"));
            }
        }
        writeln!(self.sets, "-,-,fail_count,{}", fails.iter().filter(|f| f.starts_with("HIT11")).count()).unwrap();
        std::fs::write(self.out.join("hit11-summary.csv"), summary).unwrap();
        for f in [&mut self.scenes, &mut self.sets, &mut self.probes] {
            f.flush().unwrap();
        }
    }
}
