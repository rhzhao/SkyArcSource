//! The Web 0.7.4 survey is an authoring input, not a run-time dependency.
//! district.mjs clips the original curved streets once and packs instanced
//! buildings as shared templates. No scene graph or per-object draw calls.
use super::{Mesh, Vec3, Vertex};
use flate2::read::ZlibDecoder;
use glam::Mat3;
use std::io::{BufReader, Read};

mod commons;
mod river;
pub(super) mod infill;
pub(super) mod studio06;

/// Removed plots and kit houses are matched by their catalogue
/// centre, printed to 0.01 m in studio06-sites.csv.
pub(super) fn razed_site(list: &[[f32; 2]], x: f32, z: f32) -> bool {
    list.iter()
        .any(|p| (p[0] - x).abs() < 0.006 && (p[1] - z).abs() < 0.006)
}

// The fourth channel is a float. Keep the integer material and use exact
// binary fractions to identify ordinary windows, including distant shells.
pub(super) const ORDINARY: f32 = 0.25;
const LOW_GLARE: f32 = 0.375;

pub(crate) fn beacon_data() -> &'static [u8] {
    static BEACONS: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
    BEACONS.get_or_init(|| {
        include_bytes!("../../assets/obstruction.bin")
            .chunks_exact(16)
            .enumerate()
            .filter(|(i, _)| {
                infill::LIGHTS.binary_search(&(*i as u32)).is_err()
                    && studio06::LIGHTS.binary_search(&(*i as u32)).is_err()
            })
            .flat_map(|(_, row)| row.iter().copied())
            .collect()
    })
}

// Reuse the existing level foundations for small paved squares with
// planted borders and seats. All furniture follows the original lot axes.
fn pocket_square(mesh: &mut Mesh, origin: Vec3, basis: Mat3, instanced_trees: bool) {
    let x = basis.x_axis.normalize();
    let z = basis.z_axis.normalize();
    let a = basis.x_axis.length() * 0.5;
    let b = basis.z_axis.length() * 0.5;
    let deck = origin + 0.5 * basis.y_axis;
    let start = mesh.vertices.len();
    let seed = origin.x.to_bits().wrapping_mul(2654435761) ^ origin.z.to_bits().rotate_left(11);
    // Break up neighbouring parks with a central lawn, offset terraces,
    // twin long beds or four small gardens. Leave the pavement perimeter free.
    let style = if a > b * 1.48 { 1 } else { (seed >> 6) % 4 };
    let flip = if seed & 1 == 0 { -1. } else { 1. };
    let mut planted = false;
    for side in [-1., 1.] {
        for end in [-1., 1.] {
            let (u, v, width, depth) = match style {
                0 => (side * 0.52, end * 0.55, 0.59, 0.49),
                1 if side > 0. => (0., end * 0.53, 1.58, 0.55),
                2 if end > 0. => (side * 0.49, side * flip * 0.21, 0.71, 1.06),
                3 if side > 0. && end > 0. => (flip * 0.08, 0., 1.38, 1.32),
                _ => continue,
            };
            let (u, v, w, d) = (a * u, b * v, a * width, b * depth);
            if instanced_trees && !planted && style != 0 {
                let p = deck + u * x + v * z + Vec3::Y * 0.62;
                if !sky_world::plan::on_plot(p.x, p.z) && !sky_world::plan::on_lane(p.x, p.z) {
                    let h = 6.8 + (seed % 9) as f32 * 0.64;
                    let radius = (0.33 * w.min(d)).min(h * 0.37);
                    let kind = [7., 12., 15., 20., 22.][(seed as usize >> 4) % 5];
                    let [day, dusk, _, _] = mesh.bake.mask(p + Vec3::Y * (h * 0.64));
                    mesh.street_trees.push(Vertex {
                        p: p.to_array(),
                        n: [h, radius, 0.7],
                        paint: [kind, 0., 0.93, (day * 255.).round() + 0.5 * dusk],
                        part: 2.,
                    });
                    planted = true;
                }
            }
            for (dx, h, dz, w, t, d, c) in [
                (0., 0.22, 0., w, 0.44, d, [0.39, 0.34, 0.29, 46.]),
                (
                    0.,
                    0.55,
                    0.,
                    w - 0.42,
                    0.28,
                    d - 0.42,
                    [0.07, 0.16, 0.044, 0.],
                ),
                (
                    0.,
                    0.23,
                    -end * (d * 0.5 + 0.36),
                    (w * 0.62).min(5.2),
                    0.46,
                    0.66,
                    [0.3, 0.15, 0.076, 0.],
                ),
                (
                    side * w * 0.28,
                    0.98,
                    0.,
                    w * 0.26,
                    0.75,
                    d * 0.67,
                    [0.036, 0.094, 0.041, 0.],
                ),
            ] {
                super::expansion::trim(mesh, Vec3::new(u + dx, h, v + dz), Vec3::new(w, t, d), c);
            }
        }
    }
    for vertex in &mut mesh.vertices[start..] {
        let [u, h, v] = vertex.p;
        vertex.p = (deck + u * x + h * Vec3::Y + v * z).to_array();
        vertex.part = 3.52;
    }
}

