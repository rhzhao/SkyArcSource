//! Northsound. A sheltered harbour, a village on a marine terrace and an airfield.
//! The quays, drying frames and pitched boathouses draw on Lofoten's rorbuer.
//! Coordinates and street layout are original. See visitlofoten.com/en/destination/henningsvaer/.
//! All geometry goes through the ordinary opaque neighbourhood and shadow batches.
use super::{bed, Dice, Mesh, Vec3, Vertex};
use glam::Vec2;
use sky_world::{FJORD_ELEVATION, FJORD_FIELD, VILLAGE};
use std::f32::consts::TAU;

mod courtyard;
mod market;

type Paint = [f32; 4];
const WOOD: f32 = 85.;
const LAMP: Paint = [0.96, 0.69, 0.37, 0.];
const COAST: f32 = VILLAGE[0] - 384.;
const MID: f32 = VILLAGE[1];
const LANDINGS: [f32; 5] = [-256., -128., 0., 128., 256.];
const DARK: Paint = [0.045, 0.067, 0.083, 0.];
const STONE: Paint = [0.285, 0.309, 0.327, 0.];
const GLASS: Paint = [0.035, 0.136, 0.18, 0.];
const IVORY: Paint = [0.866, 0.821, 0.692, 0.];
const TIMBER: Paint = [0.311, 0.164, 0.081, 0.];
const AMBER: Paint = [0.868, 0.452, 0.033, 0.];
const RED: Paint = [0.65, 0.043, 0.021, 0.];
const GABLES: [Paint; 12] = [
    [0.45, 0.036, 0.021, 0.78],
    [0.764, 0.667, 0.526, 0.87],
    [0.86, 0.435, 0.06, 0.64],
    [0.325, 0.41, 0.393, 0.45],
    [0.21, 0.092, 0.046, 0.86],
    [0.717, 0.747, 0.716, 0.3],
    [0.641, 0.093, 0.032, 0.85],
    [0.226, 0.293, 0.31, 0.81],
    [0.88, 0.633, 0.371, 0.47],
    [0.69, 0.536, 0.454, 0.90],
    [0.167, 0.235, 0.226, 0.77],
    [0.111, 0.181, 0.266, 0.58],
];
const TILES: [Paint; 6] = [
    DARK,
    [0.184, 0.23, 0.264, 0.],
    [0.1, 0.14, 0.135, 0.],
    [0.384, 0.085, 0.032, 0.],
    [0.224, 0.25, 0.153, 0.],
    [0.408, 0.409, 0.368, 0.],
];
fn point(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3::new(COAST + x, y, MID + z)
}
fn on_land(p: Vec2) -> Vec3 {
    point(p.x, bed(COAST + p.x, MID + p.y), p.y)
}

// x and z are full side vectors, p is the centre of the base. Rotate the bases
// with the roads, never shear an axis-aligned box to fit between parcels.
fn box_at(m: &mut Mesh, p: Vec3, x: Vec3, z: Vec3, h: f32, c: Paint, k: f32) {
    m.reflector(
        p + Vec3::Y * (h * 0.5),
        Vec3::new(x.length(), h, z.length()),
        x,
        c,
    );
    let (x, z, y) = (x * 0.5, z * 0.5, Vec3::Y * h);
    for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
        m.face([p + a + b, p + a - b, p + a - b + y, p + a + b + y], c, k);
    }
    m.face(
        [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
        c,
        k,
    );
}
fn pad(m: &mut Mesh, p: Vec3, w: f32, d: f32, c: Paint) {
    let x = Vec3::X * (w * 0.5);
    let z = Vec3::Z * (d * 0.5);
    m.face([p - x - z, p - x + z, p + x + z, p + x - z], c, 3.);
}
// Pitched gables and tapered caps use triangles. Avoid the duplicated
// corner and zero-area second primitive produced by a collapsed quad.
fn tri(m: &mut Mesh, p: [Vec3; 3], paint: Paint, part: f32) {
    let base = m.vertices.len() as u32;
    let n = (p[1] - p[0]).cross(p[2] - p[0]).normalize().to_array();
    m.vertices.extend(p.map(|v| Vertex {
        p: v.to_array(),
        n,
        paint,
        part,
    }));
    m.indices.extend([base, base + 1, base + 2]);
}
fn profile(m: &mut Mesh, p: Vec3, rings: &[(f32, f32, Paint, f32)], sides: usize) {
    for n in 0..sides {
        let radial = |a: usize| {
            let (s, c) = (TAU * (a % sides) as f32 / sides as f32).sin_cos();
            Vec3::new(c, 0., s)
        };
        let (current, next) = (radial(n), radial(n + 1));
        let at = |v: Vec3, h: f32, r: f32| p + v * r + Vec3::Y * h;
        for edge in rings.windows(2) {
            let [(y, w, _, _), (z, d, c, k)] = [edge[0], edge[1]];
            let a = at(next, y, w);
            let b = at(current, y, w);
            let apex = at(current, z, d);
            if d == 0. {
                tri(m, [a, b, apex], c, k);
            } else {
                m.face([a, b, apex, at(next, z, d)], c, k);
            }
        }
    }
}

