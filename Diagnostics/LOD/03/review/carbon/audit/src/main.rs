use std::collections::BTreeMap;
use std::fs;
use std::io::Read;
use std::path::Path;

fn p_idx(sorted: &[f64], p: f64) -> f64 {
    if sorted.is_empty() {
        return 0.0;
    }
    let idx = ((p * sorted.len() as f64) as usize).min(sorted.len() - 1);
    sorted[idx]
}

fn p_interp(sorted: &[f64], p: f64) -> f64 {
    if sorted.is_empty() {
        return 0.0;
    }
    if sorted.len() == 1 {
        return sorted[0];
    }
    let pos = p * (sorted.len() - 1) as f64;
    let lo = pos.floor() as usize;
    let hi = pos.ceil() as usize;
    let frac = pos - lo as f64;
    sorted[lo] * (1.0 - frac) + sorted[hi] * frac
}

fn median(sorted: &[f64]) -> f64 {
    p_interp(sorted, 0.5)
}

fn mean(v: &[f64]) -> f64 {
    if v.is_empty() {
        0.0
    } else {
        v.iter().sum::<f64>() / v.len() as f64
    }
}

fn stddev(v: &[f64]) -> f64 {
    if v.len() < 2 {
        return 0.0;
    }
    let m = mean(v);
    (v.iter().map(|x| (x - m).powi(2)).sum::<f64>() / (v.len() - 1) as f64).sqrt()
}

fn round_page16k(n: usize) -> usize {
    (n + 16383) & !16383
}

struct FarStat {
    page: usize,
    file_bytes: usize,
    ship_v: usize,
    ship_i: usize,
    ship_i_bytes: usize,
    samples: usize,
    groups: usize,
    batches: usize,
    dry: usize,
    clusters: usize,
    stride: usize,
    extra_v: usize,
    extra_bytes: usize,
    lod_i: usize,
    index_bytes: usize,
    cpu_meta_bytes: usize,
    body_len: usize,
    body_cap: usize,
    prev_cap_plus_cap: usize,
    level0_tris: usize,
    u16_cluster_indices: usize,
    u16_batch_indices: usize,
    zero_n_batches: usize,
}

