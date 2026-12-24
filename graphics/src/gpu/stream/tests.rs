//! Unit tests for stream6 (drop unreferenced ground vertices only, never merge,
//! unified `Geometry::small_indices` predicate across charging and upload).
//! CPU only, except the ignored tests that say they need a device.
use super::*;
use crate::period::TimeOfDay;

struct Survey {
    vertices: Vec<world::Vertex>,
    indices: Vec<u32>,
    ground: usize,
    cut: u32,
    casters: std::ops::Range<u32>,
    stems: Vec<[f32; 4]>,
    small: bool,
}

fn copy(m: &Mesh) -> Survey {
    Survey {
        vertices: m.vertices.clone(),
        indices: m.indices.clone(),
        ground: m.glass_start as usize,
        cut: m.cut,
        casters: m.casters.clone(),
        stems: super::super::crowns::stems(m).to_vec(),
        small: Geometry::small_indices(m),
    }
}

/// Dev235 baseline budget formula (`<= 65536` for 16-bit indices) for parity checks.
fn legacy_charge(m: &Mesh) -> u64 {
    if m.indices.is_empty() {
        return 0;
    }
    let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
    (m.vertices.len().saturating_sub(m.glass_start as usize) * 16
        + m.vertices.len() * std::mem::size_of::<world::Vertex>()
        + (m.indices.len() * width).next_multiple_of(4)) as u64
}

// Same triangles in the same order, bit for bit, strict non-merging monotonic
// vertex mapping, identical tree tail and crown stems, monotonic index width,
// and no 0xFFFF (65535) in any 16-bit index buffer.
fn check(old: &Survey, new: &Mesh) {
    let ground = new.glass_start as usize;
    assert_eq!((old.cut, &old.casters), (new.cut, &new.casters));
    assert_eq!(old.indices.len(), new.indices.len());
    let mut map = vec![u32::MAX; old.ground];
    for (&a, &b) in old.indices.iter().zip(&new.indices) {
        assert!((b as usize) < ground);
        assert_eq!(
            bytemuck::bytes_of(&old.vertices[a as usize]),
            bytemuck::bytes_of(&new.vertices[b as usize])
        );
        let slot = &mut map[a as usize];
        if *slot == u32::MAX {
            *slot = b;
        } else {
            assert_eq!(*slot, b);
        }
    }
    // Never merged and survey order preserved: distinct used old indices map
    // strictly monotonically to 0..ground, and every mapped index is <= its old index.
    let mut prev = None;
    let mut distinct = 0u32;
    for (old_i, &mapped) in map.iter().enumerate() {
        if mapped != u32::MAX {
            if let Some(p) = prev {
                assert!(mapped > p, "merged or reordered: {p} -> {mapped}");
            }
            assert_eq!(mapped, distinct);
            assert!((mapped as usize) <= old_i);
            prev = Some(mapped);
            distinct += 1;
        }
    }
    if !old.indices.is_empty() {
        assert_eq!(distinct as usize, ground);
        assert!(ground > 0);
    }
    assert_eq!(old.vertices.len() - old.ground, new.vertices.len() - ground);
    for (a, b) in old.vertices[old.ground..].iter().zip(&new.vertices[ground..]) {
        assert_eq!(bytemuck::bytes_of(a), bytemuck::bytes_of(b));
    }
    let stems = super::super::crowns::stems(new);
    assert_eq!(old.stems.len(), stems.len());
    for (a, b) in old.stems.iter().zip(stems.iter()) {
        assert_eq!(bytemuck::bytes_of(a), bytemuck::bytes_of(b));
    }
    let small_after = Geometry::small_indices(new);
    if old.small {
        assert!(small_after, "index width must never widen after drop_unused");
    }
    if small_after {
        assert!(new.indices.iter().all(|&i| i < 65535));
    }
}

fn vertex(x: f32, shade: f32) -> world::Vertex {
    world::Vertex { p: [x, 1., 0.], n: [0., 1., 0.], paint: [shade, 0., 0., 0.], part: 0. }
}

fn tree(x: f32) -> world::Vertex {
    world::Vertex { p: [x, 10., 2.], n: [12., 4., 0.], paint: [1., 0., 0.5, 0.], part: 2. }
}

