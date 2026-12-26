//! Secondary structures fitted to district.bin. Dimensions are in local metres
//! from each anchor's paving slab, not the rounded labels in the map viewer.
use super::{Mesh, Vec3};
use glam::{vec3 as p, Mat3};
use std::f32::consts::{FRAC_PI_2, TAU};

type Finish = [f32; 4];
const PORCELAIN: Finish = [0.68, 0.68, 0.60, 33.];
const STEEL: Finish = [0.26, 0.32, 0.35, 33.];
const GRAPHITE: Finish = [0.06, 0.079, 0.095, 34.];
const COPPER: Finish = [0.58, 0.28, 0.112, 33.];
const BRASS: Finish = [0.77, 0.52, 0.20, 33.];
const GLAZE: Finish = [0.055, 0.135, 0.192, 32.];
const SEA_GLASS: Finish = [0.066, 0.203, 0.218, 32.];
const AMBER: Finish = [0.91, 0.44, 0.145, 13.];
const VENT: Finish = [0.144, 0.164, 0.169, 14.];
const BOTH: [f32; 2] = [-1., 1.];
// Mesh::cluster consumes these tags before drawing with district materials.
const CLOSE: f32 = 3.51;
const MID: f32 = 3.52;
const FAR: f32 = 3.53;

type Site = (f32, f32, f32, fn(&mut Mesh));
const SITES: [Site; 6] = [
    (2314., -2820., 0., gateway),
    (2060., -3100., 0., beacon),
    (1620.2125, -3224.328, 0.03555012, sail),
    (2763.2068, -2848.4014, -0.10198091, observation),
    (2703.2441, -3544.193, -0.04608915, spiral),
    (1929.3649, -2687.7095, -0.13098879, wheel),
];

impl Mesh {
    pub(super) fn landmark_details(&mut self) {
        for ((x, z, yaw, build), name) in SITES.into_iter().zip([
            "anchor-gateway.0",
            "anchor-beacon.0",
            "anchor-sail.0",
            "anchor-observation.0",
            "anchor-spiral.0",
            "anchor-wheel.0",
        ]) {
            if name != "anchor-wheel.0" && super::district::downtown(x, z) {
                continue;
            }
            let first = self.indices.len();
            let start = self.vertices.len();
            build(self);
            self.day_site(first, name, p(x, 22.755, z), u32::MAX);
            let frame = Mat3::from_rotation_y(yaw);
            for v in &mut self.vertices[start..] {
                v.p = (p(x, 22.755, z) + frame * Vec3::from_array(v.p)).to_array();
                v.n = (frame * Vec3::from_array(v.n)).to_array();
            }
        }
    }
}

// A rectangular member with a horizontal cross-axis. End faces are needed
// on exposed fins and the undersides of cantilevered terraces.
fn member(m: &mut Mesh, a: Vec3, b: Vec3, w: f32, d: f32, finish: Finish, range: f32) {
    let axis = (b - a).normalize();
    let u = if axis.y.abs() > 0.9999 {
        axis.cross(Vec3::Z).normalize()
    } else {
        axis.cross(Vec3::Y).normalize()
    };
    let v = axis.cross(u) * d * 0.5;
    let u = u * w * 0.5;
    let corners = [-u - v, u - v, u + v, -u + v];
    for i in 0..4 {
        let (l, r) = (corners[i], corners[(i + 1) % 4]);
        m.face([a + l, a + r, b + r, b + l], finish, range);
    }
    m.face(corners.map(|q| b + q), finish, range);
    let mut back = corners.map(|q| a + q);
    back.reverse();
    m.face(back, finish, range);
}

fn radial(i: usize, n: usize) -> Vec3 {
    let (s, c) = (TAU * i as f32 / n as f32).sin_cos();
    p(s, 0., c)
}

// Continuous annular profiles with closed upper and lower returns. Matches
// the 20-sided drum topology in the original observation tower.
fn collar(m: &mut Mesh, y: f32, inner: f32, outer: f32, h: f32, finish: Finish, range: f32) {
    let section = |i| {
        let r = radial(i, 20);
        [(inner, y), (outer, y), (outer, y + h), (inner, y + h)]
            .map(|(radius, height)| r * radius + Vec3::Y * height)
    };
    let mut left = section(0);
    for i in 1..=20 {
        let right = section(i % 20);
        for j in 0..4 {
            let k = (j + 1) % 4;
            m.face([left[j], right[j], right[k], left[k]], finish, range);
        }
        left = right;
    }
}

