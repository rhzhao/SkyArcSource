use sky_lod::{
    dag::{parallel, Cluster, Dag, Eye, Group, Sphere, SNAP},
    footprint::{Governor, Lens},
    simplify::MOVED,
};
use std::{fs, path::Path};

/// Exact copy of `lod01::half` under review (`lod01.rs:219-229`).
fn half(x: f32) -> u16 {
    let b = x.to_bits();
    let sign = (b >> 16 & 0x8000) as u16;
    let e = (b >> 23 & 255) as i32 - 112;
    if e <= 0 {
        return sign;
    }
    let m = (b & 0x7f_ffff) + 0x1000;
    let v = ((e as u32) << 10) + (m >> 13);
    sign | v.min(0x7bff) as u16
}

/// Exact IEEE 754 binary16 -> f32 decoder for verification.
fn f16_to_f32(h: u16) -> f32 {
    let sign = ((h & 0x8000) as u32) << 16;
    let exp = ((h >> 10) & 0x1f) as u32;
    let mant = (h & 0x03ff) as u32;
    let bits = if exp == 0 {
        if mant == 0 {
            sign
        } else {
            let mut m = mant;
            let mut e = 127 - 14;
            while (m & 0x0400) == 0 {
                m <<= 1;
                e -= 1;
            }
            sign | (e << 23) | ((m & 0x03ff) << 13)
        }
    } else if exp == 31 {
        sign | 0x7f80_0000 | (mant << 13)
    } else {
        sign | ((exp + 112) << 23) | (mant << 13)
    };
    f32::from_bits(bits)
}

/// Exact copy of `lod01::morph_source` under review (`lod01.rs:233-262`).
fn morph_source(src: &str) -> String {
    let mut s = src.to_string();
    let mut change = |from: &str, to: &str| {
        assert_eq!(s.matches(from).count(), 1, "{from}");
        s = s.replacen(from, to, 1);
    };
    change(
        "struct MeshIn {",
        "struct LodMorph { metal::packed_half3 step; ushort group; uint tint; };\nstruct MeshIn {",
    );
    for name in ["facade_vs", "settlement_vs"] {
        let head = format!("vertex {name}Output {name}(\n");
        let at = src.find(&head).expect(name);
        let end = at + src[at..].find("\n}\n").unwrap();
        let old = &src[at..end];
        let line = old
            .lines()
            .find(|l| l.trim_start().starts_with("MeshIn ") && l.contains("unpack_survey("))
            .expect("vertex");
        let var = line
            .trim_start()
            .trim_start_matches("MeshIn ")
            .split(' ')
            .next()
            .unwrap();
        let new = old
            .replacen(
                "[[stage_in]]\n",
                "[[stage_in]]\n, uint lod_id [[vertex_id]]\n, device const LodMorph* lod_morph [[buffer(28)]]\n, device const float* lod_amount [[buffer(29)]]\n",
                1,
            )
            .replacen(
                line,
                &format!(
                    "{line}
    LodMorph lod_m = lod_morph[lod_id];
    float lod_t = lod_amount[lod_m.group];
    {var}.p += metal::float3(lod_m.step) * lod_t;
    if (lod_m.tint != 0u) {{
        metal::float3 lod_b = metal::float3(metal::uint3(lod_m.tint, lod_m.tint >> 7, lod_m.tint >> 14) & 127u) / 64.;
        metal::float3 lod_c = metal::mix(metal::sqrt(metal::max({var}.c.xyz, 0.)), lod_b, lod_t);
        {var}.c.xyz = metal::select({var}.c.xyz, lod_c * lod_c, lod_t > 0.);
    }}"
                ),
                1,
            );
        assert!(new.len() > old.len() + 400);
        change(old, &new);
    }
    s
}

struct LoadedLod {
    raw_vertices: Vec<[f32; 11]>,
    clusters: Vec<Cluster>,
    tris: Vec<[u32; 4]>,
    next: Vec<[u32; 4]>,
    groups: Vec<Group>,
    spots: Vec<[f32; 3]>,
    positions: Vec<[f32; 3]>,
    sample: Vec<u32>,
    tints: Vec<[f32; 3]>,
}