fn mesh(vertices: Vec<world::Vertex>, indices: Vec<u32>, ground: usize) -> Mesh {
    let mut m = Mesh::default();
    m.cut = indices.len() as u32;
    m.vertices = vertices;
    m.indices = indices;
    m.glass_start = ground as u32;
    m
}

// Shores with forest, hills, high lake, plain inland, and open sea through one dirty buffer.
#[test]
fn tiles_drop_unused_without_merging_and_keep_trees() {
    let (mut saved, mut plain) = (0, 0);
    let (mut remap, bake) = (vec![999_999u32; 8000], TimeOfDay::Dusk.bake());
    for (tx, tz) in [(2, 5), (5, 4), (3, 19), (-4, 4), (1, -4), (-9, -7), (13, -7)] {
        let id = (tz + world::SIDE as i32 / 2) as usize * world::SIDE
            + (tx + world::SIDE as i32 / 2) as usize;
        let source = world::detailed_map(id, bake, Some(127));
        let old = copy(&source);
        let (cost, new) = near_tile(id, bake, Some(127), &mut remap);
        assert_eq!(cost, charge(&source));
        assert_eq!(cost, legacy_charge(&source));
        assert!(charge(&new) <= cost);
        check(&old, &new);
        let clean = near_tile(id, bake, Some(127), &mut Vec::new()).1;
        assert_eq!((clean.glass_start, clean.indices.len()), (new.glass_start, new.indices.len()));
        assert_eq!(clean.indices, new.indices);
        plain += usize::from(old.ground == LATTICE && old.indices.len() == PLAIN);
        saved += cost - charge(&new);
    }
    assert!(saved > 0 && plain > 0);
}

#[test]
fn duplicate_vertices_never_merge_and_guards_hold() {
    let v = vertex;
    // Indices 1 and 3 are bit-identical; 2 and 4 differ only in -0.0; 5 is unused.
    let mut ground = vec![v(0., 0.), v(2., 0.), v(4., 0.), v(2., 0.), v(4., -0.), v(8., 0.)];
    ground.push(tree(2.));
    let mut m = mesh(ground, vec![0, 1, 2, 3, 4, 0], 6);
    let old = copy(&m);
    assert_eq!(old.stems.len(), 1);
    drop_unused(&mut m, &mut vec![77; 128]);
    // Only unused vertex 5 is removed; identical 1 & 3 stay separate and ordered.
    assert_eq!(m.indices, [0, 1, 2, 3, 4, 0]);
    assert_eq!((m.glass_start, m.vertices.len()), (5, 6));
    check(&old, &m);

    // Unused vertices at the front and middle shift kept vertices in ascending order.
    let g2 = vec![v(0., 0.), v(1., 0.), v(2., 0.), v(3., 0.), v(4., 0.), tree(9.)];
    let mut m2 = mesh(g2, vec![4, 2, 4, 2, 1, 4], 5);
    let old2 = copy(&m2);
    drop_unused(&mut m2, &mut Vec::new());
    // Used old vertices {1, 2, 4} -> {0, 1, 2}, preserving index order and winding.
    assert_eq!(m2.indices, [2, 1, 2, 1, 0, 2]);
    assert_eq!((m2.glass_start, m2.vertices.len()), (3, 4));
    check(&old2, &m2);

    // Guard cases: index outside ground, ground == 0, ground > len, and empty-index tiles.
    let mut odd = mesh(vec![v(0., 0.); 4], vec![0, 1, 3], 3);
    drop_unused(&mut odd, &mut Vec::new());
    assert_eq!((odd.vertices.len(), odd.glass_start), (4, 3));

    let mut zero_g = mesh(vec![v(0., 0.); 2], vec![0, 0, 0], 0);
    drop_unused(&mut zero_g, &mut Vec::new());
    assert_eq!((zero_g.vertices.len(), zero_g.glass_start), (2, 0));

    let mut bad_g = mesh(vec![v(0., 0.); 2], vec![0, 1, 0], 5);
    drop_unused(&mut bad_g, &mut Vec::new());
    assert_eq!((bad_g.vertices.len(), bad_g.glass_start), (2, 5));

    let mut empty = mesh(vec![v(0., 0.), v(1., 0.), tree(3.)], vec![], 2);
    assert_eq!(charge(&empty), 0);
    drop_unused(&mut empty, &mut Vec::new());
    assert_eq!((empty.vertices.len(), empty.glass_start), (3, 2));

    let mut all_empty = mesh(vec![], vec![], 0);
    assert_eq!(charge(&all_empty), 0);
    drop_unused(&mut all_empty, &mut Vec::new());
    assert_eq!((all_empty.vertices.len(), all_empty.glass_start), (0, 0));
}