// Distinct roadside profiles. Short transverse ridges, lantern windows and
// asymmetrical extensions make it possible to read the district from above.
#[derive(Clone, Copy)]
struct Cottage {
    width: f32,
    length: f32,
    wall: f32,
    rise: f32,
}
const HOMES: [Cottage; 12] = {
    const fn house(width: f32, length: f32, wall: f32, rise: f32) -> Cottage {
        Cottage {
            width,
            length,
            wall,
            rise,
        }
    }
    [
        house(9., 14., 5.9, 4.),
        house(12., 16., 8.2, 3.7),
        house(8., 18., 5.3, 3.9),
        house(13., 12., 6.9, 5.8),
        house(16., 20., 11.8, 3.8),
        house(10., 11., 4.8, 3.2),
        house(11., 17., 8.7, 5.1),
        house(15., 17., 8.6, 2.4),
        house(9., 12., 6.9, 4.1),
        house(12., 17., 5.8, 4.2),
        house(11., 14., 9.4, 4.5),
        house(13., 19., 5.8, 3.1),
    ]
};

#[allow(clippy::too_many_arguments)]
fn gable(
    m: &mut Mesh,
    p: Vec3,
    tangent: Vec3,
    shape: Cottage,
    wall: Paint,
    roof: Paint,
    form: usize,
) {
    let first_index = m.indices.len();
    let Cottage {
        width: w,
        length: d,
        wall: h,
        rise: r,
    } = shape;
    let u = tangent;
    let v = u.cross(Vec3::Y);
    let y = Vec3::Y;
    let at = |a: f32, b: f32, c: f32| p + u * a + y * b + v * c;
    let industrial = form >= 12;
    box_at(
        m,
        p,
        u * w,
        v * d,
        h,
        wall,
        if industrial { 9. } else { 1. },
    );
    let e = w * 0.5;
    let b = d * 0.5;
    let offset = if form == 2 || form == 7 {
        w * 0.143
    } else {
        0.
    };
    for i in [-1., 1.] {
        let a = i * (b + 0.53);
        let top = at(offset, h + r, a);
        let gutter = i * (e + 0.44);
        m.face(
            [
                top,
                at(gutter, h - 0.14, a),
                at(gutter, h - 0.14, -a),
                at(offset, h + r, -a),
            ],
            roof,
            9.,
        );
        // Bargeboards are narrow solid strips under each overhang.
        let front = i * b;
        let crown = at(offset, h + r - 0.032, front);
        tri(
            m,
            [
                at(-e * i, h - 0.11, front),
                at(e * i, h - 0.11, front),
                crown,
            ],
            wall,
            9.,
        );
        if industrial || matches!(form % 3, 0) {
            let low = at(gutter, h - 0.14, a);
            m.face(
                [
                    at(gutter, h - 0.42, -a),
                    at(gutter, h - 0.14, -a),
                    low,
                    low - y * 0.28,
                ],
                IVORY,
                3.,
            );
        }
        if industrial {
            let depth = front + i * 0.12;
            let opening = (w * 0.53).min(11.);
            let high = (h * 0.71).min(8.);
            m.face(
                [
                    at(-opening * 0.5 * i, 0., depth),
                    at(opening * 0.5 * i, 0., depth),
                    at(opening * 0.5 * i, high, depth),
                    at(-opening * 0.5 * i, high, depth),
                ],
                DARK,
                9.,
            );
            box_at(
                m,
                at(0., high, front),
                u * (opening + 1.1),
                v * 1.8,
                0.36,
                IVORY,
                3.,
            );
            box_at(
                m,
                at(0., h + 0.12, front),
                u * (w * 0.35),
                v * 0.46,
                0.87,
                GLASS,
                8.,
            );
        }
    }
    if industrial {
        // Raised strip skylight.
        box_at(
            m,
            at(0., h + r - 0.52, 0.),
            u * 2.4,
            v * (d * 0.73),
            0.97,
            GLASS,
            8.,
        );
        return;
    }
    match form {
        0 | 3 | 5 | 8 => {
            box_at(
                m,
                at(w * 0.19, h + r * 0.37, -d * 0.2),
                u * 1.04,
                v * 1.11,
                r * 0.73,
                TIMBER,
                9.,
            );
        }
        1 | 6 | 10 => {
            box_at(
                m,
                at(0., h * 0.49, b + 0.47),
                u * (w * 0.77),
                v * 1.9,
                0.38,
                IVORY,
                3.,
            );
            box_at(
                m,
                at(0., h * 0.49 + 0.38, b + 1.31),
                u * (w * 0.77),
                v * 0.18,
                1.04,
                GLASS,
                8.,
            );
        }
        4 | 7 | 9 | 11 => {
            box_at(
                m,
                at(e - 0.3, 0., d * 0.1),
                u * 4.1,
                v * (d * 0.56),
                h * 0.56,
                wall,
                1.,
            );
            box_at(
                m,
                at(e - 0.3, h * 0.56, d * 0.1),
                u * 4.58,
                v * (d * 0.6),
                0.48,
                roof,
                3.,
            );
        }
        _ => {}
    }
    m.day_site(first_index, "gable", p, form as u32);
}

