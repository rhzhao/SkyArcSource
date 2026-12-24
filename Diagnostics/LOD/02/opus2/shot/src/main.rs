//! opus2 · one place, source beside simplified, from the nearest distance where
//! the level appears at 1 px. usage: shot <lod dir> <page> <x> <y> <z> <error> <day|dusk> <out.ppm>
mod page;
use page::load;
use sky_lod::{appearance::Tree, dag::{parallel, Cluster, Sphere}, vec::V3};
use std::io::Write;
#[allow(unused)]
const PAGES: &str = "/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data/pages";

/// trace.rs `class_of`, `trace_tier`, `building_surface`, open = 3 on mobile.
fn casts(v: &[f32; 11], reach: f32) -> Option<usize> {
    let (k, part) = (v[9], v[10]);
    let district = (3.495..3.535).contains(&part);
    if !district && !matches!(part, 1. | 3. | 8. | 9. | 85. | 86. | 89. | 90.) { return None }
    if district && ((23.5..28.5).contains(&k) || [31., 51., 52., 46., 47.].contains(&k)) { return None }
    if part == 90. && k == 4. { return None }
    if !reach.is_finite() { Some(0) } else if reach > 7500. { Some(1) }
    else if reach > 3750. && district && matches!(k, 6. | 35. | 39. | 43. | 44.) { Some(2) } else { None }
}
fn lod(path: &str) -> (Vec<Cluster>, Vec<[u32; 4]>, Vec<[f32; 3]>, Vec<u32>) {
    let b = std::fs::read(path).unwrap();
    let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let f = |o: usize| f32::from_bits(u(o));
    let new = &b[..8] == b"SKYLOD03";
    let n: Vec<usize> = (0..9).map(|k| u(8 + 4 * k) as usize).collect();
    let mut o = if new { 44 } else { 40 };
    let s = |o: usize| Sphere { c: [f(o), f(o + 4), f(o + 8)], r: f(o + 12) };
    let clusters = (0..n[0]).map(|k| { let o = o + k * 72; Cluster { bounds: s(o), own: s(o + 16), parent: s(o + 32),
        error: f(o + 48), parent_error: f(o + 52), first: u(o + 56), count: u(o + 60), level: u(o + 64), up: u(o + 68), down: u32::MAX } }).collect();
    o += n[0] * 72;
    let tris = (0..n[1]).map(|k| std::array::from_fn(|j| u(o + k * 16 + j * 4))).collect();
    o += n[1] * 16;
    if new { o += n[1] * 16 + n[7] * 24 + n[8] * 12; }
    let pos = (0..n[2]).map(|k| std::array::from_fn(|j| f(o + k * 12 + j * 4))).collect();
    o += n[2] * 12;
    let mut sample: Vec<u32> = (0..n[3]).map(|k| u(o + k * 4)).collect();
    o += n[3] * 4;
    sample.extend((0..n[6]).map(|k| u(o + k * 16)));
    assert_eq!(b.len(), o + n[6] * 16);
    (clusters, tris, pos, sample)
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let id: usize = a[2].parse().unwrap();
    let f = |k: usize| a[k].parse::<f64>().unwrap();
    let (at, error) = (V3(f(3), f(4), f(5)), f(6));
    let sun = if a[7] == "day" { V3(0.63, 0.92, 0.42) } else { V3(-0.46, 0.162, -1.) };
    let sun = sun * (1. / sun.len());
    let gain = 1526.35f32; // pixels per metre at 1 m, 1081 lines over 39 degrees
    let raw = load(std::path::Path::new(PAGES), id);
    let xyz = |k: u32| { let v = &raw.v[k as usize]; V3(v[0] as f64, v[1] as f64, v[2] as f64) };
    let n = raw.i.len() / 3;
    let mut reach = vec![f32::INFINITY; n];
    for t in &raw.tiles { reach[t.range[0] as usize / 3..t.range[1] as usize / 3].fill(t.reach) }
    let corners = |i: u32| [0, 1, 2].map(|k| xyz(raw.i[i as usize * 3 + k]));
    let near = |q: &[V3; 3]| ((q[0] + q[1] + q[2]) * (1. / 3.) - at).len() < 1500.;
    let src_id: Vec<u32> = (0..n as u32).filter(|&i| near(&corners(i))).collect();
    let rt_id: Vec<u32> = src_id.iter().copied().filter(|&i| casts(&raw.v[raw.i[i as usize * 3] as usize], reach[i as usize]).is_some()).collect();
    let (clusters, tris, pos, _) = lod(&format!("{}/page{id:02}.lod", a[1]));
    let place = |t: &[u32; 4]| if t[3] == u32::MAX { [0, 1, 2].map(|k| xyz(t[k])) } else { [0, 1, 2].map(|k| V3::of(pos[t[k] as usize])) };
    // The face in question.
    let (k, c) = clusters.iter().enumerate().filter(|(_, c)| error < 0. || (c.error as f64 - error).abs() < 2e-3)
        .flat_map(|(n, c)| (c.first..c.first + c.count).map(move |t| (t, n)))
        .min_by(|x, y| { let d = |t: u32| { let q = place(&tris[t as usize]); ((q[0] + q[1] + q[2]) * (1. / 3.) - at).len() }; d(x.0).total_cmp(&d(y.0)) }).unwrap();
    let q = place(&tris[k as usize]);
    let m = (q[1] - q[0]).cross(q[2] - q[0]);
    let m = m * (m.dot(sun).signum() / m.len());
    // Look at it from the lit side, not from below, like a low flight.
    let side = V3(m.0, 0., m.2);
    let side = if side.len() > 0.3 { side * (1. / side.len()) } else { let s = V3(sun.0, 0., sun.2); s * (1. / s.len()) };
    let lift: f64 = std::env::var("UP").map_or(0.35, |v| v.parse().unwrap());
    let dir = side + V3(0., lift, 0.);
    let dir = dir * (1. / dir.len());
    let dir = std::env::var("DIR").map_or(dir, |d| { let v: Vec<f64> = d.split(',').map(|x| x.parse().unwrap()).collect(); V3(v[0], v[1], v[2]) });
    let mut far = error * gain as f64 * 0.9;
    let eye = loop {
        let p = at + dir * far;
        let e = sky_lod::dag::Eye { p: p.f32(), gain, near: 0.55 };
        if let Ok(d) = std::env::var("FROM") { let p = at + dir * d.parse::<f64>().unwrap(); far = (p - at).len(); break sky_lod::dag::Eye { p: p.f32(), gain, near: 0.55 } }
        if e.takes(&clusters[c]) || far > 5000. { break e }
        far *= 1.01;
    };
    let mut cut_id = vec![];
    for c in clusters.iter().filter(|c| eye.takes(c)) { cut_id.extend((c.first..c.first + c.count).filter(|&t| near(&place(&tris[t as usize])))); }
    let trees = parallel(&[0, 1, 2], 3, |&w| match w {
        0 => Tree::new(src_id.iter().map(|&i| corners(i))),
        1 => Tree::new(rt_id.iter().map(|&i| corners(i))),
        _ => Tree::new(cut_id.iter().map(|&t| place(&tris[t as usize]))),
    });
    let o = V3::of(eye.p);
    let fw = (at - o) * (1. / (at - o).len());
    let rt = fw.cross(V3(0., 1., 0.)); let rt = rt * (1. / rt.len());
    let up = rt.cross(fw);
    const N: usize = 160;
    let rows: Vec<usize> = (0..N).collect();
    let count = std::sync::Mutex::new([0usize; 3]);
    let pic = parallel(&rows, 4, |&y| {
        let mut line = vec![[0u8; 3]; N * 3];
        let mut k = [0usize; 3];
        for x in 0..N {
            let d = fw + rt * ((x as f64 + 0.5 - N as f64 / 2.) / gain as f64) - up * ((y as f64 + 0.5 - N as f64 / 2.) / gain as f64);
            let d = d * (1. / d.len());
            let mut lit = [None; 2];
            for (w, tree) in [&trees[0], &trees[2]].into_iter().enumerate() {
                let Some((t, _)) = tree.hit(o, d, 6000.) else { line[w * N + x] = [150, 180, 215]; continue };
                let i = tree.hit(o, d, 6000.).unwrap().1;
                let q = if w == 0 { corners(src_id[i as usize]) } else { place(&tris[cut_id[i as usize] as usize]) };
                let n = (q[1] - q[0]).cross(q[2] - q[0]); let n = n * (-n.dot(d).signum() / n.len());
                let k = n.dot(sun).max(0.);
                let s = o + d * t + V3(0., 0.12, 0.) + sun * 0.58;
                let free = k > 0. && trees[1].hit(s, sun, 1149.).is_none();
                lit[w] = Some((k, free));
                // Grey material, the shader's sky and sun weights.
                let v = 0.45 * (0.17 + if free { 0.95 * k } else { 0.06 * 0.95 * k });
                line[w * N + x] = [(v.sqrt() * 255.).min(255.) as u8; 3];
            }
            let mut mark = line[N + x];
            if let [Some((a, fa)), Some((b, fb))] = lit {
                if fa && a > 0.05 { k[0] += 1 }
                if fa && !fb && a > 0.05 && b > 0.05 { mark = [235, 40, 30]; k[1] += 1 }
                if !fa && fb { mark = [40, 90, 235]; k[2] += 1 }
            }
            line[2 * N + x] = mark;
        }
        let mut c = count.lock().unwrap(); for i in 0..3 { c[i] += k[i] }
        line
    });
    let mut out = std::fs::File::create(&a[8]).unwrap();
    write!(out, "P6 {} {N} 255\n", N * 3).unwrap();
    out.write_all(&pic.concat().concat()).unwrap();
    let c = count.lock().unwrap();
    println!("page {id} at {:.0},{:.0},{:.0} from {far:.0} m (DIR={:.4},{:.4},{:.4}): lit in the source {} px, false shadow {} px, lost shadow {} px", at.0, at.1, at.2, dir.0, dir.1, dir.2, c[0], c[1], c[2]);
}
