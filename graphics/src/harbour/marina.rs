//! Waterborne scenery shared by the Metal phone and desktop renderers.
//! Author the library in Marina.blend with graphics/tools/marina.py.
//! Every child uses the hull's waterline centre, including rigging and cargo.
use crate::world::{decode, Mesh, Vertex};
use glam::{Quat, Vec3};
use std::f32::consts::FRAC_PI_2;
use std::ops::Range;

const CATALOGUE: &[u8] = include_bytes!("../../assets/marina.mesh");
const FIRST: f32 = 70.;
const TYPES: usize = 14;

#[derive(Clone, Copy)]
struct Berth {
    vessel: usize,
    x: i32,
    z: i32,
    yaw: f32,
    scale: f32,
}
impl Berth {
    const fn new(vessel: usize, x: i32, z: i32, yaw: f32, scale: f32) -> Self {
        Self {
            vessel,
            x,
            z,
            yaw,
            scale,
        }
    }

    fn offset(self) -> Vec3 {
        Vec3::new(self.x as f32, 0., self.z as f32)
    }
}

// Use both sides of the five fingers, with room to turn between them.
// Short boats use inner berths and larger boats leave room by the quay.
fn berths() -> impl Iterator<Item = Berth> {
    let fingers = [
        [[3, 2, 0], [4, 0, 2]],
        [[2, 3, 8], [6, 2, 0]],
        [[5, 3, 2], [7, 0, 8]],
        [[3, 4, 8], [6, 3, 2]],
        [[1, 0, 1], [5, 1, 8]],
    ];
    fingers.into_iter().enumerate().flat_map(|(j, sides)| {
        sides.into_iter().enumerate().flat_map(move |(s, row)| {
            row.into_iter().enumerate().map(move |(k, vessel)| {
                let sign = if s == 0 { -1 } else { 1 };
                let phase = (j * 11 + s * 19 + k * 5) as i32;
                let angle = if (phase % 5) < 2 { -1. } else { 1. };
                Berth::new(
                    vessel,
                    [2926, 2973, 3012][k] + (phase * 7 % 5) - 2,
                    20288
                        + 128 * j as i32
                        + sign
                            * (if matches!(vessel, 4..=7) {
                                12
                            } else {
                                9 + phase % 3
                            }),
                    FRAC_PI_2 * angle + (phase % 7 - 3) as f32 * 0.005,
                    0.89 + ((phase * 13) % 17) as f32 * 0.01,
                )
            })
        })
    })
}

// Primary coast moorings follow quayFleet.js and maritime.js in SkyArcWeb 0.7.4.
// Other vessels anchor in the deep-water approach to the new southern harbour.
const OUTER: &[Berth] = &[
    Berth::new(3, -1548, 3861, 1.203, 1.07),
    Berth::new(2, -1477, 3905, -2.23, 1.36),
    Berth::new(6, -1414, 3862, -1.96, 0.98),
    Berth::new(2, -1311, 3817, 2.68, 1.16),
    Berth::new(3, -1179, 3855, 0.58, 1.37),
    Berth::new(2, -1116, 3907, -1.16, 1.12),
    Berth::new(3, -1327, 3945, -1.88, 1.21),
    Berth::new(2, -1247, 3793, 2.56, 0.86),
    Berth::new(10, -3110, 5970, 0.63, 1.),
    Berth::new(13, 2698, 8270, 1.21, 1.04),
    Berth::new(9, -1516, 5360, 0.48, 1.),
    Berth::new(4, 1850, 7350, 2.87, 1.01),
    Berth::new(12, -420, 9980, 1.13, 1.),
    Berth::new(5, 930, 8765, -0.14, 1.1),
    Berth::new(1, -1004, 8927, 1.8, 1.24),
    Berth::new(1, -1130, 6650, 1.0, 1.07),
    Berth::new(11, -2457, 9320, 0.36, 1.02),
    Berth::new(8, 225, 8227, -1.2, 1.1),
    Berth::new(11, 2450, 20882, 0.83, 1.12),
    Berth::new(12, 1634, 20380, -0.16, 1.),
    Berth::new(9, 2011, 21720, 2.64, 1.02),
    Berth::new(10, 2464, 19892, -1.28, 1.07),
    Berth::new(13, 2814, 20580, -1.44, 1.),
    Berth::new(7, 2683, 20504, 0.4, 1.),
    Berth::new(8, 2749, 20416, -0.87, 1.03),
    Berth::new(4, 2543, 20911, 1.45, 0.99),
    Berth::new(1, 2756, 21068, 0.87, 1.23),
    Berth::new(1, 2658, 21045, 0.91, 1.04),
    Berth::new(1, 2563, 21109, 1.03, 0.99),
    Berth::new(1, 2312, 21288, -1.24, 1.12),
    Berth::new(6, 2587, 20003, -2.65, 1.07),
    Berth::new(3, 2314, 20108, -2.53, 1.06),
];

struct Library {
    mesh: Mesh,
    ranges: [(Range<usize>, Range<usize>); TYPES],
}
impl Library {
    fn new() -> Self {
        let mesh = decode(CATALOGUE);
        let (mut v, mut i) = (0, 0);
        let ranges = std::array::from_fn(|id| {
            let first = (v, i);
            while v < mesh.vertices.len() && mesh.vertices[v].part == id as f32 {
                v += 1;
            }
            while i < mesh.indices.len() && (mesh.indices[i] as usize) < v {
                i += 1;
            }
            (first.0..v, first.1..i)
        });
        assert_eq!((v, i), (mesh.vertices.len(), mesh.indices.len()));
        Self { mesh, ranges }
    }