#[test]
fn plain_tiles_and_empty_tiles_skip_remap() {
    let corners = || (0..LATTICE).map(|k| vertex(k as f32, 0.)).collect::<Vec<_>>();
    let mut remap = Vec::new();
    let full = (0..PLAIN).map(|k| (k % LATTICE) as u32).collect();
    let mut m = mesh(corners(), full, LATTICE);
    let before = m.vertices.as_ptr();
    drop_unused(&mut m, &mut remap);
    assert_eq!((m.vertices.as_ptr(), m.vertices.len()), (before, LATTICE));
    assert_eq!(remap.capacity(), 0);

    // Open-sea empty tile never touches remap either.
    let mut sea = mesh(corners(), vec![], LATTICE);
    drop_unused(&mut sea, &mut remap);
    assert_eq!(remap.capacity(), 0);

    // Partly submerged lattice drops unused corners in place.
    let mut part = mesh(corners(), (0..3000).collect(), LATTICE);
    let old = copy(&part);
    drop_unused(&mut part, &mut remap);
    assert_eq!(part.glass_start, 3000);
    check(&old, &part);
}

// Boundary & budget regression test for V = 65535 / 65536 (including 65535 ground + 1 tree),
// Metal 0xFFFF restart negative control, and odd u16 index 4-byte alignment.
#[test]
fn boundary_65535_65536_budget_and_odd_alignment() {
    assert_eq!(std::mem::size_of::<world::Vertex>() % 4, 0);
    let stride = std::mem::size_of::<world::Vertex>();
    let mut remap = Vec::new();

    // 1. Astra counterexample: 65535 ground + 1 tree, indices [0, 1, 2] -> V = 65536,
    //    vertex 65535 is a tree (unreferenced by indices). Must stay U16 and match Dev235 budget.
    let mut verts: Vec<_> = (0..65535).map(|k| vertex(k as f32 / 64., 0.)).collect();
    verts.push(tree(1.));
    let mut m = mesh(verts, vec![0, 1, 2], 65535);
    let old = copy(&m);
    assert!(Geometry::small_indices(&m));
    let cost = charge(&m);
    assert_eq!(cost, legacy_charge(&m));
    assert_eq!(cost, 65536 * stride as u64 + 16 + 8);
    // Exact remaining budget == 2_883_608 B: plan() admits identically to Dev235.
    let mut costs = [None; TILE_COUNT];
    costs[0] = Some(LIMIT - cost);
    costs[1] = Some(cost);
    let mut wanted = vec![(0, 1.), (1, 2.)];
    plan(&mut wanted, &costs, LIMIT);
    assert_eq!(wanted, [(0, 1.), (1, 2.)]);
    drop_unused(&mut m, &mut remap);
    assert_eq!((m.glass_start, m.vertices.len(), m.indices.as_slice()), (3, 4, &[0, 1, 2][..]));
    assert!(Geometry::small_indices(&m));
    assert_eq!(charge(&m), 4 * stride as u64 + 16 + 8);
    check(&old, &m);

    // 2. V = 65536 ground only, index 65535 UNREFERENCED -> stays U16, matches Dev235 budget.
    let mut m_unref = mesh((0..65536).map(|k| vertex(k as f32 / 64., 0.)).collect(), vec![0, 1, 2], 65536);
    assert!(Geometry::small_indices(&m_unref));
    assert_eq!(charge(&m_unref), legacy_charge(&m_unref));
    let old_u = copy(&m_unref);
    drop_unused(&mut m_unref, &mut remap);
    assert_eq!((m_unref.glass_start, m_unref.vertices.len()), (3, 3));
    check(&old_u, &m_unref);

    // 3. Negative control: V = 65536 ground, index 65535 REFERENCED -> conservative U32!
    let mut m_ref = mesh((0..65536).map(|k| vertex(k as f32 / 64., 0.)).collect(), vec![0, 1, 65535], 65536);
    assert!(!Geometry::small_indices(&m_ref));
    let ref_cost = charge(&m_ref);
    let ref_legacy = legacy_charge(&m_ref);
    assert_eq!(ref_cost, ref_legacy + 4);
    // Remaining budget equal to legacy U16 (undercharged for U32) must reject; exact U32 admits.
    let mut costs_neg = [None; TILE_COUNT];
    costs_neg[0] = Some(LIMIT - ref_legacy);
    costs_neg[1] = Some(ref_cost);
    let mut wanted_neg = vec![(0, 1.), (1, 2.)];
    plan(&mut wanted_neg, &costs_neg, LIMIT);
    assert_eq!(wanted_neg, [(0, 1.)]);
    let old_r = copy(&m_ref);
    drop_unused(&mut m_ref, &mut remap);
    assert_eq!((m_ref.glass_start, m_ref.indices.as_slice()), (3, &[0, 1, 2][..]));
    assert!(Geometry::small_indices(&m_ref));
    assert!(charge(&m_ref) <= ref_cost);
    check(&old_r, &m_ref);

    // 4. Negative control: V = 65536 with ALL 0..65536 referenced stays U32 before & after.
    let mut m_all = mesh(
        (0..65536).map(|k| vertex(k as f32 / 64., 0.)).collect(),
        (0..65536).collect(),
        65536,
    );
    let old_all = copy(&m_all);
    let cost_all = charge(&m_all);
    assert!(!Geometry::small_indices(&m_all));
    drop_unused(&mut m_all, &mut remap);
    assert!(!Geometry::small_indices(&m_all));
    assert_eq!((m_all.glass_start, charge(&m_all)), (65536, cost_all));
    check(&old_all, &m_all);

    // 5. Full boundary sweep (odd alignment + crossing 65536 downward into safe U16).
    for (kept, trees, want_after_w) in [
        (3usize, 1usize, 2usize),
        (9, 0, 2),
        (65534, 1, 2),
        (65535, 0, 2),
        (65535, 1, 2), // post-drop V = 65536, all ground indices < 65535 -> U16!
        (65536, 0, 4), // post-drop V = 65536, index 65535 used -> U32!
        (65537, 0, 4),
    ] {
        let ground = kept + 9;
        let mut all: Vec<_> = (0..ground).map(|k| vertex(k as f32 / 64., 0.)).collect();
        all.extend((0..trees).map(|k| tree(k as f32)));
        let mut t = mesh(all, (0..kept as u32).collect(), ground);
        let old_t = copy(&t);
        let before_cost = charge(&t);
        drop_unused(&mut t, &mut remap);
        assert_eq!((t.glass_start as usize, t.vertices.len()), (kept, kept + trees));
        check(&old_t, &t);
        let want_size = trees * 16 + (kept + trees) * stride + (kept * want_after_w).next_multiple_of(4);
        assert_eq!(Geometry::small_indices(&t), want_after_w == 2, "{kept} {trees}");
        assert_eq!(charge(&t), want_size as u64, "{kept} {trees}");
        assert!(charge(&t) <= before_cost);
    }
}

