//! Small work yards on the solid quay, inland of the floating berths.
use super::{
    pad, point, profile, tri, Mesh, Paint, Vec3, AMBER, DARK, IVORY, LAMP, LANDINGS, RED, STONE,
    TIMBER, WOOD,
};

const SEA_GREEN: Paint = [0.017, 0.31, 0.235, 0.];
const BLUE: Paint = [0.028, 0.176, 0.33, 0.];
const COPPER: Paint = [0.587, 0.26, 0.063, 0.];
const ICE: Paint = [0.69, 0.84, 0.9, 0.];

// Forked tail and two facets along the lateral line. The same silhouette
// appears on shop signs and on the stockfish hanging by their tails.
fn fish(m: &mut Mesh, tail: Vec3, axis: Vec3, flank: Vec3, hide: Paint, belly: Paint) {
    let neck = tail + axis * 0.24;
    let middle = tail + axis * 0.64;
    let nose = tail + axis;
    let fold = axis.cross(flank).normalize() * 0.055;
    tri(m, [tail - flank, neck, tail + flank], hide, 3.);
    for (side, color) in [(1., hide), (-1., belly)] {
        let mut rim = [neck, nose, middle + flank * side - fold];
        if side < 0. {
            rim.reverse();
        }
        tri(m, rim, color, 3.);
    }
}

fn stall(m: &mut Mesh, p: Vec3, front: f32, dye: Paint) {
    let at = |x: f32, h: f32, z: f32| p + Vec3::new(x, h, z);
    for x in [-2.55, 2.55] {
        for z in [-2.1, 2.1] {
            m.block(at(x, 0., z), Vec3::new(0.16, 2.57, 0.16), TIMBER, WOOD);
        }
    }
    // Pitched canvas with a short scalloped valance along the eaves.
    for i in 0..7 {
        let color = if i % 2 == 0 { dye } else { IVORY };
        let x = (i - 3) as f32 * 0.86;
        for s in [-1., 1.] {
            let a = at(x - s * 0.43, 2.36, s * 2.75);
            let b = at(x + s * 0.43, 2.36, s * 2.75);
            m.face(
                [at(x - s * 0.43, 3.23, 0.), a, b, at(x + s * 0.43, 3.23, 0.)],
                color,
                3.,
            );
            tri(m, [a, (a + b) * 0.5 - Vec3::Y * 0.31, b], color, 3.);
        }
    }
    let rail = at(0., 1.86, 2.1 * front);
    m.block(rail, Vec3::new(5.24, 0.53, 0.14), DARK, 3.);
    fish(
        m,
        rail + Vec3::new(-front * 1.04, 0.25, 0.15 * front),
        Vec3::X * front * 2.08,
        Vec3::Y * 0.215,
        ICE,
        AMBER,
    );
    m.block(
        at(0., 0., 1.41 * front),
        Vec3::new(4.88, 0.79, 1.13),
        TIMBER,
        WOOD,
    );
    m.block(
        at(0., 0.79, 1.41 * front),
        Vec3::new(5., 0.1, 1.26),
        IVORY,
        3.,
    );
    for i in -1..=1 {
        let crate_base = at(i as f32 * 1.53, 0.89, 1.41 * front);
        m.block(crate_base, Vec3::new(1.39, 0.22, 0.88), dye, 3.);
        pad(m, crate_base + Vec3::Y * 0.224, 1.23, 0.74, ICE);
        fish(
            m,
            crate_base + Vec3::new(-0.54, 0.284, 0.),
            Vec3::X * 1.08,
            -Vec3::Z * 0.185,
            BLUE,
            STONE,
        );
    }
}

fn drying_rack(m: &mut Mesh, p: Vec3, group: i32) {
    let ridge = p + Vec3::Y * 4.4;
    m.block(ridge, Vec3::new(0.35, 0.28, 14.), TIMBER, WOOD);
    for s in [-1., 1.] {
        let foot = p + Vec3::X * s * 3.;
        for n in -2..=2 {
            let dz = Vec3::Z * n as f32 * 3.1;
            let a = foot + dz;
            let b = ridge + dz;
            let side = (b - a).normalize().cross(Vec3::Z);
            let cross = [side, Vec3::Z, -side, -Vec3::Z];
            for j in 0..4 {
                let u = cross[j] * 0.19;
                let v = cross[(j + 1) % 4] * 0.19;
                m.face([a + u, a + v, b + v, b + u], TIMBER, WOOD);
            }
        }
        for t in [0.5, 0.81] {
            let rail = foot.lerp(ridge, t);
            m.block(rail, Vec3::new(0.19, 0.16, 13.5), COPPER, WOOD);
            for j in -5..=5 {
                let seed = (j + 5) * 3 + group;
                if seed % 7 == 0 {
                    continue;
                }
                let tail = rail + Vec3::Z * (j as f32 + 0.5) + Vec3::X * 0.064 * s;
                fish(
                    m,
                    tail,
                    -Vec3::Y * (0.87 + (seed % 4) as f32 * 0.083),
                    -Vec3::Z * 0.17 * s,
                    if seed % 3 == 0 { TIMBER } else { COPPER },
                    IVORY,
                );
            }
        }
    }
}

