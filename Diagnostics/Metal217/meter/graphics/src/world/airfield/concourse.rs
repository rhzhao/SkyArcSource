//! Satellite terminal and apron furniture. Gate numbers, airliner axes
//! and jet bridges follow the same surveyed stand spacing.
use super::super::{expansion::trim, fleet::GATES};
use super::{Mesh, Vec3, FIXTURE};

type Paint = [f32; 4];
const ROOF: Paint = [0.72, 0.75, 0.77, 33.];
const TIN: Paint = [0.33, 0.392, 0.435, 0.];
const PANE: Paint = [0.034, 0.083, 0.11, 34.];
const RUBBER: Paint = [0.024, 0.028, 0.037, 0.];
const SIGNAL: Paint = [0.92, 0.29, 0.019, 0.];
const LIGHT: Paint = [1., 0.694, 0.36, 47.];
const WHITE: Paint = [0.918, 0.918, 0.85, 0.];
const YELLOW: Paint = [0.969, 0.564, 0.035, 0.];
const RED: Paint = [0.72, 0.049, 0.023, 0.];
use crate::world::APRON_CONCRETE;

fn stripe(m: &mut Mesh, p: Vec3, dx: f32, dz: f32, color: Paint) {
    let x = Vec3::X * dx * 0.5;
    let z = Vec3::Z * dz * 0.5;
    m.face([p - x - z, p - x + z, p + x + z, p + x - z], color, 3.52);
}

// Landside transfer hall. A continuous gallery links the staggered gates,
// with folded, standing-seam roof shells over each central check-in bay.
fn hall(m: &mut Mesh, z: f32, length: f32) {
    let base = Vec3::new(1454., 24.07, z);
    let first = m.vertices.len();
    let mut piece = |x, y, t, w, h, l, c| trim(m, base + Vec3::new(x, y, t), Vec3::new(w, h, l), c);
    piece(-21., 4., 0., 20., 8., length, TIN);
    piece(-21., 10.2, 0., 20., 4.4, length, PANE);
    piece(-21., 12.7, 0., 21., 0.6, length + 1., ROOF);
    piece(0., 6., 0., 48., 12., length - 36., TIN);
    piece(0., 15., 0., 48., 6., length - 36., PANE);
    piece(0., 18., 0., 53., 0.84, length - 30., ROOF);
    piece(27., 6., 0., 10., 0.8, length - 38., ROOF);
    piece(25., 5.55, 0., 4., 0.32, length - 40., LIGHT);
    for sign in [-1., 1.] {
        piece(0., 18.6, sign * (length * 0.5 - 63.), 32., 0.66, 51., PANE);
        for i in 0..6 {
            let p = sign * (length * 0.5 - 42. - i as f32 * 8.);
            piece(0., 19., p, 33., 0.55, 0.46, TIN);
        }
    }
    for k in -9..=9 {
        let t = k as f32 * (length - 46.) / 18.;
        piece(29., 3., t, 0.68, 6., 0.68, TIN);
        piece(24., 12., t, 0.9, 12., 0.8, ROOF);
    }
    piece(-5., 22., 0., 57., 8., 158., PANE);
    for i in -8..=8 {
        let t = i as f32 * 9.;
        piece(-33.7, 22., t, 1., 8., 0.84, TIN);
        piece(-34., 19., t, 0.9, 0.52, 7.9, LIGHT);
    }
    for v in &mut m.vertices[first..] {
        v.part = 3.53;
    }
    // Three crowned bays, separated by translucent roof lights.
    for bay in [-1., 0., 1.] {
        for k in 0..12 {
            let profile = |i: i32| {
                let t = i as f32 / 6. - 1.;
                let y = 26.1 + (1. - t * t) * (if bay == 0. { 12. } else { 8. });
                base + Vec3::new(-8., y, 52. * bay + 26. * t)
            };
            let a = profile(k);
            let b = profile(k + 1);
            let x = Vec3::X * 39.;
            let tone = if (4..8).contains(&k) { PANE } else { ROOF };
            m.face([a - x, b - x, b + x, a + x], tone, 3.53);
            for s in [-1., 1.] {
                let x = x * s;
                let wall = [
                    a + x,
                    b + x,
                    (b + x).with_y(base.y + 25.),
                    (a + x).with_y(base.y + 25.),
                ];
                m.face(
                    if s > 0. {
                        wall
                    } else {
                        [wall[3], wall[2], wall[1], wall[0]]
                    },
                    TIN,
                    3.53,
                );
            }
            if k % 2 == 0 {
                trim(m, a + Vec3::Y * 0.16, Vec3::new(79., 0.48, 0.46), ROOF);
            }
        }
    }
    // A loop curb for cabs and shuttle buses, flanked by covered stops.
    for s in [-1., 1.] {
        stripe(
            m,
            base + Vec3::new(47. + s * 7., 0.126, 0.),
            0.38,
            length - 40.,
            WHITE,
        );
        for i in -4..=4 {
            let t = i as f32 * (length - 68.) / 8.;
            let p = base + Vec3::new(61., 0., t);
            trim(
                m,
                p + Vec3::new(s * 2., 2.1, 0.),
                Vec3::new(0.44, 4.2, 0.44),
                TIN,
            );
            if s > 0. {
                trim(m, p + Vec3::Y * 4.4, Vec3::new(7., 0.52, 21.), ROOF);
                if i % 3 != 0 {
                    shuttle(m, p - Vec3::X * 6., i % 2 == 0);
                }
            }
        }
    }
    stripe(
        m,
        base + Vec3::new(47., 0.09, 0.),
        21.,
        length - 34.,
        [0.095, 0.109, 0.122, 48.],
    );
}