    fn add(&self, target: &mut Mesh, berth: Berth) {
        let (v, i) = self.ranges[berth.vessel].clone();
        let origin = berth.offset();
        let q = Quat::from_rotation_y(berth.yaw);
        let base = target.vertices.len() as u32;
        let first = v.start as u32;
        let variant = (berth.x + 3 * berth.z).rem_euclid(7) as f32;
        let grade = [0.87 + 0.035 * variant, 1., 1.08 - 0.025 * variant];
        target
            .vertices
            .extend(self.mesh.vertices[v].iter().map(|raw| {
                let d = berth.scale * (q * Vec3::from(raw.p));
                let mut paint = raw.paint;
                // 12+12 bits in a float. This recovers the waterline pivot to 1/16 m
                // even at map edges, preserving one rigid wave phase for all faces.
                let p = origin + d;
                let pack = |p: f32| ((p * 16.).round_ties_even() + 2048.).clamp(0., 4095.) as u32;
                paint[3] = (pack(p.x - origin.x) | (pack(p.z - origin.z) << 12)) as f32;
                for (ch, tint) in paint[..3].iter_mut().zip(grade) {
                    *ch *= tint;
                }
                Vertex {
                    p: p.to_array(),
                    n: (q * Vec3::from(raw.n)).to_array(),
                    paint,
                    part: FIRST + berth.vessel as f32,
                }
            }));
        target
            .indices
            .extend(self.mesh.indices[i].iter().map(|j| base + (j - first)));
    }
}

pub(super) fn place(target: &mut Mesh) {
    let kit = Library::new();
    // Cull each finger independently. Group nearby anchorages using a
    // stable order so order of vertices is identical on phone and desktop.
    let mut anchorages = std::collections::BTreeMap::new();
    for boat in OUTER {
        let cell = (boat.x.div_euclid(512), boat.z.div_euclid(512));
        anchorages.entry(cell).or_insert_with(Vec::new).push(*boat);
    }
    let docked: Vec<_> = berths().collect();
    for group in docked
        .chunks(6)
        .chain(anchorages.values().map(Vec::as_slice))
    {
        let first = target.indices.len();
        for &boat in group {
            kit.add(target, boat);
        }
        target.sector(first, None, 4.);
    }
}

#[cfg(test)]
pub(crate) fn survey(out: &mut impl std::io::Write) {
    for b in berths().chain(OUTER.iter().copied()) {
        writeln!(
            out,
            "boat {} {} {} {} {}",
            b.x, b.z, b.yaw, b.scale, b.vessel
        )
        .unwrap();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn boats_clear_the_bank_and_the_wharf() {
        let kit = Library::new();
        let mut tmp = Mesh::default();
        let mut occupied: Vec<(Vec3, Vec3)> = Vec::new();
        for (number, boat) in berths().chain(OUTER.iter().copied()).enumerate() {
            tmp.vertices.clear();
            tmp.indices.clear();
            kit.add(&mut tmp, boat);
            assert!(tmp.indices.len() > 400 && tmp.indices.len() % 3 == 0);
            let mut high = -1000.0_f64;
            let mut lo = Vec3::splat(f32::MAX);
            let mut hi = Vec3::splat(f32::MIN);
            for v in &tmp.vertices {
                lo = lo.min(Vec3::from(v.p));
                hi = hi.max(Vec3::from(v.p));
                assert!(Vec3::from(v.n).is_normalized());
                assert!(v.p.iter().chain(v.paint.iter()).all(|x| x.is_finite()));
                let word = v.paint[3] as u32;
                let a = ((word & 4095) as f32 - 2048.) / 16.;
                let b = ((word >> 12) as f32 - 2048.) / 16.;
                assert!((a - v.p[0] + boat.x as f32).abs() < 0.035);
                assert!((b - v.p[2] + boat.z as f32).abs() < 0.035);
                assert_eq!(((v.p[0] * 16.).round_ties_even() / 16. - a), boat.x as f32);
                assert_eq!(((v.p[2] * 16.).round_ties_even() / 16. - b), boat.z as f32);
                high = high.max(sky_world::ground(v.p[0] as f64, v.p[2] as f64));
                if number < 30 {
                    let z = 20288. + 128. * (number / 6) as f32;
                    assert!((v.p[2] - z).abs() > 4.4, "Pier overlap {number}");
                    assert!((2899.0..3038.).contains(&v.p[0]));
                }
            }
            for (earlier, (a, b)) in occupied.iter().enumerate() {
                assert!(
                    hi.x + 1. < a.x || lo.x > b.x + 1. || hi.z + 1. < a.z || lo.z > b.z + 1.,
                    "Berths {number} and {earlier} overlap"
                );
            }
            occupied.push((lo, hi));
            assert!(
                high < lo.y as f64 - 0.25,
                "Stranded {number}, type {}, x {} z {}: {high}",
                boat.vessel,
                boat.x,
                boat.z
            );
        }
    }

    #[test]
    fn all_ship_types_are_drawn_with_a_bounded_cost() {
        let mut m = Mesh::default();
        place(&mut m);
        let mut seen = [0; TYPES];
        for v in &m.vertices {
            seen[v.part as usize - FIRST as usize] += 1;
        }
        assert!(seen.iter().all(|v| *v > 100));
        assert_eq!(m.scenery.last().unwrap().far.end, m.indices.len() as u32);
        assert!(m.scenery.len() <= 32);
        println!(
            "{} hulls / {} sectors / {} vertices / {} triangles",
            berths().count() + OUTER.len(),
            m.scenery.len(),
            m.vertices.len(),
            m.indices.len() / 3
        );
        assert!(m.vertices.len() <= 110000);
        assert!(m.indices.len() <= 3 * 50000);
    }
}
