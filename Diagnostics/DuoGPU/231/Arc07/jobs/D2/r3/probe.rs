//! D2 r3 · what the W0 draws touch. CPU geometry only. Main raster, planar
//! mirror stand-in, geometric rays, and the plan at the recorded device rows.
#![allow(dead_code, unused_variables, unused_imports)]
include!("../half/shared.rs");
include!("../half/mask.rs");
include!("../r2/w0.rs");
use std::{collections::{BTreeMap, HashSet}, fs::File, io::{BufWriter, Write}, sync::{atomic::{AtomicUsize, Ordering}, Mutex}};
struct Page { m: Mesh, first: u32, up: Upload, b: Bounds, tag: Vec<u8> }
fn load() -> Vec<Page> {
    let mut out: Vec<Page> = vec![]; let mut total = 0;
    for pack in PACKS { append_city(&mut Mesh::default(), true, &std::fs::read(pack).unwrap(), Some(&mut |m: Mesh| {
        let w = if m.vertices.len() <= 65536 { 2 } else { 4 };
        let up = Upload { generation: out.len() as u64 + 1, vertex: (1, 1), index: (1, 1), width: w, len: m.indices.len() as u32, facade: true };
        let b = Bounds::build(up, &m.scenery, |i| m.indices[i as usize], |v| m.vertices[v as usize].p).unwrap();
        let tag = m.indices.chunks_exact(3).map(|t| m.vertices[t[0] as usize].paint[3] as u8).collect();
        let n = m.indices.len() as u32 / 3; out.push(Page { m, first: total, up, b, tag }); total += n;
    })) }
    assert_eq!((out.len(), total), (22, 8366240)); out
}
const ON: Scope = Scope { enabled: true, flight_main: true, hardware: true, other_experiment: false };
fn plan_of(pages: &[Page], v: &View) -> Vec<Draw> {
    let mut o = vec![];
    plan(ON, Sides::new(&v.vp.to_cols_array(), &v.p.extend(0.).to_array()), 22, pages.iter().map(|p| (&p.m.scenery[..], Some(&p.b), p.up)), |t| chosen(&v.clip, v, t, 1.), &mut o).unwrap(); o
}
const NONE: u32 = u32::MAX;
struct Arm { z: Vec<f64>, own: Vec<u32>, hits: u64, ties: u64 }
impl Arm {
    fn new() -> Self { Arm { z: vec![0.; W * H], own: vec![NONE; W * H], hits: 0, ties: 0 } }
    fn clear(&mut self) { self.z.fill(0.); self.own.fill(NONE); self.hits = 0; self.ties = 0 }
    #[inline] fn put(&mut self, i: usize, q: f64, id: u32) { self.hits += 1; if q >= self.z[i] { self.ties += (q == self.z[i] && self.own[i] != NONE) as u64; self.z[i] = q; self.own[i] = id } }
}
/// alt=false: f64 inclusive edges and 1/w. alt=true: shader-order f32, 1/256
/// grid, top-left rule and f32 depth. `f` gets every covered sample in order.
fn raster(p: &Page, r: Range<u32>, vp: Mat4, origin: Vec3, alt: bool, mut f: impl FnMut(usize, f64, u32)) -> u64 {
    let m = vp.to_cols_array().map(f64::from); let o = origin.to_array().map(f64::from); let mut near = 0;
    for j in r.start as usize / 3..r.end as usize / 3 {
        let id = p.first + j as u32;
        let c: [[f64; 3]; 3] = std::array::from_fn(|i| {
            let x = p.m.vertices[p.m.indices[j * 3 + i] as usize].p;
            if alt { let c = vp * (Vec3::from(x) - origin).extend(1.); return [c.x as f64, c.y as f64, c.w as f64] }
            let c: [f64; 3] = std::array::from_fn(|k| x[k] as f64 - o[k]);
            let r = |k: usize| m[k] * c[0] + m[4 + k] * c[1] + m[8 + k] * c[2] + m[12 + k]; [r(0), r(1), r(3)] });
        let all = |f: &dyn Fn(&[f64; 3]) -> f64| c.iter().all(|c| f(c) < 0.);
        if all(&|c| c[2] + c[0]) || all(&|c| c[2] - c[0]) || all(&|c| c[2] + c[1]) || all(&|c| c[2] - c[1]) || all(&|c| c[2] - NEAR) { continue }
        if c.iter().any(|c| c[2] < NEAR * 2.) { near += 1; continue }
        if !alt {
            let s = Tri::new(c.map(|c| { let p = project(c); P2 { y: H as f64 - p.y, ..p } }));
            if s.solid() { s.each(0., |i, x, y| { f(i, s.q(x, y), id); true }) }
            continue
        }
        type Q = (i64, i64, f32);
        let q = c.map(|c| { let (x, y, w) = (c[0] as f32, c[1] as f32, c[2] as f32); (((x / w * 0.5 + 0.5) as f64 * W as f64 * 256.).round() as i64, ((0.5 - y / w * 0.5) as f64 * H as f64 * 256.).round() as i64, 0.55f32 / w) });
        let e = |a: Q, b: Q, x: i64, y: i64| (b.0 - a.0) as i128 * (y - a.1) as i128 - (b.1 - a.1) as i128 * (x - a.0) as i128;
        let ar = e(q[0], q[1], q[2].0, q[2].1); if ar == 0 { continue }
        let q = if ar < 0 { [q[0], q[2], q[1]] } else { q };
        let lim = |a: i64, b: i64, c: i64, n: i64| ((a.min(b).min(c) - 128).div_euclid(256).max(0), ((a.max(b).max(c) - 128).div_euclid(256) + 1).min(n - 1));
        let (x0, x1) = lim(q[0].0, q[1].0, q[2].0, W as i64); let (y0, y1) = lim(q[0].1, q[1].1, q[2].1, H as i64);
        let top = |a: Q, b: Q| (a.1 == b.1 && b.0 > a.0) || b.1 < a.1; let t = [top(q[1], q[2]), top(q[2], q[0]), top(q[0], q[1])];
        for y in y0..=y1 { for x in x0..=x1 {
            let (sx, sy) = (x * 256 + 128, y * 256 + 128); let k = [e(q[1], q[2], sx, sy), e(q[2], q[0], sx, sy), e(q[0], q[1], sx, sy)];
            if (0..3).any(|i| k[i] < 0 || k[i] == 0 && !t[i]) { continue }
            f(y as usize * W + x as usize, ((0..3).map(|i| k[i] as f64 * q[i].2 as f64).sum::<f64>() / ar.abs() as f64) as f32 as f64, id);
        } }
    }
    near
}
type V3 = [f64; 3];
fn sub(a: V3, b: V3) -> V3 { std::array::from_fn(|k| a[k] - b[k]) }
fn dot(a: V3, b: V3) -> f64 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
fn cross(a: V3, b: V3) -> V3 { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
fn norm(a: V3) -> V3 { let l = dot(a, a).sqrt(); a.map(|x| x / l) }
fn pos(p: &Page, i: usize) -> V3 { p.m.vertices[p.m.indices[i] as usize].p.map(f64::from) }
fn hit(p: &Page, j: usize, o: V3, d: V3) -> Option<f64> {
    let a = pos(p, j * 3); let (e1, e2) = (sub(pos(p, j * 3 + 1), a), sub(pos(p, j * 3 + 2), a)); let h = cross(d, e2); let det = dot(e1, h); if det.abs() < 1e-14 { return None }
    let s = sub(o, a); let u = dot(s, h) / det; if !(0. ..=1.).contains(&u) { return None } let q = cross(s, e1); let v = dot(d, q) / det; if v < 0. || u + v > 1. { return None } Some(dot(e2, q) / det)
}
struct Chunk { page: usize, lo: u32, hi: u32, b: [f32; 6] }
fn chunks(pages: &[Page]) -> Vec<Chunk> {
    let mut o = vec![];
    for (i, p) in pages.iter().enumerate() { for t in &p.m.scenery { let (mut a, e) = (t.far.start / 3, t.far.end / 3); while a < e { let z = (a + 128).min(e);
        let mut b = [f32::MAX, f32::MAX, f32::MAX, f32::MIN, f32::MIN, f32::MIN];
        for &k in &p.m.indices[a as usize * 3..z as usize * 3] { let q = p.m.vertices[k as usize].p; for c in 0..3 { b[c] = b[c].min(q[c]); b[c + 3] = b[c + 3].max(q[c]) } }
        o.push(Chunk { page: i, lo: a, hi: z, b }); a = z } } } o
}
/// Nearest hit over the listed chunks, below `cap`.
fn trace<'a>(pages: &[Page], cs: impl Iterator<Item = &'a Chunk>, o: V3, d: V3, cap: f64) -> Option<f64> {
    let inv = d.map(|x| 1. / if x.abs() < 1e-12 { 1e-12 } else { x }); let mut best = cap; let mut any = false;
    for c in cs { let (mut a, mut z) = (0.05f64, best);
        for k in 0..3 { let (p, q) = ((c.b[k] as f64 - 0.001 - o[k]) * inv[k], (c.b[k + 3] as f64 + 0.001 - o[k]) * inv[k]); a = a.max(p.min(q)); z = z.min(p.max(q)) }
        if a > z { continue }
        for j in c.lo..c.hi { if let Some(t) = hit(&pages[c.page], j as usize, o, d) { if t > 0.05 && t < best { best = t; any = true } } } }
    any.then_some(best)
}
const KIND: [&str; 5] = ["shadow_day", "shadow_dusk", "glass_reflection", "facade_reflection_any_material", "sea_plane_proxy"];
/// Counterfactual only: rays whose answer needs a W0 draw if RT also lost it.
fn rays(pages: &[Page], cs: &[Chunk], v: &View, own: &[u32], gone: &[Draw], px: impl Iterator<Item = (usize, usize)>) -> [[u64; 3]; 5] {
    let in_gone = |c: &Chunk| gone.iter().any(|d| d.page == c.page + 1 && c.lo * 3 >= d.ix.start && c.hi * 3 <= d.ix.end);
    let (a, b): (Vec<&Chunk>, Vec<&Chunk>) = cs.iter().partition(|c| in_gone(c));
    let mut st = [[0u64; 3]; 5]; let o = (v.p + v.eye).to_array().map(f64::from); let m = v.vp.to_cols_array().map(f64::from); let row = |r: usize| [m[r], m[4 + r], m[8 + r]];
    for (x, y) in px {
        let (nx, ny) = ((x as f64 + 0.5) / W as f64 * 2. - 1., 1. - (y as f64 + 0.5) / H as f64 * 2.); let w = row(3);
        let mut d = cross(std::array::from_fn(|k| row(0)[k] - nx * w[k]), std::array::from_fn(|k| row(1)[k] - ny * w[k])); if dot(d, w) < 0. { d = d.map(|x| -x) } let d = norm(d);
        let mut go = |k: usize, at: V3, dir: V3, any: bool| { st[k][0] += 1; if gone.is_empty() { return }
            // Only rays that meet a removed triangle can change. Then compare with the rest.
            if let Some(t) = trace(pages, a.iter().copied(), at, dir, 20000.) { st[k][1] += 1;
                let other = trace(pages, b.iter().copied(), at, dir, if any { 20000. } else { t }); if other.is_none() { st[k][2] += 1 } } };
        let id = own[y * W + x];
        if id == NONE { if d[1] < -1e-4 { let t = -o[1] / d[1]; if t < 20000. { go(4, [o[0] + d[0] * t, 0.02, o[2] + d[2] * t], [d[0], -d[1], d[2]], false) } } continue }
        let pi = pages.partition_point(|p| p.first <= id) - 1; let p = &pages[pi]; let j = (id - p.first) as usize; let Some(t) = hit(p, j, o, d) else { continue };
        let a0 = pos(p, j * 3); let mut n = norm(cross(sub(pos(p, j * 3 + 1), a0), sub(pos(p, j * 3 + 2), a0))); if dot(n, d) > 0. { n = n.map(|x| -x) }
        let at: V3 = std::array::from_fn(|k| o[k] + d[k] * t + n[k] * 0.05);
        for (k, s) in [[0.63, 0.92, 0.42], [-0.46, 0.162, -1.]].into_iter().enumerate() { let l = norm(s); if dot(n, l) > 0. { go(k, at, l, true) } }
        let r: V3 = std::array::from_fn(|k| d[k] - 2. * dot(d, n) * n[k]); go(3, at, r, false); if matches!(p.tag[j], 32 | 37 | 63) { go(2, at, r, false) }
    } st
}
fn file(n: &str, h: &str) -> BufWriter<File> { let mut f = BufWriter::new(File::create(n).unwrap()); writeln!(f, "{h}").unwrap(); f }
fn main() {
    let t0 = std::time::Instant::now(); let pages = load(); let cs = chunks(&pages);
    let want: HashSet<usize> = (289..=348).chain(520..=579).chain([211, 490, 610]).collect();
    let vs: Vec<View> = views().into_iter().filter(|v| want.contains(&v.serial)).collect(); assert_eq!(vs.len(), 123);
    let next = AtomicUsize::new(0); let done = Mutex::new(BTreeMap::new());
    std::thread::scope(|s| for _ in 0..8 { s.spawn(|| { let mut arm = [Arm::new(), Arm::new(), Arm::new(), Arm::new()]; loop {
        let k = next.fetch_add(1, Ordering::Relaxed); if k >= vs.len() { break } let v = &vs[k];
        let d = plan_of(&pages, v); let gone: Vec<Draw> = d.iter().filter(|x| x.skip).cloned().collect(); let mut row = format!("{}", v.serial); let mut per = vec![];
        for alt in [false, true] {
            for a in &mut arm { a.clear() } let (mut near, mut skip_hits) = (0, 0u64); let mut occluded = 0;
            let (f, w) = arm.split_at_mut(1); let (f, w) = (&mut f[0], &mut w[0]);
            for x in &d { let mut h = 0u64; near += raster(&pages[x.page - 1], x.ix.clone(), v.vp, v.p, alt, |i, z, id| { h += 1; f.put(i, z, id); if !x.skip { w.put(i, z, id) } }); if x.skip { skip_hits += h } per.push((alt, x.clone(), h)); }
            let mut won = vec![0u64; d.len()];
            for &o in &f.own { if o != NONE { let pi = pages.partition_point(|p| p.first <= o) - 1; let ix = (o - pages[pi].first) * 3; won[d.iter().position(|x| x.page == pi + 1 && x.ix.contains(&ix)).unwrap()] += 1 } }
            let n = per.len() - d.len(); for (i, x) in d.iter().enumerate() { if !x.skip && per[n + i].2 > 0 && won[i] == 0 { occluded += 1 } }
            let own = (0..W * H).filter(|&i| f.own[i] != w.own[i]).count(); let dep = (0..W * H).filter(|&i| f.z[i].to_bits() != w.z[i].to_bits()).count();
            let hole = (0..W * H).filter(|&i| f.own[i] != NONE && w.own[i] == NONE).count();
            row += &format!(",{},{},{},{own},{dep},{hole},{skip_hits},{occluded},{near}", f.own.iter().filter(|&&x| x != NONE).count(), f.ties, w.ties);
            if v.serial == 325 { for (n, a) in [("F", &*f), ("W0", &*w)] { let mut o = BufWriter::new(File::create(format!("tmp/325-{}-{n}.bin", if alt { "f32" } else { "f64" })).unwrap()); for i in 0..W * H { o.write_all(&a.own[i].to_le_bytes()).unwrap(); o.write_all(&(a.z[i] as f32).to_le_bytes()).unwrap() } }
                let mut t = file(if alt { "draws325-f32.csv" } else { "draws325-f64.csv" }, "draw,page,first,end,tris,w0,covered_samples,winning_samples"); for (i, x) in d.iter().enumerate() { writeln!(t, "{i},{},{},{},{},{},{},{}", x.page, x.ix.start, x.ix.end, x.ix.len() / 3, x.skip as u8, per[n + i].2, won[i]).unwrap() } }
        }
        // Mirror stand-in: same list rule as the planar pass, wrong arm drops W0 tiles too.
        let mvp = mirror(v); let ms = planes(mvp); let (f, w) = arm[2..].split_at_mut(1); f[0].clear(); w[0].clear(); let (mut listed, mut lt) = (0, 0u64);
        for (pi, p) in pages.iter().enumerate() { for (ti, t) in p.m.scenery.iter().enumerate().filter(|(_, t)| chosen(&ms, v, t, 0.18)) { let g = gone.iter().any(|d| d.page == pi + 1 && d.tiles.contains(&ti)); listed += g as u32; if g { lt += t.far.len() as u64 / 3 }
            raster(p, t.far.clone(), mvp, v.p, true, |i, z, id| { f[0].put(i, z, id); if !g { w[0].put(i, z, id) } }); } }
        let md = (0..W * H).filter(|&i| f[0].own[i] != w[0].own[i]).count(); let mc = f[0].own.iter().filter(|&&x| x != NONE).count();
        row += &format!(",{listed},{lt},{mc},{md}");
        let wide = rays(&pages, &cs, v, &arm[0].own, &gone, (4..H).step_by(8).flat_map(|y| (4..W).step_by(8).map(move |x| (x, y))));
        let crop = (v.serial == 325).then(|| rays(&pages, &cs, v, &arm[0].own, &gone, (640..736).flat_map(|y| (704..832).map(move |x| (x, y)))));
        done.lock().unwrap().insert(v.serial, (row, wide, crop, gone));
    } }); });
    let h = |a: &str| ["px", "ties_f", "ties_w0", "owner_changed", "depth_changed", "new_background", "w0_samples", "onscreen_fully_hidden_draws_not_in_w0", "near_skipped"].map(|k| format!("{a}_{k}")).join(",");
    let mut f = file("raster123.csv", &format!("serial,{},{},w0_tiles_in_mirror_list,w0_tris_in_mirror_list,mirror_px,mirror_px_changed_if_wrongly_dropped", h("f64"), h("f32")));
    let mut r = file("rays.csv", "serial,area,ray,rays,meets_w0_triangle,changes_if_rt_also_lost_it"); let mut m = file("mask.csv", "serial,page,first,end,tris,h231_also_removes_tris");
    for (s, (row, a, c, g)) in done.into_inner().unwrap() { writeln!(f, "{row}").unwrap(); for (n, x) in [("full_step8", Some(a)), ("x1_crop_all", c)] { if let Some(x) = x { for k in 0..5 { writeln!(r, "{s},{n},{},{},{},{}", KIND[k], x[k][0], x[k][1], x[k][2]).unwrap() } } }
        for d in g { let h: usize = pages[d.page - 1].m.scenery[d.tiles.clone()].iter().filter(|t| !keep231(t)).map(|t| t.far.len() / 3).sum(); writeln!(m, "{s},{},{},{},{},{h}", d.page, d.ix.start, d.ix.end, d.ix.len() / 3).unwrap() } }
    // The same plan at every recorded device row, on the 120 Hz simulation tick.
    let mut q = file("device_plan.csv", "run,row,t,draws,tris,w0_draws,w0_tris"); let mut worst = 0f32;
    for l in std::fs::read_to_string("device_rows.txt").unwrap().lines() { let x: Vec<&str> = l.split(' ').collect(); let t: f32 = x[2].parse().unwrap(); let s = at(((t + LEAD) * 120.).round() / 120. - LEAD); let (eye, vp) = camera(s, 2853. / 2007.);
        let at0 = Vec3::new(x[3].parse().unwrap(), x[4].parse().unwrap(), x[5].parse().unwrap()); worst = worst.max((s.p - at0).abs().max_element());
        let d = plan_of(&pages, &View { serial: 0, t, shot: false, p: s.p, eye, vp, clip: planes(vp) }); let g: Vec<_> = d.iter().filter(|x| x.skip).collect();
        writeln!(q, "{},{},{},{},{},{},{}", x[0], x[1], x[2], d.len(), d.iter().map(|x| x.ix.len() / 3).sum::<usize>(), g.len(), g.iter().map(|x| x.ix.len() / 3).sum::<usize>()).unwrap() }
    println!("device rows, largest position gap {worst:.5} m, total {:.1}s", t0.elapsed().as_secs_f32());
}
