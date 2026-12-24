//! Unit tests of the compacted terrain stream. CPU only, except the ignored
//! tests that say they need a device.
use super::*;
use crate::period::TimeOfDay;

struct Survey {
    vertices: Vec<world::Vertex>,
    indices: Vec<u32>,
    ground: usize,
    cut: u32,
    casters: std::ops::Range<u32>,
}
fn copy(m: &Mesh) -> Survey {
    Survey {
        vertices: m.vertices.clone(),
        indices: m.indices.clone(),
        ground: m.glass_start as usize,
        cut: m.cut,
        casters: m.casters.clone(),
    }
}
// The same triangles and trees in the same order, bit for bit, and no
// restart marker in a 16-bit index buffer.
fn check(old: &Survey, new: &Mesh) {
    let ground = new.glass_start as usize;
    assert_eq!((old.cut, &old.casters), (new.cut, &new.casters));
    assert_eq!(old.indices.len(), new.indices.len());
    for (&a, &b) in old.indices.iter().zip(&new.indices) {
        assert!((b as usize) < ground);
        assert_eq!(bits(&old.vertices[a as usize]), bits(&new.vertices[b as usize]));
    }
    assert_eq!(old.vertices.len() - old.ground, new.vertices.len() - ground);
    for (a, b) in old.vertices[old.ground..].iter().zip(&new.vertices[ground..]) {
        assert_eq!(bits(a), bits(b));
    }
    assert!(new.vertices.len() > 65535 || new.indices.iter().all(|&i| i < 65535));
}
fn vertex(x: f32, shade: f32) -> world::Vertex {
    world::Vertex { p: [x, 1., 0.], n: [0., 1., 0.], paint: [shade, 0., 0., 0.], part: 0. }
}
fn mesh(vertices: Vec<world::Vertex>, indices: Vec<u32>, ground: usize) -> Mesh {
    let mut m = Mesh::default();
    m.vertices = vertices;
    m.indices = indices;
    m.glass_start = ground as u32;
    m
}

// Shores with forest, hills and the high lake, through one dirty table.
#[test]
fn tiles_draw_the_same_triangles_and_trees() {
    let (mut saved, mut plain) = (0, 0);
    let (mut cells, bake) = (Vec::new(), TimeOfDay::Dusk.bake());
    for (tx, tz) in [(2, 5), (5, 4), (3, 19), (-4, 4), (1, -4), (-9, -7), (13, -7)] {
        let id = (tz + world::SIDE as i32 / 2) as usize * world::SIDE
            + (tx + world::SIDE as i32 / 2) as usize;
        let source = world::detailed_map(id, bake, Some(127));
        let old = copy(&source);
        let (cost, new) = near_tile(id, bake, Some(127), &mut cells);
        assert_eq!(cost, charge(&source));
        assert!(charge(&new) <= cost);
        check(&old, &new);
        let clean = near_tile(id, bake, Some(127), &mut Vec::new()).1;
        assert_eq!(clean.indices, new.indices);
        plain += usize::from(old.ground == LATTICE && old.indices.len() == PLAIN);
        eprintln!("tile {id}: ground {} -> {}, {cost} -> {} B", old.ground, new.glass_start, charge(&new));
        saved += cost - charge(&new);
    }
    assert!(saved > 0 && plain > 0);
}

#[test]
fn only_identical_bits_merge() {
    let v = vertex;
    let ground = vec![v(0., 0.), v(2., 0.), v(4., 0.), v(2., 0.), v(4., -0.), v(8., 0.)];
    let mut m = mesh(ground, vec![0, 1, 2, 3, 4, 0], 6);
    m.vertices.push(v(2., 7.));
    let old = copy(&m);
    // Entries of an earlier tile: in range but different, and out of range.
    let mut cells = vec![0; 513 * 513];
    cells[1] = 1;
    cells[2] = 900;
    compact(&mut m, [0.; 2], &mut cells);
    // 3 repeats 1. 4 differs from 2 in one sign bit. 5 is unused.
    assert_eq!(m.indices, [0, 1, 2, 1, 3, 0]);
    assert_eq!((m.glass_start, m.vertices.len()), (4, 5));
    check(&old, &m);
    // An empty tile, or an index outside the ground, stays as it is.
    let mut odd = mesh(vec![v(0., 0.); 4], vec![0, 1, 3], 3);
    compact(&mut odd, [0.; 2], &mut Vec::new());
    assert_eq!((odd.vertices.len(), odd.glass_start), (4, 3));
    let mut empty = mesh(vec![v(0., 0.); 4], vec![], 4);
    assert_eq!(charge(&empty), 0);
    compact(&mut empty, [0.; 2], &mut Vec::new());
    assert_eq!(empty.vertices.len(), 4);
}

#[test]
fn plain_tiles_never_touch_the_table() {
    let corners = || (0..LATTICE).map(|k| vertex(k as f32, 0.)).collect::<Vec<_>>();
    let mut cells = Vec::new();
    let full = (0..PLAIN).map(|k| (k % LATTICE) as u32).collect();
    let mut m = mesh(corners(), full, LATTICE);
    let before = m.vertices.as_ptr();
    compact(&mut m, [0.; 2], &mut cells);
    assert_eq!((m.vertices.as_ptr(), m.vertices.len()), (before, LATTICE));
    // Partly under water: unused corners go, still without the table.
    let mut m = mesh(corners(), (0..3000).collect(), LATTICE);
    let old = copy(&m);
    compact(&mut m, [0.; 2], &mut cells);
    assert_eq!(m.glass_start, 3000);
    check(&old, &m);
    assert!(cells.is_empty());
}

