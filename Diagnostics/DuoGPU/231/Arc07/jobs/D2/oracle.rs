//! D2 · Arc07 · CPU reference for main-view district submissions. Offline.
//! geom.rs      verbatim prefix of D1/frozen.rs (decoder, pages, Nora, planes).
//! v219/c04b219 B source, unmodified. Used for segment bounds and as a gate
//!              against the archived device VO ledger, never as evidence here.
//! Every class below is recomputed from triangles in f64.
#![allow(dead_code, unused_variables, unused_imports)]
include!("geom.rs");
mod world { pub use super::{Tile, Vertex}; }
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/v219.rs"]
mod v219;
use std::{collections::BTreeMap, fs::File, io::{BufWriter, Write}, sync::{atomic::{AtomicUsize, Ordering}, Mutex}};

const W: usize = 1536;
const H: usize = 1081;
const NEAR: f64 = 0.55;
// Sample-position slack in pixels. Covers 1/256 subpixel snapping, f32
// transform error and slope of 1/w. Results for other values are reported.
fn slack() -> f64 { std::env::var("SLACK").ok().map_or(1. / 64., |s| s.parse().unwrap()) }
// Extra separation needed before one surface is said to hide another.
const REL: f64 = 1e-5;
// Set only by the negative control.
fn gap() -> f64 { std::env::var("MUTATE_GAP").ok().map_or(0.01, |s| s.parse().unwrap()) }

const OFF: u8 = 0;    // whole triangle outside one clip plane, or behind near
const EMPTY: u8 = 1;  // inside, yet no sample point within slack of it
const HID: u8 = 2;    // every candidate sample strictly behind a certain cover
const OPEN: u8 = 3;   // not provable: no sample won, but proof failed too
const SEEN: u8 = 4;   // owns at least one nominal sample among districts
const NEARX: u8 = 5;  // crosses the near guard, never judged
const NAMES: [&str; 6] = ["off", "empty", "hidden", "open", "seen", "near"];

struct Page { m: Mesh, table: v219::Page, segs: Vec<Seg>, first_tri: u32, short: bool, quad: Vec<u8>, tb: Vec<[f32; 6]> }
#[derive(Clone, Copy)]
struct Seg { lo: u32, hi: u32, tile: u32, b: [f32; 6] }

fn load() -> Vec<Page> {
    let mut out: Vec<Page> = vec![];
    let mut total = 0u32;
    for pack in PACKS {
        let bytes = std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(), true, &bytes, Some(&mut |m: Mesh| {
            let short = m.vertices.len() <= 65536;
            let page = out.len() + 1;
            let table = v219::Page::build(&m.vertices, &m.indices, &m.scenery, page as u64, short, v219::shore).unwrap();
            let mut segs = vec![];
            assert!(table.visit(page, &m.scenery, None, |_| true, |_, r| segs.push(Seg {
                lo: r.first / 3, hi: (r.first + r.count) / 3, tile: r.tile as u32, b: r.bounds })));
            let mut at = 0;
            for s in &segs {
                assert_eq!(s.lo, at); at = s.hi;
                for &i in &m.indices[s.lo as usize * 3..s.hi as usize * 3] {
                    let p = m.vertices[i as usize].p;
                    assert!((0..3).all(|k| s.b[k] <= p[k] && p[k] <= s.b[k + 3]));
                }
            }
            assert_eq!(at as usize * 3, m.indices.len());
            let mut tb = vec![[f32::MAX, f32::MAX, f32::MAX, f32::MIN, f32::MIN, f32::MIN]; m.scenery.len()];
            for s in &segs { for k in 0..3 { let b = &mut tb[s.tile as usize]; b[k] = b[k].min(s.b[k]); b[k + 3] = b[k + 3].max(s.b[k + 3]) } }
            assert!(m.scenery.iter().enumerate().all(|(i, t)| t.id == i));
            // 1 = first half of a quad, 2 = second half. Same diagonal bits.
            let t: Vec<&[u32]> = m.indices.chunks_exact(3).collect();
            let mut quad = vec![0u8; t.len()];
            for j in 0..t.len() - 1 {
                if quad[j] == 0 && t[j][0] == t[j + 1][0] && t[j][2] == t[j + 1][1] { quad[j] = 1; quad[j + 1] = 2; }
            }
            for x in &m.scenery { assert!(quad[(x.far.end / 3 - 1) as usize] != 1); }
            let n = t.len() as u32;
            drop(t);
            out.push(Page { m, table, segs, first_tri: total, short, quad, tb });
            total += n;
        }));
    }
    assert_eq!((out.len(), total), (22, 8366240));
    out
}

struct View { serial: usize, t: f32, shot: bool, p: Vec3, eye: Vec3, vp: Mat4, clip: [Vec4; 4] }
fn views() -> Vec<View> {
    (0..690).map(|j| {
        let t = frame_time(j);
        let ticks = ((t + LEAD) * 120.).round() as u32;
        let s = at(ticks as f32 / 120. - LEAD);
        let (eye, vp) = camera(s, 2853. / 2007.);
        View { serial: j + 1, t, shot: PHOTOS.contains(&j.wrapping_sub(60)), p: s.p, eye, vp, clip: planes(vp) }
    }).collect()
}
fn chosen(clip: &[Vec4; 4], v: &View, t: &Tile, ratio: f32) -> bool {
    let c = t.center - v.p;
    clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
        && t.center.distance_squared(v.p + v.eye) <= (t.reach * ratio + t.radius).powi(2)
}