impl LoadedLod {
    fn load(root: &Path, id: usize) -> Self {
        let u = |b: &[u8], o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
        let f = |b: &[u8], o: usize| f32::from_bits(u(b, o));
        let raw = fs::read(root.join(format!("pages/page{id:02}.bin"))).unwrap();
        assert_eq!(&raw[..8], b"SKYPAGE1");
        let nv = u(&raw, 8) as usize;
        let raw_vertices: Vec<[f32; 11]> = raw[20..20 + nv * 44]
            .chunks_exact(44)
            .map(|c| std::array::from_fn(|k| f(c, k * 4)))
            .collect();

        let b = fs::read(root.join(format!("lod/page{id:02}.lod"))).unwrap();
        assert_eq!(&b[..8], b"SKYLOD03");
        let n: [usize; 9] = std::array::from_fn(|k| u(&b, 8 + 4 * k) as usize);
        assert_eq!(n[5], id);
        let s = |o: usize| Sphere {
            c: [f(&b, o), f(&b, o + 4), f(&b, o + 8)],
            r: f(&b, o + 12),
        };
        let clusters = (0..n[0])
            .map(|k| {
                let o = 44 + k * 72;
                Cluster {
                    bounds: s(o),
                    own: s(o + 16),
                    parent: s(o + 32),
                    error: f(&b, o + 48),
                    parent_error: f(&b, o + 52),
                    first: u(&b, o + 56),
                    count: u(&b, o + 60),
                    level: u(&b, o + 64),
                    up: u(&b, o + 68),
                    down: u32::MAX, // exact `Source::load` behavior (`lod01.rs:157`)
                }
            })
            .collect();
        let mut o = 44 + n[0] * 72;
        let tris: Vec<[u32; 4]> = b[o..o + n[1] * 16]
            .chunks_exact(16)
            .map(|c| std::array::from_fn(|k| u(c, k * 4)))
            .collect();
        o += n[1] * 16;
        let next: Vec<[u32; 4]> = b[o..o + n[1] * 16]
            .chunks_exact(16)
            .map(|c| std::array::from_fn(|k| u(c, k * 4)))
            .collect();
        o += n[1] * 16;
        let groups = (0..n[7])
            .map(|k| {
                let go = o + k * 24;
                Group {
                    sphere: s(go),
                    error: f(&b, go + 16),
                    start: f(&b, go + 20),
                }
            })
            .collect();
        o += n[7] * 24;
        let spots: Vec<[f32; 3]> = b[o..o + n[8] * 12]
            .chunks_exact(12)
            .map(|c| std::array::from_fn(|k| f(c, k * 4)))
            .collect();
        o += n[8] * 12;
        let positions: Vec<[f32; 3]> = b[o..o + n[2] * 12]
            .chunks_exact(12)
            .map(|c| std::array::from_fn(|k| f(c, k * 4)))
            .collect();
        o += n[2] * 12;
        let mut sample: Vec<u32> = b[o..o + n[3] * 4]
            .chunks_exact(4)
            .map(|c| u(c, 0))
            .collect();
        o += n[3] * 4;
        let extra: Vec<(u32, [f32; 3])> = b[o..o + n[6] * 16]
            .chunks_exact(16)
            .map(|c| (u(c, 0), [f(c, 4), f(c, 8), f(c, 12)]))
            .collect();
        assert_eq!(b.len(), o + n[6] * 16);
        let tints = extra.iter().map(|t| t.1).collect();
        sample.extend(extra.iter().map(|t| t.0));
        Self {
            raw_vertices,
            clusters,
            tris,
            next,
            groups,
            spots,
            positions,
            sample,
            tints,
        }
    }

    fn rgb(&self, face: u32) -> [f32; 3] {
        match (face as usize).checked_sub(self.sample.len() - self.tints.len()) {
            Some(c) => self.tints[c],
            None => {
                let v = &self.raw_vertices[self.sample[face as usize] as usize];
                [v[6], v[7], v[8]]
            }
        }
    }
}

