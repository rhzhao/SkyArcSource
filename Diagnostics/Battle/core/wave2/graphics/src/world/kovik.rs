//! One compiled city for flight and Studio. Decode faces directly into the
//! survey mesh so we never hold an uncompressed second copy of the city.
use super::{reflection, Mesh, Vec3, Vertex};
use bytemuck::Pod;
use flate2::read::ZlibDecoder;
use std::io::{BufRead, BufReader, Read};

macro_rules! asset {
    ($name:literal) => {
        include_bytes!(concat!("../../../maps/02-Kovik-v5/", $name))
    };
}
struct Pack<'a>(BufReader<ZlibDecoder<&'a [u8]>>);
impl<'a> Pack<'a> {
    fn open(b: &'a [u8]) -> Self {
        Self(BufReader::with_capacity(65536, ZlibDecoder::new(b)))
    }
    fn next<T: Pod>(&mut self) -> T {
        let mut v = T::zeroed();
        self.0.read_exact(bytemuck::bytes_of_mut(&mut v)).unwrap();
        v
    }
    fn append<T: Pod>(&mut self, dst: &mut Vec<T>) {
        let n = self.next::<u32>() as usize;
        let start = dst.len();
        dst.resize(start + n, T::zeroed());
        self.0
            .read_exact(bytemuck::cast_slice_mut(&mut dst[start..]))
            .unwrap();
    }
    fn slab<T: Pod>(&mut self) -> Vec<T> {
        let mut v = vec![];
        self.append(&mut v);
        v
    }
    fn done(&mut self) -> bool {
        self.0.fill_buf().unwrap().is_empty()
    }
}
pub(super) fn port_clear(x: f32, z: f32) -> bool {
    if (560. ..1360.).contains(&x) && (-3880. ..-2680.).contains(&z) {
        const PORT: &[u8; 30000] = include_bytes!("../../assets/atlas154/port.bin");
        let cell = (z + 3880.) as usize / 2 * 400 + (x - 560.) as usize / 2;
        return PORT[cell/8] & (1 << (cell%8)) != 0;
    }
    false
}
fn tree(m: &mut Mesh, mut v: Vertex, instance: bool) {
    let root = Vec3::from(v.p);
    if m.atlas.is_some() && port_clear(root.x, root.z) { return; }
    let [h, r, tone] = v.n;
    if instance {
        let [day, dusk, _, _] = m.bake.mask(root + Vec3::Y * h * 0.64);
        v.paint[3] = (day * 255.).round() + 0.5 * dusk;
        m.street_trees.push(v);
    } else {
        m.block(
            root,
            Vec3::new(0.28, h * 0.52, 0.28),
            [0.08, 0.06, 0.035, 0.],
            3.51,
        );
        m.block(
            root + Vec3::Y * h * 0.31,
            Vec3::new(r * 1.45, h * 0.69, r * 1.45),
            [0.08 * tone, 0.16 * tone, 0.043 * tone, 0.],
            3.51,
        );
    }
}
pub(super) fn populate(m: &mut Mesh, instance: bool) {
    let mut region = Pack::open(asset!("surrounds.z"));
    append_region(m, instance, &mut region);
    assert!(region.done());
    append_city(m, instance, asset!("city.z"), None, None);
}

fn append_region(m: &mut Mesh, instance: bool, region: &mut Pack) {
    let offset = m.vertices.len() as u32;
    let first = m.indices.len();
    region.append(&mut m.vertices);
    region.append(&mut m.indices);
    for i in &mut m.indices[first..] {
        *i += offset;
    }
    m.shells
        .extend(region.slab().into_iter().map(reflection::import));
    m.screens
        .extend(region.slab().into_iter().map(reflection::import));
    m.lamps
        .extend(region.slab().into_iter().map(glam::Vec4::from_array));
    for v in region.slab() {
        tree(m, v, instance)
    }
}