#[derive(Clone, Copy, Default)]
struct P2 { x: f64, y: f64, q: f64 }
#[derive(Clone, Copy)]
struct Tri { a: [P2; 3], e: [[f64; 3]; 3], ok: [bool; 3], pl: [f64; 3], qlo: f64, qhi: f64, sgn: f64 }
impl Tri {
    fn new(a: [P2; 3]) -> Self {
        let cr = |u: P2, v: P2, x: f64, y: f64| (v.x - u.x) * (y - u.y) - (v.y - u.y) * (x - u.x);
        let area = cr(a[0], a[1], a[2].x, a[2].y);
        let sgn = if area >= 0. { 1. } else { -1. };
        let mut e = [[0.; 3]; 3];
        let mut ok = [false; 3];
        for i in 0..3 {
            let (u, v) = (a[i], a[(i + 1) % 3]);
            let l = ((v.x - u.x).powi(2) + (v.y - u.y).powi(2)).sqrt();
            // A usable edge needs a meaningful direction and orientation.
            if l > 1e-7 && area.abs() > 1e-7 * l {
                let n = sgn / l;
                e[i] = [-(v.y - u.y) * n, (v.x - u.x) * n, ((v.y - u.y) * u.x - (v.x - u.x) * u.y) * n];
                ok[i] = true;
            }
        }
        let mut pl = [0., 0., 0.];
        if ok == [true; 3] {
            let (d1, d2) = (a[1].q - a[0].q, a[2].q - a[0].q);
            let (x1, y1, x2, y2) = (a[1].x - a[0].x, a[1].y - a[0].y, a[2].x - a[0].x, a[2].y - a[0].y);
            pl[0] = (d1 * y2 - d2 * y1) / area;
            pl[1] = (d2 * x1 - d1 * x2) / area;
            pl[2] = a[0].q - pl[0] * a[0].x - pl[1] * a[0].y;
        }
        let q = a.map(|p| p.q);
        Tri { a, e, ok, pl, qlo: q[0].min(q[1]).min(q[2]), qhi: q[0].max(q[1]).max(q[2]), sgn }
    }
    #[inline] fn dist(&self, i: usize, x: f64, y: f64) -> f64 {
        if self.ok[i] { self.e[i][0] * x + self.e[i][1] * y + self.e[i][2] } else { 0. }
    }
    fn solid(&self) -> bool { self.ok == [true; 3] }
    #[inline] fn q(&self, x: f64, y: f64) -> f64 { self.pl[0] * x + self.pl[1] * y + self.pl[2] }
    #[inline] fn slope(&self, d: f64) -> f64 { (self.pl[0].abs() + self.pl[1].abs()) * d }
    #[inline] fn upper(&self, x: f64, y: f64, d: f64) -> f64 {
        if self.solid() { (self.q(x, y) + self.slope(d)).clamp(self.qlo, self.qhi) } else { self.qhi }
    }
    #[inline] fn lower(&self, x: f64, y: f64, d: f64) -> f64 { (self.q(x, y) - self.slope(d)).clamp(self.qlo, self.qhi) }
    fn rect(&self, d: f64) -> [i64; 4] {
        let f = |g: fn(P2) -> f64| { let v = self.a.map(g); (v[0].min(v[1]).min(v[2]), v[0].max(v[1]).max(v[2])) };
        let ((x0, x1), (y0, y1)) = (f(|p| p.x), f(|p| p.y));
        // sample k sits at k + 0.5
        [((x0 - d - 0.5).ceil().max(0.)) as i64, ((x1 + d - 0.5).floor().min(W as f64 - 1.)) as i64,
         ((y0 - d - 0.5).ceil().max(0.)) as i64, ((y1 + d - 0.5).floor().min(H as f64 - 1.)) as i64]
    }
    // Visit each sample whose three signed distances are all >= -m.
    #[inline] fn each(&self, m: f64, mut f: impl FnMut(usize, f64, f64) -> bool) {
        let [x0, x1, y0, y1] = self.rect(m.max(0.));
        for y in y0..=y1 {
            let cy = y as f64 + 0.5;
            let (mut lo, mut hi) = (x0, x1);
            for i in 0..3 {
                if !self.ok[i] { continue }
                let [a, b, c] = self.e[i];
                let r = b * cy + c + m;
                // a*x + r >= 0, widened one sample then checked exactly
                if a > 1e-12 { lo = lo.max((-r / a - 0.5).ceil().max(-1.) as i64 - 1) }
                else if a < -1e-12 { hi = hi.min((r / -a - 0.5).floor().min(W as f64) as i64 + 1) }
            }
            for x in lo.max(x0)..=hi.min(x1) {
                let cx = x as f64 + 0.5;
                if (0..3).all(|i| !self.ok[i] || self.dist(i, cx, cy) >= -m) && !f(y as usize * W + x as usize, cx, cy) { return }
            }
        }
    }
}

struct Work { sure: Vec<f64>, best: Vec<f64>, own: Vec<u32>, class: Vec<u8>, clip: Vec<[f64; 3]> }
impl Work { fn new() -> Self { Work { sure: vec![0.; W * H], best: vec![0.; W * H], own: vec![u32::MAX; W * H], class: vec![255; 8366240], clip: vec![] } } }