// Cross-path negative control: `Geometry::small_indices` works on non-streamed mesh layouts
// (city/survey where `glass_start == 0`, aircraft where `glass_start` is an index offset).
#[test]
fn non_streamed_mesh_predicate_cross_path() {
    let make = |vlen: usize, glass_start: u32, indices: Vec<u32>| {
        let mut m = Mesh::default();
        m.vertices = (0..vlen).map(|k| vertex(k as f32 / 64., 0.)).collect();
        m.indices = indices;
        m.glass_start = glass_start;
        m
    };
    assert!(Geometry::small_indices(&make(65535, 0, vec![0, 1, 65534])));
    assert!(Geometry::small_indices(&make(65536, 0, vec![0, 1, 2])));
    assert!(Geometry::small_indices(&make(65536, 3, vec![0, 1, 2])));
    assert!(!Geometry::small_indices(&make(65536, 0, vec![0, 1, 65535])));
    assert!(!Geometry::small_indices(&make(65536, 3, vec![0, 1, 65535])));
    assert!(!Geometry::small_indices(&make(65537, 0, vec![0, 1, 2])));
}

// cargo test --release -- --ignored needs_a_device. Draws nothing.
#[cfg(target_os = "macos")]
#[test]
#[ignore = "needs a GPU device"]
fn eviction_and_boundary_admission_needs_a_device() {
    let gpu = pollster::block_on(super::super::Gpu::open(None, [64, 64]));
    let d = &gpu.device;
    let tile = || mesh((0..3).map(|k| vertex(k as f32, 0.)).collect(), vec![0, 1, 2], 3);
    let mut s = Stream::new(TimeOfDay::Dusk.bake(), None);
    s.upload(d, 3, 700, tile());
    s.upload(d, 4, 900, tile());
    assert_eq!((s.active.len(), s.charged), (2, 1600));
    assert!(s.bytes > 0 && s.bytes < s.charged);
    // A second result for a resident tile, and a forgotten cost.
    s.upload(d, 3, 5000, tile());
    s.costs[4] = None;
    assert_eq!((s.active.len(), s.charged, s.costs[3]), (2, 1600, Some(5000)));
    s.advance(d, &[], Vec3::ZERO, Vec3::ZERO, false);
    assert_eq!((s.active.len(), s.charged, s.bytes), (0, 0, 0));

    // Boundary admission on real Stream + Device: 65535 ground + 1 tree admits at exact Dev235 budget.
    let mut verts: Vec<_> = (0..65535).map(|k| vertex(k as f32 / 64., 0.)).collect();
    verts.push(tree(1.));
    let mut m = mesh(verts, vec![0, 1, 2], 65535);
    let cost = charge(&m);
    assert_eq!(cost, 2_883_608);
    drop_unused(&mut m, &mut Vec::new());
    s.upload(d, 10, LIMIT - cost, tile());
    let base_bytes = s.bytes;
    s.upload(d, 11, cost, m);
    assert_eq!((s.active.len(), s.charged), (2, LIMIT));
    assert_eq!(s.active[&11].index_format, w::IndexFormat::Uint16);
    assert_eq!(s.active[&11].charge, cost);
    assert_eq!(s.bytes - base_bytes, 200);
    s.advance(d, &[], Vec3::ZERO, Vec3::ZERO, false);
    assert_eq!((s.active.len(), s.charged, s.bytes), (0, 0, 0));

    // Negative control: V = 65536 referencing 65535 cannot be admitted on undercharged legacy budget.
    let m_ref = mesh((0..65536).map(|k| vertex(k as f32 / 64., 0.)).collect(), vec![0, 1, 65535], 65536);
    let ref_cost = charge(&m_ref);
    let ref_legacy = legacy_charge(&m_ref);
    assert_eq!(ref_cost, ref_legacy + 4);
    s.upload(d, 20, LIMIT - ref_legacy, tile());
    s.upload(d, 21, ref_cost, m_ref);
    assert_eq!((s.active.len(), s.charged), (1, LIMIT - ref_legacy));
    assert!(!s.active.contains_key(&21));
    s.advance(d, &[], Vec3::ZERO, Vec3::ZERO, false);
    assert_eq!((s.active.len(), s.charged, s.bytes), (0, 0, 0));
}

