// Independent small CPU prototype for B3 (R1 + SIMD Divergence Research)
// Read-only inputs: frozen.rs, parent.csv, whole.csv from DuoGPU/228/F406/jobs/D1
// Writes ONLY to current directory (/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B3)
// Zero GPU, zero project build, deterministic f32 CPU rasterization at 1536x1081.

include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/frozen.rs");

use std::{
    collections::{BTreeMap, BTreeSet},
    fs::File,
    io::{BufWriter, Write},
    time::Instant,
};

const W: usize = 1536;
const H: usize = 1081;
const ANCHORS: [(usize, &str); 5] = [
    (211, "Nora-01_Harbor_5.0s"),
    (325, "Nora-02_OldTownDome_8.8s"),
    (490, "Nora-03_Lake_14.3s"),
    (565, "Nora-04_EastBankCBD_16.8s"),
    (610, "Nora-05_Highrise_18.3s"),
];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Identity {
    page: usize,
    n: u32,
    w: u32,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Span {
    lo: u32,
    hi: u32,
    k: u8,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Parent {
    id: Identity,
    ix: Span,
}
struct View {
    p: Vec3,
    eye: Vec3,
    clip: [Vec4; 4],
}
struct Page {
    id: Identity,
    tiles: Vec<Tile>,
    vertices: Vec<[f32; 3]>,
    indices: Vec<u32>,
    tri_mat: Vec<i8>,
}

fn pose_at_serial(serial_1based: usize) -> (View, Mat4) {
    let j = serial_1based - 1;
    let ticks = ((frame_time(j) + LEAD) * 120.).round() as u32;
    let s = at(ticks as f32 / 120. - LEAD);
    let (eye, vp) = camera(s, 2853. / 2007.);
    (
        View {
            p: s.p,
            eye,
            clip: planes(vp),
        },
        vp,
    )
}

// Classify material tag into f1_forward dispatch regime (exact match to frozen F/daylight.metal:4925-5059)
// Returns (class_id, class_name, is_fw_fast6, is_rt_capable)
fn classify_mat(tag: i8) -> (u8, &'static str, bool, bool) {
    match tag {
        38..=45 | 64 => (0, "Wall_38_45_64", true, false),
        54..=58 => (1, "KovikMasonry_54_58", true, false),
        60 => (2, "KovikTile_60", true, false),
        33 | 34 | 35 => (3, "MetalRoof_33_35", true, false),
        24..=28 => (4, "Road_24_28", true, false),
        6 => (5, "Roof6", true, false),
        32 | 37 | 63 => (6, "GlassRT_32_37_63", false, true),
        59 => (7, "KovikGlassRT_59", false, true),
        0 => (8, "BasePaving_0", false, false),
        46 | 48 => (9, "StreetContact_46_48", false, false),
        47 | 49 | 51 | 52 | 53 => (10, "Special_47_53", false, false),
        1..=5 | 31 => (11, "TowerOrWaterRT_1_5_31", false, true),
        _ => (12, "Other_Paving", false, false),
    }
}

// Check FW fast6 predicate on binary32 interpolated w (exact match to FW-daylight.diff:5028-5075)
fn fw_fast6_class_f32(w: f32) -> Option<u8> {
    let m = w.round_ties_even();
    if (w >= 38.0 && w <= 45.0) || m == 64.0 {
        Some(0)
    } else if m >= 54.0 && m <= 58.0 {
        Some(1)
    } else if m == 60.0 {
        Some(2)
    } else if w == 33.0 || w == 34.0 || w == 35.0 {
        Some(3)
    } else if w >= 24.0 && w <= 28.0 {
        Some(4)
    } else if w == 6.0 {
        Some(5)
    } else {
        None
    }
}

// Sutherland-Hodgman clip in homogeneous clip space for reverse-Z Metal NDC:
// -w <= x <= w, -w <= y <= w, 0 <= z <= w, w > 0
fn clip_poly_plane(poly: &[Vec4], eval: impl Fn(Vec4) -> f32) -> Vec<Vec4> {
    let mut out = Vec::with_capacity(poly.len() + 2);
    if poly.is_empty() {
        return out;
    }
    let mut prev = *poly.last().unwrap();
    let mut prev_d = eval(prev);
    for &curr in poly {
        let curr_d = eval(curr);
        let prev_in = prev_d >= 0.0;
        let curr_in = curr_d >= 0.0;
        if prev_in && curr_in {
            out.push(curr);
        } else if prev_in && !curr_in {
            let t = prev_d / (prev_d - curr_d);
            out.push(prev + (curr - prev) * t);
        } else if !prev_in && curr_in {
            let t = prev_d / (prev_d - curr_d);
            out.push(prev + (curr - prev) * t);
            out.push(curr);
        }
        prev = curr;
        prev_d = curr_d;
    }
    out
}

fn clipped_screen_area_signed(v: [Vec4; 3]) -> (f64, f64) {
    // Fast trivial reject
    if (v[0].x < -v[0].w && v[1].x < -v[1].w && v[2].x < -v[2].w)
        || (v[0].x > v[0].w && v[1].x > v[1].w && v[2].x > v[2].w)
        || (v[0].y < -v[0].w && v[1].y < -v[1].w && v[2].y < -v[2].w)
        || (v[0].y > v[0].w && v[1].y > v[1].w && v[2].y > v[2].w)
        || (v[0].z < 0.0 && v[1].z < 0.0 && v[2].z < 0.0)
        || (v[0].z > v[0].w && v[1].z > v[1].w && v[2].z > v[2].w)
        || (v[0].w <= 0.0 && v[1].w <= 0.0 && v[2].w <= 0.0)
    {
        return (0.0, 0.0);
    }
    let mut poly = vec![v[0], v[1], v[2]];
    poly = clip_poly_plane(&poly, |p| p.z);          // z >= 0 (far)
    poly = clip_poly_plane(&poly, |p| p.w - p.z);    // z <= w (near)
    poly = clip_poly_plane(&poly, |p| p.x + p.w);    // x >= -w
    poly = clip_poly_plane(&poly, |p| p.w - p.x);    // x <= w
    poly = clip_poly_plane(&poly, |p| p.y + p.w);    // y >= -w
    poly = clip_poly_plane(&poly, |p| p.w - p.y);    // y <= w
    if poly.len() < 3 {
        return (0.0, 0.0);
    }
    let mut sx = [0.0f64; 16];
    let mut sy = [0.0f64; 16];
    let n = poly.len().min(16);
    for i in 0..n {
        let p = poly[i];
        let inv_w = 1.0 / (p.w as f64);
        sx[i] = (1.0 + (p.x as f64) * inv_w) * (W as f64 * 0.5);
        sy[i] = (1.0 - (p.y as f64) * inv_w) * (H as f64 * 0.5);
    }
    // Viewport y-downward: f64 difference cross product > 0 is CW (Metal default setFrontFacing = Clockwise)
    let mut signed_area2 = 0.0f64;
    for i in 1..(n - 1) {
        signed_area2 += (sx[i] - sx[0]) * (sy[i + 1] - sy[0]) - (sy[i] - sy[0]) * (sx[i + 1] - sx[0]);
    }
    (0.5 * signed_area2.abs(), signed_area2)
}

#[derive(Clone, Copy)]
struct VisPixel {
    z: f32,
    tri_uid: u32,   // unique triangle id in frame
    page: u8,
    mat: i8,
    interp_w: f32,
    cell_x: i16,
    cell_z: i16,
}

impl Default for VisPixel {
    fn default() -> Self {
        Self {
            z: -1.0, // reverse-Z: valid z in [0, 1], empty = -1.0
            tri_uid: 0,
            page: 0,
            mat: -1,
            interp_w: 0.0,
            cell_x: 0,
            cell_z: 0,
        }
    }
}

fn edge_fn(ax: f32, ay: f32, bx: f32, by: f32, px: f32, py: f32) -> f32 {
    (bx - ax) * (py - ay) - (by - ay) * (px - ax)
}

fn rasterize_tri_clip(
    v: [Vec4; 3],
    world: [Vec3; 3],
    tri_uid: u32,
    page: u8,
    mat: i8,
    top_left: bool,
    zbuf: &mut [VisPixel],
    pre_samples: &mut u64,
    pre_quads: &mut u64,
    touched_quads: &mut Vec<u32>,
) {
    // Only clip against near plane (z <= w) if needed; standard rasterizer clips z <= w & z >= 0
    if (v[0].x < -v[0].w && v[1].x < -v[1].w && v[2].x < -v[2].w)
        || (v[0].x > v[0].w && v[1].x > v[1].w && v[2].x > v[2].w)
        || (v[0].y < -v[0].w && v[1].y < -v[1].w && v[2].y < -v[2].w)
        || (v[0].y > v[0].w && v[1].y > v[1].w && v[2].y > v[2].w)
        || (v[0].z < 0.0 && v[1].z < 0.0 && v[2].z < 0.0)
        || (v[0].z > v[0].w && v[1].z > v[1].w && v[2].z > v[2].w)
        || (v[0].w <= 0.0 && v[1].w <= 0.0 && v[2].w <= 0.0)
    {
        return;
    }

    // If any vertex crosses near plane (z > w or w <= 0) or far plane (z < 0), clip and fan-triangulate
    if v.iter().any(|p| p.w <= 0.0 || p.z > p.w || p.z < 0.0) {
        // Clip pairs (clip_pos, world_pos)
        let mut poly: Vec<(Vec4, Vec3)> = vec![(v[0], world[0]), (v[1], world[1]), (v[2], world[2])];
        let clip_pair = |inp: &[(Vec4, Vec3)], eval: fn(Vec4) -> f32| -> Vec<(Vec4, Vec3)> {
            let mut out = Vec::with_capacity(inp.len() + 2);
            if inp.is_empty() {
                return out;
            }
            let mut prev = *inp.last().unwrap();
            let mut pd = eval(prev.0);
            for &curr in inp {
                let cd = eval(curr.0);
                if pd >= 0.0 && cd >= 0.0 {
                    out.push(curr);
                } else if pd >= 0.0 && cd < 0.0 {
                    let t = pd / (pd - cd);
                    out.push((prev.0 + (curr.0 - prev.0) * t, prev.1 + (curr.1 - prev.1) * t));
                } else if pd < 0.0 && cd >= 0.0 {
                    let t = pd / (pd - cd);
                    out.push((prev.0 + (curr.0 - prev.0) * t, prev.1 + (curr.1 - prev.1) * t));
                    out.push(curr);
                }
                prev = curr;
                pd = cd;
            }
            out
        };
        poly = clip_pair(&poly, |p| p.w - p.z);
        poly = clip_pair(&poly, |p| p.z);
        if poly.len() < 3 {
            return;
        }
        for i in 1..(poly.len() - 1) {
            rasterize_tri_unclipped(
                [poly[0].0, poly[i].0, poly[i + 1].0],
                [poly[0].1, poly[i].1, poly[i + 1].1],
                tri_uid,
                page,
                mat,
                top_left,
                zbuf,
                pre_samples,
                pre_quads,
                touched_quads,
            );
        }
    } else {
        rasterize_tri_unclipped(v, world, tri_uid, page, mat, top_left, zbuf, pre_samples, pre_quads, touched_quads);
    }
}

fn rasterize_tri_unclipped(
    v: [Vec4; 3],
    world: [Vec3; 3],
    tri_uid: u32,
    page: u8,
    mat: i8,
    top_left: bool,
    zbuf: &mut [VisPixel],
    pre_samples: &mut u64,
    pre_quads: &mut u64,
    touched_quads: &mut Vec<u32>,
) {
    let inv_w0 = 1.0 / v[0].w;
    let inv_w1 = 1.0 / v[1].w;
    let inv_w2 = 1.0 / v[2].w;
    let x0 = (1.0 + v[0].x * inv_w0) * (W as f32 * 0.5);
    let y0 = (1.0 - v[0].y * inv_w0) * (H as f32 * 0.5);
    let x1 = (1.0 + v[1].x * inv_w1) * (W as f32 * 0.5);
    let y1 = (1.0 - v[1].y * inv_w1) * (H as f32 * 0.5);
    let x2 = (1.0 + v[2].x * inv_w2) * (W as f32 * 0.5);
    let y2 = (1.0 - v[2].y * inv_w2) * (H as f32 * 0.5);

    let area = edge_fn(x0, y0, x1, y1, x2, y2);
    if area == 0.0 || !area.is_finite() {
        return;
    }

    // MTLCullMode::None -> orient edges consistently so interior is >= 0
    let (ax, ay, bx, by, cx, cy, w_a, w_b, w_c, z_a, z_b, z_c, p_a, p_b, p_c, pos_area) = if area > 0.0 {
        (
            x0, y0, x1, y1, x2, y2, inv_w0, inv_w1, inv_w2,
            v[0].z * inv_w0, v[1].z * inv_w1, v[2].z * inv_w2,
            world[0], world[1], world[2], area,
        )
    } else {
        (
            x0, y0, x2, y2, x1, y1, inv_w0, inv_w2, inv_w1,
            v[0].z * inv_w0, v[2].z * inv_w2, v[1].z * inv_w1,
            world[0], world[2], world[1], -area,
        )
    };

    let min_x = ax.min(bx).min(cx).floor().max(0.0) as isize;
    let max_x = ax.max(bx).max(cx).ceil().min((W - 1) as f32) as isize;
    let min_y = ay.min(by).min(cy).floor().max(0.0) as isize;
    let max_y = ay.max(by).max(cy).ceil().min((H - 1) as f32) as isize;
    if min_x > max_x || min_y > max_y {
        return;
    }

    let inv_area = 1.0 / pos_area;
    let k = mat as f32;
    touched_quads.clear();

    // With pos_area > 0 (CW in viewport y-downward coordinates):
    //   Top edge: horizontal going left-to-right (start.y == end.y && start.x < end.x)
    //   Left edge: going upward (start.y > end.y)
    // Opposite signs give bottom-right tie-breaking (kept for side-by-side tie-rule audit).
    let (tie_bc, tie_ca, tie_ab) = if top_left {
        (
            (by > cy) || (by == cy && bx < cx),
            (cy > ay) || (cy == ay && cx < ax),
            (ay > by) || (ay == by && ax < bx),
        )
    } else {
        (
            (by < cy) || (by == cy && bx > cx),
            (cy < ay) || (cy == ay && cx > ax),
            (ay < by) || (ay == by && ax > bx),
        )
    };

    for py in min_y..=max_y {
        let fy = py as f32 + 0.5;
        let row = (py as usize) * W;
        for px in min_x..=max_x {
            let fx = px as f32 + 0.5;
            let e0 = edge_fn(bx, by, cx, cy, fx, fy);
            let e1 = edge_fn(cx, cy, ax, ay, fx, fy);
            let e2 = edge_fn(ax, ay, bx, by, fx, fy);
            if (e0 > 0.0 || (e0 == 0.0 && tie_bc))
                && (e1 > 0.0 || (e1 == 0.0 && tie_ca))
                && (e2 > 0.0 || (e2 == 0.0 && tie_ab))
            {
                let l0 = e0 * inv_area;
                let l1 = e1 * inv_area;
                let l2 = 1.0 - l0 - l1;
                let z = l0 * z_a + l1 * z_b + l2 * z_c;
                if !(0.0..=1.0).contains(&z) {
                    continue;
                }
                *pre_samples += 1;
                let qid = (((py as u32) >> 1) << 16) | ((px as u32) >> 1);
                if !touched_quads.contains(&qid) {
                    touched_quads.push(qid);
                }
                let idx = row + (px as usize);
                // MTLCompareFunction::GreaterEqual (reverse-Z)
                if z >= zbuf[idx].z {
                    // Exact binary32 perspective interpolation (matches D1 probe.rs)
                    let q0 = l0 * w_a;
                    let q1 = l1 * w_b;
                    let q2 = l2 * w_c;
                    let qsum = q0 + q1 + q2;
                    let interp_w = (q0 * k + q1 * k + q2 * k) / qsum;
                    let wp_x = (q0 * p_a.x + q1 * p_b.x + q2 * p_c.x) / qsum;
                    let wp_z = (q0 * p_a.z + q1 * p_b.z + q2 * p_c.z) / qsum;
                    let cx64 = ((wp_x + 24576.0) / 64.0).floor().clamp(-1000.0, 1000.0) as i16;
                    let cz64 = ((wp_z + 24576.0) / 64.0).floor().clamp(-1000.0, 1000.0) as i16;
                    zbuf[idx] = VisPixel {
                        z,
                        tri_uid,
                        page,
                        mat,
                        interp_w,
                        cell_x: cx64,
                        cell_z: cz64,
                    };
                }
            }
        }
    }
    *pre_quads += touched_quads.len() as u64;
}

struct TileStats {
    layout: &'static str,
    tw: usize,
    th: usize,
    occ_tiles: u64,
    full32_tiles: u64,
    total_vis_px: u64,
    total_tri_sum: u64,
    tri_p50: usize,
    tri_p90: usize,
    tri_max: usize,
    class1_tiles: u64,
    class2_tiles: u64,
    class3_tiles: u64,
    class4p_tiles: u64,
    same_page_tiles: u64,
    same_cell64_tiles: u64,
    rt_tiles: u64,
    non_rt_px_in_rt_tiles: u64,
    non_rt_px_total: u64,
    // FW funnel
    fw_in_fast6_tiles: u64,          // all active lanes in FW 6 classes (possibly mixed tags)
    fw_uniform_tag_tiles: u64,       // all active lanes SAME integer tag in FW 6 classes
    fw_uniform_tag_px: u64,
    fw_bitexact_active_tiles: u64,   // all active lanes bit-exact paint.w & in FW 6 classes
    fw_bitexact_active_px: u64,
    fw_bitexact_full32_tiles: u64,   // all 32 lanes occupied AND bit-exact paint.w & in FW 6 classes
    fw_bitexact_full32_px: u64,
    // Breakdown of why non-FW tiles failed
    fail_has_non_fw_mat_tiles: u64,
    fail_mixed_fw_tags_tiles: u64,
    fail_ulp_only_tiles: u64,        // same integer FW tag across all active lanes, but bit-mismatch!
}

fn analyze_tiles(zbuf: &[VisPixel], tw: usize, th: usize, layout: &'static str) -> TileStats {
    let nx = (W + tw - 1) / tw;
    let ny = (H + th - 1) / th;
    let mut occ_tiles = 0u64;
    let mut full32_tiles = 0u64;
    let mut total_vis_px = 0u64;
    let mut total_tri_sum = 0u64;
    let mut tri_counts: Vec<usize> = Vec::with_capacity(nx * ny / 2);

    let mut class1 = 0u64;
    let mut class2 = 0u64;
    let mut class3 = 0u64;
    let mut class4p = 0u64;
    let mut same_page = 0u64;
    let mut same_cell64 = 0u64;
    let mut rt_tiles = 0u64;
    let mut non_rt_px_in_rt = 0u64;
    let mut non_rt_px_total = 0u64;

    let mut fw_in_fast6 = 0u64;
    let mut fw_uniform_tag = 0u64;
    let mut fw_uniform_tag_px = 0u64;
    let mut fw_bitexact_active = 0u64;
    let mut fw_bitexact_active_px = 0u64;
    let mut fw_bitexact_full32 = 0u64;
    let mut fw_bitexact_full32_px = 0u64;

    let mut fail_non_fw = 0u64;
    let mut fail_mixed_fw = 0u64;
    let mut fail_ulp_only = 0u64;

    let mut tris = Vec::with_capacity(32);

    for ty in 0..ny {
        let y0 = ty * th;
        let y1 = (y0 + th).min(H);
        for tx in 0..nx {
            let x0 = tx * tw;
            let x1 = (x0 + tw).min(W);
            let mut active = 0u64;
            let mut class_mask = 0u32;
            let mut has_rt = false;
            let mut non_rt_in_tile = 0u64;
            let mut first_page = 0u8;
            let mut all_same_page = true;
            let mut first_cell = (0i16, 0i16);
            let mut all_same_cell = true;
            let mut first_tag = -1i8;
            let mut all_same_tag = true;
            let mut all_in_fw6_tag = true;
            let mut first_bits = 0u32;
            let mut all_same_bits = true;
            let mut first_fw_f32_ok = false;

            tris.clear();

            for y in y0..y1 {
                let row = y * W;
                for x in x0..x1 {
                    let px = zbuf[row + x];
                    if px.z < 0.0 {
                        continue;
                    }
                    let (cid, _, is_fw6, is_rt) = classify_mat(px.mat);
                    if active == 0 {
                        first_page = px.page;
                        first_cell = (px.cell_x, px.cell_z);
                        first_tag = px.mat;
                        first_bits = px.interp_w.to_bits();
                        first_fw_f32_ok = fw_fast6_class_f32(px.interp_w).is_some();
                    } else {
                        if px.page != first_page {
                            all_same_page = false;
                        }
                        if (px.cell_x, px.cell_z) != first_cell {
                            all_same_cell = false;
                        }
                        if px.mat != first_tag {
                            all_same_tag = false;
                        }
                        if px.interp_w.to_bits() != first_bits {
                            all_same_bits = false;
                        }
                    }
                    if !is_fw6 {
                        all_in_fw6_tag = false;
                    }
                    if is_rt {
                        has_rt = true;
                    } else {
                        non_rt_in_tile += 1;
                    }
                    class_mask |= 1u32 << cid;
                    if !tris.contains(&px.tri_uid) {
                        tris.push(px.tri_uid);
                    }
                    active += 1;
                }
            }

            if active == 0 {
                continue;
            }
            occ_tiles += 1;
            total_vis_px += active;
            non_rt_px_total += non_rt_in_tile;
            if active == (tw * th) as u64 {
                full32_tiles += 1;
            }
            let nt = tris.len();
            total_tri_sum += nt as u64;
            tri_counts.push(nt);

            match class_mask.count_ones() {
                1 => class1 += 1,
                2 => class2 += 1,
                3 => class3 += 1,
                _ => class4p += 1,
            }
            if all_same_page {
                same_page += 1;
            }
            if all_same_cell {
                same_cell64 += 1;
            }
            if has_rt {
                rt_tiles += 1;
                non_rt_px_in_rt += non_rt_in_tile;
            }
            if all_in_fw6_tag {
                fw_in_fast6 += 1;
                if all_same_tag {
                    fw_uniform_tag += 1;
                    fw_uniform_tag_px += active;
                    if all_same_bits && first_fw_f32_ok {
                        fw_bitexact_active += 1;
                        fw_bitexact_active_px += active;
                        if active == (tw * th) as u64 {
                            fw_bitexact_full32 += 1;
                            fw_bitexact_full32_px += active;
                        }
                    } else {
                        fail_ulp_only += 1;
                    }
                } else {
                    fail_mixed_fw += 1;
                }
            } else {
                fail_non_fw += 1;
            }
        }
    }

    tri_counts.sort_unstable();
    let tri_p50 = if tri_counts.is_empty() { 0 } else { tri_counts[tri_counts.len() / 2] };
    let tri_p90 = if tri_counts.is_empty() { 0 } else { tri_counts[(tri_counts.len() * 9) / 10] };
    let tri_max = tri_counts.last().copied().unwrap_or(0);

    TileStats {
        layout,
        tw,
        th,
        occ_tiles,
        full32_tiles,
        total_vis_px,
        total_tri_sum,
        tri_p50,
        tri_p90,
        tri_max,
        class1_tiles: class1,
        class2_tiles: class2,
        class3_tiles: class3,
        class4p_tiles: class4p,
        same_page_tiles: same_page,
        same_cell64_tiles: same_cell64,
        rt_tiles,
        non_rt_px_in_rt_tiles: non_rt_px_in_rt,
        non_rt_px_total,
        fw_in_fast6_tiles: fw_in_fast6,
        fw_uniform_tag_tiles: fw_uniform_tag,
        fw_uniform_tag_px,
        fw_bitexact_active_tiles: fw_bitexact_active,
        fw_bitexact_active_px,
        fw_bitexact_full32_tiles: fw_bitexact_full32,
        fw_bitexact_full32_px,
        fail_has_non_fw_mat_tiles: fail_non_fw,
        fail_mixed_fw_tags_tiles: fail_mixed_fw,
        fail_ulp_only_tiles: fail_ulp_only,
    }
}

fn run_negative_controls() {
    // NC-1: Flat power-of-2 material (32.0) -> 100% bit-exact
    let mut z1 = vec![VisPixel::default(); W * H];
    let v_flat = [
        Vec4::new(-0.5, -0.5, 0.5, 1.0),
        Vec4::new(0.5, -0.5, 0.5, 1.0),
        Vec4::new(-0.5, 0.5, 0.5, 1.0),
    ];
    let w_flat = [Vec3::ZERO; 3];
    let (mut ps, mut pq) = (0, 0);
    let mut tq = vec![];
    rasterize_tri_clip(v_flat, w_flat, 1, 1, 32, true, &mut z1, &mut ps, &mut pq, &mut tq);
    assert!(ps > 1000);
    let exact32 = z1.iter().filter(|p| p.z >= 0.0 && p.interp_w.to_bits() == 32.0f32.to_bits()).count();
    let vis32 = z1.iter().filter(|p| p.z >= 0.0).count();
    assert_eq!(exact32, vis32, "NC-1 failed: power-of-2 32.0 must be 100% bit-exact");

    // NC-2: Tilted perspective non-power-of-2 material (40.0) -> 1-ULP mismatch breaks FW bit-exact simd_all
    let mut z2 = vec![VisPixel::default(); W * H];
    let v_tilt = [
        Vec4::new(-0.2 * 10.0, -0.2 * 10.0, 0.9 * 10.0, 10.0),
        Vec4::new(0.2 * 37.0, -0.2 * 37.0, 0.3 * 37.0, 37.0),
        Vec4::new(-0.2 * 73.0, 0.2 * 73.0, 0.1 * 73.0, 73.0),
    ];
    let (mut ps2, mut pq2) = (0, 0);
    rasterize_tri_clip(v_tilt, w_flat, 2, 1, 40, true, &mut z2, &mut ps2, &mut pq2, &mut tq);
    let vis40 = z2.iter().filter(|p| p.z >= 0.0).count();
    let mismatch40 = z2.iter().filter(|p| p.z >= 0.0 && p.interp_w.to_bits() != 40.0f32.to_bits()).count();
    assert!(vis40 > 1000 && mismatch40 > 0, "NC-2 failed: tilted mat 40 must trigger binary32 1-ULP drift");
    let ts40 = analyze_tiles(&z2, 8, 4, "8x4");
    assert!(ts40.fail_ulp_only_tiles > 0, "NC-2 failed: ULP-only FW tile rejection must be > 0");

    // NC-3: Tiny sub-pixel triangle covering exactly 1 pixel -> 75% helper lane waste in 2x2 quad
    let mut z3 = vec![VisPixel::default(); W * H];
    // Pixel (100, 100) center is (100.5, 100.5)
    let to_ndc = |sx: f32, sy: f32| Vec4::new(sx / (W as f32 * 0.5) - 1.0, 1.0 - sy / (H as f32 * 0.5), 0.5, 1.0);
    let v_tiny = [to_ndc(100.1, 100.1), to_ndc(100.9, 100.1), to_ndc(100.5, 100.9)];
    let (mut ps3, mut pq3) = (0, 0);
    rasterize_tri_clip(v_tiny, w_flat, 3, 1, 40, true, &mut z3, &mut ps3, &mut pq3, &mut tq);
    assert_eq!(ps3, 1, "NC-3 failed: tiny tri must hit 1 pixel");
    assert_eq!(pq3, 1, "NC-3 failed: tiny tri must launch 1 quad (3 helper lanes = 75% waste)");
    let (area_tiny, signed_tiny) = clipped_screen_area_signed(v_tiny);
    assert!((area_tiny - 0.32).abs() < 1e-4, "NC-3 clipped area mismatch: {area_tiny}");
    assert!(signed_tiny > 0.0, "NC-3 CW winding (y-downward) must yield signed_area2 > 0, got {signed_tiny}");
    let (_, signed_ccw) = clipped_screen_area_signed([v_tiny[0], v_tiny[2], v_tiny[1]]);
    assert!(signed_ccw < 0.0, "NC-3 CCW winding (y-downward) must yield signed_area2 < 0, got {signed_ccw}");

    // NC-5: Top-left vs Bottom-right shared-edge ownership on EXACT f32 horizontal edge y = 540.5 (ndc_y = 0.0).
    // t_below has TOP edge (384, 540.5) -> (1152, 540.5); t_above has BOTTOM edge (1152, 540.5) -> (384, 540.5).
    // Pixel (768, 540) center (768.5, 540.5) lies with exact e == 0.0 on the shared edge:
    //   Top-left MUST assign it exclusively to t_below (uid=10); Bottom-right exclusively to t_above (uid=11).
    let mut z_tl = vec![VisPixel::default(); W * H];
    let mut z_br = vec![VisPixel::default(); W * H];
    let t_below = [Vec4::new(-0.5, 0.0, 0.5, 1.0), Vec4::new(0.5, 0.0, 0.5, 1.0), Vec4::new(0.0, -0.5, 0.5, 1.0)];
    let t_above = [Vec4::new(-0.5, 0.0, 0.5, 1.0), Vec4::new(0.0, 0.5, 0.5, 1.0), Vec4::new(0.5, 0.0, 0.5, 1.0)];
    let (mut p_tl, mut q_tl, mut p_br, mut q_br) = (0, 0, 0, 0);
    rasterize_tri_clip(t_below, w_flat, 10, 1, 40, true, &mut z_tl, &mut p_tl, &mut q_tl, &mut tq);
    rasterize_tri_clip(t_above, w_flat, 11, 1, 33, true, &mut z_tl, &mut p_tl, &mut q_tl, &mut tq);
    rasterize_tri_clip(t_below, w_flat, 10, 1, 40, false, &mut z_br, &mut p_br, &mut q_br, &mut tq);
    rasterize_tri_clip(t_above, w_flat, 11, 1, 33, false, &mut z_br, &mut p_br, &mut q_br, &mut tq);
    let mid = 540 * W + 768;
    assert_eq!(z_tl[mid].tri_uid, 10, "NC-5 failed: top-left must assign shared horizontal edge to t_below (top edge)");
    assert_eq!(z_br[mid].tri_uid, 11, "NC-5 failed: bottom-right must assign shared horizontal edge to t_above (bottom edge)");
    // Check no double-rasterization on the shared edge row (y=540): t_below + t_above must hit each edge pixel once
    let mut z_tl_a = vec![VisPixel::default(); W * H];
    let mut z_tl_b = vec![VisPixel::default(); W * H];
    let (mut pa, mut qa, mut pb, mut qb) = (0, 0, 0, 0);
    rasterize_tri_clip(t_below, w_flat, 10, 1, 40, true, &mut z_tl_a, &mut pa, &mut qa, &mut tq);
    rasterize_tri_clip(t_above, w_flat, 11, 1, 33, true, &mut z_tl_b, &mut pb, &mut qb, &mut tq);
    assert!(z_tl_a[mid].z >= 0.0 && z_tl_b[mid].z < 0.0, "NC-5 failed: shared horizontal edge double-hit or crack under top-left");

    // NC-4: 31 Wall (40) + 1 GlassRT (32) in one 8x4 tile -> RT contamination = 31 non-RT pixels
    let mut z4 = vec![VisPixel::default(); W * H];
    for y in 0..4 {
        for x in 0..8 {
            let mat = if x == 0 && y == 0 { 32 } else { 40 };
            z4[y * W + x] = VisPixel {
                z: 0.5,
                tri_uid: if x == 0 && y == 0 { 1 } else { 2 },
                page: 14,
                mat,
                interp_w: mat as f32,
                cell_x: 10,
                cell_z: 10,
            };
        }
    }
    let ts4 = analyze_tiles(&z4, 8, 4, "8x4");
    assert_eq!(ts4.rt_tiles, 1);
    assert_eq!(ts4.non_rt_px_in_rt_tiles, 31);
    assert_eq!(ts4.fail_has_non_fw_mat_tiles, 1);

    println!("SELF-TEST & NEGATIVE CONTROLS: NC-1..NC-5 PASSED (NC-2 tilted mat40: {mismatch40}/{vis40} px drifted 1-ULP, {} / {} 8x4 tiles rejected purely by ULP; NC-5 shared-edge top-left vs bottom-right verified)", ts40.fail_ulp_only_tiles, ts40.fw_uniform_tag_tiles);
}

fn main() {
    let t0 = Instant::now();
    run_negative_controls();

    // Load all 22 frozen Kovik pages (read-only)
    let mut pages: Vec<Page> = Vec::new();
    let mut total_mixed = 0u64;
    for pack in PACKS {
        let bytes = std::fs::read(pack).expect("read frozen pack");
        append_city(
            &mut Mesh::default(),
            true,
            &bytes,
            Some(&mut |m| {
                assert!(FacadeVertex::supports(&m));
                let page_no = pages.len() + 1;
                let w = if m.vertices.len() <= 65536 { 2 } else { 4 };
                let packed: Vec<i8> = m
                    .vertices
                    .iter()
                    .map(|v| FacadeVertex::encode(v).normal_material[3])
                    .collect();
                let verts: Vec<[f32; 3]> = m.vertices.iter().map(|v| v.p).collect();
                let mut tri_mat = Vec::with_capacity(m.indices.len() / 3);
                for t in m.indices.chunks_exact(3) {
                    let k = packed[t[0] as usize];
                    if t.iter().all(|&i| packed[i as usize] == k) {
                        tri_mat.push(k);
                    } else {
                        total_mixed += 1;
                        tri_mat.push(-1);
                    }
                }
                pages.push(Page {
                    id: Identity {
                        page: page_no,
                        n: tri_mat.len() as u32,
                        w,
                    },
                    tiles: m.scenery,
                    vertices: verts,
                    indices: m.indices,
                    tri_mat,
                });
            }),
        );
    }
    assert_eq!(pages.len(), 22);
    assert_eq!(total_mixed, 0, "frozen Kovik pages must have 0 mixed triangles");
    println!("Loaded {} pages ({} tris, 0 mixed) in {:.2}s", pages.len(), pages.iter().map(|p| p.tri_mat.len()).sum::<usize>(), t0.elapsed().as_secs_f64());

    // Load expected triangle counts from whole.csv for verification
    let whole_txt = std::fs::read_to_string("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv").unwrap();
    let mut expected_tris = BTreeMap::<usize, u64>::new();
    for line in whole_txt.lines().skip(1) {
        let cols: Vec<_> = line.split(',').collect();
        expected_tris.insert(cols[0].parse().unwrap(), cols[3].parse().unwrap());
    }

    // Load parent.csv draws for anchor serials
    let anchor_set: BTreeSet<usize> = ANCHORS.iter().map(|&(s, _)| s).collect();
    let parent_txt = std::fs::read_to_string("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv").unwrap();
    let mut frame_draws = BTreeMap::<usize, Vec<(usize, usize, usize)>>::new();
    for line in parent_txt.lines().skip(1) {
        let cols: Vec<_> = line.split(',').collect();
        let ser: usize = cols[0].parse().unwrap();
        if anchor_set.contains(&ser) {
            let page: usize = cols[2].parse().unwrap();
            let lo: usize = cols[3].parse().unwrap();
            let hi: usize = cols[4].parse().unwrap();
            frame_draws.entry(ser).or_default().push((page, lo, hi));
        }
    }

    let mut f_geom = BufWriter::new(File::create("geom_buckets.csv").unwrap());
    writeln!(f_geom, "serial,label,submitted_tris,frustum_culled,degenerate_zero,surviving_clipped,cw_front_facing,ccw_back_facing,area_lt025,area_025_1,area_1_4,area_4_16,area_ge16,w_lt025,w_025_1,w_1_4,w_4_16,w_ge16,pre_hsr_samples,pre_hsr_quads,pre_hsr_helper_pct,vis_facade_px,screen_cov_pct,overdraw_ratio,vis_unique_tris,per_tri_quads,per_tri_helper_pct,per_tri_fw6_px,per_tri_fw6_bitexact_px").unwrap();

    let mut f_mat = BufWriter::new(File::create("visible_materials.csv").unwrap());
    writeln!(f_mat, "serial,label,material,class_name,is_fw_fast6,is_rt,vis_px,vis_share_pct,bitexact_px,ulp_drift_px,ulp_drift_pct").unwrap();

    let mut f_simd = BufWriter::new(File::create("simd_analysis.csv").unwrap());
    writeln!(f_simd, "serial,label,layout,occ_tiles,full32_tiles,mean_active_lanes,mean_tris_per_tile,p50_tris,p90_tris,max_tris,class1_pct,class2_pct,class3_pct,class4p_pct,same_page_pct,same_cell64_pct,rt_tiles_pct,non_rt_px_in_rt_tiles_pct,fw_in_fast6_tiles_pct,fw_uniform_tag_tiles_pct,fw_uniform_tag_px_pct,fw_bitexact_active_tiles_pct,fw_bitexact_active_px_pct,fw_bitexact_full32_tiles_pct,fw_bitexact_full32_px_pct,fail_non_fw_pct,fail_mixed_fw_pct,fail_ulp_only_pct,quad_occ,quad_partial_pct,quad_multi_tri_pct,quad_multi_class_pct").unwrap();

    let mut f_tie = BufWriter::new(File::create("tie_rule_compare.csv").unwrap());
    writeln!(f_tie, "serial,label,tl_vis_px,br_vis_px,vis_px_delta_tl_minus_br,tl_pre_samples,br_pre_samples,tl_only_px,br_only_px,both_diff_tri_px,both_diff_mat_px").unwrap();

    let mut zbuf = vec![VisPixel::default(); W * H];
    let mut zbuf_br = vec![VisPixel::default(); W * H];
    let mut touched_quads = Vec::with_capacity(256);

    for &(serial, label) in &ANCHORS {
        let tf = Instant::now();
        for p in &mut zbuf {
            *p = VisPixel::default();
        }
        for p in &mut zbuf_br {
            *p = VisPixel::default();
        }
        let (view, vp) = pose_at_serial(serial);
        let draws = &frame_draws[&serial];

        let mut submitted = 0u64;
        let mut frustum_culled = 0u64;
        let mut degenerate = 0u64;
        let mut surviving = 0u64;
        let mut front_facing = 0u64;
        let mut back_facing = 0u64;
        let mut b_cnt = [0u64; 5]; // <0.25, [0.25,1), [1,4), [4,16), >=16
        let mut b_area = [0.0f64; 5];
        let mut pre_samples = 0u64;
        let mut pre_quads = 0u64;
        let mut br_pre_samples = 0u64;
        let mut br_pre_quads = 0u64;
        let mut tri_uid = 0u32;

        for &(page_no, lo, hi) in draws {
            let pg = &pages[page_no - 1];
            let mut j = lo;
            while j < hi {
                let i0 = pg.indices[j] as usize;
                let i1 = pg.indices[j + 1] as usize;
                let i2 = pg.indices[j + 2] as usize;
                let t_idx = j / 3;
                let mat = pg.tri_mat[t_idx];
                j += 3;
                submitted += 1;
                tri_uid += 1;

                let wp = [
                    Vec3::from(pg.vertices[i0]),
                    Vec3::from(pg.vertices[i1]),
                    Vec3::from(pg.vertices[i2]),
                ];
                let v = [
                    vp * (wp[0] - view.p).extend(1.0),
                    vp * (wp[1] - view.p).extend(1.0),
                    vp * (wp[2] - view.p).extend(1.0),
                ];

                // Trivial frustum reject
                if (v[0].x < -v[0].w && v[1].x < -v[1].w && v[2].x < -v[2].w)
                    || (v[0].x > v[0].w && v[1].x > v[1].w && v[2].x > v[2].w)
                    || (v[0].y < -v[0].w && v[1].y < -v[1].w && v[2].y < -v[2].w)
                    || (v[0].y > v[0].w && v[1].y > v[1].w && v[2].y > v[2].w)
                    || (v[0].z < 0.0 && v[1].z < 0.0 && v[2].z < 0.0)
                    || (v[0].z > v[0].w && v[1].z > v[1].w && v[2].z > v[2].w)
                    || (v[0].w <= 0.0 && v[1].w <= 0.0 && v[2].w <= 0.0)
                {
                    frustum_culled += 1;
                    continue;
                }

                let (area, signed_area2) = clipped_screen_area_signed(v);
                if area == 0.0 {
                    // Distinguish frustum-clipped-empty vs degenerate
                    // Compute unclipped orientation if all w>0
                    let is_degen = if v[0].w > 0.0 && v[1].w > 0.0 && v[2].w > 0.0 {
                        let s0x = (1.0 + v[0].x / v[0].w) * (W as f32 * 0.5);
                        let s0y = (1.0 - v[0].y / v[0].w) * (H as f32 * 0.5);
                        let s1x = (1.0 + v[1].x / v[1].w) * (W as f32 * 0.5);
                        let s1y = (1.0 - v[1].y / v[1].w) * (H as f32 * 0.5);
                        let s2x = (1.0 + v[2].x / v[2].w) * (W as f32 * 0.5);
                        let s2y = (1.0 - v[2].y / v[2].w) * (H as f32 * 0.5);
                        edge_fn(s0x, s0y, s1x, s1y, s2x, s2y).abs() < 1e-6
                    } else {
                        false
                    };
                    if is_degen {
                        degenerate += 1;
                    } else {
                        frustum_culled += 1;
                    }
                    continue;
                }

                surviving += 1;
                // Metal default front-facing winding is MTLWinding::Clockwise (scene.rs non-cabin path sets no winding).
                // In viewport y-downward screen coordinates, f64 clipped difference cross product > 0 is CW (front-facing).
                // Note: MTLCullMode::None is active; both CW and CCW are rasterized. Do NOT use CCW count as a culling claim.
                if signed_area2 > 0.0 {
                    front_facing += 1;
                } else {
                    back_facing += 1;
                }

                let bi = if area < 0.25 {
                    0
                } else if area < 1.0 {
                    1
                } else if area < 4.0 {
                    2
                } else if area < 16.0 {
                    3
                } else {
                    4
                };
                b_cnt[bi] += 1;
                b_area[bi] += area;

                rasterize_tri_clip(
                    v,
                    wp,
                    tri_uid,
                    page_no as u8,
                    mat,
                    true,
                    &mut zbuf,
                    &mut pre_samples,
                    &mut pre_quads,
                    &mut touched_quads,
                );
                rasterize_tri_clip(
                    v,
                    wp,
                    tri_uid,
                    page_no as u8,
                    mat,
                    false,
                    &mut zbuf_br,
                    &mut br_pre_samples,
                    &mut br_pre_quads,
                    &mut touched_quads,
                );
            }
        }

        // Exact triangle count verification against whole.csv
        assert_eq!(submitted, expected_tris[&serial], "triangle count mismatch on serial {serial}");

        // Post-HSR visible pixel & material stats + Model B (per-primitive quad efficiency & per-tri ULP)
        let mut vis_px = 0u64;
        let mut mat_stats = BTreeMap::<i8, [u64; 2]>::new(); // [total_px, bitexact_px]
        // Map tri_uid -> (mat, px_count, first_bits, all_bits_equal, quad_set)
        let mut tri_vis = BTreeMap::<u32, (i8, u64, u32, bool, Vec<u32>)>::new();

        for y in 0..H {
            let row = y * W;
            for x in 0..W {
                let px = zbuf[row + x];
                if px.z < 0.0 {
                    continue;
                }
                vis_px += 1;
                let exact = px.interp_w.to_bits() == (px.mat as f32).to_bits();
                let ms = mat_stats.entry(px.mat).or_default();
                ms[0] += 1;
                if exact {
                    ms[1] += 1;
                }
                let qid = (((y as u32) >> 1) << 16) | ((x as u32) >> 1);
                let tv = tri_vis.entry(px.tri_uid).or_insert_with(|| (px.mat, 0, px.interp_w.to_bits(), true, Vec::new()));
                tv.1 += 1;
                if px.interp_w.to_bits() != tv.2 {
                    tv.3 = false;
                }
                if !tv.4.contains(&qid) {
                    tv.4.push(qid);
                }
            }
        }

        let vis_unique_tris = tri_vis.len() as u64;
        let mut per_tri_quads = 0u64;
        let mut per_tri_fw6_px = 0u64;
        let mut per_tri_fw6_bitexact_px = 0u64;
        for (_, (mat, cnt, bits, all_eq, qs)) in &tri_vis {
            per_tri_quads += qs.len() as u64;
            let (_, _, is_fw6, _) = classify_mat(*mat);
            if is_fw6 {
                per_tri_fw6_px += *cnt;
                if *all_eq && fw_fast6_class_f32(f32::from_bits(*bits)).is_some() {
                    per_tri_fw6_bitexact_px += *cnt;
                }
            }
        }
        let per_tri_helper_pct = if per_tri_quads > 0 {
            100.0 * (1.0 - (vis_px as f64) / ((per_tri_quads * 4) as f64))
        } else {
            0.0
        };
        let pre_helper_pct = if pre_quads > 0 {
            100.0 * (1.0 - (pre_samples as f64) / ((pre_quads * 4) as f64))
        } else {
            0.0
        };
        let overdraw = if vis_px > 0 { pre_samples as f64 / vis_px as f64 } else { 0.0 };
        let screen_cov = 100.0 * (vis_px as f64) / ((W * H) as f64);

        writeln!(
            f_geom,
            "{serial},{label},{submitted},{frustum_culled},{degenerate},{surviving},{front_facing},{back_facing},{},{},{},{},{},{:.2},{:.2},{:.2},{:.2},{:.2},{pre_samples},{pre_quads},{pre_helper_pct:.2},{vis_px},{screen_cov:.2},{overdraw:.3},{vis_unique_tris},{per_tri_quads},{per_tri_helper_pct:.2},{per_tri_fw6_px},{per_tri_fw6_bitexact_px}",
            b_cnt[0], b_cnt[1], b_cnt[2], b_cnt[3], b_cnt[4],
            b_area[0], b_area[1], b_area[2], b_area[3], b_area[4],
        ).unwrap();

        for (mat, [cnt, exact]) in &mat_stats {
            let (_, cname, is_fw6, is_rt) = classify_mat(*mat);
            let share = 100.0 * (*cnt as f64) / (vis_px.max(1) as f64);
            let drift = cnt - exact;
            let drift_pct = 100.0 * (drift as f64) / (*cnt as f64);
            writeln!(
                f_mat,
                "{serial},{label},{mat},{cname},{},{},{cnt},{share:.3},{exact},{drift},{drift_pct:.3}",
                u8::from(is_fw6), u8::from(is_rt)
            ).unwrap();
        }

        // 2x2 Quad post-HSR analysis
        let mut quad_occ = 0u64;
        let mut quad_partial = 0u64;
        let mut quad_multi_tri = 0u64;
        let mut quad_multi_class = 0u64;
        for qy in 0..((H + 1) / 2) {
            let y0 = qy * 2;
            let y1 = (y0 + 2).min(H);
            for qx in 0..((W + 1) / 2) {
                let x0 = qx * 2;
                let x1 = (x0 + 2).min(W);
                let mut cnt = 0u8;
                let mut t0_id = 0u32;
                let mut multi_t = false;
                let mut cmask = 0u32;
                for y in y0..y1 {
                    let row = y * W;
                    for x in x0..x1 {
                        let px = zbuf[row + x];
                        if px.z < 0.0 {
                            continue;
                        }
                        if cnt == 0 {
                            t0_id = px.tri_uid;
                        } else if px.tri_uid != t0_id {
                            multi_t = true;
                        }
                        let (cid, _, _, _) = classify_mat(px.mat);
                        cmask |= 1u32 << cid;
                        cnt += 1;
                    }
                }
                if cnt == 0 {
                    continue;
                }
                quad_occ += 1;
                if cnt < 4 {
                    quad_partial += 1;
                }
                if multi_t {
                    quad_multi_tri += 1;
                }
                if cmask.count_ones() > 1 {
                    quad_multi_class += 1;
                }
            }
        }

        for &(tw, th, lyr) in &[(8usize, 4usize, "8x4"), (4usize, 8usize, "4x8")] {
            let ts = analyze_tiles(&zbuf, tw, th, lyr);
            let ot = ts.occ_tiles.max(1) as f64;
            let vp = ts.total_vis_px.max(1) as f64;
            let nrp = ts.non_rt_px_total.max(1) as f64;
            let qo = quad_occ.max(1) as f64;
            writeln!(
                f_simd,
                "{serial},{label},{},{},{},{:.2},{:.2},{},{},{},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{quad_occ},{:.2},{:.2},{:.2}",
                ts.layout,
                ts.occ_tiles,
                ts.full32_tiles,
                ts.total_vis_px as f64 / ot,
                ts.total_tri_sum as f64 / ot,
                ts.tri_p50,
                ts.tri_p90,
                ts.tri_max,
                100.0 * ts.class1_tiles as f64 / ot,
                100.0 * ts.class2_tiles as f64 / ot,
                100.0 * ts.class3_tiles as f64 / ot,
                100.0 * ts.class4p_tiles as f64 / ot,
                100.0 * ts.same_page_tiles as f64 / ot,
                100.0 * ts.same_cell64_tiles as f64 / ot,
                100.0 * ts.rt_tiles as f64 / ot,
                100.0 * ts.non_rt_px_in_rt_tiles as f64 / nrp,
                100.0 * ts.fw_in_fast6_tiles as f64 / ot,
                100.0 * ts.fw_uniform_tag_tiles as f64 / ot,
                100.0 * ts.fw_uniform_tag_px as f64 / vp,
                100.0 * ts.fw_bitexact_active_tiles as f64 / ot,
                100.0 * ts.fw_bitexact_active_px as f64 / vp,
                100.0 * ts.fw_bitexact_full32_tiles as f64 / ot,
                100.0 * ts.fw_bitexact_full32_px as f64 / vp,
                100.0 * ts.fail_has_non_fw_mat_tiles as f64 / ot,
                100.0 * ts.fail_mixed_fw_tags_tiles as f64 / ot,
                100.0 * ts.fail_ulp_only_tiles as f64 / ot,
                100.0 * quad_partial as f64 / qo,
                100.0 * quad_multi_tri as f64 / qo,
                100.0 * quad_multi_class as f64 / qo,
            ).unwrap();
        }

        // Compare Top-Left (primary) vs Bottom-Right (legacy) tie-rule ownership
        let mut br_vis_px = 0u64;
        let mut tl_only = 0u64;
        let mut br_only = 0u64;
        let mut both_diff_tri = 0u64;
        let mut both_diff_mat = 0u64;
        for idx in 0..(W * H) {
            let a = zbuf[idx];
            let b = zbuf_br[idx];
            let ha = a.z >= 0.0;
            let hb = b.z >= 0.0;
            if hb {
                br_vis_px += 1;
            }
            match (ha, hb) {
                (true, false) => tl_only += 1,
                (false, true) => br_only += 1,
                (true, true) => {
                    if a.tri_uid != b.tri_uid {
                        both_diff_tri += 1;
                    }
                    if a.mat != b.mat {
                        both_diff_mat += 1;
                    }
                }
                (false, false) => {}
            }
        }
        writeln!(
            f_tie,
            "{serial},{label},{vis_px},{br_vis_px},{},{pre_samples},{br_pre_samples},{tl_only},{br_only},{both_diff_tri},{both_diff_mat}",
            vis_px as i64 - br_vis_px as i64
        ).unwrap();

        println!(
            "Frame {serial} ({label}): submitted={submitted} surviving={surviving} vis_px(TL)={vis_px} vis_px(BR)={br_vis_px} ({screen_cov:.1}%) overdraw={overdraw:.2}x pre_helper={pre_helper_pct:.1}% per_tri_helper={per_tri_helper_pct:.1}% ({:.2}s)",
            tf.elapsed().as_secs_f64()
        );
    }
    println!("DONE in {:.2}s", t0.elapsed().as_secs_f64());
}
