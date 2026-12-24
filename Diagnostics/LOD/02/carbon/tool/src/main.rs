#![allow(unexpected_cfgs)]
use bytemuck::{Pod, Zeroable};
use metal::*;
use objc::{msg_send, sel, sel_impl};
use std::collections::HashMap;
use std::fs::{self, File};
use std::io::{BufWriter, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

const TG_SIZE: u64 = 256;
const W: usize = 1536;
const H: usize = 1081;
const COT: f32 = 2.823_912_9;
const NEAR: f32 = 0.55;
const WORLD_ANCHOR: [f32; 3] = [1500.0, 200.0, -3000.0];

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Params {
    side: [[f32; 4]; 4],
    w_row: [f32; 4],
    eye: [f32; 4],
    origin: [f32; 4],
    anchor: [f32; 4],
    num_tris: u32,
    num_blocks: u32,
    num_super: u32,
    mode_flags: u32,
}

#[derive(Clone, Copy)]
struct Tile {
    c: [f32; 3],
    r: f32,
    reach: f32,
    range: [u32; 2],
}

struct RawPage {
    _id: usize,
    v: Vec<[f32; 11]>,
    i: Vec<u32>,
    tiles: Vec<Tile>,
}

fn load_page(dir: &Path, id: usize) -> RawPage {
    let b = fs::read(dir.join(format!("page{id:02}.bin"))).expect("read page bin");
    assert_eq!(&b[..8], b"SKYPAGE1");
    let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let f = |o: usize| f32::from_le_bytes(b[o..o + 4].try_into().unwrap());
    let (nv, ni, nt) = (u(8) as usize, u(12) as usize, u(16) as usize);
    let mut o = 20;
    let v = (0..nv)
        .map(|k| std::array::from_fn(|j| f(o + k * 44 + j * 4)))
        .collect();
    o += nv * 44;
    let i = (0..ni).map(|k| u(o + k * 4)).collect();
    o += ni * 4;
    let tiles = (0..nt)
        .map(|k| {
            let q = o + k * 28;
            Tile {
                c: [f(q), f(q + 4), f(q + 8)],
                r: f(q + 12),
                reach: f(q + 16),
                range: [u(q + 20), u(q + 24)],
            }
        })
        .collect();
    assert_eq!(b.len(), o + nt * 28);
    RawPage { _id: id, v, i, tiles }
}

fn parallel_map<T: Sync, R: Send>(items: &[T], workers: usize, f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let next = AtomicUsize::new(0);
    let n = items.len();
    let out: Vec<std::sync::Mutex<Option<R>>> = (0..n).map(|_| std::sync::Mutex::new(None)).collect();
    std::thread::scope(|s| {
        for _ in 0..workers.min(n.max(1)) {
            s.spawn(|| loop {
                let idx = next.fetch_add(1, Ordering::Relaxed);
                if idx >= n {
                    break;
                }
                let val = f(&items[idx]);
                *out[idx].lock().unwrap() = Some(val);
            });
        }
    });
    out.into_iter().map(|m| m.into_inner().unwrap().unwrap()).collect()
}

#[derive(Clone)]
struct View {
    serial: u32,
    _t: f32,
    origin: [f32; 3],
    eye: [f32; 3],
    vp: [f32; 16],
}

fn load_views(path: &Path) -> Vec<View> {
    fs::read_to_string(path)
        .expect("read views.csv")
        .lines()
        .skip(1)
        .filter(|l| !l.trim().is_empty())
        .map(|l| {
            let c: Vec<&str> = l.split(',').collect();
            let f = |i: usize| c[i].parse::<f32>().unwrap();
            let vp: Vec<f32> = c[9]
                .split(' ')
                .map(|h| f32::from_bits(u32::from_str_radix(h, 16).unwrap()))
                .collect();
            View {
                serial: c[0].parse().unwrap(),
                _t: f(2),
                origin: [f(3), f(4), f(5)],
                eye: [f(6), f(7), f(8)],
                vp: vp.try_into().unwrap(),
            }
        })
        .collect()
}

impl View {
    fn row(&self, r: usize) -> [f32; 4] {
        [0, 1, 2, 3].map(|c| self.vp[c * 4 + r])
    }
    fn planes(&self) -> [[f32; 4]; 4] {
        let (x, y, w) = (self.row(0), self.row(1), self.row(3));
        [(1.0, x), (-1.0, x), (1.0, y), (-1.0, y)].map(|(s, a)| {
            let p: [f32; 4] = std::array::from_fn(|i| w[i] + s * a[i]);
            let l = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt();
            p.map(|v| v / l)
        })
    }
    fn sees_sphere(&self, planes: &[[f32; 4]; 4], c: [f32; 3], r: f32) -> bool {
        let q = [0, 1, 2].map(|i| c[i] - self.origin[i]);
        planes
            .iter()
            .all(|p| p[0] * q[0] + p[1] * q[1] + p[2] * q[2] + p[3] >= -r)
    }
    fn distance(&self, c: [f32; 3]) -> f32 {
        ((c[0] - self.eye[0]).powi(2) + (c[1] - self.eye[1]).powi(2) + (c[2] - self.eye[2]).powi(2)).sqrt()
    }
    fn clip(&self, p: [f32; 3]) -> [f64; 4] {
        let q = [0, 1, 2].map(|i| (p[i] - self.origin[i]) as f64);
        std::array::from_fn(|r| {
            (0..3).map(|c| self.vp[c * 4 + r] as f64 * q[c]).sum::<f64>() + self.vp[12 + r] as f64
        })
    }
    fn lens_scale(&self) -> f32 {
        let r1 = self.row(1);
        let cot = (r1[0] * r1[0] + r1[1] * r1[1] + r1[2] * r1[2]).sqrt();
        let cot = if cot > 0.1 { cot } else { COT };
        0.5 * cot * (H as f32)
    }
    fn translated(&self, delta: [f32; 3]) -> View {
        let mut out = self.clone();
        for k in 0..3 {
            out.eye[k] += delta[k];
            out.origin[k] += delta[k];
        }
        out
    }
}

fn clipped_area_px(v: [[f64; 4]; 3]) -> (bool, f64) {
    let d = |p: &[f64; 4], i: usize| match i {
        0 => p[3] + p[0],
        1 => p[3] - p[0],
        2 => p[3] + p[1],
        3 => p[3] - p[1],
        4 => p[2],
        _ => p[3] - p[2],
    };
    let mut poly: Vec<[f64; 4]> = v.to_vec();
    for i in 0..6 {
        if poly.iter().all(|p| d(p, i) >= 0.0) {
            continue;
        }
        let mut next = Vec::with_capacity(poly.len() + 1);
        for k in 0..poly.len() {
            let (a, b) = (poly[k], poly[(k + 1) % poly.len()]);
            let (da, db) = (d(&a, i), d(&b, i));
            if da >= 0.0 {
                next.push(a);
            }
            if (da < 0.0) != (db < 0.0) {
                let t = da / (da - db);
                next.push(std::array::from_fn(|j| a[j] + (b[j] - a[j]) * t));
            }
        }
        poly = next;
        if poly.len() < 3 {
            return (false, 0.0);
        }
    }
    let q: Vec<[f64; 2]> = poly
        .iter()
        .map(|p| [(p[0] / p[3] * 0.5 + 0.5) * W as f64, (0.5 - p[1] / p[3] * 0.5) * H as f64])
        .collect();
    let mut s = 0.0;
    for k in 1..q.len() - 1 {
        s += (q[k][0] - q[0][0]) * (q[k + 1][1] - q[0][1])
            - (q[k + 1][0] - q[0][0]) * (q[k][1] - q[0][1]);
    }
    (true, s.abs() * 0.5)
}

struct Ground {
    p: Vec<[f64; 3]>,
    tris: Vec<[u32; 3]>,
    cells: HashMap<(i32, i32), Vec<u32>>,
}

impl Ground {
    const CELL: f64 = 64.0;
    fn load(dir: &Path) -> Self {
        let r = load_page(dir, 99);
        let p: Vec<[f64; 3]> = r.v.iter().map(|v| [v[0] as f64, v[1] as f64, v[2] as f64]).collect();
        let tris: Vec<[u32; 3]> = r.i.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
        let mut cells: HashMap<(i32, i32), Vec<u32>> = HashMap::new();
        for (idx, t) in tris.iter().enumerate() {
            let [a, b, c] = t.map(|v| p[v as usize]);
            let lo_x = a[0].min(b[0]).min(c[0]);
            let hi_x = a[0].max(b[0]).max(c[0]);
            let lo_z = a[2].min(b[2]).min(c[2]);
            let hi_z = a[2].max(b[2]).max(c[2]);
            for x in Self::cell(lo_x)..=Self::cell(hi_x) {
                for z in Self::cell(lo_z)..=Self::cell(hi_z) {
                    cells.entry((x, z)).or_default().push(idx as u32);
                }
            }
        }
        Self { p, tris, cells }
    }
    fn cell(x: f64) -> i32 {
        (x / Self::CELL).floor() as i32
    }
    fn height(&self, x: f32, z: f32) -> Option<f32> {
        let (x, z) = (x as f64, z as f64);
        let mut top: Option<f64> = None;
        for &i in self.cells.get(&(Self::cell(x), Self::cell(z)))? {
            let [a, b, c] = self.tris[i as usize].map(|v| self.p[v as usize]);
            let e = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
            let f = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
            let det = e[0] * f[2] - e[2] * f[0];
            if det.abs() < 1e-9 {
                continue;
            }
            let (dx, dz) = (x - a[0], z - a[2]);
            let u = (dx * f[2] - dz * f[0]) / det;
            let v = (e[0] * dz - e[2] * dx) / det;
            if u >= -1e-6 && v >= -1e-6 && u + v <= 1.0 + 1e-6 {
                let y = a[1] + e[1] * u + f[1] * v;
                top = Some(top.map_or(y, |t| t.max(y)));
            }
        }
        top.map(|t| t as f32)
    }
}

fn tri_hugs_ground(v: [&[f32; 11]; 3], ground: &Ground) -> bool {
    let e = |a: usize, k: usize| v[a][k] - v[0][k];
    let n = [
        e(1, 1) * e(2, 2) - e(1, 2) * e(2, 1),
        e(1, 2) * e(2, 0) - e(1, 0) * e(2, 2),
        e(1, 0) * e(2, 1) - e(1, 1) * e(2, 0),
    ];
    let l = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
    let m = [0, 1, 2].map(|k| (v[0][k] + v[1][k] + v[2][k]) / 3.0);
    n[1].abs() > 0.7 * l && ground.height(m[0], m[2]).is_some_and(|h| (m[1] - h).abs() < 1.5)
}

fn classify_tri(v: [&[f32; 11]; 3], ground: Option<&Ground>) -> (bool, bool, bool) {
    // returns (is_fixed, is_gloss, is_hugs_paving)
    let (k, part) = (v[0][9], v[0][10]);
    let flat = v[0][3..] == v[1][3..] && v[0][3..] == v[2][3..];
    let base_free = flat
        && k.fract() == 0.0
        && (0.0..=127.0).contains(&k)
        && matches!(part, 1.0 | 3.0 | 3.5 | 8.0 | 9.0)
        && !(part == 3.5 && (24.0..=27.0).contains(&k));
    let hugs = base_free && ground.is_some_and(|g| tri_hugs_ground(v, g));
    let free = base_free && !hugs;
    let gloss = free && (part == 8.0 || (part == 3.5 && matches!(k as u8, 1..=5 | 32 | 37 | 54..=60 | 63)));
    (!free, gloss, hugs)
}

/// CPU exact match for Metal `eval_tri`
fn cpu_eval_tri(
    p0: [f32; 3],
    p1: [f32; 3],
    p2: [f32; 3],
    c: &Params,
    is_fixed: bool,
) -> (bool, [i32; 3], [i32; 3], [i32; 3], f32) {
    if (c.mode_flags & 1) != 0 {
        let q0 = [p0[0] - c.origin[0], p0[1] - c.origin[1], p0[2] - c.origin[2]];
        let q1 = [p1[0] - c.origin[0], p1[1] - c.origin[1], p1[2] - c.origin[2]];
        let q2 = [p2[0] - c.origin[0], p2[1] - c.origin[1], p2[2] - c.origin[2]];
        let dot3 = |a: &[f32; 4], q: &[f32; 3]| a[0] * q[0] + a[1] * q[1] + a[2] * q[2] + a[3];
        let w0 = dot3(&c.w_row, &q0);
        let w1 = dot3(&c.w_row, &q1);
        let w2 = dot3(&c.w_row, &q2);
        if w0 < 0.05 && w1 < 0.05 && w2 < 0.05 {
            return (false, [0; 3], [0; 3], [0; 3], 0.0);
        }
        for s in 0..4 {
            let pl = &c.side[s];
            if dot3(pl, &q0) < 0.0 && dot3(pl, &q1) < 0.0 && dot3(pl, &q2) < 0.0 {
                return (false, [0; 3], [0; 3], [0; 3], 0.0);
            }
        }
    }
    let d2 = |p: [f32; 3]| {
        let dx = p[0] - c.eye[0];
        let dy = p[1] - c.eye[1];
        let dz = p[2] - c.eye[2];
        dx * dx + dy * dy + dz * dz
    };
    let dist = d2(p0).min(d2(p1)).min(d2(p2)).sqrt().max(c.origin[3]);
    let raw_h = dist * c.eye[3];
    let (h, inv_h) = if (c.mode_flags & 2) != 0 {
        let hh = raw_h.max(1e-5);
        (hh, 1.0 / hh)
    } else {
        let e = raw_h.max(1e-5).log2().floor();
        (e.exp2(), (-e).exp2())
    };
    if (c.mode_flags & 8) != 0 && is_fixed {
        return (true, [0; 3], [1; 3], [2; 3], h);
    }
    let snap = |p: [f32; 3]| -> [i32; 3] {
        [
            ((p[0] - c.anchor[0]) * inv_h).floor() as i32,
            ((p[1] - c.anchor[1]) * inv_h).floor() as i32,
            ((p[2] - c.anchor[2]) * inv_h).floor() as i32,
        ]
    };
    let (g0, g1, g2) = (snap(p0), snap(p1), snap(p2));
    if g0 == g1 || g1 == g2 || g2 == g0 {
        return (false, g0, g1, g2, h);
    }
    if (c.mode_flags & 4) != 0 {
        let e1 = [(g1[0] - g0[0]) as f32, (g1[1] - g0[1]) as f32, (g1[2] - g0[2]) as f32];
        let e2 = [(g2[0] - g0[0]) as f32, (g2[1] - g0[1]) as f32, (g2[2] - g0[2]) as f32];
        let cr = [
            e1[1] * e2[2] - e1[2] * e2[1],
            e1[2] * e2[0] - e1[0] * e2[2],
            e1[0] * e2[1] - e1[1] * e2[0],
        ];
        if cr[0] * cr[0] + cr[1] * cr[1] + cr[2] * cr[2] < 0.25 {
            return (false, g0, g1, g2, h);
        }
    }
    (true, g0, g1, g2, h)
}

struct CityData {
    pages: Vec<RawPage>,
    base_vertex: Vec<u32>,
    pos_f4: Vec<[f32; 4]>,
    pos_f3: Vec<[f32; 3]>,
    welded_pos_f4: Vec<[f32; 4]>,
    welded_pos_f3: Vec<[f32; 3]>,
    weld_remap: Vec<u32>,
}

impl CityData {
    fn load(pages_dir: &Path) -> Self {
        let ids: Vec<usize> = (0..=22).collect();
        let pages = parallel_map(&ids, 12, |&id| load_page(pages_dir, id));
        let mut base_vertex = Vec::with_capacity(23);
        let total_v: usize = pages.iter().map(|p| p.v.len()).sum();
        let mut pos_f4 = Vec::with_capacity(total_v);
        let mut pos_f3 = Vec::with_capacity(total_v);
        let mut weld_map: HashMap<[u32; 3], u32> = HashMap::with_capacity(total_v / 2);
        let mut welded_pos_f4 = Vec::with_capacity(total_v / 2);
        let mut welded_pos_f3 = Vec::with_capacity(total_v / 2);
        let mut weld_remap = Vec::with_capacity(total_v);

        let mut cur_v = 0u32;
        for p in &pages {
            base_vertex.push(cur_v);
            for v in &p.v {
                let xyz = [v[0], v[1], v[2]];
                pos_f4.push([xyz[0], xyz[1], xyz[2], 1.0]);
                pos_f3.push(xyz);
                let key = xyz.map(|c| (c + 0.0).to_bits());
                let wid = *weld_map.entry(key).or_insert_with(|| {
                    let id = welded_pos_f4.len() as u32;
                    welded_pos_f4.push([xyz[0], xyz[1], xyz[2], 1.0]);
                    welded_pos_f3.push(xyz);
                    id
                });
                weld_remap.push(wid);
            }
            cur_v += p.v.len() as u32;
        }
        Self {
            pages,
            base_vertex,
            pos_f4,
            pos_f3,
            welded_pos_f4,
            welded_pos_f3,
            weld_remap,
        }
    }

    /// Build a tile-coherent index buffer of `target_tris` triangles for view `v`.
    /// Uniformly strides across the view's visible (`today` submitted) tiles first,
    /// then remaining city tiles if `target_tris` exceeds `today` submitted triangles.
    fn build_index_subset(&self, v: &View, target_tris: Option<usize>, only_today: bool, use_welded: bool) -> Vec<u32> {
        let planes = v.planes();
        let mut vis_tiles: Vec<(usize, Tile)> = Vec::new();
        let mut rest_tiles: Vec<(usize, Tile)> = Vec::new();
        for (pid, p) in self.pages.iter().enumerate() {
            for &t in &p.tiles {
                let ok = v.sees_sphere(&planes, t.c, t.r) && v.distance(t.c) <= t.reach + t.r;
                if ok {
                    vis_tiles.push((pid, t));
                } else if !only_today {
                    rest_tiles.push((pid, t));
                }
            }
        }
        let vis_tris: usize = vis_tiles.iter().map(|(_, t)| ((t.range[1] - t.range[0]) / 3) as usize).sum();
        let all_tris: usize = vis_tris
            + rest_tiles
                .iter()
                .map(|(_, t)| ((t.range[1] - t.range[0]) / 3) as usize)
                .sum::<usize>();
        let want = target_tris.unwrap_or(if only_today { vis_tris } else { all_tris }).min(all_tris);

        // Select tiles with deterministic uniform striding so near/mid/far distribution across all 23 pages is preserved
        let mut chosen_indices = Vec::with_capacity(want * 3);
        let append_from = |pool: &[(usize, Tile)], need_tris: usize, out: &mut Vec<u32>| {
            if need_tris == 0 || pool.is_empty() {
                return;
            }
            let pool_tris: usize = pool.iter().map(|(_, t)| ((t.range[1] - t.range[0]) / 3) as usize).sum();
            if need_tris >= pool_tris {
                for &(pid, t) in pool {
                    let bv = self.base_vertex[pid];
                    let slice = &self.pages[pid].i[t.range[0] as usize..t.range[1] as usize];
                    if use_welded {
                        out.extend(slice.iter().map(|&ix| self.weld_remap[(bv + ix) as usize]));
                    } else {
                        out.extend(slice.iter().map(|&ix| bv + ix));
                    }
                    if out.len() / 3 >= want {
                        out.truncate(want * 3);
                        return;
                    }
                }
                return;
            }
            // Uniformly stride tiles using Bresenham accumulator
            let n = pool.len();
            let mut used = vec![false; n];
            let ratio = (need_tris as f64 / pool_tris as f64).clamp(0.01, 1.0);
            let mut acc = 0.0f64;
            for (idx, &(pid, t)) in pool.iter().enumerate() {
                acc += ratio;
                if acc >= 0.5 {
                    acc -= 1.0;
                    used[idx] = true;
                    let bv = self.base_vertex[pid];
                    let slice = &self.pages[pid].i[t.range[0] as usize..t.range[1] as usize];
                    if use_welded {
                        out.extend(slice.iter().map(|&ix| self.weld_remap[(bv + ix) as usize]));
                    } else {
                        out.extend(slice.iter().map(|&ix| bv + ix));
                    }
                    if out.len() / 3 >= want {
                        out.truncate(want * 3);
                        return;
                    }
                }
            }
            // Top up any remaining triangles from unused tiles
            for (idx, &(pid, t)) in pool.iter().enumerate() {
                if !used[idx] {
                    let bv = self.base_vertex[pid];
                    let slice = &self.pages[pid].i[t.range[0] as usize..t.range[1] as usize];
                    if use_welded {
                        out.extend(slice.iter().map(|&ix| self.weld_remap[(bv + ix) as usize]));
                    } else {
                        out.extend(slice.iter().map(|&ix| bv + ix));
                    }
                    if out.len() / 3 >= want {
                        out.truncate(want * 3);
                        return;
                    }
                }
            }
        };

        let first_take = want.min(vis_tris);
        append_from(&vis_tiles, first_take, &mut chosen_indices);
        if chosen_indices.len() / 3 < want {
            let rem = want - chosen_indices.len() / 3;
            append_from(&rest_tiles, rem, &mut chosen_indices);
        }
        assert_eq!(chosen_indices.len(), want * 3);
        chosen_indices
    }
}

fn make_private_buffer<T: Pod>(d: &DeviceRef, q: &CommandQueueRef, data: &[T]) -> Buffer {
    let byte_len = (data.len() * std::mem::size_of::<T>()).max(16) as u64;
    let staging = d.new_buffer_with_data(
        data.as_ptr().cast(),
        byte_len,
        MTLResourceOptions::StorageModeShared,
    );
    let priv_buf = d.new_buffer(byte_len, MTLResourceOptions::StorageModePrivate);
    let cmd = q.new_command_buffer();
    let blit = cmd.new_blit_command_encoder();
    blit.copy_from_buffer(&staging, 0, &priv_buf, 0, byte_len);
    blit.end_encoding();
    cmd.commit();
    cmd.wait_until_completed();
    priv_buf
}

fn make_params(v: &View, num_tris: u32, tau_px: f32, cell_mul: f32, mode_flags: u32) -> Params {
    let num_blocks = num_tris.div_ceil(TG_SIZE as u32);
    let num_super = num_blocks.div_ceil(TG_SIZE as u32);
    assert!(num_super <= TG_SIZE as u32, "num_super {} exceeds 256", num_super);
    let cell_per_m = tau_px * cell_mul / v.lens_scale();
    Params {
        side: v.planes(),
        w_row: v.row(3),
        eye: [v.eye[0], v.eye[1], v.eye[2], cell_per_m],
        origin: [v.origin[0], v.origin[1], v.origin[2], NEAR],
        anchor: [WORLD_ANCHOR[0], WORLD_ANCHOR[1], WORLD_ANCHOR[2], 0.0],
        num_tris,
        num_blocks,
        num_super,
        mode_flags,
    }
}

#[derive(Clone, Copy)]
enum Stage {
    ReadIdx,
    ReadPosF3,
    ReadPosF4,
    SnapCull,
    CompactAtomic,
    CompactOrdered,
    CompactFrustum,
}

impl Stage {
    fn name(self) -> &'static str {
        match self {
            Stage::ReadIdx => "1a_read_idx_only",
            Stage::ReadPosF3 => "1b_read_idx_pos_f3",
            Stage::ReadPosF4 => "1c_read_idx_pos_f4",
            Stage::SnapCull => "2_snap_cull",
            Stage::CompactAtomic => "3a_compact_atomic",
            Stage::CompactOrdered => "3b_compact_ordered",
            Stage::CompactFrustum => "3c_frustum_snap_compact",
        }
    }
}