fn gateway(m: &mut Mesh) {
    // Keep the flight slot between the two bridges completely open.
    for height in [109., 189.] {
        for side in BOTH {
            let pier = |i: usize, h| p(-13. + 3.25 * i as f32, height + h, side * 11.98);
            for j in 0..8 {
                let rise = if j % 2 == 0 { 4.48 } else { -4.48 };
                member(m, pier(j, -rise), pier(j + 1, rise), 0.5, 0.42, BRASS, MID);
                if j > 0 {
                    member(
                        m,
                        pier(j, -4.38),
                        pier(j, 4.38),
                        0.19,
                        0.22,
                        GRAPHITE,
                        CLOSE,
                    )
                }
            }
            m.block(
                p(0., height + 5.62, side * 12.1),
                p(26., 1.08, 0.24),
                SEA_GLASS,
                CLOSE,
            );
            m.block(
                p(0., height + 6.68, side * 12.1),
                p(26., 0.16, 0.31),
                PORCELAIN,
                CLOSE,
            );
        }
    }
    for side in BOTH {
        let x = 32. * side;
        for sign in BOTH {
            // Recessed lift lobby behind the outer vertical blades.
            for i in -3..=3 {
                let z = i as f32 * 7.55;
                m.block(
                    p(x + sign * 19.36, 5.18, z),
                    p(0.98, 195., 0.49),
                    if i == 0 { BRASS } else { STEEL },
                    MID,
                );
            }
            for y in [39., 79., 119., 159., 199.] {
                m.block(
                    p(x + sign * 19.39, y, 0.),
                    p(1.12, 0.84, 64.1),
                    PORCELAIN,
                    MID,
                );
            }
            // Roof equipment behind a parapet and fins of varied height.
            m.block(p(x, 220., sign * 30.14), p(31.9, 1.3, 0.48), STEEL, CLOSE);
            for i in -2..=2 {
                let dx = i as f32 * 6.6;
                m.block(
                    p(x + dx, 200., sign * 29.96),
                    p(0.68, 22.8 + dx * side * 0.27, 1.12),
                    PORCELAIN,
                    MID,
                );
            }
            m.block(
                p(x + sign * 15.7, 220., 0.),
                p(0.49, 1.3, 59.8),
                STEEL,
                CLOSE,
            );
            for k in -1..=1 {
                let q = p(x + sign * 6.7, 220., k as f32 * 14.1);
                m.block(q, p(8.6, 2.55, 10.2), VENT, CLOSE);
                m.block(q + Vec3::Y * 2.55, p(9.1, 0.37, 10.67), GRAPHITE, CLOSE);
            }
            m.block(
                p(x + side * 18., 224., sign * 28.),
                p(1.02, 0.73, 1.02),
                AMBER,
                MID,
            );
        }
        let a = p(side * 13.2, 21.96, 0.);
        let b = p(0., 26.6, 0.);
        let dz = Vec3::Z * 22.95;
        let mut roof = [a - dz, a + dz, b + dz, b - dz];
        if side > 0. {
            roof.reverse()
        }
        m.face(roof, GLAZE, MID);
        for i in -4..=4 {
            let offset = Vec3::Z * (i as f32 * 5.75);
            member(m, a + offset, b + offset, 0.42, 0.51, STEEL, MID);
        }
    }
    member(
        m,
        p(0., 26.7, -23.31),
        p(0., 26.7, 23.31),
        0.63,
        0.58,
        BRASS,
        MID,
    );
}