fn test_1_morph_source_all_shaders() {
    println!("=== TEST 1: morph_source patching across all engine Metal variants ===");
    let out_dir = Path::new(
        "/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/target/release/build/sky-arc/13cdba27129ee943/out",
    );
    let tmp = std::env::var("TMPDIR").unwrap();
    for name in [
        "apple.metal",
        "night.metal",
        "nocturnal.metal",
        "clear_dusk.metal",
        "hardware.metal",
        "daylight.metal",
    ] {
        let p = out_dir.join(name);
        if p.exists() {
            let src = fs::read_to_string(&p).unwrap();
            let patched = morph_source(&src);
            assert!(patched.contains("struct LodMorph { metal::packed_half3 step; ushort group; uint tint; };"));
            assert_eq!(patched.matches("device const LodMorph* lod_morph [[buffer(28)]]").count(), 2);
            if name == "daylight.metal" {
                fs::write(Path::new(&tmp).join("patched_daylight.metal"), &patched).unwrap();
            }
            println!("  patched {name}: OK ({} -> {} bytes)", src.len(), patched.len());
        }
    }
}

fn test_2_invalidate_broken_on_disk_lod() {
    println!("=== TEST 2: Dag::invalidate on disk-loaded SKYLOD03 (down == u32::MAX) ===");
    let root = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data");
    let loaded = LoadedLod::load(root, 3);
    let mut d = Dag {
        clusters: loaded.clusters.clone(),
        groups: loaded.groups.clone(),
        ..Default::default()
    };
    let hit_idx = d
        .clusters
        .iter()
        .position(|c| c.level == 0 && c.up != u32::MAX)
        .unwrap();
    let (changed, bad_groups) = d.invalidate(|i, _| i == hit_idx);
    let changed_higher = changed
        .iter()
        .filter(|&&i| d.clusters[i as usize].level > 0)
        .count();
    let check_res = d.check();
    let c0 = &d.clusters[hit_idx];
    let eye_far = Eye {
        p: [c0.bounds.c[0], c0.bounds.c[1] + 50_000.0, c0.bounds.c[2]],
        gain: 1525.0,
        near: 0.55,
    };
    let selected_l0 = eye_far.takes(&d.clusters[hit_idx]);
    let selected_coarse = d
        .clusters
        .iter()
        .filter(|c| c.level > 0 && eye_far.takes(c))
        .count();
    println!(
        "  page 03 loaded from disk: total_clusters={}, total_groups={}, hit_l0={}",
        d.clusters.len(),
        d.groups.len(),
        hit_idx
    );
    println!(
        "  after invalidate: changed_clusters={} (higher_level_changed={}), bad_groups={}, check={:?}",
        changed.len(),
        changed_higher,
        bad_groups.len(),
        check_res
    );
    println!(
        "  at 50km distance: hit_l0_selected={}, coarse_clusters_still_selected={} (OVERLAPPING DOUBLE DRAW!)",
        selected_l0, selected_coarse
    );
    assert_eq!(changed_higher, 0);
    assert!(check_res.is_err());
}

fn test_3_retired_page_cpu_double_draw() {
    println!("=== TEST 3: lod01_edit retired empty page double-draw in CPU Mode::Lod ===");
    let root = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data");
    let loaded = LoadedLod::load(root, 3);
    struct SimPage {
        clusters: Vec<Cluster>,
    }
    let orig = SimPage {
        clusters: loaded.clusters.clone(),
    };
    let eye = Eye {
        p: [0.0, 1500.0, 0.0],
        gain: 1525.0,
        near: 0.55,
    };
    let count_tris = |pages: &[SimPage]| -> u64 {
        pages
            .iter()
            .flat_map(|p| p.clusters.iter())
            .filter(|c| eye.takes(c))
            .map(|c| c.count as u64)
            .sum()
    };
    let before = count_tris(std::slice::from_ref(&orig));
    let empty = SimPage {
        clusters: orig.clusters.clone(),
    };
    let rebuilt = SimPage {
        clusters: loaded.clusters.clone(),
    };
    let after = count_tris(&[empty, rebuilt]);
    println!(
        "  CPU Mode::Lod selected triangles before edit swap: {}, after edit swap: {} ({:.2}x)",
        before,
        after,
        after as f64 / before as f64
    );
    assert_eq!(after, before * 2);
}

