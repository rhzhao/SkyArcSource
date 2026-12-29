//! Separate from `city_oracle` on purpose: nothing here reads or changes it.
//! `walk` is a port of `city_query` by hand (f32, same order). It proves the
//! bounds on the real city, not the translation by naga or Metal.
use super::*;
use crate::{period::TimeOfDay, world};
use glam::Vec3;

type Grid = [[f32; 4]];
const SPAN: f32 = 24576.;

/// Heights the two tests are shifted by, in metres. Zero is the shader.
#[derive(Clone, Copy)]
struct Shift(f32, f32);
struct Ray {
    p: Vec3,
    d: Vec3,
    limit: f32,
    shadow: bool,
    kind: usize,
}
#[derive(Clone, Copy, PartialEq, Debug)]
struct Hit {
    d: u32,
    face: [u32; 3],
    record: usize,
}

fn table(grid: &Grid, p: Vec3, d: Vec3) -> [f32; 2] {
    let area =
        |v: f32| (((v + SPAN) / 64.).floor() as i32).clamp(0, SIDE as i32 - 1) as usize / AREA;
    let quadrant = usize::from(d.x >= 0.) + 2 * usize::from(d.z >= 0.);
    let v = grid[grid.len() - TAIL + 4 * (area(p.x) + AREAS * area(p.z)) + quadrant];
    if v[0] > v[1] {
        [v[0], v[1]]
    } else {
        [NONE, -NONE]
    }
}

fn walk(grid: &Grid, ray: &Ray, bounds: Option<Shift>, cells: &mut u64) -> Hit {
    let (p, d) = (ray.p, ray.d);
    let pack = |t: f32, n: Vec3, record: usize| Hit {
        d: t.to_bits(),
        face: n.to_array().map(f32::to_bits),
        record,
    };
    let (mut best, mut result) = (ray.limit, pack(ray.limit, Vec3::ZERO, 0));
    let uv = [(p.x + SPAN) / 64., (p.z + SPAN) / 64.];
    let dir = [d.x, d.z];
    let mut cell = uv.map(|v| v.floor() as i32);
    let step = dir.map(|v| if v >= 0. { 1 } else { -1 });
    let delta = dir.map(|v| 64. / v.abs().max(0.000001));
    let along = |a: usize| {
        let part = uv[a] - uv[a].floor();
        delta[a] * if step[a] > 0 { 1. - part } else { part }
    };
    let mut next = [along(0), along(1)];
    let mut start = 0f32;
    let ([top, mut base], Shift(up, down)) = match bounds {
        Some(shift) => (table(grid, p, d), shift),
        None => ([NONE, -NONE], Shift(0., 0.)),
    };
    if d.y >= 0. {
        base = -NONE;
    }
    for _ in 0..=MOVES {
        if cell.iter().any(|&c| c < 0 || c >= SIDE as i32) || start >= best {
            break;
        }
        if bounds.is_some()
            && (p.y + (d.y * start).min(d.y * best) + up >= top || p.y + d.y * start + down < base)
        {
            break;
        }
        *cells += 1;
        let head = grid[cell[0] as usize + cell[1] as usize * SIDE];
        let end = best.min(next[0].min(next[1]));
        if head[1] > 0. && p.y + (d.y * start).min(d.y * end) < head[2] {
            for j in 0..head[1] as usize {
                let at = head[0] as usize + 3 * j;
                let ([bx, by, bz, u], [w, h, l, v]) = (grid[at], grid[at + 1]);
                let rel = p - Vec3::new(bx, by, bz);
                let slab = |o: f32, r: f32, half: f32| {
                    let ir = if r >= 0. { 1f32 } else { -1. } / r.abs().max(0.000001);
                    let (a, c) = ((-half - o) * ir, (half - o) * ir);
                    (a.min(c), a.max(c))
                };
                let x = slab(rel.x * u + rel.z * v, d.x * u + d.z * v, w);
                let y = slab(rel.y, d.y, h);
                let z = slab(rel.x * -v + rel.z * u, d.x * -v + d.z * u, l);
                let near = x.0.max(y.0.max(z.0));
                if near > 0.58 && near < best && near <= x.1.min(y.1.min(z.1)) {
                    if ray.shadow && near <= 0.84 * ray.limit {
                        return pack(near, Vec3::ZERO, at);
                    }
                    let mut face = if near == x.0 {
                        Vec3::new(u, 0., v)
                    } else {
                        Vec3::new(-v, 0., u)
                    };
                    if near == y.0 {
                        face = Vec3::Y;
                    }
                    best = near;
                    result = pack(near, if d.dot(face) > 0. { -face } else { face }, at);
                }
            }
        }
        let a = usize::from(next[0] >= next[1]);
        cell[a] += step[a];
        start = next[a];
        next[a] += delta[a];
    }
    result
}