fn analyze_far() {
    println!("================ 1. FAR3 (SKYFAR02) MEMORY & FORMAT AUDIT ================");
    let dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/data/far3");
    let pages_dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/data/pages");
    let mut stats = Vec::new();
    let mut animated_51_52_tris = 0usize;
    for page in 0..23usize {
        // Also check raw shipping page for part == 3.5 && (k == 51 || k == 52)
        let raw_path = pages_dir.join(format!("page{page:02}.bin"));
        if let Ok(raw) = fs::read(&raw_path) {
            if &raw[..8] == b"SKYPAGE1" {
                let nv = u32::from_le_bytes(raw[8..12].try_into().unwrap()) as usize;
                let ni = u32::from_le_bytes(raw[12..16].try_into().unwrap()) as usize;
                let v_off = 20;
                let i_off = 20 + nv * 44;
                for t in 0..ni / 3 {
                    let idx0 = u32::from_le_bytes(raw[i_off + t * 12..i_off + t * 12 + 4].try_into().unwrap()) as usize;
                    let vo = v_off + idx0 * 44;
                    let k = f32::from_le_bytes(raw[vo + 36..vo + 40].try_into().unwrap());
                    let part = f32::from_le_bytes(raw[vo + 40..vo + 44].try_into().unwrap());
                    if (part - 3.5).abs() < 1e-4 && ((k - 51.0).abs() < 1e-4 || (k - 52.0).abs() < 1e-4) {
                        animated_51_52_tris += 1;
                    }
                }
            }
        }

        let path = dir.join(format!("page{page:02}.far"));
        let bytes = fs::read(&path).expect("read far3");
        assert_eq!(&bytes[..8], b"SKYFAR02");
        let n: [usize; 12] = std::array::from_fn(|k| {
            u32::from_le_bytes(bytes[8 + k * 4..12 + k * 4].try_into().unwrap()) as usize
        });
        let [pg, ship_v, ship_i, _crc_v, _crc_i, groups, batches, dry, clusters, stride, extra_v, lod_i] = n;
        let samples = 0usize;
        assert_eq!(pg, page);
        let mut body = Vec::new();
        flate2::read::DeflateDecoder::new(&bytes[56..])
            .read_to_end(&mut body)
            .expect("inflate");
        let body_len = body.len();
        let body_cap = body.capacity();
        let prev_cap_plus_cap = if body_cap > 0 { body_cap + body_cap / 2 } else { 0 };

        let mut at = groups * 20;
        let mut batch_vec = Vec::with_capacity(batches);
        let mut zero_n_batches = 0;
        for k in 0..batches {
            let o = at + k * 32;
            let down = u32::from_le_bytes(body[o + 16..o + 20].try_into().unwrap());
            let up = u32::from_le_bytes(body[o + 20..o + 24].try_into().unwrap());
            let first = u32::from_le_bytes(body[o + 24..o + 28].try_into().unwrap());
            let bn = u32::from_le_bytes(body[o + 28..o + 32].try_into().unwrap());
            if bn == 0 {
                zero_n_batches += 1;
            }
            batch_vec.push((down, up, first, bn));
        }
        at += batches * 32;
        let mut cluster_ends = Vec::with_capacity(clusters);
        for k in 0..clusters {
            let o = at + k * 20;
            let end_tri = u32::from_le_bytes(body[o + 16..o + 20].try_into().unwrap()) as usize;
            cluster_ends.push(end_tri);
        }
        at += clusters * 20 + stride * extra_v;
        let mut indices = Vec::with_capacity(lod_i);
        let mut rest = body[at..].iter();
        let mut last = 0u32;
        for _ in 0..lod_i {
            let (mut z, mut shift) = (0u32, 0);
            loop {
                let b = *rest.next().unwrap();
                z |= u32::from(b & 127) << shift;
                if b < 128 {
                    break;
                }
                shift += 7;
            }
            last = last.wrapping_add((z >> 1) ^ (z & 1).wrapping_neg());
            indices.push(last);
        }
        assert!(rest.next().is_none());

        let mut u16_cluster_indices = 0usize;
        let mut prev_end = 0usize;
        for &end_tri in &cluster_ends {
            let slice = &indices[prev_end * 3..end_tri * 3];
            if !slice.is_empty() {
                let lo = *slice.iter().min().unwrap();
                let hi = *slice.iter().max().unwrap();
                if hi - lo < 65536 {
                    u16_cluster_indices += slice.len();
                }
            }
            prev_end = end_tri;
        }

        let mut level0_tris = 0usize;
        let mut u16_batch_indices = 0usize;
        for &(down, _up, first, bn) in &batch_vec {
            if bn == 0 {
                continue;
            }
            let start_tri = if first == 0 { 0 } else { cluster_ends[first as usize - 1] };
            let end_tri = cluster_ends[(first + bn - 1) as usize];
            if down == u32::MAX {
                level0_tris += end_tri - start_tri;
            }
            let slice = &indices[start_tri * 3..end_tri * 3];
            if !slice.is_empty() {
                let lo = *slice.iter().min().unwrap();
                let hi = *slice.iter().max().unwrap();
                if hi - lo < 65536 {
                    u16_batch_indices += slice.len();
                }
            }
        }

        let ship_i_bytes = ship_i * if ship_v <= 65536 { 2 } else { 4 };
        let extra_bytes = stride * extra_v;
        let index_bytes = lod_i * 4;
        let cpu_meta_bytes = groups * 20 + batches * 32 + clusters * 20;

        stats.push(FarStat {
            page,
            file_bytes: bytes.len(),
            ship_v,
            ship_i,
            ship_i_bytes,
            samples,
            groups,
            batches,
            dry,
            clusters,
            stride,
            extra_v,
            extra_bytes,
            lod_i,
            index_bytes,
            cpu_meta_bytes,
            body_len,
            body_cap,
            prev_cap_plus_cap,
            level0_tris,
            u16_cluster_indices,
            u16_batch_indices,
            zero_n_batches,
        });
    }

    println!("pg | file_MB | shipV_MB | shipI_MB | extra_MB | lodI_MB | meta_MB | body_len_MB | body_cap_MB | realloc_MB | lv0_share");
    for s in &stats {
        let ship_v_bytes = s.ship_v * s.stride;
        println!(
            "{:02} | {:7.2} | {:8.2} | {:8.2} | {:8.2} | {:7.2} | {:7.2} | {:11.2} | {:11.2} | {:10.2} | {:6.1}%",
            s.page,
            s.file_bytes as f64 / 1e6,
            ship_v_bytes as f64 / 1e6,
            s.ship_i_bytes as f64 / 1e6,
            s.extra_bytes as f64 / 1e6,
            s.index_bytes as f64 / 1e6,
            s.cpu_meta_bytes as f64 / 1e6,
            s.body_len as f64 / 1e6,
            s.body_cap as f64 / 1e6,
            s.prev_cap_plus_cap as f64 / 1e6,
            100.0 * (s.level0_tris * 3) as f64 / s.lod_i.max(1) as f64
        );
    }

    let sum = |f: fn(&FarStat) -> usize| stats.iter().map(f).sum::<usize>();
    let total_file = sum(|s| s.file_bytes);
    let total_ship_v = sum(|s| s.ship_v * s.stride);
    let total_ship_i = sum(|s| s.ship_i_bytes);
    let total_extra = sum(|s| s.extra_bytes);
    let total_index = sum(|s| s.index_bytes);
    let total_index_16k = sum(|s| round_page16k(s.index_bytes));
    let total_meta = sum(|s| s.cpu_meta_bytes);
    let total_lod_i = sum(|s| s.lod_i);
    let total_lv0_i = sum(|s| s.level0_tris * 3);
    let total_u16_cl = sum(|s| s.u16_cluster_indices);
    let total_u16_ba = sum(|s| s.u16_batch_indices);
    let total_zero_n = sum(|s| s.zero_n_batches);
    let total_groups = sum(|s| s.groups);
    let total_batches = sum(|s| s.batches);
    let total_clusters = sum(|s| s.clusters);

    let resident_delta = total_extra + total_index_16k + total_meta;
    println!("\n--- TOTALS (1 MB = 1e6 B / 1 MiB = 1048576 B) ---");
    println!("Total compressed .far (held in Vec<Job> before pop): {:.2} MB ({:.2} MiB)", total_file as f64 / 1e6, total_file as f64 / 1048576.0);
    println!("Shipping city vertices: {:.2} MB ({:.2} MiB), Shipping city indices (kept for toggle!): {:.2} MB ({:.2} MiB)",
        total_ship_v as f64 / 1e6, total_ship_v as f64 / 1048576.0, total_ship_i as f64 / 1e6, total_ship_i as f64 / 1048576.0);
    println!("Permanent extra vertices (in Geometry.v tail): {:.2} MB ({:.2} MiB)", total_extra as f64 / 1e6, total_extra as f64 / 1048576.0);
    println!("Permanent LOD indices (Page.index Metal shared): {:.2} MB ({:.2} MiB) [16KB-aligned: {:.2} MB]",
        total_index as f64 / 1e6, total_index as f64 / 1048576.0, total_index_16k as f64 / 1e6);
    println!("Permanent CPU metadata (groups={} batches={} clusters={}): {:.2} MB ({:.2} MiB)",
        total_groups, total_batches, total_clusters, total_meta as f64 / 1e6, total_meta as f64 / 1048576.0);
    println!("TOTAL PERMANENT RESIDENT DELTA: {:.2} MB ({:.2} MiB)", resident_delta as f64 / 1e6, resident_delta as f64 / 1048576.0);
    println!("Zero-cluster batches (b.n == 0): {}", total_zero_n);
    println!("Animated fountain/water triangles in raw city (part==3.5, k==51|52): {}", animated_51_52_tris);
    println!("Level-0 indices duplicated inside Page.index: {:.2} MB ({:.1}% of Page.index)",
        (total_lv0_i * 4) as f64 / 1e6, 100.0 * total_lv0_i as f64 / total_lod_i as f64);
    println!("16-bit index eligible (span < 65536): by cluster {:.1}%, by batch {:.1}%",
        100.0 * total_u16_cl as f64 / total_lod_i as f64, 100.0 * total_u16_ba as f64 / total_lod_i as f64);

    // Per-page transient peak while inside Sealed::unpack (above its final resident footprint):
    // While unpacking page p:
    // - Its `extra` is ALREADY allocated inside Geometry.v during Scene::build.
    // - Its `index` Metal buffer is allocated at top of unpack().
    // - Its `g`, `b`, `c` (`cpu_meta_bytes`) are allocated while `body` is STILL alive!
    // - Transient excess of page p while at peak inside unpack():
    //   * `file_bytes` (still in `j.file.bytes` until `j` drops after `unpack` returns)
    //   * `body_cap` (or `prev_cap_plus_cap` during last Vec realloc)
    //   * `known` (`samples * 12`) + `floats(groups)` temp (`groups * 20`, simultaneous with `g` during collect, or `known` simultaneous with `g+b+c`)
    // Let's simulate the exact 4-thread LIFO schedule!
    // Order pushed in Scene::build: pages 1, 2, ..., 22, 0.
    // Vec::pop() pops in order: 0, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1!
    let mut pop_order = vec![0usize];
    for p in (1..=22).rev() {
        pop_order.push(p);
    }
    // Simulate continuous time assuming each thread processes decompressed bytes at unit speed (work = body_len).
    #[derive(Clone)]
    struct Worker {
        job: Option<(usize, f64, f64)>, // (page, start_t, end_t)
    }
    let mut workers = vec![Worker { job: None }; 4];
    let mut queue_idx = 0usize;
    let mut t = 0.0f64;
    let mut finished: Vec<usize> = Vec::new();
    let mut max_total_above_b231_no_realloc = 0usize;
    let mut max_total_above_b231_with_realloc = 0usize;
    let mut max_snap = String::new();

    // Also evaluate at every start/midpoint/end event
    loop {
        for w in &mut workers {
            if w.job.is_none() && queue_idx < pop_order.len() {
                let pg = pop_order[queue_idx];
                queue_idx += 1;
                let dur = stats[pg].body_len.max(1) as f64;
                w.job = Some((pg, t, t + dur));
            }
        }
        if workers.iter().all(|w| w.job.is_none()) {
            break;
        }
        // Snapshot memory right before the earliest worker finishes (all active workers have allocated index + body + meta, and queued jobs still hold file_bytes!)
        let next_t = workers
            .iter()
            .filter_map(|w| w.job.map(|j| j.2))
            .fold(f64::INFINITY, f64::min);

        // Memory above b231 at t = next_t - eps:
        // 1. All 23 pages already have `total_extra` allocated in Geometry.v!
        // 2. Queued (not yet popped) jobs still hold `file_bytes`.
        // 3. Finished pages hold `index_16k + cpu_meta_bytes` (their `file_bytes` and `body` were dropped!).
        // 4. Currently active 4 worker pages hold: `file_bytes + index_16k + cpu_meta_bytes + body_cap + samples*12 + groups*20`!
        let queued_file: usize = pop_order[queue_idx..].iter().map(|&p| stats[p].file_bytes).sum();
        let finished_mem: usize = finished
            .iter()
            .map(|&p| round_page16k(stats[p].index_bytes) + stats[p].cpu_meta_bytes)
            .sum();
        let mut active_no_realloc = 0usize;
        let mut max_single_realloc_bump = 0usize;
        let mut active_names = Vec::new();
        for w in &workers {
            if let Some((p, _, _)) = w.job {
                let s = &stats[p];
                let base = s.file_bytes
                    + round_page16k(s.index_bytes)
                    + s.cpu_meta_bytes
                    + s.body_cap
                    + s.samples * 12
                    + s.groups * 20;
                active_no_realloc += base;
                // Even if only ONE thread hits Vec doubling realloc at that instant:
                max_single_realloc_bump = max_single_realloc_bump.max(s.body_cap / 2);
                active_names.push(format!("p{:02}(cap={:.1}M)", p, s.body_cap as f64 / 1e6));
            }
        }
        let total_no_realloc = total_extra + queued_file + finished_mem + active_no_realloc;
        let total_one_realloc = total_no_realloc + max_single_realloc_bump;
        if total_no_realloc > max_total_above_b231_no_realloc {
            max_total_above_b231_no_realloc = total_no_realloc;
            max_snap = format!(
                "active={:?} queued={} finished={} | extra={:.1}M queued_far={:.1}M finished_idx_meta={:.1}M active_all={:.1}M (+1 realloc={:.1}M)",
                active_names,
                pop_order.len() - queue_idx,
                finished.len(),
                total_extra as f64 / 1e6,
                queued_file as f64 / 1e6,
                finished_mem as f64 / 1e6,
                active_no_realloc as f64 / 1e6,
                max_single_realloc_bump as f64 / 1e6
            );
        }
        max_total_above_b231_with_realloc = max_total_above_b231_with_realloc.max(total_one_realloc);

        t = next_t;
        for w in &mut workers {
            if let Some((p, _, end_t)) = w.job {
                if (end_t - t).abs() < 1e-6 {
                    finished.push(p);
                    w.job = None;
                }
            }
        }
    }

    // Also compute worst-case 4 threads finishing LAST (i.e. 19 pages already finished resident, and the 4 heaviest body_cap pages unpacking simultaneously!)
    let mut by_transient: Vec<usize> = (0..23).collect();
    by_transient.sort_by_key(|&p| std::cmp::Reverse(stats[p].body_cap + stats[p].file_bytes));
    let top4 = &by_transient[..4];
    let worst4_transient_over_resident: usize = top4
        .iter()
        .map(|&p| stats[p].file_bytes + stats[p].body_cap + stats[p].samples * 12 + stats[p].groups * 20)
        .sum();
    let worst4_above_b231 = resident_delta + worst4_transient_over_resident;

    println!("\n--- 4-THREAD PEAK MEMORY SIMULATION ---");
    println!("Simulated LIFO pop peak above b231 (no realloc overlap): {:.2} MB ({:.2} MiB) [+{:.2} MB above b232 steady-state]",
        max_total_above_b231_no_realloc as f64 / 1e6,
        max_total_above_b231_no_realloc as f64 / 1048576.0,
        (max_total_above_b231_no_realloc - resident_delta) as f64 / 1e6);
    println!("Simulated LIFO pop peak above b231 (with 1 Vec realloc): {:.2} MB ({:.2} MiB) [+{:.2} MB above b232 steady-state]",
        max_total_above_b231_with_realloc as f64 / 1e6,
        max_total_above_b231_with_realloc as f64 / 1048576.0,
        (max_total_above_b231_with_realloc - resident_delta) as f64 / 1e6);
    println!("Peak snapshot: {}", max_snap);
    println!("Worst-case scheduler ordering (19 pages done + top 4 {:?} concurrent): {:.2} MB ({:.2} MiB) above b231 [+{:.2} MB above b232 steady-state]",
        top4,
        worst4_above_b231 as f64 / 1e6,
        worst4_above_b231 as f64 / 1048576.0,
        worst4_transient_over_resident as f64 / 1e6);
}