fn beacon(m: &mut Mesh) {
    let mut y = 0.;
    // Setbacks retain their copper centre ribs. Fluting, shoulder mouldings
    // and stepped corner caps catch the sun at different frequencies.
    for (w, d, rise) in [
        (103., 86., 18.),
        (69., 63., 63.),
        (56., 52., 118.),
        (42., 40., 47.),
        (32., 29., 32.),
        (19., 17., 22.),
    ] {
        for side in BOTH {
            for k in BOTH {
                let q = p(side * (w * 0.5 - 0.74), y, k * (d * 0.5 - 0.74));
                m.block(q, p(2.75, rise + 1.6, 2.75), PORCELAIN, MID);
                m.block(q + Vec3::Y * (rise + 1.59), p(1.7, 1.64, 1.7), COPPER, MID);
                m.block(
                    q + Vec3::Y * (rise + 3.2),
                    p(0.98, 0.76, 0.98),
                    BRASS,
                    CLOSE,
                );
            }
            for (dy, ret, finish) in [(-4.0, 0.48, STEEL), (-0.2, 1.14, BRASS)] {
                m.block(
                    p(0., y + rise + dy, side * (d * 0.5 + ret)),
                    p(w + ret * 2., 0.38, 0.42),
                    finish,
                    CLOSE,
                );
                m.block(
                    p(side * (w * 0.5 + ret), y + rise + dy, 0.),
                    p(0.42, 0.38, d + ret * 2.),
                    finish,
                    CLOSE,
                );
            }
            if w > 30. {
                for k in BOTH {
                    let x = side * 1.54;
                    let offset = k * (d * 0.5 + 1.19);
                    m.block(
                        p(x, y + 0.85, offset),
                        p(0.24, rise - 1.45, 0.38),
                        BRASS,
                        CLOSE,
                    );
                    m.block(
                        p(k * (w * 0.5 + 1.19), y + 0.85, x),
                        p(0.38, rise - 1.45, 0.24),
                        BRASS,
                        CLOSE,
                    );
                }
            }
        }
        y += rise;
    }
    // Crown cage, finial, upper gallery and lightning rods.
    collar(m, y + 0.87, 7.7, 9.1, 0.45, COPPER, MID);
    for i in 0..10 {
        let r = radial(i, 10);
        member(
            m,
            r * 8.75 + Vec3::Y * (y + 1.25),
            r * 3.38 + Vec3::Y * (y + 17.2),
            0.52,
            0.52,
            BRASS,
            MID,
        );
    }
    collar(m, y + 16.95, 3.15, 3.89, 0.65, STEEL, MID);
}

fn sail(m: &mut Mesh) {
    // A bowed glass windscreen spans the stepped terraces. The chord ends
    // follow the edge of the two existing raked white trusses.
    let edge = |j: usize, z: f32| {
        let t = j as f32 / 16.;
        p(
            46.15 - 52.42 * t + 1.9 * (t * std::f32::consts::PI).sin(),
            13.94 + 224.06 * t,
            z,
        )
    };
    for i in 0..16 {
        let a = edge(i, 0.);
        let b = edge(i + 1, 0.);
        for j in -4..4 {
            let arc = |k: i32| {
                let t = k as f32 / 4.;
                p(3.2 * (1. - t * t), 0., 26.9 * t)
            };
            let (u, v) = (arc(j), arc(j + 1));
            m.face(
                [a + u, b + u, b + v, a + v],
                [0.052, 0.146, 0.192, 37.],
                MID,
            );
            // Fourteen metres per chord, seven levels per pair. Interpolate
            // on each existing plane so even narrow rails hug the bowed skin.
            let out = Vec3::X * 0.075;
            for floor in 1..7 {
                let t = (floor as f32 * 2. - (i % 2) as f32 * 7.) / 7.;
                if !(0.0..1.0).contains(&t) {
                    continue;
                }
                let lo = a.lerp(b, t) + out;
                let hi = lo + p(-0.062, 0.28, 0.);
                m.face([lo + u, hi + u, hi + v, lo + v], STEEL, MID);
            }
            for f in [0., 0.33333334, 0.6666667] {
                let left = u.lerp(v, f) + Vec3::X * 0.116;
                let right = left + Vec3::Z * 0.135;
                m.face([a + left, b + left, b + right, a + right], STEEL, CLOSE);
            }
            if i % 2 == 0 {
                member(m, a + u, a + v, 0.6, 0.76, PORCELAIN, MID);
            }
            if i == 15 {
                let back = |z: f32| p(-7.8, 238.235, z);
                m.face([b + u, back(u.z), back(v.z), b + v], STEEL, MID);
                member(m, b + u, b + v, 0.45, 0.55, PORCELAIN, MID);
            }
            if j % 2 == 0 && j > -4 {
                member(m, a + u, b + u, 0.31, 0.33, STEEL, CLOSE);
            }
        }
        for k in BOTH {
            member(
                m,
                edge(i, k * 26.9),
                edge(i + 1, k * 26.9),
                1.36,
                1.5,
                PORCELAIN,
                FAR,
            );
            if i % 2 == 0 {
                member(
                    m,
                    edge(i, k * 26.9),
                    p(39.8 - 3.37 * i as f32, 14. + 14. * i as f32, k * 25.5),
                    0.62,
                    0.82,
                    STEEL,
                    MID,
                );
            }
        }
    }
    for k in BOTH {
        // Stays sweep back to the existing paired mast heads.
        let tip = p(-18., 259., k * 28.);
        for j in [8, 10, 12, 14, 16] {
            member(m, edge(j, k * 26.9), tip, 0.47, 0.47, PORCELAIN, MID);
        }
        member(
            m,
            p(-32., 258., k * 28.),
            p(-18., 259., k * 28.),
            1.38,
            1.47,
            PORCELAIN,
            MID,
        );
        for j in -1..=1 {
            m.block(
                p(-35.45, 14., j as f32 * 14. + k * 3.),
                p(1.21, 223., 0.59),
                STEEL,
                MID,
            );
        }
        // The low pool terrace faces the bay.
        let pool = p(-8., 14., k * 35.5);
        m.block(pool, p(60., 0.65, 11.05), PORCELAIN, MID);
        m.block(pool + Vec3::Y * 0.65, p(56., 0.24, 8.81), SEA_GLASS, MID);
        for i in 0..7 {
            m.block(
                p(26. + i as f32 * 3., 14., k * 34.),
                p(1.89, 0.45, 5.67),
                COPPER,
                CLOSE,
            );
        }
    }
    member(
        m,
        p(-18., 259., -28.),
        p(-18., 259., 28.),
        1.71,
        1.71,
        PORCELAIN,
        FAR,
    );
}