/// SplitMix64: every run traces the same rays.
struct Rng(u64);
impl Rng {
    fn bits(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        z ^ (z >> 31)
    }
    fn unit(&mut self) -> f32 {
        (self.bits() >> 40) as f32 / (1u64 << 24) as f32
    }
    fn span(&mut self, a: f32, b: f32) -> f32 {
        a + (b - a) * self.unit()
    }
    fn pick<T: Copy>(&mut self, list: &[T]) -> T {
        list[self.bits() as usize % list.len()]
    }
}

// The same calls as build_with. Without `districts` most buildings are missing.
fn city() -> Vec<[f32; 4]> {
    static CITY: OnceLock<Vec<[f32; 4]>> = OnceLock::new();
    CITY.get_or_init(|| {
        let mut mesh = world::map_settlements(true, TimeOfDay::Dusk.bake(), Some(127));
        world::kovik::districts(&mut mesh, drop);
        mesh.reflection_grid()
    })
    .clone()
}

const KINDS: [&str; 7] = [
    "sun",
    "any",
    "aimed at a box",
    "steep",
    "near level",
    "at the top bound",
    "at the base bound",
];

/// Starts lie around the buildings of the fullest cells (two thirds) or anywhere
/// in the city. `grid` must hold a table, the last two kinds aim at its values.
fn rays(grid: &Grid, count: usize) -> Vec<Ray> {
    let mut full: Vec<usize> = (0..SIDE * SIDE).filter(|&i| grid[i][1] >= 1.).collect();
    full.sort_by(|&a, &b| {
        grid[b][1]
            .floor()
            .total_cmp(&grid[a][1].floor())
            .then(a.cmp(&b))
    });
    let dense = full.len().min(400);
    let mut rng = Rng(6259);
    let suns = [TimeOfDay::Day.sun(), TimeOfDay::Dusk.sun()];
    let mut out = Vec::with_capacity(count);
    let mut tries = 0;
    while out.len() < count {
        tries += 1;
        assert!(tries < 20 * count, "a kind of ray cannot be made");
        let kind = out.len() % KINDS.len();
        let mut near = || {
            let cell = if rng.unit() < 0.67 {
                rng.pick(&full[..dense])
            } else {
                rng.pick(&full)
            };
            let at = grid[cell][0] as usize + 3 * (rng.bits() as usize % grid[cell][1] as usize);
            let ([x, y, z, _], [w, h, l, _]) = (grid[at], grid[at + 1]);
            let side = 1.3 * w.max(l);
            Vec3::new(
                x + rng.span(-side, side),
                y + rng.span(-1.1, 1.1) * h,
                z + rng.span(-side, side),
            )
        };
        let (mut p, target) = (near(), near());
        let mut d = Vec3::new(rng.span(-1., 1.), rng.span(-0.4, 0.4), rng.span(-1., 1.));
        let mut limit = rng.pick(&[1100f32, 850., 620., 500.]);
        let tiny = rng.pick(&[0f32, 1e-6, -1e-6, 1e-4, -1e-4, 1e-2, -1e-2, 0.06, -0.06]);
        match kind {
            0 => (d, limit) = (rng.pick(&suns), 1150.),
            2 => {
                p.y += rng.span(0., 600.);
                d = target - p;
            }
            3 => {
                p.y += rng.span(-50., 900.);
                let lean = rng.pick(&[0f32, 1e-9, 1e-6, 1e-3, 0.1, 0.5]);
                d = Vec3::new(d.x * lean, rng.pick(&[-1f32, 1.]), d.z * lean);
            }
            4 => d.y = tiny,
            _ => {}
        }
        let Some(unit) = d.try_normalize() else {
            continue;
        };
        d = unit;
        if kind >= 5 {
            if kind == 6 {
                d.y = -d.y.abs().max(0.01);
                d = d.normalize();
            }
            // Height at which the test turns over at distance `s`.
            let bound = table(grid, p, d)[kind - 5];
            if bound.abs() >= NONE {
                continue;
            }
            let s = rng.span(0., 0.9 * limit);
            p.y = bound - d.y * s + tiny;
        }
        out.push(Ray {
            p,
            d,
            limit,
            shadow: kind == 0 || rng.unit() < 0.3,
            kind,
        });
    }
    out
}