// Two axle airside bus or catering van. Local direction +Z.
fn shuttle(m: &mut Mesh, p: Vec3, bus: bool) {
    let l = if bus { 11. } else { 6.2 };
    let mut piece = |x, y, z, w, h, d, c| trim(m, p + Vec3::new(x, y, z), Vec3::new(w, h, d), c);
    for s in [-1., 1.] {
        piece(0., 0.46, s * l * 0.32, 2.54, 0.84, 0.91, RUBBER);
    }
    piece(0., 1.02, 0., 2.42, 1.1, l, ROOF);
    piece(
        0.,
        1.45,
        0.,
        2.46,
        0.32,
        l + 0.03,
        if bus { SIGNAL } else { TIN },
    );
    piece(0., 2.18, 0., 2.42, 1.20, l, PANE);
    piece(0., 2.94, 0., 2.46, 0.32, l, ROOF);
    piece(0., 3.26, -0.78, 1.64, 0.39, 2.6, TIN);
    if bus {
        for i in -3..=3 {
            piece(0., 2.2, i as f32 * 1.36, 2.46, 1.19, 0.09, FIXTURE);
        }
    } else {
        piece(0., 2.22, -0.94, 2.49, 2.36, 4.42, WHITE);
    }
}

fn stand(m: &mut Mesh, i: usize, z: f32) {
    let p = Vec3::new(1348., 24.07, z);
    let end = if i % 2 == 0 { 1384. } else { 1395. };
    // Numbered lead-in line, clearance edges and crossing for ground crew.
    let mark = |m: &mut Mesh, x, y, t, w, d, c| stripe(m, p + Vec3::new(x, y, t), w, d, c);
    for s in [-1., 1.] {
        mark(m, -3., 0.135, s * 24., 66., 0.42, RED);
        mark(m, -3., 0.137, s * 24.58, 66., 0.29, WHITE);
        mark(m, 29., 0.142, s * 13., 0.36, 22., RED);
        for j in 0..6 {
            mark(m, 25., 0.135, s * (8. + j as f32 * 2.7), 7., 0.36, YELLOW);
        }
    }
    for j in 0..5 {
        mark(
            m,
            8. + j as f32 * 1.45,
            0.175,
            0.,
            0.22,
            5. - j as f32 * 0.46,
            YELLOW,
        );
    }
    mark(m, -26., 0.13, 0., 7., 7., [0.067, 0.072, 0.083, 48.]);
    // Seven-segment stand numbers, read from a cockpit facing the terminal.
    let n = i + 1;
    for (j, digit) in [n / 10, n % 10].into_iter().enumerate() {
        let mask = [63, 6, 91, 79, 102, 109, 125, 7, 127, 111][digit];
        for (k, (dx, dz)) in [
            (2., 0.),
            (1., 1.),
            (-1., 1.),
            (-2., 0.),
            (-1., -1.),
            (1., -1.),
            (0., 0.),
        ]
        .into_iter()
        .enumerate()
        {
            if mask & (1 << k) != 0 {
                let (w, d) = if dz == 0. { (0.39, 2.36) } else { (1.77, 0.39) };
                mark(
                    m,
                    -26. + dx,
                    0.188,
                    (j as f32 - 0.5) * 3.1 + dz,
                    w,
                    d,
                    YELLOW,
                );
            }
        }
    }
    for j in -3..=3 {
        mark(m, 31. + 0.82 * j as f32, 0.14, 5., 0.51, 6., WHITE);
    }
    let first = m.vertices.len();
    let mut part = |x, y, t, w, h, d, c| trim(m, p + Vec3::new(x, y, t), Vec3::new(w, h, d), c);
    let span = end - 1361.;
    part(13. + span * 0.5, 5.02, -7., span, 1.65, 4.06, PANE);
    for j in 0..9 {
        part(
            13. + span * (j as f32 / 9.),
            5.04,
            -7.,
            0.28,
            2.,
            4.22,
            ROOF,
        );
    }
    part(13., 4.8, -2.21, 3.06, 3.24, 0.61, RUBBER);
    part(13., 6.83, -4.9, 3.92, 0.41, 6.12, ROOF);
    part(12.11, 1.85, -7., 0.41, 3.7, 0.62, TIN);
    part(12.11, 0.47, -7., 1.14, 0.93, 1.55, RUBBER);
    part(16., 6.08, -9.185, 3.6, 1.45, 0.22, YELLOW);
    // Baggage tractor with a short train of linked carts on the clear side.
    // Half-span is 18.79 m. Each train has a half-width of 0.97 m;
    // reserve 1.74 m to the tip and 1.50 m to the red boundary at 24 m.
    let t = if i % 2 == 0 { 21.5 } else { -21.5 };
    part(7.8, 0.52, t, 17., 0.18, 0.27, TIN);
    for k in 0..5 {
        let x = k as f32 * 3.9;
        for s in [-1., 1.] {
            part(x + s * 1.06, 0.35, t, 0.55, 0.62, 1.94, RUBBER);
        }
        part(x, 0.77, t, 3.47, 0.39, 1.79, FIXTURE);
        part(
            x,
            1.36,
            t,
            3.19,
            0.99,
            1.69,
            if k == 4 { SIGNAL } else { TIN },
        );
        if k == 4 {
            part(x + 0.38, 2.23, t, 1.38, 1.06, 1.67, PANE);
            part(x + 0.38, 2.79, t, 1.58, 0.15, 1.83, WHITE);
        } else if (k + i) % 3 != 0 {
            part(x, 2.06, t, 2.65, 0.52, 1.48, ROOF);
        }
    }
    // At day and night, the mast is easy to pick out from across the strip.
    part(26., 10., -22., 0.57, 20., 0.57, TIN);
    part(26., 20.2, -22., 1.2, 0.7, 6.3, FIXTURE);
    for k in -2..=2 {
        part(25.32, 20.12, -22. + k as f32 * 1.25, 0.32, 0.7, 1.07, LIGHT);
    }
    for v in &mut m.vertices[first..] {
        v.part = 3.52;
    }
    shuttle(m, p + Vec3::new(21., 0.07, 12.), i % 3 == 1);
    if i % 2 == 0 {
        shuttle(m, p + Vec3::new(9., 0.07, -14.), false);
    }
}

