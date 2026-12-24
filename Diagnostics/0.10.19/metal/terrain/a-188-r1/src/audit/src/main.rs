//! A-stage audit · 2 m near-water candidates versus the 16 m triangles they replace.
//!
//! CPU only. Reads the frozen Build 188 sky-world sources through the public API and
//! replays the near-mesh rules of graphics/src/world.rs (terrain_vertex and
//! detailed_map, frozen SHA-256 776694ff…) without linking the graphics crate.
//! Nothing here touches GPU, devices or game data. Output: cells.csv, tiles.csv,
//! regions.csv, summary.txt, regression.txt in the directory given as argv[1].
use sky_world::relief::{self, coarse, coast_post, grid, patch, post, refine, NODES, STEP};
use sky_world::{eastern, kovik, plan, water, Pavement};
use std::fmt::Write as _;
use std::io::Write as _;
use std::time::Instant;

const SPAN: f32 = sky_world::HALF_EXTENT as f32;
const CELLS: usize = NODES - 1; // 3072 cells of 16 m per axis
const TILE: usize = 64; // 1024 m detailed tile
const SIDE: usize = CELLS / TILE; // 48
const S: usize = 33; // 0.5 m samples per cell axis, inclusive
const WAVE: f32 = 3.334; // waves.wgsl envelope incl. sunset gain (water.rs comment)