fn project(c: [f64; 3]) -> P2 { let q = 1. / c[2]; P2 { x: (c[0] * q * 0.5 + 0.5) * W as f64, y: (c[1] * q * 0.5 + 0.5) * H as f64, q } }

/// Classify every submitted triangle. Uses only districts as occluders. The
/// missing terrain, base town, aircraft, trees could only hide more.
fn classify(pages: &[Page], v: &View, w: &mut Work, d: f64) {
    w.sure.fill(0.); w.best.fill(0.); w.own.fill(u32::MAX); w.class.fill(255);
    let m = v.vp.to_cols_array().map(f64::from);
    let o = v.p.to_array().map(f64::from);
    let mut kept: Vec<(u32, Tri)> = vec![];
    for p in pages {
        if !p.m.scenery.iter().any(|t| chosen(&v.clip, v, t, 1.)) { continue }
        w.clip.clear();
        w.clip.extend(p.m.vertices.iter().map(|a| {
            let c = [a.p[0] as f64 - o[0], a.p[1] as f64 - o[1], a.p[2] as f64 - o[2]];
            let r = |k: usize| m[k] * c[0] + m[4 + k] * c[1] + m[8 + k] * c[2] + m[12 + k];
            [r(0), r(1), r(3)]
        }));
        for t in p.m.scenery.iter().filter(|t| chosen(&v.clip, v, t, 1.)) {
            let mut j = (t.far.start / 3) as usize;
            let end = (t.far.end / 3) as usize;
            while j < end {
                let n = if p.quad[j] == 1 { 2 } else { 1 };
                let mut two: [Option<Tri>; 2] = [None; 2];
                for k in 0..n {
                    let id = p.first_tri as usize + j + k;
                    let c: [[f64; 3]; 3] = std::array::from_fn(|i| w.clip[p.m.indices[(j + k) * 3 + i] as usize]);
                    let pad = |c: &[f64; 3], px: f64| 2. * d / px * c[2].abs() + 1e-6 * (c[0].abs() + c[1].abs() + c[2].abs()) + 1e-3;
                    let side = |f: &dyn Fn(&[f64; 3]) -> f64| c.iter().all(|c| f(c) < 0.);
                    if side(&|c| c[2] + c[0] + pad(c, W as f64)) || side(&|c| c[2] - c[0] + pad(c, W as f64))
                        || side(&|c| c[2] + c[1] + pad(c, H as f64)) || side(&|c| c[2] - c[1] + pad(c, H as f64))
                        || side(&|c| c[2] - NEAR + 0.01) { w.class[id] = OFF; continue }
                    if c.iter().any(|c| c[2] < NEAR * 2.) { w.class[id] = NEARX; continue }
                    two[k] = Some(Tri::new(c.map(project)));
                }
                for k in 0..n {
                    let Some(s) = two[k] else { continue };
                    let id = p.first_tri + (j + k) as u32;
                    let [x0, x1, y0, y1] = s.rect(d);
                    if x0 > x1 || y0 > y1 { w.class[id as usize] = EMPTY; continue }
                    // Nominal winner: centre inside, later draw wins an exact tie.
                    if s.solid() {
                        s.each(0., |i, x, y| { let q = s.q(x, y); if q >= w.best[i] { w.best[i] = q; w.own[i] = id } true });
                    }
                    kept.push((id, s));
                    // Certain cover. The shared quad diagonal is watertight when both
                    // halves keep their winding, so samples on it need only the far one.
                    if !s.solid() { continue }
                    let mate = if n == 2 { two[1 - k] } else { None }.filter(|o| o.solid() && o.sgn == s.sgn);
                    // half 0: diagonal is edge 2. half 1: diagonal is edge 0.
                    let diag = if k == 0 { 2 } else { 0 };
                    s.each(if mate.is_some() { d } else { -d }, |i, x, y| {
                        if (0..3).any(|e| (mate.is_none() || e != diag) && s.dist(e, x, y) < d) { return true }
                        let mut q = s.lower(x, y, d);
                        if let Some(o) = mate { if s.dist(diag, x, y) < d {
                            let od = 2 - diag;
                            if (0..3).any(|e| e != od && o.dist(e, x, y) < d) { return true }
                            q = q.min(o.lower(x, y, d));
                        } }
                        if q > w.sure[i] { w.sure[i] = q }
                        true
                    });
                }
                j += n;
            }
        }
    }
    let gap = gap();
    for (id, s) in &kept {
        let (mut any, mut hid) = (false, true);
        s.each(d, |i, x, y| {
            any = true;
            // need w_near(occludee) > w_far(cover) * (1+REL) + gap
            hid = w.sure[i] > 0. && 1. / s.upper(x, y, d) > 1. / w.sure[i] * (1. + REL) + gap;
            hid
        });
        w.class[*id as usize] = if !any { EMPTY } else if hid { HID } else { OPEN };
    }
    for &id in &w.own { if id != u32::MAX {
        let c = &mut w.class[id as usize];
        assert!(gap < 0. || matches!(*c, OPEN | SEEN), "proof contradicts a nominal winner {id} {c}");
        if gap >= 0. { *c = SEEN }
    } }
}