fn observation(m: &mut Mesh) {
    // A sloped annular underside leads into the panoramic restaurant.
    let ring = |i, r, y| radial(i, 20) * r + Vec3::Y * y;
    for i in 0..20 {
        let j = (i + 1) % 20;
        m.face(
            [
                ring(i, 14.57, 163.55),
                ring(j, 14.57, 163.55),
                ring(j, 33., 178.04),
                ring(i, 33., 178.04),
            ],
            STEEL,
            FAR,
        );
        member(
            m,
            ring(i, 14.57, 163.55),
            ring(i, 33., 178.04),
            0.84,
            0.97,
            PORCELAIN,
            MID,
        );
        member(
            m,
            ring(i, 31.85, 181.94),
            ring(i, 31.85, 192.06),
            0.49,
            1.19,
            STEEL,
            MID,
        );
        member(
            m,
            ring(i, 15.24, 200.),
            ring(i, 15.24, 210.),
            0.37,
            0.71,
            BRASS,
            MID,
        );
        let a = ring(i, 33.67, 189.65);
        let b = ring(j, 33.67, 189.65);
        member(m, a, b, 0.58, 0.48, BRASS, MID);
        member(m, ring(i, 31.9, 190.), a, 0.32, 0.38, GRAPHITE, CLOSE);
    }
    // Folded standing seams and a clerestory above the restaurant.
    // The survey uses an octagonal service core tapering from 30 to 20.4 m.
    let cap = |i, r, y| radial(i, 48) * r + Vec3::Y * y;
    for i in 0..48 {
        let j = (i + 1) % 48;
        for (r1, y1, r2, y2, finish) in [
            (31.1, 194.3, 26.75, 197.3, STEEL),
            (26.75, 197.3, 23.1, 199.47, [0.042, 0.114, 0.145, 37.]),
            (23.1, 199.47, 21., 200.26, PORCELAIN),
            (21., 200.26, 15., 200.26, GRAPHITE),
        ] {
            m.face(
                [
                    cap(i, r1, y1),
                    cap(j, r1, y1),
                    cap(j, r2, y2),
                    cap(i, r2, y2),
                ],
                finish,
                MID,
            );
        }
        member(
            m,
            cap(i, 31.13, 194.43),
            cap(i, 21., 200.44),
            0.23,
            0.28,
            PORCELAIN,
            CLOSE,
        );
    }
    collar(m, 194., 30.75, 31.25, 0.46, BRASS, MID);
    collar(m, 200.26, 19.2, 19.48, 0.84, STEEL, CLOSE);
    collar(m, 183., 31.2, 33.09, 0.47, COPPER, MID);
    collar(m, 194., 28., 32.69, 0.53, GRAPHITE, MID);
    collar(m, 212., 15.55, 16.58, 1.18, SEA_GLASS, MID);
    // Tie the six sloping outriggers together, with gallery landings around
    // the core at the two intermediate heights.
    let brace = |i, y| radial(i, 6) * (33. - (y - 11.) * 26. / 153.) + Vec3::Y * y;
    for y in [59., 110.] {
        for i in 0..6 {
            let a = brace(i, y);
            let b = brace((i + 1) % 6, y);
            member(m, a, b, 1.39, 1.18, STEEL, MID);
            member(
                m,
                a,
                radial(i, 6) * 8. + Vec3::Y * (y - 1.45),
                1.2,
                1.01,
                PORCELAIN,
                MID,
            );
        }
        collar(m, y - 1.78, 7., 10.3, 0.64, COPPER, MID);
    }
    for i in 0..20 {
        member(
            m,
            ring(i, 45.5, 1.),
            ring(i, 45.5, 12.),
            0.82,
            1.22,
            PORCELAIN,
            MID,
        );
    }
}