// Road centre-lines in local metres. The airport road bends around the
// church hillside, while the quay stays parallel to the landing stages.
fn lane_x(i: usize, z: f32) -> f32 {
    match i {
        0 => 48. + 6. * (z * 0.009).sin(),
        1 => 133. + 17. * (z * 0.007).cos() + 8. * (z * 0.015).sin(),
        2 => 242. + 31. * (z * 0.006).sin() + 14. * (z * 0.011).cos(),
        3 => 361. + 31. * (z * 0.005).sin() + 14. * (z * 0.012).cos(),
        4 => 475. + 31. * (z * 0.0064).sin() + 19. * (z * 0.013).cos(),
        5 => 582. + 35. * (z * 0.007).sin() + 17. * (z * 0.011).cos(),
        _ => 676. + 23. * (z * 0.009).cos(),
    }
}
fn cross_z(i: usize, x: f32) -> f32 {
    [-467., -274., -126., 47., 202., 371., 503.][i]
        + [40., 29., -47., -65., 53., -19., 30.][i] * (x * 0.0078).sin()
}
fn spine(i: usize, t: f32) -> Vec2 {
    Vec2::new(lane_x(i, t), t)
}
fn cross(i: usize, t: f32) -> Vec2 {
    Vec2::new(t, cross_z(i, t))
}
fn spine_span(i: usize) -> (f32, f32) {
    [
        (-437., 432.),
        (-499., 472.),
        (-531., 497.),
        (-516., 454.),
        (-497., 503.),
        (-392., 514.),
        (-327., 372.),
    ][i]
}
fn cross_span(i: usize) -> (f32, f32) {
    [
        (114., 494.),
        (44., 655.),
        (42., 574.),
        (49., 747.),
        (53., 679.),
        (47., 589.),
        (496., 584.),
    ][i]
}

fn road(m: &mut Mesh, f: impl Fn(f32) -> Vec2, range: (f32, f32), artery: bool, crossing: bool) {
    let span = range.1 - range.0;
    let n = (span / 9.).ceil() as usize;
    let half = if artery { 5.3 } else { 3.65 };
    let level = if crossing { 0.24 } else { 0.13 };
    let rim = half + if artery { 1.72 } else { 0.88 };
    let sample = |i: usize| {
        let t = range.0 + span * i as f32 / n as f32;
        let center = f(t);
        let side = (f(t + 0.3) - f(t - 0.3)).normalize().perp();
        [rim, half, -half, -rim].map(|s| on_land(center + side * s) + Vec3::Y * level)
    };
    let pavement = [0.064, 0.078, 0.086, 0.];
    let mut row = sample(0);
    for i in 0..n {
        let next = sample(i + 1);
        for strip in 0..3 {
            m.face(
                [row[strip], next[strip], next[strip + 1], row[strip + 1]],
                if strip == 1 { pavement } else { STONE },
                3.,
            );
        }
        if artery && i % 2 == 0 {
            let lift = Vec3::Y * 0.037;
            let dash = |r: [Vec3; 4], s: f32| r[1].lerp(r[2], 0.5 + s * 0.07 / half) + lift;
            m.face(
                [
                    dash(row, -1.),
                    dash(next, -1.),
                    dash(next, 1.),
                    dash(row, 1.),
                ],
                IVORY,
                3.,
            );
        }
        row = next;
    }
}