// Decode in bounded batches. All faces of one primitive stay together and
// the original world-space culling grid is rebuilt for each upload.
// `tags` names the building of every vertex. No two faces share a vertex and
// cluster() only reorders the indices, so the tags survive it.
fn flush(batch: &mut Mesh, tags: &mut Vec<u32>, emit: &mut dyn FnMut(Mesh, Vec<u32>)) {
    if batch.indices.is_empty() {
        return;
    }
    let mut page = std::mem::take(batch);
    let tags = std::mem::take(tags);
    page.cluster(0);
    page.casters = 0..page.indices.len() as u32;
    let ids = if tags.is_empty() {
        vec![]
    } else {
        assert_eq!(tags.len(), page.vertices.len());
        page.indices
            .chunks_exact(3)
            .map(|t| tags[t[0] as usize])
            .collect()
    };
    emit(page, ids);
}

fn append_city(
    scene: &mut Mesh,
    instance: bool,
    bytes: &[u8],
    owners: Option<&PackOwners>,
    mut emit: Option<&mut dyn FnMut(Mesh, Vec<u32>)>,
) {
    let mut city = Pack::open(bytes);
    assert_eq!(&city.next::<[u8; 8]>(), b"KOVIK005");
    let [faces, nv, ni] = city.next::<[u32; 3]>();
    let mut face_owner = owners.map(|o| {
        assert_eq!(o.faces, faces, "owners.bin was built from other packs");
        o.runs
            .iter()
            .flat_map(|&[n, id]| std::iter::repeat(id).take(n as usize))
    });
    let mut batch = Mesh::default();
    let mut tags = vec![];
    let mut counts = (0, 0);
    #[cfg(test)]
    let clay = std::env::var_os("ATLAS_CLAY").is_some();
    for _ in 0..faces {
        let m = if let Some(push) = emit.as_deref_mut() {
            if batch.vertices.len() >= 1_000_000 {
                flush(&mut batch, &mut tags, push);
            }
            &mut batch
        } else {
            &mut *scene
        };
        let [n, detail, k, r, g, b] = city.next::<[u8; 6]>();
        let mut q = [[0f32; 3]; 4];
        let points = &mut q[..n as usize];
        city.0.read_exact(bytemuck::cast_slice_mut(points)).unwrap();
        assert!((3..=4).contains(&n) && detail <= 3);
        if let Some(ids) = &mut face_owner {
            tags.extend(std::iter::repeat(ids.next().unwrap()).take(n as usize));
        }
        counts.0 += u32::from(n);
        counts.1 += (u32::from(n) - 2) * 3;
        let ribbon = (24..=27).contains(&k);
        #[cfg(test)]
        let (k, r, g, b) = if clay && !ribbon {
            (0, 184, 184, 184)
        } else {
            (k, r, g, b)
        };
        let [s, t, w] = if ribbon {
            city.next::<[f32; 3]>()
        } else {
            [0.; 3]
        };
        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];
        let i = m.vertices.len() as u32;
        // Window courses use a world-space tangent. Pixel derivatives of
        // the view-relative position jitter too much on distant façades.
        let mut normal = [0.6, -0.8, 0.];
        if (54..=60).contains(&k) {
            let a = Vec3::from(points[0]);
            let ab = Vec3::from(points[1]) - a;
            let ac = Vec3::from(points[2]) - a;
            if let Some(unit) = ab.cross(ac).try_normalize() {
                normal = unit.to_array();
            }
        }
        for (j, &p) in points.iter().enumerate() {
            let paint = if ribbon {
                [[s, s, t, t][j], [-0.5, 0.5, 0.5, -0.5][j] * w, w, k as f32]
            } else {
                [r, g, b, k as f32]
            };
            m.vertices.push(Vertex {
                p,
                n: normal,
                paint,
                part,
            });
        }
        m.indices.extend([i, i + 1, i + 2]);
        if n == 4 {
            m.indices.extend([i, i + 2, i + 3]);
        }
    }
    assert_eq!(counts, (nv, ni));
    if let Some(push) = emit {
        flush(&mut batch, &mut tags, push);
    }
    let m = scene;
    m.shells
        .extend(city.slab().into_iter().map(reflection::import));
    m.lamps
        .extend(city.slab().into_iter().map(glam::Vec4::from_array));
    for [x, y, z, h, r, tone, kind, angle, variant] in city.slab::<[f32; 9]>() {
        tree(
            m,
            Vertex {
                p: [x, y, z],
                n: [h, r, tone],
                paint: [kind, angle, variant, 0.],
                part: 2.,
            },
            instance,
        )
    }
    assert!(city.done());
}