#[cfg(target_os = "macos")]
#[test]
#[ignore = "needs a GPU device"]
fn index_width_and_cross_path_gpu_buffers_needs_a_device() {
    let gpu = pollster::block_on(super::super::Gpu::open(None, [64, 64]));
    // Streamed terrain / standard 44 B vertex path.
    for (ground, trees, indices, format) in [
        (3usize, 0usize, vec![0, 1, 2], w::IndexFormat::Uint16),
        (65535, 0, vec![0, 1, 65534], w::IndexFormat::Uint16),
        (65535, 1, vec![0, 1, 2], w::IndexFormat::Uint16),
        (65536, 0, vec![0, 1, 2], w::IndexFormat::Uint16),
        (65536, 0, vec![0, 1, 65535], w::IndexFormat::Uint32),
        (65537, 0, vec![0, 1, 2], w::IndexFormat::Uint32),
    ] {
        let mut all: Vec<_> = (0..ground).map(|k| vertex(k as f32 / 64., 0.)).collect();
        all.extend((0..trees).map(|k| tree(k as f32)));
        let m = mesh(all, indices, ground);
        let cost = charge(&m);
        let g = Geometry::upload(&gpu.device, m);
        assert_eq!((g.index_format, bytes(&g), g.charge), (format, cost, 0), "{ground} {trees}");
    }

    // Non-streamed survey cross-path (28 B SurveyVertex via non-empty `tiles`).
    let survey_stride = crate::world::survey::SURVEY_STRIDE;
    for (indices, format, idx_bytes) in [
        (vec![0, 1, 2], w::IndexFormat::Uint16, 8u64),
        (vec![0, 1, 65535], w::IndexFormat::Uint32, 12u64),
    ] {
        let mut m = Mesh::default();
        m.vertices = (0..65536).map(|k| vertex(k as f32 / 64., 0.)).collect();
        m.indices = indices;
        m.tiles.push(Tile { center: Vec3::ZERO, radius: 1., reach: f32::INFINITY, id: 0, far: 0..3 });
        let g = Geometry::upload(&gpu.device, m);
        assert_eq!(g.index_format, format);
        assert_eq!(g.v.size(), 65536 * survey_stride);
        assert_eq!(g.i.size(), idx_bytes);
        assert_eq!(g.charge, 0);
    }
}