/// Second rasteriser with other arithmetic: f32 transform in shader order,
/// 1/256 snapping, integer edges, top-left rule, f32 near/w, later tie wins.
/// Returns [covered samples, samples owned by a dead triangle, owner differs].
fn second(pages: &[Page], v: &View, w: &Work) -> [u64; 3] {
    let (mut z, mut own) = (vec![0f32; W * H], vec![u32::MAX; W * H]);
    let sel = |id: usize| w.class[id] != 255;
    for p in pages {
        let n = p.m.indices.len() / 3;
        for j in 0..n {
            let id = p.first_tri as usize + j;
            if !sel(id) { continue }
            let c: [Vec4; 3] = std::array::from_fn(|k| v.vp * (Vec3::from(p.m.vertices[p.m.indices[j * 3 + k] as usize].p) - v.p).extend(1.));
            // Clipping is not modelled, near crossings are counted separately.
            if c.iter().any(|c| c.w < NEAR as f32 * 2.) { continue }
            let q = c.map(|c| (((c.x / c.w * 0.5 + 0.5) as f64 * W as f64 * 256.).round() as i64,
                ((0.5 - c.y / c.w * 0.5) as f64 * H as f64 * 256.).round() as i64, c.z / c.w));
            let e = |a: (i64, i64, f32), b: (i64, i64, f32), x: i64, y: i64| (b.0 - a.0) as i128 * (y - a.1) as i128 - (b.1 - a.1) as i128 * (x - a.0) as i128;
            let area = e(q[0], q[1], q[2].0, q[2].1);
            if area == 0 { continue }
            let q = if area < 0 { [q[0], q[2], q[1]] } else { q };
            let area = area.abs();
            let lim = |a: i64, b: i64, c: i64, n: usize| ((a.min(b).min(c) - 128).div_euclid(256).clamp(0, n as i64), ((a.max(b).max(c) - 128).div_euclid(256) + 1).clamp(-1, n as i64 - 1));
            let (x0, x1) = lim(q[0].0, q[1].0, q[2].0, W);
            let (y0, y1) = lim(q[0].1, q[1].1, q[2].1, H);
            let top = |a: (i64, i64, f32), b: (i64, i64, f32)| (a.1 == b.1 && b.0 > a.0) || b.1 < a.1;
            let t = [top(q[1], q[2]), top(q[2], q[0]), top(q[0], q[1])];
            for y in y0..=y1 { for x in x0..=x1 {
                let (sx, sy) = (x * 256 + 128, y * 256 + 128);
                let k = [e(q[1], q[2], sx, sy), e(q[2], q[0], sx, sy), e(q[0], q[1], sx, sy)];
                if (0..3).any(|i| k[i] < 0 || k[i] == 0 && !t[i]) { continue }
                let d = ((k[0] as f64 * q[0].2 as f64 + k[1] as f64 * q[1].2 as f64 + k[2] as f64 * q[2].2 as f64) / area as f64) as f32;
                let i = (H - 1 - y as usize) * W + x as usize;
                if d >= z[i] { z[i] = d; own[i] = id as u32 }
            } }
        }
    }
    let mut r = [0; 3];
    for (i, &id) in own.iter().enumerate() { if id != u32::MAX {
        r[0] += 1; r[1] += dead(w.class[id as usize]) as u64; r[2] += (id != w.own[i]) as u64;
    } }
    r
}

fn vdraw_gone(gone: &[Range<u32>], r: &Range<u32>) -> Range<u32> {
    gone.iter().find(|g| g.start <= r.start && g.end >= r.end).map_or(0..0, |_| r.clone())
}
fn dead(c: u8) -> bool { c <= HID }
/// Reason of a whole unit. "off" means all off. Else the strongest need.
fn reason(c: &[u32; 6]) -> &'static str {
    if c[3] + c[4] + c[5] > 0 { "keep" } else if c[2] > 0 { "hidden" } else if c[1] > 0 { "empty" } else { "off" }
}
fn tally(w: &Work, lo: u32, hi: u32) -> [u32; 6] {
    let mut c = [0; 6];
    for &k in &w.class[lo as usize..hi as usize] { c[k as usize] += 1 }
    c
}
fn mirror(v: &View) -> Mat4 {
    let y = v.p.y;
    v.vp * (Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.)))
}
// Conservative box test in local f64 for a plane set, optionally swept by s.
fn box_out(planes: &[Vec4; 4], o: Vec3, b: &[f32; 6], s: [f64; 3]) -> bool {
    planes.iter().any(|p| {
        let n = [p.x, p.y, p.z].map(f64::from);
        let mut hi = p.w as f64 + 0.05;
        let mut sw = 0.;
        for k in 0..3 {
            let c = if n[k] >= 0. { b[k + 3] } else { b[k] } as f64 - o[k] as f64;
            hi += n[k] * c; sw += n[k] * s[k];
        }
        hi + f64::max(sw, 0.) < 0.
    })
}