// Around 65535 the tile always packs, and the charge follows the index width.
#[test]
fn tiles_near_the_restart_marker_pack_and_widen() {
    let mut cells = Vec::new();
    for (kept, trees, width) in
        [(65534usize, 1usize, 2usize), (65535, 0, 2), (65535, 1, 4), (65536, 0, 4), (65537, 0, 4)]
    {
        let ground = kept + 9;
        let all = (0..ground + trees).map(|k| vertex(k as f32 / 64., 0.)).collect();
        let mut m = mesh(all, (0..kept as u32).collect(), ground);
        let old = copy(&m);
        compact(&mut m, [0.; 2], &mut cells);
        assert_eq!((m.glass_start as usize, m.vertices.len()), (kept, kept + trees));
        check(&old, &m);
        let size = trees * 16 + (kept + trees) * 44 + (kept * width).next_multiple_of(4);
        assert_eq!(charge(&m), size as u64, "{kept} {trees}");
    }
}

// cargo test --release -- --ignored needs_a_device. Draws nothing.
#[cfg(target_os = "macos")]
#[test]
#[ignore = "needs a GPU device"]
fn eviction_returns_the_residents_own_charge_needs_a_device() {
    let gpu = pollster::block_on(super::super::Gpu::open(None, [64, 64]));
    let d = &gpu.device;
    let tile = || mesh((0..3).map(|k| vertex(k as f32, 0.)).collect(), vec![0, 1, 2], 3);
    let mut s = Stream::new(TimeOfDay::Dusk.bake(), None);
    s.upload(d, 3, 700, tile());
    s.upload(d, 4, 900, tile());
    assert_eq!((s.active.len(), s.charged), (2, 1600));
    // A second result for a resident tile, and a forgotten cost.
    s.upload(d, 3, 5000, tile());
    s.costs[4] = None;
    assert_eq!((s.active.len(), s.charged, s.costs[3]), (2, 1600, Some(5000)));
    s.advance(d, &[], Vec3::ZERO, Vec3::ZERO, false);
    assert_eq!((s.active.len(), s.charged, s.bytes), (0, 0, 0));
}

#[cfg(target_os = "macos")]
#[test]
#[ignore = "needs a GPU device"]
fn index_65535_is_never_sixteen_bit_needs_a_device() {
    let gpu = pollster::block_on(super::super::Gpu::open(None, [64, 64]));
    for (count, format) in [(65535, w::IndexFormat::Uint16), (65536, w::IndexFormat::Uint32)] {
        let all = (0..count).map(|k| vertex(k as f32, 0.)).collect();
        let m = mesh(all, vec![0, 1, count - 1], count as usize);
        let cost = charge(&m);
        let g = Geometry::upload(&gpu.device, m);
        assert_eq!((g.index_format, bytes(&g), g.charge), (format, cost, 0));
    }
}

// CPU only. cargo test --release -- --ignored --nocapture every_survey_tile
#[test]
#[ignore = "full map scan of all survey tiles"]
fn every_survey_tile_is_equivalent_and_free_of_restart_markers() {
    let bake = TimeOfDay::Dusk.bake();
    let threads = std::thread::available_parallelism().map_or(2, usize::from).min(6);
    for atlas in [None, Some(127)] {
        let mut rows: Vec<_> = std::thread::scope(|scope| {
            let jobs: Vec<_> = (0..threads)
                .map(|first| {
                    scope.spawn(move || {
                        let mut cells = Vec::new();
                        let mut rows = vec![];
                        for id in (first..TILE_COUNT).step_by(threads) {
                            let start = std::time::Instant::now();
                            let mut m = world::detailed_map(id, bake, atlas);
                            let made = start.elapsed().as_micros();
                            if m.indices.is_empty() {
                                continue;
                            }
                            let (old, cost) = (copy(&m), charge(&m));
                            let corner = |k: usize| k as f32 * 1024. - world::SPAN;
                            let start = std::time::Instant::now();
                            compact(&mut m, [corner(id % world::SIDE), corner(id / world::SIDE)], &mut cells);
                            let spent = start.elapsed().as_micros();
                            check(&old, &m);
                            assert!(charge(&m) <= cost);
                            rows.push((id, old.ground, m.glass_start, m.vertices.len(), cost, charge(&m), made, spent, old.vertices.len() == 65536));
                        }
                        rows
                    })
                })
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
        rows.sort_unstable();
        println!("atlas {atlas:?}, tiles whose charge differs from Dev235: {}", rows.iter().filter(|r| r.8).count());
        println!("id,ground_before,ground_after,vertices_after,bytes_before,bytes_after,make_us,compact_us");
        for (id, a, b, all, before, after, made, spent, _) in &rows {
            println!("{id},{a},{b},{all},{before},{after},{made},{spent}");
        }
        assert!(rows.len() > 1000);
    }
}