// Narrow vernacular lots on both sides of each street, aligned to its
// tangent. Gardens replace unbuildable wedges between converging streets.
fn village(
    m: &mut Mesh,
    mut record: impl FnMut(Vec3, Vec3, Cottage),
) -> ([u16; 12], Vec<courtyard::Porch>) {
    let mut rng = Dice(0xa576);
    let mut forms = [0; 12];
    let mut porches = Vec::new();
    let mut parcels: Vec<(Vec2, f32)> = Vec::new();
    let church = Vec2::new(298., -49.);
    let square = Vec2::new(415., 114.);
    let ballpark = Vec2::new(542., 305.);
    let mut plot = |i: usize, pos: Vec2, axis: Vec2, side: f32, arterial: bool| {
        let scale = rng.next();
        let style = ((rng.next() * 12.) as usize + i) % 12;
        let form = HOMES[style];
        let radius = (form.width * 0.5 + 2.2).hypot(form.length * 0.5 + 2.);
        let p = pos + axis.perp() * side * (radius + 9. + scale * 3.);
        if p.x < 18.
            || p.x > 715.
            || p.y.abs() > 539.
            || p.distance(church) < 40.
            || p.distance(square) < 40.
            || ((p.x - ballpark.x).abs() < 47. && (p.y - ballpark.y).abs() < 59.)
        {
            return;
        }
        if (0..7).any(|j| {
            let (lo, hi) = spine_span(j);
            let (l, r) = cross_span(j);
            (spine(j, p.y.clamp(lo, hi)).distance(p) < radius + 6.6)
                || (cross(j, p.x.clamp(l, r)).distance(p) < radius + 7.)
        }) {
            return;
        }
        if parcels
            .iter()
            .any(|&(other, r)| other.distance_squared(p) < (radius + r).powi(2))
        {
            return;
        }
        let origin = on_land(p);
        let ex = Vec3::new(axis.x, 0., axis.y) * side;
        let base = origin - Vec3::Y * 0.81;
        if origin.y < 3.3 || origin.y > 14. {
            return;
        }
        record(origin, ex, form);
        parcels.push((p, radius));
        let wall = GABLES[((rng.next() * 12.) as usize + style) % 12];
        let roof = TILES[(style + (rng.next() * 4.) as usize) % 6];
        gable(m, base, ex, form, wall, roof, style);
        forms[style] += 1;
        // Boundary hedges, paired white gate posts and low dry-stone walls.
        // Confine gardens to the reserved lot; keep the road-facing side open.
        let zaxis = ex.cross(Vec3::Y);
        if scale < 0.74 {
            let length = form.length * 0.90;
            // Houses with a projecting bay have their hedge on the other side.
            let clear = if matches!(style, 4 | 7 | 9 | 11) {
                -1.
            } else {
                1.
            };
            let fence = origin + ex * clear * (form.width * 0.5 + 1.51) - Vec3::Y * 0.32;
            let hedge = [[0.048, 0.118, 0.039, 0.], [0.062, 0.105, 0.025, 0.], STONE][style % 3];
            box_at(
                m,
                fence,
                ex * 0.66,
                zaxis * length,
                1.12 + scale * 0.65,
                hedge,
                3.,
            );
            let end = fence - zaxis * (length * 0.5);
            box_at(m, end, ex * 0.42, zaxis * 0.49, 1.51, IVORY, 3.);
        }
        let courtyard = on_land(p - axis.perp() * side * (form.length * 0.5 + 2.2));
        // End each approach at the paved edge of its originating street.
        let rim = if arterial { 7.02 } else { 4.53 };
        let walk = p.distance(pos) - form.length * 0.5 - 2.2 - rim;
        porches.push(courtyard::Porch::new(courtyard, ex, style, scale, walk));
        if scale > 0.53 {
            box_at(
                m,
                courtyard - Vec3::Y * 0.28,
                ex * 6.6,
                ex.cross(Vec3::Y) * 4.1,
                0.53,
                STONE,
                3.,
            );
        }
    };
    for i in 0..7 {
        let (lo, hi) = spine_span(i);
        for side in [-1., 1.] {
            if i == 0 && side > 0. {
                continue;
            }
            let mut z = lo + 13. + side * 4.;
            while z < hi {
                let axis = (spine(i, z + 1.) - spine(i, z - 1.)).normalize();
                plot(i, spine(i, z), axis, side, i == 0 || i == 3);
                z += 29.5 + 3. * (z * 0.125).cos();
            }
        }
    }
    for i in 0..7 {
        let (lo, hi) = cross_span(i);
        for side in [-1., 1.] {
            let mut x = lo + 15.;
            while x < hi {
                let axis = (cross(i, x + 1.) - cross(i, x - 1.)).normalize();
                plot(i, cross(i, x), axis, side, i == 3);
                x += 31.;
            }
        }
    }
    for i in 0..7 {
        road(m, |z| spine(i, z), spine_span(i), i == 0 || i == 3, false);
        road(m, |x| cross(i, x), cross_span(i), i == 3, true);
        // Alder rows break at intersections and approach the waterfront.
        let (lo, hi) = spine_span(i);
        for j in 0..((hi - lo) / 18.) as i32 {
            let z = lo + j as f32 * 18.;
            if rng.next() < 0.32 || (0..7).any(|j| (cross_z(j, lane_x(i, z)) - z).abs() < 11.) {
                continue;
            }
            let offset = if i == 0 || i == 3 { 8.4 } else { 6.3 };
            let p = spine(i, z) + Vec2::X * offset * if j % 2 == 0 { 1. } else { -1. };
            let tree = on_land(p) - Vec3::Y * 0.39;
            let h = 4.2 + 4.1 * rng.next();
            let r = 1.45 + rng.next();
            let green = [
                0.041 + 0.075 * rng.next(),
                0.141 + 0.105 * rng.next(),
                0.038,
                0.,
            ];
            if i == 0 && j % 2 == 1 && LANDINGS.iter().any(|v| (z - v).abs() < 6.) {
                continue;
            }
            let start = m.vertices.len();
            profile(
                m,
                tree,
                &[
                    (0., 0.24, TIMBER, 3.),
                    (h * 0.38, 0.26, TIMBER, 3.),
                    (h * 0.54, r, green, 3.),
                    (h * 0.81, r * 0.86, green, 3.),
                    (h, 0., green, 3.),
                ],
                4,
            );
            for v in &mut m.vertices[start..] {
                let t = ((v.p[1] - tree.y) / h).clamp(0., 1.);
                super::shade_tree(&mut v.paint, t);
            }
        }
    }
    // A timber church with a lower choir, belfry, lantern and a copper spire.
    let p = on_land(church) - Vec3::Y * 0.51;
    let roof = [0.046, 0.195, 0.18, 0.];
    gable(
        m,
        p,
        Vec3::X,
        Cottage {
            width: 14.,
            length: 32.,
            wall: 8.,
            rise: 8.5,
        },
        IVORY,
        roof,
        12,
    );
    gable(
        m,
        p - Vec3::Z * 18.,
        Vec3::X,
        Cottage {
            width: 9.,
            length: 7.,
            wall: 6.,
            rise: 6.,
        },
        IVORY,
        roof,
        12,
    );
    let t = p + Vec3::Z * 15.;
    m.block(t, Vec3::new(8., 18., 7.), IVORY, 9.);
    profile(
        m,
        t,
        &[
            (17.9, 6., roof, 3.),
            (19., 5., roof, 3.),
            (22.7, 4.7, DARK, 3.),
            (23.1, 5.3, IVORY, 3.),
            (29., 2.1, roof, 3.),
            (39., 0.31, roof, 3.),
            (39.7, 0., AMBER, 3.),
        ],
        8,
    );
    // Sheltered market with individual coloured stalls and central fountain.
    let p = on_land(square);
    m.block(
        p - Vec3::Y * 0.54,
        Vec3::new(48., 0.99, 47.),
        [0.439, 0.418, 0.36, 0.],
        1.,
    );
    profile(
        m,
        p,
        &[
            (0.43, 7., STONE, 3.),
            (1., 7., IVORY, 3.),
            (1., 6.34, STONE, 3.),
            (0.91, 6.34, STONE, 3.),
            (0.91, 0., GLASS, 8.),
        ],
        16,
    );
    for side in [-1., 1.] {
        for i in -2..=2 {
            let q = p + Vec3::new(i as f32 * 7., 0.43, side * 16.);
            m.block(q, Vec3::new(5., 2.6, 4.), TIMBER, 9.);
            m.block(
                q + Vec3::Y * 2.6,
                Vec3::new(6.3, 0.29, 6.2),
                if i % 2 == 0 { RED } else { IVORY },
                3.,
            );
        }
    }
    // Small coastal football ground with alternating mown grass strips.
    let p = on_land(ballpark);
    m.block(p - Vec3::Y * 0.64, Vec3::new(57., 1.17, 84.), STONE, 3.);
    for stripe in 0..10 {
        let c = [
            0.036,
            if stripe % 2 == 0 { 0.203 } else { 0.241 },
            0.085,
            0.,
        ];
        pad(
            m,
            p + Vec3::new(0., 0.55, stripe as f32 * 8. - 36.),
            54.,
            8.,
            c,
        );
    }
    for s in [-1., 1.] {
        pad(m, p + Vec3::new(s * 24., 0.59, 0.), 0.32, 74., IVORY);
        pad(m, p + Vec3::new(0., 0.59, s * 37.), 48., 0.32, IVORY);
        pad(m, p + Vec3::new(0., 0.59, s * 27.), 23., 0.32, IVORY);
        for j in [-1., 1.] {
            pad(m, p + Vec3::new(j * 11.5, 0.59, s * 32.), 0.32, 10., IVORY);
        }
        m.block(
            p + Vec3::new(0., 0.55, s * 38.),
            Vec3::new(6., 2.2, 1.7),
            IVORY,
            9.,
        );
    }
    pad(m, p + Vec3::Y * 0.59, 48., 0.35, IVORY);
    (forms, porches)
}

