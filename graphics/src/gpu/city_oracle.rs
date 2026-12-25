//! CPU port of `city_query` (f32, same operation order) on the grid of the real
//! city, including the generated buildings that earlier probes did not have.
//! Compares the original walk with A10 and A10B bit for bit, and checks that each
//! fault is noticed. The port is a copy by hand: it proves the method on real
//! data, not the translation by naga or Metal. Test builds only.
use super::{a10b, world};
use crate::period::TimeOfDay;
use glam::Vec3;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

const SIDE: i32 = a10b::SIDE as i32;
const SPAN: f32 = 24576.;
type Grid = [[f32; 4]];

#[derive(Clone, Copy, PartialEq)]
enum Boxes {
    Original,
    On,
    Wrong,
}
#[derive(Default, Clone, Copy)]
struct Work {
    cells: u64,
    boxes: u64,
    slabs: u64,
}
struct Ray {
    p: Vec3,
    d: Vec3,
    limit: f32,
    shadow: bool,
    kind: usize,
    sample_view: Option<usize>,
}
/// Distance, face and record index (0: none), as bits.
type Hit = [u32; 5];

fn query(grid: &Grid, ray: &Ray, boxes: Boxes, walk: bool, work: &mut Work) -> Hit {
    let (p, d) = (ray.p, ray.d);
    let pack = |t: f32, n: Vec3, id: usize| [t.to_bits(), n.x.to_bits(), n.y.to_bits(), n.z.to_bits(), id as u32];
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
    let (mut top, mut base) = (1e9f32, -1e9f32);
    if walk {
        let c = cell.map(|v| v.clamp(0, SIDE - 1) / 12);
        let quadrant = i32::from(step[0] > 0) + 2 * i32::from(step[1] > 0);
        let v = grid[grid.len() - 16384 + (4 * (c[0] + 64 * c[1]) + quadrant) as usize];
        if v[0] > v[1] {
            top = v[0];
            if d.y < 0. {
                base = v[1];
            }
        }
    }
    let sign = |v: f32| if v >= 0. { 1f32 } else { -1. };
    let iry = sign(d.y) / d.y.abs().max(0.000001);
    let run = (d.x * d.x + d.z * d.z).max(1e-12);
    for _ in 0..27 {
        if cell.iter().any(|&c| c < 0 || c >= SIDE) || start >= best {
            break;
        }
        if walk && (p.y + (d.y * start).min(d.y * best) >= top || p.y + d.y * start < base) {
            break;
        }
        work.cells += 1;
        let head = grid[(cell[0] + cell[1] * SIDE) as usize];
        let end = best.min(next[0].min(next[1]));
        if head[1] > 0. && p.y + (d.y * start).min(d.y * end) < head[2] {
            for j in 0..head[1] as usize {
                work.boxes += 1;
                let at = head[0] as usize + 3 * j;
                let ([bx, by, bz, u], [w, h, l, v]) = (grid[at], grid[at + 1]);
                let rel = p - Vec3::new(bx, by, bz);
                let (ya, yc) = ((-h - rel.y) * iry, (h - rel.y) * iry);
                let (ylo, yhi) = (ya.min(yc), ya.max(yc));
                if boxes != Boxes::Original {
                    let side = rel.x * d.z - rel.z * d.x;
                    let size = w * w + l * l;
                    let round = if boxes == Boxes::On { size * 1.01 + 0.01 } else { size * 0.5 };
                    if ylo >= best || yhi <= 0.58 || side * side > round * run {
                        continue;
                    }
                }
                work.slabs += 1;
                let slab = |a: f32, b: f32, half: f32| {
                    let (o, r) = (rel.x * a + rel.z * b, d.x * a + d.z * b);
                    let ir = sign(r) / r.abs().max(0.000001);
                    let (near, far) = ((-half - o) * ir, (half - o) * ir);
                    (near.min(far), near.max(far))
                };
                let (x, z) = (slab(u, v, w), slab(-v, u, l));
                let near = x.0.max(ylo.max(z.0));
                if near > 0.58 && near < best && near <= x.1.min(yhi.min(z.1)) {
                    if ray.shadow && near <= 0.84 * ray.limit {
                        // The shader returns no face and no colour here.
                        return pack(near, Vec3::ZERO, 0);
                    }
                    let mut face = if near == x.0 { Vec3::new(u, 0., v) } else { Vec3::new(-v, 0., u) };
                    if near == ylo {
                        face = Vec3::Y;
                    }
                    let facing = d.x * face.x + d.y * face.y + d.z * face.z;
                    best = near;
                    result = pack(near, if facing > 0. { -face } else { face }, at);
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

/// SplitMix64, so that every run traces the same rays.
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
    fn pick<'a, T>(&mut self, list: &'a [T]) -> &'a T {
        &list[self.bits() as usize % list.len()]
    }
    fn any(&mut self, rise: f32) -> Vec3 {
        loop {
            let v = Vec3::new(self.span(-1., 1.), self.span(-1., 1.), self.span(-1., 1.));
            if (0.01..1.).contains(&v.length_squared()) {
                return (v * Vec3::new(1., rise, 1.)).normalize();
            }
        }
    }
}
type Block = [f32; 8]; // centre, axis.x, half extents, axis.z as stored
fn at(b: &Block, u: f32, v: f32, w: f32) -> Vec3 {
    Vec3::new(b[0], b[1] + b[5] * v, b[2]) + Vec3::new(b[3], 0., b[7]) * (b[4] * u) + Vec3::new(-b[7], 0., b[3]) * (b[6] * w)
}
fn blocks(grid: &Grid) -> HashMap<[u32; 8], HashSet<usize>> {
    let mut out = HashMap::<_, HashSet<usize>>::new();
    for i in 0..a10b::SIDE * a10b::SIDE {
        for j in 0..grid[i][1] as usize {
            let k = grid[i][0] as usize + 3 * j;
            let ([a, b, c, d], [e, f, g, h]) = (grid[k], grid[k + 1]);
            out.entry([a, b, c, d, e, f, g, h].map(f32::to_bits)).or_default().insert(i);
        }
    }
    out
}
// Built once for all tests here.
fn city() -> &'static Grid {
    static GRID: OnceLock<Vec<[f32; 4]>> = OnceLock::new();
    GRID.get_or_init(|| {
        let mut city = world::map_settlements(true, TimeOfDay::Dusk.bake(), Some(127));
        world::kovik::districts(&mut city, drop);
        city.reflection_grid()
    })
}
fn with_table(raw: &Grid, mode: a10b::Mode) -> Vec<[f32; 4]> {
    let mut grid = raw.to_vec();
    let cut = grid.len() - a10b::TAIL;
    let (city, tail) = grid.split_at_mut(cut);
    a10b::validate(city);
    a10b::bounds(city, tail, mode);
    grid
}

// Fixed views of the 259 brief: 01 is row 7 of path.txt, 02 is row 5.
const EYES: [(&str, Vec3); 2] =
    [("01", Vec3::new(304.84, 918.59, -5464.04)), ("02", Vec3::new(1683.43, 432.24, -2041.72))];
const KINDS: [&str; 10] = [
    "sun",
    "glass",
    "air",
    "roof or underside edge",
    "steep",
    "near level",
    "ground",
    "cell lines",
    "below ground",
    "sea trough",
];

fn reflection_reach(dist: f32) -> f32 {
    let t = ((dist - 650.) / (2450. - 650.)).clamp(0., 1.);
    let s = t * t * (3. - 2. * t);
    500. + (1100. - 500.) * (1. - s)
}

fn rays(list: &[Block], count: usize) -> Vec<Ray> {
    let mut rng = Rng(259);
    let near: Vec<Vec<Block>> = EYES
        .iter()
        // The first camera is offshore. Sample the actual projected cone,
        // not an arbitrary disc underneath the aircraft. This checks a ray
        // workload, not occlusion or the on-screen contribution of the box.
        .zip([(161.061_f32,11.903_f32,0.007_f32),(1.961,20.430,0.001)])
        .map(|((name,e),(yaw,pitch,roll))| {
            let q=glam::Quat::from_rotation_y(-yaw.to_radians())
                *glam::Quat::from_rotation_x(-pitch.to_radians())
                *glam::Quat::from_rotation_z(roll.to_radians());
            let slope=(39f32.to_radians()*0.5).tan();
            let seen: Vec<_>=list.iter().copied().filter(|b| {
                let v=q.conjugate()*(Vec3::new(b[0],b[1],b[2])-*e);
                let dist = v.length();
                b[5] > 1.5 && -v.z > 0.55 && dist < 6500. && v.y.abs() < -v.z*slope &&
                    v.x.abs() < -v.z*slope*(1536./1081.)
            }).collect();
            eprintln!("view {name} has {} box centres inside frustum",seen.len());
            seen
        })
        .collect();
    assert!(near.iter().all(|v| v.len() > 50), "the fixed views have no city around them");
    let posts = world::lighting::heights();
    let suns = [TimeOfDay::Day.sun(), TimeOfDay::Dusk.sun()];
    let mut out = Vec::with_capacity(count);
    while out.len() < count {
        let kind = out.len() % KINDS.len();
        let view = rng.bits() as usize % 2;
        // A third of the rays start anywhere on the map, not near a fixed view.
        let random_box = rng.unit() < 0.33;
        let b = if random_box { *rng.pick(list) } else { *rng.pick(&near[view]) };
        let t = *rng.pick(&near[view]);
        let mut p = at(&b, rng.span(-1.3, 1.3), rng.span(-1.1, 1.1), rng.span(-1.3, 1.3));
        let (mut d, mut limit) = (rng.any(0.3), *rng.pick(&[1100f32, 850., 620., 500.]));
        let tiny = *rng.pick(&[0f32, 1e-6, -1e-6, 1e-4, -1e-4]);
        match kind {
            0 => (d, limit) = (*rng.pick(&suns), 1150.),
            1 => {
                // Mirror the view ray on a wall that faces the eye.
                let (eye, side) = (EYES[view].1, *rng.pick(&[-1f32, 1.]));
                let wide = rng.unit() < 0.5;
                let normal = side * (if wide { Vec3::new(t[3], 0., t[7]) } else { Vec3::new(-t[7], 0., t[3]) });
                let (a, c) = (rng.span(-0.95, 0.95), rng.span(-0.95, 0.95));
                p = normal * 0.11 + (if wide { at(&t, side, a, c) } else { at(&t, c, a, side) });
                let v = (p - eye).normalize();
                if v.dot(normal) >= 0. {
                    continue;
                }
                let dist = (p - eye).length();
                if dist >= 3200. {
                    continue;
                }
                (d, limit) = (v - 2. * v.dot(normal) * normal, reflection_reach(dist));
            }
            2 => {
                p.y += rng.span(0., 900.);
                d = rng.any(1.);
            }
            3 => {
                p.y += rng.span(-20., 400.);
                let level = *rng.pick(&[-1f32, 1.]) + tiny;
                d = (at(&t, rng.span(-1., 1.), level, rng.span(-1., 1.)) - p).try_normalize().unwrap_or(Vec3::NEG_Y);
            }
            4 => {
                p.y += rng.span(-50., 900.);
                let lean = *rng.pick(&[0f32, 1e-9, 1e-7, 1e-5, 0.1, 0.5]);
                d = Vec3::new(rng.span(-1., 1.) * lean, *rng.pick(&[-1f32, 1.]), rng.span(-1., 1.) * lean).normalize();
            }
            5 => {
                p.y = b[1] + b[5] * *rng.pick(&[-1f32, 1.]) + tiny;
                d = (d * Vec3::new(1., 0., 1.) + Vec3::Y * tiny).normalize();
            }
            6 | 8 => {
                let post = |v: f32| (v / 16. + 1536.).clamp(0., 3072.) as usize;
                p.y = posts[post(p.z) * 3073 + post(p.x)] + 0.17;
                if kind == 8 {
                    p.y -= rng.span(0., 60.);
                } else if rng.unit() < 0.5 {
                    (d, limit) = (*rng.pick(&suns), 1150.);
                }
            }
            7 => {
                let line = *rng.pick(&[64f32, 768.]);
                p.x = (p.x / line).round() * line;
                p.z = (p.z / 64.).round() * 64.;
                d = Vec3::new(*rng.pick(&[0f32, 0., 1e-7, 0.3]), rng.span(-0.3, 0.3), *rng.pick(&[-1f32, 1.])).normalize();
            }
            _ => {
                // Wave trough below sea level (p.y < 0) targeting coastal/harbour shells with negative bases.
                p.y = rng.span(-1.5, 0.05);
                d = rng.any(0.35);
                limit = 1100.;
            }
        }
        out.push(Ray { p, d, limit, shadow: kind == 0 || rng.unit() < 0.3, kind, sample_view: (!random_box || kind==1).then_some(view) });
    }
    out
}
fn list(raw: &Grid) -> Vec<Block> {
    let mut list: Vec<[u32; 8]> = blocks(raw).into_keys().collect();
    list.sort_unstable(); // hash order differs between runs
    list.into_iter().map(|b| b.map(f32::from_bits)).collect()
}
fn differences(raw: &Grid, grid: &Grid, rays: &[Ray], boxes: Boxes, walk: bool) -> [usize; KINDS.len()] {
    let mut out = [0; KINDS.len()];
    let mut work = Work::default();
    for ray in rays {
        let a = query(raw, ray, Boxes::Original, false, &mut work);
        let b = query(grid, ray, boxes, walk, &mut work);
        out[ray.kind] += usize::from(a != b);
    }
    out
}

#[test]
fn city_oracle_matches_on_the_real_city() {
    use a10b::Mode;
    let raw: &Grid = city();
    let list = list(raw);
    let rays = rays(&list, 90_000);
    let mut hits = [0; KINDS.len()];
    for ray in &rays {
        let hit = query(raw, ray, Boxes::Original, false, &mut Work::default());
        hits[ray.kind] += usize::from(f32::from_bits(hit[0]) < ray.limit);
    }
    eprintln!("A10 oracle: {} boxes, {} rays, hits {:?}", list.len(), rays.len(), KINDS.iter().zip(hits).collect::<Vec<_>>());
    assert!(hits[..8].iter().all(|&n| n > 100), "a ray kind hits nothing, the test proves little");

    let none = [0; KINDS.len()];
    let full = with_table(raw, Mode::Both);
    assert_eq!(differences(raw, &full, &rays, Boxes::On, false), none, "A10");
    for mode in [Mode::Both, Mode::Top, Mode::Base, Mode::Empty] {
        assert_eq!(differences(raw, &with_table(raw, mode), &rays, Boxes::Original, true), none, "A10B {mode:?}");
    }
    assert_eq!(differences(raw, &full, &rays, Boxes::On, true), none, "A10 with A10B");

    // The same rays must notice every fault.
    let wrong = differences(raw, &raw, &rays, Boxes::Wrong, false);
    eprintln!("fault A10 wrong: {wrong:?}");
    assert!(wrong.iter().sum::<usize>() > 0);
    for mode in [Mode::Wrong, Mode::WrongBase, Mode::Miss] {
        let wrong = differences(raw, &with_table(raw, mode), &rays, Boxes::Original, true);
        eprintln!("fault A10B {mode:?}: {wrong:?}");
        assert!(wrong.iter().sum::<usize>() > 0, "{mode:?} goes unnoticed");
        if mode == Mode::WrongBase {
            assert!(wrong[1] > 0 || wrong[2] > 0, "WrongBase must be caught by downward glass/air rays");
        }
        if mode == Mode::Miss {
            assert_eq!(wrong, hits, "every hit must be lost, and only hits");
        }
    }
}

#[test]
fn city_oracle_needs_a_fresh_table() {
    use a10b::Mode;
    let raw: &Grid = city();
    let rays = rays(&list(raw), 30_000);
    // Move whole buildings up or down. Their cells stay the same.
    for (name, shift) in [("raised", 180f32), ("sunk", -60.)] {
        let mut moved = raw.to_vec();
        for i in 0..a10b::SIDE * a10b::SIDE {
            let mut top = 0f32;
            for j in 0..raw[i][1] as usize {
                let at = raw[i][0] as usize + 3 * j;
                if raw[at][0].to_bits().wrapping_mul(0x9e37_79b9) >> 30 == 0 {
                    moved[at][1] += shift;
                }
                top = top.max(moved[at][1] + moved[at + 1][1]);
            }
            moved[i][2] = top;
        }
        let mut stale = with_table(raw, Mode::Both);
        let cut = stale.len() - a10b::TAIL;
        stale[..cut].copy_from_slice(&moved[..cut]);
        let old: usize = differences(&moved, &stale, &rays, Boxes::Original, true).iter().sum();
        let new: usize = differences(&moved, &with_table(&moved, Mode::Both), &rays, Boxes::Original, true).iter().sum();
        eprintln!("buildings {name} by {shift} m: stale table {old} differences, fresh table {new}");
        assert!(old > 0 && new == 0);
    }
}

// High-risk dynamic invalidation boundary: adding a building into a previously
// empty area leaves (-1e9, -2e9) in a stale table, causing k=0 break (100% miss).
#[test]
fn city_oracle_empty_area_addition_requires_fresh_table() {
    use a10b::Mode;
    let raw: &Grid = city();
    let (cx, cz) = (32usize, 32usize);
    let cell_idx = cz * a10b::SIDE + cx;
    assert_eq!(raw[cell_idx][1], 0., "test cell must start empty");
    let stale = with_table(raw, Mode::Both);
    let bx = (cx as f32 + 0.5) * 64. - SPAN;
    let bz = (cz as f32 + 0.5) * 64. - SPAN;
    let mut added = raw.to_vec();
    let cut = added.len() - a10b::TAIL;
    let tail = added.split_off(cut);
    let first = added.len() as f32;
    added[cell_idx] = [first, 1., 60., 69.];
    added.extend([[bx, 30., bz, 1.], [12., 30., 12., 0.], [1.; 4]]);
    added.extend_from_slice(&tail);
    let mut added_stale = added.clone();
    let stale_tail = &stale[stale.len() - a10b::TAIL..];
    let dst_len = added_stale.len();
    added_stale[dst_len - a10b::TAIL..].copy_from_slice(stale_tail);
    let probe = Ray {
        p: Vec3::new(bx - 120., 25., bz - 120.),
        d: Vec3::new(1., 0., 1.).normalize(),
        limit: 500.,
        shadow: false,
        kind: 1,
        sample_view: None,
    };
    let expected = query(&added, &probe, Boxes::Original, false, &mut Work::default());
    assert!(f32::from_bits(expected[0]) < probe.limit, "probe must hit the new building");
    let with_stale = query(&added_stale, &probe, Boxes::Original, true, &mut Work::default());
    assert_eq!(f32::from_bits(with_stale[0]), probe.limit, "stale empty lid must miss 100%");
    let fresh = with_table(&added, Mode::Both);
    let with_fresh = query(&fresh, &probe, Boxes::Original, true, &mut Work::default());
    assert_eq!(with_fresh, expected, "fresh table must match original bit-for-bit");
}

// The lower bound relies on boxes being listed beyond their own footprint.
#[test]
fn city_oracle_boxes_are_listed_one_metre_beyond_their_walls() {
    let raw: &Grid = city();
    let bin = |v: f32| (((v + SPAN) / 64.).floor().max(0.) as usize).min(a10b::SIDE - 1);
    for (bits, cells) in blocks(raw) {
        let b = bits.map(f32::from_bits);
        let (u, v) = (b[3].abs(), b[7].abs());
        let (x, z) = (u * b[4] + v * b[6] + 1., v * b[4] + u * b[6] + 1.);
        for row in bin(b[2] - z)..=bin(b[2] + z) {
            for col in bin(b[0] - x)..=bin(b[0] + x) {
                assert!(cells.contains(&(row * a10b::SIDE + col)), "{b:?} is missing from cell {col} {row}");
            }
        }
    }
}

// Work, not time. No frustum, occlusion or SIMD grouping.
#[test]
fn city_oracle_counts_work_at_the_fixed_views() {
    let raw: &Grid = city();
    let full = with_table(raw, a10b::Mode::Both);
    let list = list(raw);
    let rays = rays(&list, 90_000);
    for (view, (name, _)) in EYES.into_iter().enumerate() {
        for kind in [0, 1] {
            let set: Vec<&Ray> = rays.iter().filter(|r| r.kind == kind && r.sample_view==Some(view)).collect();
            assert!(set.len() > 100);
            eprint!("view {name} {:5} {} rays, cells/boxes/full slabs per ray:", KINDS[kind], set.len());
            for (arm, boxes, walk) in
                [("original", Boxes::Original, false), ("A10", Boxes::On, false), ("A10B", Boxes::Original, true), ("both", Boxes::On, true)]
            {
                let mut work = Work::default();
                for ray in &set {
                    query(&full, ray, boxes, walk, &mut work);
                }
                let n = |v: u64| v as f64 / set.len() as f64;
                eprint!("  {arm} {:.1}/{:.1}/{:.1}", n(work.cells), n(work.boxes), n(work.slabs));
            }
            eprintln!();
        }
    }
}