pub(crate) fn beacon_data() -> &'static [u8] {
    asset!("beacons.bin")
}
pub(super) fn paving(grid: &mut [[f32; 4]]) {
    for row in asset!("paving.bin").chunks_exact(12) {
        let [i, a, b]: [u32; 3] = bytemuck::pod_read_unaligned(row);
        grid[i as usize][2..].copy_from_slice(&[a as f32, b as f32]);
    }
}
/// Only replace the selected subcells of the 143 pavement mask. A single
/// cell may straddle two districts or the edge of a path.
pub(super) fn replace_paving(grid: &mut [[f32; 4]], mask: u8) {
    if mask == 0 {
        return;
    }
    let mut next = vec![[0.; 4]; grid.len()];
    paving(&mut next);
    for (i, (cell, new)) in grid.iter_mut().zip(next).enumerate() {
        let x = (i % 128) as f32 * 64. - 2048.;
        let z = (i / 128) as f32 * 64. - 7168.;
        if !(-512. ..4608.).contains(&x) || !(-5632. ..-512.).contains(&z) {
            continue;
        }
        for j in 0..36 {
            let u = x + ((j % 6) as f32 + 0.5) * 64. / 6.;
            let v = z + ((j / 6) as f32 + 0.5) * 64. / 6.;
            let Some(soil_index) = atlas_cell(u, v) else {
                continue;
            };
            let zone = zone(u, v) & mask;
            let grass = mask == 127 && atlas_soil()[soil_index / 8] & (1 << (soil_index % 8)) != 0;
            let at_bridge = (1728. ..1840.).contains(&u) && (-2648. ..-2372.).contains(&v);
            if zone == 0 && !grass && !(mask == 127 && at_bridge) {
                continue;
            }
            let k = 2 + j / 18;
            let bit = 1u32 << (j % 18);
            // The fused districts now author their own ramps and curbs.
            // Never restore a rasterized square over a hand-built landing.
            let next = if grass || zone & 12 != 0 || (mask == 127 && (zone != 0 || at_bridge)) {
                0
            } else {
                new[k] as u32
            };
            cell[k] = ((cell[k] as u32 & !bit) | (next & bit)) as f32;
        }
    }
}
pub(super) fn cleared(x: f32, z: f32) -> bool {
    if !(512. ..4608.).contains(&x) || !(-5632. ..-512.).contains(&z) {
        return false;
    }
    let bit = (z.floor() as i32 + 5632) as usize / 8 * 512 + (x.floor() as i32 - 512) as usize / 8;
    asset!("canopy.bin")[bit / 8] & (1 << (bit % 8)) != 0
}
pub(crate) fn traffic(roads: &mut [Vec<Vec3>]) {
    let mut pack = Pack::open(asset!("routes.z"));
    let mut paths = Vec::new();
    while !pack.done() {
        let line: Vec<Vec3> = pack.slab().into_iter().map(Vec3::from_array).collect();
        paths.push(line);
    }
    let mut next = 0;
    for (id, path) in roads.iter_mut().enumerate() {
        if matches!(id, 113 | 114 | 134) {
            path.clear();
            continue;
        }
        if path
            .iter()
            .any(|p| (510. ..4600.).contains(&p.x) && (-5568. ..-672.).contains(&p.z))
        {
            path.clone_from(&paths[next % paths.len()]);
            next += 1;
        }
    }
}