fn quay(m: &mut Mesh) {
    // Land on the eastern bank, vessels to the west. Berths are shared with
    // harbour.rs. The ends of the stone moles frame a 320 m entrance.
    let mut rng = Dice(31331);
    m.block(point(-4., -8., 0.), Vec3::new(56., 10.8, 646.), STONE, 9.);
    m.block(
        point(-9., 2.8, 0.),
        Vec3::new(46., 0.04, 646.),
        [0.189, 0.205, 0.224, 0.],
        1.,
    );
    for z in LANDINGS {
        // Each pier has a service lane. Match the deck above the beach,
        // then climb with the ground to meet the shore road at its near lane.
        let section = |x: f32| {
            [-3.4, 3.4].map(|side| {
                let mut p = on_land(Vec2::new(x, z + side));
                p.y = (p.y + 0.19).max(2.875);
                p
            })
        };
        let mut row = section(11.);
        for x in [20., 24., 32., lane_x(0, z) - 1.] {
            let next = section(x);
            m.face([row[0], row[1], next[1], next[0]], DARK, 3.);
            row = next;
        }
        m.block(
            point(-102., 1.37, z),
            Vec3::new(140., 0.83, 8.),
            TIMBER,
            WOOD,
        );
        for step in 0..15 {
            let x = -167. + step as f32 * 9.2;
            for s in [-1., 1.] {
                let p = point(x, -1.7, z + 3.72 * s);
                m.block(p, Vec3::new(0.67, 4.16, 0.7), DARK, 3.);
                m.block(p + Vec3::Y * 4.16, Vec3::new(0.72, 0.21, 0.75), AMBER, 3.);
            }
            pad(m, point(x, 2.22, z), 0.18, 7.9, DARK);
        }
        m.block(point(-34., 1.89, z), Vec3::new(4., 0.6, 6.), STONE, 3.);
    }
    for s in [-1., 1.] {
        let end = if s < 0. { 164. } else { 156. };
        let edge = |t: f32| {
            let a = t * std::f32::consts::FRAC_PI_2;
            point(15. - 262. * a.sin(), 0., s * (end + (362. - end) * a.cos()))
        };
        for n in 0..22 {
            let a = edge(n as f32 / 22.);
            let b = edge((n + 1) as f32 / 22.);
            let x = (b - a).normalize();
            let z = x.cross(Vec3::Y);
            let p = (a + b) * 0.5;
            box_at(
                m,
                p - Vec3::Y * 5.5,
                b - a + x * 0.74,
                z * 17.5,
                8.,
                STONE,
                3.,
            );
            box_at(
                m,
                p + Vec3::Y * 2.5,
                b - a + x * 0.7,
                z * 8.7,
                0.64,
                DARK,
                3.,
            );
            for j in 0..5 {
                let t = rng.next();
                let rock = (a + (b - a) * t)
                    + z * (rng.next() * 9. + 6.) * if j % 2 == 0 { 1. } else { -1. };
                let c = 0.093 + 0.132 * rng.next();
                let shoulder = 1. + 1.7 * rng.next();
                profile(
                    m,
                    rock,
                    &[
                        (-3., 5.7, DARK, 3.),
                        (shoulder, 3.7, [c, c * 1.11, c * 1.21, 0.], 3.),
                        (shoulder + 0.59 + 1.18 * rng.next(), 0., STONE, 3.),
                    ],
                    5,
                );
            }
        }
        let p = edge(1.);
        let beacon = if s < 0. {
            RED
        } else {
            [0.035, 0.454, 0.18, 0.]
        };
        profile(
            m,
            p,
            &[
                (-4., 9., STONE, 3.),
                (3.7, 8., STONE, 3.),
                (4.6, 5.6, DARK, 3.),
                (9.4, 4.6, IVORY, 9.),
                (13., 4.1, beacon, 3.),
                (17.9, 3.57, IVORY, 9.),
                (18.5, 4.73, DARK, 3.),
                (19.1, 4.73, beacon, 3.),
                (19.4, 3.03, DARK, 3.),
                (22., 3.03, IVORY, 4.),
                (22.4, 3.45, DARK, 3.),
                (25., 0., beacon, 3.),
            ],
            12,
        );
    }
    // Group timber rorbuer by colour to suggest small family-owned wharves.
    for i in 0..27 {
        let z = -302. + 23.2 * i as f32;
        // Keep the whole 8 m pier approach clear, including roof overhangs.
        if (z - 50.).abs() < 30.
            || LANDINGS.iter().any(|end| (z - end).abs() < 12.5)
            || (z + 143.).abs() < 16.
        {
            continue;
        }
        let p = point(-6., 2.84, z);
        let color = match i / 4 {
            1 | 3 => AMBER,
            4 => IVORY,
            5 => GABLES[10],
            _ => RED,
        };
        gable(
            m,
            p,
            Vec3::Z,
            Cottage {
                width: 16.,
                length: 29.,
                wall: 6.5 + (i % 3) as f32 * 1.7,
                rise: 5.7,
            },
            color,
            TILES[i % 3],
            12,
        );
        m.block(p - Vec3::X * 17., Vec3::new(1., 1.4, 2.2), AMBER, 3.);
    }
    market::quayside(m);
    // Deck surface at 2.88 m. Its white H and ring share the same origin as
    // the parked rescue helicopter, clear of the quay roofline and the piers.
    let pad_origin = point(-7., 2.88, 50.);
    m.block(
        pad_origin - Vec3::Y * 0.045,
        Vec3::new(35., 0.045, 35.),
        [0.031, 0.206, 0.173, 0.],
        3.,
    );
    let h = pad_origin + Vec3::Y * 0.01;
    for s in [-1., 1.] {
        pad(m, h + Vec3::X * 3.24 * s, 1.5, 10.9, IVORY);
        for d in [-1., 1.] {
            m.block(
                h + Vec3::new(16. * s, 0., 16. * d),
                Vec3::new(0.51, 0.38, 0.51),
                AMBER,
                4.,
            );
        }
    }
    pad(m, h, 5., 1.37, IVORY);
    for n in 0..40 {
        let at = |i: i32, r: f32| {
            let a = TAU * i as f32 / 40.;
            h + Vec3::new(r * a.sin(), 0., r * a.cos())
        };
        m.face(
            [at(n, 12.1), at(n + 1, 12.1), at(n + 1, 11.2), at(n, 11.2)],
            IVORY,
            3.,
        );
    }
}