#[derive(Default, Debug)]
struct Error {
    rays: [usize; KINDS.len()],
    distance: f32,
}
/// `bounded` against the original walk on `truth`. Zero means bit for bit.
fn error(truth: &Grid, bounded: &Grid, rays: &[Ray], shift: Shift) -> Error {
    let mut out = Error::default();
    for ray in rays {
        let a = walk(truth, ray, None, &mut 0);
        let b = walk(bounded, ray, Some(shift), &mut 0);
        if a != b {
            out.rays[ray.kind] += 1;
            out.distance = out
                .distance
                .max((f32::from_bits(a.d) - f32::from_bits(b.d)).abs());
        }
    }
    out
}
fn with(raw: &Grid, mode: Mode) -> Vec<[f32; 4]> {
    let mut grid = raw.to_vec();
    rewrite(&mut grid, mode).unwrap();
    grid
}

#[test]
fn bounds_give_zero_error_on_the_real_city() {
    let raw = city();
    let mut on = with(&raw, Mode::On);
    assert_eq!(rewrite(&mut on, Mode::On).unwrap(), 0);
    let cut = raw.len() - TAIL;
    assert_eq!(on[..cut], raw[..cut]);
    assert!(on[cut..]
        .iter()
        .zip(&raw[cut..])
        .all(|(a, b)| a[2..] == b[2..] && a[0] > a[1]));
    assert!(
        raw[cut..].iter().all(|v| v[0] == 0. && v[1] == 0.),
        "somebody else uses the channels of the table"
    );

    let rays = rays(&on, 84_000);
    let (mut hits, mut old, mut new) = ([0; KINDS.len()], [0u64; KINDS.len()], [0u64; KINDS.len()]);
    for ray in &rays {
        hits[ray.kind] +=
            usize::from(f32::from_bits(walk(&raw, ray, None, &mut old[ray.kind]).d) < ray.limit);
        walk(&on, ray, Some(Shift(0., 0.)), &mut new[ray.kind]);
    }
    for k in 0..KINDS.len() {
        let per = rays.len() as f64 / KINDS.len() as f64;
        eprintln!(
            "{:18} hits {:5}, cells per ray {:5.2} -> {:5.2}",
            KINDS[k],
            hits[k],
            old[k] as f64 / per,
            new[k] as f64 / per
        );
    }
    assert!(
        hits.iter().all(|&n| n > 50),
        "too few hits, equality would prove little: {hits:?}"
    );

    // Second and third: rounding or reordering may move the compared heights by
    // up to 4 cm (top) and 90 cm (base) in the wrong direction.
    for (grid, shift) in [
        (&on, Shift(0., 0.)),
        (&on, Shift(0.04, 0.)),
        (&on, Shift(0., -0.9)),
        (&with(&raw, Mode::Empty), Shift(0., 0.)),
    ] {
        let e = error(&raw, grid, &rays, shift);
        assert!(e.rays == [0; KINDS.len()] && e.distance == 0., "{e:?}");
    }
    // The same rays must notice every fault.
    for mode in [Mode::Low, Mode::High, Mode::Miss] {
        let e = error(&raw, &with(&raw, mode), &rays, Shift(0., 0.));
        eprintln!("fault {mode:?}: {e:?}");
        assert!(e.rays.iter().sum::<usize>() > 0, "{mode:?} goes unnoticed");
    }
}

