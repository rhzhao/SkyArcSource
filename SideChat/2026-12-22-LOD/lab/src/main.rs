mod page;
mod view;
use sky_lod::vec::V3;
use page::*;
use sky_lod::{city::*, dag::*, footprint::*, simplify::Options};
use std::{io::Write, path::{Path, PathBuf}, time::Instant};

const VIEWS: &str = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv";
fn pages(dir: &Path) -> Vec<Raw> {
    parallel(&(0..=22).collect::<Vec<usize>>(), 8, |&i| load(dir, i))
}

/// What the engine submits today: whole tiles by frustum and reach.
fn submitted(v: &view::View, r: &Raw) -> Vec<Tile> {
    let planes = v.planes();
    r.tiles.iter().copied().filter(|t| v.sees(&planes, t.c, t.r) && v.distance(t.c) <= t.reach + t.r).collect()
}

fn survey(dir: &Path) {
    println!("page,triangles,vertices,welded,parts,parts_le12,tri_in_parts_le12,faces,fixed,free_edges_pct,class1,class2,class3,class0");
    let rows = parallel(&(0..=22).collect::<Vec<usize>>(), 12, |&id| {
        let r = load(dir, id);
        let n = input(&r.v, &r.i, None);
        let tris: Vec<sky_lod::simplify::Tri> = n.corners.chunks_exact(3).zip(&n.face)
            .map(|(c, &face)| sky_lod::simplify::Tri { v: [c[0], c[1], c[2]], face }).collect();
        let part = sky_lod::simplify::parts(n.positions.len(), &tris);
        let mut count = std::collections::HashMap::<u32, u32>::new();
        for t in &tris { *count.entry(part[t.v[0] as usize]).or_default() += 1; }
        let mut edges = std::collections::HashMap::<(u32, u32), u32>::new();
        for t in &tris { for (a, b) in [(0, 1), (1, 2), (2, 0)] {
            let (a, b) = (t.v[a], t.v[b]); *edges.entry((a.min(b), a.max(b))).or_default() += 1; } }
        let open = edges.values().filter(|&&n| n == 1).count() as f64 / edges.len().max(1) as f64;
        let small = count.values().filter(|&&n| n <= 12);
        let class = |lo: f32, hi: f32| r.tiles.iter().filter(|t| t.reach > lo && t.reach <= hi)
            .map(|t| (t.range[1] - t.range[0]) / 3).sum::<u32>();
        format!("{id},{},{},{},{},{},{},{},{},{:.1},{},{},{},{}", tris.len(), r.v.len(), n.positions.len(), count.len(),
            small.clone().count(), small.sum::<u32>(), n.faces.len(),
            n.face.iter().filter(|&&f| n.faces[f as usize].fixed).count(), open * 100.,
            class(0., 2600.), class(2600., 5100.), class(5100., 10100.), class(10100., f32::INFINITY))
    });
    rows.iter().for_each(|r| println!("{r}"));
}

/// Independent recount of the claim: many triangles, few pixels.
fn claim(dir: &Path) {
    let raw = pages(dir);
    let bands = [0., 250., 500., 1000., 2000., 4000., f32::INFINITY];
    println!("serial,t,scope,band_from_m,band_to_m,submitted,outside,visible,under_1px,area_px,area_under_1px");
    for v in view::load(VIEWS) {
        let rows = parallel(&raw, 16, |r| {
            let mut acc = vec![[0f64; 6]; bands.len() - 1];
            for t in submitted(&v, r) {
                for tri in r.i[t.range[0] as usize..t.range[1] as usize].chunks_exact(3) {
                    let p = [0, 1, 2].map(|k| { let q = &r.v[tri[k] as usize]; [q[0], q[1], q[2]] });
                    let mid = [0, 1, 2].map(|k| (p[0][k] + p[1][k] + p[2][k]) / 3.);
                    let b = bands.windows(2).position(|w| (w[0]..w[1]).contains(&v.distance(mid))).unwrap();
                    let (inside, a) = view::area(p.map(|q| v.clip(q)));
                    let e = &mut acc[b];
                    e[0] += 1.;
                    if !inside { e[1] += 1.; continue }
                    e[2] += 1.;
                    e[4] += a;
                    if a < 1. { e[3] += 1.; e[5] += a; }
                }
            }
            (r.id, acc)
        });
        for (name, base) in [("facade", false), ("base", true)] {
            for b in 0..bands.len() - 1 {
                let mut s = [0f64; 6];
                for (_, acc) in rows.iter().filter(|(id, _)| (*id == 0) == base) {
                    for k in 0..6 { s[k] += acc[b][k]; }
                }
                println!("{},{},{name},{},{},{},{},{},{},{:.1},{:.1}", v.serial, v.t, bands[b], bands[b + 1], s[0], s[1], s[2], s[3], s[4], s[5]);
            }
        }
    }
}