const SUN: [(&str, [f32; 3]); 2] = [("day", [0.63, 0.92, 0.42]), ("dusk", [-0.46, 0.162, -1.])];
fn frame(pages: &[Page], v: &View, w: &mut Work, d: f64) -> (String, Vec<String>, Vec<String>, Vec<[u64; 14]>) {
    classify(pages, v, w, d);
    let gate = v219::View::new(&v.vp.to_cols_array(), &v.p.extend(0.).to_array()).unwrap();
    let msides = planes(mirror(v));
    let mut n = [0u64; 6];
    let mut g = [0u64; 4];
    let (mut draws, mut parents) = (0u64, 0u64);
    // unit counts and triangles: whole draw / tile / segment by reason
    let mut unit = BTreeMap::<(&str, &str), [u64; 2]>::new();
    let mut keep = [0u64; 8]; // dependants of main-dead segments, in triangles
    let mut dv = vec![]; let mut sv = vec![];
    let mut per = vec![[0u64; 14]; 22];
    for (pi, p) in pages.iter().enumerate() {
        let sel = |t: &Tile| chosen(&v.clip, v, t, 1.);
        // Segments V would really skip at the ends of each original draw.
        let mut gone: Vec<Range<u32>> = vec![];
        let mut tail_cols: Vec<String> = vec![];
        assert!(p.table.visit(pi + 1, &p.m.scenery, Some(&gate), sel, |_, r| {
            g[0] += 1; g[2] += (r.count / 3) as u64;
            if r.plane != 0 {
                g[1] += 1; g[3] += (r.count / 3) as u64;
                let e = r.first + r.count;
                match gone.last_mut() { Some(x) if x.end == r.first => x.end = e, _ => gone.push(r.first..e) }
            }
        }));
        // Original coalesced submissions
        let mut runs: Vec<Range<u32>> = vec![];
        for t in p.m.scenery.iter().filter(|t| sel(t)) {
            parents += 1;
            if (t.id ^ (t.id >> 3)) & 1 != 0 { keep[7] += ((t.far.end - t.far.start) / 3) as u64 }
            match runs.last_mut() { Some(r) if r.end == t.far.start => r.end = t.far.end, _ => runs.push(t.far.clone()) }
            let c = tally(w, p.first_tri + t.far.start / 3, p.first_tri + t.far.end / 3);
            let u = unit.entry(("tile", reason(&c))).or_default(); u[0] += 1; u[1] += c.iter().sum::<u32>() as u64;
        }
        for r in &runs {
            draws += 1;
            let c = tally(w, p.first_tri + r.start / 3, p.first_tri + r.end / 3);
            for k in 0..6 { n[k] += c[k] as u64; per[pi][k] += c[k] as u64 }
            let total = c.iter().sum::<u32>() as u64;
            let why = reason(&c);
            let u = unit.entry(("draw", why)).or_default(); u[0] += 1; u[1] += total;
            // Leading and trailing dead triangles, the shape V actually cut.
            let s = &w.class[(p.first_tri + r.start / 3) as usize..(p.first_tri + r.end / 3) as usize];
            let head = s.iter().take_while(|&&k| dead(k)).count();
            let tail = if head == s.len() { 0 } else { s.iter().rev().take_while(|&&k| dead(k)).count() };
            // Box-only proof, the cheap runtime form
            let boxed = p.segs.iter().filter(|s| s.lo * 3 >= r.start && s.hi * 3 <= r.end)
                .all(|s| box_out(&v.clip, v.p, &s.b, [0.; 3]));
            if boxed { assert_eq!(why, "off"); let u = unit.entry(("draw", "offbox")).or_default(); u[0] += 1; u[1] += total }
            let segs: Vec<&Seg> = p.segs.iter().filter(|s| s.lo * 3 >= r.start && s.hi * 3 <= r.end).collect();
            // Tile AABB form: no segment table needed. Judged after merging, so
            // a surviving draw keeps its exact first index and count.
            let tiled = p.m.scenery.iter().filter(|t| t.far.start >= r.start && t.far.end <= r.end)
                .all(|t| box_out(&v.clip, v.p, &p.tb[t.id], [0.; 3]));
            if tiled { assert!(why == "off") }
            let ruled = (r.start..r.end) == vdraw_gone(&gone, r);
            let mut dep = [0u64; 3];
            if why != "keep" { for s in &segs {
                for (k, (_, sun)) in SUN.iter().enumerate() {
                    let l = Vec3::from(*sun).normalize();
                    let sw = (-l * ((s.b[4] + 10.) / l.y).clamp(0., 4000.)).to_array().map(f64::from);
                    if !box_out(&v.clip, v.p, &s.b, sw) { dep[k] += (s.hi - s.lo) as u64 }
                }
                if chosen(&msides, v, &p.m.scenery[s.tile as usize], 0.18) && !box_out(&msides, v.p, &s.b, [0.; 3]) { dep[2] += (s.hi - s.lo) as u64 }
            } }
            tail_cols.push(format!("{},{},{},{},{}", tiled as u8, ruled as u8, dep[0], dep[1], dep[2]));
            dv.push(format!("{},{:.5},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}", v.serial, v.t, v.shot as u8, pi + 1, r.start, r.end, total,
                c[0], c[1], c[2], c[3], c[4], c[5], why, boxed as u8, head, tail) + "," + &tail_cols.pop().unwrap());
        }
        for s in &p.segs {
            let t = &p.m.scenery[s.tile as usize];
            let tri = (s.hi - s.lo) as u64;
            let submitted = sel(t);
            let refl = chosen(&msides, v, t, 0.18);
            if !submitted { if refl { keep[6] += tri } continue }
            let c = tally(w, p.first_tri + s.lo, p.first_tri + s.hi);
            let why = reason(&c);
            let u = unit.entry(("seg", why)).or_default(); u[0] += 1; u[1] += tri;
            let boxed = box_out(&v.clip, v.p, &s.b, [0.; 3]);
            if boxed { assert_eq!(why, "off", "box rejects a segment that the triangles keep"); let u = unit.entry(("seg", "offbox")).or_default(); u[0] += 1; u[1] += tri }
            if why == "keep" { continue }
            let q = if why == "off" { 0 } else { 1 };
            per[pi][6 + q] += tri;
            let mut dep = [false; 3];
            for (k, (_, sun)) in SUN.iter().enumerate() {
                let l = Vec3::from(*sun).normalize();
                // Shadow swept to y = -10, capped at 4 km. Reaches the main view?
                let len = ((s.b[4] + 10.) / l.y).clamp(0., 4000.);
                let sw = (-l * len).to_array().map(f64::from);
                // An "off" segment can still cast in. Occluded ones already sit inside.
                dep[k] = !box_out(&v.clip, v.p, &s.b, sw);
                if dep[k] { per[pi][8 + 2 * k + q] += tri }
            }
            dep[2] = refl && !box_out(&msides, v.p, &s.b, [0.; 3]);
            if dep[2] { per[pi][12 + q] += tri }
            keep[0] += tri;
            for k in 0..3 { keep[1 + k] += dep[k] as u64 * tri }
            keep[4] += dep.iter().any(|&x| x) as u64 * tri;
            if [211, 325, 490, 565, 610].contains(&v.serial) {
                sv.push(format!("{},{},{},{},{},{},{},{},{},{},{}", v.serial, pi + 1, s.tile, s.lo * 3, s.hi * 3, tri, why, boxed as u8, dep[0] as u8, dep[1] as u8, dep[2] as u8));
            }
        }
    }
    let u = |a, b| unit.get(&(a, b)).copied().unwrap_or_default();
    let px = w.own.iter().filter(|&&i| i != u32::MAX).count();
    let mut row = format!("{},{:.5},{},{},{},{}", v.serial, v.t, v.shot as u8, parents, draws, n.iter().sum::<u64>());
    for k in n { row += &format!(",{k}") }
    for a in ["draw", "tile", "seg"] { for b in ["off", "empty", "hidden"] { let [x, y] = u(a, b); row += &format!(",{x},{y}") } }
    let [a, b] = u("draw", "offbox"); let [c, e] = u("seg", "offbox");
    row += &format!(",{a},{b},{c},{e}");
    for k in &keep[..5] { row += &format!(",{k}") }
    row += &format!(",{},{},{px},{},{},{},{}", keep[6], keep[7], g[0], g[1], g[2], g[3]);
    (row, dv, sv, per)
}

