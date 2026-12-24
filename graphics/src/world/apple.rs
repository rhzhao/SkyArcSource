//! Build162 native Metal source. Streams the flight world to the Apple
//! renderer as CPU pages in absolute world space:
//!   kind 0  land: LOD terrain tiles with baked linear RGB albedo, plus the
//!           lake / river surfaces (part 7). The open sea is never emitted.
//!   kind 1  city, airport and scenery with their real linear paint
//!           (material id kept in paint.w, roads/footways resolved to RGB).
//!   kind 2  trees as solid crowns (part 2), full density around the city
//!           and airfield, thinned with enlarged crowns farther out.
//! The ray callback receives a triangle soup (3 points per triangle) of
//! terrain and buildings for an acceleration structure (< 400k triangles).
//! Detail and memory are concentrated around Kovik and the airfield; the
//! whole indexed set stays well inside ~500 MB of GPU memory.
use super::{kovik, lighting::Bake, mainland, Mesh, Vertex, SIDE, SPAN, TILE_COUNT};
use glam::{Vec2, Vec3};
use std::collections::HashMap;

// Flight uses the fused districts (gpu.rs) for the city and stream tiles.
const ATLAS: Option<u8> = Some(127);
// Kovik atlas and airfield reserve rectangles: x0, z0, x1, z1.
const CITY: [f32; 4] = [-512., -5632., 4608., -512.];
const AIRFIELD: [f32; 4] = [300., 4000., 1720., 8400.];
// Triangle budget for the acceleration structure.
const RAY_BUDGET: usize = 395_000;
// City page size (m). Land pages follow the 1024 m stream tiles.
const CITY_CELL: f32 = 512.;
const WATER_CELL: f32 = 1024.;
// Scenery batches with a shorter draw reach than this are omitted.
const MIN_REACH: f32 = 2600.;
// Triangle budget for city, airport and scenery (kind 1).
const CITY_TRIANGLES: usize = 2_750_000;
// Connected city objects smaller than this (bounding diagonal, m) and
// triangles whose edges are all shorter than MICRO_EDGE are left out.
const MIN_OBJECT: f32 = 4.;
const MICRO_EDGE: f32 = 0.5;
// On objects at least SLIVER_OBJECT across, faces under SLIVER_AREA (m²).
const SLIVER_OBJECT: f32 = 16.;
const SLIVER_AREA: f32 = 0.3;
// Relief (m) within a far tile that keeps it at 32 m spacing.
const RUGGED: f32 = 320.;