// Segment lettering is geometry so both ends of the runway read correctly
// without a font atlas or an extra draw pass.
fn runway_digit(m: &mut Mesh, p: Vec3, orientation: f32, digit: u8) {
    let pattern = match digit {
        1 => 0b0000110,
        3 => 0b1001111,
        6 => 0b1111101,
        8 => 0b1111111,
        _ => unreachable!(),
    };
    for (bit, (x, z, horizontal)) in [
        (0., -7.4, true),
        (3.4, -3.7, false),
        (3.4, 3.7, false),
        (0., 7.4, true),
        (-3.4, 3.7, false),
        (-3.4, -3.7, false),
        (0., 0., true),
    ]
    .into_iter()
    .enumerate()
    {
        if pattern & (1 << bit) != 0 {
            let at = p + orientation * Vec3::new(if digit == 1 { 0. } else { x }, 0., z);
            let (w, h) = if horizontal {
                (8.25, 1.45)
            } else {
                (1.45, 5.95)
            };
            pad(m, at, w, h, IVORY);
        }
    }
}

fn regional_airport(m: &mut Mesh) {
    let [x, z, w, d] = FJORD_FIELD[0];
    let [taxi, tw, apron, _] = FJORD_FIELD[1];
    let [a, b, _, _] = FJORD_FIELD[2];
    let y = FJORD_ELEVATION as f32;
    let at = |u: f32, h: f32, v: f32| Vec3::new(x + u, y + h, z + v);
    let concrete = [0.16, 0.185, 0.207, 0.];
    let cyan = [0.023, 0.469, 0.63, 0.];
    for side in [-1., 1.] {
        for (i, digit) in if side > 0. { [3, 6] } else { [1, 8] }
            .into_iter()
            .enumerate()
        {
            runway_digit(
                m,
                at((i as f32 - 0.5) * 11.6 * side, 0.03, (d - 100.) * side),
                side,
                digit,
            );
        }
        for n in -27..=27 {
            let v = n as f32 * 30.;
            if ((v.abs() - a).abs()).min((v.abs() - b).abs()) < tw + 4. {
                continue;
            }
            let l = at((w + 1.1) * side, 0., v);
            m.block(l, Vec3::new(0.68, 0.22, 0.63), DARK, 3.);
            m.block(l + Vec3::Y * 0.22, Vec3::new(0.57, 0.28, 0.56), IVORY, 4.);
            if n % 2 == 0 {
                m.block(
                    at((taxi - tw - 0.6) * side, 0., v),
                    Vec3::new(0.59, 0.35, 0.59),
                    cyan,
                    4.,
                );
            }
        }
        for i in -5..=5 {
            m.block(
                at(3.98 * i as f32, 0., side * (d + 2.)),
                Vec3::new(0.66, 0.22, 0.58),
                [0.052, 0.62, 0.19, 0.],
                4.,
            );
        }
        // Transition between parallel taxiway and apron, with a clear
        // through-route at each turnoff. Hold boards stand in the grass.
        for v in [a, b, -a, -b] {
            let q = at(side * (taxi - 29.), 0., v + tw + 4.);
            m.block(q, Vec3::new(0.48, 0.79, 2.8), AMBER, 3.);
            m.block(q + Vec3::Y * 0.79, Vec3::new(0.53, 0.18, 2.88), DARK, 3.);
            pad(
                m,
                at((taxi + apron) * 0.5 * side, 0.04, v),
                apron - taxi,
                0.52,
                AMBER,
            );
        }
        let p = at((apron + 63.) * side, 0.05, 0.);
        m.block(
            p - Vec3::Y * 0.32,
            Vec3::new(126., 0.32, 630.),
            concrete,
            1.,
        );
        let ln = at((apron + 14.) * side, 0.08, 0.);
        pad(m, ln, 0.47, 560., AMBER);
        for v in [-b, b] {
            pad(m, at((apron + 7.) * side, 0.08, v), 14., 0.47, AMBER);
        }
        for slot in -5..=5 {
            let v = slot as f32 * 51.;
            let r = at((apron + 31.) * side, 0.085, v);
            pad(m, r, 34., 0.46, AMBER);
            pad(m, r + Vec3::X * side * 16.8, 0.44, 7.1, AMBER);
            pad(m, r + Vec3::Z * 20., 31., 0.31, IVORY);
        }
        if side > 0. {
            for i in -3..=3 {
                let q = at(apron + 87., 0.05, i as f32 * 81.);
                let band = [RED, AMBER, GABLES[10]][(i + 3) as usize % 3];
                gable(
                    m,
                    q,
                    Vec3::Z,
                    Cottage {
                        width: 58.,
                        length: 61.,
                        wall: 14.,
                        rise: 5.4,
                    },
                    STONE,
                    TILES[((i + 4) % 3) as usize],
                    12,
                );
                m.block(
                    q + Vec3::new(-30.2, 11.7, 0.),
                    Vec3::new(1.6, 1.67, 57.7),
                    band,
                    3.,
                );
                for side in [-1., 1.] {
                    let a = q + Vec3::Z * side * 13.;
                    m.block(
                        a + Vec3::new(-30.7, 0., 0.),
                        Vec3::new(0.8, 10.98, 18.),
                        DARK,
                        9.,
                    );
                    m.block(
                        a + Vec3::new(-31.15, 5.3, 0.),
                        Vec3::new(0.27, 1.15, 18.),
                        GLASS,
                        8.,
                    );
                }
            }
        } else {
            // The land-side forecourt connects to the fishing village.
            pad(m, at(-276., 0.066, 89.), 16., 260., DARK);
            let entrance = cross(3, 747.);
            let entry_z = entrance.y + MID - z;
            pad(m, at(-276., 0.075, entry_z), 20., 13.8, STONE);
            for i in -2..3 {
                let j = i as f32;
                let p = at(-228., 0.05, j * 52.);
                m.block(p, Vec3::new(46., 5.2, 51.95), IVORY, 9.);
                m.block(p + Vec3::Y * 5.2, Vec3::new(47., 5.1, 51.95), GLASS, 8.);
                m.block(
                    p + Vec3::X * 4. + Vec3::Y * 10.3,
                    Vec3::new(61., 0.94, 51.95),
                    DARK,
                    3.,
                );
                for f in -2..=2 {
                    let v = f as f32 * 10.2;
                    m.block(
                        p + Vec3::new(28., 0., v),
                        Vec3::new(0.57, 10.36, 0.85),
                        TIMBER,
                        3.,
                    );
                }
                let p = p + Vec3::Y * 11.24;
                for s in [-1., 1.] {
                    let edge = p + Vec3::new(-22., 0., 25.9 * s);
                    let crown = p + Vec3::new(-22., 6., 0.);
                    let span = Vec3::X * (if i == 0 { 51. } else { 43. });
                    let mut panel = [crown, edge, edge + span, crown + span];
                    if s < 0. {
                        panel.reverse();
                    }
                    m.face(panel, if i == 0 { GLASS } else { TILES[1] }, 9.);
                    let face = if s > 0. {
                        p - Vec3::X * 22. + span
                    } else {
                        p - Vec3::X * 22.
                    };
                    tri(
                        m,
                        [
                            face + Vec3::Z * 25.9 * s,
                            face - Vec3::Z * 25.9 * s,
                            face + Vec3::Y * 6.,
                        ],
                        GABLES[7],
                        3.,
                    );
                }
            }
            let tower = at(-224., 0.05, -183.);
            profile(
                m,
                tower,
                &[
                    (0., 9., STONE, 3.),
                    (27., 6., IVORY, 9.),
                    (30., 12., STONE, 3.),
                    (31., 12., DARK, 3.),
                    (31.4, 9.3, AMBER, 3.),
                    (36.2, 10., GLASS, 8.),
                    (37., 11., DARK, 3.),
                    (38.6, 7., STONE, 3.),
                    (38.9, 0., IVORY, 3.),
                ],
                10,
            );
            m.block(tower + Vec3::Y * 38.5, Vec3::new(0.48, 7., 0.48), STONE, 3.);
            m.block(tower + Vec3::Y * 45.5, Vec3::splat(0.87), RED, 4.);
            for s in [-1., 1.] {
                let terminal = at(-227., 0.05, s * 256.);
                gable(
                    m,
                    terminal,
                    Vec3::Z,
                    Cottage {
                        width: 53.,
                        length: 54.,
                        wall: 12.,
                        rise: 5.,
                    },
                    GABLES[3],
                    GABLES[10],
                    12,
                );
            }
        }
    }
}

