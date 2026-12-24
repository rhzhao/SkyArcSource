//! Halfmoon summit line. Chainage follows the plan view in metres.
//! The surveyed heights are at the cable, not at the tower foot.
use super::{bed, Mesh, Tint, Vec3, BRASS, CHAR, CREAM, GLASS, PINE, ROCK};
use std::f32::consts::{PI, TAU};
const STEEL: Tint = [0.12, 0.157, 0.162, 0.];
const RED: Tint = [0.71, 0.084, 0.029, 0.];
const START: Vec3 = Vec3::new(-7968., 0., 5088.);
const FORWARD: Vec3 = Vec3::new(-0.36, 0., 0.9329523);
const SIDE: Vec3 = Vec3::new(0.9329523, 0., 0.36);
const UP: Vec3 = Vec3::Y;
const ROUTE: [(f32, f32); 10] = [
    (0., 770.),
    (188., 797.),
    (345., 844.),
    (444., 870.),
    (670., 874.),
    (940., 851.),
    (1095., 837.),
    (1220., 838.),
    (1340., 844.),
    (1380., 845.),
];
const LANE: f32 = 4.6;
fn at(s: f32, w: f32, y: f32) -> Vec3 {
    START + FORWARD * s + SIDE * w + UP * y
}
pub(super) fn reserve(x: f32, z: f32) -> bool {
    let v = Vec3::new(x, 0., z) - START;
    if !(-62.0..=1325.).contains(&v.z) {
        return false;
    }
    let s = v.dot(FORWARD);
    let w = v.dot(SIDE).abs();
    ((-22.0..=1403.).contains(&s)
        && w < if !(28.0..1350.).contains(&s) {
            23.
        } else {
            14.
        })
        || ((-7982.0..=-7931.).contains(&x) && (5027.0..=5090.).contains(&z))
}
fn ground(p: Vec3) -> f32 {
    bed(p.x, p.z)
}
// Face order follows the same basis as Mesh::block, including the
// underside as the lift is visible from below.
fn prism(m: &mut Mesh, p: Vec3, x: Vec3, y: Vec3, z: Vec3, c: Tint, k: f32) {
    for (a, b, d) in [(x, z, y), (z, y, x), (y, x, z)] {
        for side in [-1., 1.] {
            let q = p + d * side;
            let a = a * side;
            m.face([q - a - b, q - a + b, q + a + b, q + a - b], c, k);
        }
    }
}
fn slab(m: &mut Mesh, p: Vec3, d: [f32; 3], c: Tint, k: f32) {
    prism(
        m,
        p,
        SIDE * (d[0] * 0.5),
        UP * (d[1] * 0.5),
        FORWARD * (d[2] * 0.5),
        c,
        k,
    )
}
fn beam(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, c: Tint) {
    let dir = (b - a).normalize();
    let x = dir
        .cross(if dir.y.abs() > 0.97 { SIDE } else { UP })
        .normalize();
    let z = x.cross(dir);
    prism(m, (a + b) * 0.5, x * r, (b - a) * 0.5, z * r, c, 3.);
}
fn footing(m: &mut Mesh, p: Vec3, r: f32) {
    let mut min = ground(p);
    for a in [-r, r] {
        for b in [-r, r] {
            min = min.min(ground(p + SIDE * a + FORWARD * b));
        }
    }
    let h = p.y - min + 0.62;
    debug_assert!(h > 0.);
    slab(m, p - UP * h * 0.5, [r * 2., h, r * 2.], ROCK, 3.);
}
fn tower(m: &mut Mesh, s: f32, y: f32) {
    let crest = at(s, 0., y - 1.43);
    let base = ground(crest) + 4.;
    let foot = at(s, 0., base);
    footing(m, foot, 1.95);
    beam(m, foot, crest, 0.65, STEEL);
    for t in [-1., 1.] {
        let head = crest + SIDE * (t * LANE);
        beam(m, crest - UP * 4.2, head, 0.19, STEEL);
        let axle = head + UP * 0.98;
        beam(m, head, axle, 0.2, STEEL);
        beam(m, axle - SIDE * 0.53, axle + SIDE * 0.53, 0.11, CREAM);
        // Flanged sheave turns about the transverse axle.
        let rim = |i: usize| {
            let (sn, cs) = (i as f32 * TAU / 8.).sin_cos();
            axle + (FORWARD * cs + UP * sn) * 0.45
        };
        for i in 0..8 {
            beam(m, rim(i), rim(i + 1), 0.087, CHAR);
            if i % 2 == 0 {
                beam(m, axle, rim(i), 0.05, RED);
            }
        }
    }
    slab(m, crest, [11.6, 0.51, 0.84], STEEL, 3.);
    slab(m, crest + UP * 0.57, [0.56, 0.76, 0.56], BRASS, 4.);
    // Maintenance ladder and spaced safety bands.
    let n = ((crest.y - base) / 1.32) as usize;
    for i in 0..n {
        let p = foot + UP * (0.6 + i as f32 * 1.32);
        slab(m, p + FORWARD * 0.72, [0.92, 0.084, 0.22], CREAM, 3.);
    }
}
fn station(m: &mut Mesh, s: f32, y: f32, d: f32) {
    let p = at(s, 0., y);
    let deck = p - UP * 8.;
    for w in [-8., 0., 8.] {
        for v in [-6., 0., 6.] {
            let top = deck + SIDE * w + FORWARD * v;
            footing(m, top, 1.08);
            if w.abs() > 1. && v.abs() > 1. {
                beam(m, top, p + SIDE * w + FORWARD * v + UP * 1.4, 0.29, STEEL);
            }
        }
    }
    slab(m, deck, [19., 0.68, 16.], ROCK, 3.);
    // A glazed ticket pavilion and open boarding aisles straddle the
    // bullwheel. Positive d points out of each station along the route.
    let lobby = deck + UP * 2.5 + FORWARD * (d * 1.5);
    slab(m, lobby, [4.3, 4.6, 11.7], PINE, 85.);
    slab(m, lobby + UP * 0.5, [4.5, 1.8, 11.9], GLASS, 8.);
    slab(m, lobby + UP * 2.45, [5.25, 0.35, 12.4], RED, 9.);
    for t in [-1., 1.] {
        let edge = p + SIDE * (7.9 * t);
        slab(m, edge - UP * 6.2, [0.28, 3., 12.], CREAM, 3.);
        slab(m, edge + UP * 1.41, [1.4, 0.36, 16.3], PINE, 85.);
        for v in [-5., 0., 5.] {
            let drop = edge + FORWARD * v;
            beam(m, drop + UP * 1.4, drop - UP * 2.3, 0.09, STEEL);
            slab(
                m,
                edge + FORWARD * v - UP * 2.3,
                [0.62, 0.52, 0.51],
                BRASS,
                4.,
            );
        }
    }
    if d < 0. {
        // Timber viewing deck on the downhill side of the upper terminal.
        let ledge = deck + SIDE * 13.;
        slab(m, ledge, [7., 0.62, 12.8], PINE, 85.);
        for t in [-1., 1.] {
            let root = deck + SIDE * 8. + FORWARD * (5. * t);
            footing(m, root + SIDE * 6.8, 0.6);
            beam(m, root - UP * 8., root + SIDE * 7.6, 0.26, STEEL);
            beam(
                m,
                ledge + SIDE * 3.32 + UP * 1.6 + FORWARD * (6. * t),
                ledge - SIDE * 3.48 + UP * 1.6 + FORWARD * (6. * t),
                0.084,
                CREAM,
            );
        }
        for i in -4..=4 {
            let p = ledge + SIDE * 3.32 + FORWARD * (i as f32 * 1.5);
            beam(m, p, p + UP * 1.6, 0.07, STEEL);
        }
        beam(
            m,
            ledge + SIDE * 3.32 + UP * 1.6 + FORWARD * 6.,
            ledge + SIDE * 3.32 + UP * 1.6 - FORWARD * 6.,
            0.084,
            CREAM,
        );
        for z in [-2.65, 2.65] {
            let stand = ledge + FORWARD * z;
            slab(m, stand + UP * 0.94, [0.24, 1.5, 0.24], STEEL, 3.);
            for s in [-1., 1.] {
                let tube = stand + FORWARD * (s * 0.135) + UP * 1.8;
                beam(
                    m,
                    tube - SIDE * 0.27,
                    tube + SIDE * 0.47 - UP * 0.21,
                    0.115,
                    CREAM,
                );
            }
        }
    }
    slab(m, p + UP * 1.76, [20., 0.59, 17.6], STEEL, 9.);
    slab(m, p + UP * 2.15, [19.9, 0.2, 17.5], RED, 9.);
    beam(m, p - UP * 1.7, p + UP * 1.65, 0.39, STEEL);
    let rim = |i: usize| {
        let (sn, cs) = (i as f32 * PI / 12.).sin_cos();
        p + (SIDE * cs - FORWARD * (d * sn)) * LANE
    };
    for i in 0..24 {
        beam(m, rim(i), rim(i + 1), 0.19, STEEL);
        if i % 3 == 0 {
            beam(m, p, rim(i), 0.14, CREAM);
        }
    }
}
fn car(m: &mut Mesh, p: Vec3, odd: bool) {
    let base = p - UP * 3.32;
    let paint = if odd { RED } else { [0.95, 0.52, 0.049, 0.] };
    // The clip stays on the cable, with a short overlap into the swaying roof.
    beam(m, p, base + UP * 1.42, 0.12, STEEL);
    slab(m, p, [0.46, 0.44, 0.78], CHAR, 3.);
    slab(m, base + UP * 1.48, [3.34, 0.34, 3.83], CREAM, 88.);
    slab(m, base + UP * 0.42, [3.08, 1.64, 3.52], GLASS, 88.);
    slab(m, base - UP * 0.91, [3.21, 1.07, 3.68], paint, 88.);
    slab(m, base - UP * 1.54, [2.88, 0.24, 3.3], CHAR, 88.);
    for w in [-1.50, 1.50] {
        for v in [-1.71, 0., 1.71] {
            slab(
                m,
                base + SIDE * w + FORWARD * v + UP * 0.46,
                [0.165, 1.8, 0.16],
                paint,
                88.,
            );
        }
    }
}
fn cable(a: (f32, f32), b: (f32, f32), t: f32, w: f32) -> Vec3 {
    let sag = (b.0 - a.0) * 0.034 * 4. * t * (1. - t);
    at(a.0 + (b.0 - a.0) * t, w, a.1 + (b.1 - a.1) * t - sag)
}
pub(super) fn build(m: &mut Mesh) {
    for &(s, y) in &ROUTE[1..ROUTE.len() - 1] {
        tower(m, s, y)
    }
    station(m, ROUTE[0].0, ROUTE[0].1, 1.);
    station(m, ROUTE[9].0, ROUTE[9].1, -1.);
    for (i, span) in ROUTE.windows(2).enumerate() {
        let (a, b) = (span[0], span[1]);
        for sign in [-1., 1.] {
            let point = |k: usize| cable(a, b, k as f32 / 12., sign * LANE);
            for j in 0..12 {
                beam(m, point(j), point(j + 1), 0.079, CHAR);
            }
            if b.0 - a.0 >= 80. {
                // Keep the complete cabin inside one 32 m shader phase bin.
                let j = if sign > 0. { 4 } else { 8 };
                let q = point(j);
                let d = (q - START).dot(FORWARD);
                let q = if (d.rem_euclid(32.) - 16.).abs() < 2.4 {
                    q.lerp(point(j + 1), 3.6 * 12. / (b.0 - a.0))
                } else {
                    q
                };
                car(m, q, i % 2 == 0);
            }
        }
    }
    // Stone stairs bridge the height difference between the path and
    // the lower boarding deck on the lake side.
    for j in 0..21 {
        let t = (j as f32 + 0.5) / 21.;
        let top = at(-15.35 + 7.35 * t, 0., 756.1 + 6.24 * t);
        let height = top.y - ground(top) + 1.2;
        slab(m, top - UP * height * 0.5, [3.5, height, 0.351], ROCK, 3.);
    }
    // Path begins behind the main hall and winds past the firs to the station.
    for i in 0..44 {
        let t = (i as f32 + 0.5) / 44.;
        let mut p = Vec3::new(
            -7943. - 19.5 * t - 2.6 * (t * TAU).sin(),
            0.,
            5029. + 44.76 * t,
        );
        p.y = ground(p) + 0.33;
        m.block(p - UP * 1.24, Vec3::new(2.94, 1.24, 1.018), ROCK, 3.);
        if i % 7 == 3 {
            m.block(p + Vec3::X * 1.18, Vec3::new(0.17, 1.3, 0.17), CHAR, 85.);
            m.block(p + Vec3::X * 1.18 + UP * 1.3, Vec3::splat(0.36), BRASS, 4.);
        }
    }
}
#[cfg(test)]
pub(super) fn survey(out: &mut impl std::io::Write) {
    for (s, h) in ROUTE {
        let p = at(s, 0., h);
        writeln!(out, "cable {} {} {}", p.x, p.z, p.y).unwrap();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn platforms_clear_rock_and_pile_tips_reach_ground() {
        for &(s, y) in &[ROUTE[0], ROUTE[9]] {
            for w in -9..=9 {
                for v in -8..=8 {
                    let p = at(s + v as f32, w as f32, y - 8.34);
                    assert!(p.y > ground(p), "deck cuts into slope {p}");
                }
            }
        }
        for &(s, y) in &ROUTE {
            let mut m = Mesh::default();
            let p = at(s, 0., y);
            footing(&mut m, p, 1.95);
            let mut count = 0;
            for v in m.vertices {
                let q = Vec3::from(v.p);
                if q.y < y - 1. {
                    assert!(q.y < ground(q), "floating pier {q}");
                    count += 1;
                }
            }
            assert!(count >= 4);
        }
    }
    #[test]
    fn route_has_lateral_and_vertical_clearance() {
        let mut mesh = Mesh::default();
        build(&mut mesh);
        assert!(mesh.indices.len() / 3 < 18_640);
        let mut cars = 0;
        for v in &mesh.vertices {
            let p = Vec3::from(v.p);
            assert!(reserve(p.x, p.z), "tree exclusion {p}");
            assert!(Vec3::from(v.n).is_normalized(), "bad normal {p}");
            assert!(p.z > 5028., "building {p}");
            if v.part == 88. {
                cars += 1;
                let q = p - START;
                assert!(p.y - ground(p) > 2.5, "car {p}");
                assert!(q.dot(SIDE).abs() > 2.7, "tower axis {p}");
                for &(s, _) in &ROUTE {
                    assert!(
                        (q.dot(FORWARD) - s).abs() > 18.,
                        "station / tower overlap {p}"
                    );
                }
            }
        }
        assert_eq!(cars, 16 * 10 * 24);
        let phase = |v: &super::super::super::Vertex| {
            ((Vec3::from(v.p) - START).dot(FORWARD) / 32.).round()
        };
        let panels: Vec<_> = mesh.vertices.iter().filter(|v| v.part == 88.).collect();
        for car in panels.chunks_exact(240) {
            assert!(
                car.iter().all(|v| phase(v) == phase(car[0])),
                "split sway phase"
            );
        }
        for span in ROUTE.windows(2) {
            for i in 0..=320 {
                for side in [-6.6, -4.6, -2.6, 2.6, 4.6, 6.6] {
                    let p = cable(span[0], span[1], i as f32 / 320., side);
                    assert!(p.y - ground(p) > 8., "terrain too close to cable {p}");
                }
            }
        }
    }
}