pub(super) fn quayside(m: &mut Mesh) {
    for row in [-1., 1.] {
        for (i, dye) in [BLUE, RED, SEA_GREEN, AMBER].into_iter().enumerate() {
            stall(
                m,
                point(-10. + row * (i as f32 - 1.5) * 8., 2.84, row * 9.8),
                -row,
                dye,
            );
        }
    }
    for group in 0..5 {
        drying_rack(m, point(-22. + group as f32 * 8., 2.84, -143.), group);
    }
    for z in LANDINGS {
        for side in [-1., 1.] {
            let p = point(-30., 2.84, z + side * 6.3);
            profile(
                m,
                p,
                &[
                    (0., 0.62, DARK, 3.),
                    (0.13, 0.62, STONE, 3.),
                    (0.17, 0.35, DARK, 3.),
                    (0.77, 0.35, DARK, 3.),
                    (0.84, 0.54, AMBER, 3.),
                    (0.99, 0.54, AMBER, 3.),
                    (0.99, 0., AMBER, 3.),
                ],
                7,
            );
        }
    }
}

// Leave a 9 m clear route for fish lorries. The only geometry in the
// middle is the flush compass rose and the inlaid direction indicators.
fn wayfinding(m: &mut Mesh) {
    let p = point(-10., 2.856, 0.);
    let arc = |index: i32, r: f32| {
        let (s, c) = (std::f32::consts::TAU * index as f32 / 32.).sin_cos();
        p + Vec3::new(s * r, 0., c * r)
    };
    for i in 0..32 {
        m.face(
            [
                arc(i, 3.81),
                arc(i + 1, 3.81),
                arc(i + 1, 3.57),
                arc(i, 3.57),
            ],
            if i % 4 < 2 { IVORY } else { BLUE },
            3.,
        );
        tri(
            m,
            [p, arc(i, 3.57), arc(i + 1, 3.57)],
            [0.058, 0.155, 0.165, 0.],
            3.,
        );
    }
    for i in 0..8 {
        let r = if i % 2 == 0 { 3.36 } else { 2.13 };
        let top = Vec3::Y * 0.012;
        for s in [-1, 1] {
            let mut points = [p + top, arc(i * 4, r) + top, arc(i * 4 + s * 2, 0.89) + top];
            if s < 0 {
                points.reverse();
            }
            tri(
                m,
                points,
                if s < 0 {
                    IVORY
                } else if i == 4 {
                    RED
                } else {
                    AMBER
                },
                3.,
            );
        }
    }
    for side in [-1., 1.] {
        let strip = point(-10., 2.851, 4.13 * side);
        pad(m, strip, 40., 0.083, IVORY);
        for i in -5..=5 {
            let a = strip + Vec3::X * i as f32 * 3.4;
            pad(m, a - Vec3::Z * side * 0.21, 1.53, 0.16, AMBER);
        }
    }
}

fn bench(m: &mut Mesh, p: Vec3, s: f32) {
    for x in [-0.78, 0.78] {
        m.block(p + Vec3::X * x, Vec3::new(0.11, 0.44, 0.65), DARK, 3.);
        m.block(
            p + Vec3::new(x, 0.45, s * 0.319),
            Vec3::new(0.11, 0.58, 0.09),
            DARK,
            3.,
        );
    }
    for j in -1..=1 {
        m.block(
            p + Vec3::new(0., 0.44, j as f32 * 0.193),
            Vec3::new(2.2, 0.084, 0.167),
            COPPER,
            WOOD,
        );
    }
    for h in [0.64, 0.87] {
        m.block(
            p + Vec3::new(0., h, s * 0.26),
            Vec3::new(2.2, 0.188, 0.095),
            TIMBER,
            WOOD,
        );
    }
}

fn planter(m: &mut Mesh, p: Vec3, dye: Paint) {
    let green = [0.062, 0.238, 0.052, 0.];
    profile(
        m,
        p,
        &[
            (0., 0.37, STONE, 3.),
            (0.53, 0.51, TIMBER, WOOD),
            (0.6, 0.54, DARK, 3.),
            (0.64, 0.52, IVORY, 3.),
            (0.83, 0.55, green, 3.),
            (1.12, 0., green, 3.),
        ],
        7,
    );
    for (i, x) in [-0.275, 0.024, 0.263].into_iter().enumerate() {
        let q = p + Vec3::new(x, 0.91, if i % 2 == 0 { -0.16 } else { 0.14 });
        profile(
            m,
            q,
            &[
                (0., 0.123, dye, 3.),
                (0.19, 0.148, dye, 3.),
                (0.31, 0., if i == 0 { IVORY } else { dye }, 3.),
            ],
            5,
        );
    }
}

