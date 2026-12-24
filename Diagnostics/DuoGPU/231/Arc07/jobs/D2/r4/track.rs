//! D2 r4 · facade candidate under each differing pixel, its world point, and
//! where that point lands in every other frame. CPU projection, no GPU identity.
#![allow(dead_code, unused_variables, unused_imports)]
include!("../half/shared.rs");
use std::{collections::BTreeMap, fs::File, io::{BufWriter, Write}, sync::{atomic::{AtomicUsize, Ordering}, Mutex}};
struct Page { m: Mesh, first: u32, tag: Vec<u8> }
fn load() -> Vec<Page> {
    let mut out: Vec<Page> = vec![]; let mut n = 0;
    for pack in PACKS { append_city(&mut Mesh::default(), true, &std::fs::read(pack).unwrap(), Some(&mut |m: Mesh| {
        let tag = m.indices.chunks_exact(3).map(|t| m.vertices[t[0] as usize].paint[3] as u8).collect(); let k = m.indices.len() as u32 / 3; out.push(Page { m, first: n, tag }); n += k; })) }
    assert_eq!((out.len(), n), (22, 8366240)); out
}
const NONE: u32 = u32::MAX;
type V3 = [f64; 3];
struct Map { own: Vec<u32>, z: Vec<f64>, n: Vec<u8> }
fn matrix(v: &View) -> [f64; 16] { v.vp.to_cols_array().map(f64::from) }
fn clip(m: &[f64; 16], o: V3, p: V3) -> V3 { let c: V3 = std::array::from_fn(|k| p[k] - o[k]); let r = |k: usize| m[k] * c[0] + m[4 + k] * c[1] + m[8 + k] * c[2] + m[12 + k]; [r(0), r(1), r(3)] }
fn org(v: &View) -> V3 { v.p.to_array().map(f64::from) }
/// Nearest facade per pixel centre, equal depth goes to the later triangle.
fn raster(pages: &[Page], v: &View) -> Map {
    let mut a = Map { own: vec![NONE; W * H], z: vec![0.; W * H], n: vec![0; W * H] }; let (m, o) = (matrix(v), org(v));
    for p in pages { for t in p.m.scenery.iter().filter(|t| chosen(&v.clip, v, t, 1.)) { for j in t.far.start as usize / 3..t.far.end as usize / 3 {
        let c: [V3; 3] = std::array::from_fn(|i| clip(&m, o, p.m.vertices[p.m.indices[j * 3 + i] as usize].p.map(f64::from)));
        let all = |f: &dyn Fn(&V3) -> f64| c.iter().all(|c| f(c) < 0.);
        if all(&|c| c[2] + c[0]) || all(&|c| c[2] - c[0]) || all(&|c| c[2] + c[1]) || all(&|c| c[2] - c[1]) || c.iter().any(|c| c[2] < NEAR * 2.) { continue }
        let s = Tri::new(c.map(|c| { let p = project(c); P2 { y: H as f64 - p.y, ..p } }));
        if s.solid() { s.each(0., |i, x, y| { let q = s.q(x, y); a.n[i] = a.n[i].saturating_add(1); if q >= a.z[i] { a.z[i] = q; a.own[i] = p.first + j as u32 } true }) }
    } } } a
}
/// World point at pixel centre from interpolated 1/w: solve the clip rows.
fn world(v: &View, x: usize, y: usize, q: f64) -> V3 {
    let m = matrix(v); let w = 1. / q; let (nx, ny) = ((x as f64 + 0.5) / W as f64 * 2. - 1., 1. - (y as f64 + 0.5) / H as f64 * 2.);
    let r = |k: usize| [m[k], m[4 + k], m[8 + k]]; let (a, b, c) = (r(0), r(1), r(3)); let d = [nx * w - m[12], ny * w - m[13], w - m[15]];
    let x3 = |a: V3, b: V3| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; let dt = |a: V3, b: V3| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let (bc, ca, ab) = (x3(b, c), x3(c, a), x3(a, b)); let k = dt(a, bc); let o = org(v); std::array::from_fn(|i| o[i] + (d[0] * bc[i] + d[1] * ca[i] + d[2] * ab[i]) / k)
}
fn land(v: &View, p: V3) -> Option<(f64, f64, f64)> { let c = clip(&matrix(v), org(v), p); if c[2] < NEAR { return None } let x = (c[0] / c[2] * 0.5 + 0.5) * W as f64; let y = (0.5 - c[1] / c[2] * 0.5) * H as f64; (x >= 0. && y >= 0. && x < W as f64 && y < H as f64).then_some((x, y, c[2])) }
fn file(n: &str, h: &str) -> BufWriter<File> { let mut f = BufWriter::new(File::create(n).unwrap()); writeln!(f, "{h}").unwrap(); f }
fn main() {
    let t0 = std::time::Instant::now(); let pages = load();
    let vs: Vec<View> = views().into_iter().filter(|v| (289..=348).contains(&v.serial) || (520..=579).contains(&v.serial) || [211, 490, 610].contains(&v.serial)).collect(); assert_eq!(vs.len(), 123);
    // targets.txt: serial x y [wx wy wz] . World given only for terrain solved by D1.
    let pts: Vec<(usize, usize, usize, Option<V3>)> = std::fs::read_to_string("targets.txt").unwrap().lines().map(|l| { let f: Vec<f64> = l.split(' ').map(|x| x.parse().unwrap()).collect(); (f[0] as usize, f[1] as usize, f[2] as usize, (f.len() == 6).then(|| [f[3], f[4], f[5]])) }).collect();
    let next = AtomicUsize::new(0); let maps = Mutex::new(BTreeMap::<usize, Map>::new());
    std::thread::scope(|s| for _ in 0..8 { s.spawn(|| loop { let i = next.fetch_add(1, Ordering::Relaxed); if i >= vs.len() { break } let m = raster(&pages, &vs[i]); maps.lock().unwrap().insert(vs[i].serial, m); }); });
    let maps = maps.into_inner().unwrap(); let at = |s: usize| vs.iter().find(|v| v.serial == s).unwrap();
    let who = |id: u32| { let p = pages.partition_point(|p| p.first <= id) - 1; (p + 1, (id - pages[p].first) * 3, pages[p].tag[(id - pages[p].first) as usize]) };
    let mut f = file("surface.csv", "serial,x,y,source,page,first,tag,view_w,facade_layers,wx,wy,wz"); let mut g = file("trajectory.csv", "serial,x,y,to_serial,px,py,point_w,facade_at_landing,same_triangle,same_tag,visible_as_facade");
    let mut src: Vec<(usize, usize, usize, V3)> = vec![];
    for &(s, x, y, w) in &pts { let v = at(s); let m = &maps[&s]; let i = y * W + x;
        let (p, own) = match w { Some(p) => (p, NONE), None if m.own[i] == NONE => { writeln!(f, "{s},{x},{y},uncovered,,,,,{},,,", m.n[i]).unwrap(); continue } None => (world(v, x, y, m.z[i]), m.own[i]) };
        let l = land(v, p).unwrap(); assert!((l.0 - x as f64 - 0.5).abs() < 0.02 + 0.6 * w.is_some() as u8 as f64 && (l.1 - y as f64 - 0.5).abs() < 0.02 + 0.6 * w.is_some() as u8 as f64, "{s} {x} {y} {l:?}");
        if own == NONE { writeln!(f, "{s},{x},{y},terrain_from_D1,,,,{:.4},{},{},{},{}", l.2, m.n[i], p[0], p[1], p[2]).unwrap() } else { let q = who(own); writeln!(f, "{s},{x},{y},facade,{},{},{},{:.4},{},{:.4},{:.4},{:.4}", q.0, q.1, q.2, 1. / m.z[i], m.n[i], p[0], p[1], p[2]).unwrap() }
        src.push((s, x, y, p));
        for t in &vs { if let Some((a, b, w)) = land(t, p) { let k = &maps[&t.serial]; let i = b as usize * W + a as usize; let o = k.own[i];
            let same = own != NONE && o == own; let st = own != NONE && o != NONE && who(o).2 == who(own).2; let vis = if own == NONE { o == NONE || 1. / k.z[i] > w } else { same || o != NONE && st && (1. / k.z[i] - w).abs() < 0.5 };
            writeln!(g, "{s},{x},{y},{},{a:.3},{b:.3},{w:.3},{},{},{},{}", t.serial, if o == NONE { String::new() } else { let q = who(o); format!("{}/{}/{}", q.0, q.1, q.2) }, same as u8, st as u8, vis as u8).unwrap() } } }
    // Null: random facade pixels of the source frame, nearest landing distance to the target frame's points.
    let mut h = file("null.csv", "from,to,points_from,points_to,closest_px,closest_from,closest_to,random_share_at_least_as_close,random_landed"); let fs: std::collections::BTreeSet<usize> = pts.iter().map(|p| p.0).collect(); let mut seed = 20261221u64;
    for &a in &fs { for &b in &fs { if a == b || (a < 400) != (b < 400) { continue } let ta: Vec<_> = pts.iter().filter(|p| p.0 == b).collect(); let (va, vb) = (at(a), at(b)); let m = &maps[&a];
        let near = |p: V3| land(vb, p).map(|l| ta.iter().map(|t| ((l.0 - t.1 as f64 - 0.5).hypot(l.1 - t.2 as f64 - 0.5), (t.1, t.2))).min_by(|x, y| x.0.total_cmp(&y.0)).unwrap());
        let sa: Vec<_> = src.iter().filter(|p| p.0 == a).collect(); let Some(best) = sa.iter().filter_map(|p| near(p.3).map(|d| (d, (p.1, p.2)))).min_by(|x, y| x.0.0.total_cmp(&y.0.0)) else { continue };
        let (mut n, mut c) = (0, 0); while n < 20000 { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); let i = (seed >> 33) as usize % (W * H); if m.own[i] == NONE { continue } n += 1; if near(world(va, i % W, i / W, m.z[i])).is_some_and(|d| d.0 <= best.0.0) { c += 1 } }
        writeln!(h, "{a},{b},{},{},{:.2},{}:{},{}:{},{:.5},{n}", sa.len(), ta.len(), best.0.0, best.1.0, best.1.1, best.0.1.0, best.0.1.1, c as f64 / n as f64).unwrap() } }
    // Area denominators, facade tags per frame.
    let mut r = file("area.csv", "serial,tag,px"); for (s, m) in &maps { let mut c = BTreeMap::<i32, u64>::new(); for &o in &m.own { *c.entry(if o == NONE { -1 } else { who(o).2 as i32 }).or_default() += 1 } for (t, n) in c { writeln!(r, "{s},{t},{n}").unwrap() } }
    // Share of pixels with facade glass within r px: denominators for "an event touches glass".
    let mut d = file("glass_near.csv", "serial,radius_px,px"); let glass = |o: u32| o != NONE && matches!(who(o).2, 32 | 37 | 63);
    let gl = Mutex::new(BTreeMap::new()); let ks: Vec<usize> = maps.keys().copied().collect(); let next = AtomicUsize::new(0);
    std::thread::scope(|sc| for _ in 0..8 { sc.spawn(|| loop { let k = next.fetch_add(1, Ordering::Relaxed); if k >= ks.len() { break } let m = &maps[&ks[k]];
        let mut sum = vec![0i32; (W + 1) * (H + 1)]; for y in 0..H { let mut run = 0; for x in 0..W { run += glass(m.own[y * W + x]) as i32; sum[(y + 1) * (W + 1) + x + 1] = sum[y * (W + 1) + x + 1] + run } }
        let c: Vec<usize> = [0usize, 1, 4].iter().map(|&r| (0..H).map(|y| (0..W).filter(|&x| { let (a, b, c, e) = (x.saturating_sub(r), (x + r + 1).min(W), y.saturating_sub(r), (y + r + 1).min(H)); sum[e * (W + 1) + b] - sum[c * (W + 1) + b] - sum[e * (W + 1) + a] + sum[c * (W + 1) + a] > 0 }).count()).sum()).collect(); gl.lock().unwrap().insert(ks[k], c); }); });
    for (s, c) in gl.into_inner().unwrap() { for (r, n) in [0, 1, 4].iter().zip(c) { writeln!(d, "{s},{r},{n}").unwrap() } }
    // Conditional null for world clustering: same frame, same candidate group, random pixel. Group 1 = glass, 0 = other facade.
    let mut q = file("null_world.csv", "serial,glass,draw,wx,wy,wz"); for &s in &fs { let (m, v) = (&maps[&s], at(s)); let pool: [Vec<usize>; 2] = { let mut p = [vec![], vec![]]; for i in 0..W * H { if m.own[i] != NONE { p[glass(m.own[i]) as usize].push(i) } } p };
        for g in 0..2 { if pool[g].is_empty() { continue } for k in 0..4000 { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); let i = pool[g][(seed >> 33) as usize % pool[g].len()]; let p = world(v, i % W, i / W, m.z[i]); writeln!(q, "{s},{g},{k},{:.2},{:.2},{:.2}", p[0], p[1], p[2]).unwrap() } } }
    println!("{} targets, {} with a world point, {:.1}s", pts.len(), src.len(), t0.elapsed().as_secs_f32());
}