struct Pipelines {
    reset: ComputePipelineState,
    read_idx: ComputePipelineState,
    read_pos_f4: ComputePipelineState,
    read_pos_f3: ComputePipelineState,
    snap_cull: ComputePipelineState,
    compact_atomic: ComputePipelineState,
    mark_blocks: ComputePipelineState,
    scan_l1: ComputePipelineState,
    scan_l2: ComputePipelineState,
    scatter_ordered: ComputePipelineState,
}

impl Pipelines {
    fn new(d: &DeviceRef) -> Self {
        let opts = CompileOptions::new();
        opts.set_fast_math_enabled(false);
        let lib = d
            .new_library_with_source(include_str!("simplify.metal"), &opts)
            .expect("compile simplify.metal");
        let get = |name: &str| {
            let f = lib.get_function(name, None).unwrap_or_else(|e| panic!("{name}: {e}"));
            d.new_compute_pipeline_state_with_function(&f).unwrap()
        };
        Self {
            reset: get("k_reset_counter"),
            read_idx: get("k_read_idx"),
            read_pos_f4: get("k_read_pos_f4"),
            read_pos_f3: get("k_read_pos_f3"),
            snap_cull: get("k_snap_cull"),
            compact_atomic: get("k_compact_atomic"),
            mark_blocks: get("k_mark_blocks"),
            scan_l1: get("k_scan_level1"),
            scan_l2: get("k_scan_level2"),
            scatter_ordered: get("k_scatter_ordered"),
        }
    }
}