fn spiral(m: &mut Mesh) {
    let tier = |i: usize, t: f32, q: f32| {
        let f = i as f32;
        let r = 32. - f * 0.6;
        Mat3::from_rotation_y(t * FRAC_PI_2 + f * 0.084) * p(q * r, 14. * f + 13.9, r + 1.06)
    };
    for face in 0..4 {
        let side = face as f32;
        for j in 0..17 {
            let u = tier(j, side, -1.);
            let v = tier(j, side, 1.);
            let h = Vec3::Y * 0.61;
            let glass = Vec3::Y * 1.31;
            let normal = Mat3::from_rotation_y(side * FRAC_PI_2 + j as f32 * 0.084) * Vec3::Z;
            // Set each balustrade back from the corner so the next rotated
            // volume does not transit the guard. Its heavily exposed end is
            // pulled into a continuous helical brass spine.
            let a = u.lerp(v, 0.60) + h;
            let b = v + h;
            m.face([a, b, b + glass, a + glass], SEA_GLASS, MID);
            member(m, a + glass, b + glass, 0.33, 0.27, PORCELAIN, CLOSE);
            let spine = b + normal * 0.36;
            let foot = if j == 0 {
                spine - Vec3::Y * 14.51
            } else {
                let prev =
                    Mat3::from_rotation_y(side * FRAC_PI_2 + (j - 1) as f32 * 0.084) * Vec3::Z;
                tier(j - 1, side, 1.) + h + prev * 0.36
            };
            member(m, foot, spine, 1.29, 1.34, BRASS, FAR);
            // Narrow louvres recessed under the slab on the sheltered half.
            for f in [0.13, 0.29, 0.45] {
                let q = u.lerp(v, f) - normal * 0.69;
                member(
                    m,
                    q - Vec3::Y * 13.29,
                    q - Vec3::Y * 0.59,
                    0.51,
                    0.89,
                    STEEL,
                    MID,
                );
            }
        }
    }
    collar(m, 243.5, 17.1, 18.36, 0.48, GRAPHITE, MID);
    for i in 0..12 {
        let q = radial(i, 12) * 17.65 + Vec3::Y * 243.98;
        m.block(q, p(0.53, 0.36, 0.53), AMBER, CLOSE);
    }
}