#[derive(Clone)]
struct TourRow {
    cond: String,
    frame: u32,
    arm: String,
    tol: f64,
    enc: f64,
    gpu: f64,
    main_tris: f64,
    mirror_tris: f64,
}

fn analyze_tour() {
    println!("\n================ 2. TOUR (runs/tb-a..d) RECOMPUTATION ================");
    let base = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/runs");
    let mut rows = Vec::new();
    for run in ["tb-a", "tb-b", "tb-c", "tb-d"] {
        let s = fs::read_to_string(base.join(run).join("tour.csv")).expect("read tour.csv");
        for (li, line) in s.lines().enumerate() {
            if li == 0 || line.trim().is_empty() {
                continue;
            }
            let c: Vec<&str> = line.trim().split(',').collect();
            rows.push(TourRow {
                cond: c[0].to_string(),
                frame: c[1].parse().unwrap(),
                arm: c[2].to_string(),
                tol: c[3].parse().unwrap(),
                enc: c[4].parse().unwrap(),
                gpu: c[5].parse().unwrap(),
                main_tris: c[6].parse().unwrap(),
                mirror_tris: c[7].parse().unwrap(),
            });
        }
    }
    let mut cond_order = Vec::new();
    let mut by_cond_arm: BTreeMap<(String, String), Vec<TourRow>> = BTreeMap::new();
    for r in rows {
        if !cond_order.contains(&r.cond) {
            cond_order.push(r.cond.clone());
        }
        by_cond_arm.entry((r.cond.clone(), r.arm.clone())).or_default().push(r);
    }

    println!("cond           | arm   |  n  | gpu_mean | gpu_p50 | p95_idx | p95_lin | gpu_p99 | gpu_max | d_mean | d_p50  | slower% | max_slow | enc_mean | mainM_p50 | mainM_p95 | mainM_max | mirM_p50 | tol_min..p50..max");
    for cond in &cond_order {
        let mut today_vec = by_cond_arm.get(&(cond.clone(), "today".into())).unwrap().clone();
        today_vec.sort_by_key(|r| r.frame);
        for arm in ["today", "d0.5", "d1", "dauto"] {
            let Some(v_raw) = by_cond_arm.get(&(cond.clone(), arm.into())) else { continue };
            let mut v = v_raw.clone();
            v.sort_by_key(|r| r.frame);
            assert_eq!(v.len(), today_vec.len());
            for (a, b) in v.iter().zip(&today_vec) {
                assert_eq!(a.frame, b.frame);
            }
            let mut gpu: Vec<f64> = v.iter().map(|r| r.gpu).collect();
            gpu.sort_by(|a, b| a.total_cmp(b));
            let mut diffs: Vec<f64> = v.iter().zip(&today_vec).map(|(a, b)| a.gpu - b.gpu).collect();
            let slower = diffs.iter().filter(|&&d| d > 0.0).count();
            let faster = diffs.iter().filter(|&&d| d < 0.0).count();
            let _ = faster;
            diffs.sort_by(|a, b| a.total_cmp(b));
            let mut main_t: Vec<f64> = v.iter().map(|r| r.main_tris / 1e6).collect();
            main_t.sort_by(|a, b| a.total_cmp(b));
            let mut mir_t: Vec<f64> = v.iter().map(|r| r.mirror_tris / 1e6).collect();
            mir_t.sort_by(|a, b| a.total_cmp(b));
            let mut tols: Vec<f64> = v.iter().map(|r| r.tol).collect();
            tols.sort_by(|a, b| a.total_cmp(b));
            let enc_mean = mean(&v.iter().map(|r| r.enc).collect::<Vec<_>>());

            println!(
                "{:<14} | {:<5} | {:3} | {:8.2} | {:7.2} | {:7.2} | {:7.2} | {:7.2} | {:7.2} | {:+6.2} | {:+6.2} | {:6.1}% | {:+8.2} | {:8.3} | {:9.2} | {:9.2} | {:9.2} | {:8.2} | {:.2}..{:.2}..{:.2}",
                cond,
                arm,
                v.len(),
                mean(&gpu),
                median(&gpu),
                p_idx(&gpu, 0.95),
                p_interp(&gpu, 0.95),
                p_idx(&gpu, 0.99),
                *gpu.last().unwrap(),
                mean(&diffs),
                median(&diffs),
                100.0 * slower as f64 / v.len() as f64,
                *diffs.last().unwrap(),
                enc_mean,
                median(&main_t),
                p_idx(&main_t, 0.95),
                *main_t.last().unwrap(),
                median(&mir_t),
                tols[0],
                median(&tols),
                *tols.last().unwrap(),
            );
        }
        // Check dauto cold start / lag when triangles > 3.0M
        if let Some(v_raw) = by_cond_arm.get(&(cond.clone(), "dauto".into())) {
            let mut v = v_raw.clone();
            v.sort_by_key(|r| r.frame);
            let over_3m = v.iter().filter(|r| r.main_tris > 3.0e6).count();
            let over_3_5m = v.iter().filter(|r| r.main_tris > 3.5e6).count();
            let max_step = v
                .windows(2)
                .map(|w| if w[0].tol > 0.0 { (w[1].tol / w[0].tol - 1.0).abs() } else { 0.0 })
                .fold(0.0f64, f64::max);
            // Note: tour.csv samples every 3rd frame (0, 3, 6...)! Check frame stride:
            let stride = if v.len() > 1 { v[1].frame - v[0].frame } else { 1 };
            println!(
                "   [dauto check {}] frame_stride={} frames_over_3.0M={}/{} ({:.1}%), over_3.5M={}, max_tol_step_per_row={:.3}, frame0_tol={:.2} frame0_tris={:.2}M",
                cond, stride, over_3m, v.len(), 100.0 * over_3m as f64 / v.len() as f64, over_3_5m, max_step, v[0].tol, v[0].main_tris / 1e6
            );
        }
    }
}