fn run_bench(pages_dir: &Path, views_path: &Path, out_dir: &Path, reps: usize, use_welded: bool) {
    let t0 = Instant::now();
    fs::create_dir_all(out_dir).unwrap();
    let city = CityData::load(pages_dir);
    let views = load_views(views_path);
    eprintln!(
        "Loaded 23 pages ({} raw verts, {} welded verts, {} tris) in {:.2}s",
        city.pos_f4.len(),
        city.welded_pos_f4.len(),
        city.pages.iter().map(|p| p.i.len() / 3).sum::<usize>(),
        t0.elapsed().as_secs_f64()
    );

    let d = Device::system_default().expect("Metal device");
    eprintln!("Metal GPU: {}", d.name());
    let q = d.new_command_queue();
    let pipes = Pipelines::new(&d);

    let pos_slice_f4 = if use_welded { &city.welded_pos_f4 } else { &city.pos_f4 };
    let pos_slice_f3 = if use_welded { &city.welded_pos_f3 } else { &city.pos_f3 };
    let gpu_pos_f4 = make_private_buffer(&d, &q, pos_slice_f4);
    let gpu_pos_f3 = make_private_buffer(&d, &q, pos_slice_f3);

    let max_tris: usize = city.pages.iter().map(|p| p.i.len() / 3).sum();
    let max_blocks = max_tris.div_ceil(TG_SIZE as usize);
    let max_super = max_blocks.div_ceil(TG_SIZE as usize);

    let buf_sink = d.new_buffer(64, MTLResourceOptions::StorageModeShared);
    let buf_counter = d.new_buffer(64, MTLResourceOptions::StorageModeShared);
    let buf_indirect = d.new_buffer(64, MTLResourceOptions::StorageModeShared);
    let buf_block_counts = d.new_buffer((max_blocks * 4) as u64, MTLResourceOptions::StorageModeShared);
    let buf_block_offsets = d.new_buffer((max_blocks * 4) as u64, MTLResourceOptions::StorageModePrivate);
    let buf_super_counts = d.new_buffer((max_super * 4).max(64) as u64, MTLResourceOptions::StorageModePrivate);
    let buf_super_offsets = d.new_buffer((max_super * 4).max(64) as u64, MTLResourceOptions::StorageModePrivate);
    let buf_bitmasks = d.new_buffer((max_blocks * 8 * 4) as u64, MTLResourceOptions::StorageModePrivate);
    let buf_dummy_fixed = d.new_buffer(64, MTLResourceOptions::StorageModePrivate);
    let buf_out_indices = d.new_buffer((max_tris * 12) as u64, MTLResourceOptions::StorageModePrivate);

    // Tolerance calibration: tau = 1.0 px, cell_mul = 2.0 with power-of-2 floor -> h in (1.0, 2.0] px (max 1D shift <= 1 px, mean ~0.72 px)
    let tau_px = 1.0f32;
    let cell_mul = 2.0f32;

    let scales: &[(Option<usize>, bool, &str)] = &[
        (Some(1_000_000), false, "1.0M"),
        (Some(4_000_000), false, "4.0M"),
        (Some(7_600_000), false, "7.6M"),
        (Some(12_000_000), false, "12.0M"),
        (None, true, "today_visible"),
        (None, false, "all23_12.26M"),
    ];

    let stages = [
        Stage::ReadIdx,
        Stage::ReadPosF3,
        Stage::ReadPosF4,
        Stage::SnapCull,
        Stage::CompactAtomic,
        Stage::CompactOrdered,
        Stage::CompactFrustum,
    ];

    let csv_name = if use_welded { "gpu_bench_welded.csv" } else { "gpu_bench.csv" };
    let mut csv = BufWriter::new(File::create(out_dir.join(csv_name)).unwrap());
    writeln!(
        csv,
        "serial,scale_label,input_tris,stage,reps,median_ms,p10_ms,p90_ms,min_ms,max_ms,surviving_tris,surviving_pct,vertex_layout"
    )
    .unwrap();

    println!(
        "{:<6} {:<14} {:>10} {:<24} {:>9} {:>9} {:>9} {:>10} {:>7}",
        "Serial", "Scale", "InputTris", "Stage", "MedianMs", "P10Ms", "P90Ms", "OutTris", "Out%"
    );

    for serial in [211u32, 325u32] {
        let v = views
            .iter()
            .find(|x| x.serial == serial)
            .expect("serial in views.csv");

        for &(target_opt, only_today, label) in scales {
            let indices = city.build_index_subset(v, target_opt, only_today, use_welded);
            let num_tris = (indices.len() / 3) as u32;
            let gpu_indices = make_private_buffer(&d, &q, &indices);

            let base_params = make_params(v, num_tris, tau_px, cell_mul, 4); // bit2: collinear check
            let frust_params = make_params(v, num_tris, tau_px, cell_mul, 4 | 1); // bit0: frustum + bit2: collinear

            let dispatch_stage = |cmd: &CommandBufferRef, st: Stage| {
                let p = if matches!(st, Stage::CompactFrustum) {
                    &frust_params
                } else {
                    &base_params
                };
                let p_bytes = std::mem::size_of::<Params>() as u64;
                let p_ptr = (p as *const Params).cast();
                let tg = MTLSize::new(TG_SIZE, 1, 1);
                let grid_blocks = MTLSize::new(p.num_blocks as u64, 1, 1);

                let enc = cmd.new_compute_command_encoder();
                match st {
                    Stage::ReadIdx => {
                        enc.set_compute_pipeline_state(&pipes.read_idx);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_bytes(1, p_bytes, p_ptr);
                        enc.set_buffer(2, Some(&buf_sink), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                    Stage::ReadPosF3 => {
                        enc.set_compute_pipeline_state(&pipes.read_pos_f3);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&gpu_pos_f3), 0);
                        enc.set_bytes(2, p_bytes, p_ptr);
                        enc.set_buffer(3, Some(&buf_sink), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                    Stage::ReadPosF4 => {
                        enc.set_compute_pipeline_state(&pipes.read_pos_f4);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&gpu_pos_f4), 0);
                        enc.set_bytes(2, p_bytes, p_ptr);
                        enc.set_buffer(3, Some(&buf_sink), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                    Stage::SnapCull => {
                        enc.set_compute_pipeline_state(&pipes.snap_cull);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&gpu_pos_f3), 0);
                        enc.set_bytes(2, p_bytes, p_ptr);
                        enc.set_buffer(3, Some(&buf_block_counts), 0);
                        enc.set_buffer(4, Some(&buf_dummy_fixed), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                    Stage::CompactAtomic => {
                        enc.set_compute_pipeline_state(&pipes.reset);
                        enc.set_buffer(0, Some(&buf_counter), 0);
                        enc.dispatch_thread_groups(MTLSize::new(1, 1, 1), MTLSize::new(32, 1, 1));

                        enc.set_compute_pipeline_state(&pipes.compact_atomic);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&gpu_pos_f3), 0);
                        enc.set_bytes(2, p_bytes, p_ptr);
                        enc.set_buffer(3, Some(&buf_counter), 0);
                        enc.set_buffer(4, Some(&buf_out_indices), 0);
                        enc.set_buffer(5, Some(&buf_dummy_fixed), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                    Stage::CompactOrdered | Stage::CompactFrustum => {
                        enc.set_compute_pipeline_state(&pipes.mark_blocks);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&gpu_pos_f3), 0);
                        enc.set_bytes(2, p_bytes, p_ptr);
                        enc.set_buffer(3, Some(&buf_bitmasks), 0);
                        enc.set_buffer(4, Some(&buf_block_counts), 0);
                        enc.set_buffer(5, Some(&buf_dummy_fixed), 0);
                        enc.dispatch_thread_groups(grid_blocks, tg);

                        enc.set_compute_pipeline_state(&pipes.scan_l1);
                        enc.set_buffer(0, Some(&buf_block_counts), 0);
                        enc.set_buffer(1, Some(&buf_block_offsets), 0);
                        enc.set_buffer(2, Some(&buf_super_counts), 0);
                        enc.set_bytes(3, p_bytes, p_ptr);
                        enc.dispatch_thread_groups(MTLSize::new(p.num_super as u64, 1, 1), tg);

                        enc.set_compute_pipeline_state(&pipes.scan_l2);
                        enc.set_buffer(0, Some(&buf_super_counts), 0);
                        enc.set_buffer(1, Some(&buf_super_offsets), 0);
                        enc.set_buffer(2, Some(&buf_counter), 0);
                        enc.set_buffer(3, Some(&buf_indirect), 0);
                        enc.set_bytes(4, p_bytes, p_ptr);
                        enc.dispatch_thread_groups(MTLSize::new(1, 1, 1), tg);

                        enc.set_compute_pipeline_state(&pipes.scatter_ordered);
                        enc.set_buffer(0, Some(&gpu_indices), 0);
                        enc.set_buffer(1, Some(&buf_bitmasks), 0);
                        enc.set_buffer(2, Some(&buf_block_offsets), 0);
                        enc.set_buffer(3, Some(&buf_super_offsets), 0);
                        enc.set_buffer(4, Some(&buf_out_indices), 0);
                        enc.set_bytes(5, p_bytes, p_ptr);
                        enc.dispatch_thread_groups(grid_blocks, tg);
                    }
                }
                enc.end_encoding();
            };

            // Verification pass against multi-threaded CPU reference!
            let tri_chunks: Vec<&[u32]> = indices.chunks_exact(3).collect();
            let cpu_surviving: u32 = parallel_map(&tri_chunks, 12, |t| {
                let p0 = pos_slice_f4[t[0] as usize];
                let p1 = pos_slice_f4[t[1] as usize];
                let p2 = pos_slice_f4[t[2] as usize];
                u32::from(
                    cpu_eval_tri(
                        [p0[0], p0[1], p0[2]],
                        [p1[0], p1[1], p1[2]],
                        [p2[0], p2[1], p2[2]],
                        &base_params,
                        false,
                    )
                    .0,
                )
            })
            .into_iter()
            .sum();

            let mut surv_no_frust = 0u32;
            let mut surv_frust = 0u32;
            objc::rc::autoreleasepool(|| {
                // Verify SnapCull, CompactAtomic, CompactOrdered match CPU exact count
                for st in [Stage::SnapCull, Stage::CompactAtomic, Stage::CompactOrdered, Stage::CompactFrustum] {
                    let cmd = q.new_command_buffer();
                    dispatch_stage(cmd, st);
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                    match st {
                        Stage::SnapCull => {
                            let bc = unsafe {
                                std::slice::from_raw_parts(
                                    buf_block_counts.contents().cast::<u32>(),
                                    base_params.num_blocks as usize,
                                )
                            };
                            let s: u32 = bc.iter().sum();
                            assert_eq!(s, cpu_surviving, "SnapCull mismatch GPU={} CPU={}", s, cpu_surviving);
                            surv_no_frust = s;
                        }
                        Stage::CompactAtomic => {
                            let s = unsafe { *buf_counter.contents().cast::<u32>() };
                            assert_eq!(s, cpu_surviving, "CompactAtomic mismatch GPU={} CPU={}", s, cpu_surviving);
                        }
                        Stage::CompactOrdered => {
                            let s = unsafe { *buf_counter.contents().cast::<u32>() };
                            assert_eq!(s, cpu_surviving, "CompactOrdered mismatch GPU={} CPU={}", s, cpu_surviving);
                            // Also spot-check compacted output buffer contents on 1.0M scale bit-for-bit against CPU
                            if num_tris == 1_000_000 && s > 0 {
                                let byte_n = (s as u64) * 12;
                                let readback = d.new_buffer(byte_n, MTLResourceOptions::StorageModeShared);
                                let cb = q.new_command_buffer();
                                let bl = cb.new_blit_command_encoder();
                                bl.copy_from_buffer(&buf_out_indices, 0, &readback, 0, byte_n);
                                bl.end_encoding();
                                cb.commit();
                                cb.wait_until_completed();
                                let gpu_out = unsafe {
                                    std::slice::from_raw_parts(readback.contents().cast::<u32>(), (s as usize) * 3)
                                };
                                let mut cpu_out = Vec::with_capacity((s as usize) * 3);
                                for t in indices.chunks_exact(3) {
                                    let p0 = pos_slice_f4[t[0] as usize];
                                    let p1 = pos_slice_f4[t[1] as usize];
                                    let p2 = pos_slice_f4[t[2] as usize];
                                    if cpu_eval_tri(
                                        [p0[0], p0[1], p0[2]],
                                        [p1[0], p1[1], p1[2]],
                                        [p2[0], p2[1], p2[2]],
                                        &base_params,
                                        false,
                                    )
                                    .0
                                    {
                                        cpu_out.extend_from_slice(t);
                                    }
                                }
                                assert_eq!(gpu_out, cpu_out.as_slice(), "Bit-for-bit compacted index check failed!");
                            }
                        }
                        Stage::CompactFrustum => {
                            surv_frust = unsafe { *buf_counter.contents().cast::<u32>() };
                        }
                        _ => {}
                    }
                }
            });

            // Warmup (5 rounds across all stages)
            for _ in 0..5 {
                objc::rc::autoreleasepool(|| {
                    for &st in &stages {
                        let cmd = q.new_command_buffer();
                        dispatch_stage(cmd, st);
                        cmd.commit();
                        cmd.wait_until_completed();
                    }
                });
            }

            // Interleaved timed repetitions (forward on even reps, reverse on odd reps)
            let mut times: Vec<Vec<f64>> = vec![Vec::with_capacity(reps); stages.len()];
            for rep in 0..reps {
                objc::rc::autoreleasepool(|| {
                    for k in 0..stages.len() {
                        let si = if rep % 2 == 0 { k } else { stages.len() - 1 - k };
                        let st = stages[si];
                        let cmd = q.new_command_buffer();
                        dispatch_stage(cmd, st);
                        cmd.commit();
                        cmd.wait_until_completed();
                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                        let (a, b): (f64, f64) =
                            unsafe { (msg_send![cmd, GPUStartTime], msg_send![cmd, GPUEndTime]) };
                        assert!(a > 0.0 && b > a);
                        times[si].push((b - a) * 1e3);
                    }
                });
            }

            for (si, &st) in stages.iter().enumerate() {
                let mut v_ms = times[si].clone();
                v_ms.sort_by(f64::total_cmp);
                let n = v_ms.len();
                let med = if n % 2 == 1 {
                    v_ms[n / 2]
                } else {
                    0.5 * (v_ms[n / 2 - 1] + v_ms[n / 2])
                };
                let p10 = v_ms[((n - 1) as f64 * 0.10).round() as usize];
                let p90 = v_ms[((n - 1) as f64 * 0.90).round() as usize];
                let min_v = v_ms[0];
                let max_v = v_ms[n - 1];
                let out_tris = match st {
                    Stage::ReadIdx | Stage::ReadPosF3 | Stage::ReadPosF4 => num_tris,
                    Stage::CompactFrustum => surv_frust,
                    _ => surv_no_frust,
                };
                let pct = 100.0 * (out_tris as f64) / (num_tris as f64);
                let layout = if use_welded { "welded_9.85M" } else { "raw_21.83M" };
                println!(
                    "{:<6} {:<14} {:>10} {:<24} {:>9.3} {:>9.3} {:>9.3} {:>10} {:>6.1}%",
                    serial,
                    label,
                    num_tris,
                    st.name(),
                    med,
                    p10,
                    p90,
                    out_tris,
                    pct
                );
                writeln!(
                    csv,
                    "{},{},{},{},{},{:.4},{:.4},{:.4},{:.4},{:.4},{},{:.2},{}",
                    serial,
                    label,
                    num_tris,
                    st.name(),
                    n,
                    med,
                    p10,
                    p90,
                    min_v,
                    max_v,
                    out_tris,
                    pct,
                    layout
                )
                .unwrap();
            }
        }
    }
    csv.flush().unwrap();
}