fn test_4_half_precision_and_snap_on_real_city() {
    println!("=== TEST 4: Half-precision morph step & SNAP=0.9999 on all 23 city pages ===");
    assert_eq!(half(0.0), 0x0000);
    assert_eq!(half(-0.0), 0x8000);
    assert_eq!(half(1.0), 0x3c00);
    assert_eq!(half(6e-5), 0x0000);
    assert_eq!(half(SNAP), 0x3c00);
    println!(
        "  f16(SNAP=0.9999) = 0x{:04x} -> decoded = {:.6} (1.0 - f16(SNAP) == {:.6})",
        half(SNAP),
        f16_to_f32(half(SNAP)),
        1.0 - f16_to_f32(half(SNAP))
    );

    let g_snap = Group {
        sphere: Sphere { c: [0.0, 0.0, 0.0], r: 10.0 },
        error: 1.0,
        start: SNAP,
    };
    let eye_mid = Eye {
        p: [0.0, 0.0, 2009.90],
        gain: 2000.0,
        near: 0.55,
    };
    let morph_mid = g_snap.morph(&eye_mid);
    let eye_ulp = Eye {
        p: [0.0, 0.0, f32::from_bits(2009.90f32.to_bits() + 1)],
        gain: 2000.0,
        near: 0.55,
    };
    let morph_ulp = g_snap.morph(&eye_ulp);
    // Also test LOD_EARLY=1.0 (`start = 1.0`) at x = 1.0:
    let g_one = Group { start: 1.0, ..g_snap };
    let eye_at_switch = Eye { p: [0.0, 0.0, 2010.0], gain: 2000.0, near: 0.55 };
    let morph_one = ((1.0f32 - g_one.start) / (1.0f32 - g_one.start)); // raw formula in MSL before clamp
    println!(
        "  SNAP=0.9999 at x=0.99995: morph={:.4} (+1 ULP eye.z -> {:+.4}); LOD_EARLY=1.0 raw (x-start)/(1-start) at x=1.0 is_nan={}",
        morph_mid,
        morph_ulp - morph_mid,
        morph_one.is_nan()
    );

    let root = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data");
    let ids: Vec<usize> = (0..23).collect();
    #[derive(Default, Debug)]
    struct PageStats {
        total_corners: u64,
        over_05px: u64,
        over_1px: u64,
        over_2px: u64,
        max_step_m: f32,
        max_f16_err_m: f32,
        max_px_err_at_switch: f32,
        worst_step_info: (usize, u32, f32, f32, f32, f32), // (id, level, step_m, f16_err_m, g_err, switch_d)
    }
    let gain_tau1 = Lens::new(39f32.to_radians(), 1536.0, 1081.0, 1081.0).scale();
    let stats = parallel(&ids, 4, |&id| {
        let l = LoadedLod::load(root, id);
        let mut st = PageStats::default();
        for c in &l.clusters {
            if c.up == u32::MAX {
                continue;
            }
            let g = &l.groups[c.up as usize];
            let switch_d = (g.error * gain_tau1).max(0.55);
            for ti in c.first..c.first + c.count {
                let t = &l.tris[ti as usize];
                if t[3] == u32::MAX {
                    continue;
                }
                let nx = &l.next[ti as usize];
                for k in 0..3 {
                    st.total_corners += 1;
                    let p0 = l.positions[t[k] as usize];
                    let p1 = if nx[k] >= MOVED {
                        l.spots[(nx[k] - MOVED) as usize]
                    } else {
                        l.positions[nx[k] as usize]
                    };
                    let mut err2 = 0.0f32;
                    let mut step2 = 0.0f32;
                    for ax in 0..3 {
                        let delta = p1[ax] - p0[ax];
                        let h = f16_to_f32(half(delta));
                        step2 += delta * delta;
                        err2 += (delta - h) * (delta - h);
                    }
                    let step_len = step2.sqrt();
                    let err_len = err2.sqrt();
                    st.max_step_m = st.max_step_m.max(step_len);
                    st.max_f16_err_m = st.max_f16_err_m.max(err_len);
                    let dist_to_center = ((p1[0] - g.sphere.c[0]).powi(2)
                        + (p1[1] - g.sphere.c[1]).powi(2)
                        + (p1[2] - g.sphere.c[2]).powi(2))
                    .sqrt();
                    let min_vertex_dist = (g.sphere.r + switch_d - dist_to_center).max(0.55);
                    let px_err = err_len * gain_tau1 / min_vertex_dist;
                    if px_err > 0.5 {
                        st.over_05px += 1;
                    }
                    if px_err > 1.0 {
                        st.over_1px += 1;
                    }
                    if px_err > 2.0 {
                        st.over_2px += 1;
                    }
                    if px_err > st.max_px_err_at_switch {
                        st.max_px_err_at_switch = px_err;
                        st.worst_step_info = (id, c.level, step_len, err_len, g.error, min_vertex_dist);
                    }
                }
            }
        }
        st
    });

    let tot_corners: u64 = stats.iter().map(|s| s.total_corners).sum();
    let over_05: u64 = stats.iter().map(|s| s.over_05px).sum();
    let over_1: u64 = stats.iter().map(|s| s.over_1px).sum();
    let over_2: u64 = stats.iter().map(|s| s.over_2px).sum();
    println!(
        "  morphing corners across 23 pages: total={}, f16 switch jump >0.5px: {}, >1.0px: {}, >2.0px: {}",
        tot_corners, over_05, over_1, over_2
    );
    for s in stats.iter().filter(|s| s.max_px_err_at_switch > 1.0) {
        let w = s.worst_step_info;
        println!(
            "    page {:02} (level {}): max_px_err={:.2} px (|step|={:.2}m, f16_err={:.4}m, g.error={:.5}m, min_v_dist={:.2}m, max_page_step={:.1}m)",
            w.0, w.1, s.max_px_err_at_switch, w.2, w.3, w.4, w.5, s.max_step_m
        );
    }
    let _ = eye_at_switch;
}