impl Mesh {
    pub(super) fn fishing(&mut self) {
        let (_, porches) = village(self, |_, _, _| {});
        quay(self);
        regional_airport(self);
        courtyard::furnish(self, &porches);
        market::promenade(self);
    }
}

#[cfg(test)]
pub(super) fn survey(out: &mut impl std::io::Write) {
    let mut mesh = Mesh::default();
    let (counts, _) = village(&mut mesh, |p, t, c| {
        writeln!(
            out,
            "house {} {} {} {} {} {}",
            p.x,
            p.z,
            c.width,
            c.length,
            t.z.atan2(t.x),
            c.wall + c.rise
        )
        .unwrap();
    });
    assert_eq!(counts.iter().sum::<u16>(), 331);
    for i in 0..7 {
        for (f, (a, b), major) in [
            (
                spine as fn(usize, f32) -> Vec2,
                spine_span(i),
                i == 0 || i == 3,
            ),
            (cross, cross_span(i), i == 3),
        ] {
            write!(out, "street {}", if major { 10.6 } else { 7.3 }).unwrap();
            let n = ((b - a) / 9.).ceil() as usize;
            for k in 0..=n {
                let p = on_land(f(i, a + (b - a) * k as f32 / n as f32));
                write!(out, " {} {}", p.x, p.z).unwrap();
            }
            writeln!(out).unwrap();
        }
    }
    for z in LANDINGS {
        writeln!(out, "pier {} {}", COAST, MID + z).unwrap();
    }
    super::plan_faces(out, &mesh, 0., 25.);
    let mut docks = Mesh::default();
    quay(&mut docks);
    market::promenade(&mut docks);
    super::plan_faces(out, &docks, 0., 5.);
    let mut air = Mesh::default();
    regional_airport(&mut air);
    super::plan_faces(out, &air, FJORD_ELEVATION as f32, 10.);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn village_piers_and_landing_strip_fit_the_survey() {
        let mut m = Mesh::default();
        let (forms, porches) = village(&mut m, |_, _, _| {});
        assert!(forms.iter().all(|v| *v >= 5), "{forms:?}");
        let piers = m.vertices.len();
        quay(&mut m);
        assert!(m.vertices[piers..]
            .iter()
            .any(|v| v.p[1] == 2.89 && v.part == 3.));
        for offset in -2..=2 {
            for x in [2920., 2992., 3020.] {
                let z = MID + offset as f32 * 128.;
                assert!(bed(x, z) < -8.);
            }
        }
        let airport = m.vertices.len();
        regional_airport(&mut m);
        for v in &m.vertices[airport..] {
            assert!(
                (bed(v.p[0], v.p[2]) - FJORD_ELEVATION as f32).abs() < 0.01,
                "{:?}",
                v.p
            );
            if sky_world::pavement(v.p[0], v.p[2]) != sky_world::Pavement::Outside {
                assert!(v.p[1] < FJORD_ELEVATION as f32 + 0.1, "{:?}", v.p);
            }
        }
        let base = m.vertices.len();
        assert!(base < 100_000);
        courtyard::furnish(&mut m, &porches);
        market::promenade(&mut m);
        // Furnishings have their own budget; never silently expand the town.
        assert!(m.vertices.len() - base < 36_000);
        for v in &m.vertices {
            assert!(Vec3::from(v.n).is_normalized(), "{:?}", v.p);
            assert!(v.part == WOOD || (v.part != 2. && v.part <= 9.));
        }
        eprintln!(
            "Northsound: {forms:?}; {} houses, {} triangles, {} vertices",
            forms.iter().sum::<u16>(),
            m.indices.len() / 3,
            m.vertices.len()
        );
        for t in m.indices.chunks_exact(3) {
            let p = |i: usize| Vec3::from(m.vertices[t[i] as usize].p);
            assert!(
                (p(1) - p(0)).cross(p(2) - p(0)).length_squared() > 1e-10,
                "{:?}",
                p(0)
            );
        }
    }
}