/// Little-endian file read by the engine copy: clusters, corners, faces.
fn save(path: &Path, r: &Raw, n: &Input, d: &Dag) {
    let mut f = std::io::BufWriter::new(std::fs::File::create(path).unwrap());
    f.write_all(b"SKYLOD04").unwrap();
    for k in [d.clusters.len(), d.tris.len(), n.positions.len(), n.faces.len(), d.levels.len(), r.id, d.tints.len(), d.groups.len(), d.spots.len()] {
        f.write_all(&(k as u32).to_le_bytes()).unwrap();
    }
    for c in &d.clusters {
        for s in [c.bounds, c.own, c.parent] {
            for v in [s.c[0], s.c[1], s.c[2], s.r] { f.write_all(&v.to_le_bytes()).unwrap(); }
        }
        for v in [c.error, c.parent_error] { f.write_all(&v.to_le_bytes()).unwrap(); }
        for v in [c.first, c.count, c.level, c.up, c.down] { f.write_all(&v.to_le_bytes()).unwrap(); }
    }
    for t in &d.tris {
        let s = n.sample.get(t.face as usize).copied().unwrap_or(0);
        // Fixed triangles refer to source vertices directly.
        let v = if s & FIXED != 0 {
            let k = (s & !FIXED) as usize * 3;
            [r.i[k], r.i[k + 1], r.i[k + 2], u32::MAX]
        } else { [t.v[0], t.v[1], t.v[2], t.face] };
        for v in v { f.write_all(&v.to_le_bytes()).unwrap(); } }
    // The same triangles when fully changed. Meaningless for fixed ones.
    for t in &d.next { for v in [t.v[0], t.v[1], t.v[2], t.face] { f.write_all(&v.to_le_bytes()).unwrap(); } }
    for g in &d.groups { for v in [g.sphere.c[0], g.sphere.c[1], g.sphere.c[2], g.sphere.r, g.error, g.start] { f.write_all(&v.to_le_bytes()).unwrap(); } }
    for p in &d.spots { for v in p { f.write_all(&v.to_le_bytes()).unwrap(); } }
    for p in &n.positions { for v in p { f.write_all(&v.to_le_bytes()).unwrap(); } }
    // Per free face: the source vertex whose paint, normal and part it repeats.
    for v in &n.sample { f.write_all(&v.to_le_bytes()).unwrap(); }
    // Averaged faces: the same, then their own colour.
    for (t, &b) in d.tints.iter().zip(&d.base) {
        f.write_all(&n.sample[b as usize].to_le_bytes()).unwrap();
        for v in t.rgb { f.write_all(&v.to_le_bytes()).unwrap(); }
    }
}

fn ground(dir: &Path) -> Ground {
    let r = load(dir, 99);
    Ground::new(&r.v, &r.i)
}

fn construct(dir: &Path, out: &Path, only: &[usize]) {
    std::fs::create_dir_all(out).unwrap();
    println!("page,level,groups,clusters,triangles,cells,stuck,error_median_m,error_max_m,seconds");
    let threads = std::thread::available_parallelism().unwrap().get();
    let ground = ground(dir);
    let around = |lo, hi, out: &mut Vec<[V3; 3]>| ground.near(lo, hi, out);
    let all = Instant::now();
    // Largest first, several pages at once: the last groups of a page are few
    // and would leave most cores idle.
    let mut ids: Vec<usize> = (0..=22).filter(|i| only.is_empty() || only.contains(i)).collect();
    ids.sort_by_key(|i| (*i != 0, *i));
    let lines = parallel(&ids, 8, |&id| {
        use std::fmt::Write as _;
        let mut line = String::new();
        let r = load(dir, id);
        let height = |x: f32, z: f32| ground.height(x, z);
        let n = input(&r.v, &r.i, Some(&height));
        let now = Instant::now();
        let page = Page { positions: &n.positions, corners: &n.corners, face: &n.face, faces: &n.faces, around: Some(&around) };
        let d = build(&page, threads, Options::default());
        let s = now.elapsed().as_secs_f64();
        d.check().unwrap();
        writeln!(line, "{id},0,0,{},{},0,0,0,0,{s:.2}", d.clusters.iter().filter(|c| c.level == 0).count(), n.face.len()).unwrap();
        for (i, l) in d.levels.iter().enumerate() {
            writeln!(line, "{id},{},{},{},{},{},{},{:.4},{:.3},", i + 1, l.groups, l.clusters, l.triangles, l.cells, l.stuck, l.error_median, l.error_max).unwrap();
        }
        save(&out.join(format!("page{id:02}.lod")), &r, &n, &d);
        line
    });
    lines.iter().for_each(|l| print!("{l}"));
    eprintln!("all pages with files: {:.2} s", all.elapsed().as_secs_f64());
}