// CPU only. cargo test --release -- --ignored --nocapture every_survey_tile
#[test]
#[ignore = "full map scan of all survey tiles"]
fn every_survey_tile_drops_unused_only_without_merging() {
    let bake = TimeOfDay::Dusk.bake();
    let threads = std::thread::available_parallelism().map_or(2, usize::from).min(6);
    for atlas in [None, Some(127)] {
        let mut rows: Vec<_> = std::thread::scope(|scope| {
            let jobs: Vec<_> = (0..threads)
                .map(|first| {
                    scope.spawn(move || {
                        let mut remap = Vec::new();
                        let mut rows = vec![];
                        for id in (first..TILE_COUNT).step_by(threads) {
                            let start = std::time::Instant::now();
                            let mut m = world::detailed_map(id, bake, atlas);
                            let made = start.elapsed().as_micros();
                            if m.indices.is_empty() {
                                let (before_v, before_g) = (m.vertices.len(), m.glass_start);
                                drop_unused(&mut m, &mut remap);
                                assert_eq!(
                                    (m.vertices.len(), m.glass_start, charge(&m), legacy_charge(&m)),
                                    (before_v, before_g, 0, 0)
                                );
                                continue;
                            }
                            let (old, cost, old_cost) = (copy(&m), charge(&m), legacy_charge(&m));
                            let at_65536_before = m.vertices.len() == 65536;
                            let start = std::time::Instant::now();
                            drop_unused(&mut m, &mut remap);
                            let spent = start.elapsed().as_micros();
                            check(&old, &m);
                            assert_eq!(cost, old_cost, "tile {id} charge differed from Dev235");
                            assert!(charge(&m) <= cost);
                            let narrowed = !old.small && Geometry::small_indices(&m);
                            let at_65536 = at_65536_before || m.vertices.len() == 65536;
                            rows.push((
                                id,
                                old.ground,
                                m.glass_start,
                                m.vertices.len(),
                                cost,
                                charge(&m),
                                made,
                                spent,
                                cost != old_cost,
                                at_65536,
                                narrowed,
                            ));
                        }
                        rows
                    })
                })
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
        rows.sort_unstable();
        let diff_charge = rows.iter().filter(|r| r.8).count();
        let at_65536 = rows.iter().filter(|r| r.9).count();
        let u32_to_u16: Vec<_> = rows.iter().filter(|r| r.10).map(|r| r.0).collect();
        assert_eq!(diff_charge, 0);
        println!(
            "atlas {atlas:?}, tiles whose charge differs from Dev235: {diff_charge}, at_65536: {at_65536}, u32_to_u16: {u32_to_u16:?}"
        );
        println!("id,ground_before,ground_after,vertices_after,bytes_before,bytes_after,make_us,drop_us");
        for (id, a, b, all, before, after, made, spent, _, _, _) in &rows {
            println!("{id},{a},{b},{all},{before},{after},{made},{spent}");
        }
        assert!(rows.len() > 1000);
    }
}