// Match the lower-left/upper-right triangle split of sky_world::kovik::stage.
// Water extends under each dry bank. Restrict the batches to 256 m sectors.
pub(super) fn water(m: &mut Mesh) {
    use sky_world::kovik::{stage, H, W, X, Z};
    let first = m.vertices.len();
    let mut ids = vec![u32::MAX; W * H];
    let levels: Vec<_> = (0..W * H)
        .map(|i| {
            let x = (i % W * 16) as f32 + X as f32;
            let z = (i / W * 16) as f32 + Z as f32;
            stage(x as f64, z as f64)
                .filter(|y| m.atlas.is_none_or(|mask| mask & 8 != 0) || (*y - 19.6).abs() > 0.001)
                .map(|y| Vec3::new(x, y as f32, z))
        })
        .collect();
    for row in (0..H - 1).step_by(16) {
        for column in (0..W - 1).step_by(16) {
            let start = m.indices.len();
            for j in row..(row + 16).min(H - 1) {
                for k in column..(column + 16).min(W - 1) {
                    let a = j * W + k;
                    let corners = [a, a + 1, a + W, a + W + 1];
                    if corners.iter().all(|&i| {
                        levels[i].map_or(true, |p| {
                            p.y <= 0. || sky_world::relief::post(p.x, p.z) > p.y + 0.4
                        })
                    }) {
                        continue;
                    }
                    for idx in [[a, a + W, a + 1], [a + 1, a + W, a + W + 1]] {
                        if idx.iter().any(|&i| levels[i].is_none()) {
                            continue;
                        }
                        // Share the graded surface normal across sector boundaries.
                        let [u, v, w] = idx.map(|i| levels[i].unwrap());
                        let face = (v - u).cross(w - u);
                        for i in idx {
                            if ids[i] == u32::MAX {
                                let p = levels[i].unwrap();
                                let river =
                                    (p.y - 19.6).abs() > 0.001 && (p.y - 20.8).abs() > 0.001;
                                let paint = if (3150. ..3420.).contains(&p.x)
                                    && (-5260. ..-4816.).contains(&p.z)
                                    && p.y > 20.51
                                {
                                    let fall = ((p.z + 5032.) / 32.).clamp(0., 1.)
                                        * ((-4890. - p.z) / 54.).clamp(0., 1.);
                                    [1., 0.35 + fall * 2.65, 2.03, 1. + fall * 0.66]
                                } else if river {
                                    [0.32, 0., std::f32::consts::PI, 0.]
                                } else {
                                    [0.; 4]
                                };
                                ids[i] = m.vertices.len() as u32;
                                m.vertices.push(Vertex {
                                    p: p.to_array(),
                                    n: [0.; 3],
                                    paint,
                                    part: 7.,
                                });
                            }
                            let vertex = &mut m.vertices[ids[i] as usize];
                            vertex.n = (Vec3::from(vertex.n) + face).to_array();
                            m.indices.push(ids[i]);
                        }
                    }
                }
            }
            m.sector(start, None, 0.);
        }
    }
    for vertex in &mut m.vertices[first..] {
        vertex.n = Vec3::from(vertex.n).normalize_or(Vec3::Y).to_array();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn city_stream_has_facades_transport_and_valid_instance_data() {
        let mut m = Mesh {
            bake: super::super::lighting::Bake::Night,
            ..Mesh::default()
        };
        populate(&mut m, true);
        let mut materials = [0_u32; 7];
        for v in &m.vertices {
            assert!(Vec3::from(v.p).is_finite());
            if !(3.5..3.54).contains(&v.part) || !(54.0..=60.0).contains(&v.paint[3]) {
                continue;
            }
            let i = v.paint[3] as usize - 54;
            materials[i] += 1;
            assert!(Vec3::from(v.n).is_normalized());
        }
        assert!(materials.into_iter().all(|n| n > 0), "{materials:?}");
        assert!(m.indices.iter().all(|&i| (i as usize) < m.vertices.len()));
        assert!(m.shells.len() > 3500);
        assert!(m.lamps.len() > 2000);
        assert!(m.lamps.iter().all(|v| (3.5..7.0).contains(&(v.y - v.w))));
        assert!(m.street_trees.len() > 5800);
        assert!(m.street_trees.iter().all(|v| v.part == 2.));
        assert_eq!(asset!("canopy.bin").len(), 512 * 640 / 8);
        assert_eq!(beacon_data().len() % 16, 0);
        assert!(cleared(1779., -2359.));
        assert!(!cleared(24500., -2100.));
        let mut cells = vec![[0.; 4]; 128 * 128];
        paving(&mut cells);
        assert!(cells.iter().any(|c| c[2] > 0.));
        assert!(cells.iter().all(|c| c[2] < 262144. && c[3] < 262144.));
    }

    #[test]
    fn both_lakes_and_the_river_have_rendered_water_at_contact_level() {
        let mut m = Mesh::default();
        water(&mut m);
        assert!(m
            .vertices
            .iter()
            .all(|v| v.n[1] > 0. && Vec3::from(v.n).is_normalized()));
        assert!(m.vertices.iter().any(|v| v.n[1] < 0.9999));
        for (x, z) in [(2464., -3328.), (1952., -1728.), (1600., -2480.)] {
            let stage = sky_world::water(x, z);
            let vertex = m
                .vertices
                .iter()
                .find(|v| v.p[0] == x as f32 && v.p[2] == z as f32)
                .unwrap();
            assert_eq!(vertex.part, 7.);
            assert!((vertex.p[1] as f64 - stage).abs() < 0.001);
        }
        assert!(m.indices.chunks_exact(3).all(|t| {
            let at = |j: usize| Vec3::from(m.vertices[t[j] as usize].p);
            (at(1) - at(0)).cross(at(2) - at(0)).y > 0.
        }));
    }
}

macro_rules! atlas {
    ($name:literal) => {
        include_bytes!(concat!("../../assets/atlas148/", $name))
    };
}
fn atlas_soil() -> &'static [u8; 1280 * 1280 / 8] {
    atlas!("soil.bin")
}
// Quantize before translating. In f32, -512.00006 + 5632 rounds up
// to 5120, putting a moving vehicle in row 1280 beyond the last cell.
#[inline]
fn atlas_cell(x: f32, z: f32) -> Option<usize> {
    if !(-512. ..4608.).contains(&x) || !(-5632. ..-512.).contains(&z) {
        return None;
    }
    let row = (z.floor() as i32 + 5632) as usize / 4;
    let col = (x.floor() as i32 + 512) as usize / 4;
    Some(row * 1280 + col)
}