/// Only the cluster records of a saved hierarchy.
fn records(path: &Path) -> Vec<Cluster> {
    let b = std::fs::read(path).unwrap();
    assert_eq!(&b[..8], b"SKYLOD04");
    let n = u32::from_le_bytes(b[8..12].try_into().unwrap()) as usize;
    let f = |o: usize| f32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let s = |o: usize| Sphere { c: [f(o), f(o + 4), f(o + 8)], r: f(o + 12) };
    (0..n).map(|k| { let o = 44 + k * 76; Cluster { bounds: s(o), own: s(o + 16), parent: s(o + 32),
        error: f(o + 48), parent_error: f(o + 52), first: u(o + 56), count: u(o + 60), level: u(o + 64), up: u(o + 68), down: u(o + 72) } }).collect()
}

/// Triangles submitted after frustum culling, today and at several tolerances.
fn cut(dir: &Path, lod: &Path) {
    let raw = pages(dir);
    let all = parallel(&(0..=22).collect::<Vec<usize>>(), 12, |i| records(&lod.join(format!("page{i:02}.lod"))));
    let lens = Lens::new(39f32.to_radians(), view::W as f32, view::H as f32, view::H as f32);
    println!("serial,t,mode,tau_px,facade_tris,base_tris,clusters,select_ms");
    for v in view::load(VIEWS) {
        let count = |f: &dyn Fn(usize) -> u64| ((1..=22).map(f).sum::<u64>(), f(0));
        let now = count(&|i| submitted(&v, &raw[i]).iter().map(|t| u64::from(t.range[1] - t.range[0]) / 3).sum());
        println!("{},{},today,,{},{},,", v.serial, v.t, now.0, now.1);
        let planes = v.planes();
        for tau in [0., 0.25, 0.5, 1., 1.5, 2., 4.] {
            let eye = Eye { p: v.eye, gain: if tau == 0. { f32::INFINITY } else { lens.scale() / tau }, near: 0.55 };
            let t = Instant::now();
            let mut n = 0u64;
            let got: Vec<u64> = all.iter().map(|p| p.iter()
                .filter(|c| if tau == 0. { c.level == 0 } else { eye.takes(c) } && v.sees(&planes, c.bounds.c, c.bounds.r))
                .map(|c| { n += 1; u64::from(c.count) }).sum()).collect();
            println!("{},{},lod,{tau},{},{},{n},{:.2}", v.serial, v.t, got[1..].iter().sum::<u64>(), got[0], t.elapsed().as_secs_f64() * 1e3);
        }
    }
}

/// Do faces point outwards? Signed volume of every closed-looking part and
/// agreement between stored facing and winding.
fn winding(dir: &Path) {
    println!("page,parts,outward,inward,flat,facing_same,facing_opposite,facing_none");
    let ids: Vec<usize> = (0..=22).collect();
    for l in parallel(&ids, 12, |&id| {
        let r = load(dir, id);
        let n = input(&r.v, &r.i, None);
        let tris: Vec<sky_lod::simplify::Tri> = n.corners.chunks_exact(3).zip(&n.face).map(|(c, &face)| sky_lod::simplify::Tri { v: [c[0], c[1], c[2]], face }).collect();
        let part = sky_lod::simplify::parts(n.positions.len(), &tris);
        let mut acc = std::collections::HashMap::<u32, (V3, f64, f64)>::new();
        let mut face = [0u64; 3];
        for t in tris.iter().filter(|t| !n.faces[t.face as usize].fixed) {
            let [a, b, c] = t.v.map(|v| V3::of(n.positions[v as usize]));
            let e = acc.entry(part[t.v[0] as usize]).or_insert((a, 0., 0.));
            let g = (b - a).cross(c - a);
            e.1 += (a - e.0).dot(g) / 6.;
            e.2 += g.len() / 2.;
            let m = n.faces[t.face as usize].normal;
            let d = g.dot(V3(m[0] as f64, m[1] as f64, m[2] as f64));
            face[if m == [0; 3] { 2 } else if d > 0. { 0 } else { 1 }] += 1;
        }
        let mut k = [0u64; 3];
        for (_, v, a) in acc.values() { k[if v.abs() < 1e-3 * a.powf(1.5) { 2 } else if *v > 0. { 0 } else { 1 }] += 1; }
        format!("{id},{},{},{},{},{},{},{}", acc.len(), k[0], k[1], k[2], face[0], face[1], face[2])
    }) { println!("{l}"); }
}