// ---- Dependency probe: rays from real CPU samples, not shader output. ----
struct Caster { page: usize, lo: u32, hi: u32, b: [f32; 6] }
fn slab(b: &[f32; 6], o: [f64; 3], inv: [f64; 3], tmax: f64) -> bool {
    let (mut a, mut z) = (0f64, tmax);
    for k in 0..3 {
        let (p, q) = ((b[k] as f64 - 0.001 - o[k]) * inv[k], (b[k + 3] as f64 + 0.001 - o[k]) * inv[k]);
        a = a.max(p.min(q)); z = z.min(p.max(q));
    }
    a <= z
}
fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] { [a[0] - b[0], a[1] - b[1], a[2] - b[2]] }
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
fn unitv(a: [f64; 3]) -> [f64; 3] { let l = dot(a, a).sqrt(); [a[0] / l, a[1] / l, a[2] / l] }
fn pos(p: &Page, i: usize) -> [f64; 3] { p.m.vertices[p.m.indices[i] as usize].p.map(f64::from) }
fn hit(p: &Page, j: usize, o: [f64; 3], d: [f64; 3]) -> Option<f64> {
    let a = pos(p, j * 3); let e1 = sub(pos(p, j * 3 + 1), a); let e2 = sub(pos(p, j * 3 + 2), a);
    let h = cross(d, e2); let det = dot(e1, h);
    if det.abs() < 1e-14 { return None }
    let s = sub(o, a); let u = dot(s, h) / det; if !(0. ..=1.).contains(&u) { return None }
    let q = cross(s, e1); let v = dot(d, q) / det; if v < 0. || u + v > 1. { return None }
    Some(dot(e2, q) / det)
}
// First hit overall and first hit when only main-kept triangles remain.
fn trace(pages: &[Page], cs: &[Caster], w: &Work, o: [f64; 3], d: [f64; 3], tmin: f64, tmax: f64) -> (Option<(f64, u8)>, Option<f64>) {
    let inv = d.map(|x| 1. / if x.abs() < 1e-12 { 1e-12 } else { x });
    let (mut all, mut left): (Option<(f64, u8)>, Option<f64>) = (None, None);
    for c in cs {
        if !slab(&c.b, o, inv, left.unwrap_or(tmax)) { continue }
        let p = &pages[c.page];
        for j in c.lo..c.hi { if let Some(t) = hit(p, j as usize, o, d) { if t > tmin && t < tmax {
            let k = w.class[(p.first_tri + j) as usize];
            if all.is_none_or(|x| t < x.0) { all = Some((t, k)) }
            if k != 255 && !dead(k) && left.is_none_or(|x| t < x) { left = Some(t) }
        } } }
    }
    (all, left)
}
fn probe(pages: &[Page], v: &View, w: &Work, step: usize) -> Vec<String> {
    let cs: Vec<Caster> = pages.iter().enumerate().flat_map(|(i, p)| p.segs.iter().map(move |s| Caster { page: i, lo: s.lo, hi: s.hi, b: s.b })).collect();
    let inv = { let m = v.vp.as_dmat4_compat(); m };
    let o = (v.p + v.eye).to_array().map(f64::from);
    // [rays, hits, first hit is main-dead submitted, first hit in unsubmitted tile, result changes if both are removed]
    let mut st = BTreeMap::<&str, [u64; 5]>::new();
    let mut add = |k: &'static str, r: (Option<(f64, u8)>, Option<f64>), any: bool| {
        let s = st.entry(k).or_default(); s[0] += 1;
        if let Some((t, c)) = r.0 {
            s[1] += 1; if c == 255 { s[3] += 1 } else if dead(c) { s[2] += 1 }
            let same = if any { r.1.is_some() } else { r.1.is_some_and(|x| (x - t).abs() < 1e-6 * t.max(1.)) };
            if !same { s[4] += 1 }
        }
    };
    for y in (step / 2..H).step_by(step) { for x in (step / 2..W).step_by(step) {
        let (nx, ny) = ((x as f64 + 0.5) / W as f64 * 2. - 1., (y as f64 + 0.5) / H as f64 * 2. - 1.);
        let far = inv(nx, ny);
        let dir = unitv(far);
        let id = w.own[y * W + x];
        if id == u32::MAX {
            // Sea-plane proxy only. Terrain is absent, so this may be land.
            if dir[1] < -1e-4 {
                let t = -o[1] / dir[1];
                if t < 20000. { add("sea_proxy_mirror", trace(pages, &cs, w, [o[0] + dir[0] * t, 0.02, o[2] + dir[2] * t], [dir[0], -dir[1], dir[2]], 0.05, 20000.), false) }
            }
            continue;
        }
        let pi = pages.partition_point(|p| p.first_tri <= id) - 1;
        let p = &pages[pi]; let j = (id - p.first_tri) as usize;
        let Some(t) = hit(p, j, o, dir) else { continue };
        let a = pos(p, j * 3);
        let mut n = unitv(cross(sub(pos(p, j * 3 + 1), a), sub(pos(p, j * 3 + 2), a)));
        if dot(n, dir) > 0. { n = n.map(|x| -x) }
        let at: [f64; 3] = std::array::from_fn(|k| o[k] + dir[k] * t + n[k] * 0.05);
        for (k, (name, sun)) in SUN.iter().enumerate() {
            let l = unitv(sun.map(f64::from));
            if dot(n, l) > 0. { add(if k == 0 { "shadow_day" } else { "shadow_dusk" }, trace(pages, &cs, w, at, l, 0.05, 8000.), true) }
        }
        let mat = p.m.vertices[p.m.indices[j * 3] as usize].paint[3] as i32;
        let r: [f64; 3] = std::array::from_fn(|k| dir[k] - 2. * dot(dir, n) * n[k]);
        if matches!(mat, 32 | 37 | 63) { add("glass_reflection", trace(pages, &cs, w, at, r, 0.05, 20000.), false) }
        if mat == 31 { add("city_water_reflection", trace(pages, &cs, w, at, r, 0.05, 20000.), false) }
    } }
    st.into_iter().map(|(k, s)| format!("{},{},{k},{},{},{},{},{}", v.serial, step, s[0], s[1], s[2], s[3], s[4])).collect()
}
trait Compat { fn as_dmat4_compat(&self) -> Box<dyn Fn(f64, f64) -> [f64; 3]>; }
impl Compat for Mat4 {
    // Ray direction from rows of vp: solve row_x - nx*row_w = 0, row_y - ny*row_w = 0.
    fn as_dmat4_compat(&self) -> Box<dyn Fn(f64, f64) -> [f64; 3]> {
        let m = self.to_cols_array().map(f64::from);
        let row = move |r: usize| [m[r], m[4 + r], m[8 + r]];
        Box::new(move |nx, ny| {
            let w = row(3);
            let a: [f64; 3] = std::array::from_fn(|k| row(0)[k] - nx * w[k]);
            let b: [f64; 3] = std::array::from_fn(|k| row(1)[k] - ny * w[k]);
            let d = cross(a, b);
            if dot(d, w) < 0. { d.map(|x| -x) } else { d }
        })
    }
}