pub(crate) fn zone(x: f32, z: f32) -> u8 {
    let zones: &[u8; 1280 * 1280] = include_bytes!("../../assets/atlas152/zones.bin");
    atlas_cell(x, z).map_or(0, |i| zones[i])
}

#[test]
fn fractional_positions_on_the_south_edge_stay_in_the_last_row() {
    let south = f32::from_bits((-512_f32).to_bits() + 1);
    let east = f32::from_bits(4608_f32.to_bits() - 1);
    assert_eq!(south + 5632., 5120.); // formerly an out-of-bounds row
    assert_eq!(atlas_cell(east, south), Some(1280 * 1280 - 1));
    assert_eq!(atlas_cell(-512., -5632.), Some(0));
    for i in 0..=1280 {
        let boundary = -5632.0 + (i * 4) as f32;
        let below = f32::from_bits(boundary.to_bits() + 1);
        let prev = if i == 0 { None } else { Some((i - 1) * 1280) };
        assert_eq!(atlas_cell(-512., below), prev);
        assert_eq!(atlas_cell(-512., boundary), (i < 1280).then_some(i * 1280));
    }
    for (x, z) in [
        (4608., south),
        (0., -512.),
        (f32::NAN, south),
        (east, f32::INFINITY),
    ] {
        assert!(atlas_cell(x, z).is_none());
        assert_eq!(zone(x, z), 0);
    }
    assert_eq!(zone(east, south), zone(4607., -513.));
    assert_eq!(cleared(east, south), cleared(4607., -513.));
}

pub(super) fn components(m: &mut Mesh, instance: bool) {
    // The fused packet excludes every superseded 143 site, including shared sites.
    let mut pack = Pack::open(include_bytes!("../../assets/atlas152/fused.z"));
    append_region(m, instance, &mut pack);
    pack.append(&mut m.lights);
    assert!(pack.done());
}

// Keep metadata on the base mesh so that all districts share one reflection
// grid, beacon list and tree canopy. Only the draw buffers are segmented.
pub(crate) fn districts(m: &mut Mesh, mut emit: impl FnMut(Mesh)) {
    let mut emit = |page: Mesh, _: Vec<u32>| emit(page);
    #[cfg(test)]
    if let Some(path) = std::env::var_os("ATLAS_REFERENCE") {
        append_city(m, true, &std::fs::read(path).unwrap(), None, Some(&mut emit));
        return;
    }
    // A test build can read staged packets without linking another copy
    // for every camera or iteration. Release builds always embed the map.
    #[cfg(test)]
    if let Some(path) = std::env::var_os("ATLAS_DISTRICTS") {
        let path = std::path::PathBuf::from(path);
        for i in 1..=7 {
            let bytes = std::fs::read(path.join(format!("{i:02}.z"))).unwrap();
            append_city(m, true, &bytes, None, Some(&mut emit));
            let lights = std::fs::read(path.join(format!("{i:02}.lights"))).unwrap();
            assert_eq!(lights.len() % 16, 0);
            m.lights.extend(
                lights
                    .chunks_exact(16)
                    .map(bytemuck::pod_read_unaligned::<[f32; 4]>),
            );
        }
        return;
    }
    for (bytes, lights) in layers() {
        append_city(m, true, bytes, None, Some(&mut emit));
        for light in lights.chunks_exact(16) {
            m.lights.push(bytemuck::pod_read_unaligned(light));
        }
    }
}