fn wheel(m: &mut Mesh) {
    let center = Vec3::Y * 57.;
    let at = |i: usize, r: f32, z: f32| {
        let a = TAU * i as f32 / 56.;
        center + p(a.cos() * r, a.sin() * r, z)
    };
    for side in BOTH {
        for j in 0..56 {
            let k = (j + 1) % 56;
            let hub = at(j, 5.8, side * 5.);
            let rim = at(j, 46.56, side * 3.5);
            let brace = at(k, 46.56, side * 3.5);
            member(m, rim, brace, 0.54, 0.54, STEEL, MID);
            member(m, rim, at(k, 49., side * 3.5), 0.32, 0.32, PORCELAIN, CLOSE);
            if j % 2 == 0 {
                member(m, hub, rim, 0.21, 0.21, PORCELAIN, CLOSE);
                member(m, rim, at(k, 46.56, -side * 3.5), 0.33, 0.33, STEEL, CLOSE);
                // Vertical glass dividers and a rain visor on each gondola.
                let cabin = at(j, 49., 0.);
                if side > 0. {
                    m.block(
                        cabin + Vec3::Y * 1.61,
                        p(4.23, 0.28, 8.76),
                        PORCELAIN,
                        CLOSE,
                    );
                }
                for dx in [-1.72, 0., 1.72] {
                    m.block(
                        cabin + p(dx, -0.41, side * 4.08),
                        p(0.18, 1.48, 0.19),
                        GRAPHITE,
                        CLOSE,
                    );
                }
            }
            // Bronze hub discs with an inset annulus.
            let outer = at(j, 5.94, side * 5.15);
            let end = at(k, 5.94, side * 5.15);
            let mut band = [
                outer,
                end,
                at(k, 5.94, side * 4.14),
                at(j, 5.94, side * 4.14),
            ];
            if side > 0. {
                band.reverse()
            }
            m.face(band, BRASS, MID);
            let mut disk = [
                outer,
                end,
                at(k, 2.39, side * 5.15),
                at(j, 2.39, side * 5.15),
            ];
            if side < 0. {
                disk.reverse()
            }
            m.face(disk, COPPER, MID);
        }
        // Split loading pavilions clear of both the A-frame and the rim.
        for x in [-30., 30.] {
            let q = p(x, 3.025, side * 8.31);
            m.block(q, p(12.9, 4.19, 11.6), GLAZE, MID);
            m.block(q + Vec3::Y * 4.19, p(15.48, 0.58, 14.61), PORCELAIN, MID);
            m.block(q + Vec3::Y * 4.77, p(10.09, 0.41, 8.71), VENT, CLOSE);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn landmark_geometry_and_contact() {
        let mut all = Mesh::default();
        all.landmark_details();
        let mut count = 0;
        for (x, z, yaw, build) in SITES.into_iter().skip(5) {
            let mut mesh = Mesh::default();
            build(&mut mesh);
            let frame = Mat3::from_rotation_y(yaw);
            for (i, v) in mesh.vertices.iter().enumerate() {
                let q = Vec3::from_array(v.p);
                let world = Vec3::from_array(all.vertices[count + i].p);
                assert!((q - (frame.transpose() * (world - p(x, 22.755, z)))).length() < 0.002);
                assert!(
                    q.is_finite()
                        && q.x.abs() < 62.
                        && q.z.abs() < 49.
                        && q.y >= -0.2
                        && q.y < 365.,
                    "{x}: {q}"
                );
                assert!(Vec3::from_array(v.n).is_normalized());
                assert!([CLOSE, MID, FAR].contains(&v.part));
            }
            assert!(mesh.indices.len() > 1500);
            for t in mesh.indices.chunks_exact(3) {
                let q = |i: usize| Vec3::from_array(mesh.vertices[t[i] as usize].p);
                assert!(
                    (q(1) - q(0)).cross(q(2) - q(0)).length_squared() > 1e-7,
                    "{x} {t:?}"
                );
            }
            eprintln!(
                "Landmark {x} {z}: {} added triangles",
                mesh.indices.len() / 3
            );
            count += mesh.vertices.len();
        }
        assert_eq!(count, all.vertices.len());
        assert!(all.vertices.len() < 100_000);
        assert!(all.indices.len() < 150_000);
        eprintln!(
            "Total: {} vertices / {} triangles",
            count,
            all.indices.len() / 3
        );
    }
    #[test]
    fn twin_towers_keep_their_open_slot() {
        let mut m = Mesh::default();
        gateway(&mut m);
        for v in &m.vertices {
            let [x, y, _] = v.p;
            assert!(
                x.abs() >= 12.
                    || y < 30.
                    || (102.0..116.).contains(&y)
                    || (182.0..196.).contains(&y)
            );
        }
    }
}