fn selftest() {
    let d = 1. / 64.;
    let mk = |a: [[f64; 3]; 3]| Tri::new(a.map(|p| P2 { x: p[0], y: p[1], q: p[2] }));
    // Sample exactly on an edge is neither certain cover nor provably missed.
    let t = mk([[0.5, 0.5, 1.], [4.5, 0.5, 1.], [0.5, 4.5, 1.]]);
    let mut n = 0; t.each(-d, |_, _, _| { n += 1; true }); assert_eq!(n, 3);
    let mut n = 0; t.each(d, |_, _, _| { n += 1; true }); assert_eq!(n, 15);
    // Reverse winding gives the same sets.
    let r = mk([[0.5, 4.5, 1.], [4.5, 0.5, 1.], [0.5, 0.5, 1.]]);
    let mut n = 0; r.each(-d, |_, _, _| { n += 1; true }); assert_eq!(n, 3);
    // Sub-pixel miss versus a sliver beside a sample.
    let s = mk([[0.6, 0.6, 1.], [0.9, 0.6, 1.], [0.6, 0.9, 1.]]);
    let [x0, x1, y0, y1] = s.rect(d); assert!(x0 > x1 || y0 > y1);
    let s = mk([[0.51, 0.51, 1.], [0.9, 0.6, 1.], [0.6, 0.9, 1.]]);
    let mut n = 0; s.each(d, |_, _, _| { n += 1; true }); assert_eq!(n, 1);
    // Zero-area input stays a candidate, never cover.
    let z = mk([[0.5, 0.5, 1.], [3.5, 0.5, 1.], [2.5, 0.5, 1.]]);
    assert!(!z.solid()); let mut n = 0; z.each(d, |_, _, _| { n += 1; true }); assert_eq!(n, 4);
    // 1/w bounds bracket the vertices.
    let g = mk([[0., 0., 1.], [10., 0., 2.], [0., 10., 3.]]);
    assert!(g.upper(5., 5., d) >= g.q(5., 5.) && g.lower(5., 5., d) <= g.q(5., 5.) && g.upper(10., 0., 1.) <= 3.);
    println!("selftest ok");
}