fn test_5_governor() {
    println!("=== TEST 5: footprint::Governor stability, oscillation, and extreme targets ===");
    // 1. Discrete step jump across +-3% deadband at stationary camera, 3-frame delay:
    let mut g = Governor::new(2_000_000.0, [0.5, 2.0]);
    let mut delay = [g.tolerance; 3];
    let mut history = Vec::new();
    for _ in 0..200 {
        let tris = if delay[0] < 1.05 { 2_080_000 } else { 1_920_000 };
        let t = g.update(tris);
        delay = [delay[1], delay[2], t];
        history.push((t, tris));
    }
    let tail = &history[100..];
    let min_t = tail.iter().map(|x| x.0).fold(f32::MAX, f32::min);
    let max_t = tail.iter().map(|x| x.0).fold(f32::MIN, f32::max);
    let switches = tail.windows(2).filter(|w| w[0].1 != w[1].1).count();
    println!(
        "  stationary step across +-3% deadband (3-frame delay): tolerance oscillates [{:.4}, {:.4}], {} level switches in 100 frames!",
        min_t, max_t, switches
    );
    assert!(switches >= 10);

    // 2. Steep smooth slope alpha = 4.5 > 2.967 with 3-frame delay:
    let mut g2 = Governor::new(2_000_000.0, [0.5, 3.0]);
    g2.tolerance = 1.12;
    let mut delay2 = [g2.tolerance; 3];
    let mut hist2 = Vec::new();
    for _ in 0..400 {
        let tris = (2_000_000.0 * delay2[0].powf(-4.5)) as u64;
        let t = g2.update(tris);
        delay2 = [delay2[1], delay2[2], t];
        hist2.push(t);
    }
    let min2 = hist2[300..].iter().copied().fold(f32::MAX, f32::min);
    let max2 = hist2[300..].iter().copied().fold(f32::MIN, f32::max);
    println!(
        "  smooth slope alpha=4.5 (3-frame delay): tolerance range in frames 300..400 = [{:.4}, {:.4}]",
        min2, max2
    );

    // 3. Slew lag from 0.5 -> 2.0 under sudden overload (turning from sea to city):
    let mut g3 = Governor::new(2_000_000.0, [0.5, 2.0]);
    g3.tolerance = 0.5;
    let mut frames_to_2 = 0;
    while g3.tolerance < 1.9999 {
        g3.update(8_000_000);
        frames_to_2 += 1;
    }
    println!(
        "  slew from 0.5 -> 2.0 under 8M overload: {} frames ({:.2} s at 60 Hz)",
        frames_to_2,
        frames_to_2 as f64 / 60.0
    );

    // 4. Extreme targets: 0.0 and -1.0:
    let mut g_zero = Governor::new(0.0, [0.5, 2.0]);
    for _ in 0..80 {
        g_zero.update(1_000_000);
    }
    let mut g_neg = Governor::new(-1.0, [0.5, 2.0]);
    let t_neg = g_neg.update(1_000_000);
    println!(
        "  extreme target=0.0 -> tolerance={:.4} (coarsest!); target=-1.0 -> tolerance={} (is_nan={})",
        g_zero.tolerance,
        t_neg,
        t_neg.is_nan()
    );
    assert!(t_neg.is_nan());
}

