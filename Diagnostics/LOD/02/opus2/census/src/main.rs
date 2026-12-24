//! opus2 · false shadows of every reduced face of the city, without a camera.
//! usage: census <lod dir> <out.csv>
//! Area in pixels at the nearest distance where the face can be drawn at 1 px.
//! For every pixel: the simplified surface that is seen, the source surface
//! that would be seen, and for both the engine's sun ray (start 0.58 m, lift
//! 0.12 m, reach 1150 m) against the engine's own set of ray triangles.
mod page;
use page::load;
use sky_lod::{appearance::Tree, dag::{parallel, weld, Cluster, Sphere}, simplify::{parts, Tri}, vec::V3};
use std::io::Write;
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
    let begin = std::time::Instant::now();
    let suns: Vec<V3> = [V3(0.63, 0.92, 0.42), V3(-0.46, 0.162, -1.)].map(|s| s * (1. / s.len())).to_vec();
    let mut order: Vec<usize> = (0..=22).collect();
    order.sort_by_key(|&i| (i != 0, i));
    let only: Option<Vec<usize>> = a.get(3).map(|l| l.split(',').map(|x| x.parse().unwrap()).collect());
    let mut out = std::io::BufWriter::new(std::fs::File::create(&a[2]).unwrap());
    writeln!(out, "page,sun,level,error,part,tris,false_m2,false_px,lit_loss_px,depth_med,depth_max,sun_dot,foreign,back,x,y,z,seen_m2,steps").unwrap();
    for id in order.into_iter().filter(|i| only.as_ref().is_none_or(|o| o.contains(i))) {
        let raw = load(std::path::Path::new(PAGES), id);
        let xyz = |k: u32| { let v = &raw.v[k as usize]; V3(v[0] as f64, v[1] as f64, v[2] as f64) };
        let p: Vec<[f32; 3]> = raw.v.iter().map(|v| [v[0], v[1], v[2]]).collect();
        let (ids, positions) = weld(&p);
        let all: Vec<Tri> = raw.i.chunks_exact(3).map(|t| Tri { v: [0, 1, 2].map(|k| ids[t[k] as usize]), face: 0 }).collect();
        let part = parts(positions.len(), &all);
        let mut reach = vec![f32::INFINITY; all.len()];
        for t in &raw.tiles { reach[t.range[0] as usize / 3..t.range[1] as usize / 3].fill(t.reach) }
        let corners = |i: u32| [0, 1, 2].map(|k| xyz(raw.i[i as usize * 3 + k]));
        let rt_id: Vec<u32> = (0..all.len() as u32).filter(|&i| { let q = corners(i); casts(&raw.v[raw.i[i as usize * 3] as usize], reach[i as usize]).is_some() && (q[1] - q[0]).cross(q[2] - q[0]).len2() > 1e-10 }).collect();
        let trees = parallel(&[false, true], 2, |&all_of| if all_of { Tree::new((0..all.len() as u32).map(corners)) } else { Tree::new(rt_id.iter().map(|&i| corners(i))) });
        let (rt, src) = (&trees[0], &trees[1]);
        let (clusters, tris, pos, _) = lod(&format!("{}/page{id:02}.lod", a[1]));
        let picked: Vec<&Cluster> = clusters.iter().filter(|c| c.level > 0 && c.error < 2.13).collect();
        // The cut that surrounds a cluster: everything drawn beside its level.
        let bits = |s: &Sphere, e: f32| [s.c[0], s.c[1], s.c[2], s.r, e].map(f32::to_bits);
        let born: std::collections::HashMap<[u32; 5], u32> = clusters.iter().filter(|c| c.level > 0).map(|c| (bits(&c.own, c.error), c.level)).collect();
        let top = picked.iter().map(|c| c.level).max().unwrap_or(0);
        let levels: Vec<u32> = (0..=top).collect();
        let cuts = parallel(&levels, 4, |&l| {
            let mut id = vec![];
            for c in clusters.iter().filter(|c| c.level <= l && (c.parent_error == f32::INFINITY || born.get(&bits(&c.parent, c.parent_error)).is_none_or(|&b| b > l))) {
                id.extend(c.first..c.first + c.count);
            }
            let tree = if l == 0 { Tree::new(std::iter::empty()) } else { Tree::new(id.iter().map(|&t| { let t = tris[t as usize];
                if t[3] == u32::MAX { [0, 1, 2].map(|k| xyz(t[k])) } else { [0, 1, 2].map(|k| V3::of(pos[t[k] as usize])) } })) };
            (tree, id)
        });
        type Key = (usize, [u32; 5], u32);
        #[derive(Clone, Default)]
        struct Sum { area: f64, seen: f64, loss: f64, tris: usize, depth: Vec<f64>, dot: f64, foreign: f64, back: f64, at: V3, level: u32, error: f32 }
        let chunks: Vec<&[&Cluster]> = picked.chunks(16).collect();
        let got = parallel(&chunks, 4, |list| {
            let mut sum = std::collections::HashMap::<Key, Sum>::new();
            for c in list.iter() {
                let e = c.error as f64;
                let (cut, cut_id) = &cuts[c.level as usize];
                for ti in c.first..c.first + c.count {
                    let t = &tris[ti as usize];
                    if t[3] == u32::MAX { continue }
                    let [x, y, z] = [0, 1, 2].map(|k| V3::of(pos[t[k] as usize]));
                    let m = (y - x).cross(z - x);
                    let area = m.len() * 0.5;
                    if area < 1e-6 { continue }
                    let n = m * (0.5 / area);
                    let many = ((area / (e * e)).ceil() as usize).clamp(1, 12);
                    for (si, &sun) in suns.iter().enumerate() {
                        let k = n.dot(sun);
                        if k.abs() < 0.05 { continue }
                        // The side that the sun reaches, drawn from both sides.
                        let (n, back) = if k < 0. { (-n, true) } else { (n, false) };
                        let r = 1.5 * e + 0.05;
                        let (mut bad, mut foreign, mut loss, mut ok) = (0, 0, 0., 0);
                        let mut depth = vec![];
                        for i in 0..many {
                            let g = i as f64 + 0.5;
                            let (mut u, mut v) = ((g * 0.754_877_666).fract(), (g * 0.569_840_291).fract());
                            if u + v > 1. { (u, v) = (1. - u, 1. - v) }
                            let q = x + (y - x) * u + (z - x) * v;
                            let Some((h, j)) = src.hit(q + n * r, -n, 2. * r) else { continue };
                            let [a, b, d] = corners(j);
                            let ns = (b - a).cross(d - a);
                            let ls = (ns.dot(sun) / ns.len()).abs();
                            if ns.dot(n).abs() < 0.5 * ns.len() || ls < 0.05 { continue }
                            let s = q + n * (r - h);
                            // Something else that is still drawn lies in front of it.
                            if cut.hit(q + n * r, -n, r - 1e-4).is_some_and(|k| cut_id[k.1 as usize] != ti) { continue }
                            let free = |q: V3| rt.hit(q + V3(0., 0.12, 0.) + sun * 0.58, sun, 1149.42).is_none();
                            if !free(s) { continue }
                            ok += 1;
                            if free(q) { continue }
                            bad += 1;
                            loss += ls;
                            depth.push(r - h);
                            foreign += usize::from(part[ids[raw.i[j as usize * 3] as usize] as usize] != part[t[0] as usize]);
                        }
                        if bad == 0 { continue }
                        let own = [c.own.c[0], c.own.c[1], c.own.c[2], c.own.r, c.error].map(f32::to_bits);
                        let s = sum.entry((si, own, part[t[0] as usize])).or_default();
                        let w = area / many as f64;
                        s.area += w * bad as f64; s.seen += w * ok as f64; s.loss += w * loss; s.foreign += w * foreign as f64;
                        if back { s.back += w * bad as f64 }
                        s.tris += 1; s.depth.extend(depth); s.dot = s.dot.max(k.abs()); s.at = (x + y + z) * (1. / 3.); s.level = c.level; s.error = c.error;
                    }
                }
            }
            sum
        });
        let mut total = std::collections::BTreeMap::<Key, Sum>::new();
        for (k, s) in got.into_iter().flatten() {
            let t = total.entry(k).or_default();
            t.area += s.area; t.seen += s.seen; t.loss += s.loss; t.foreign += s.foreign; t.back += s.back; t.tris += s.tris; t.depth.extend(s.depth);
            t.dot = t.dot.max(s.dot); t.at = s.at; t.level = s.level; t.error = s.error;
        }
        for (k, mut s) in total {
            s.depth.sort_by(f64::total_cmp);
            let e2 = (s.error as f64).powi(2);
            writeln!(out, "{id},{},{},{:.4},{},{},{:.3},{:.2},{:.2},{:.3},{:.3},{:.3},{:.2},{:.2},{:.1},{:.1},{:.1},{:.2},", ["day", "dusk"][k.0], s.level, s.error, k.2, s.tris, s.area, s.area / e2, s.loss / e2,
                s.depth[s.depth.len() / 2], s.depth.last().unwrap(), s.dot, s.foreign / s.area, s.back / s.area, s.at.0, s.at.1, s.at.2, s.seen).unwrap();
        }
        eprint!("{id}:{:.0}s ", begin.elapsed().as_secs_f64());
    }
    eprintln!();
}