// The garden follows each surveyed parcel, retaining the paths across
// the original street network. The pedestrian axis runs between two groves.
fn central_garden(m: &mut Mesh, origin: Vec3, basis: Mat3, flight: bool) {
    let deck = origin + 0.5 * basis.y_axis;
    let (x, z) = (basis.x_axis.normalize(), basis.z_axis.normalize());
    let (a, b) = (
        basis.x_axis.length() * 0.5 + 0.04,
        basis.z_axis.length() * 0.5 + 0.04,
    );
    let pos = |u: f32, v: f32, h: f32| deck + u * x + v * z + h * Vec3::Y;
    let mut dice = super::Dice(origin.x.to_bits() ^ origin.z.to_bits().rotate_left(13));
    let mut last = 0.;
    let mut bends = [0.; 13];
    let bend = (dice.next() - 0.5) * 0.44;
    let offset = (dice.next() - 0.5) * 0.31;
    let turns = 0.5 + (dice.next() * 3.).floor() * 0.5;
    let glade = dice.next() < 0.32;
    for i in 0..=12 {
        let t = i as f32 / 12.;
        let u = a * (offset + bend * (t * turns * std::f32::consts::TAU).sin());
        bends[i] = u;
        if i > 0 {
            let v = b * (2. * t - 1.);
            let prev = v - b / 6.;
            for (lo, hi, l, r, c) in [
                (-a, last - 1.3, -a, u - 1.3, [0.050, 0.147, 0.041, 50.]),
                (
                    last - 1.3,
                    last + 1.3,
                    u - 1.3,
                    u + 1.3,
                    if glade {
                        [0.05, 0.14, 0.04, 50.]
                    } else {
                        [0.26, 0.214, 0.135, 46.]
                    },
                ),
                (last + 1.3, a, u + 1.3, a, [0.056, 0.16, 0.043, 50.]),
            ] {
                m.face(
                    [
                        pos(lo, prev, 0.092),
                        pos(l, v, 0.092),
                        pos(r, v, 0.092),
                        pos(hi, prev, 0.092),
                    ],
                    c,
                    3.5,
                );
            }
        }
        last = u;
    }
    for side in [-1., 1.] {
        let count = (b / (2.8 + 3.6 * dice.next())).round().clamp(3., 8.) as usize;
        for j in 0..count {
            let v = b * ((j as f32 + 0.22 + 0.56 * dice.next()) * 2. / count as f32 - 1.);
            let t = 0.5 + 0.5 * v / b;
            let walk = a * (offset + bend * (t * turns * std::f32::consts::TAU).sin());
            let inner = if glade { 0. } else { side * walk + 3.2 };
            let u = side * (inner + (a - 2.1 - inner) * (0.10 + 0.88 * dice.next()));
            let h = 7.1 + 10.4 * dice.next();
            let r = (h * 0.34).min(b * 1.24 / count as f32);
            let p = pos(u, v, 0.09);
            let kind = [7., 10., 14., 15., 19., 23.][(dice.next() * 6.) as usize];
            if flight {
                let [day, dusk, _, _] = m.bake.mask(p + Vec3::Y * h * 0.64);
                m.street_trees.push(Vertex {
                    p: p.to_array(),
                    n: [h, r, 0.52 + 0.4 * dice.next()],
                    paint: [kind, 0., 1., (day * 255.).round() + 0.5 * dusk],
                    part: 2.,
                });
            } else {
                m.block(
                    p,
                    Vec3::new(0.34, h * 0.36, 0.34),
                    [0.09, 0.042, 0.02, 0.],
                    3.52,
                );
                m.block(
                    p + Vec3::Y * h * 0.3,
                    Vec3::new(r * 1.4, h * 0.65, r * 1.4),
                    [0.031, 0.107, 0.05, 0.],
                    3.52,
                );
            }
        }
        if glade {
            continue;
        }
        for i in [3usize, 9] {
            let p = pos(bends[i] + side * 1.84, b * (i as f32 / 6. - 1.), 0.1);
            let start = m.vertices.len();
            for (u, h, w, dy) in [
                (0., 0.22, 0.42, 0.44),
                (0., 0.47, 0.63, 0.10),
                (side * 0.26, 0.70, 0.11, 0.45),
            ] {
                super::expansion::trim(
                    m,
                    Vec3::new(u, h, 0.),
                    Vec3::new(w, dy, 2.1),
                    [0.28, 0.115, 0.046, 0.],
                );
            }
            for v in &mut m.vertices[start..] {
                let [u, h, s] = v.p;
                v.p = (p + x * u + Vec3::Y * h + z * s).to_array();
            }
        }
    }
}