/// How much of each page may not be reduced, and why.
fn held(dir: &Path) {
    println!("page,triangles,fixed_before,fixed_with_ground");
    let ground = ground(dir);
    for l in parallel(&(0..=22).collect::<Vec<usize>>(), 12, |&id| {
        let r = load(dir, id);
        let count = |n: Input| n.face.iter().filter(|&&f| n.faces[f as usize].fixed).count();
        format!("{id},{},{},{}", r.i.len() / 3, count(input(&r.v, &r.i, None)), count(input(&r.v, &r.i, Some(&|x, z| ground.height(x, z)))))
    }) { println!("{l}"); }
}

/// Does the recorded error hold? Sampled distance from the source surface to
/// a uniform cut and back, in multiples of the cut's error.
fn verify(dir: &Path, only: &[usize]) {
    use sky_lod::vec::on_triangle;
    println!("page,error_m,direction,samples,median,p99,p999,max,over_1_percent");
    let ground = ground(dir);
    for &id in only {
        let r = load(dir, id);
        let height = |x: f32, z: f32| ground.height(x, z);
        let n = input(&r.v, &r.i, Some(&height));
        let around = |lo, hi, out: &mut Vec<[V3; 3]>| ground.near(lo, hi, out);
        let d = build(&Page { positions: &n.positions, corners: &n.corners, face: &n.face, faces: &n.faces, around: Some(&around) }, 18, Options::default());
        let p = |v: u32| V3::of(n.positions[v as usize]);
        let source: Vec<[V3; 3]> = n.corners.chunks_exact(3).map(|c| [p(c[0]), p(c[1]), p(c[2])]).collect();
        for e in [0.25f32, 0.5, 1., 2.] {
            let cut: Vec<[V3; 3]> = d.level(e).flat_map(|c| d.triangles(c)).map(|t| t.v.map(p)).collect();
            for (name, from, to) in [("source_to_cut", &source, &cut), ("cut_to_source", &cut, &source)] {
                let h = (4. * e as f64).max(2.);
                let key = |q: V3| [(q.0 / h).floor() as i32, (q.1 / h).floor() as i32, (q.2 / h).floor() as i32];
                let mut grid = std::collections::HashMap::<[i32; 3], Vec<u32>>::new();
                for (i, t) in to.iter().enumerate() {
                    let (a, b) = (key(t[0].min(t[1]).min(t[2])), key(t[0].max(t[1]).max(t[2])));
                    for x in a[0]..=b[0] { for y in a[1]..=b[1] { for z in a[2]..=b[2] { grid.entry([x, y, z]).or_default().push(i as u32); } } }
                }
                // Area-weighted, repeatable samples.
                let area: Vec<f64> = from.iter().map(|t| (t[1] - t[0]).cross(t[2] - t[0]).len()).collect();
                let total: f64 = area.iter().sum();
                let count = 40000;
                let (mut i, mut acc) = (0, area[0]);
                let spots: Vec<V3> = (0..count).map(|k| {
                    let want = (k as f64 + 0.5) / count as f64 * total;
                    while acc < want && i + 1 < from.len() { i += 1; acc += area[i]; }
                    let (mut u, mut v) = ((k as f64 * 0.754877666).fract(), (k as f64 * 0.569840291).fract());
                    if u + v > 1. { (u, v) = (1. - u, 1. - v); }
                    from[i][0] + (from[i][1] - from[i][0]) * u + (from[i][2] - from[i][0]) * v
                }).collect();
                let mut far = parallel(&spots, 18, |&q| {
                    let k = key(q);
                    let mut best = 2. * h; // reported as "at least this"
                    for x in -2..=2 { for y in -2..=2 { for z in -2..=2 {
                        for &t in grid.get(&[k[0] + x, k[1] + y, k[2] + z]).into_iter().flatten() {
                            let [a, b, c] = to[t as usize];
                            best = best.min((on_triangle(q, a, b, c) - q).len());
                        }
                    } } }
                    best / e as f64
                });
                far.sort_unstable_by(f64::total_cmp);
                let at = |f: f64| far[((count - 1) as f64 * f) as usize];
                println!("{id},{e},{name},{count},{:.3},{:.3},{:.3},{:.3},{:.3}", at(0.5), at(0.99), at(0.999), at(1.), 100. * far.iter().filter(|&&x| x > 1.).count() as f64 / count as f64);
            }
        }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let dir = PathBuf::from(&a[1]);
    match a[0].as_str() {
        "survey" => survey(&dir),
        "verify" => verify(&dir, &a[2..].iter().map(|x| x.parse().unwrap()).collect::<Vec<_>>()),
        "held" => held(&dir),
        "winding" => winding(&dir),
        "claim" => claim(&dir),
        "cut" => cut(&dir, Path::new(&a[2])),
        "build" => construct(&dir, Path::new(&a[2]), &a[3..].iter().map(|x| x.parse().unwrap()).collect::<Vec<_>>()),
        _ => panic!("survey | claim | build"),
    }
    let _ = Lens::new(1., 1., 1., 1.);
}