fn analyze_t2() {
    println!("\n================ 3. FIXED VIEWS (runs/t2/time.csv & m1/m2/m4) ================");
    for name in ["t2", "t1", "m1", "m2", "m4"] {
        let p = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/runs").join(name).join("time.csv");
        if !p.exists() {
            continue;
        }
        println!("--- {}/time.csv ---", name);
        let s = fs::read_to_string(p).unwrap();
        // index,serial,rays,ray_triangles,arm,rep,encode_ms,select_ms,gpu_ms,main_tris,mirror_tris,main_draws,mirror_draws
        let mut groups: BTreeMap<(u32, String), Vec<(f64, f64, f64, f64, f64, f64, f64)>> = BTreeMap::new();
        let mut serials = Vec::new();
        for (li, line) in s.lines().enumerate() {
            if li == 0 || line.trim().is_empty() {
                continue;
            }
            let c: Vec<&str> = line.trim().split(',').collect();
            let serial: u32 = c[1].parse().unwrap();
            if !serials.contains(&serial) {
                serials.push(serial);
            }
            let arm = c[4].to_string();
            let enc: f64 = c[6].parse().unwrap();
            let sel: f64 = c[7].parse().unwrap();
            let gpu: f64 = c[8].parse().unwrap();
            let mt: f64 = c[9].parse().unwrap();
            let mrt: f64 = c[10].parse().unwrap();
            let md: f64 = c[11].parse().unwrap();
            let mrd: f64 = c[12].parse().unwrap();
            groups.entry((serial, arm)).or_default().push((gpu, enc, sel, mt, mrt, md, mrd));
        }
        for serial in serials {
            let today_gpu = groups.get(&(serial, "today".into())).map(|v| {
                let mut g: Vec<f64> = v.iter().map(|x| x.0).collect();
                g.sort_by(|a, b| a.total_cmp(b));
                (mean(&g), median(&g))
            });
            for ( (ser, arm), v ) in &groups {
                if *ser != serial {
                    continue;
                }
                let mut g: Vec<f64> = v.iter().map(|x| x.0).collect();
                g.sort_by(|a, b| a.total_cmp(b));
                let enc = mean(&v.iter().map(|x| x.1).collect::<Vec<_>>());
                let sel = mean(&v.iter().map(|x| x.2).collect::<Vec<_>>());
                let (d_mean, d_med) = today_gpu.map_or((0.0, 0.0), |(tm, tmed)| (mean(&g) - tm, median(&g) - tmed));
                println!(
                    "serial {:4} | {:<7} | n={:2} | gpu mean {:6.2} med {:6.2} sd {:4.2} [{:5.2}..{:5.2}] | vs today mean {:+6.2} med {:+6.2} | enc {:.3} sel {:.3} | tris {:.2}M+{:.2}M | draws {:.0}+{:.0}",
                    serial, arm, v.len(), mean(&g), median(&g), stddev(&g), g[0], *g.last().unwrap(),
                    d_mean, d_med, enc, sel, v[0].3 / 1e6, v[0].4 / 1e6, v[0].5, v[0].6
                );
            }
        }
    }
}