// Registry owners follow this order, see PACKS in registry237.py.
fn layers() -> [(&'static [u8], &'static [u8]); 8] {
    macro_rules! district {
        ($dir:literal, $n:literal) => {
            (
                include_bytes!(concat!("../../assets/", $dir, "/", $n, ".z")),
                include_bytes!(concat!("../../assets/", $dir, "/", $n, ".lights")),
            )
        };
    }
    [
        district!("atlas150", "01"),
        district!("atlas150", "02"),
        district!("atlas152", "03"),
        district!("atlas152", "04"),
        district!("atlas150", "05"),
        district!("atlas152", "06"),
        district!("atlas150", "07"),
        district!("atlas154", "08"),
    ]
}

/// The building of every reflection box, lamp and beacon in Mesh::shells, lamps and
/// lights, in the same order and of the same length. 0 belongs to no building.
#[derive(Default)]
#[allow(dead_code)] // read by gpu/demolition.rs
pub(crate) struct CityOwners {
    pub shells: Vec<u32>,
    pub lamps: Vec<u32>,
    pub lights: Vec<u32>,
}

/// One section of owners.bin. Faces are runs of (count, id) in drawing order.
struct PackOwners {
    faces: u32,
    runs: Vec<[u32; 2]>,
    shells: Vec<u32>,
    lamps: Vec<u32>,
    lights: Vec<u32>,
}
#[allow(dead_code)]
fn owners() -> [PackOwners; 8] {
    let mut pack = Pack::open(sky_world::battle::registry::OWNERS);
    assert_eq!(&pack.next::<[u8; 8]>(), b"OWNER237");
    let all = std::array::from_fn(|_| {
        let [faces, runs, shells, lamps, lights] = pack.next::<[u32; 5]>();
        let runs: Vec<[u32; 2]> = (0..runs).map(|_| pack.next::<[u32; 2]>()).collect();
        assert_eq!(runs.iter().map(|r| r[0]).sum::<u32>(), faces);
        let mut ids = |n: u32| -> Vec<u32> { (0..n).map(|_| pack.next::<u32>()).collect() };
        PackOwners {
            faces,
            runs,
            shells: ids(shells),
            lamps: ids(lamps),
            lights: ids(lights),
        }
    });
    assert!(pack.done());
    all
}

/// districts() for a city that can be demolished. Emits the same pages, each with one
/// building ID per triangle of its final index order, 0 for streets and gardens.
/// Landmarks that never fall are named too. Hide only what has Ward.collapse > 0.
#[allow(dead_code)] // called by the Dev renderer only
pub(crate) fn battle_districts(
    m: &mut Mesh,
    mut emit: impl FnMut(Mesh, Vec<u32>),
) -> CityOwners {
    // The base map and airfield come first and belong to nobody.
    let mut city = CityOwners {
        shells: vec![0; m.shells.len()],
        lamps: vec![0; m.lamps.len()],
        lights: vec![0; m.lights.len()],
    };
    for ((bytes, lights), pack) in layers().into_iter().zip(owners()) {
        append_city(m, true, bytes, Some(&pack), Some(&mut emit));
        for light in lights.chunks_exact(16) {
            m.lights.push(bytemuck::pod_read_unaligned(light));
        }
        city.shells.extend(pack.shells);
        city.lamps.extend(pack.lamps);
        city.lights.extend(pack.lights);
        assert_eq!(city.shells.len(), m.shells.len());
        assert_eq!(city.lamps.len(), m.lamps.len());
        assert_eq!(city.lights.len(), m.lights.len());
    }
    city
}