// Buildings move, the table does not: errors. `rewrite` on the same memory: none.
#[test]
fn a_changed_city_needs_and_gets_a_new_table() {
    let raw = city();
    let on = with(&raw, Mode::On);
    let rays = rays(&on, 28_000);
    for shift in [180f32, -60.] {
        let mut moved = on.clone();
        for i in 0..SIDE * SIDE {
            let mut top = 0f32;
            for j in 0..raw[i][1] as usize {
                let at = raw[i][0] as usize + 3 * j;
                // By position, so that all copies of a box move together.
                if raw[at][0].to_bits().wrapping_mul(0x9e37_79b9) >> 30 == 0 {
                    moved[at][1] += shift;
                }
                top = top.max(moved[at][1] + moved[at + 1][1]);
            }
            moved[i][2] = top;
        }
        let stale = error(&moved, &moved, &rays, Shift(0., 0.));
        eprintln!("buildings moved by {shift} m, old table: {stale:?}");
        assert!(stale.rays.iter().sum::<usize>() > 0);
        let truth = moved.clone();
        rewrite(&mut moved, Mode::On).unwrap();
        let e = error(&truth, &moved, &rays, Shift(0., 0.));
        assert!(e.rays == [0; KINDS.len()], "{e:?}");
    }
}

#[test]
fn boxes_are_listed_one_metre_beyond_their_walls() {
    let grid = city();
    let bin = |v: f32| (((v + SPAN) / 64.).floor().max(0.) as usize).min(SIDE - 1);
    let mut cells = std::collections::HashMap::<[u32; 8], std::collections::HashSet<usize>>::new();
    for i in 0..SIDE * SIDE {
        for j in 0..grid[i][1] as usize {
            let at = grid[i][0] as usize + 3 * j;
            let ([a, b, c, d], [e, f, g, h]) = (grid[at], grid[at + 1]);
            cells
                .entry([a, b, c, d, e, f, g, h].map(f32::to_bits))
                .or_default()
                .insert(i);
        }
    }
    assert!(cells.len() > 5000, "this is not the whole city");
    for (key, cells) in cells {
        let [x, _, z, u, w, _, l, v] = key.map(f32::from_bits);
        let (ex, ez) = (
            u.abs() * w + v.abs() * l + 1.,
            v.abs() * w + u.abs() * l + 1.,
        );
        for row in bin(z - ez)..=bin(z + ez) {
            for col in bin(x - ex)..=bin(x + ex) {
                assert!(
                    cells.contains(&(row * SIDE + col)),
                    "box at {x} {z} is missing from cell {col} {row}"
                );
            }
        }
    }
}

// Boxes: (cell x, cell z, centre y, half height). A small grid for exact values.
fn small(boxes: &[(usize, usize, f32, f32)]) -> Vec<[f32; 4]> {
    let mut grid = vec![[0.; 4]; SIDE * SIDE];
    for &(x, z, y, h) in boxes {
        // The quarter stands for 64 lamps and must not count as a box.
        grid[z * SIDE + x] = [grid.len() as f32, 1.25, y + h, 0.];
        // In the middle of its cell, so that no neighbour has to list it.
        let mid = |cell: usize| 64. * cell as f32 + 32. - SPAN;
        grid.extend([[mid(x), y, mid(z), 1.], [5., h, 5., 0.], [1.; 4]]);
        grid.extend([[mid(x), y, mid(z), 0.]; 64]);
    }
    grid.resize(grid.len() + TAIL, [0., 0., 7., 9.]);
    grid
}
fn slot(grid: &Grid, x: usize, z: usize, quadrant: usize) -> [f32; 2] {
    let v = grid[grid.len() - TAIL + 4 * (z / AREA * AREAS + x / AREA) + quadrant];
    assert_eq!(v[2..], [7., 9.], "paving changed");
    [v[0], v[1]]
}

#[test]
fn the_table_covers_every_cell_in_reach() {
    let (bx, bz) = (400usize, 300usize);
    let grid = with(&small(&[(bx, bz, 50., 30.)]), Mode::On);
    for z in bz - 27..bz + 28 {
        for x in bx - 27..bx + 28 {
            for quadrant in 0..4 {
                let toward = |a: usize, b: usize, up: bool| a == b || (b > a) == up;
                if x.abs_diff(bx) + z.abs_diff(bz) <= MOVES
                    && toward(x, bx, quadrant & 1 != 0)
                    && toward(z, bz, quadrant & 2 != 0)
                {
                    assert_eq!(
                        slot(&grid, x, z, quadrant),
                        [80.05, 19.],
                        "{x} {z} {quadrant}"
                    );
                }
            }
        }
    }
    assert_eq!(slot(&grid, bx + 24, bz, 1), [-NONE, -2. * NONE]);
}