fn porter_cart(m: &mut Mesh, p: Vec3) {
    for s in [-1., 1.] {
        for x in [-0.53, 0.53] {
            let axle = p + Vec3::new(x, 0.206, s * 0.399);
            let rim = |i: i32| {
                let (u, v) = (i as f32 * std::f32::consts::TAU / 8.).sin_cos();
                axle + Vec3::new(v * 0.207, u * 0.207, 0.)
            };
            for i in 0..8 {
                let outer = Vec3::Z * s * 0.084;
                tri(
                    m,
                    [axle + outer, rim(i) + outer, rim(i + 1) + outer],
                    DARK,
                    3.,
                );
                m.face(
                    [rim(i), rim(i + 1), rim(i + 1) + outer, rim(i) + outer],
                    DARK,
                    3.,
                );
            }
        }
        m.block(
            p + Vec3::new(0.73, 0.32, s * 0.341),
            Vec3::new(0.075, 0.76, 0.074),
            DARK,
            3.,
        );
    }
    m.block(
        p + Vec3::new(0.73, 1., 0.),
        Vec3::new(0.088, 0.096, 0.84),
        RED,
        3.,
    );
    m.block(p + Vec3::Y * 0.29, Vec3::new(1.6, 0.17, 0.81), TIMBER, WOOD);
    for x in [-0.423, 0.296] {
        let q = p + Vec3::new(x, 0.46, 0.);
        profile(
            m,
            q,
            &[
                (0., 0.234, COPPER, WOOD),
                (0.38, 0.336, COPPER, WOOD),
                (0.43, 0.354, IVORY, 3.),
                (0.46, 0.309, TIMBER, WOOD),
                (0.48, 0., if x < 0. { AMBER } else { RED }, 3.),
            ],
            8,
        );
    }
}

fn directory(m: &mut Mesh, p: Vec3) {
    for sign in [-1., 1.] {
        m.block(
            p + Vec3::Z * sign * 0.674,
            Vec3::new(0.14, 2.32, 0.16),
            TIMBER,
            WOOD,
        );
    }
    m.block(p + Vec3::Y * 0.72, Vec3::new(0.094, 1.43, 1.29), BLUE, 3.);
    m.block(
        p + Vec3::Y * 2.21,
        Vec3::new(0.57, 0.15, 1.71),
        SEA_GREEN,
        3.,
    );
    m.block(
        p + Vec3::new(-0.16, 2.11, 0.),
        Vec3::new(0.109, 0.115, 0.82),
        LAMP,
        4.,
    );
    // Waterfront diagram: all five jetties and a contrasting "you are here".
    let map = |m: &mut Mesh, x, y, z, h, w, c| {
        m.block(p + Vec3::new(x, y, z), Vec3::new(0.022, h, w), c, 3.)
    };
    map(m, -0.054, 0.85, 0.251, 1.13, 0.16, IVORY);
    for i in -2..=2 {
        map(
            m,
            -0.054,
            1.394 + i as f32 * 0.235,
            -0.094,
            0.063,
            0.53,
            IVORY,
        );
    }
    map(m, -0.075, 1.35, -0.34, 0.158, 0.155, AMBER);
}

pub(super) fn promenade(m: &mut Mesh) {
    wayfinding(m);
    for s in [-1., 1.] {
        let at = |x: f32| point(x, 2.84, s * 5.64);
        for x in [-22., -6., 2.] {
            planter(m, at(x - 0.94 * s), if x < -10. { RED } else { AMBER });
        }
        bench(m, at(-18.), s);
        bench(m, at(-2.), s);
        porter_cart(m, at(-11. + s * 1.9));
        directory(m, at(6.2));
    }
}

#[cfg(test)]
mod tests {
    use super::super::{COAST, MID};
    use super::*;

    #[test]
    fn all_furniture_keeps_the_middle_nine_metres_clear() {
        let mut mesh = Mesh::default();
        promenade(&mut mesh);
        for v in &mesh.vertices {
            let [x, h, z] = v.p;
            let (u, w) = (x - COAST, (z - MID).abs());
            assert!((-31.0..10.5).contains(&u) && w < 6.75);
            if h > 2.88 {
                assert!(w > 4.5);
            }
        }
    }

    #[test]
    fn market_and_racks_leave_the_pier_approaches_and_flight_deck_clear() {
        let mut mesh = Mesh::default();
        quayside(&mut mesh);
        for v in &mesh.vertices {
            let [x, h, z] = v.p;
            let (u, w) = (x - COAST, z - MID);
            assert!(
                (-32.0..14.).contains(&u) && (2.6..8.).contains(&h),
                "{:?}",
                v.p
            );
            assert!(LANDINGS.iter().all(|z| (w - z).abs() > 4.5), "{:?}", v.p);
            assert!((w - 50.).abs() > 30.);
            assert!(u < -28. || w.abs() < 14. || (-152.0..-134.).contains(&w));
        }
    }
}
