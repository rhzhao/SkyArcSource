use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File};
use std::io::{BufRead, BufReader, Read, Seek, SeekFrom, Write};
use std::path::Path;

const HEAD: usize = 56;
const MAGIC: &[u8; 8] = b"SKYFAR03";
const NONE: u32 = u32::MAX;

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

fn round_page16k(n: usize) -> usize {
    (n + 16383) & !16383
}

#[derive(Clone, Copy, Debug)]
struct Batch {
    down: u32,
    up: u32,
    first: u32,
    n: u32,
}

fn parse_head(head: &[u8; HEAD], bytes: u64) -> Option<[usize; 12]> {
    if &head[..8] != MAGIC {
        return None;
    }
    let n: [usize; 12] =
        std::array::from_fn(|k| u32::from_le_bytes(head[8 + k * 4..12 + k * 4].try_into().unwrap()) as usize);
    let [_, vertices, _, _, _, groups, batches, dry, clusters, stride, more, indices] = n;
    let body = [(groups, 20), (batches, 32), (clusters, 20), (more, stride), (indices, 1)]
        .iter()
        .try_fold(0usize, |sum, &(n, size)| sum.checked_add(n.checked_mul(size)?))?;
    (vertices > 0
        && body as u64 / 1032 <= bytes
        && matches!(stride, 24 | 28)
        && batches > 0
        && dry <= batches
        && batches <= clusters
        && indices % 3 == 0)
        .then_some(n)
}

fn streaming_unpack(
    n: &[usize; 12],
    packed: impl BufRead,
    extra: &mut [u8],
    index: &mut [u32],
) -> Option<(Vec<[f32; 5]>, Vec<Batch>, Vec<([f32; 4], u32)>)> {
    let [_, vertices, _, _, _, groups, batches, _, clusters, stride, more, indices] = *n;
    assert!(extra.len() == stride * more && index.len() == indices);
    let mut body = BufReader::with_capacity(1 << 16, flate2::bufread::DeflateDecoder::new(packed));

    let mut g = Vec::with_capacity(groups);
    let mut buf20 = [0u8; 20];
    for _ in 0..groups {
        body.read_exact(&mut buf20).ok()?;
        let row: [f32; 5] =
            std::array::from_fn(|k| f32::from_le_bytes(buf20[k * 4..k * 4 + 4].try_into().unwrap()));
        g.push(row);
    }

    let mut b = Vec::with_capacity(batches);
    let mut buf32 = [0u8; 32];
    for _ in 0..batches {
        body.read_exact(&mut buf32).ok()?;
        let down = u32::from_le_bytes(buf32[16..20].try_into().unwrap());
        let up = u32::from_le_bytes(buf32[20..24].try_into().unwrap());
        let first = u32::from_le_bytes(buf32[24..28].try_into().unwrap());
        let bn = u32::from_le_bytes(buf32[28..32].try_into().unwrap());
        b.push(Batch { down, up, first, n: bn });
    }

    let mut c = Vec::with_capacity(clusters);
    for _ in 0..clusters {
        body.read_exact(&mut buf20).ok()?;
        let sph: [f32; 4] =
            std::array::from_fn(|k| f32::from_le_bytes(buf20[k * 4..k * 4 + 4].try_into().unwrap()));
        let end = u32::from_le_bytes(buf20[16..20].try_into().unwrap());
        c.push((sph, end));
    }

    let mut column = vec![0u8; more];
    for k in 0..stride {
        body.read_exact(&mut column).ok()?;
        for (v, &byte) in column.iter().enumerate() {
            extra[v * stride + k] = byte;
        }
    }

    let mut last = 0u32;
    let mut done = 0usize;
    let (mut z, mut shift) = (0u32, 0u32);
    loop {
        let some = body.fill_buf().ok()?;
        if some.is_empty() {
            break;
        }
        let len = some.len();
        for &byte in some {
            z |= u32::from(byte & 127) << shift;
            if byte >= 128 {
                shift += 7;
                if shift > 28 {
                    return None;
                }
                continue;
            }
            last = last.wrapping_add((z >> 1) ^ (z & 1).wrapping_neg());
            *index.get_mut(done)? = last;
            done += 1;
            (z, shift) = (0, 0);
        }
        body.consume(len);
    }

    let mut next = 0usize;
    let good = done == indices
        && shift == 0
        && index.iter().all(|&i| (i as usize) < vertices + more)
        && c[0].1 > 0
        && c.windows(2).all(|w| w[0].1 < w[1].1)
        && c.last().map_or(0, |c| c.1 as usize) * 3 == indices
        && b.iter().all(|batch| {
            let follows = batch.first as usize == next && batch.n > 0;
            next += batch.n as usize;
            follows && [batch.down, batch.up].iter().all(|&gr| gr == NONE || (gr as usize) < groups)
        })
        && next == clusters;
    good.then_some((g, b, c))
}