#[test]
fn a_bad_grid_falls_back_and_leaves_no_old_table() {
    let first = SIDE * SIDE;
    let header = 300 * SIDE + 400;
    let faults: [(&str, usize, usize, f32); 9] = [
        ("header", header, 2, f32::NAN),
        ("header", header, 1, -1.),
        ("outside", header, 0, 3.),
        ("outside", header, 1, 9e6),
        ("roof is above", header, 2, 70.),
        ("box is not", first, 1, f32::INFINITY),
        ("box is not", first + 1, 0, -5.),
        ("axis", first, 3, 0.98),
        ("roof is above", first, 1, 60.),
    ];
    for (why, record, channel, value) in faults {
        // Start from a grid that already carries a valid table.
        let mut grid = with(&small(&[(400, 300, 50., 30.)]), Mode::On);
        assert_ne!(slot(&grid, 400, 300, 0), [0.; 2]);
        grid[record][channel] = value;
        let e = rewrite(&mut grid, Mode::On).unwrap_err();
        assert!(e.contains(why), "{why}: {e}");
        let tail = grid.len() - TAIL;
        assert!(
            grid[tail..].iter().all(|v| *v == [0., 0., 7., 9.]),
            "{why}: old table left"
        );
        // Zeros read as "no table".
        assert_eq!(table(&grid, Vec3::ZERO, Vec3::X), [NONE, -NONE]);
    }
    assert!(rewrite(&mut [[0.; 4]; 8], Mode::On).is_err());
}

#[test]
fn a_second_run_changes_nothing() {
    let once = with(
        &small(&[(400, 300, 50., 30.), (0, 0, 10., 5.), (767, 767, 90., 5.)]),
        Mode::On,
    );
    let mut twice = once.clone();
    rewrite(&mut twice, Mode::On).unwrap();
    assert_eq!(once, twice);
    rewrite(&mut twice, Mode::Empty).unwrap();
    assert!(twice[twice.len() - TAIL..]
        .iter()
        .all(|v| *v == [0., 0., 7., 9.]));
}

#[test]
fn only_exact_values_switch_the_bounds() {
    assert_eq!(
        parse(None, false),
        Some(if DEFAULT { Mode::On } else { Mode::Off })
    );
    assert_eq!(parse(Some("0"), false), Some(Mode::Off));
    assert_eq!(parse(Some("1"), false), Some(Mode::On));
    for value in ["empty", "low", "high", "miss"] {
        assert!(
            parse(Some(value), true).is_some() && parse(Some(value), false).is_none(),
            "{value}"
        );
    }
    for value in ["", "on", "true", " 1", "1 ", "2", "off"] {
        assert_eq!(parse(Some(value), true), None, "{value:?}");
    }
}

#[test]
fn shader_and_table_share_one_layout() {
    let scene = super::super::SCENE;
    let on = enable(scene.into());
    assert_eq!(on.replacen(ON_LINE, OFF_LINE, 1), scene);
    for text in [scene, &*on] {
        for src in [text.to_owned(), super::super::pages::source(text)] {
            let module = naga::front::wgsl::parse_str(&src).unwrap();
            naga::valid::Validator::new(
                naga::valid::ValidationFlags::all(),
                naga::valid::Capabilities::empty(),
            )
            .validate(&module)
            .unwrap();
        }
    }
    let start = scene.find("fn city_bounds_at(").unwrap();
    let reader = &scene[start..start + scene[start..].find("\n}").unwrap()];
    assert!(reader.contains(&format!("vec2i({}))/vec2i({AREA});", SIDE - 1)));
    assert!(reader.contains(&format!(
        "arrayLength(&blocks)-{TAIL}u+u32(4*(c.x+{AREAS}*c.y)+quadrant)"
    )));
    let start = scene.find("fn city_query(").unwrap();
    let query = &scene[start..start + scene[start..].find("\n}").unwrap()];
    assert!(query.contains(&format!("for(var k=0;k<{};k++)", MOVES + 1)));
    assert_eq!(query.matches("CITY_BOUNDS").count(), 2);
    // A text without the switch comes back as it was.
    assert_eq!(enable("no switch".into()), "no switch");
}

