//! D2/half · CPU comparison of main-view facade surfaces, F versus D3 half-tile H.
//! Both arms come from one pass over the same submitted triangles, original order.
#![allow(dead_code, unused_variables, unused_imports)]
include!("shared.rs");
include!("mask.rs");
use std::{collections::{BTreeMap, HashSet}, fs::File, io::{BufWriter, Write}, sync::{atomic::{AtomicUsize, Ordering}, Mutex}};
struct Page { m: Mesh, first: u32, tag: Vec<u8>, tile: Vec<u16> }
fn load() -> Vec<Page> {
    let mut out: Vec<Page> = vec![]; let mut total = 0;
    for pack in PACKS { append_city(&mut Mesh::default(), true, &std::fs::read(pack).unwrap(), Some(&mut |m: Mesh| {
        let n = m.indices.len() / 3;
        let tag = m.indices.chunks_exact(3).map(|t| { let k = t.iter().map(|&i| m.vertices[i as usize].paint[3]).collect::<Vec<_>>(); assert!(k[0] == k[1] && k[1] == k[2]); k[0] as u8 }).collect();
        let mut tile = vec![0; n];
        for (i, t) in m.scenery.iter().enumerate() { assert_eq!(t.id, i); tile[t.far.start as usize / 3..t.far.end as usize / 3].fill(i as u16) }
        out.push(Page { m, first: total, tag, tile }); total += n as u32;
    })) }
    assert_eq!((out.len(), total), (22, 8366240)); out
}
const NONE: u32 = u32::MAX;
#[derive(Clone)]
struct Arm { z: Vec<f64>, own: Vec<u32>, hits: u64, pass: u64 }
impl Arm {
    fn new() -> Self { Arm { z: vec![0.; W * H], own: vec![NONE; W * H], hits: 0, pass: 0 } }
    fn clear(&mut self) { self.z.fill(0.); self.own.fill(NONE); self.hits = 0; self.pass = 0 }
    #[inline] fn put(&mut self, i: usize, q: f64, id: u32) { self.hits += 1; if q >= self.z[i] { self.z[i] = q; self.own[i] = id; self.pass += 1 } }
}
/// Rows top-down. alt=false: f64 centres, inclusive edges, 1/w. alt=true: f32
/// shader-order transform, 1/256 snap, top-left rule, f32 depth.
fn draw(pages: &[Page], v: &View, a: &mut [Arm; 2], alt: bool) -> [u64; 7] {
    a[0].clear(); a[1].clear();
    let m = v.vp.to_cols_array().map(f64::from); let o = v.p.to_array().map(f64::from);
    let mut n = [0u64; 7]; // F tiles,tris,draws, H same, near-crossing not in one clip side
    for p in pages {
        let (mut ef, mut eh) = (u32::MAX, u32::MAX);
        for t in p.m.scenery.iter().filter(|t| chosen(&v.clip, v, t, 1.)) {
            let k = keep231(t); let c = ((t.far.end - t.far.start) / 3) as u64;
            n[0] += 1; n[1] += c; n[2] += (ef != t.far.start) as u64; ef = t.far.end;
            if k { n[3] += 1; n[4] += c; n[5] += (eh != t.far.start) as u64; eh = t.far.end }
            for j in t.far.start as usize / 3..t.far.end as usize / 3 {
                let id = p.first + j as u32;
                let q = |k: usize| p.m.vertices[p.m.indices[j * 3 + k] as usize].p;
                let c: [[f64; 3]; 3] = std::array::from_fn(|i| {
                    let x = q(i);
                    if alt { let c = v.vp * (Vec3::from(x) - v.p).extend(1.); return [c.x as f64, c.y as f64, c.w as f64] }
                    let c: [f64; 3] = std::array::from_fn(|k| x[k] as f64 - o[k]);
                    let r = |k: usize| m[k] * c[0] + m[4 + k] * c[1] + m[8 + k] * c[2] + m[12 + k];
                    [r(0), r(1), r(3)]
                });
                let all = |f: &dyn Fn(&[f64; 3]) -> f64| c.iter().all(|c| f(c) < 0.);
                if all(&|c| c[2] + c[0]) || all(&|c| c[2] - c[0]) || all(&|c| c[2] + c[1]) || all(&|c| c[2] - c[1]) || all(&|c| c[2] - NEAR) { continue }
                if c.iter().any(|c| c[2] < NEAR * 2.) { n[6] += 1; if std::env::var_os("NEARLOG").is_some() { eprintln!("{} page {} tri {j} tag {} {c:?}", v.serial, p.first, p.tag[j]) } continue }
                let mut put = |i: usize, z: f64| { a[0].put(i, z, id); if k { a[1].put(i, z, id) } };
                if !alt {
                    let s = Tri::new(c.map(|c| { let p = project(c); P2 { y: H as f64 - p.y, ..p } }));
                    if s.solid() { s.each(0., |i, x, y| { put(i, s.q(x, y)); true }) }
                } else {
                    let q = c.map(|c| { let (x, y, w) = (c[0] as f32, c[1] as f32, c[2] as f32);
                        (((x / w * 0.5 + 0.5) as f64 * W as f64 * 256.).round() as i64, ((0.5 - y / w * 0.5) as f64 * H as f64 * 256.).round() as i64, 0.55f32 / w) });
                    type Q = (i64, i64, f32);
                    let e = |a: Q, b: Q, x: i64, y: i64| (b.0 - a.0) as i128 * (y - a.1) as i128 - (b.1 - a.1) as i128 * (x - a.0) as i128;
                    let ar = e(q[0], q[1], q[2].0, q[2].1);
                    if ar == 0 { continue }
                    let q = if ar < 0 { [q[0], q[2], q[1]] } else { q };
                    let lim = |a: i64, b: i64, c: i64, n: i64| ((a.min(b).min(c) - 128).div_euclid(256).max(0), ((a.max(b).max(c) - 128).div_euclid(256) + 1).min(n - 1));
                    let (x0, x1) = lim(q[0].0, q[1].0, q[2].0, W as i64); let (y0, y1) = lim(q[0].1, q[1].1, q[2].1, H as i64);
                    let top = |a: Q, b: Q| (a.1 == b.1 && b.0 > a.0) || b.1 < a.1;
                    let t = [top(q[1], q[2]), top(q[2], q[0]), top(q[0], q[1])];
                    for y in y0..=y1 { for x in x0..=x1 {
                        let (sx, sy) = (x * 256 + 128, y * 256 + 128);
                        let k = [e(q[1], q[2], sx, sy), e(q[2], q[0], sx, sy), e(q[0], q[1], sx, sy)];
                        if (0..3).any(|i| k[i] < 0 || k[i] == 0 && !t[i]) { continue }
                        put(y as usize * W + x as usize, ((0..3).map(|i| k[i] as f64 * q[i].2 as f64).sum::<f64>() / ar.abs() as f64) as f32 as f64);
                    } }
                }
            }
        }
    }
    n
}
fn group(k: u8) -> usize { match k { 32 | 37 | 63 => 0, 38..=45 | 64 => 1, 54..=60 => 2, 33..=35 => 3, 48 => 4, 0 => 5, _ => 6 } }
const G: [&str; 7] = ["glass", "wall", "special54_60", "metal33_35", "ground48", "generic0", "other"];
struct Out { row: String, mat: BTreeMap<(i16, i16, u8), u64>, tri: BTreeMap<(u8, u8), u64>, dz: BTreeMap<i16, u64>, page: BTreeMap<u8, [u64; 5]> }
fn compare(pages: &[Page], v: &View, a: &[Arm; 2], n: [u64; 7], alt: bool) -> Out {
    let who = |id: u32| { let i = pages.partition_point(|p| p.first <= id) - 1; (i, (id - pages[i].first) as usize) };
    let mut o = Out { row: String::new(), mat: BTreeMap::new(), tri: BTreeMap::new(), dz: BTreeMap::new(), page: BTreeMap::new() };
    let (mut same, mut swap, mut hole, mut up) = (0u64, 0u64, 0u64, 0u64);
    let mut g = [[0u64; 7]; 3]; // px F, px H, px H newly exposed
    let mut set = [HashSet::new(), HashSet::new()];
    let mut far = 0f64; let near = NEAR;
    let vi = v.vp.inverse();
    for i in 0..W * H {
        let (f, h) = (a[0].own[i], a[1].own[i]);
        if f == NONE { assert_eq!(h, NONE); continue }
        let (pf, jf) = who(f); let mf = pages[pf].tag[jf];
        set[0].insert(f); g[0][group(mf)] += 1;
        let kept = keep231(&pages[pf].m.scenery[pages[pf].tile[jf] as usize]);
        let e = o.page.entry(pf as u8 + 1).or_default(); e[0] += 1;
        if kept { assert_eq!(h, f); assert_eq!(a[0].z[i].to_bits(), a[1].z[i].to_bits()) } else { assert_ne!(h, f); e[1] += 1 }
        let mh = if h == NONE {
            hole += 1; e[2] += 1;
            // A hole shows whatever is not modelled. Split by the horizon only.
            let ny = 1. - (i / W) as f32 / H as f32 * 2. - 1. / H as f32; let nx = ((i % W) as f32 + 0.5) / W as f32 * 2. - 1.;
            let q = vi * Vec4::new(nx, ny, 0.5, 1.); up += ((q.truncate() / q.w - v.eye).y >= 0.) as u64;
            -1
        } else {
            let (ph, jh) = who(h); let mh = pages[ph].tag[jh];
            set[1].insert(h); g[1][group(mh)] += 1;
            if h == f { same += 1 } else {
                swap += 1; g[2][group(mh)] += 1; o.page.entry(ph as u8 + 1).or_default()[3] += 1;
                assert!(a[1].z[i] <= a[0].z[i]);
                let w = |z: f64| if alt { near / z } else { 1. / z };
                let d = (w(a[1].z[i]) - w(a[0].z[i])).max(0.); far += d;
                // 1/16 octave bins of metres. -999 = below 1 mm.
                *o.dz.entry(if d < 0.001 { -999 } else { (d.log2() * 16.).floor() as i16 }).or_default() += 1;
            }
            o.page.entry(ph as u8 + 1).or_default()[4] += 1;
            mh as i16
        };
        *o.mat.entry((mf as i16, mh, (h == f) as u8)).or_default() += 1;
    }
    let mut lost = 0u64; let mut new = 0u64;
    for &f in &set[0] { if !set[1].contains(&f) { lost += 1 } }
    for &h in &set[1] { let k = !set[0].contains(&h); new += k as u64; let (p, j) = who(h); if k { *o.tri.entry((pages[p].tag[j], 1)).or_default() += 1 } }
    let quads = |own: &[u32]| { let (mut q, mut full, mut act) = (0u64, 0u64, 0u64);
        for y in (0..H).step_by(2) { for x in (0..W).step_by(2) {
            let mut c = [NONE; 4]; for k in 0..4 { let (xx, yy) = (x + k % 2, y + k / 2); if yy < H { c[k] = own[yy * W + xx] } }
            act += c.iter().any(|&k| k != NONE) as u64;
            for k in 0..4 { if c[k] != NONE && !c[..k].contains(&c[k]) { q += 1; full += c.iter().all(|&x| x == c[k]) as u64 } }
        } } [q, full, act] };
    let (qf, qh) = (quads(&a[0].own), quads(&a[1].own));
    // Planar mirror list, chosen before and independently of the mask.
    let ms = planes(mirror(v)); let mut mir = [0u64; 4];
    for p in pages { for t in p.m.scenery.iter().filter(|t| chosen(&ms, v, t, 0.18)) {
        let c = ((t.far.end - t.far.start) / 3) as u64; mir[0] += 1; mir[1] += c;
        if chosen(&v.clip, v, t, 1.) && !keep231(t) { mir[2] += 1; mir[3] += c }
    } }
    let mut r = format!("{},{:.5},{}", v.serial, v.t, v.shot as u8);
    let mut add = |x: &[u64]| for k in x { r += &format!(",{k}") };
    add(&n); add(&[same + swap + hole, same + swap, same, swap, hole, up, set[0].len() as u64, set[1].len() as u64, new, lost, a[0].hits, a[1].hits, a[0].pass, a[1].pass]);
    add(&qf); add(&qh); for k in &g { add(k) } add(&mir);
    r += &format!(",{far:.3}"); o.row = r; o
}
fn main() {
    let arg: Vec<String> = std::env::args().collect(); let tag = &arg[1]; let alt = arg[2] == "alt";
    let jobs: usize = arg[3].parse().unwrap();
    let pick: Option<Vec<usize>> = arg.get(4).map(|s| s.split(',').map(|x| x.parse().unwrap()).collect());
    let t0 = std::time::Instant::now(); let pages = load();
    let vs: Vec<View> = views().into_iter().filter(|v| pick.as_ref().is_none_or(|p| p.contains(&v.serial))).collect();
    if pick.is_some() { std::fs::write("tmp/tags.bin", pages.iter().flat_map(|p| p.tag.iter().copied()).collect::<Vec<u8>>()).unwrap() }
    let next = AtomicUsize::new(0); let done = Mutex::new(BTreeMap::new());
    std::thread::scope(|s| for _ in 0..jobs { s.spawn(|| { let mut a = [Arm::new(), Arm::new()]; loop {
        let Some(v) = vs.get(next.fetch_add(1, Ordering::Relaxed)) else { break };
        let n = draw(&pages, v, &mut a, alt); let o = compare(&pages, v, &a, n, alt);
        if pick.is_some() { for (k, x) in ["F", "H"].iter().zip(&a) {
            let mut f = BufWriter::new(File::create(format!("tmp/{tag}-{}-{k}.bin", v.serial)).unwrap());
            for i in &x.own { f.write_all(&i.to_le_bytes()).unwrap() } } }
        done.lock().unwrap().insert(v.serial, o);
    } }); });
    let open = |n: &str, h: &str| { let mut f = BufWriter::new(File::create(format!("{n}-{tag}.csv")).unwrap()); writeln!(f, "{h}").unwrap(); f };
    let gs = |p: &str| G.map(|g| format!("{p}_{g}")).join(",");
    let mut f = open("frames", &format!("serial,t,shot,f_tiles,f_tris,f_draws,h_tiles,h_tris,h_draws,near_skipped,f_px,h_px,same_px,swap_px,hole_px,hole_above_horizon,f_vis_tris,h_vis_tris,new_vis_tris,lost_vis_tris,f_hits,h_hits,f_order_pass,h_order_pass,f_quad_prims,f_full_quads,f_quads,h_quad_prims,h_full_quads,h_quads,{},{},{},mirror_tiles,mirror_tris,mirror_tiles_masked_in_main,mirror_tris_masked_in_main,depth_increase_sum_m", gs("f"), gs("h"), gs("new")));
    let mut m = open("materials", "serial,f_material,h_material,same_surface,px"); let mut t = open("newtris", "serial,material,tris");
    let mut z = open("depth", "serial,bin16,px"); let mut p = open("pages", "serial,page,f_px,f_px_removed,became_hole,h_new_px,h_px");
    for (s, o) in done.into_inner().unwrap() {
        writeln!(f, "{}", o.row).unwrap();
        for ((a, b, c), n) in o.mat { writeln!(m, "{s},{a},{b},{c},{n}").unwrap() }
        for ((a, _), n) in o.tri { writeln!(t, "{s},{a},{n}").unwrap() }
        for (a, n) in o.dz { writeln!(z, "{s},{a},{n}").unwrap() }
        for (a, n) in o.page { writeln!(p, "{s},{a},{}", n.map(|x| x.to_string()).join(",")).unwrap() }
    }
    println!("{tag} {} views alt={alt} {:.1}s", vs.len(), t0.elapsed().as_secs_f32());
}
