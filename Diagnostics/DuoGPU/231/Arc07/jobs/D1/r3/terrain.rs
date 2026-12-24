// Supplementary CPU position-only registration. No shading. Water is modeled separately.
// 'base' includes every visible fallback tile, even if supplanted by detail.
// 'fine' includes every eligible detail tile, even if not resident.
// 'far' includes only out-of-detail visible base tiles. Both choices are retained in the evidence.
fn sees(f: &Frame, t: &Tile) -> bool {
    let c = t.center - f.v.p;
    f.v.clip
        .iter()
        .all(|side| side.dot(c.extend(1.)) >= -t.radius)
}
fn eligible(f: &Frame, t: &Tile) -> bool {
    t.center.distance_squared(f.v.p) < 6400f32.powi(2)
}
fn walk(
    m: &Mesh,
    range: Range<u32>,
    f: &mut Frame,
    out: &mut Stream,
    kind: &str,
    id: usize,
    stage: usize,
) {
    for i in (range.start as usize..range.end as usize).step_by(3) {
        let idx = [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
        let xyz = idx.map(|z| Vec3::from(m.vertices[z as usize].p));
        f.tri(out, kind, id, stage, i, -1, idx, xyz, false);
    }
}
pub fn run() {
    let mut ff = frames();
    let mut out = Stream::new("terrain");
    let mut log = csv_file(
        "land_count.csv",
        "serial,base_tiles,eligible_tiles,coarse_triangles,fine_triangles,registered_events",
    );
    let mut heights = csv_file("height_crc.csv", "nodes,crc32,tiles");
    let co = coarse();
    let mut c = flate2::Crc::new();
    for row in crate::relief::grid().chunks_exact(NODES) {
        let bytes: Vec<u8> = row.iter().flat_map(|v| v.to_le_bytes()).collect();
        c.update(&bytes);
    }
    writeln!(heights, "{NODES},{},{}", c.sum(), co.tiles.len()).unwrap();
    let mut stats = vec![[0u64; 4]; ff.len()];
    for t in &co.tiles {
        let mut near = vec![];
        for (n, f) in ff.iter_mut().enumerate() {
            if !sees(f, t) {
                continue;
            }
            let use_fine = eligible(f, t);
            if use_fine {
                near.push(n)
            }
            stats[n][0] += 1;
            stats[n][1] += u64::from(use_fine);
            stats[n][2] += t.far.len() as u64 / 3;
            walk(
                &co,
                t.far.clone(),
                f,
                &mut out,
                if use_fine { "base" } else { "far" },
                t.id,
                0,
            );
        }
        if !near.is_empty() {
            let hi = detailed(t.id);
            for n in near {
                stats[n][3] += hi.indices.len() as u64 / 3;
                walk(
                    &hi,
                    0..hi.indices.len() as u32,
                    &mut ff[n],
                    &mut out,
                    "fine",
                    t.id,
                    1,
                );
            }
        }
    }
    for (f, [a, b, c, d]) in ff.iter().zip(stats) {
        writeln!(log, "{},{a},{b},{c},{d},{}", f.s, f.covered).unwrap()
    }
    drop(co);
    let mut water_count = csv_file(
        "water_count.csv",
        "serial,kind,triangles,registered_centers",
    );
    for (kind, make) in [
        ("Kovik", kovik_water as fn(&mut Mesh)),
        ("eastern", eastern_water),
        ("backdrop", backdrop),
        ("lake", lake),
    ] {
        let mut m = Mesh::default();
        make(&mut m);
        for f in &mut ff {
            let start = f.covered;
            walk(&m, 0..m.indices.len() as u32, f, &mut out, kind, 0, 2);
            writeln!(
                water_count,
                "{},{kind},{},{}",
                f.s,
                m.indices.len() / 3,
                f.covered - start
            )
            .unwrap();
        }
    }
    out.finish()
}