#[cfg(all(test, not(feature = "survey143")))]
#[test]
fn battle_pages_name_the_building_of_every_triangle() {
    use std::collections::HashMap;
    // Not the environment overrides of districts(), owners.bin fits the shipped packs.
    let night = || Mesh {
        bake: super::lighting::Bake::Night,
        ..Mesh::default()
    };
    let mut m = night();
    m.shells.push(reflection::import([1.; 12]));
    m.lamps.push(glam::Vec4::ONE);
    m.lights.push([1.; 4]);
    let mut found = HashMap::<u32, (usize, Vec3, Vec3)>::new();
    let mut pages = vec![];
    let city = battle_districts(&mut m, |page, ids| {
        assert_eq!(ids.len(), page.indices.len() / 3);
        for (t, &id) in page.indices.chunks_exact(3).zip(&ids) {
            let e = found
                .entry(id)
                .or_insert((0, Vec3::INFINITY, Vec3::NEG_INFINITY));
            e.0 += 1;
            for &i in t {
                let p = Vec3::from(page.vertices[i as usize].p);
                (e.1, e.2) = (e.1.min(p), e.2.max(p));
            }
        }
        pages.push((page.vertices.len(), page.indices.len()));
    });
    assert_eq!([city.shells[0], city.lamps[0], city.lights[0]], [0; 3]);
    for b in sky_world::battle::buildings() {
        let (n, lo, hi) = found[&b.id];
        let reach = b.half.x.hypot(b.half.z) + 10.;
        assert!(n > 0 && lo.x > b.center.x - reach && hi.x < b.center.x + reach, "{}", b.id);
        assert!(lo.z > b.center.z - reach && hi.z < b.center.z + reach, "{}", b.id);
    }
    // The two samples of the demonstration, counted offline from the packs.
    assert_eq!([found[&29].0, found[&74].0], [5270, 45800]);
    for (id, n) in [(29, 1), (74, 2)] {
        let own = |v: &[u32]| v.iter().filter(|&&k| k == id).count();
        assert_eq!(own(&city.shells), n);
        let b = sky_world::battle::buildings().iter().find(|b| b.id == id).unwrap();
        for (s, _) in m.shells.iter().zip(&city.shells).filter(|(_, &k)| k == id) {
            assert!((s.center - b.center).length() < b.half.length());
        }
    }
    let beacon = city.lights.iter().position(|&k| k == 74).unwrap();
    assert!((m.lights[beacon][0] - 2226.99).abs() < 0.1);
    // The plain path must still draw exactly the same city.
    if std::env::var_os("ATLAS_REFERENCE").is_none() && std::env::var_os("ATLAS_DISTRICTS").is_none() {
        let mut plain = night();
        let mut sizes = vec![];
        districts(&mut plain, |p| sizes.push((p.vertices.len(), p.indices.len())));
        assert_eq!(sizes, pages);
        assert_eq!(plain.shells.len() + 1, m.shells.len());
    }
}

#[cfg(test)]
#[test]
fn atlas_zones_and_lake_are_independent() {
    for (i, (x, z)) in [
        (870., -3200.),
        (1155., -4100.),
        (1840., -3540.),
        (2440., -3218.),
        (2150., -2630.),
        (1540., -2830.),
        (500., -2225.),
    ]
    .into_iter()
    .enumerate()
    {
        assert_eq!(zone(x, z), 1 << i);
    }
    let mut dry = Mesh {
        atlas: Some(119),
        ..Default::default()
    };
    let mut wet = Mesh {
        atlas: Some(8),
        ..Default::default()
    };
    water(&mut dry);
    water(&mut wet);
    assert!(wet.indices.len() > dry.indices.len());
    assert!(wet.vertices.iter().any(|v| (v.p[1] - 19.6).abs() < 0.001));
    assert!(!dry.vertices.iter().any(|v| (v.p[1] - 19.6).abs() < 0.001));
    for level in [20.8, sky_world::water(1600., -2480.) as f32] {
        let at = |m: &Mesh| {
            m.vertices
                .iter()
                .filter(|v| (v.p[1] - level).abs() < 0.001)
                .count()
        };
        assert!(at(&dry) > 0);
        assert_eq!(at(&dry), at(&wet));
    }
    let mut grid = vec![[2., 3., 262143., 262143.]; 128 * 128];
    let base = grid.clone();
    replace_paving(&mut grid, 0);
    assert_eq!(grid, base);
    replace_paving(&mut grid, 8);
    assert!(grid.iter().zip(base).any(|(a, b)| *a != b));
    assert!(grid.iter().all(|a| a[..2] == [2., 3.]));
}