#[derive(Clone)]
struct SurveyRow {
    cond: String,
    frame: u32,
    arm: String,
    rmse_today: f64,
    rmse: f64,
    bx: u32,
    by: u32,
    block_today: f64,
    block: f64,
    main_tris: f64,
    mirror_tris: f64,
}

fn analyze_q1() {
    println!("\n================ 4. QUALITY SURVEY (runs/q1/survey.csv) ================");
    let s = fs::read_to_string("/Volumes/SkyArcStorage/Diagnostics/LOD/03/runs/q1/survey.csv").unwrap();
    let mut rows = Vec::new();
    let mut conds = Vec::new();
    for (li, line) in s.lines().enumerate() {
        if li == 0 || line.trim().is_empty() {
            continue;
        }
        let c: Vec<&str> = line.trim().split(',').collect();
        let cond = c[0].to_string();
        if !conds.contains(&cond) {
            conds.push(cond.clone());
        }
        rows.push(SurveyRow {
            cond,
            frame: c[1].parse().unwrap(),
            arm: c[2].to_string(),
            rmse_today: c[3].parse().unwrap(),
            rmse: c[4].parse().unwrap(),
            bx: c[5].parse().unwrap(),
            by: c[6].parse().unwrap(),
            block_today: c[7].parse().unwrap(),
            block: c[8].parse().unwrap(),
            main_tris: c[9].parse().unwrap(),
            mirror_tris: c[10].parse().unwrap(),
        });
    }

    let mut by_ca: BTreeMap<(String, String), Vec<SurveyRow>> = BTreeMap::new();
    for r in &rows {
        by_ca.entry((r.cond.clone(), r.arm.clone())).or_default().push(r.clone());
    }

    println!("cond           | arm    | n  | today_rmse | arm_rmse | d_rmse | max_rmse | worse_fr | blk_med_d | blk_max_d | blk_abs_max | mir_M_mean");
    for cond in &conds {
        for arm in ["d0.5", "d0.5x2", "d1", "d1x2"] {
            let Some(v) = by_ca.get(&(cond.clone(), arm.into())) else { continue };
            let tr: Vec<f64> = v.iter().map(|r| r.rmse_today).collect();
            let ar: Vec<f64> = v.iter().map(|r| r.rmse).collect();
            let worse = v.iter().filter(|r| r.rmse > r.rmse_today).count();
            let mut bd: Vec<f64> = v.iter().map(|r| r.block - r.block_today).collect();
            bd.sort_by(|a, b| a.total_cmp(b));
            let blk_max = v.iter().map(|r| r.block).fold(0.0f64, f64::max);
            let mir_mean = mean(&v.iter().map(|r| r.mirror_tris / 1e6).collect::<Vec<_>>());
            println!(
                "{:<14} | {:<6} | {:2} | {:10.3} | {:8.3} | {:+6.3} | {:8.3} | {:2}/{:2}    | {:+9.2} | {:+9.2} | {:11.2} | {:10.2}",
                cond,
                arm,
                v.len(),
                mean(&tr),
                mean(&ar),
                mean(&ar) - mean(&tr),
                ar.iter().copied().fold(0.0f64, f64::max),
                worse,
                v.len(),
                median(&bd),
                *bd.last().unwrap(),
                blk_max,
                mir_mean
            );
        }
    }

    // Compare x2 mirror tolerance directly: d0.5x2 - d0.5 and d1x2 - d1
    println!("\n--- Mirror 2x tolerance impact (d0.5x2 vs d0.5, d1x2 vs d1) ---");
    for (base_arm, x2_arm) in [("d0.5", "d0.5x2"), ("d1", "d1x2")] {
        let mut all_d_rmse = Vec::new();
        let mut all_d_blk = Vec::new();
        let mut worst_case = (0.0f64, String::new());
        let mut worst_blk_case = (0.0f64, String::new());
        let mut zero_mir_diff = 0usize;
        let mut total_pairs = 0usize;
        for cond in &conds {
            let a = by_ca.get(&(cond.clone(), base_arm.into())).unwrap();
            let b = by_ca.get(&(cond.clone(), x2_arm.into())).unwrap();
            for (ra, rb) in a.iter().zip(b.iter()) {
                assert_eq!(ra.frame, rb.frame);
                total_pairs += 1;
                if (ra.mirror_tris - rb.mirror_tris).abs() < 1.0 {
                    zero_mir_diff += 1;
                }
                let dr = rb.rmse - ra.rmse;
                let db = rb.block - ra.block;
                all_d_rmse.push(dr);
                all_d_blk.push(db);
                if dr.abs() > worst_case.0.abs() {
                    worst_case = (dr, format!("{} f{} ({:.4} -> {:.4}, mir {:.2}M -> {:.2}M)", cond, ra.frame, ra.rmse, rb.rmse, ra.mirror_tris/1e6, rb.mirror_tris/1e6));
                }
                if db.abs() > worst_blk_case.0.abs() {
                    worst_blk_case = (db, format!("{} f{} ({:.2} -> {:.2} at {},{} vs {},{})", cond, ra.frame, ra.block, rb.block, ra.bx, ra.by, rb.bx, rb.by));
                }
            }
        }
        all_d_rmse.sort_by(|a, b| a.total_cmp(b));
        all_d_blk.sort_by(|a, b| a.total_cmp(b));
        println!(
            "{} -> {}: pairs={} (no_mirror_change={}) | d_rmse mean {:+.5} med {:+.5} min {:+.5} max {:+.5} | worst rmse: {:+.5} [{}] | worst block diff: {:+.3} [{}]",
            base_arm, x2_arm, total_pairs, zero_mir_diff,
            mean(&all_d_rmse), median(&all_d_rmse), all_d_rmse[0], *all_d_rmse.last().unwrap(),
            worst_case.0, worst_case.1, worst_blk_case.0, worst_blk_case.1
        );
    }

    // Top 10 worst block degradations across all arms
    let mut worst_blocks: Vec<(&SurveyRow, f64)> = rows.iter().map(|r| (r, r.block - r.block_today)).collect();
    worst_blocks.sort_by(|a, b| b.1.total_cmp(&a.1));
    println!("\n--- Top 12 worst 48x48 block degradations (block - block_today) ---");
    for (r, d) in worst_blocks.iter().take(12) {
        println!(
            "{:<14} f{:03} {:<6} | block {:.2} -> {:.2} ({:+.2}) at ({},{}) | frame rmse {:.3} -> {:.3} ({:+.3})",
            r.cond, r.frame, r.arm, r.block_today, r.block, d, r.bx, r.by, r.rmse_today, r.rmse, r.rmse - r.rmse_today
        );
    }
}

fn main() {
    analyze_far();
    analyze_tour();
    analyze_t2();
    analyze_q1();
}