const STREAM: &[u8] = include_bytes!("../../assets/district-runtime.bin");
const FACET: [f32; 3] = [0.6, -0.8, 0.0];
// Web roads, public squares, parcels and the river. Rebuilt by district.mjs.
// Test actual trunk positions, not centres of quantized paving cells.
fn inside(poly: &[[f32; 2]], x: f32, z: f32) -> bool {
    let mut hit = false;
    let mut prev = poly[poly.len() - 1];
    for &[u, v] in poly {
        if (v > z) != (prev[1] > z) && x < u + (prev[0] - u) * (z - v) / (prev[1] - v) {
            hit = !hit;
        }
        prev = [u, v];
    }
    hit
}
pub(crate) fn downtown(x: f32, z: f32) -> bool {
    (1440. ..=3330.).contains(&x)
        && (-3900. ..=-2390.).contains(&z)
        && inside(studio06::DOWNTOWN, x, z)
}
pub(super) fn island(x: f32, z: f32) -> bool {
    // The hand-drawn boundary cuts across the western shore and the
    // southern hills. Extend to open water around the connected landmass,
    // leaving the islet beside the bridge and the mainland untouched.
    ((-660.0..=640.0).contains(&x) && (-1760.0..=-850.0).contains(&z))
        || ((640.0..=800.0).contains(&x) && (-1960.0..=-1800.0).contains(&z))
        || ((-675.0..=735.0).contains(&x)
            && (-2510.0..=-985.0).contains(&z)
            && (x < 675.0 || z > -1980.0)
            && inside(studio06::ISLAND, x, z))
}

#[test]
fn resort_includes_the_outer_shore_but_not_neighbouring_land() {
    for (x, z) in [
        (-576., -1616.),
        (736., -1904.),
        (512., -944.),
        (-192., -1008.),
    ] {
        assert!(super::bed(x, z) > 0. && island(x, z));
    }
    for (x, z) in [
        (-976., -1872.),
        (944., -1904.),
        (768., -2032.),
        (720., -2048.),
    ] {
        assert!(super::bed(x, z) > 0. && !island(x, z));
    }
}

pub(super) fn reserve(x: f32, z: f32) -> bool {
    commons::clear(x, z) || sky_world::relief::reserved(x, z)
}

// Read incrementally: holding a second, expanded city in RAM on a phone
// defeats the benefit of storing the template transforms.
fn get<T: bytemuck::Pod>(r: &mut impl Read) -> T {
    let mut t = T::zeroed();
    r.read_exact(bytemuck::bytes_of_mut(&mut t))
        .expect("short district stream");
    t
}