pub(crate) fn build(mut page: impl FnMut(&Mesh, u32), mut ray: impl FnMut([f32; 3])) {
    // 1. Land tiles, their tree pages and the coarse ray terrain, in parallel.
    let threads = std::thread::available_parallelism().map_or(4, usize::from).clamp(2, 12);
    let _ = sky_world::relief::grid();
    let mut tiles: Vec<(usize, Option<Mesh>, Option<Mesh>, Vec<[f32; 3]>)> =
        std::thread::scope(|s| {
            let jobs: Vec<_> = (0..threads)
                .map(|t| {
                    s.spawn(move || {
                        (t..TILE_COUNT)
                            .step_by(threads)
                            .map(|id| (id, land_tile(id), tree_tile(id), ray_tile(id)))
                            .collect::<Vec<_>>()
                    })
                })
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
    tiles.sort_unstable_by_key(|t| t.0);
    let mut soup: Vec<[f32; 3]> = Vec::new();
    let mut forest: Vec<Mesh> = Vec::new();
    for (_, land, trees, rays) in tiles {
        if let Some(m) = land {
            page(&m, 0);
        }
        if let Some(m) = trees {
            forest.push(m);
        }
        soup.extend(rays);
    }
    // 2. Western continuation past the map edge (land only, no sea).
    let mut west = Mesh::default();
    mainland::backdrop(&mut west, Bake::Night);
    for v in &mut west.vertices {
        let p = Vec3::from(v.p);
        v.paint = paint(ground(p, Vec3::from(v.n), 64.));
    }
    for tile in std::mem::take(&mut west.scenery) {
        let r = tile.far.start as usize..tile.far.end as usize;
        page(&extract(&west, r), 0);
    }
    drop(west);

    // 3. The real city, airport and scenery, re-paged spatially.
    let mut city = super::map_settlements(true, Bake::Night, ATLAS);
    let mut pages = Pages::default();
    pages.absorb(&city);
    kovik::districts(&mut city, |district| pages.absorb(&district));
    // Street and garden trees of the districts join the forest pages.
    let street = std::mem::take(&mut city.street_trees);
    drop(city);
    let mut gardens = Trees::default();
    for stem in &street {
        gardens.stem(stem, 0.);
    }
    if let Some(m) = gardens.finish() {
        forest.push(m);
    }
    let candidates = pages.emit(&mut page);
    for m in &forest {
        page(m, 2);
    }
    drop(forest);

    // 4. Ray soup: all coarse terrain plus the largest building faces.
    let room = RAY_BUDGET.saturating_sub(soup.len() / 3);
    let mut candidates = candidates;
    if candidates.len() > room {
        candidates.select_nth_unstable_by(room, |a, b| b.0.total_cmp(&a.0));
        candidates.truncate(room);
    }
    for p in soup {
        ray(p);
    }
    for (_, tri) in candidates {
        for p in tri {
            ray(p.to_array());
        }
    }
}

// ---------------------------------------------------------------- helpers

fn rect_gap(r: [f32; 4], x0: f32, z0: f32, x1: f32, z1: f32) -> f32 {
    let dx = (r[0] - x1).max(x0 - r[2]).max(0.);
    let dz = (r[1] - z1).max(z0 - r[3]).max(0.);
    dx.hypot(dz)
}
fn focus(x0: f32, z0: f32, x1: f32, z1: f32) -> f32 {
    rect_gap(CITY, x0, z0, x1, z1).min(rect_gap(AIRFIELD, x0, z0, x1, z1))
}
fn origin(id: usize) -> (f32, f32) {
    ((id % SIDE) as f32 * 1024. - SPAN, (id / SIDE) as f32 * 1024. - SPAN)
}
fn post(x: f32, z: f32) -> f32 {
    sky_world::relief::post(x.clamp(-SPAN, SPAN), z.clamp(-SPAN, SPAN))
}
fn extract(src: &Mesh, range: std::ops::Range<usize>) -> Mesh {
    let mut remap = HashMap::new();
    let mut m = Mesh::default();
    for &i in &src.indices[range] {
        let at = *remap.entry(i).or_insert_with(|| {
            m.vertices.push(src.vertices[i as usize]);
            m.vertices.len() as u32 - 1
        });
        m.indices.push(at);
    }
    seal(m)
}
// Merge bit-identical vertices (coplanar facade courses, road ribbons).
fn weld(m: Mesh) -> Mesh {
    let mut map: HashMap<[u32; 11], u32> = HashMap::with_capacity(m.indices.len() / 2);
    let mut remap = vec![u32::MAX; m.vertices.len()];
    let mut out = Mesh::default();
    out.indices.reserve(m.indices.len());
    for &i in &m.indices {
        if remap[i as usize] == u32::MAX {
            let v = m.vertices[i as usize];
            let key: [u32; 11] = bytemuck::cast(v);
            remap[i as usize] = *map.entry(key).or_insert_with(|| {
                out.vertices.push(v);
                out.vertices.len() as u32 - 1
            });
        }
        out.indices.push(remap[i as usize]);
    }
    out
}
// Bounding sphere in scenery[0], everything opaque.
fn seal(mut m: Mesh) -> Mesh {
    m.cut = m.indices.len() as u32;
    m.casters = 0..m.cut;
    m.sector(0, None, 0.);
    m
}
fn paint(c: Vec3) -> [f32; 4] {
    [c.x, c.y, c.z, 0.]
}
fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
fn lattice(i: i32, j: i32, seed: u32) -> f32 {
    let mut h = (i as u32).wrapping_mul(0x8da6_b343)
        ^ (j as u32).wrapping_mul(0xd816_3841)
        ^ seed.wrapping_mul(0xcb1a_b31f);
    h ^= h >> 13;
    h = h.wrapping_mul(0x5bd1_e995);
    h ^= h >> 15;
    (h & 0xff_ffff) as f32 / 16_777_216.
}
fn noise(x: f32, z: f32, seed: u32) -> f32 {
    let (fx, fz) = (x.floor(), z.floor());
    let (i, j) = (fx as i32, fz as i32);
    let (u, v) = (x - fx, z - fz);
    let (u, v) = (u * u * (3. - 2. * u), v * v * (3. - 2. * v));
    let a = lattice(i, j, seed) + (lattice(i + 1, j, seed) - lattice(i, j, seed)) * u;
    let b = lattice(i, j + 1, seed) + (lattice(i + 1, j + 1, seed) - lattice(i, j + 1, seed)) * u;
    a + (b - a) * v
}
fn fbm(x: f32, z: f32, seed: u32, octaves: u32) -> f32 {
    let (mut s, mut k, mut w, mut p) = (0., 0.5, 0., Vec2::new(x, z));
    for o in 0..octaves {
        s += k * noise(p.x, p.y, seed + o);
        w += k;
        p = Vec2::new(1.58 * p.x - 1.29 * p.y, 1.29 * p.x + 1.58 * p.y) + 1.43;
        k *= 0.5;
    }
    s / w
}
fn mix(a: Vec3, b: Vec3, t: f32) -> Vec3 {
    a + (b - a) * t.clamp(0., 1.)
}

// ------------------------------------------------------------ land albedo

// Same snow line as scene.wgsl (SNOW_BASE / BAND / MARGIN).
fn snow_cover(x: f32, z: f32, y: f32) -> f32 {
    const BASE: f32 = 1600.;
    const BAND: f32 = 160.;
    const MARGIN: f32 = 100.;
    if y <= BASE - BAND - MARGIN {
        return 0.;
    }
    let m = noise(x / 815., z / 815., 41);
    let bowl = noise(x / 173. + 17., z / 173. - 9., 42);
    let drift = noise(x / 39. - 4., z / 39. + 56., 43);
    let offset = MARGIN * (3.1 * (0.58 * m + 0.28 * bowl + 0.14 * drift - 0.5)).clamp(-1., 1.);
    smooth(-BAND, BAND, y - BASE - offset)
}
// Canopy cover estimate following grove.rs (tree line, moisture, grade).
fn woodland(x: f32, z: f32, y: f32, ny: f32, lake: f32) -> f32 {
    if !(2.0..=1420.).contains(&y) || y < lake + 4. {
        return 0.;
    }
    let grade = (1. - ny * ny).max(0.) / (ny * ny).max(0.05);
    let wind = (0.013 * x - 0.0108 * z + (z * 0.009).sin() * 1.6).sin();
    let copse = (0.005 * x + 0.023 * z).cos() * 0.18 + wind * 0.29;
    let moisture = (0.51 + copse).clamp(0., 1.);
    let upland = smooth(0., 1., (lake - 980.) / 284.);
    let line = (992. + 178. * moisture) * (1. - upland) + (1360. + wind * 21.) * upland;
    let growth = smooth(0., 1., (line - y) / 141.) * (1. - 0.84 * smooth(0., 1., (grade - 0.41) * 1.27));
    let richness = smooth(0., 1., (moisture - 0.17) * 1.75);
    ((0.35 + 0.57 * richness) * growth * smooth(2., 12., y)).min(0.95)
}
fn urban(x: f32, z: f32) -> bool {
    kovik::zone(x, z) != 0
        || super::district::downtown(x, z)
        || sky_world::plan::on_plot(x, z)
        || sky_world::plan::on_lane(x, z)
}
/// Linear RGB albedo of the ground at p with surface normal n. `step` is
/// the mesh spacing; finer detail noise is only added where it resolves.
fn ground(p: Vec3, n: Vec3, step: f32) -> Vec3 {
    let (x, y, z) = (p.x, p.y, p.z);
    let slope = 1. - n.y.clamp(0., 1.);
    let lake = sky_world::water(x.into(), z.into()) as f32;
    let coarse = fbm(x * 0.0031, z * 0.0031, 1, 4);
    let v = fbm((x + y * 0.21) * 0.026, (z + y * 0.14) * 0.026, 7, 3);
    let fine = if step <= 16. { noise(x * 0.09, z * 0.09, 13) } else { 0.5 };
    let strata = noise((x - z) * 0.02, (y + 0.037 * x + 0.17 * z) * 0.151, 19);

    // Lowland meadows, pasture and darker copses.
    let fields = mix(Vec3::new(0.067, 0.133, 0.047), Vec3::new(0.30, 0.27, 0.12), coarse * coarse);
    let mut c = mix(fields, Vec3::new(0.030, 0.072, 0.034), smooth(0.46, 0.66, v * 0.41 + coarse * 0.59));
    c *= 0.82 + 0.3 * v + 0.12 * (fine - 0.5);
    // Forest floor under the canopy (the crowns are emitted as kind 2).
    let wood = woodland(x, z, y, n.y, lake);
    c = mix(c, Vec3::new(0.016, 0.045, 0.024) * (0.7 + 0.6 * fine), wood * 0.9);
    // Alpine grass and scree above the tree line.
    let alp = smooth(1000., 1350., y + 140. * (coarse - 0.5));
    let tundra = mix(Vec3::new(0.13, 0.13, 0.065), Vec3::new(0.20, 0.18, 0.13), v);
    c = mix(c, tundra * (0.8 + 0.4 * fine), alp * (1. - wood));
    // Rock: steep faces everywhere, more readily at altitude.
    let high = smooth(1050., 1700., y);
    let rock = smooth(0.24 - 0.10 * high, 0.52 - 0.14 * high, slope + 0.16 * (v - 0.5));
    let stone = mix(Vec3::new(0.165, 0.152, 0.130), Vec3::new(0.085, 0.082, 0.080), strata)
        * (0.72 + 0.5 * v + 0.2 * (fine - 0.5));
    c = mix(c, stone, rock);
    // Snowpack, thin on the steepest walls; blue shade in hollows.
    let snow = snow_cover(x, z, y) * (1. - smooth(0.42, 0.78, slope + 0.2 * (v - 0.5)));
    if snow > 0. {
        let ice = mix(Vec3::new(0.41, 0.52, 0.64), Vec3::new(0.84, 0.87, 0.91), smooth(0.2, 0.75, v * 0.6 + fine * 0.4));
        c = mix(c, ice * (1. - 0.3 * slope), snow);
    }
    // Shores: sand on the sea beaches, gravel rims on the lakes, wet line.
    if lake <= 0. {
        let beach = (1. - smooth(1.6, 5.6, y + 2. * coarse)) * (1. - smooth(0.2, 0.45, slope));
        let sand = Vec3::new(0.50, 0.385, 0.215) * (0.8 + 0.3 * fine);
        c = mix(c, sand, beach);
        let tide = (1. - smooth(0.6, 2.3, y)) * smooth(-2.5, 0., y);
        c *= 1. - 0.45 * tide;
    } else {
        let h = y - lake;
        let rim = smooth(-1., 0.3, h) * (1. - smooth(0.75, 6.8, h + 2. * fine)) * 0.88;
        let gravel = mix(Vec3::new(0.14, 0.127, 0.095), Vec3::new(0.30, 0.27, 0.205), fine);
        c = mix(c, gravel, rim);
    }
    if y < lake - 0.3 || y < -0.3 {
        let depth = (lake.max(0.) - y).max(0.);
        c = mix(Vec3::new(0.15, 0.135, 0.10), Vec3::new(0.05, 0.055, 0.05), smooth(0., 12., depth));
    }
    // Kovik ground: paving, forecourts and small lawns.
    if urban(x, z) {
        let lawn = smooth(0.62, 0.72, noise(x / 38., z / 38., 29));
        let paved = Vec3::new(0.215, 0.205, 0.185) * (0.82 + 0.3 * fine);
        c = mix(paved, Vec3::new(0.045, 0.095, 0.035) * (0.8 + 0.4 * fine), lawn * (1. - slope));
    }
    // Airfield: runways, taxiways and mown grass.
    if sky_world::airfield_reserve(x, z) {
        c = match sky_world::pavement(x, z) {
            sky_world::Pavement::Strip => Vec3::new(0.075, 0.075, 0.08) * (0.9 + 0.2 * fine),
            sky_world::Pavement::Taxi => Vec3::new(0.12, 0.115, 0.108),
            sky_world::Pavement::Outside => {
                let stripe = ((z / 24.).floor() as i32 & 1) as f32;
                Vec3::new(0.085, 0.14, 0.05) * (0.9 + 0.12 * stripe)
            }
        };
    }
    c.clamp(Vec3::ZERO, Vec3::ONE)
}

// ------------------------------------------------------------ land tiles

// Spacing per 1024 m tile: 8 m over Kovik and the airfield, 16 m around
// them, 32 m in the middle distance and on all steep alpine relief, 64 m
// on the gentle far hills.
fn land_step(id: usize) -> usize {
    let (x0, z0) = origin(id);
    let d = focus(x0, z0, x0 + 1024., z0 + 1024.);
    if d <= 0. {
        return 8;
    }
    if d < 2500. {
        return 16;
    }
    if d < 6000. {
        return 32;
    }
    let (mut lo, mut hi) = (f32::MAX, f32::MIN);
    for b in 0..=16 {
        for a in 0..=16 {
            let y = post(x0 + a as f32 * 64., z0 + b as f32 * 64.);
            lo = lo.min(y);
            hi = hi.max(y);
        }
    }
    if d < 14000. && (hi - lo > RUGGED || hi > 900.) {
        32
    } else {
        64
    }
}

fn land_tile(id: usize) -> Option<Mesh> {
    let step = land_step(id);
    let s = step as f32;
    let (x0, z0) = origin(id);
    let n = 1024 / step;
    let pad = n + 3;
    let height = |x: f32, z: f32| {
        if step >= 16 {
            post(x, z)
        } else {
            let l = SPAN - 0.002;
            sky_world::relief::surface(x.clamp(-SPAN, l).into(), z.clamp(-SPAN, l).into()) as f32
        }
    };
    let mut h = vec![0f32; pad * pad];
    for b in 0..pad {
        for a in 0..pad {
            h[b * pad + a] = height(x0 + (a as f32 - 1.) * s, z0 + (b as f32 - 1.) * s);
        }
    }
    if h.iter().all(|&y| y < -9.) {
        return None;
    }
    let at = |a: usize, b: usize| h[(b + 1) * pad + a + 1];
    let row = n + 1;
    let mut m = Mesh::default();
    m.vertices.reserve(row * row + 8 * n);
    for b in 0..=n {
        for a in 0..=n {
            let y = at(a, b);
            let l = h[(b + 1) * pad + a];
            let r = h[(b + 1) * pad + a + 2];
            let u = h[b * pad + a + 1];
            let d = h[(b + 2) * pad + a + 1];
            let nrm = Vec3::new(l - r, 2. * s, u - d).normalize();
            let p = Vec3::new(x0 + a as f32 * s, y, z0 + b as f32 * s);
            m.vertices.push(Vertex { p: p.to_array(), n: nrm.to_array(), paint: paint(ground(p, nrm, s)), part: 0. });
        }
    }
    let mut live = vec![false; n * n];
    for b in 0..n {
        for a in 0..n {
            let q = (b * row + a) as u32;
            let r = row as u32;
            let corners = [at(a, b), at(a + 1, b), at(a, b + 1), at(a + 1, b + 1)];
            if corners.iter().all(|&y| y < -9.) {
                continue;
            }
            live[b * n + a] = true;
            m.indices.extend([q, q + r, q + 1, q + 1, q + r, q + r + 1]);
        }
    }
    if m.indices.is_empty() {
        return None;
    }
    // Skirts hide cracks against neighbours of another spacing. Each
    // faces outward: traverse so that (b - a) x (-Y) is the outward normal.
    let depth = 4. + 1.5 * s;
    let skirt = |m: &mut Mesh, a: usize, b: usize| {
        let i = m.vertices.len() as u32;
        for k in [a, b] {
            let mut v = m.vertices[k];
            v.p[1] -= depth;
            m.vertices.push(v);
        }
        let (a, b) = (a as u32, b as u32);
        m.indices.extend([a, b, i, b, i + 1, i]);
    };
    for k in 0..n {
        let north = (k, 0);
        let south = (n - 1 - k, n - 1);
        let west = (0, n - 1 - k);
        let east = (n - 1, k);
        if live[north.1 * n + north.0] {
            skirt(&mut m, k, k + 1);
        }
        if live[south.1 * n + south.0] {
            let (a, b) = (n * row + n - k, n * row + n - k - 1);
            skirt(&mut m, a, b);
        }
        if live[west.1 * n + west.0] {
            skirt(&mut m, (n - k) * row, (n - k - 1) * row);
        }
        if live[east.1 * n + east.0] {
            skirt(&mut m, k * row + n, (k + 1) * row + n);
        }
    }
    Some(seal(m))
}

// Coarse ray terrain from the 16 m survey posts.
fn ray_tile(id: usize) -> Vec<[f32; 3]> {
    let (x0, z0) = origin(id);
    let d = focus(x0, z0, x0 + 1024., z0 + 1024.);
    let step = if d <= 0. {
        32
    } else if d < 2500. {
        64
    } else if d < 9000. {
        128
    } else {
        256
    };
    let n = 1024 / step;
    let s = step as f32;
    let p = |a: usize, b: usize| {
        let (x, z) = (x0 + a as f32 * s, z0 + b as f32 * s);
        [x, post(x, z), z]
    };
    let mut out = Vec::new();
    for b in 0..n {
        for a in 0..n {
            let q = [p(a, b), p(a, b + 1), p(a + 1, b), p(a + 1, b + 1)];
            if q.iter().all(|v| v[1] < -9.) {
                continue;
            }
            out.extend([q[0], q[1], q[2], q[2], q[1], q[3]]);
        }
    }
    out
}

// ------------------------------------------------------------------ trees

fn keep_fraction(x: f32, z: f32) -> f32 {
    let d = focus(x, z, x, z);
    if d < 1200. {
        0.36
    } else if d < 3000. {
        0.1
    } else if d < 8000. {
        0.025
    } else {
        0.005
    }
}

#[derive(Default)]
struct Trees {
    m: Mesh,
}
impl Trees {
    /// One grove stem record: p root, n [height, radius, tone],
    /// paint [species, angle, variant, _]. `thin` > 0 enables distance LOD.
    fn stem(&mut self, stem: &Vertex, thin: f32) {
        let [h, r, tone] = stem.n;
        let k = stem.paint[0] as usize;
        let root = Vec3::from(stem.p) + Vec3::Y * (h * 0.06 + 0.11);
        let (mut h, mut r) = (h.max(0.5), r.max(0.3));
        let d = focus(root.x, root.z, root.x, root.z);
        let mut sides = if d < 1200. { 5 } else { 4 };
        if thin > 0. {
            let keep = keep_fraction(root.x, root.z);
            if keep < 1. {
                if h < 4. {
                    return;
                }
                let roll = lattice((root.x * 8.) as i32, (root.z * 8.) as i32, 77);
                if roll > keep {
                    return;
                }
                let grow = (1. / keep).sqrt().min(3.2);
                r *= grow;
                h *= 1. + 0.22 * (grow - 1.);
                if keep < 0.5 {
                    sides = 4;
                }
            }
        }
        let conifer = k < 12 && matches!(k, 0 | 1 | 4 | 5 | 6 | 8);
        let shrub = k >= 24;
        let bright = 0.72 + 0.56 * tone.clamp(0., 1.);
        let base = if conifer {
            Vec3::new(0.016, 0.040, 0.023)
        } else if shrub {
            Vec3::new(0.050, 0.078, 0.028)
        } else if matches!(k, 2 | 7 | 11) {
            Vec3::new(0.058, 0.095, 0.032)
        } else {
            Vec3::new(0.034, 0.074, 0.024)
        } * bright;
        let angle = stem.paint[1];
        let m = &mut self.m;
        // Trunk only where it can be seen below a crown.
        if d < 800. && h > 4. && !conifer {
            let tw = (0.05 * h).clamp(0.12, 0.45);
            let top = root + Vec3::Y * h * 0.36;
            let bark = [0.06, 0.045, 0.03, 0.];
            let i = m.vertices.len() as u32;
            for j in 0..3 {
                let a = angle + j as f32 * std::f32::consts::TAU / 3.;
                let o = Vec3::new(a.cos(), 0., a.sin());
                for p in [root - Vec3::Y * 0.4, top] {
                    m.vertices.push(Vertex { p: (p + o * tw).to_array(), n: o.to_array(), paint: bark, part: 2. });
                }
            }
            for j in 0..3u32 {
                let (a, b) = (i + 2 * j, i + 2 * ((j + 1) % 3));
                m.indices.extend([a, a + 1, b, b, a + 1, b + 1]);
            }
        }
        // Crown: a cone for conifers, a double cone (ellipsoid) otherwise.
        let (bottom, belt, top, width) = if conifer {
            (h * 0.16, h * 0.20, h, r)
        } else if shrub {
            (0., h * 0.45, h, r)
        } else {
            (h * 0.30, h * 0.58, h, r)
        };
        let centre = root + Vec3::Y * (belt + 0.25 * (top - belt));
        let low = base * 0.55;
        let i = m.vertices.len() as u32;
        m.vertices.push(Vertex {
            p: (root + Vec3::Y * top).to_array(),
            n: [0., 1., 0.],
            paint: paint(base * 1.08),
            part: 2.,
        });
        for j in 0..sides {
            let a = angle + j as f32 * std::f32::consts::TAU / sides as f32;
            let o = Vec3::new(a.cos(), 0., a.sin());
            let p = root + Vec3::Y * belt + o * width;
            let nrm = ((p - centre).normalize() + Vec3::Y * 0.35).normalize();
            let shade = if conifer { low } else { base * 0.82 };
            m.vertices.push(Vertex { p: p.to_array(), n: nrm.to_array(), paint: paint(shade), part: 2. });
        }
        let s = sides as u32;
        for j in 0..s {
            let (a, b) = (i + 1 + j, i + 1 + (j + 1) % s);
            m.indices.extend([i, b, a]);
        }
        if conifer {
            // Close the cone towards the trunk, slightly inset.
            let c = m.vertices.len() as u32;
            m.vertices.push(Vertex { p: (root + Vec3::Y * bottom).to_array(), n: [0., -1., 0.], paint: paint(low * 0.7), part: 2. });
            for j in 0..s {
                let (a, b) = (i + 1 + j, i + 1 + (j + 1) % s);
                m.indices.extend([c, a, b]);
            }
        } else {
            let c = m.vertices.len() as u32;
            m.vertices.push(Vertex { p: (root + Vec3::Y * bottom).to_array(), n: [0., -1., 0.], paint: paint(low), part: 2. });
            for j in 0..s {
                let (a, b) = (i + 1 + j, i + 1 + (j + 1) % s);
                m.indices.extend([c, a, b]);
            }
        }
    }
    fn finish(self) -> Option<Mesh> {
        (!self.m.indices.is_empty()).then(|| seal(self.m))
    }
}

fn tree_tile(id: usize) -> Option<Mesh> {
    let (x, z) = origin(id);
    let mut land = Mesh { bake: Bake::Night, atlas: ATLAS, ..Default::default() };
    let mut any = false;
    for a in 0..65 {
        for b in 0..65 {
            let (u, v) = (x + b as f32 * 16., z + a as f32 * 16.);
            let y = post(u, v);
            any |= y > 2.;
            land.vertices.push(Vertex { p: [u, y, v], n: [0., 1., 0.], paint: [0.; 4], part: 0. });
        }
    }
    if !any {
        return None;
    }
    land.decorate(x, z, &[]);
    let mut trees = Trees::default();
    for stem in &land.vertices[land.glass_start as usize..] {
        trees.stem(stem, 1.);
    }
    trees.finish()
}

// ------------------------------------------------------ settlement pages

fn hash(n: f32) -> f32 {
    ((n * 87.229 + 0.387).sin() * 18436.67).rem_euclid(1.)
}
fn rotate(v: Vec2, a: f32) -> Vec2 {
    let (s, c) = a.sin_cos();
    Vec2::new(c * v.x - s * v.y, s * v.x + c * v.y)
}
// Fairground rides are stored in local space and placed in scene.wgsl.
fn ride(mut v: Vertex) -> Vertex {
    let k = v.part as i32 - 10;
    let (park, i, j) = (k / 16, ((k % 16) / 4) as f32, (k % 4) as f32);
    let farm = match park {
        1 => [1820., 9360., 421., 453.],
        2 => [-2690., 5280., 457., 480.],
        _ => [-855., 8490., -448., -475.],
    };
    let centre = Vec2::new(farm[0] + i * farm[2] + j * 31., farm[1] + j * farm[3] - i * 79.);
    let a = hash(v.part) * 6.28;
    let xy = rotate(Vec2::new(v.p[0], v.p[1]), a);
    let pos = Vec3::new(xy.x, xy.y + 128., v.p[2] + 8.31);
    let xz = rotate(Vec2::new(pos.x, pos.z), -0.486) + centre;
    v.p = [xz.x, pos.y, xz.y];
    let nxy = rotate(Vec2::new(v.n[0], v.n[1]), a);
    let nn = rotate(Vec2::new(nxy.x, v.n[2]), -0.486);
    v.n = [nn.x, nxy.y, nn.y];
    v
}
fn is_ride(part: f32) -> bool {
    part > 9.5 && part < 58.
}
fn ribbon(v: &Vertex) -> bool {
    let k = v.paint[3];
    (24. ..=27.).contains(&k) && k.fract() == 0. && v.paint[2] > 0. && (v.paint[1].abs() - 0.5 * v.paint[2]).abs() < 1e-3
}
// Resolve shader-side encodings to real linear RGB; keep the material id.
fn finish_scenery(mut v: Vertex) -> Vertex {
    if is_ride(v.part) {
        v = ride(v);
    }
    let k = v.paint[3];
    if ribbon(&v) {
        let w = v.paint[2];
        let c = match k as u32 {
            27 => {
                if w > 8. {
                    [0.506, 0.437, 0.326]
                } else if w > 4. {
                    [0.425, 0.43, 0.414]
                } else if w < 2.6 {
                    [0.36, 0.235, 0.172]
                } else {
                    [0.446, 0.423, 0.361]
                }
            }
            26 => [0.068, 0.066, 0.062],
            _ => [0.052, 0.052, 0.056],
        };
        v.paint = [c[0], c[1], c[2], k];
    } else if (3.49..3.54).contains(&v.part) && k == 51. {
        v.paint = [0.004, 0.103, 0.139, k];
    } else if (3.49..3.54).contains(&v.part) && k == 52. {
        v.paint = [0.132, 0.44, 0.53, k];
    }
    for c in &mut v.paint[..3] {
        *c = c.clamp(0., 8.);
    }
    v
}
fn finish_water(mut v: Vertex) -> Vertex {
    let bed = sky_world::relief::surface(v.p[0].into(), v.p[2].into()) as f32;
    let depth = (v.p[1] - bed).max(0.);
    let shallow = Vec3::new(0.055, 0.085, 0.07);
    let deep = Vec3::new(0.008, 0.032, 0.045);
    let c = mix(shallow, deep, smooth(0.5, 14., depth));
    let up = if v.n[1] < 0. { [-v.n[0], -v.n[1], -v.n[2]] } else { v.n };
    v.n = if Vec3::from(up).is_finite() && Vec3::from(up).length_squared() > 0.5 { up } else { [0., 1., 0.] };
    v.paint = paint(c);
    v.part = 7.;
    v
}

#[derive(Default)]
struct Pages {
    slots: HashMap<(i32, i32, u32), usize>,
    meshes: Vec<(u32, Mesh)>,
}
impl Pages {
    fn absorb(&mut self, src: &Mesh) {
        // Detail tier per index range from the scenery batches (reach is the
        // draw distance: finite reaches are the optional finer tiers).
        let mut spans: Vec<(usize, usize, f32)> = src
            .scenery
            .iter()
            .map(|t| (t.far.start as usize, t.far.end as usize, t.reach))
            .collect();
        spans.sort_unstable_by_key(|s| s.0);
        let mut ranges = Vec::with_capacity(spans.len() + 2);
        let mut cursor = 0;
        for (a, b, reach) in spans {
            if a > cursor {
                ranges.push((cursor, a, f32::INFINITY));
            }
            if b > cursor {
                ranges.push((a.max(cursor), b, reach));
                cursor = b;
            }
        }
        if cursor < src.indices.len() {
            ranges.push((cursor, src.indices.len(), f32::INFINITY));
        }
        let mut remap = vec![(usize::MAX, 0u32); src.vertices.len()];
        for (a, b, reach) in ranges {
            if reach < MIN_REACH {
                continue;
            }
            for tri in src.indices[a..b].chunks_exact(3) {
                let tri: [u32; 3] = tri.try_into().unwrap();
                self.triangle(src, tri, &mut remap);
            }
        }
    }
    fn triangle(&mut self, src: &Mesh, tri: [u32; 3], remap: &mut [(usize, u32)]) {
        let first = &src.vertices[tri[0] as usize];
        if first.part == 2. {
            return;
        }
        let water = first.part == 7.;
        let (kind, cell) = if water { (0, WATER_CELL) } else { (1, CITY_CELL) };
        let mut corners = tri.map(|i| Vec3::from(src.vertices[i as usize].p));
        if is_ride(first.part) {
            corners = tri.map(|i| Vec3::from(ride(src.vertices[i as usize]).p));
        }
        if !corners.iter().all(|p| p.is_finite()) {
            return;
        }
        let face = (corners[1] - corners[0]).cross(corners[2] - corners[0]);
        if face.length_squared() < 1e-10 {
            return;
        }
        let face = face.normalize();
        let c = (corners[0] + corners[1] + corners[2]) / 3.;
        let key = ((c.x / cell).floor() as i32, (c.z / cell).floor() as i32, kind);
        let next = self.meshes.len();
        let slot = *self.slots.entry(key).or_insert(next);
        if slot == next {
            self.meshes.push((kind, Mesh::default()));
        }
        let m = &mut self.meshes[slot].1;
        for i in tri {
            let (s, at) = remap[i as usize];
            if s == slot {
                m.indices.push(at);
                continue;
            }
            let v = src.vertices[i as usize];
            let mut v = if water { finish_water(v) } else { finish_scenery(v) };
            // Kovik faces carry a placeholder normal (the WGSL derives it
            // from screen derivatives). Use the true face normal instead.
            let n = Vec3::from(v.n);
            if !water && (v.n == [0.6, -0.8, 0.] || !n.is_finite() || (n.length() - 1.).abs() > 0.02) {
                v.n = face.to_array();
            }
            let at = m.vertices.len() as u32;
            m.vertices.push(v);
            m.indices.push(at);
            if s == usize::MAX {
                remap[i as usize] = (slot, at);
            }
        }
    }
    /// Emit all pages; returns (area, triangle) ray candidates from buildings.
    /// City LOD: whole connected objects are kept largest first until the
    /// triangle budget is met, so small fixtures drop out without holes.
    fn emit(self, page: &mut impl FnMut(&Mesh, u32)) -> Vec<(f32, [Vec3; 3])> {
        let mut meshes = self.meshes;
        let threads = std::thread::available_parallelism().map_or(4, usize::from).clamp(2, 12);
        let per = meshes.len().div_ceil(threads).max(1);
        // (triangle -> component, component extents) per page.
        let parts: Vec<(Vec<u32>, Vec<(f32, u32)>)> = std::thread::scope(|s| {
            let jobs: Vec<_> = meshes
                .chunks(per)
                .map(|chunk| s.spawn(move || chunk.iter().map(|(k, m)| objects(*k, m)).collect::<Vec<_>>()))
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
        let mut sizes: Vec<(f32, u32)> = parts.iter().flat_map(|p| p.1.iter().copied()).collect();
        sizes.sort_unstable_by(|a, b| b.0.total_cmp(&a.0));
        // Objects below MIN_OBJECT report size 0 and always drop out.
        let mut cutoff = 0.;
        let mut sum = 0usize;
        for (size, tris) in sizes {
            sum += tris as usize;
            if size <= 0. || sum > CITY_TRIANGLES {
                cutoff = size;
                break;
            }
        }
        let mut rays = Vec::new();
        for ((kind, m), (labels, comps)) in meshes.drain(..).zip(parts) {
            if m.indices.is_empty() {
                continue;
            }
            let m = if kind == 1 {
                let mut keep = Mesh { vertices: m.vertices, ..Default::default() };
                for (t, tri) in m.indices.chunks_exact(3).enumerate() {
                    let l = labels[t];
                    if l != u32::MAX && comps[l as usize].0 > cutoff {
                        keep.indices.extend_from_slice(tri);
                    }
                }
                keep
            } else {
                m
            };
            if m.indices.is_empty() {
                continue;
            }
            let m = seal(weld(m));
            if kind == 1 {
                for tri in m.indices.chunks_exact(3) {
                    let tri: [u32; 3] = tri.try_into().unwrap();
                    let v = tri.map(|i| m.vertices[i as usize]);
                    if ribbon(&v[0]) || v[0].paint[3] == 28. {
                        continue;
                    }
                    let p = v.map(|v| Vec3::from(v.p));
                    let area = 0.5 * (p[1] - p[0]).cross(p[2] - p[0]).length();
                    if area > 2. {
                        rays.push((area, p));
                    }
                }
            }
            page(&m, kind);
        }
        rays
    }
}

// Connected objects by shared positions (1/64 m). Returns the component of
// each triangle and, per component, (bounding diagonal, triangle count).
// Land / water pages report no components and are always kept.
fn objects(kind: u32, m: &Mesh) -> (Vec<u32>, Vec<(f32, u32)>) {
    let tris = m.indices.len() / 3;
    if kind != 1 {
        return (vec![0; tris], vec![(f32::INFINITY, 0)]);
    }
    fn root(parent: &mut [u32], mut i: u32) -> u32 {
        while parent[i as usize] != i {
            let up = parent[parent[i as usize] as usize];
            parent[i as usize] = up;
            i = up;
        }
        i
    }
    let mut parent: Vec<u32> = (0..tris as u32).collect();
    let mut owner: HashMap<[i32; 3], u32> = HashMap::with_capacity(m.vertices.len());
    for (t, tri) in m.indices.chunks_exact(3).enumerate() {
        for &i in tri {
            let p = m.vertices[i as usize].p;
            let key = p.map(|c| (c * 64.).round() as i32);
            let other = *owner.entry(key).or_insert(t as u32);
            let (a, b) = (root(&mut parent, t as u32), root(&mut parent, other));
            if a != b {
                parent[a.max(b) as usize] = a.min(b);
            }
        }
    }
    let corners = |t: usize| [0, 1, 2].map(|k| Vec3::from(m.vertices[m.indices[3 * t + k] as usize].p));
    let mut label = vec![u32::MAX; tris];
    let mut boxes: Vec<(Vec3, Vec3, u32)> = Vec::new();
    let mut ids: HashMap<u32, u32> = HashMap::new();
    for t in 0..tris {
        let r = root(&mut parent, t as u32);
        let id = *ids.entry(r).or_insert_with(|| {
            boxes.push((Vec3::splat(f32::MAX), Vec3::splat(f32::MIN), 0));
            boxes.len() as u32 - 1
        });
        label[t] = id;
        let b = &mut boxes[id as usize];
        for q in corners(t) {
            b.0 = b.0.min(q);
            b.1 = b.1.max(q);
        }
    }
    let size: Vec<f32> = boxes.iter().map(|(lo, hi, _)| (*hi - *lo).length()).collect();
    for t in 0..tris {
        let id = label[t] as usize;
        let p = corners(t);
        // Micro detail (all edges short) and, on large objects, sliver trim
        // such as mullions and frames. They still link their object
        // together but are not drawn.
        let edge = (p[1] - p[0]).length_squared().max((p[2] - p[1]).length_squared()).max((p[0] - p[2]).length_squared());
        let area = 0.5 * (p[1] - p[0]).cross(p[2] - p[0]).length();
        if edge < MICRO_EDGE * MICRO_EDGE || (size[id] >= SLIVER_OBJECT && area < SLIVER_AREA) {
            label[t] = u32::MAX;
            continue;
        }
        boxes[id].2 += 1;
    }
    let comps: Vec<(f32, u32)> = boxes
        .into_iter()
        .zip(size)
        .map(|((_, _, n), d)| (if d < MIN_OBJECT { 0. } else { d }, n))
        .collect();
    (label, comps)
}

#[cfg(test)]
mod tests {
    /// Prints the GPU budget per kind. With APPLE_MAP=<file.png> also
    /// writes a 2048 px plan view of the emitted paint for a visual check.
    #[test]
    #[ignore = "full world build, run --release -- --ignored --nocapture"]
    fn apple_world_budget() {
        const PX: usize = 2048;
        let t = std::time::Instant::now();
        let mut stats = [(0usize, 0usize, 0usize); 3];
        let mut rays = 0usize;
        let mut bad = 0usize;
        let mut plan = vec![[0f32; 4]; PX * PX];
        super::build(
            |m, kind| {
                let s = &mut stats[kind as usize];
                s.0 += 1;
                s.1 += m.vertices.len();
                s.2 += m.indices.len();
                assert_eq!(m.scenery.len(), 1);
                assert!(m.indices.iter().all(|&i| (i as usize) < m.vertices.len()));
                for tri in m.indices.chunks_exact(3) {
                    let v = [0, 1, 2].map(|k| m.vertices[tri[k] as usize]);
                    if !v.iter().all(|v| v.p.iter().chain(&v.n).chain(&v.paint).all(|c| c.is_finite())) {
                        bad += 1;
                        continue;
                    }
                    let c = v[0];
                    let (x, z) = ((c.p[0] / super::SPAN + 1.) * 0.5, (c.p[2] / super::SPAN + 1.) * 0.5);
                    if !(0. ..1.).contains(&x) || !(0. ..1.).contains(&z) {
                        continue;
                    }
                    let cell = &mut plan[(z * PX as f32) as usize * PX + (x * PX as f32) as usize];
                    if c.p[1] >= cell[3] || kind > 0 {
                        let light = 0.35 + 0.65 * glam::Vec3::from(c.n).dot(glam::Vec3::new(0.4, 0.8, -0.3).normalize()).max(0.);
                        *cell = [c.paint[0] * light, c.paint[1] * light, c.paint[2] * light, c.p[1]];
                    }
                }
            },
            |_| rays += 1,
        );
        let elapsed = t.elapsed();
        let mut total = 0;
        for (k, (pages, v, i)) in stats.iter().enumerate() {
            let bytes = v * 44 + i * 4;
            total += bytes;
            eprintln!("kind {k}: {pages} pages, {v} vertices, {} triangles, {:.1} MB", i / 3, bytes as f64 / 1e6);
        }
        eprintln!("total {:.1} MB, ray triangles {}, {elapsed:?}", total as f64 / 1e6, rays / 3);
        if let Some(path) = std::env::var_os("APPLE_MAP") {
            let srgb = |c: f32| (255. * c.clamp(0., 1.).powf(1. / 2.2)) as u8;
            let rgb: Vec<u8> = plan
                .iter()
                .flat_map(|c| if c[3] == 0. && c[0] == 0. { [8, 30, 48] } else { [srgb(c[0]), srgb(c[1]), srgb(c[2])] })
                .collect();
            let mut e = png::Encoder::new(std::fs::File::create(path).unwrap(), PX as u32, PX as u32);
            e.set_color(png::ColorType::Rgb);
            e.write_header().unwrap().write_image_data(&rgb).unwrap();
        }
        assert_eq!(bad, 0);
        assert_eq!(rays % 3, 0);
        assert!(rays / 3 < 400_000);
        assert!(total < 500_000_000);
    }
}