fn run_quality(pages_dir: &Path, views_path: &Path, out_dir: &Path) {
    fs::create_dir_all(out_dir).unwrap();
    let t0 = Instant::now();
    let ids: Vec<usize> = (0..=22).collect();
    let pages = parallel_map(&ids, 12, |&id| load_page(pages_dir, id));
    let ground = Ground::load(pages_dir);
    let views = load_views(views_path);
    eprintln!("Loaded 23 pages + terrain page99 in {:.2}s", t0.elapsed().as_secs_f64());

    // Precompute per-page welded positions, connected part sizes, and triangle flags (fixed, gloss, hugs)
    struct PageMeta {
        welded_ids: Vec<u32>,
        part_size_per_tri: Vec<u32>,
        flags_per_tri: Vec<(bool, bool, bool)>, // (fixed, gloss, hugs)
    }

    let metas: Vec<PageMeta> = parallel_map(&pages, 12, |p| {
        let mut map: HashMap<[u32; 3], u32> = HashMap::with_capacity(p.v.len() / 2);
        let mut nw = 0u32;
        let welded_ids: Vec<u32> = p
            .v
            .iter()
            .map(|v| {
                let key = [v[0], v[1], v[2]].map(|c| (c + 0.0).to_bits());
                *map.entry(key).or_insert_with(|| {
                    let id = nw;
                    nw += 1;
                    id
                })
            })
            .collect();

        // Union-find over welded vertices for connected part triangle counts
        let mut parent: Vec<u32> = (0..nw).collect();
        fn find(parent: &mut [u32], mut x: u32) -> u32 {
            while parent[x as usize] != x {
                let gp = parent[parent[x as usize] as usize];
                parent[x as usize] = gp;
                x = gp;
            }
            x
        }
        for tri in p.i.chunks_exact(3) {
            let a = find(&mut parent, welded_ids[tri[0] as usize]);
            let b = find(&mut parent, welded_ids[tri[1] as usize]);
            let c = find(&mut parent, welded_ids[tri[2] as usize]);
            parent[b as usize] = a;
            parent[c as usize] = a;
        }
        let mut counts = vec![0u32; nw as usize];
        let mut roots = Vec::with_capacity(p.i.len() / 3);
        for tri in p.i.chunks_exact(3) {
            let r = find(&mut parent, welded_ids[tri[0] as usize]);
            counts[r as usize] += 1;
            roots.push(r);
        }
        let part_size_per_tri: Vec<u32> = roots.into_iter().map(|r| counts[r as usize]).collect();
        let flags_per_tri: Vec<(bool, bool, bool)> = p
            .i
            .chunks_exact(3)
            .map(|tri| {
                let v = [
                    &p.v[tri[0] as usize],
                    &p.v[tri[1] as usize],
                    &p.v[tri[2] as usize],
                ];
                classify_tri(v, Some(&ground))
            })
            .collect();

        PageMeta {
            welded_ids,
            part_size_per_tri,
            flags_per_tri,
        }
    });

    // 1. Remaining triangle count comparison against hierarchy LOD (serial 211 & 325)
    let mut f_counts = BufWriter::new(File::create(out_dir.join("quality_counts.csv")).unwrap());
    writeln!(
        f_counts,
        "serial,scope,grid_mode,cell_px_mul,respect_fixed,input_tris,surviving_tris,unique_cell_tris,zfight_dup_tris,facade_tris,base_tris,hierarchy_1px_tris,ratio_vs_hierarchy"
    )
    .unwrap();

    let configs: &[(&str, u32, f32, bool)] = &[
        ("pow2_cell_1.0px", 4, 1.0, false),
        ("pow2_strict3d_1.15px", 4, 1.1547005, false),
        ("pow2_halfcell_1px_cell2px", 4, 2.0, false),
        ("pow2_halfcell_1px_fixed_locked", 4 | 8, 2.0, true),
        ("continuous_cell_1.0px", 4 | 2, 1.0, false),
        ("continuous_halfcell_1px_cell2px", 4 | 2, 2.0, false),
        ("pow2_cell_4.0px_2px_tol", 4, 4.0, false),
    ];

    println!("\n=== 1. Remaining Triangle Counts vs Hierarchy (tau ~ 1px) ===");
    for &(serial, hier_tris) in &[(211u32, 2_825_132u64), (325u32, 2_306_816u64)] {
        let v = views.iter().find(|x| x.serial == serial).unwrap();
        let planes = v.planes();

        for &(scope_name, only_today) in &[("all23_frustum", false), ("today_reach_tiles", true)] {
            for &(cfg_name, base_flags, cell_mul, lock_fixed) in configs {
                let flags = if only_today { base_flags } else { base_flags | 1 };
                let params = make_params(v, 1, 1.0, cell_mul, flags);

                let per_page: Vec<(u64, u64, u64, u64)> = parallel_map(&(0..=22).collect::<Vec<_>>(), 12, |&pid| {
                    let page = &pages[pid];
                    let meta = &metas[pid];
                    let mut in_cnt = 0u64;
                    let mut surv_cnt = 0u64;
                    let mut seen_cells: std::collections::HashSet<([i32; 3], [i32; 3], [i32; 3], i32)> =
                        std::collections::HashSet::new();
                    let mut dup_cnt = 0u64;

                    for t in &page.tiles {
                        if only_today && !(v.sees_sphere(&planes, t.c, t.r) && v.distance(t.c) <= t.reach + t.r) {
                            continue;
                        }
                        for ti in (t.range[0] as usize / 3)..(t.range[1] as usize / 3) {
                            in_cnt += 1;
                            let tri = &page.i[ti * 3..ti * 3 + 3];
                            let p0 = [page.v[tri[0] as usize][0], page.v[tri[0] as usize][1], page.v[tri[0] as usize][2]];
                            let p1 = [page.v[tri[1] as usize][0], page.v[tri[1] as usize][1], page.v[tri[1] as usize][2]];
                            let p2 = [page.v[tri[2] as usize][0], page.v[tri[2] as usize][1], page.v[tri[2] as usize][2]];
                            let is_fixed = meta.flags_per_tri[ti].0;
                            let (keep, g0, g1, g2, h) = cpu_eval_tri(p0, p1, p2, &params, is_fixed);
                            if keep {
                                surv_cnt += 1;
                                if !(lock_fixed && is_fixed) {
                                    let mut key_g = [g0, g1, g2];
                                    key_g.sort_unstable();
                                    let h_bits = h.to_bits() as i32;
                                    if !seen_cells.insert((key_g[0], key_g[1], key_g[2], h_bits)) {
                                        dup_cnt += 1;
                                    }
                                }
                            }
                        }
                    }
                    (in_cnt, surv_cnt, surv_cnt - dup_cnt, dup_cnt)
                });

                let input_tris: u64 = per_page.iter().map(|x| x.0).sum();
                let surviving_tris: u64 = per_page.iter().map(|x| x.1).sum();
                let unique_tris: u64 = per_page.iter().map(|x| x.2).sum();
                let dup_tris: u64 = per_page.iter().map(|x| x.3).sum();
                let base_tris = per_page[0].1;
                let facade_tris: u64 = per_page[1..].iter().map(|x| x.1).sum();
                let ratio = surviving_tris as f64 / hier_tris as f64;

                println!(
                    "serial={} {:<18} {:<32} in={:>9} out={:>9} (dup={:>7}) vs_hier={:.2}x",
                    serial, scope_name, cfg_name, input_tris, surviving_tris, dup_tris, ratio
                );
                writeln!(
                    f_counts,
                    "{},{},{},{:.4},{},{},{},{},{},{},{},{},{:.3}",
                    serial,
                    scope_name,
                    cfg_name,
                    cell_mul,
                    lock_fixed,
                    input_tris,
                    surviving_tris,
                    unique_tris,
                    dup_tris,
                    facade_tris,
                    base_tris,
                    hier_tris,
                    ratio
                )
                .unwrap();
            }
        }
    }
    f_counts.flush().unwrap();

    // 2. Quantify Visual Defects on Serial 211 & 325 (today visible tiles, tau ~ 1px: pow2 cell_mul=2.0 & continuous cell_mul=1.44)
    let mut f_defects = BufWriter::new(File::create(out_dir.join("quality_defects.csv")).unwrap());
    writeln!(f_defects, "serial,grid_mode,metric,value,unit,notes").unwrap();

    println!("\n=== 2. Quantifying Visual Defects (Grid Popping, Wall Shift, Cracks, Color Loss) ===");
    for &serial in &[211u32, 325u32] {
        let v = views.iter().find(|x| x.serial == serial).unwrap();
        // Forward direction along flight trajectory (from 211 -> 325)
        let v_a = views.iter().find(|x| x.serial == 211).unwrap();
        let v_b = views.iter().find(|x| x.serial == 325).unwrap();
        let dir_raw = [v_b.eye[0] - v_a.eye[0], v_b.eye[1] - v_a.eye[1], v_b.eye[2] - v_a.eye[2]];
        let dir_len = (dir_raw[0] * dir_raw[0] + dir_raw[1] * dir_raw[1] + dir_raw[2] * dir_raw[2]).sqrt();
        let fwd = [dir_raw[0] / dir_len, dir_raw[1] / dir_len, dir_raw[2] / dir_len];
        let switch_step_m = if serial == 211 { 6.034f32 } else { 6.868f32 }; // exact travel_m in switch.csv

        let planes = v.planes();

        for &(mode_name, mode_flags, cell_mul) in &[
            ("pow2_halfcell_1px", 4u32, 2.0f32),
            ("pow2_strict_1px", 4u32, 1.1547005f32),
            ("continuous_1.44px", 4u32 | 2u32, 1.442695f32),
        ] {
            let p_curr = make_params(v, 1, 1.0, cell_mul, mode_flags);
            let v_step_1frame60 = v.translated([fwd[0] * 3.1, fwd[1] * 3.1, fwd[2] * 3.1]); // ~186 m/s @ 60Hz = 3.1m
            let v_step_switch = v.translated([fwd[0] * switch_step_m, fwd[1] * switch_step_m, fwd[2] * switch_step_m]);
            let p_next_60 = make_params(&v_step_1frame60, 1, 1.0, cell_mul, mode_flags);
            let p_next_sw = make_params(&v_step_switch, 1, 1.0, cell_mul, mode_flags);

            // Analyze across all visible `today` tiles
            let mut total_in_screen = 0u64;
            let mut surv_in_screen = 0u64;
            let mut culled_in_screen = 0u64;

            // Wall backward shift & normal tilt
            let mut back_shift_2cm = 0u64;
            let mut back_shift_10cm = 0u64;
            let mut back_shift_area_px = 0.0f64;
            let mut total_surv_area_px = 0.0f64;
            let mut normal_tilts_deg: Vec<f64> = Vec::new();
            let mut gloss_tilts_deg: Vec<f64> = Vec::new();
            let mut abs_shifts_m: Vec<f64> = Vec::new();
            let mut paving_total = 0u64;
            let mut paving_sunk_5cm = 0u64;

            // Long-thin culled strips (holes!)
            let mut culled_span_gt_3px = 0u64;
            let mut culled_span_gt_8px = 0u64;
            let mut culled_area_gt_1px = 0u64;
            let mut culled_lost_area_px = 0.0f64;

            // Temporal popping (1 frame @ 60Hz = 3.1m, and switch.csv ~6.4m)
            let mut vertex_jumped_1f = 0u64;
            let mut alive_flipped_1f = 0u64;
            let mut vertex_jumped_sw = 0u64;
            let mut alive_flipped_sw = 0u64;
            let mut jump_px_list: Vec<f64> = Vec::new();

            // Shared-edge cracks
            let mut shared_edges_total = 0u64;
            let mut shared_edges_cracked = 0u64;

            // Color loss (small parts & tile RGB shift)
            let mut culled_small_parts = 0u64;
            let mut tile_rgb_shifts: Vec<f64> = Vec::new();
            let mut high_contrast_deleted_area_px = 0.0f64;

            for pid in 0..=22 {
                let page = &pages[pid];
                let meta = &metas[pid];
                // Track shared welded edges among surviving triangles within this page
                // key: (min_w, max_w) -> snapped endpoints ([i32;3], [i32;3], h_bits)
                let mut edge_map: HashMap<(u32, u32), ([f32; 3], [f32; 3])> = HashMap::new();

                for t in &page.tiles {
                    if !(v.sees_sphere(&planes, t.c, t.r) && v.distance(t.c) <= t.reach + t.r) {
                        continue;
                    }
                    let mut orig_rgb_area = [0.0f64; 3];
                    let mut orig_w_sum = 0.0f64;
                    let mut surv_rgb_area = [0.0f64; 3];
                    let mut surv_w_sum = 0.0f64;

                    // Find dominant large-surface color in tile (parts > 12 tris)
                    let mut dom_rgb = [0.0f64; 3];
                    let mut dom_a = 0.0f64;
                    for ti in (t.range[0] as usize / 3)..(t.range[1] as usize / 3) {
                        if meta.part_size_per_tri[ti] > 12 {
                            let tri = &page.i[ti * 3..ti * 3 + 3];
                            let v0 = &page.v[tri[0] as usize];
                            let v1 = &page.v[tri[1] as usize];
                            let v2 = &page.v[tri[2] as usize];
                            let e1 = [v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]];
                            let e2 = [v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]];
                            let cr = [
                                e1[1] * e2[2] - e1[2] * e2[1],
                                e1[2] * e2[0] - e1[0] * e2[2],
                                e1[0] * e2[1] - e1[1] * e2[0],
                            ];
                            let a3d = 0.5 * ((cr[0] * cr[0] + cr[1] * cr[1] + cr[2] * cr[2]) as f64).sqrt();
                            for c in 0..3 {
                                dom_rgb[c] += (v0[6 + c].max(0.0).sqrt() as f64) * a3d;
                            }
                            dom_a += a3d;
                        }
                    }
                    let has_dom = dom_a > 1.0;
                    if has_dom {
                        for c in 0..3 {
                            dom_rgb[c] /= dom_a;
                        }
                    }

                    for ti in (t.range[0] as usize / 3)..(t.range[1] as usize / 3) {
                        let tri = &page.i[ti * 3..ti * 3 + 3];
                        let v0 = &page.v[tri[0] as usize];
                        let v1 = &page.v[tri[1] as usize];
                        let v2 = &page.v[tri[2] as usize];
                        let p0 = [v0[0], v0[1], v0[2]];
                        let p1 = [v1[0], v1[1], v1[2]];
                        let p2 = [v2[0], v2[1], v2[2]];

                        let c0 = v.clip(p0);
                        let c1 = v.clip(p1);
                        let c2 = v.clip(p2);
                        let (in_scr, px_area) = clipped_area_px([c0, c1, c2]);
                        if !in_scr {
                            continue;
                        }
                        total_in_screen += 1;

                        let srgb = [0, 1, 2].map(|c| v0[6 + c].max(0.0).sqrt() as f64);
                        for c in 0..3 {
                            orig_rgb_area[c] += srgb[c] * px_area;
                        }
                        orig_w_sum += px_area;

                        let (_is_fixed, is_gloss, is_hugs) = meta.flags_per_tri[ti];
                        let (keep, g0, g1, g2, h) = cpu_eval_tri(p0, p1, p2, &p_curr, false);
                        let (keep_1f, g0_1f, g1_1f, g2_1f, h_1f) = cpu_eval_tri(p0, p1, p2, &p_next_60, false);
                        let (keep_sw, g0_sw, g1_sw, g2_sw, h_sw) = cpu_eval_tri(p0, p1, p2, &p_next_sw, false);

                        if keep != keep_1f {
                            alive_flipped_1f += 1;
                        }
                        if keep != keep_sw {
                            alive_flipped_sw += 1;
                        }

                        let snapped_pos = |g: [i32; 3], hh: f32| -> [f32; 3] {
                            [
                                WORLD_ANCHOR[0] + (g[0] as f32 + 0.5) * hh,
                                WORLD_ANCHOR[1] + (g[1] as f32 + 0.5) * hh,
                                WORLD_ANCHOR[2] + (g[2] as f32 + 0.5) * hh,
                            ]
                        };

                        if keep {
                            surv_in_screen += 1;
                            total_surv_area_px += px_area;
                            for c in 0..3 {
                                surv_rgb_area[c] += srgb[c] * px_area;
                            }
                            surv_w_sum += px_area;

                            let s0 = snapped_pos(g0, h);
                            let s1 = snapped_pos(g1, h);
                            let s2 = snapped_pos(g2, h);

                            if keep_1f {
                                let s0_n = snapped_pos(g0_1f, h_1f);
                                let s1_n = snapped_pos(g1_1f, h_1f);
                                let s2_n = snapped_pos(g2_1f, h_1f);
                                if s0 != s0_n || s1 != s1_n || s2 != s2_n {
                                    vertex_jumped_1f += 1;
                                    let max_d = [(s0, s0_n), (s1, s1_n), (s2, s2_n)]
                                        .iter()
                                        .map(|(a, b)| {
                                            (((a[0] - b[0]).powi(2)
                                                + (a[1] - b[1]).powi(2)
                                                + (a[2] - b[2]).powi(2)) as f64)
                                                .sqrt()
                                        })
                                        .fold(0.0f64, f64::max);
                                    let dist_m = v.distance(p0).max(NEAR) as f64;
                                    let px_jump = max_d * (v.lens_scale() as f64) / dist_m;
                                    jump_px_list.push(px_jump);
                                }
                            }
                            if keep_sw {
                                let s0_n = snapped_pos(g0_sw, h_sw);
                                let s1_n = snapped_pos(g1_sw, h_sw);
                                let s2_n = snapped_pos(g2_sw, h_sw);
                                if s0 != s0_n || s1 != s1_n || s2 != s2_n {
                                    vertex_jumped_sw += 1;
                                }
                            }

                            // Shared-edge crack test
                            let w_ids = [
                                meta.welded_ids[tri[0] as usize],
                                meta.welded_ids[tri[1] as usize],
                                meta.welded_ids[tri[2] as usize],
                            ];
                            let s_pts = [s0, s1, s2];
                            for (ea, eb) in [(0, 1), (1, 2), (2, 0)] {
                                let (wa, wb) = (w_ids[ea], w_ids[eb]);
                                if wa == wb {
                                    continue;
                                }
                                let (key, pa, pb) = if wa < wb {
                                    ((wa, wb), s_pts[ea], s_pts[eb])
                                } else {
                                    ((wb, wa), s_pts[eb], s_pts[ea])
                                };
                                if let Some(&(oa, ob)) = edge_map.get(&key) {
                                    shared_edges_total += 1;
                                    if oa != pa || ob != pb {
                                        shared_edges_cracked += 1;
                                    }
                                } else {
                                    edge_map.insert(key, (pa, pb));
                                }
                            }

                            // Geometric normal & out-of-plane wall shift
                            let cross3 = |a: [f32; 3], b: [f32; 3], c: [f32; 3]| -> [f64; 3] {
                                let u = [(b[0] - a[0]) as f64, (b[1] - a[1]) as f64, (b[2] - a[2]) as f64];
                                let w = [(c[0] - a[0]) as f64, (c[1] - a[1]) as f64, (c[2] - a[2]) as f64];
                                [
                                    u[1] * w[2] - u[2] * w[1],
                                    u[2] * w[0] - u[0] * w[2],
                                    u[0] * w[1] - u[1] * w[0],
                                ]
                            };
                            let n_orig = cross3(p0, p1, p2);
                            let l_orig = (n_orig[0] * n_orig[0] + n_orig[1] * n_orig[1] + n_orig[2] * n_orig[2]).sqrt();
                            let n_snap = cross3(s0, s1, s2);
                            let l_snap = (n_snap[0] * n_snap[0] + n_snap[1] * n_snap[1] + n_snap[2] * n_snap[2]).sqrt();
                            if l_orig > 1e-8 && l_snap > 1e-8 {
                                let nh = [n_orig[0] / l_orig, n_orig[1] / l_orig, n_orig[2] / l_orig];
                                let sh = [n_snap[0] / l_snap, n_snap[1] / l_snap, n_snap[2] / l_snap];
                                let cos_a = (nh[0] * sh[0] + nh[1] * sh[1] + nh[2] * sh[2]).clamp(-1.0, 1.0);
                                let deg = cos_a.acos().to_degrees();
                                normal_tilts_deg.push(deg);
                                if is_gloss {
                                    gloss_tilts_deg.push(deg);
                                }
                                // Mean shift along outward normal
                                let dm = [
                                    ((s0[0] - p0[0]) + (s1[0] - p1[0]) + (s2[0] - p2[0])) as f64 / 3.0,
                                    ((s0[1] - p0[1]) + (s1[1] - p1[1]) + (s2[1] - p2[1])) as f64 / 3.0,
                                    ((s0[2] - p0[2]) + (s1[2] - p1[2]) + (s2[2] - p2[2])) as f64 / 3.0,
                                ];
                                let dn = dm[0] * nh[0] + dm[1] * nh[1] + dm[2] * nh[2];
                                abs_shifts_m.push(dn.abs());
                                if dn < -0.02 {
                                    back_shift_2cm += 1;
                                    back_shift_area_px += px_area;
                                }
                                if dn < -0.10 {
                                    back_shift_10cm += 1;
                                }
                            }
                            if is_hugs {
                                paving_total += 1;
                                let min_dy = (s0[1] - p0[1]).min(s1[1] - p1[1]).min(s2[1] - p2[1]);
                                if min_dy < -0.05 {
                                    paving_sunk_5cm += 1;
                                }
                            }
                        } else {
                            culled_in_screen += 1;
                            if meta.part_size_per_tri[ti] <= 12 {
                                culled_small_parts += 1;
                            }
                            if px_area > 1.0 {
                                culled_area_gt_1px += 1;
                            }
                            culled_lost_area_px += px_area;

                            // Check screen pixel span of culled triangle (long-thin strip holes!)
                            if c0[3] > 0.1 && c1[3] > 0.1 && c2[3] > 0.1 {
                                let scr = |c: [f64; 4]| {
                                    [(c[0] / c[3] * 0.5 + 0.5) * W as f64, (0.5 - c[1] / c[3] * 0.5) * H as f64]
                                };
                                let (q0, q1, q2) = (scr(c0), scr(c1), scr(c2));
                                let d2 = |a: [f64; 2], b: [f64; 2]| ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2)).sqrt();
                                let span = d2(q0, q1).max(d2(q1, q2)).max(d2(q2, q0));
                                if span > 3.0 {
                                    culled_span_gt_3px += 1;
                                }
                                if span > 8.0 {
                                    culled_span_gt_8px += 1;
                                }
                            }

                            if has_dom {
                                let diff = (srgb[0] - dom_rgb[0])
                                    .abs()
                                    .max((srgb[1] - dom_rgb[1]).abs())
                                    .max((srgb[2] - dom_rgb[2]).abs());
                                if diff > 0.15 {
                                    high_contrast_deleted_area_px += px_area;
                                }
                            }
                        }
                    }

                    if orig_w_sum > 100.0 && surv_w_sum > 50.0 && pid > 0 {
                        let o_c = orig_rgb_area.map(|x| x / orig_w_sum);
                        let s_c = surv_rgb_area.map(|x| x / surv_w_sum);
                        let drgb = ((o_c[0] - s_c[0]).powi(2) + (o_c[1] - s_c[1]).powi(2) + (o_c[2] - s_c[2]).powi(2)).sqrt();
                        tile_rgb_shifts.push(drgb * 255.0);
                    }
                }
            }

            normal_tilts_deg.sort_by(f64::total_cmp);
            gloss_tilts_deg.sort_by(f64::total_cmp);
            abs_shifts_m.sort_by(f64::total_cmp);
            jump_px_list.sort_by(f64::total_cmp);
            tile_rgb_shifts.sort_by(f64::total_cmp);

            let pct_at = |v: &[f64], q: f64| -> f64 {
                if v.is_empty() {
                    0.0
                } else {
                    v[((v.len() - 1) as f64 * q).round() as usize]
                }
            };

            let mut rec = |metric: &str, val: f64, unit: &str, notes: &str| {
                println!("  [{} | {}] {:<34} = {:>10.3} {}", serial, mode_name, metric, val, unit);
                writeln!(f_defects, "{},{},{},{:.4},{},{}", serial, mode_name, metric, val, unit, notes).unwrap();
            };

            rec("in_screen_input_tris", total_in_screen as f64, "tris", "visible triangles before grid cull");
            rec("in_screen_surviving_tris", surv_in_screen as f64, "tris", "visible triangles after grid cull");
            rec("pop_vertex_jump_1frame_60hz_pct", 100.0 * vertex_jumped_1f as f64 / surv_in_screen.max(1) as f64, "%", "surviving tris jumping grid cell in 3.1m step");
            rec("pop_alive_flip_1frame_60hz", alive_flipped_1f as f64, "tris", "tris appearing/disappearing in 3.1m step");
            rec("pop_vertex_jump_switch6m_pct", 100.0 * vertex_jumped_sw as f64 / surv_in_screen.max(1) as f64, "%", "surviving tris jumping grid cell in switch.csv step");
            rec("pop_alive_flip_switch6m", alive_flipped_sw as f64, "tris", "tris appearing/disappearing in switch.csv step");
            rec("pop_jump_magnitude_p95_px", pct_at(&jump_px_list, 0.95), "px", "95th percentile screen jump of jumping vertices");
            rec("wall_backward_shift_gt2cm_pct", 100.0 * back_shift_2cm as f64 / surv_in_screen.max(1) as f64, "%", "surviving tris shifted >2cm behind original plane (RT fake shadow)");
            rec("wall_backward_shift_gt10cm_pct", 100.0 * back_shift_10cm as f64 / surv_in_screen.max(1) as f64, "%", "surviving tris shifted >10cm behind original plane");
            rec("wall_backward_shift_area_pct", 100.0 * back_shift_area_px / total_surv_area_px.max(1.0), "%", "screen pixel area of backward-shifted tris");
            rec("wall_out_of_plane_p90_m", pct_at(&abs_shifts_m, 0.90), "m", "P90 out-of-plane displacement");
            rec("normal_tilt_median_deg", pct_at(&normal_tilts_deg, 0.50), "deg", "median normal angular error of surviving tris");
            rec("normal_tilt_p90_deg", pct_at(&normal_tilts_deg, 0.90), "deg", "P90 normal angular error of surviving tris");
            rec("normal_tilt_gt10deg_pct", 100.0 * normal_tilts_deg.iter().filter(|&&d| d > 10.0).count() as f64 / normal_tilts_deg.len().max(1) as f64, "%", "surviving tris with normal tilted >10 deg");
            rec("gloss_glass_tilt_p90_deg", pct_at(&gloss_tilts_deg, 0.90), "deg", "P90 normal tilt on reflective glass (reflection warps 2x)");
            rec("shared_edge_cracks_pct", 100.0 * shared_edges_cracked as f64 / shared_edges_total.max(1) as f64, "%", "shared mesh edges torn open between surviving neighbors");
            rec("paving_sunk_gt5cm_pct", 100.0 * paving_sunk_5cm as f64 / paving_total.max(1) as f64, "%", "terrain-hugging paving tris sunk >5cm into terrain");
            rec("culled_long_thin_gt3px", culled_span_gt_3px as f64, "tris", "deleted degenerate tris whose screen length >3px (slit holes)");
            rec("culled_long_thin_gt8px", culled_span_gt_8px as f64, "tris", "deleted degenerate tris whose screen length >8px (large holes)");
            rec("culled_area_gt1px_tris", culled_area_gt_1px as f64, "tris", "deleted tris whose visible screen area was >1 px^2");
            rec("culled_total_screen_area_px", culled_lost_area_px, "px^2", "total projected pixel area of all deleted degenerate tris");
            rec("color_small_parts_share_of_culled_pct", 100.0 * culled_small_parts as f64 / culled_in_screen.max(1) as f64, "%", "share of deleted tris belonging to <=12-tri detail parts");
            rec("color_high_contrast_lost_area_px", high_contrast_deleted_area_px, "px^2", "projected pixel area of deleted details contrasting >0.15 sRGB with wall");
            rec("color_facade_tile_shift_p90_srgb255", pct_at(&tile_rgb_shifts, 0.90), "sRGB/255", "P90 facade tile average color shift (0-255 scale) without baking");
        }
    }
    f_defects.flush().unwrap();
}