pub(super) fn build(m: &mut Mesh) {
    for (x, z, color) in [
        // Offset along the first stand to clear the south cross-taxi fillet.
        (1324.8, 5855., SIGNAL),
        (1325., 5917., [0.019, 0.28, 0.51, 0.]),
        (1328., 5979., RED),
        (1322., 6055., [0.04, 0.33, 0.29, 0.]),
        (1325., 6335., SIGNAL),
        (1322., 6515., [0.022, 0.13, 0.37, 0.]),
    ] {
        let first = m.indices.len();
        regional(m, x, z, color);
        m.day_site(first, "airport-regional", Vec3::new(x, 24.1, z), 0);
    }
    for (z, length) in [(5048., 320.), (7210., 384.)] {
        let first = m.indices.len();
        hall(m, z, length);
        m.day_site(first, "airport-hall", Vec3::new(1454., 24.07, z), 0);
        // Continuous apron over the service grid. Stop beyond the taxiway fillet.
        m.block(
            Vec3::new(1348., 23.96, z),
            Vec3::new(78., 0.22, length),
            APRON_CONCRETE,
            3.53,
        );
        for i in 0..(length as i32 / 8) {
            stripe(
                m,
                Vec3::new(1312., 24.21, z - length * 0.5 + 4. + i as f32 * 8.),
                0.3,
                4.,
                WHITE,
            );
        }
    }
    for (i, z) in GATES.into_iter().enumerate() {
        let first = m.indices.len();
        stand(m, i, z);
        m.day_site(first, "airport-stand", Vec3::new(1348., 24.1, z), 0);
    }
}