// The life cycle in the module comment, as far as the source shows it.
#[test]
fn the_table_is_built_only_when_the_grid_is_uploaded() {
    let gpu = include_str!("../gpu.rs");
    assert_eq!(gpu.matches("city_bounds::prepare(").count(), 1);
    assert!(gpu.contains("let (grid, scene) = city_bounds::prepare("));
    assert_eq!(gpu.matches("pages::source(&scene)").count(), 1);
    let daylight = gpu.split_once("label: Some(\"Arc daylight\")").unwrap().1;
    // The daylight module now prepares its reflection filter inside the
    // WGSL block. Both the filter and the final module use the same scene.
    let wgsl = daylight.split_once("ShaderSource::Wgsl({").unwrap().1;
    let body = wgsl.split_once("}),").unwrap().0;
    assert!(body.contains("e2_mirror::Filter::new(&scene,"));
    assert_eq!(body.trim_end().lines().last().unwrap().trim(), "scene");
    assert!(gpu.contains("Self::upload_prepared_city(d,city,grid,stream)"));
    assert!(gpu.contains("Self::upload_city(d,city,grid)"));
    assert!(gpu.contains("city_bounds::prepare(city.reflection_grid(), scene_source())"));
    let at = gpu.find("\"City reflection grid\"").unwrap();
    let usage = &gpu[at..at + gpu[at..].find(");").unwrap()];
    assert!(
        usage.contains("BufferUsages::STORAGE") && !usage.contains("COPY_DST"),
        "a buffer that can change in place needs the rule in city_bounds.rs"
    );
}

#[test]
fn occupied_tail_and_invalid_grids_keep_the_original_shader_per_renderer() {
    let make = || small(&[(400, 300, 50., 30.)]);
    let text = || Cow::Borrowed(super::super::SCENE);
    let (enabled, shader) = Prepared::new(make(), text(), Mode::On);
    assert!(enabled.active && shader.contains(ON_LINE));
    for (index, channel, value) in [
        (make().len() - 1, 0, 2.),
        (make().len() - 1, 0, -0.),
        (make().len() - TAIL, 1, f32::NAN),
        (300 * SIDE + 400, 0, (SIDE * SIDE) as f32 + 0.5),
        (300 * SIDE + 400, 2, NONE),
        (SIDE * SIDE, 1, -99_999.),
        (SIDE * SIDE + 1, 0, 1e7),
        (SIDE * SIDE + 1, 1, f32::NAN),
    ] {
        let mut bad = make();
        bad[index][channel] = value;
        assert!(!Prepared::new(bad.clone(), text(), Mode::Empty).0.active);
        let (grid, original) = Prepared::new(bad, text(), Mode::On);
        assert!(!grid.active);
        assert_eq!(original, text());
        assert_eq!(grid.records()[index][channel].to_bits(), value.to_bits());
        assert!(shader.contains(ON_LINE));
    }
    let mut wide = make();
    wide[SIDE * SIDE][3] = 0.9999;
    wide[SIDE * SIDE + 1][0] = 10000.;
    assert!(!Prepared::new(wide, text(), Mode::On).0.active);
    assert!(!Prepared::new(vec![], text(), Mode::On).0.active);
    let (off, original) = Prepared::new(make(), text(), Mode::Off);
    assert_eq!(original, text());
    assert_eq!(off.records(), &make());
    assert!(Prepared::new(make(), text(), Mode::On).1.contains(ON_LINE));
}


#[test]
fn missing_neighbour_disables_base_exits_until_relisted() {
    let mut grid = small(&[(400, 300, 50., 30.)]);
    grid[SIDE * SIDE][0] = 401. * 64. - SPAN - 0.5;
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 1);
    assert_eq!(slot(&grid, 400, 300, 3), [80.05, -2. * NONE]);
    grid[300 * SIDE + 401] = grid[300 * SIDE + 400];
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 0);
    assert_eq!(slot(&grid, 400, 300, 3), [80.05, 19.]);
    grid[300 * SIDE + 401] = [999_999., 0., 0., 0.];
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 1);
    grid[300 * SIDE + 401][1] = 1.;
    assert!(rewrite(&mut grid, Mode::On).is_err());
}

