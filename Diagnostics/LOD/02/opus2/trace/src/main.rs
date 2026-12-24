//! opus2 · independent count of false shadows, pixel by pixel, on the CPU.
//! usage: trace <lod dir> <frame> <tau> <day|dusk> <out prefix>
//! For every pixel: the simplified surface that is seen, the source surface
//! that would be seen, and for both the engine's sun ray (start 0.58 m, lift
//! 0.12 m, reach 1150 m) against the engine's own set of ray triangles.
mod page;
mod view;
use page::load;
use sky_lod::{appearance::Tree, dag::{parallel, weld, Cluster, Eye, Sphere}, footprint::Lens, simplify::{parts, Tri}, vec::V3};
use std::io::Write;
const PAGES: &str = "/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data/pages";
const VIEWS: &str = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv";
const FAR: f32 = 3250.;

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
/// Pixels with a stored normal: simplified face looks away (1), source looks away (2).
/// Seen from the winding side or from behind: pixels, colour off by a quarter.
static HUE: [std::sync::atomic::AtomicUsize; 4] = [const { std::sync::atomic::AtomicUsize::new(0) }; 4];
static STORED: [std::sync::atomic::AtomicUsize; 4] = [const { std::sync::atomic::AtomicUsize::new(0) }; 4];
struct Page {
    sample: Vec<u32>, tint: Vec<[f32; 3]>,
    rt: Tree, rt_id: Vec<u32>,
    src: Tree, src_id: Vec<u32>,
    cut: Tree, cut_id: Vec<(u32, u32)>, // triangle, cluster
    clusters: Vec<Cluster>,
    raw: page::Raw, ids: Vec<u32>, part: Vec<u32>,
    tris: Vec<[u32; 4]>, stored: Vec<bool>, pos: Vec<[f32; 3]>,
    counts: [usize; 3],
}
fn lod(path: &str) -> (Vec<Cluster>, Vec<[u32; 4]>, Vec<[f32; 3]>, Vec<u32>, Vec<[f32; 3]>) {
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
    let tint = (0..n[6]).map(|k| std::array::from_fn(|j| f(o + k * 16 + 4 + j * 4))).collect();
    (clusters, tris, pos, sample, tint)
}
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (dir, frame, tau): (&str, u32, f32) = (&a[1], a[2].parse().unwrap(), a[3].parse().unwrap());
    let sun = if a[4] == "day" { V3(0.63, 0.92, 0.42) } else { V3(-0.46, 0.162, -1.) };
    let sun = sun * (1. / sun.len());
    let v = view::load(VIEWS).into_iter().find(|v| v.serial == frame).unwrap();
    let lens = Lens::new(39f32.to_radians(), view::W as f32, view::H as f32, view::H as f32);
    let eye = Eye { p: v.eye, gain: lens.scale() / tau, near: 0.55 };
    let planes = v.planes();
    let begin = std::time::Instant::now();
    let pages: Vec<Page> = parallel(&(0..=22usize).collect::<Vec<_>>(), 4, |&id| {
        let raw = load(std::path::Path::new(PAGES), id);
        let xyz = |k: u32| { let v = &raw.v[k as usize]; V3(v[0] as f64, v[1] as f64, v[2] as f64) };
        let p: Vec<[f32; 3]> = raw.v.iter().map(|v| [v[0], v[1], v[2]]).collect();
        let (ids, positions) = weld(&p);
        let all: Vec<Tri> = raw.i.chunks_exact(3).map(|t| Tri { v: [0, 1, 2].map(|k| ids[t[k] as usize]), face: 0 }).collect();
        let part = parts(positions.len(), &all);
        let mut reach = vec![f32::INFINITY; all.len()];
        let mut close = vec![true; all.len()];
        let mut seen = vec![true; all.len()];
        for t in &raw.tiles {
            let r = t.range[0] as usize / 3..t.range[1] as usize / 3;
            reach[r.clone()].fill(t.reach);
            close[r.clone()].fill(v.distance(t.c) - t.r < FAR + 1200.);
            seen[r].fill(v.distance(t.c) - t.r < FAR + 60. && v.sees(&planes, t.c, t.r));
        }
        let (mut rt_id, mut src_id, mut counts) = (vec![], vec![], [0; 3]);
        for (i, t) in raw.i.chunks_exact(3).enumerate() {
            let q = [0, 1, 2].map(|k| xyz(t[k]));
            if let Some(c) = casts(&raw.v[t[0] as usize], reach[i]).filter(|_| (q[1] - q[0]).cross(q[2] - q[0]).len2() > 1e-10) {
                counts[c] += 1;
                if close[i] { rt_id.push(i as u32) }
            }
            if seen[i] { src_id.push(i as u32) }
        }
        let corners = |i: u32| [0, 1, 2].map(|k| xyz(raw.i[i as usize * 3 + k]));
        let rt = Tree::new(rt_id.iter().map(|&i| corners(i)));
        let src = Tree::new(src_id.iter().map(|&i| corners(i)));
        let (clusters, tris, pos, sample, tint) = lod(&format!("{dir}/page{id:02}.lod"));
        let mut cut_id = vec![];
        for (n, c) in clusters.iter().enumerate().filter(|(_, c)| eye.takes(c) && v.sees(&planes, c.bounds.c, c.bounds.r) && v.distance(c.bounds.c) - c.bounds.r < FAR + 60.) {
            cut_id.extend((c.first..c.first + c.count).map(|t| (t, n as u32)));
        }
        let cut = Tree::new(cut_id.iter().map(|&(t, _)| { let t = tris[t as usize];
            if t[3] == u32::MAX { [0, 1, 2].map(|k| xyz(t[k])) } else { [0, 1, 2].map(|k| V3::of(pos[t[k] as usize])) } }));
        // Faces that store a real normal instead of the marker.
        let stored = sample.iter().map(|&s| s >> 31 == 0 && raw.v[s as usize][3..6] != [0.6, -0.8, 0.]).collect();
        Page { sample, tint, rt, rt_id, src, src_id, cut, cut_id, clusters, raw, ids, part, tris, stored, pos, counts }
    });
    let g = load(std::path::Path::new(PAGES), 99);
    let ground = Tree::new(g.i.chunks_exact(3).map(|t| [0, 1, 2].map(|k| { let v = &g.v[t[k] as usize]; V3(v[0] as f64, v[1] as f64, v[2] as f64) }))
        .filter(|t| { let c = (t[0] + t[1] + t[2]) * (1. / 3.); (c - V3::of(v.eye)).len() < 3500. }));
    let sum: [usize; 3] = std::array::from_fn(|k| pages.iter().map(|p| p.counts[k]).sum());
    eprintln!("ray triangles {sum:?}, cut {} source {} · ready after {:.1} s", pages.iter().map(|p| p.cut_id.len()).sum::<usize>(), pages.iter().map(|p| p.src_id.len()).sum::<usize>(), begin.elapsed().as_secs_f64());
    // Camera frame from the matrix rows.
    let row = |r: usize| V3(v.vp[r] as f64, v.vp[4 + r] as f64, v.vp[8 + r] as f64);
    let (rx, ry, f) = (row(0), row(1), row(3));
    let (w, h) = (view::W, view::H);
    let o = V3::of(v.eye);
    let shoot = |o: V3, d: V3, limit: f64, which: &dyn Fn(&Page) -> &Tree| {
        let mut best: Option<(f64, usize, u32)> = None;
        for (n, p) in pages.iter().enumerate() {
            if let Some((t, i)) = which(p).hit(o, d, best.map_or(limit, |b| b.0)) { best = Some((t, n, i)) }
        }
        best
    };
    let rows: Vec<usize> = (0..h).collect();
    // state per pixel: 0 nothing, 1 agree lit, 2 agree dark, 3 false shadow, 4 lost shadow, 5 another surface, 6 turned away
    let lines = parallel(&rows, 4, |&y| {
        (0..w).map(|x| {
            let (nx, ny) = ((x as f64 + 0.5) / w as f64 * 2. - 1., 1. - (y as f64 + 0.5) / h as f64 * 2.);
            let d = f * (1. / f.len2()) + rx * (nx / rx.len2()) + ry * (ny / ry.len2());
            let d = d * (1. / d.len());
            let limit = ground.hit(o, d, FAR as f64).map_or(FAR as f64, |h| h.0 + 0.02);
            let Some((t, n, i)) = shoot(o, d, limit, &|p| &p.cut) else { return (0u8, String::new()) };
            let p = &pages[n];
            let (k, c) = p.cut_id[i as usize];
            let tri = p.tris[k as usize];
            let c = &p.clusters[c as usize];
            if tri[3] == u32::MAX || c.level == 0 { return (0, String::new()) }
            let Some((s, m, j)) = shoot(o, d, limit, &|p| &p.src) else { return (5, String::new()) };
            let face = |t: [V3; 3]| { let n = (t[1] - t[0]).cross(t[2] - t[0]); let n = n * (1. / n.len().max(1e-30)); if n.dot(d) > 0. { (-n, true) } else { (n, false) } };
            let (nr, back) = face([0, 1, 2].map(|k| V3::of(p.pos[tri[k] as usize])));
            let z = &pages[m];
            let j = z.src_id[j as usize] as usize;
            let at = |k: usize| { let v = &z.raw.v[z.raw.i[j * 3 + k] as usize]; V3(v[0] as f64, v[1] as f64, v[2] as f64) };
            let (ns, _) = face([at(0), at(1), at(2)]);
            let (q, r) = (o + d * t, o + d * s);
            if p.stored.get(tri[3] as usize).copied().unwrap_or(false) {
                let away = |v: &[f32; 11]| V3(v[3] as f64, v[4] as f64, v[5] as f64).dot(d) > 0.05;
                let source = &z.raw.v[z.raw.i[j * 3] as usize];
                let real = source[3..6] != [0.6, -0.8, 0.];
                STORED[usize::from(away(&p.raw.v[p.sample[tri[3] as usize] as usize])) + 2 * usize::from(real && away(source))].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            // Same place? Judged square to the source surface.
            let depth = (r - q).dot(ns);
            if depth.abs() > (2. * c.error as f64).max(0.5) || (r - q).len() > (8. * c.error as f64).max(4.) { return (5, String::new()) }
            let base = p.sample.len() - p.tint.len();
            let mine: [f32; 3] = match (tri[3] as usize).checked_sub(base) { Some(k) => p.tint[k], None => p.raw.v[p.sample[tri[3] as usize] as usize][6..9].try_into().unwrap() };
            let his = &z.raw.v[z.raw.i[j * 3] as usize];
            let off = (0..3).map(|k| (mine[k].max(0.).sqrt() - his[6 + k].max(0.).sqrt()).abs()).fold(0f32, f32::max);
            HUE[2 * usize::from(back)].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            if off > 0.25 { HUE[2 * usize::from(back) + 1].fetch_add(1, std::sync::atomic::Ordering::Relaxed); }
            let (lr, ls) = (nr.dot(sun), ns.dot(sun));
            if ls <= 0.05 { return (2, String::new()) }
            if lr <= 0.05 { return (6, String::new()) }
            let dark = |q: V3| shoot(q + V3(0., 0.12, 0.) + sun * 0.58, sun, 1149.42, &|p| &p.rt);
            let (br, bs) = (dark(q), dark(r));
            match (br, bs) {
                (Some((far, bn, b)), None) => {
                    let b = pages[bn].rt_id[b as usize] as usize;
                    let own = |pg: &Page, raw: usize| pg.part[pg.ids[pg.raw.i[raw * 3] as usize] as usize];
                    let mine = p.part[tri[0] as usize];
                    let shown = n == m && own(z, j) == mine;
                    let hidden_by_own = n == bn && own(&pages[bn], b) == mine;
                    let hidden_by_seen = m == bn && own(&pages[bn], b) == own(z, j);
                    let area = { let [a, b, e] = [0, 1, 2].map(|k| V3::of(p.pos[tri[k] as usize])); (b - a).cross(e - a).len() * 0.5 };
                    (3, format!("{x},{y},{n},{k},{},{},{:.4},{t:.1},{depth:.4},{lr:.3},{ls:.3},{},{},{},{far:.2},{area:.2},{},{}\n", p.cut_id[i as usize].1, c.level, c.error,
                        u8::from(shown), u8::from(hidden_by_own), u8::from(hidden_by_seen), u8::from(back), u8::from(p.stored.get(tri[3] as usize).copied().unwrap_or(false))))
                }
                (None, Some(_)) => (4, String::new()),
                (None, None) => (1, String::new()),
                _ => (2, String::new()),
            }
        }).collect::<Vec<_>>()
    });
    let state: Vec<u8> = lines.iter().flatten().map(|l| l.0).collect();
    let mut out = std::io::BufWriter::new(std::fs::File::create(format!("{}.csv", a[5])).unwrap());
    writeln!(out, "x,y,page,tri,cluster,level,error,dist,depth,sun_new,sun_src,same_part,own_blocks,seen_blocks,ray,area,back,stored").unwrap();
    for l in lines.iter().flatten().filter(|l| l.0 == 3) { out.write_all(l.1.as_bytes()).unwrap(); }
    std::fs::write(format!("{}.map", a[5]), &state).unwrap();
    let count: [usize; 7] = std::array::from_fn(|k| state.iter().filter(|&&s| s == k as u8).count());
    println!("{},{frame},{tau},{},lit {},dark {},false {},lost {},other {},turned {},stored {:?},hue {:?},{:.1} s", dir.rsplit('/').next().unwrap(), a[4], count[1], count[2], count[3], count[4], count[5], count[6], STORED.each_ref().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)), HUE.each_ref().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)), begin.elapsed().as_secs_f64());
}