fn test_streaming_adversarial() {
    println!("================ 0. ADVERSARIAL STREAMING UNPACK & VARINT BOUNDARY TESTS ================");
    // Build a body whose varint stream crosses multiple 64 KiB BufReader boundaries (e.g. 90,000 indices = 30,000 tris)
    // with multi-byte varints right across byte 65536!
    let groups = 1usize;
    let batches = 1usize;
    let clusters = 1usize;
    let stride = 24usize;
    let more = 0usize; // also exercises more == 0!
    let tris = 30_000usize;
    let indices = tris * 3;
    let vertices = 100_000usize;
    let n = [0, vertices, indices, 1, 2, groups, batches, 1, clusters, stride, more, indices];

    let mut raw_body = Vec::new();
    // 1 group (20 B)
    for f in [0f32, 0., 0., 10., 0.5] {
        raw_body.extend_from_slice(&f.to_le_bytes());
    }
    // 1 batch (32 B): sphere(16) + down(NONE) + up(NONE) + first(0) + n(1)
    for f in [0f32, 0., 0., 10.] {
        raw_body.extend_from_slice(&f.to_le_bytes());
    }
    for u in [NONE, NONE, 0u32, 1u32] {
        raw_body.extend_from_slice(&u.to_le_bytes());
    }
    // 1 cluster (20 B): sphere(16) + end(tris as u32)
    for f in [0f32, 0., 0., 10.] {
        raw_body.extend_from_slice(&f.to_le_bytes());
    }
    raw_body.extend_from_slice(&(tris as u32).to_le_bytes());
    // extra: more == 0 -> 0 bytes!
    assert_eq!(raw_body.len(), 72);

    // Generate 90,000 indices bouncing 0 <-> 99,999 so every varint is 3 bytes (~270 KB > 4 x 64 KiB chunks,
    // guaranteeing 3-byte varints straddle 65,536, 131,072, 196,608, 262,144!)
    let mut expected_idx = Vec::with_capacity(indices);
    let mut last = 0u32;
    for k in 0..indices {
        let idx = if k % 2 == 0 { 99_999 - (k as u32 % 5000) } else { k as u32 % 5000 };
        expected_idx.push(idx);
        let d = idx.wrapping_sub(last) as i32;
        last = idx;
        let mut z = ((d << 1) ^ (d >> 31)) as u32;
        while z >= 128 {
            raw_body.push(z as u8 | 128);
            z >>= 7;
        }
        raw_body.push(z as u8);
    }
    assert!(raw_body.len() > 262_144);

    let deflate = |payload: &[u8]| -> Vec<u8> {
        let mut e = flate2::write::DeflateEncoder::new(Vec::new(), flate2::Compression::fast());
        e.write_all(payload).unwrap();
        e.finish().unwrap()
    };

    // 1. Valid multi-64KiB-chunk stream with more == 0
    let packed_ok = deflate(&raw_body);
    let mut extra = vec![];
    let mut out_idx = vec![0u32; indices];
    let res = streaming_unpack(&n, BufReader::with_capacity(1 << 16, &packed_ok[..]), &mut extra, &mut out_idx);
    assert!(res.is_some(), "valid multi-chunk varint unpack failed");
    assert_eq!(out_idx, expected_idx, "multi-chunk varint values mismatch");

    // 2. Valid deflate stream truncated 1 byte early (dangling continuation byte >= 128 at EOF)
    let cut1 = deflate(&raw_body[..raw_body.len() - 1]);
    assert!(raw_body[raw_body.len() - 2] >= 128);
    assert!(
        streaming_unpack(&n, BufReader::new(&cut1[..]), &mut extra, &mut out_idx).is_none(),
        "dangling continuation byte before indices complete must fail"
    );

    // 3. Valid deflate stream with 1 extra trailing continuation byte (0x81) AFTER all `indices` are decoded!
    let mut trailing_cont = raw_body.clone();
    trailing_cont.push(0x81);
    let p_cont = deflate(&trailing_cont);
    assert!(
        streaming_unpack(&n, BufReader::new(&p_cont[..]), &mut extra, &mut out_idx).is_none(),
        "trailing continuation byte after done==indices must fail via shift != 0"
    );

    // 4. Valid deflate stream with 1 extra trailing terminator byte (0x00) AFTER all `indices` are decoded!
    let mut trailing_term = raw_body.clone();
    trailing_term.push(0x00);
    let p_term = deflate(&trailing_term);
    assert!(
        streaming_unpack(&n, BufReader::new(&p_term[..]), &mut extra, &mut out_idx).is_none(),
        "trailing terminator byte after done==indices must fail via index.get_mut(done)?"
    );

    // 5. Overlong 6-byte varint (5 continuation bytes >= 128 -> shift > 28)
    let mut overlong = raw_body.clone();
    let trim_to = raw_body.len() - 3; // replace last 3-byte varint with 6-byte overlong varint
    overlong.truncate(trim_to);
    overlong.extend_from_slice(&[0x80, 0x80, 0x80, 0x80, 0x80, 0x00]);
    let p_over = deflate(&overlong);
    assert!(
        streaming_unpack(&n, BufReader::new(&p_over[..]), &mut extra, &mut out_idx).is_none(),
        "6-byte varint (shift > 28) must fail"
    );

    println!("PASS: All 5 adversarial streaming / 64KiB-boundary / varint-tail / more==0 tests passed.");
}