// ---- exact replica of graphics/src/world.rs::terrain_vertex (height and normal) ----
fn vertex(x: f32, z: f32) -> (f32, [f32; 3]) {
    let coast = x as i32 % 16 != 0 || z as i32 % 16 != 0;
    let y = if coast { coast_post(x, z) } else { post(x, z) };
    let r = if (y - water(x.into(), z.into()) as f32).abs() < 6. { 2. } else { 16. };
    let get = |a: f32, b: f32| {
        let (a, b) = (a.clamp(-SPAN, SPAN), b.clamp(-SPAN, SPAN));
        if r == 2. {
            coast_post(a, b)
        } else if coast {
            coarse(a.into(), b.into())
        } else {
            post(a, b)
        }
    };
    let n = norm([get(x - r, z) - get(x + r, z), r * 2., get(x, z - r) - get(x, z + r)]);
    (y, n)
}
fn norm(v: [f32; 3]) -> [f32; 3] {
    let l = (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt();
    [v[0] / l, v[1] / l, v[2] / l]
}
fn angle(a: [f32; 3], b: [f32; 3]) -> f32 {
    let d = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]).clamp(-1., 1.);
    d.acos().to_degrees()
}
fn cross(a: [f32; 3], b: [f32; 3]) -> [f32; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn node_h(g: &[f32], i: usize, j: usize) -> f32 {
    g[i + j * NODES]
}
fn origin(ci: usize, cj: usize) -> (f32, f32) {
    (ci as f32 * 16. - SPAN, cj as f32 * 16. - SPAN)
}
fn corners(g: &[f32], ci: usize, cj: usize) -> [f32; 4] {
    [node_h(g, ci, cj), node_h(g, ci + 1, cj), node_h(g, ci, cj + 1), node_h(g, ci + 1, cj + 1)]
}
fn refines(g: &[f32], ci: usize, cj: usize) -> bool {
    let (x, z) = origin(ci, cj);
    refine(x, z, corners(g, ci, cj))
}
fn skipped(g: &[f32], ci: usize, cj: usize) -> bool {
    corners(g, ci, cj).into_iter().fold(f32::MIN, f32::max) < -9.
}
/// Transition mask exactly as detailed_map: tile edges always fan.
fn mask_of(ci: usize, cj: usize, keep: &dyn Fn(usize, usize) -> bool) -> usize {
    let (k, n) = (ci % TILE, cj % TILE);
    let m0 = usize::from(n == 0 || !keep(ci, cj - 1));
    let m1 = usize::from(k == TILE - 1 || !keep(ci + 1, cj));
    let m2 = usize::from(n == TILE - 1 || !keep(ci, cj + 1));
    let m3 = usize::from(k == 0 || !keep(ci - 1, cj));
    m0 + 2 * m1 + 4 * m2 + 8 * m3
}

#[derive(Default, Clone)]
struct Cell {
    ci: usize,
    cj: usize,
    rendered: bool, // false when detailed_map skips the cell (all corners < -9 m)
    mask: usize,
    faces: usize,
    ref_verts: usize,
    // heights (m)
    dh_int49: f32,
    dh_all81: f32,
    dh_ref: f32,
    dh_edge: [f32; 4],
    dh_sample_max: f32,
    dh_sample_rms: f32,
    // normals (deg)
    n_shade_max: f32,
    n_face_max: f32,
    n_face_mean: f32,
    // waterline
    w_min: f32,
    w_range: f32,
    shore_ref: bool,
    shore_coarse: bool,
    flip_m2: [f32; 3], // levels -1, 0, +1 m
    wl_haus: f32,      // NaN when only one surface has a waterline
    wl_mean: f32,
    wave_band_m2: f32,  // area within ±WAVE of water where |dh|>5 cm
    tree_band_m2: f32,  // area with bank >= 3.8 m where |dh|>5 cm (grove.rs threshold)
    uncovered: usize,
    // protection flags
    city: bool,
    kovik_fixed: bool,
    airport_doc: bool,
    airport_pass: bool,
    airfield_reserve: bool,
    pavement: bool,
    eastern: bool,
    reserved: bool,
    locked: bool,
    plot: bool,
    lane: bool,
    centre: bool,
    studio: bool,
    channel: bool,
    cascade: bool,
    inland: bool,
    tile_edges: u32,
    refined_nbrs: u32,
    gen_us: f32,
}

fn audit_cell(g: &[f32], ci: usize, cj: usize) -> Cell {
    let (x, z) = origin(ci, cj);
    let h4 = corners(g, ci, cj);
    let rf = |a: usize, b: usize| refines(g, a, b);
    let mask = mask_of(ci, cj, &rf);
    let tri = patch(mask);
    let mut c = Cell { ci, cj, mask, rendered: !skipped(g, ci, cj), ..Default::default() };
    c.faces = tri.len() / 3;
    let mut used = [false; 81];
    for &i in tri {
        used[i as usize] = true;
    }
    c.ref_verts = used.iter().filter(|u| **u).count();

    // 81 lattice vertices, index v*9+u as pushed in detailed_map
    let t0 = Instant::now();
    let mut hv = [0f32; 81];
    let mut nv = [[0f32; 3]; 81];
    for v in 0..9 {
        for u in 0..9 {
            let (y, n) = vertex(x + 2. * u as f32, z + 2. * v as f32);
            hv[v * 9 + u] = y;
            nv[v * 9 + u] = n;
        }
    }
    c.gen_us = t0.elapsed().as_secs_f32() * 1e6;
    let mut wv = [0f32; 81];
    let mut cv = [0f32; 81];
    for v in 0..9 {
        for u in 0..9 {
            let (px, pz) = (x + 2. * u as f32, z + 2. * v as f32);
            wv[v * 9 + u] = water(px.into(), pz.into()) as f32;
            cv[v * 9 + u] = coarse(px.into(), pz.into());
        }
    }
    // corner normals: same terrain_vertex in coarse and refined cells
    let nc = [nv[0], nv[8], nv[72], nv[80]];
    let coarse_at = |s: f32, t: f32| {
        let (fu, fv) = (s / 16., t / 16.);
        if fu + fv <= 1. {
            h4[0] * (1. - fu - fv) + h4[1] * fu + h4[2] * fv
        } else {
            h4[3] * (fu + fv - 1.) + h4[1] * (1. - fv) + h4[2] * (1. - fu)
        }
    };
    let coarse_normal = |s: f32, t: f32| {
        let (fu, fv) = (s / 16., t / 16.);
        let (a, b, cc, w) = if fu + fv <= 1. {
            (nc[0], nc[1], nc[2], [1. - fu - fv, fu, fv])
        } else {
            (nc[3], nc[1], nc[2], [fu + fv - 1., 1. - fv, 1. - fu])
        };
        norm(std::array::from_fn(|k| a[k] * w[0] + b[k] * w[1] + cc[k] * w[2]))
    };
    let coarse_face = |s: f32, t: f32| {
        if s + t <= 16. {
            norm([-(h4[1] - h4[0]) / 16., 1., -(h4[2] - h4[0]) / 16.])
        } else {
            norm([-(h4[3] - h4[2]) / 16., 1., -(h4[3] - h4[1]) / 16.])
        }
    };

    // vertex height and shading normal errors
    for v in 0..9 {
        for u in 0..9 {
            let k = v * 9 + u;
            let d = (hv[k] - cv[k]).abs();
            c.dh_all81 = c.dh_all81.max(d);
            if (1..8).contains(&u) && (1..8).contains(&v) {
                c.dh_int49 = c.dh_int49.max(d);
            }
            if used[k] {
                c.dh_ref = c.dh_ref.max(d);
                let a = angle(nv[k], coarse_normal(2. * u as f32, 2. * v as f32));
                c.n_shade_max = c.n_shade_max.max(a);
            }
            for (e, on) in [v == 0, u == 8, v == 8, u == 0].into_iter().enumerate() {
                if on {
                    c.dh_edge[e] = c.dh_edge[e].max(d);
                }
            }
        }
    }
    // face normals of emitted triangles
    let pos = |i: u32| {
        let i = i as usize;
        [(i % 9) as f32 * 2., hv[i], (i / 9) as f32 * 2.]
    };
    let mut area_sum = 0f32;
    let mut weighted = 0f32;
    for t in tri.chunks_exact(3) {
        let [a, b, cc] = [pos(t[0]), pos(t[1]), pos(t[2])];
        let mut n = cross(
            [b[0] - a[0], b[1] - a[1], b[2] - a[2]],
            [cc[0] - a[0], cc[1] - a[1], cc[2] - a[2]],
        );
        if n[1] < 0. {
            n = [-n[0], -n[1], -n[2]];
        }
        let area = 0.5 * (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
        let (sx, sz) = ((a[0] + b[0] + cc[0]) / 3., (a[2] + b[2] + cc[2]) / 3.);
        let ang = angle(norm(n), coarse_face(sx, sz));
        c.n_face_max = c.n_face_max.max(ang);
        area_sum += area;
        weighted += area * ang;
    }
    c.n_face_mean = weighted / area_sum.max(1e-6);

    // 0.5 m sample raster of the emitted triangles (incl. transition fans)
    let mut href = [f32::NAN; S * S];
    for t in tri.chunks_exact(3) {
        let [a, b, cc] = [pos(t[0]), pos(t[1]), pos(t[2])];
        let lo = |p: f32, q: f32, r: f32| ((p.min(q).min(r)) * 2.).floor().max(0.) as usize;
        let hi = |p: f32, q: f32, r: f32| ((p.max(q).max(r)) * 2.).ceil().min(32.) as usize;
        let det = (b[0] - a[0]) * (cc[2] - a[2]) - (cc[0] - a[0]) * (b[2] - a[2]);
        for sj in lo(a[2], b[2], cc[2])..=hi(a[2], b[2], cc[2]) {
            for si in lo(a[0], b[0], cc[0])..=hi(a[0], b[0], cc[0]) {
                let (px, pz) = (si as f32 * 0.5, sj as f32 * 0.5);
                let s = ((px - a[0]) * (cc[2] - a[2]) - (pz - a[2]) * (cc[0] - a[0])) / det;
                let r = ((b[0] - a[0]) * (pz - a[2]) - (b[2] - a[2]) * (px - a[0])) / det;
                if s >= -1e-5 && r >= -1e-5 && s + r <= 1.00001 {
                    href[si + sj * S] = a[1] * (1. - s - r) + b[1] * s + cc[1] * r;
                }
            }
        }
    }
    let water_at = |s: f32, t: f32| {
        let (a, b) = (((s / 2.) as usize).min(7), ((t / 2.) as usize).min(7));
        let (fu, fv) = (s / 2. - a as f32, t / 2. - b as f32);
        let w = |u: usize, v: usize| wv[v * 9 + u];
        if fu + fv <= 1. {
            w(a, b) * (1. - fu - fv) + w(a + 1, b) * fu + w(a, b + 1) * fv
        } else {
            w(a + 1, b + 1) * (fu + fv - 1.) + w(a + 1, b) * (1. - fv) + w(a, b + 1) * (1. - fu)
        }
    };
    let mut dref = [0f32; S * S];
    let mut dco = [0f32; S * S];
    let mut sq = 0f64;
    for sj in 0..S {
        for si in 0..S {
            let k = si + sj * S;
            let (s, t) = (si as f32 * 0.5, sj as f32 * 0.5);
            let hc = coarse_at(s, t);
            let hr = if href[k].is_nan() {
                c.uncovered += 1;
                hc
            } else {
                href[k]
            };
            let w = water_at(s, t);
            dref[k] = hr - w;
            dco[k] = hc - w;
            let dh = hr - hc;
            c.dh_sample_max = c.dh_sample_max.max(dh.abs());
            sq += (dh as f64) * (dh as f64);
            // boundary samples count with quarter / half weight so area sums to 256 m²
            let wgt = 0.25 * if si == 0 || si == 32 { 0.5 } else { 1. } * if sj == 0 || sj == 32 { 0.5 } else { 1. };
            for (l, off) in [-1f32, 0., 1.].into_iter().enumerate() {
                if (dref[k] > off) != (dco[k] > off) {
                    c.flip_m2[l] += wgt;
                }
            }
            if dh.abs() > 0.05 && (dref[k].abs() < WAVE || dco[k].abs() < WAVE) {
                c.wave_band_m2 += wgt;
            }
            if dh.abs() > 0.05 && (dref[k] >= 3.8 || dco[k] >= 3.8) {
                c.tree_band_m2 += wgt;
            }
        }
    }
    c.dh_sample_rms = (sq / (S * S) as f64).sqrt() as f32;
    let boundary = |d: &[f32; S * S]| {
        let mut out = vec![];
        for sj in 0..S {
            for si in 0..S {
                let k = si + sj * S;
                let wet = d[k] <= 0.;
                let edge = (si + 1 < S && (d[k + 1] <= 0.) != wet) || (sj + 1 < S && (d[k + S] <= 0.) != wet);
                if edge {
                    out.push((si as f32 * 0.5 + 0.25, sj as f32 * 0.5 + 0.25));
                }
            }
        }
        out
    };
    let (br, bc) = (boundary(&dref), boundary(&dco));
    c.shore_ref = !br.is_empty();
    c.shore_coarse = !bc.is_empty();
    if br.is_empty() && bc.is_empty() {
        c.wl_haus = 0.;
        c.wl_mean = 0.;
    } else if br.is_empty() || bc.is_empty() {
        c.wl_haus = f32::NAN;
        c.wl_mean = f32::NAN;
    } else {
        let directed = |a: &[(f32, f32)], b: &[(f32, f32)]| {
            let mut mx = 0f32;
            let mut sum = 0f32;
            for p in a {
                let m = b.iter().map(|q| (p.0 - q.0).hypot(p.1 - q.1)).fold(f32::MAX, f32::min);
                mx = mx.max(m);
                sum += m;
            }
            (mx, sum / a.len() as f32)
        };
        let (m1, a1) = directed(&br, &bc);
        let (m2, a2) = directed(&bc, &br);
        c.wl_haus = m1.max(m2);
        c.wl_mean = 0.5 * (a1 + a2);
    }
    let (wmin, wmax) = wv.iter().fold((f32::MAX, f32::MIN), |(a, b), &w| (a.min(w), b.max(w)));
    c.w_min = wmin;
    c.w_range = wmax - wmin;

    // protection constraints (any lattice vertex unless noted)
    let (xo, zo) = (x as f64, z as f64);
    c.city = kovik::zone(xo, zo); // cell origin, as in the side-chat audit
    c.airport_doc = (x - 1010.).abs() < 690. && (z - 6200.).abs() < 2150.; // cell origin
    c.eastern = eastern::contains(xo, zo);
    for v in 0..9 {
        for u in 0..9 {
            let (px, pz) = (x + 2. * u as f32, z + 2. * v as f32);
            let (pu, pv) = (px as f64, pz as f64);
            let corner = (u == 0 || u == 8) && (v == 0 || v == 8);
            if !corner
                && kovik::zone(pu, pv)
                && (kovik::stage(pu, pv).is_some()
                    || kovik::height((pu / 16.).floor() * 16., (pv / 16.).floor() * 16.).is_some())
            {
                c.kovik_fixed = true;
            }
            if !corner && (px - 1010.).abs() < 714. && (pz - 6200.).abs() < 2180. {
                c.airport_pass = true;
            }
            c.airfield_reserve |= sky_world::airfield_reserve(px, pz);
            c.pavement |= sky_world::pavement(px, pz) != Pavement::Outside;
            c.reserved |= relief::reserved(px, pz);
            c.locked |= relief::locked(pu, pv);
            c.plot |= plan::on_plot(px, pz);
            c.lane |= plan::on_lane(px, pz);
            c.centre |= plan::in_centre(px, pz, 0.);
            c.studio |= plan::studio_cleared(px, pz);
        }
    }
    c.channel = c.w_range > 0.01;
    c.inland = wmin > 0.5 || wmax > 0.5;
    let tx = (ci / TILE) as f32 * 1024. - SPAN;
    let tz = (cj / TILE) as f32 * 1024. - SPAN;
    c.cascade = tx == 3072. && (tz == -5120. || tz == -6144.);
    let (k, n) = (ci % TILE, cj % TILE);
    c.tile_edges = [n == 0, k == TILE - 1, n == TILE - 1, k == 0].iter().filter(|b| **b).count() as u32;
    c.refined_nbrs = 4 - mask.count_ones();
    c
}

fn bits(c: &Cell) -> String {
    [c.city, c.kovik_fixed, c.airport_doc, c.airport_pass, c.airfield_reserve, c.pavement, c.eastern,
        c.reserved, c.locked, c.plot, c.lane, c.centre, c.studio, c.channel, c.cascade, c.inland]
        .iter()
        .map(|b| if *b { '1' } else { '0' })
        .collect()
}
const FLAGS: &str = "city,kovik_fixed,airport_doc,airport_pass,airfield_reserve,pavement,eastern,reserved,locked,plot,lane,centre,studio,channel,cascade,inland";

// Scenario predicates (diagnostic only, never applied to the game)
fn s1(c: &Cell) -> bool {
    c.dh_all81 <= 0.001 && c.flip_m2.iter().all(|f| *f == 0.)
}
fn s2(c: &Cell) -> bool {
    s1(c) && c.n_shade_max <= 1.0 && c.n_face_max <= 1.0
}
fn s3(c: &Cell) -> bool {
    c.dh_sample_max <= 0.05 && c.flip_m2.iter().all(|f| *f == 0.) && c.n_shade_max <= 2.0 && c.n_face_max <= 2.0
}

fn quant(v: &mut [f32], q: f32) -> f32 {
    let mut v: Vec<f32> = v.iter().copied().filter(|x| x.is_finite()).collect();
    if v.is_empty() {
        return f32::NAN;
    }
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[((v.len() - 1) as f32 * q).round() as usize]
}

fn main() {
    let out = std::path::PathBuf::from(std::env::args().nth(1).expect("output directory"));
    std::fs::create_dir_all(&out).unwrap();
    assert_eq!((STEP, NODES), (16, 3073));
    let t_all = Instant::now();
    let g = grid();
    let t_grid = t_all.elapsed().as_secs_f32();

    // ---- regression: side-chat rows (same frozen sources must reproduce) ----
    let mut a = [[0usize; 5]; 9];
    let add = |r: &mut [usize; 5], v: f32| {
        r[0] += 1;
        for (i, t) in [0.001, 0.1, 1., 5.].iter().enumerate() {
            if v.abs() > *t {
                r[i + 1] += 1;
            }
        }
    };
    for j in 0..NODES - 1 {
        for i in 0..NODES - 1 {
            let k = i + j * NODES;
            let x = i as f32 * 16. - 24576.;
            let z = j as f32 * 16. - 24576.;
            let h0 = g[k];
            if i % 2 + j % 2 > 0 && h0 as f64 > water(x as f64, z as f64) + 10. {
                let d = if j % 2 == 0 { 1 } else if i % 2 == 0 { NODES } else { NODES - 1 };
                let v = h0 - (g[k - d] + g[k + d]) * 0.5;
                add(&mut a[0], v);
                if h0 > 375. {
                    add(&mut a[1], v);
                }
            }
        }
    }

    // ---- candidate cells (all refine==true, incl. those detailed_map skips) ----
    let mut list = vec![];
    for cj in 0..CELLS {
        for ci in 0..CELLS {
            if refines(g, ci, cj) {
                list.push((ci, cj));
            }
        }
    }
    let threads = std::thread::available_parallelism().map_or(4, usize::from).min(10);
    let chunk = list.len().div_ceil(threads);
    let t_cells = Instant::now();
    let mut cells: Vec<Cell> = std::thread::scope(|s| {
        let hs: Vec<_> = list
            .chunks(chunk)
            .map(|part| s.spawn(move || part.iter().map(|&(i, j)| audit_cell(g, i, j)).collect::<Vec<_>>()))
            .collect();
        hs.into_iter().flat_map(|h| h.join().unwrap()).collect()
    });
    let t_cells = t_cells.elapsed().as_secs_f32();
    cells.sort_by_key(|c| (c.cj, c.ci));

    for c in &cells {
        let (int, all) = (c.dh_int49, c.dh_all81);
        add(&mut a[2], int);
        add(&mut a[6], all);
        if c.city {
            add(&mut a[3], int);
            add(&mut a[7], all);
        }
        if c.airport_doc {
            add(&mut a[4], int);
            add(&mut a[8], all);
        }
        let (x, z) = origin(c.ci, c.cj);
        let w = water(x as f64 + 8., z as f64 + 8.) as f32;
        let h = corners(g, c.ci, c.cj);
        if h.iter().any(|y| *y < w) && h.iter().any(|y| *y >= w) {
            add(&mut a[5], int);
        }
    }
    let expected: [[usize; 5]; 9] = [
        [4645304, 4190046, 3401439, 1279338, 274115],
        [2161541, 2076077, 1919033, 932707, 227943],
        [105923, 96147, 91124, 23356, 2773],
        [7043, 1807, 1521, 270, 25],
        [947, 0, 0, 0, 0],
        [40481, 36497, 35912, 11038, 911],
        [105923, 96400, 92701, 25263, 3119],
        [7043, 1966, 1662, 306, 33],
        [947, 0, 0, 0, 0],
    ];
    let mut reg = String::new();
    let mut pass = true;
    for (r, (got, want)) in a.iter().zip(expected.iter()).enumerate() {
        let ok = got == want;
        pass &= ok;
        writeln!(reg, "row{r} got={got:?} want={want:?} {}", if ok { "OK" } else { "DIFF" }).unwrap();
    }
    writeln!(reg, "regression {}", if pass { "PASS" } else { "FAIL" }).unwrap();
    std::fs::write(out.join("regression.txt"), &reg).unwrap();

    // ---- cells.csv ----
    let mut f = std::io::BufWriter::new(std::fs::File::create(out.join("cells.csv")).unwrap());
    writeln!(f, "tile,ci,cj,x,z,rendered,mask,faces,ref_verts,dh_int49,dh_all81,dh_ref,dh_e0_zmin,dh_e1_xmax,dh_e2_zmax,dh_e3_xmin,dh_sample_max,dh_sample_rms,n_shade_max_deg,n_face_max_deg,n_face_mean_deg,w_min,w_range,shore_ref,shore_coarse,flip_m2_lo1,flip_m2_0,flip_m2_hi1,wl_haus_m,wl_mean_m,wave_band_m2,tree_band_m2,uncovered,tile_edges,refined_nbrs,{FLAGS},flags,s1,s2,s3,gen_us").unwrap();
    for c in &cells {
        let (x, z) = origin(c.ci, c.cj);
        let tile = (c.cj / TILE) * SIDE + c.ci / TILE;
        let b = |v: bool| u8::from(v);
        let fl = bits(c);
        let fcols: Vec<String> = fl.chars().map(|ch| ch.to_string()).collect();
        writeln!(
            f,
            "{tile},{},{},{x},{z},{},{},{},{},{:.4},{:.4},{:.4},{:.4},{:.4},{:.4},{:.4},{:.4},{:.5},{:.3},{:.3},{:.3},{:.3},{:.3},{},{},{:.2},{:.2},{:.2},{},{},{:.2},{:.2},{},{},{},{},'{fl}',{},{},{},{:.1}",
            c.ci, c.cj, b(c.rendered), c.mask, c.faces, c.ref_verts, c.dh_int49, c.dh_all81, c.dh_ref,
            c.dh_edge[0], c.dh_edge[1], c.dh_edge[2], c.dh_edge[3], c.dh_sample_max, c.dh_sample_rms,
            c.n_shade_max, c.n_face_max, c.n_face_mean, c.w_min, c.w_range, b(c.shore_ref), b(c.shore_coarse),
            c.flip_m2[0], c.flip_m2[1], c.flip_m2[2],
            if c.wl_haus.is_nan() { "NA".into() } else { format!("{:.2}", c.wl_haus) },
            if c.wl_mean.is_nan() { "NA".into() } else { format!("{:.2}", c.wl_mean) },
            c.wave_band_m2, c.tree_band_m2, c.uncovered, c.tile_edges, c.refined_nbrs,
            fcols.join(","), b(s1(c)), b(s2(c)), b(s3(c)), c.gen_us
        )
        .unwrap();
    }
    drop(f);

    // ---- scenario face counts with neighbour masks recomputed ----
    let idx = |ci: usize, cj: usize| ci + cj * CELLS;
    let mut refined = vec![false; CELLS * CELLS];
    for c in &cells {
        refined[idx(c.ci, c.cj)] = true;
    }
    let mut demote: [Vec<bool>; 3] = std::array::from_fn(|_| vec![false; CELLS * CELLS]);
    for c in &cells {
        for (s, p) in [s1 as fn(&Cell) -> bool, s2, s3].iter().enumerate() {
            demote[s][idx(c.ci, c.cj)] = p(c);
        }
    }
    // per-tile: nonskipped cells, refined (rendered), faces now / S1 / S2 / S3 / all coarse, vertices now
    #[derive(Default, Clone, Copy)]
    struct T {
        cells: usize,
        refined: usize,
        faces: [usize; 5],
        verts: [usize; 4],
        cand: [usize; 3],
        max_dh: f32,
        city: usize,
        airport: usize,
        eastern: usize,
    }
    let mut tiles = vec![T::default(); SIDE * SIDE];
    let rendered_tile = |t: &T| t.cells > 0;
    for cj in 0..CELLS {
        for ci in 0..CELLS {
            if skipped(g, ci, cj) {
                continue;
            }
            let t = &mut tiles[(cj / TILE) * SIDE + ci / TILE];
            t.cells += 1;
            t.faces[4] += 2;
            let here = refined[idx(ci, cj)];
            if here {
                t.refined += 1;
                let m = mask_of(ci, cj, &|a, b| refined[idx(a, b)]);
                t.faces[0] += patch(m).len() / 3;
                t.verts[0] += 81;
            } else {
                t.faces[0] += 2;
            }
            for s in 0..3 {
                let keep = |a: usize, b: usize| refined[idx(a, b)] && !demote[s][idx(a, b)];
                if keep(ci, cj) {
                    t.faces[s + 1] += patch(mask_of(ci, cj, &keep)).len() / 3;
                    t.verts[s + 1] += 81;
                } else {
                    t.faces[s + 1] += 2;
                    if here {
                        t.cand[s] += 1;
                    }
                }
            }
        }
    }
    for c in cells.iter().filter(|c| c.rendered) {
        let t = &mut tiles[(c.cj / TILE) * SIDE + c.ci / TILE];
        t.max_dh = t.max_dh.max(c.dh_ref);
        t.city += usize::from(c.city);
        t.airport += usize::from(c.airport_doc);
        t.eastern += usize::from(c.eastern);
    }
    let mut f = std::io::BufWriter::new(std::fs::File::create(out.join("tiles.csv")).unwrap());
    writeln!(f, "tile,ti,tj,x0,z0,cells_drawn,cells_refined,faces_now,faces_s1,faces_s2,faces_s3,faces_all16m,verts_now,verts_s1,verts_s2,verts_s3,demote_s1,demote_s2,demote_s3,max_dh_ref,city_cells,airport_cells,eastern_cells").unwrap();
    for (id, t) in tiles.iter().enumerate().filter(|(_, t)| rendered_tile(t)) {
        let (ti, tj) = (id % SIDE, id / SIDE);
        let base = 4225; // 65×65 16 m nodes per detailed tile
        writeln!(
            f,
            "{id},{ti},{tj},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{:.4},{},{},{}",
            ti as f32 * 1024. - SPAN, tj as f32 * 1024. - SPAN, t.cells, t.refined,
            t.faces[0], t.faces[1], t.faces[2], t.faces[3], t.faces[4],
            base + t.verts[0], base + t.verts[1], base + t.verts[2], base + t.verts[3],
            t.cand[0], t.cand[1], t.cand[2], t.max_dh, t.city, t.airport, t.eastern
        )
        .unwrap();
    }
    drop(f);

    // ---- regions.csv ----
    type Pred = fn(&Cell) -> bool;
    let regions: [(&str, Pred); 7] = [
        ("all", |_| true),
        ("kovik_zone", |c| c.city),
        ("kovik_fixed", |c| c.kovik_fixed),
        ("airport_doc_rect", |c| c.airport_doc),
        ("airport_passthrough", |c| c.airport_pass),
        ("eastern", |c| c.eastern),
        ("other", |c| !c.city && !c.airport_pass && !c.eastern),
    ];
    // region face totals use per-cell faces, current and scenario masks
    let face_in = |c: &Cell, s: Option<usize>| -> usize {
        match s {
            None => c.faces,
            Some(s) => {
                let keep = |a: usize, b: usize| refined[idx(a, b)] && !demote[s][idx(a, b)];
                if keep(c.ci, c.cj) { patch(mask_of(c.ci, c.cj, &keep)).len() / 3 } else { 2 }
            }
        }
    };
    let mut f = std::io::BufWriter::new(std::fs::File::create(out.join("regions.csv")).unwrap());
    writeln!(f, "region,candidates,drawn,le1mm_int49,le1mm_all81,le1mm_ref,s1,s2,s3,faces_now,faces_s1,faces_s2,faces_s3,faces_all16m,dh_ref_p50,dh_ref_p95,dh_ref_max,n_shade_p50,n_shade_p95,n_shade_max,n_face_p95,n_face_max,flip0_cells,flip_any_cells,flip0_m2,wl_haus_p95,wl_haus_max,wl_appear_vanish,wave_band_m2,tree_band_m2,tile_edge_cells,channel_cells,reserved_cells,pavement_cells,locked_cells,uncovered_samples").unwrap();
    let mut summary = String::new();
    for (name, p) in regions {
        let sel: Vec<&Cell> = cells.iter().filter(|c| p(c)).collect();
        let drawn: Vec<&Cell> = sel.iter().copied().filter(|c| c.rendered).collect();
        let cnt = |q: &dyn Fn(&Cell) -> bool| drawn.iter().filter(|c| q(c)).count();
        let mut v = |m: &dyn Fn(&Cell) -> f32| drawn.iter().map(|c| m(c)).collect::<Vec<f32>>();
        let mut dh = v(&|c| c.dh_ref);
        let mut ns = v(&|c| c.n_shade_max);
        let mut nf = v(&|c| c.n_face_max);
        let mut wh = v(&|c| c.wl_haus);
        let sum_f = |s: Option<usize>| drawn.iter().map(|c| face_in(c, s)).sum::<usize>();
        let row = format!(
            "{name},{},{},{},{},{},{},{},{},{},{},{},{},{},{:.4},{:.4},{:.4},{:.2},{:.2},{:.2},{:.2},{:.2},{},{},{:.1},{:.2},{:.2},{},{:.1},{:.1},{},{},{},{},{},{}",
            sel.len(), drawn.len(),
            cnt(&|c| c.dh_int49 <= 0.001), cnt(&|c| c.dh_all81 <= 0.001), cnt(&|c| c.dh_ref <= 0.001),
            cnt(&s1), cnt(&s2), cnt(&s3),
            sum_f(None), sum_f(Some(0)), sum_f(Some(1)), sum_f(Some(2)), 2 * drawn.len(),
            quant(&mut dh, 0.5), quant(&mut dh, 0.95), quant(&mut dh, 1.0),
            quant(&mut ns, 0.5), quant(&mut ns, 0.95), quant(&mut ns, 1.0),
            quant(&mut nf, 0.95), quant(&mut nf, 1.0),
            cnt(&|c| c.flip_m2[1] > 0.), cnt(&|c| c.flip_m2.iter().any(|f| *f > 0.)),
            drawn.iter().map(|c| c.flip_m2[1]).sum::<f32>(),
            quant(&mut wh, 0.95), quant(&mut wh, 1.0), cnt(&|c| c.wl_haus.is_nan()),
            drawn.iter().map(|c| c.wave_band_m2).sum::<f32>(),
            drawn.iter().map(|c| c.tree_band_m2).sum::<f32>(),
            cnt(&|c| c.tile_edges > 0), cnt(&|c| c.channel), cnt(&|c| c.reserved),
            cnt(&|c| c.pavement), cnt(&|c| c.locked),
            drawn.iter().map(|c| c.uncovered).sum::<usize>()
        );
        writeln!(f, "{row}").unwrap();
        writeln!(summary, "{row}").unwrap();
    }
    drop(f);
    let total_faces_now: usize = tiles.iter().map(|t| t.faces[0]).sum();
    let total_all16: usize = tiles.iter().map(|t| t.faces[4]).sum();
    let head = format!(
        "grid_s={t_grid:.1} cells_s={t_cells:.1} threads={threads} candidates={} drawn={} tiles_drawn={} faces_near_all_tiles_now={total_faces_now} faces_near_all16m={total_all16}\n{reg}",
        cells.len(),
        cells.iter().filter(|c| c.rendered).count(),
        tiles.iter().filter(|t| rendered_tile(t)).count()
    );
    std::fs::write(out.join("summary.txt"), head + &summary).unwrap();
    print!("{}", std::fs::read_to_string(out.join("summary.txt")).unwrap());
    if !pass {
        std::process::exit(2);
    }
}