fn main() {
    selftest();
    let args: Vec<String> = std::env::args().collect();
    let tag = &args[1];
    let d = slack();
    let pick: Option<Vec<usize>> = args.get(2).map(|s| s.split(',').map(|x| x.parse().unwrap()).collect());
    let step: usize = args.get(3).map_or(0, |s| s.parse().unwrap());
    let t0 = std::time::Instant::now();
    let pages = load();
    println!("loaded 22 pages, {} segments, {:.1}s", pages.iter().map(|p| p.segs.len()).sum::<usize>(), t0.elapsed().as_secs_f32());
    let vs: Vec<View> = views().into_iter().filter(|v| pick.as_ref().is_none_or(|p| p.contains(&v.serial))).collect();
    let next = AtomicUsize::new(0);
    let out = Mutex::new(BTreeMap::new());
    let chk = Mutex::new(BTreeMap::<usize, [u64; 3]>::new());
    std::thread::scope(|s| for _ in 0..std::env::var("JOBS").map_or(6, |s| s.parse().unwrap()) { s.spawn(|| {
        let mut w = Work::new();
        loop {
            let i = next.fetch_add(1, Ordering::Relaxed);
            let Some(v) = vs.get(i) else { break };
            let r = frame(&pages, v, &mut w, d);
            let q = if step > 0 { probe(&pages, v, &w, step) } else { vec![] };
            if std::env::var_os("SECOND").is_some() {
                let k = second(&pages, v, &w);
                chk.lock().unwrap().insert(v.serial, k);
            }
            out.lock().unwrap().insert(v.serial, (r, q));
        }
    }); });
    let open = |n: &str, h: &str| { let mut f = BufWriter::new(File::create(format!("{n}-{tag}.csv")).unwrap()); writeln!(f, "{h}").unwrap(); f };
    let chk = chk.into_inner().unwrap();
    if !chk.is_empty() {
        let mut c = open("second", "serial,covered,owned_by_dead,owner_differs");
        let mut sum = [0; 3];
        for (k, x) in &chk { writeln!(c, "{k},{},{},{}", x[0], x[1], x[2]).unwrap(); for i in 0..3 { sum[i] += x[i] } }
        println!("second raster: {} views, covered {}, owned by dead {}, owner differs {}", chk.len(), sum[0], sum[1], sum[2]);
    }
    let mut f = open("frames", "serial,t,shot,parents,draws,tris,off,empty,hidden,open,seen,near,draw_off,draw_off_t,draw_empty,draw_empty_t,draw_hidden,draw_hidden_t,tile_off,tile_off_t,tile_empty,tile_empty_t,tile_hidden,tile_hidden_t,seg_off,seg_off_t,seg_empty,seg_empty_t,seg_hidden,seg_hidden_t,draw_offbox,draw_offbox_t,seg_offbox,seg_offbox_t,dead_seg_t,dead_shadow_day_t,dead_shadow_dusk_t,dead_mirror_t,dead_any_t,mirror_only_t,h231_removed_t,city_px,vo_batches,vo_candidates,vo_tris,vo_candidate_tris");
    let mut dr = open("draws", "serial,t,shot,page,first,end,tris,off,empty,hidden,open,seen,near,reason,box_off,head_dead,tail_dead,tilebox_off,v_rule,dep_day,dep_dusk,dep_mirror");
    let mut sg = open("segments", "serial,page,tile,first,end,tris,reason,box_off,shadow_day,shadow_dusk,planar_mirror");
    let mut pg = open("pages", "serial,page,off,empty,hidden,open,seen,near,dead_off_seg,dead_hidden_seg,day_off,day_hidden,dusk_off,dusk_hidden,mirror_off,mirror_hidden");
    let mut pb = (step > 0).then(|| open("probe", "serial,step,ray,rays,hits,first_hit_main_dead,first_hit_unsubmitted,changed_if_removed"));
    for (serial, ((row, a, b, per), q)) in out.into_inner().unwrap() {
        writeln!(f, "{row}").unwrap();
        for x in a { writeln!(dr, "{x}").unwrap() }
        for x in b { writeln!(sg, "{x}").unwrap() }
        for (i, c) in per.iter().enumerate() { if c.iter().any(|&x| x > 0) { writeln!(pg, "{serial},{},{}", i + 1, c.map(|x| x.to_string()).join(",")).unwrap() } }
        if let Some(pb) = &mut pb { for x in q { writeln!(pb, "{x}").unwrap() } }
    }
    println!("{} views, slack {d}, {:.1}s", vs.len(), t0.elapsed().as_secs_f32());
}