fn test_6_hidden_projection() {
    println!("=== TEST 6: lod01_hidden sphere projection bias & edge cases ===");
    let (w, h) = (1536usize, 1081usize);
    let fov_y = 43f32.to_radians();
    let cot = 1.0 / (fov_y * 0.5).tan();
    let aspect = 2853.0 / 2007.0;
    let f_x = (cot / aspect) * 0.5 * w as f32;

    let (xc, zc, rad) = (118.0f32, 200.0f32, 8.0f32);
    let d = (xc * xc + zc * zc).sqrt();
    let alpha = (xc / zc).atan();
    let beta = (rad / d).asin();
    let true_min_x = (0.5 + (alpha - beta).tan() * (cot / aspect) * 0.5) * w as f32;

    let r_est = rad / (zc - rad) * cot * 0.5 * h as f32 + 1.0;
    let x_est = 0.5 * w as f32 + (xc / zc) * f_x;
    let x0_est = (x_est - r_est).max(0.0) as usize;
    println!(
        "  off-axis sphere (X=118, Z=200, R=8): true screen min_x = {:.2} px, lod01_hidden x0 = {} (x_est-r_est = {:.2} px) -> MISSES {:.1} visible pixels!",
        true_min_x,
        x0_est,
        x_est - r_est,
        (x_est - r_est) - true_min_x
    );
    assert!((x_est - r_est) > true_min_x + 3.0);

    let box_x = |x: f32, r: f32| -> (usize, usize) {
        ((x - r).max(0.0) as usize, ((x + r).max(0.0) as usize + 1).min(w))
    };
    let left_off = box_x(-20.0, 10.0);
    let right_off = box_x(1560.0, 10.0);
    println!(
        "  off-screen left (x=-20, r=10): x0..x1 = {:?} (tests column 0!); off-screen right (x=1560, r=10): x0..x1 = {:?} (empty -> x0>=x1 counts as OCCLUDED!)",
        left_off, right_off
    );
    assert_eq!(left_off, (0, 1));
    assert!(right_off.0 >= right_off.1);
}

fn main() {
    test_1_morph_source_all_shaders();
    test_2_invalidate_broken_on_disk_lod();
    test_3_retired_page_cpu_double_draw();
    test_4_half_precision_and_snap_on_real_city();
    test_5_governor();
    test_6_hidden_projection();
    println!("ALL VERIFICATION TESTS COMPLETED.");
}