impl Mesh {
    pub(super) fn district(&mut self, instanced_trees: bool) {
        let mut r = BufReader::with_capacity(65536, ZlibDecoder::new(STREAM));
        let [key, nv, ni, templates, paved, edges]: [u32; 6] = get(&mut r);
        assert_eq!(key, 0x43545931);
        let (first, start) = (self.vertices.len(), self.indices.len());
        // Harbour, turbines and moored boats follow this batch.
        // Leave room once to avoid doubling capacity on the first mooring.
        let (extra_v, extra_i, _) = super::facades::capacity();
        let (home_v, home_i) = super::kit::capacity();
        let planned: usize = sky_world::plan::plots()
            .map(|o| 18 + 3 * (o.floors as usize).min(6))
            .sum();
        self.vertices
            .reserve_exact(nv as usize + 450_000 + home_v + extra_v + 16 * planned);
        self.indices
            .reserve_exact(ni as usize + 860_000 + home_i + extra_i + 42 * planned);
        for _ in 0..paved {
            let [x, y, z, u, v, w, k]: [f32; 7] = get(&mut r);
            let (n, paint, part) = if k == 0. {
                (FACET, [0.352, 0.373, 0.358, 0.], 3.)
            } else if k == 10. {
                ([0., 1., 0.], [0.036, 0.259, 0.298, 31.], 3.5)
            } else {
                ([0., 1., 0.], [u, v, w, k], 3.5)
            };
            self.vertices.push(Vertex {
                p: [x, y, z],
                n,
                paint,
                part,
            });
        }
        let channel = river::survey(&self.vertices[first..]);
        self.vertices.drain(first..first + river::OLD_VERTICES);
        let mut roads = studio06::STREET_CUT.iter().copied().peekable();
        let mut cut = infill::CUT.iter().copied().peekable();
        for tri in 0..edges / 3 {
            let indices: [u32; 3] = get(&mut r);
            let deleted = roads.next_if_eq(&tri).is_some();
            if cut.next_if_eq(&tri).is_some() || tri < river::OLD_TRIANGLES
                || (deleted && !river::bridge(tri))
            {
                continue;
            }
            if super::dam06::DECK.contains(&tri) {
                debug_assert!(indices
                    .iter()
                    .all(|&i| self.vertices[first + i as usize - river::OLD_VERTICES].paint[3] == 25.));
                continue;
            }
            self.indices.extend(indices.map(|i| {
                assert!((river::OLD_VERTICES as u32..paved).contains(&i));
                first as u32 + (i - river::OLD_VERTICES as u32)
            }));
        }
        assert!(cut.next().is_none() && roads.next().is_none());
        let mut points = Vec::new();
        let mut local = Vec::new();
        // district.mjs appends paired crown and trunk batches last.
        let mut clipped = [0usize; 2];
        let mut omitted = [
            river::OLD_VERTICES,
            edges as usize - (self.indices.len() - start),
        ];
        let mut courts = Vec::new();
        let owners = super::daylight::district_sites(self.bake);
        let mut retired = infill::RETIRED.iter().copied().peekable();
        let mut razed = studio06::PARTS.iter().copied().peekable();
        for batch in 0..templates {
            let [n, e, count]: [u32; 3] = get(&mut r);
            points.clear();
            local.clear();
            for _ in 0..n {
                points.push(Vec3::from_array(get(&mut r)));
            }
            for _ in 0..e {
                let i: u32 = get(&mut r);
                assert!(i < n);
                local.push(i);
            }
            // One bound per source template, scaled once per object. The
            // cluster pass consumes these tags and restores material 3.5
            // before upload. Avoid fragmenting a single building into faces.
            let lo = points.iter().copied().reduce(Vec3::min).unwrap();
            let hi = points.iter().copied().reduce(Vec3::max).unwrap();
            let span = hi - lo;
            let span2 = span * span;
            // The authoring stream places route traffic before parking.
            // Drop only moving placeholders to avoid ghost cars at t=0.
            let moving = crate::traffic::fleet()
                .models
                .iter()
                .find(|m| m.batch == batch)
                .map_or(0, |m| {
                    assert_eq!(m.total, count);
                    m.source_moving
                });
            for ordinal in 0..count {
                let base = self.vertices.len() as u32;
                let mut basis = Mat3::from_cols_array(&get(&mut r));
                let mut origin = Vec3::from_array(get(&mut r));
                let [red, green, blue, mode]: [u8; 4] = get(&mut r);
                let id = (batch << 20) | ordinal;
                if retired.peek() == Some(&id) {
                    retired.next();
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                if razed.peek() == Some(&id) {
                    razed.next();
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                if mode == 7 && infill::FOUNDATIONS.binary_search(&id).is_ok() {
                    courts.push((origin, basis, infill::GREENS.binary_search(&id).is_ok()));
                }
                if studio06::EXTRAS.binary_search(&id).is_ok()
                    && !river::approach(batch, ordinal)
                    && infill::GREENS.binary_search(&id).is_err()
                {
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                if super::dam06::retired(batch, ordinal)
                    || river::old_wall(batch, ordinal)
                {
                    debug_assert_eq!(mode, 0);
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                // Open the upstream causeway without moving its road surface.
                if batch == 3 && (6104..=6117).contains(&ordinal) {
                    origin.y += (basis.y_axis.y - 0.75) * 0.5;
                    basis.y_axis.y = 0.75;
                }
                if ordinal < moving {
                    assert_eq!(mode, 29);
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                // The 44 x 3 solid seating blocks in the old stadium hide
                // the stepped bowl. Retain the field, roof and concourse.
                if mode == 18
                    && (origin.x - 1933.985).abs() < 60.
                    && (origin.z + 2108.4).abs() < 48.
                    && (25.0..36.).contains(&origin.y)
                {
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                if batch + 2 >= templates {
                    let tree_part = (batch + 2 - templates) as usize;
                    assert_eq!(mode, [30, 0][tree_part]);
                    if (2061..=2272).contains(&ordinal) && !downtown(origin.x, origin.z) {
                        river::clear_walk(&channel, &mut origin);
                    }
                    // Two paired trunks land on the upstream bridge deck.
                    if matches!(ordinal, 2255 | 2258)
                        || downtown(origin.x, origin.z)
                        || island(origin.x, origin.z)
                        || commons::clear(origin.x, origin.z)
                        || super::dam06::on_new_road(origin.x, origin.z)
                        || ((620.0..=1540.).contains(&origin.x)
                            && (-2450.0..=-980.).contains(&origin.z)
                            && super::bed(origin.x, origin.z) < 1.)
                        || sky_world::airfield_reserve(origin.x, origin.z)
                        || sky_world::plan::on_plot(origin.x, origin.z)
                        || sky_world::plan::on_lane(origin.x, origin.z)
                        || sky_world::plan::studio_cleared(origin.x, origin.z)
                    {
                        clipped[tree_part] += 1;
                        omitted[0] += points.len();
                        omitted[1] += local.len();
                        continue;
                    }
                }
                if batch + 2 == templates {
                    // Both the draw and shadow pass consume this exact record.
                    let h = basis.y_axis.length().clamp(0.5, 30.);
                    let radius = (basis.x_axis.length() * span.x * 0.5).clamp(0.2, 20.);
                    let species = [3, 7, 10, 11, 12, 14, 15, 17, 19, 20, 22, 23];
                    let id = (origin.x.to_bits().wrapping_mul(2654435761)
                        ^ origin.z.to_bits().rotate_left(11)) as usize;
                    let kind = species[(id >> 9) % species.len()];

                    let root = Vec3::new(
                        origin.x,
                        super::bed(origin.x, origin.z) - 0.06 * h - 0.08,
                        origin.z,
                    );
                    let [day, dusk, _, _] = self.bake.mask(root + Vec3::Y * (h * 0.64));
                    self.street_trees.push(Vertex {
                        p: root.to_array(),
                        n: [h * 1.06, radius, green as f32 / 178.],
                        paint: [kind as f32, 0., 0.93, (day * 255.).round() + 0.5 * dusk],
                        part: 2.,
                    });
                }
                if instanced_trees && batch + 2 >= templates {
                    omitted[0] += points.len();
                    omitted[1] += local.len();
                    continue;
                }
                let linear = |v: u8| {
                    let s = v as f32 / 255.;
                    s * s
                };
                let paint = [linear(red), linear(green), linear(blue), mode as f32];
                if (mode <= 5 || matches!(mode, 14 | 23 | 43 | 44)) && batch + 2 < templates {
                    let dims = Vec3::new(
                        basis.x_axis.length(),
                        basis.y_axis.length(),
                        basis.z_axis.length(),
                    ) * span;
                    let stall =
                        mode == 14 && (dims - Vec3::new(6., 2., 4.)).abs().max_element() < 0.05;
                    if mode == 23 || stall {
                        self.market_screen(
                            origin + basis * ((lo + hi) * 0.5),
                            dims,
                            basis.x_axis,
                            paint,
                        );
                    } else if (mode > 0 && mode != 14) || dims.y >= 7. {
                        self.reflector(
                            origin + basis * ((lo + hi) * 0.5),
                            dims,
                            basis.x_axis,
                            paint,
                        );
                    }
                }
                let size2 = (Vec3::new(
                    basis.x_axis.length_squared(),
                    basis.y_axis.length_squared(),
                    basis.z_axis.length_squared(),
                ) * span2)
                    .max_element();
                let part = if mode == 10 {
                    7.
                } else if size2 < 5. * 5. {
                    3.51
                } else if size2 < 15. * 15. {
                    3.52
                } else if size2 < 38. * 38. {
                    3.53
                } else {
                    3.5
                };
                let mut paint = paint;
                if (1..=5).contains(&mode) && infill::WALLS.binary_search(&id).is_ok() {
                    paint[3] += if infill::SOFT_WALLS.binary_search(&id).is_ok() {
                        LOW_GLARE
                    } else {
                        ORDINARY
                    };
                }
                self.vertices.extend(points.iter().map(|&point| {
                    let mut paint = paint;
                    if batch + 2 == templates {
                        super::shade_tree(&mut paint, (point.y - lo.y) / span.y.max(0.001));
                    } else if batch + 1 == templates {
                        super::shade_tree(&mut paint, 0.);
                    }
                    Vertex {
                        p: (origin + basis * point).to_array(),
                        n: FACET,
                        paint,
                        part,
                    }
                }));
                let first_index = self.indices.len();
                self.indices.extend(local.iter().map(|i| base + i));
                if let Some(&name) = owners.get(&id) {
                    self.day_site(first_index, name, origin, id);
                }
            }
        }
        assert_eq!(r.read(&mut [0]).expect("district checksum"), 0);
        assert_eq!(clipped[0], clipped[1]);
        assert_eq!(self.vertices.len() - first + omitted[0], nv as usize);
        assert_eq!(self.indices.len() - start + omitted[1], ni as usize);
        assert!(retired.next().is_none());
        assert!(razed.next().is_none());
        assert_eq!(courts.len(), infill::FOUNDATIONS.len());
        // Only the explicit park builders below may add trees in region 8.
        debug_assert!(self.street_trees.iter().all(|t| !downtown(t.p[0], t.p[2])));
        river::build(self, &channel);
        commons::build(self, instanced_trees);
        for (origin, basis, park) in courts {
            if park {
                central_garden(self, origin, basis, instanced_trees);
            } else if !downtown(origin.x, origin.z) {
                pocket_square(self, origin, basis, instanced_trees);
            }
        }
        self.homes();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ordinary_towers_and_detached_roof_details_stay_in_sync() {
        assert_eq!(infill::PARKS.len(), 14 + 46 + 222 + 66 + 4);
        assert_eq!(infill::MATTE.len(), 53);
        assert_eq!(infill::GREENS.len(), 6);
        assert!(infill::GREENS
            .iter()
            .all(|id| infill::FOUNDATIONS.binary_search(id).is_ok()));
        assert!(infill::MATTE
            .iter()
            .all(|id| infill::PARKS.binary_search(id).is_err()
                && infill::ORDINARY.binary_search(id).is_ok()));
        assert!(infill::SOFT_WALLS
            .iter()
            .all(|id| infill::WALLS.binary_search(id).is_ok()));
        assert_eq!(
            beacon_data().len(),
            (388 - 194 - studio06::LIGHTS.len()) * 16
        );
        assert_eq!(infill::FRAMES.len(), 9);
    }

    #[test]
    fn estuary_and_downtown_edits_are_disjoint() {
        assert_eq!(studio06::PLOTS.len(), 59);
        assert_eq!(studio06::KIT.len(), 104);
        assert!([82, 83].iter().all(|id| studio06::FACADES.contains(id)));
        assert!(studio06::PLOTS
            .iter()
            .all(|&[x, z]| (657.0..1419.0).contains(&x) && (-2522.0..-1020.0).contains(&z)));
        let mut parts = Vec::new();
        for line in include_str!("../../assets/day-sites.csv").lines() {
            let (name, ids) = line.split_once(',').unwrap();
            if matches!(name, "bay-flat.10" | "bay-flat.11") {
                parts.extend(ids.split_whitespace().map(|n| n.parse::<u32>().unwrap()));
            }
        }
        parts.sort_unstable();
        assert!(parts
            .iter()
            .all(|id| studio06::PARTS.binary_search(id).is_ok()));
    }

    #[cfg(feature = "survey143")]
    #[test]
    fn flight_uses_one_shared_crown_per_street_tree() {
        let mut city = Mesh::default();
        city.district(true);
        let mut species = std::collections::BTreeSet::new();
        for tree in &city.street_trees {
            assert!(tree.n[0] > 0. && tree.n[1] > 0.);
            assert!(tree.p.iter().chain(&tree.paint).all(|v| v.is_finite()));
            assert!((0.0..36.0).contains(&tree.paint[0]));
            assert!(!sky_world::plan::on_plot(tree.p[0], tree.p[2]));
            species.insert(tree.paint[0] as u32);
        }
        let counters = city
            .screens
            .iter()
            .filter(|s| s.is_market_counter())
            .count();
        let shades = city.screens.len() - counters;
        eprintln!("Market screens: {counters} counters, {shades} awnings");
        assert!(counters >= 40 && shades >= counters);
        assert_eq!(species.len(), 12);
        let park_count = city
            .street_trees
            .iter()
            .filter(|t| downtown(t.p[0], t.p[2]))
            .count();
        eprintln!(
            "1214p1 park {park_count}, all streets {}",
            city.street_trees.len()
        );
        assert_eq!((park_count, city.street_trees.len()), (363, 6231));
        assert!(city.street_trees.iter().all(|t| !downtown(t.p[0], t.p[2])
            || commons::clear(t.p[0], t.p[2])
            || (2200. ..2500.).contains(&t.p[0]) && (-3300. ..-3020.).contains(&t.p[2])));
        assert!(!city
            .vertices
            .iter()
            .any(|v| v.part >= 3.5 && v.paint[3] == 30.));
        eprintln!(
            "Street canopy: {} trees, {} species",
            city.street_trees.len(),
            species.len()
        );
    }
    #[cfg(feature = "survey143")]
    #[test]
    fn survey_is_complete_grounded_and_connected_to_the_apron() {
        let mut m = Mesh::default();
        m.district(false);
        let mut counts = [0usize; 54];
        let mut bands = [0usize; 4];
        let mut above = [false; 2];
        let mut street_nodes = 0;
        let mut underground = 0;
        for v in &m.vertices {
            assert!(v.p.iter().chain(&v.paint).all(|x| x.is_finite()));
            assert!(Vec3::from_array(v.n).is_normalized());
            if !(3.5..3.54).contains(&v.part) {
                continue;
            }
            bands[((v.part - 3.5) * 100.).round() as usize] += 1;
            let mode = v.paint[3].round() as usize;
            counts[mode] += 1;
            if matches!(mode, 24..=28) {
                let [x, y, z] = v.p;
                if mode != 27 {
                    street_nodes += 1;
                    if y + 0.02 < super::super::bed(x, z) {
                        underground += 1;
                    }
                }
                for (k, target) in [6027., 6349.].into_iter().enumerate() {
                    if (x - 1433.).abs() < 21. && (z - target).abs() < 20. && y > 23. && y < 29. {
                        above[k] = true;
                    }
                }
            }
        }
        eprintln!("Size class vertices {bands:?}");
        assert!(bands.iter().all(|n| *n > 1000));
        assert!(above[0] && above[1]);
        assert!(reserve(1433., 6027.) && reserve(1433., 6349.));
        assert!(!reserve(-8000., -2200.));
        assert!(street_nodes > 25000);
        eprintln!(
            "District: {} vertices, {} tris, {} buried / {} street nodes",
            m.vertices.len(),
            m.indices.len() / 3,
            underground,
            street_nodes
        );
        assert_eq!(underground, 0);
        river::check(&m);
        eprintln!("1214p1 survey trees {}", counts[30] / 6);
        assert_eq!(counts[30], 5696 * 6);
        for tree in m
            .vertices
            .iter()
            .filter(|v| v.paint[3] == 30.)
            .collect::<Vec<_>>()
            .chunks_exact(6)
        {
            let [x, _, z] = tree[0].p;
            assert!(!downtown(x, z) && !island(x, z));
            assert!(!sky_world::plan::on_plot(x, z) && !sky_world::plan::on_lane(x, z));
        }
        assert!(counts[43..=45].iter().all(|&n| n > 1000));
        assert!(counts[1..=5].iter().all(|&n| n > 1000));
        assert!(counts[24..=29].iter().all(|&n| n > 500));
    }
}