// Regional stands along the original halls have only 42 m of apron depth.
// A separate short regional jet fits the jetway while the larger 42 remains
// at the deeper satellite berths. All dimensions here are in metres.
fn regional(m: &mut Mesh, gate_x: f32, z: f32, accent: Paint) {
    let p = Vec3::new(gate_x - 9., 24.1, z);
    let fin = [accent[0], accent[1], accent[2], 0.];
    let far = 3.53;
    let fuselage = |x: f32, h: f32, r: f32, i: i32| {
        let (s, c) = (i as f32 * std::f32::consts::TAU / 12.).sin_cos();
        p + Vec3::new(x, h + r * c, r * s)
    };
    let sections = [
        (-13.2, 3.4, 0.12),
        (-10., 3., 0.81),
        (-7., 2.68, 1.26),
        (8.7, 2.68, 1.26),
        (10., 2.58, 1.09),
        (11.35, 2.26, 0.58),
        (12., 2.22, 0.034),
    ];
    for (j, ab) in sections.windows(2).enumerate() {
        let [(x, h, r), (a, b, c)] = [ab[0], ab[1]];
        for i in 0..12 {
            let paint = if j == 0 {
                fin
            } else if j == 4 && (i < 2 || i >= 10) {
                PANE
            } else if i == 4 || i == 7 {
                fin
            } else if (5..=6).contains(&i) {
                TIN
            } else {
                WHITE
            };
            m.face(
                [
                    fuselage(x, h, r, i),
                    fuselage(x, h, r, i + 1),
                    fuselage(a, b, c, i + 1),
                    fuselage(a, b, c, i),
                ],
                paint,
                far,
            );
        }
    }
    for s in [-1., 1.] {
        let q = |x, y, t| p + Vec3::new(x, y, s * t);
        // Shell on both sides of each lifting surface keeps the silhouette
        // intact when approaching the stand from either direction.
        let mut panel = |v: [Vec3; 4], paint| {
            m.face(v, paint, far);
            m.face([v[3], v[2], v[1], v[0]], paint, far);
        };
        panel(
            [
                q(-2.9, 1.96, 0.77),
                q(1.9, 1.93, 0.77),
                q(-3.33, 2.66, 11.5),
                q(-4.93, 2.72, 11.5),
            ],
            ROOF,
        );
        panel(
            [
                q(-4.93, 2.72, 11.5),
                q(-3.33, 2.66, 11.5),
                q(-4., 3.8, 11.9),
                q(-4.75, 3.85, 11.9),
            ],
            fin,
        );
        panel(
            [
                q(-12.5, 6.8, 0.),
                q(-10., 6.8, 0.),
                q(-12.38, 6.95, 4.4),
                q(-13.62, 6.95, 4.4),
            ],
            ROOF,
        );
        panel(
            [
                q(-11.95, 3.4, 0.09),
                q(-7.2, 3.43, 0.09),
                q(-10.68, 6.84, 0.09),
                q(-12.57, 6.84, 0.09),
            ],
            fin,
        );
        for j in 0..19 {
            let x = -5.6 + j as f32 * 0.73;
            panel(
                [
                    q(x, 2.75, 1.255),
                    q(x + 0.34, 2.75, 1.255),
                    q(x + 0.34, 3.16, 1.15),
                    q(x, 3.16, 1.15),
                ],
                PANE,
            );
        }
        trim(m, q(-1.25, 0.53, 1.7), Vec3::new(0.21, 1.43, 0.21), FIXTURE);
        trim(m, q(-1.25, 0.36, 1.7), Vec3::new(0.82, 0.72, 0.63), RUBBER);
        trim(m, q(-7.6, 3.12, 1.4), Vec3::new(1.7, 0.31, 1.4), ROOF);
        let fan = |x: f32, i: i32, r: f32| {
            let (sn, cs) = (i as f32 * std::f32::consts::TAU / 10.).sin_cos();
            q(x, 3.12 + r * cs, 2.02 + r * sn)
        };
        for i in 0..10 {
            for (x, r, u, t, paint) in [
                (-9.7, 0.43, -8.7, 0.64, TIN),
                (-8.7, 0.64, -5.98, 0.66, fin),
                (-5.98, 0.66, -5.99, 0.03, RUBBER),
            ] {
                let a = [
                    fan(x, i, r),
                    fan(x, i + 1, r),
                    fan(u, i + 1, t),
                    fan(u, i, t),
                ];
                m.face(
                    if s > 0. { a } else { [a[3], a[2], a[1], a[0]] },
                    paint,
                    far,
                );
            }
        }
    }
    trim(
        m,
        p + Vec3::new(8.6, 0.77, 0.),
        Vec3::new(0.2, 1.48, 0.21),
        TIN,
    );
    trim(
        m,
        p + Vec3::new(8.6, 0.25, 0.),
        Vec3::new(0.52, 0.5, 0.47),
        RUBBER,
    );
    trim(
        m,
        p + Vec3::new(9., 3.25, 2.34),
        Vec3::new(2.12, 2.13, 2.55),
        FIXTURE,
    );
}