fn analyze_far4() {
    println!("\n================ 1. FAR4 (SKYFAR03) vs FAR3 & FOUNTAIN & MEMORY AUDIT ================");
    let far4_dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/data/far4");
    let far3_dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/data/far3");
    let app_far_dir =
        Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/packages/b232/iPhoneOS/SkyArc Apple.app/far");
    let pages_dir = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/data/pages");

    let mut changed_pages = Vec::new();
    let mut total_file = 0usize;
    let mut total_extra = 0usize;
    let mut total_index = 0usize;
    let mut total_index_16k = 0usize;
    let mut total_meta = 0usize;
    let mut total_lv0_tris = 0usize;
    let mut total_lod_i = 0usize;
    let mut total_batches = 0usize;
    let mut total_groups = 0usize;
    let mut total_clusters = 0usize;
    let mut more_sizes: Vec<(usize, usize)> = Vec::new();

    for page in 0..23usize {
        let p4 = far4_dir.join(format!("page{page:02}.far"));
        let p3 = far3_dir.join(format!("page{page:02}.far"));
        let p_app = app_far_dir.join(format!("page{page:02}.far"));
        let b4 = fs::read(&p4).expect("read far4");
        let b3 = fs::read(&p3).expect("read far3");
        let b_app = fs::read(&p_app).expect("read app far");
        assert_eq!(b4, b_app, "app bundle page{page:02}.far differs from data/far4!");
        assert_eq!(&b4[..8], b"SKYFAR03");
        assert_eq!(&b3[..8], b"SKYFAR02");
        if b4[8..] != b3[8..] {
            changed_pages.push((page, b3.len(), b4.len()));
        }

        // Open and stream-unpack from file exactly as Sealed::open + Sealed::unpack do
        let mut f = File::open(&p4).unwrap();
        let mut head = [0u8; HEAD];
        f.read_exact(&mut head).unwrap();
        let n = parse_head(&head, f.metadata().unwrap().len()).expect("parse_head failed");
        let [pg, ship_v, ship_i, crc_v, crc_i, groups, batches, _dry, clusters, stride, more, indices] = n;
        assert_eq!(pg, page);

        // Verify raw page CRC and check fountain triangles (part == 3.5, k == 51 | 52)
        let raw = fs::read(pages_dir.join(format!("page{page:02}.bin"))).expect("read raw page");
        assert_eq!(&raw[..8], b"SKYPAGE1");
        let nv = u32::from_le_bytes(raw[8..12].try_into().unwrap()) as usize;
        let ni = u32::from_le_bytes(raw[12..16].try_into().unwrap()) as usize;
        assert_eq!((nv, ni), (ship_v, ship_i));
        let v_bytes = &raw[20..20 + nv * 44];
        let i_bytes = &raw[20 + nv * 44..20 + nv * 44 + ni * 4];
        let mut cv = flate2::Crc::new();
        cv.update(v_bytes);
        let mut ci = flate2::Crc::new();
        ci.update(i_bytes);
        assert_eq!((cv.sum() as usize, ci.sum() as usize), (crc_v, crc_i), "CRC mismatch on page {page}");

        let mut fountain_tris: BTreeSet<[u32; 3]> = BTreeSet::new();
        for t in 0..ni / 3 {
            let tri: [u32; 3] = std::array::from_fn(|c| {
                u32::from_le_bytes(i_bytes[t * 12 + c * 4..t * 12 + c * 4 + 4].try_into().unwrap())
            });
            let vo = tri[0] as usize * 44;
            let k = f32::from_le_bytes(v_bytes[vo + 36..vo + 40].try_into().unwrap());
            let part = f32::from_le_bytes(v_bytes[vo + 40..vo + 44].try_into().unwrap());
            if (part - 3.5).abs() < 1e-4 && ((k - 51.0).abs() < 1e-4 || (k - 52.0).abs() < 1e-4) {
                fountain_tris.insert(tri);
            }
        }

        f.seek(SeekFrom::Start(HEAD as u64)).unwrap();
        let mut extra = vec![0u8; stride * more];
        let mut index = vec![0u32; indices];
        let (_g, b, c) =
            streaming_unpack(&n, BufReader::with_capacity(1 << 16, f), &mut extra, &mut index)
                .unwrap_or_else(|| panic!("streaming_unpack failed on page {page}"));

        if !fountain_tris.is_empty() {
            // Check both finest cut (down == NONE) and coarsest cut (up == NONE)!
            let collect_cut = |coarsest: bool| -> BTreeSet<[u32; 3]> {
                let mut set = BTreeSet::new();
                for batch in &b {
                    let take = if coarsest { batch.up == NONE } else { batch.down == NONE };
                    if !take {
                        continue;
                    }
                    let start_tri = if batch.first == 0 { 0 } else { c[batch.first as usize - 1].1 as usize };
                    let end_tri = c[(batch.first + batch.n - 1) as usize].1 as usize;
                    for t in start_tri..end_tri {
                        set.insert([index[t * 3], index[t * 3 + 1], index[t * 3 + 2]]);
                    }
                }
                set
            };
            let fine_set = collect_cut(false);
            let coarse_set = collect_cut(true);
            let kept_fine = fountain_tris.iter().filter(|t| fine_set.contains(*t)).count();
            let kept_coarse = fountain_tris.iter().filter(|t| coarse_set.contains(*t)).count();
            println!(
                "Page {:02} fountain triangles (part==3.5, k==51|52): raw_unique={}, kept_at_finest={}/{}, kept_at_coarsest(tol=inf)={}/{}",
                page,
                fountain_tris.len(),
                kept_fine,
                fountain_tris.len(),
                kept_coarse,
                fountain_tris.len()
            );
            assert_eq!(kept_fine, fountain_tris.len());
            assert_eq!(kept_coarse, fountain_tris.len(), "Fountain triangles were simplified!");
        }

        let mut lv0_tris = 0usize;
        for batch in &b {
            if batch.down == NONE {
                let s = if batch.first == 0 { 0 } else { c[batch.first as usize - 1].1 as usize };
                let e = c[(batch.first + batch.n - 1) as usize].1 as usize;
                lv0_tris += e - s;
            }
        }

        total_file += b4.len();
        total_extra += stride * more;
        total_index += indices * 4;
        total_index_16k += round_page16k(indices * 4);
        total_meta += groups * 20 + batches * 32 + clusters * 20;
        total_lv0_tris += lv0_tris;
        total_lod_i += indices;
        total_groups += groups;
        total_batches += batches;
        total_clusters += clusters;
        more_sizes.push((more, page));
    }

    more_sizes.sort_by_key(|x| std::cmp::Reverse(x.0));
    let two_thread_buf_overhead =
        2 * ((1 << 16) + (1 << 16) + 40_960) + more_sizes[0].0 + more_sizes[1].0;
    let resident_auto = total_extra + total_index_16k + total_meta;

    println!("Pages changed between far3 and far4 (excluding 8B magic): {:?}", changed_pages);
    println!(
        "Disk size of far4 (never preloaded into heap now!): {:.2} MB ({:.2} MiB)",
        total_file as f64 / 1e6,
        total_file as f64 / 1048576.0
    );
    println!(
        "Extra vertices tail in Geometry.v (spare): {:.2} MB ({:.2} MiB)",
        total_extra as f64 / 1e6,
        total_extra as f64 / 1048576.0
    );
    println!(
        "Page.index Metal shared (16KB-aligned): {:.2} MB ({:.2} MiB) [raw: {:.2} MB; duplicated lv0: {:.2} MB ({:.1}%)]",
        total_index_16k as f64 / 1e6,
        total_index_16k as f64 / 1048576.0,
        total_index as f64 / 1e6,
        (total_lv0_tris * 12) as f64 / 1e6,
        100.0 * (total_lv0_tris * 3) as f64 / total_lod_i as f64
    );
    println!(
        "CPU metadata (groups={} batches={} clusters={}): {:.2} MB ({:.2} MiB)",
        total_groups,
        total_batches,
        total_clusters,
        total_meta as f64 / 1e6,
        total_meta as f64 / 1048576.0
    );
    println!(
        "Auto/Fixed steady-state resident delta over b231: {:.2} MB ({:.2} MiB)",
        resident_auto as f64 / 1e6,
        resident_auto as f64 / 1048576.0
    );
    println!(
        "2-thread iOS streaming transient overhead above steady-state (2x128KiB BufReaders + 2xInflate + top2 column vecs p{:02}={}B + p{:02}={}B): {:.2} MB ({:.2} MiB)",
        more_sizes[0].1,
        more_sizes[0].0,
        more_sizes[1].1,
        more_sizes[1].0,
        two_thread_buf_overhead as f64 / 1e6,
        two_thread_buf_overhead as f64 / 1048576.0
    );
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

fn analyze_tour_set(label: &str, runs: &[&str]) {
    println!("\n================ 2. TOUR {} ({:?}) ================", label, runs);
    let base = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/runs");
    let mut rows = Vec::new();
    for run in runs {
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

    println!("cond           | arm   |  n  | gpu_mean | gpu_p50 | p95_idx | d_mean | slower% | max_slow | enc_mean | mainM_p50 | mainM_p95 | mainM_max | mirM_p50 | tol_min..p50..max | >3.0M%");
    for cond in &cond_order {
        let mut today_vec = by_cond_arm.get(&(cond.clone(), "today".into())).unwrap().clone();
        today_vec.sort_by_key(|r| r.frame);
        for arm in ["today", "d0.5", "d1", "dauto"] {
            let Some(v_raw) = by_cond_arm.get(&(cond.clone(), arm.into())) else { continue };
            let mut v = v_raw.clone();
            v.sort_by_key(|r| r.frame);
            assert_eq!(v.len(), today_vec.len());
            let mut gpu: Vec<f64> = v.iter().map(|r| r.gpu).collect();
            gpu.sort_by(|a, b| a.total_cmp(b));
            let mut diffs: Vec<f64> = v.iter().zip(&today_vec).map(|(a, b)| a.gpu - b.gpu).collect();
            let slower = diffs.iter().filter(|&&d| d > 0.0).count();
            diffs.sort_by(|a, b| a.total_cmp(b));
            let mut main_t: Vec<f64> = v.iter().map(|r| r.main_tris / 1e6).collect();
            main_t.sort_by(|a, b| a.total_cmp(b));
            let mut mir_t: Vec<f64> = v.iter().map(|r| r.mirror_tris / 1e6).collect();
            mir_t.sort_by(|a, b| a.total_cmp(b));
            let mut tols: Vec<f64> = v.iter().map(|r| r.tol).collect();
            tols.sort_by(|a, b| a.total_cmp(b));
            let enc_mean = mean(&v.iter().map(|r| r.enc).collect::<Vec<_>>());
            let over_3m = v.iter().filter(|r| r.main_tris > 3.0e6).count();

            println!(
                "{:<14} | {:<5} | {:3} | {:8.2} | {:7.2} | {:7.2} | {:+6.2} | {:6.1}% | {:+8.2} | {:8.3} | {:9.2} | {:9.2} | {:9.2} | {:8.2} | {:.2}..{:.2}..{:.2} | {:5.1}% (f0_tol={:.2})",
                cond,
                arm,
                v.len(),
                mean(&gpu),
                median(&gpu),
                p_idx(&gpu, 0.95),
                mean(&diffs),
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
                100.0 * over_3m as f64 / v.len() as f64,
                v[0].tol,
            );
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

fn analyze_survey_set(label: &str, runs: &[&str]) {
    println!("\n================ 3. QUALITY SURVEY {} ({:?}) ================", label, runs);
    let base = Path::new("/Volumes/SkyArcStorage/Diagnostics/LOD/03/runs");
    let mut rows = Vec::new();
    let mut conds = Vec::new();
    let mut arms = Vec::new();
    for run in runs {
        let s = fs::read_to_string(base.join(run).join("survey.csv")).unwrap();
        for (li, line) in s.lines().enumerate() {
            if li == 0 || line.trim().is_empty() {
                continue;
            }
            let c: Vec<&str> = line.trim().split(',').collect();
            let cond = c[0].to_string();
            let arm = c[2].to_string();
            if !conds.contains(&cond) {
                conds.push(cond.clone());
            }
            if !arms.contains(&arm) {
                arms.push(arm.clone());
            }
            rows.push(SurveyRow {
                cond,
                frame: c[1].parse().unwrap(),
                arm,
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
    }
    let mut by_ca: BTreeMap<(String, String), Vec<SurveyRow>> = BTreeMap::new();
    for r in &rows {
        by_ca.entry((r.cond.clone(), r.arm.clone())).or_default().push(r.clone());
    }
    println!("cond           | arm    | n  | today_rmse | arm_rmse | d_rmse | max_rmse | worse_fr | blk_med_d | blk_max_d | mir_M_mean");
    for cond in &conds {
        for arm in &arms {
            let Some(v) = by_ca.get(&(cond.clone(), arm.clone())) else { continue };
            let tr: Vec<f64> = v.iter().map(|r| r.rmse_today).collect();
            let ar: Vec<f64> = v.iter().map(|r| r.rmse).collect();
            let worse = v.iter().filter(|r| r.rmse > r.rmse_today).count();
            let mut bd: Vec<f64> = v.iter().map(|r| r.block - r.block_today).collect();
            bd.sort_by(|a, b| a.total_cmp(b));
            let mir_mean = mean(&v.iter().map(|r| r.mirror_tris / 1e6).collect::<Vec<_>>());
            println!(
                "{:<14} | {:<6} | {:2} | {:10.3} | {:8.3} | {:+6.3} | {:8.3} | {:2}/{:2}    | {:+9.2} | {:+9.2} | {:10.2}",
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
                mir_mean
            );
        }
    }

    // If x1 and x2 pairs exist (q2n), compute exact 2x mirror degradation without RT!
    if arms.contains(&"d0.5x1".to_string()) && arms.contains(&"d0.5".to_string()) {
        println!("\n--- RT OFF 2x Mirror Tolerance Impact (d0.5 vs d0.5x1, d1 vs d1x1) ---");
        for (x1_arm, x2_arm) in [("d0.5x1", "d0.5"), ("d1x1", "d1")] {
            let mut all_dr = Vec::new();
            let mut all_db = Vec::new();
            let mut worst_r = (0.0f64, String::new());
            let mut worst_b = (0.0f64, String::new());
            for cond in &conds {
                let a = by_ca.get(&(cond.clone(), x1_arm.into())).unwrap();
                let b = by_ca.get(&(cond.clone(), x2_arm.into())).unwrap();
                for (ra, rb) in a.iter().zip(b.iter()) {
                    assert_eq!(ra.frame, rb.frame);
                    let dr = rb.rmse - ra.rmse;
                    let db = rb.block - ra.block;
                    all_dr.push(dr);
                    all_db.push(db);
                    if dr.abs() > worst_r.0.abs() {
                        worst_r = (dr, format!("{} f{} ({:.4}->{:.4})", cond, ra.frame, ra.rmse, rb.rmse));
                    }
                    if db.abs() > worst_b.0.abs() {
                        worst_b = (
                            db,
                            format!(
                                "{} f{} ({:.2}->{:.2} at {},{}->{},{})",
                                cond, ra.frame, ra.block, rb.block, ra.bx, ra.by, rb.bx, rb.by
                            ),
                        );
                    }
                }
            }
            all_dr.sort_by(|a, b| a.total_cmp(b));
            all_db.sort_by(|a, b| a.total_cmp(b));
            println!(
                "{} -> {}: n={} | d_rmse mean {:+.5} med {:+.5} max {:+.5} [{}] | d_block max {:+.3} [{}]",
                x1_arm,
                x2_arm,
                all_dr.len(),
                mean(&all_dr),
                median(&all_dr),
                *all_dr.last().unwrap(),
                worst_r.1,
                *all_db.last().unwrap(),
                worst_b.1
            );
        }
    }
}

fn main() {
    test_streaming_adversarial();
    analyze_far4();
    analyze_tour_set("FINAL AUTO (te-a, te-b)", &["te-a", "te-b"]);
    analyze_tour_set("FIXED ARMS (tc-a..d)", &["tc-a", "tc-b", "tc-c", "tc-d"]);
    analyze_survey_set("7 CONDITIONS RT ON (q2a, q2b)", &["q2a", "q2b"]);
    analyze_survey_set("RT OFF 2X MIRROR (q2n)", &["q2n"]);
}