/// Software-rasterize diagnostic comparison strips for carbon/images/
fn run_diag_image(pages_dir: &Path, views_path: &Path, img_dir: &Path) {
    fs::create_dir_all(img_dir).unwrap();
    let ids: Vec<usize> = (0..=22).collect();
    let pages = parallel_map(&ids, 12, |&id| load_page(pages_dir, id));
    let views = load_views(views_path);

    // Render zoomed crops around known architectural regions in serial 211 and 325:
    // Crop 1: serial 211 urban facade / warehouse area (x=420..580, y=700..830, 4x supersampled zoom)
    // Crop 2: serial 325 old city dome & facades (x=1360..1520, y=340..470, 4x supersampled zoom)
    let crops: &[(u32, usize, usize, usize, usize, &str)] = &[
        (211, 430, 715, 140, 110, "diag_211_wall_shift_and_color.png"),
        (325, 1375, 350, 140, 110, "diag_325_dome_and_popping.png"),
    ];

    let sun = {
        let s = [0.58f64, 0.66, -0.48];
        let l = (s[0] * s[0] + s[1] * s[1] + s[2] * s[2]).sqrt();
        [s[0] / l, s[1] / l, s[2] / l]
    };

    for &(serial, cx, cy, cw, ch, filename) in crops {
        let v = views.iter().find(|x| x.serial == serial).unwrap();
        let v_a = views.iter().find(|x| x.serial == 211).unwrap();
        let v_b = views.iter().find(|x| x.serial == 325).unwrap();
        let dir_raw = [v_b.eye[0] - v_a.eye[0], v_b.eye[1] - v_a.eye[1], v_b.eye[2] - v_a.eye[2]];
        let dir_len = (dir_raw[0] * dir_raw[0] + dir_raw[1] * dir_raw[1] + dir_raw[2] * dir_raw[2]).sqrt();
        let fwd = [dir_raw[0] / dir_len, dir_raw[1] / dir_len, dir_raw[2] / dir_len];
        // Keep camera projection fixed and evaluate grid choice after 3.1m flight advance to isolate pure LOD grid popping!
        let mut v_moved = v.clone();
        v_moved.eye = [v.eye[0] + fwd[0] * 3.1, v.eye[1] + fwd[1] * 3.1, v.eye[2] + fwd[2] * 3.1];

        let zoom = 4usize;
        let pw = cw * zoom;
        let ph = ch * zoom;
        let planes = v.planes();

        // 4 side-by-side panels with 4px gap:
        // Panel 0: Original geometry
        // Panel 1: Grid Snap (tau~1px, vertices snapped -> wall corrugation, holes, window color loss)
        // Panel 2: Grid Snap (indices only, unsnapped vertices -> missing strips/holes & window loss)
        // Panel 3: Red/Cyan overlay of backward-shifted RT self-shadowed walls (Red) & 1-frame popping pixels (Yellow)
        let gap = 6usize;
        let total_w = pw * 4 + gap * 3;
        let total_h = ph;
        let mut canvas = vec![[28u8, 32, 38]; total_w * total_h];

        let render_panel = |mode: usize| -> (Vec<[u8; 3]>, Vec<f64>, Vec<bool>) {
            let mut fb = vec![[175u8, 198, 224]; pw * ph]; // sky background
            let mut zb = vec![f64::NEG_INFINITY; pw * ph]; // reversed-Z in clip space (c[2]/c[3])
            let mut back_mask = vec![false; pw * ph];

            let params_curr = make_params(v, 1, 1.0, 2.0, 4);
            let params_next = make_params(&v_moved, 1, 1.0, 2.0, 4);

            for page in &pages {
                for t in &page.tiles {
                    if !(v.sees_sphere(&planes, t.c, t.r) && v.distance(t.c) <= t.reach + t.r) {
                        continue;
                    }
                    for ti in (t.range[0] as usize / 3)..(t.range[1] as usize / 3) {
                        let tri = &page.i[ti * 3..ti * 3 + 3];
                        let v0 = &page.v[tri[0] as usize];
                        let v1 = &page.v[tri[1] as usize];
                        let v2 = &page.v[tri[2] as usize];
                        let p0 = [v0[0], v0[1], v0[2]];
                        let p1 = [v1[0], v1[1], v1[2]];
                        let p2 = [v2[0], v2[1], v2[2]];

                        let mut draw_pts = [p0, p1, p2];
                        let mut shifted_back = false;
                        if mode >= 1 {
                            let use_p = if mode == 3 { &params_next } else { &params_curr };
                            let (keep, g0, g1, g2, h) = cpu_eval_tri(p0, p1, p2, use_p, false);
                            if !keep {
                                continue;
                            }
                            if mode == 1 || mode == 3 {
                                let sp = |g: [i32; 3]| -> [f32; 3] {
                                    [
                                        WORLD_ANCHOR[0] + (g[0] as f32 + 0.5) * h,
                                        WORLD_ANCHOR[1] + (g[1] as f32 + 0.5) * h,
                                        WORLD_ANCHOR[2] + (g[2] as f32 + 0.5) * h,
                                    ]
                                };
                                draw_pts = [sp(g0), sp(g1), sp(g2)];
                                let u = [(p1[0] - p0[0]) as f64, (p1[1] - p0[1]) as f64, (p1[2] - p0[2]) as f64];
                                let w = [(p2[0] - p0[0]) as f64, (p2[1] - p0[1]) as f64, (p2[2] - p0[2]) as f64];
                                let n = [
                                    u[1] * w[2] - u[2] * w[1],
                                    u[2] * w[0] - u[0] * w[2],
                                    u[0] * w[1] - u[1] * w[0],
                                ];
                                let nl = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
                                if nl > 1e-8 {
                                    let dm = [
                                        ((draw_pts[0][0] - p0[0]) + (draw_pts[1][0] - p1[0]) + (draw_pts[2][0] - p2[0])) as f64 / 3.0,
                                        ((draw_pts[0][1] - p0[1]) + (draw_pts[1][1] - p1[1]) + (draw_pts[2][1] - p2[1])) as f64 / 3.0,
                                        ((draw_pts[0][2] - p0[2]) + (draw_pts[1][2] - p1[2]) + (draw_pts[2][2] - p2[2])) as f64 / 3.0,
                                    ];
                                    let dn = (dm[0] * n[0] + dm[1] * n[1] + dm[2] * n[2]) / nl;
                                    shifted_back = dn < -0.03;
                                }
                            }
                        }

                        let c0 = v.clip(draw_pts[0]);
                        let c1 = v.clip(draw_pts[1]);
                        let c2 = v.clip(draw_pts[2]);
                        if c0[3] <= 0.1 || c1[3] <= 0.1 || c2[3] <= 0.1 {
                            continue;
                        }
                        let to_subpx = |c: [f64; 4]| -> [f64; 3] {
                            let sx = (c[0] / c[3] * 0.5 + 0.5) * W as f64;
                            let sy = (0.5 - c[1] / c[3] * 0.5) * H as f64;
                            [(sx - cx as f64) * zoom as f64, (sy - cy as f64) * zoom as f64, c[2] / c[3]]
                        };
                        let q0 = to_subpx(c0);
                        let q1 = to_subpx(c1);
                        let q2 = to_subpx(c2);

                        let min_x = q0[0].min(q1[0]).min(q2[0]).floor() as isize;
                        let max_x = q0[0].max(q1[0]).max(q2[0]).ceil() as isize;
                        let min_y = q0[1].min(q1[1]).min(q2[1]).floor() as isize;
                        let max_y = q0[1].max(q1[1]).max(q2[1]).ceil() as isize;
                        if max_x < 0 || min_x >= pw as isize || max_y < 0 || min_y >= ph as isize {
                            continue;
                        }

                        // Compute geometric normal of drawn triangle for directional sun shading
                        let u = [
                            (draw_pts[1][0] - draw_pts[0][0]) as f64,
                            (draw_pts[1][1] - draw_pts[0][1]) as f64,
                            (draw_pts[1][2] - draw_pts[0][2]) as f64,
                        ];
                        let w = [
                            (draw_pts[2][0] - draw_pts[0][0]) as f64,
                            (draw_pts[2][1] - draw_pts[0][1]) as f64,
                            (draw_pts[2][2] - draw_pts[0][2]) as f64,
                        ];
                        let mut n = [
                            u[1] * w[2] - u[2] * w[1],
                            u[2] * w[0] - u[0] * w[2],
                            u[0] * w[1] - u[1] * w[0],
                        ];
                        let nl = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
                        if nl <= 1e-9 {
                            continue;
                        }
                        n = [n[0] / nl, n[1] / nl, n[2] / nl];
                        // Ensure normal faces camera if double-sided architecture
                        let view_dir = [
                            (v.eye[0] - draw_pts[0][0]) as f64,
                            (v.eye[1] - draw_pts[0][1]) as f64,
                            (v.eye[2] - draw_pts[0][2]) as f64,
                        ];
                        if n[0] * view_dir[0] + n[1] * view_dir[1] + n[2] * view_dir[2] < 0.0 {
                            n = [-n[0], -n[1], -n[2]];
                        }
                        let ndotl = (n[0] * sun[0] + n[1] * sun[1] + n[2] * sun[2]).max(0.0);
                        let lit = 0.32 + 0.68 * ndotl;
                        let base_srgb = [0, 1, 2].map(|c| (v0[6 + c].max(0.0) as f64).sqrt());
                        let col = [0, 1, 2].map(|c| ((base_srgb[c] * lit).clamp(0.0, 1.0) * 255.0).round() as u8);

                        let area2 = (q1[0] - q0[0]) * (q2[1] - q0[1]) - (q1[1] - q0[1]) * (q2[0] - q0[0]);
                        if area2.abs() < 1e-6 {
                            continue;
                        }
                        let inv_a = 1.0 / area2;

                        let x0 = min_x.max(0) as usize;
                        let x1 = (max_x.min(pw as isize - 1)) as usize;
                        let y0 = min_y.max(0) as usize;
                        let y1 = (max_y.min(ph as isize - 1)) as usize;
                        for py in y0..=y1 {
                            let fy = py as f64 + 0.5;
                            for px in x0..=x1 {
                                let fx = px as f64 + 0.5;
                                let w0 = ((q1[0] - fx) * (q2[1] - fy) - (q1[1] - fy) * (q2[0] - fx)) * inv_a;
                                let w1 = ((q2[0] - fx) * (q0[1] - fy) - (q2[1] - fy) * (q0[0] - fx)) * inv_a;
                                let w2 = 1.0 - w0 - w1;
                                if w0 >= 0.0 && w1 >= 0.0 && w2 >= 0.0 {
                                    let z = w0 * q0[2] + w1 * q1[2] + w2 * q2[2];
                                    let idx = py * pw + px;
                                    if z > zb[idx] {
                                        zb[idx] = z;
                                        fb[idx] = col;
                                        back_mask[idx] = shifted_back && ndotl > 0.05;
                                    }
                                }
                            }
                        }
                    }
                }
            }
            (fb, zb, back_mask)
        };

        let (p_orig, _, _) = render_panel(0);
        let (p_snap, _, mask_back) = render_panel(1);
        let (p_idx_only, _, _) = render_panel(2);
        let (p_snap_next, _, _) = render_panel(3);

        // Panel 3: defect map (dimmed original + RED where snapped wall shifted behind original plane causing RT fake shadow + YELLOW where 1-frame flight caused pixel pop)
        let mut p_defect = vec![[0u8; 3]; pw * ph];
        for i in 0..(pw * ph) {
            let diff_1f = (p_snap[i][0] as i32 - p_snap_next[i][0] as i32).abs()
                + (p_snap[i][1] as i32 - p_snap_next[i][1] as i32).abs()
                + (p_snap[i][2] as i32 - p_snap_next[i][2] as i32).abs();
            let base = [p_orig[i][0] / 2, p_orig[i][1] / 2, p_orig[i][2] / 2];
            p_defect[i] = if diff_1f > 24 {
                [255, 230, 40] // Bright yellow: 1-frame grid popping
            } else if mask_back[i] {
                [235, 55, 55] // Red: wall shifted behind original BVH plane -> fake RT self-shadow
            } else {
                base
            };
        }

        for (pi, panel) in [&p_orig, &p_snap, &p_idx_only, &p_defect].iter().enumerate() {
            let ox = pi * (pw + gap);
            for y in 0..ph {
                for x in 0..pw {
                    canvas[y * total_w + ox + x] = panel[y * pw + x];
                }
            }
        }

        let rgb_bytes: Vec<u8> = canvas.iter().flat_map(|c| [c[0], c[1], c[2]]).collect();
        let out_path = img_dir.join(filename);
        let mut enc = png::Encoder::new(
            BufWriter::new(File::create(&out_path).unwrap()),
            total_w as u32,
            total_h as u32,
        );
        enc.set_color(png::ColorType::Rgb);
        enc.set_depth(png::BitDepth::Eight);
        enc.write_header().unwrap().write_image_data(&rgb_bytes).unwrap();
        println!("Saved diagnostic image: {}", out_path.display());
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let cmd = args.first().map(String::as_str).unwrap_or("all");
    let carbon_root = PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/LOD/02/carbon");
    let pages_dir = carbon_root.join("data/pages");
    let views_path = PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv");
    let out_dir = carbon_root.join("runs");
    let img_dir = carbon_root.join("images");

    match cmd {
        "bench" => {
            let reps = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(25);
            let welded = args.iter().any(|a| a == "--welded");
            run_bench(&pages_dir, &views_path, &out_dir, reps, welded);
        }
        "quality" => {
            run_quality(&pages_dir, &views_path, &out_dir);
        }
        "diag" => {
            run_diag_image(&pages_dir, &views_path, &img_dir);
        }
        _ => {
            eprintln!("Usage: carbon-grid-lod <bench [reps] [--welded] | quality | diag>");
            std::process::exit(1);
        }
    }
}