#[test]
fn unknown_table_reader_prevents_activation() {
    let scene = super::super::SCENE;
    let extra = format!("{scene}\nfn another() -> f32 {{return blocks[arrayLength(&blocks)-16384u].x;}}");
    assert_eq!(enable(extra.clone().into()), extra);
    assert!(enable(scene.into()).contains(ON_LINE));
}

fn one_box(x: usize, z: usize, cx: f32, y: f32, cz: f32, w: f32, h: f32, d: f32) -> Vec<[f32; 4]> {
    let mut grid = vec![[0.; 4]; SIDE * SIDE];
    grid[z * SIDE + x] = [grid.len() as f32, 1., y + h, 0.];
    grid.extend([[cx, y, cz, 1.], [w, h, d, 0.], [1.; 4]]);
    grid.resize(grid.len() + TAIL, [0., 0., 7., 9.]);
    grid
}

fn centered(x: usize, z: usize, y: f32, h: f32) -> Vec<[f32; 4]> {
    let mid = |c: usize| 64. * c as f32 + 32. - SPAN;
    one_box(x, z, mid(x), y, mid(z), 5., h, 5.)
}

#[test]
fn rejected_scene_leaves_grid_tail_untouched() {
    let raw = centered(400, 300, 50., 30.);
    let scene = super::super::SCENE;
    let extra = format!(
        "{scene}\nfn another() -> f32 {{ return blocks[arrayLength(&blocks)-16384u].x; }}"
    );
    for bad_scene in [Cow::Borrowed("no switch"), Cow::Owned(extra)] {
        let (prep, out) = Prepared::new(raw.clone(), bad_scene.clone(), Mode::On);
        assert!(!prep.active);
        assert_eq!(out, bad_scene);
        assert_eq!(
            prep.records(),
            raw.as_slice(),
            "rejected scene must leave tail .xy bit-identical to input"
        );
    }
}

/// H2: Spaced expressions, indirect arrayLength bindings, and competing walk tables
/// must all be rejected before touching the grid.
#[test]
fn spaced_indirect_and_experiment_readers_prevent_activation() {
    let raw = centered(400, 300, 50., 30.);
    let scene = super::super::SCENE;
    assert!(can_enable(scene));
    let (ok_prep, ok_scene) = Prepared::new(raw.clone(), Cow::Borrowed(scene), Mode::On);
    assert!(ok_prep.active && ok_scene.contains(ON_LINE));

    let bypasses = [
        "fn spaced() -> f32 { return blocks[arrayLength(&blocks) - 16384u].x; }",
        "fn indirect() -> f32 { let n = arrayLength(&blocks); return blocks[n - 16384u].x; }",
        "fn direct() -> f32 { return blocks[123u].x; }",
        "fn variant() -> u32 { return arrayLength( &blocks ); }",
    ];
    for snippet in bypasses {
        let bad = format!("{scene}\n{snippet}");
        assert!(!can_enable(&bad), "bypass accepted: {snippet}");
        assert_eq!(enable(Cow::Owned(bad.clone())), bad, "enable accepted: {snippet}");
        let (prep, out) = Prepared::new(raw.clone(), Cow::Owned(bad.clone()), Mode::On);
        assert!(!prep.active, "Prepared activated on: {snippet}");
        assert_eq!(out, bad);
        assert_eq!(prep.records(), raw.as_slice(), "tail mutated on: {snippet}");
    }
}

/// Harbour/seawall boxes with negative undersides (y - h < 0) keep top > base
/// and must remain active with exact margins.
#[test]
fn negative_underside_box_stays_active_with_exact_bounds() {
    let raw = centered(400, 300, -15., 20.);
    let (prep, scene) = Prepared::new(raw, Cow::Borrowed(super::super::SCENE), Mode::On);
    assert!(prep.active && scene.contains(ON_LINE));
    assert_eq!(slot(prep.records(), 400, 300, 0), [5.05, -36.]);
}

/// `gap` accepts 1-step diagonal padded listings (like 7 m RAY_GRID_PADDING),
/// rejects 2-step detached listings, and rejects listings whose required cell is missing.
#[test]
fn gap_handles_diagonal_padding_two_step_outlier_and_missing_core() {
    let cx = 400. * 64. - SPAN + 3.;
    let cz = 300. * 64. - SPAN + 3.;
    let mut grid = one_box(400, 300, cx, 50., cz, 1., 30., 1.);
    // Required 1 m rectangle is (400..=400) x (300..=300).
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 0);
    assert_eq!(slot(&grid, 400, 300, 0), [80.05, 19.]);

    // 1-step diagonal outside cell (simulating 7 m padding) while core lists the box: valid.
    grid[299 * SIDE + 399] = grid[300 * SIDE + 400];
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 0);
    assert_eq!(slot(&grid, 400, 300, 0), [80.05, 19.]);

    // 2-step outside cell: degrades to roofs-only.
    grid[300 * SIDE + 398] = grid[300 * SIDE + 400];
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 1);
    assert_eq!(slot(&grid, 400, 300, 0), [80.05, -2. * NONE]);
    grid[300 * SIDE + 398] = [0.; 4];

    // Core cell cleared while diagonal cell still lists the box: degrades to roofs-only.
    grid[300 * SIDE + 400] = [0.; 4];
    assert_eq!(rewrite(&mut grid, Mode::On).unwrap(), 1);
    assert_eq!(slot(&grid, 399, 299, 0), [80.05, -2. * NONE]);
}

/// `rewrite` enforces short-grid rejection independently of `reserve`.
#[test]
fn rewrite_rejects_short_grid_and_preserves_paving() {
    let mut short = vec![[0.; 4]; SIDE * SIDE + TAIL - 1];
    assert!(rewrite(&mut short, Mode::On).is_err());
}

#[test]
fn active_dev_shader_and_raw_both_accept_the_table() {
    for src in [super::super::scene_source(), Cow::Borrowed(super::super::SCENE)] {
        assert!(can_enable(&src));
        let (grid, text) = Prepared::new(centered(400,300,50.,30.), src, Mode::On);
        assert!(grid.active && text.contains(ON_LINE));
        assert_eq!(slot(grid.records(), 400,300,0), [80.05,19.]);
        for shader in [text.to_string(), super::super::pages::source(&text)] {
            let module = naga::front::wgsl::parse_str(&shader).unwrap();
            naga::valid::Validator::new(
                naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty(),
            ).validate(&module).unwrap();
        }
    }
}

#[test]
fn unchanged_reader_count_cannot_authorize_a_new_tail_access() {
    let scene = super::super::SCENE;
    let changed = scene.replacen("nothing blocks", "nothing obstructs", 1)
        .replacen("let up=blocks[hdr+2u];", "let check=blocks[hdr+8u].x; let up=blocks[hdr+2u];", 1);
    assert_ne!(scene, changed);
    assert_eq!(scene.matches("blocks").count(), changed.matches("blocks").count());
    let raw = centered(400, 300, 50., 30.);
    let (g, out) = Prepared::new(raw.clone(), Cow::Owned(changed.clone()), Mode::On);
    assert!(!g.active);
    assert_eq!(g.records(), raw);
    assert_eq!(out, changed);
}

#[test]
fn lamps_may_end_at_the_table_but_cannot_read_it() {
    let i = 300 * SIDE + 400;
    let scene = super::super::SCENE;
    assert!(scene.contains("let first=u32(h.x)+3u*u32(h.y);"));
    assert!(scene.contains("let count=u32(round(fract(h.y)*256.));"));
    for boxed in [false, true] {
        let mut raw = if boxed {
            centered(400, 300, 50., 30.)
        } else {
            small(&[])
        };
        let cut = raw.len() - TAIL;
        let boxes = usize::from(boxed);
        raw[i][0] = (cut - 3 * boxes) as f32;
        raw[i][1] = boxes as f32 + 1. / 256.;
        // XY at the first tail record is zero and would otherwise look unused.
        let (g, shader) = Prepared::new(raw.clone(), scene.into(), Mode::On);
        assert!(!g.active);
        assert_eq!(g.records(), raw.as_slice());
        assert_eq!(shader, scene);
        raw.insert(cut, [12., 80., -6., 70.]);
        let (g, _) = Prepared::new(raw.clone(), scene.into(), Mode::On);
        assert!(g.active);
        assert_eq!(&g.records()[..=cut], &raw[..=cut]);
        raw[i][1] += 1. / 512.;
        let (g, shader) = Prepared::new(raw.clone(), scene.into(), Mode::On);
        assert!(!g.active);
        assert_eq!(g.records(), raw.as_slice());
        assert_eq!(shader, scene);
    }
}
