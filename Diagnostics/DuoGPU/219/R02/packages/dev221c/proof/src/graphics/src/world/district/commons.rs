//! Survey 71. A single planted block, separated from the southern grove
//! by Exchange Boulevard. The former lot slabs are removed in infill.py.
use super::{Mesh, Vec3, Vertex};
use crate::world::{expansion::trim, Dice};
use glam::Vec2;
use std::f32::consts::TAU;
type Paint = [f32; 4];
const PATH: Paint = [0.39, 0.326, 0.225, 46.];
const LIMESTONE: Paint = [0.59, 0.548, 0.445, 48.];
const C: Vec2 = Vec2::new(2462., -3302.);
fn pos(u: Vec2, y: f32) -> Vec3 {
    Vec3::new(u.x, y, u.y)
}
fn north(x: f32) -> f32 {
    (-3421. - (x - 2288.) * 0.24).max(-3437.) - 0.33 * (x - 2450.).max(0.)
}
fn south(x: f32) -> f32 {
    let v = (x - 2284.).max(0.);
    -3229. + v * 0.26 + 0.29 * (v - 55.).max(0.) - 0.33 * (v - 222.).max(0.)
}
pub(super) fn clear(x: f32, z: f32) -> bool {
    (2103.0..2259.).contains(&x) && (-3197.0..-3083.).contains(&z)
        || (2285.0..2623.).contains(&x) && z > north(x) && z < south(x)
}
fn ring(m: &mut Mesh, center: Vec2, inner: f32, outer: f32, h: f32, y: f32, col: Paint) {
    let point = |i: usize, r: f32, e: f32| {
        pos(
            center + Vec2::from_angle(TAU * (i % 96) as f32 / 96.) * r,
            e,
        )
    };
    for i in 0..96 {
        let a = point(i, inner, h);
        let b = point(i + 1, inner, h);
        let c = point(i + 1, outer, y);
        let d = point(i, outer, y);
        m.face(
            if inner == 0. {
                [a, c, d, a]
            } else {
                [a, b, c, d]
            },
            col,
            3.5,
        );
    }
}
fn beam(m: &mut Mesh, a: Vec3, b: Vec3, w: f32, h: f32, c: Paint) {
    let along = (b - a).normalize();
    let axis = if along.y.abs() > 0.95 {
        Vec3::X
    } else {
        along.cross(Vec3::Y).normalize()
    };
    let up = axis.cross(along);
    let start = m.vertices.len();
    trim(m, Vec3::ZERO, Vec3::new(w, h, a.distance(b)), c);
    for v in &mut m.vertices[start..] {
        let [x, y, z] = v.p;
        v.p = ((a + b) * 0.5 + x * axis + y * up + z * along).to_array();
        v.part = 3.52;
    }
}
fn fountain(m: &mut Mesh) {
    ring(m, C, 0., 45., 22.18, 22.18, PATH);
    ring(m, C, 41., 42., 22.20, 22.20, LIMESTONE);
    ring(m, C, 32., 33., 22.20, 22.20, LIMESTONE);
    ring(m, C, 29., 29., 22.16, 23.07, LIMESTONE);
    ring(m, C, 27.6, 29., 23.07, 23.07, LIMESTONE);
    ring(m, C, 27.6, 27.6, 23.07, 22.76, LIMESTONE);
    ring(m, C, 0., 27.6, 22.8, 22.8, [0.022, 0.265, 0.298, 51.]);
    ring(m, C, 5., 5., 22.78, 24.1, LIMESTONE);
    ring(m, C, 0., 5., 24.1, 24.1, LIMESTONE);
    let spray = [0.63, 0.84, 0.91, 52.];
    for j in 0..16 {
        let dir = Vec2::from_angle(j as f32 * TAU / 16.);
        let pt = |i: usize| {
            let t = i as f32 / 12.;
            pos(C + dir * (19.5 - 12. * t), 22.8 + 24. * t * (1. - t))
        };
        for i in 0..12 {
            beam(m, pt(i), pt(i + 1), 0.52, 0.55, spray);
        }
        ring(m, C + dir * 7.5, 0., 1.16, 22.84, 22.84, spray);
        if j % 2 == 0 {
            let a = C + dir * 36.;
            beam(
                m,
                pos(a, 22.2),
                pos(a, 26.3),
                0.17,
                0.17,
                [0.06, 0.061, 0.05, 0.],
            );
            m.block(
                pos(a, 26.3),
                Vec3::new(0.76, 0.8, 0.76),
                [0.88, 0.64, 0.32, 47.],
                3.52,
            );
        }
    }
    for i in 0..7 {
        let a = Vec2::from_angle(TAU * i as f32 / 7.);
        beam(
            m,
            pos(C + a, 24.),
            pos(C + a * 2., 35. + 3. * (i % 2) as f32),
            0.88,
            0.88,
            spray,
        );
    }
}
fn path(m: &mut Mesh, points: &[Vec2], width: f32, y: f32) {
    let pair = |i: usize| {
        let u = points[i];
        let n = (points[(i + 1).min(points.len() - 1)] - points[i.saturating_sub(1)])
            .normalize()
            .perp()
            * width
            * 0.5;
        [pos(u + n, y), pos(u - n, y)]
    };
    for i in 1..points.len() {
        let [a, b] = pair(i - 1);
        let [c, d] = pair(i);
        m.face([b, a, c, d], PATH, 3.5);
    }
}
pub(super) fn build(m: &mut Mesh, flight: bool) {
    fountain(m);
    let mut paths = Vec::new();
    for (j, (x, z)) in [
        (2291., -3231.),
        (2290., -3391.),
        (2415., -3427.),
        (2586., -3501.),
        (2612., -3394.),
        (2627., -3266.),
        (2609., -3105.),
        (2447., -3150.),
    ]
    .into_iter()
    .enumerate()
    {
        let d = Vec2::new(x, z) - C;
        let start = C + d.normalize() * 39.;
        let pts: Vec<_> = (0..=28)
            .map(|i| {
                let t = i as f32 / 28.;
                start.lerp(C + d, t)
                    + d.normalize().perp()
                        * (t * TAU * 0.71).sin()
                        * (t * (1. - t) * if j % 2 == 0 { 58. } else { -47. })
            })
            .collect();
        path(
            m,
            &pts,
            if j % 2 == 0 { 5.4 } else { 3.7 },
            22.118 + j as f32 * 0.003,
        );
        paths.extend(pts);
    }
    let mut looped = Vec::new();
    for i in 0..=128 {
        let a = Vec2::from_angle((i % 128) as f32 * TAU / 128.);
        looped.push(C + Vec2::new(143. * a.x, 92. * a.y + 36. * a.x + 17. * (3. * a.y).sin()));
    }
    path(m, &looped, 4.1, 22.16);
    paths.extend(looped);
    let mut dice = Dice(731);
    let mut trees = Vec::new();
    for _ in 0..2800 {
        let u = Vec2::new(2296. + dice.next() * 323., -3496. + dice.next() * 377.);
        let border = (u.y - north(u.x)).min(south(u.x) - u.y);
        if border < 6. || u.distance(C) < 52. || u.x > 2600. + (u.y + 3490.) * 0.07 {
            continue;
        }
        let group = (u.x * 0.057 + u.y * 0.022).sin() + (u.y * 0.066).cos();
        if group < 0.3 && border > 30. && dice.next() < 0.91 {
            continue;
        }
        if paths.iter().any(|p| u.distance_squared(*p) < 34.)
            || trees.iter().any(|p| u.distance_squared(*p) < 64.)
        {
            continue;
        }
        trees.push(u);
        let h = 8. + dice.next() * 15.;
        let r = 3. + dice.next() * 3.;
        let p = pos(u, 21.92);
        if flight {
            let [a, b, _, _] = m.bake.mask(p + Vec3::Y * h * 0.64);
            let kind = [7., 12., 14., 17., 20., 23.][(dice.next() * 6.) as usize];
            m.street_trees.push(Vertex {
                p: p.to_array(),
                n: [h, r, 0.56 + dice.next() * 0.32],
                paint: [kind, 0., 1., (a * 255.).round() + 0.5 * b],
                part: 2.,
            });
        } else {
            m.block(
                p,
                Vec3::new(0.57, h * 0.47, 0.57),
                [0.11, 0.061, 0.021, 0.],
                3.52,
            );
            m.block(
                p + Vec3::Y * h * 0.35,
                Vec3::new(r * 1.35, h * 0.65, r * 1.35),
                [0.043, 0.128, 0.041, 0.],
                3.52,
            );
        }
        if trees.len() == 600 {
            break;
        }
    }
}

// Archived building site for the pre-clearance survey.
#[allow(dead_code)]
fn site(m: &mut Mesh) {
    let dirt = [0.295, 0.174, 0.079, 48.];
    let steel = [0.09, 0.112, 0.136, 0.];
    let orange = [0.975, 0.421, 0.026, 0.];
    let slate = [0.083, 0.167, 0.192, 0.];
    let p = |x, y, z| Vec3::new(x, 22. + y, z);
    let outline = [
        p(2107., 0.15, -3191.),
        p(2259., 0.15, -3196.),
        p(2241., 0.15, -3084.),
        p(2106., 0.15, -3105.),
    ];
    m.face([outline[0], outline[3], outline[2], outline[1]], dirt, 3.5);
    for side in 0..4 {
        let (a, b) = (outline[side], outline[(side + 1) % 4]);
        for i in 0..32 {
            if side == 0 && (21..25).contains(&i) {
                continue;
            }
            let start = a.lerp(b, i as f32 / 32.);
            let end = a.lerp(b, (i + 1) as f32 / 32.);
            beam(
                m,
                start + Vec3::Y * 1.3,
                end + Vec3::Y * 1.3,
                0.25,
                2.6,
                if i % 5 == 0 { LIMESTONE } else { slate },
            );
        }
    }
    m.block(p(2160., 0.16, -3151.), Vec3::new(75., 0.7, 53.), steel, 3.5);
    for level in 0..4 {
        let y = 0.87 + level as f32 * 5.;
        m.block(
            p(2160., y, -3151.),
            Vec3::new(70., 0.52, 46.),
            [0.34, 0.323, 0.298, 48.],
            3.5,
        );
        for i in 0..7 {
            for j in 0..5 {
                let base = p(2127. + 11. * i as f32, y, -3172. + 10.5 * j as f32);
                m.block(base, Vec3::new(0.97, 5., 0.97), LIMESTONE, 3.52);
                if level == 3 {
                    m.block(base + 5. * Vec3::Y, Vec3::new(0.24, 1.8, 0.24), steel, 3.52);
                }
            }
        }
    }
    m.block(
        p(2148., 0.17, -3151.),
        Vec3::new(12., 24., 10.),
        [0.25, 0.24, 0.23, 48.],
        3.5,
    );
    for i in 0..5 {
        m.block(
            p(2215., 0.18, -3177. + i as f32 * 5.),
            Vec3::new(23., 3.1, 3.5),
            [slate, orange, LIMESTONE][i % 3],
            3.52,
        );
        m.block(
            p(2220., 0.18, -3122. + i as f32 * 4.),
            Vec3::new(21., 1.8, 2.8),
            steel,
            3.52,
        );
    }
    // Two rows of formwork, temporary site offices, and a haul road to the gate.
    let gravel = [0.221, 0.183, 0.142, 48.];
    m.block(
        p(2216., 0.16, -3140.),
        Vec3::new(58., 0.05, 12.),
        gravel,
        3.5,
    );
    m.block(
        p(2239., 0.16, -3172.),
        Vec3::new(11., 0.07, 53.),
        gravel,
        3.5,
    );
    for row in 0..2 {
        for i in 0..6 {
            let a = p(2134. + 11. * i as f32, 0.2, -3123. + 6. * row as f32);
            for layer in 0..4 {
                let base = a + Vec3::Y * (layer as f32 * 0.44);
                m.block(
                    base,
                    Vec3::new(8., 0.34, 4.),
                    [0.38, 0.225, 0.092, 0.],
                    3.52,
                );
                for side in [-2.7, 2.7] {
                    m.block(
                        base + Vec3::new(side, 0.34, 0.),
                        Vec3::new(0.42, 0.1, 4.),
                        steel,
                        3.52,
                    );
                }
            }
        }
    }
    for i in 0..3 {
        let a = p(2116., 0.2, -3167. + 19. * i as f32);
        m.block(a, Vec3::new(7., 6., 16.), LIMESTONE, 3.52);
        m.block(a + Vec3::Y * 6., Vec3::new(7.6, 0.4, 16.6), slate, 3.52);
        for level in [1.2, 4.2] {
            for z in [-6., -2., 2., 6.] {
                m.block(
                    a + Vec3::new(3.5, level, z),
                    Vec3::new(0.16, 1.3, 2.4),
                    steel,
                    3.52,
                );
            }
        }
    }
    // Lattice tower crane, counterweight, pendant cables and suspended hook.
    let foot = p(2204., 0.18, -3142.);
    let apex = foot + Vec3::Y * 54.;
    let arm = Vec3::new(-0.94868, 0., -0.31623);
    for i in 0..4 {
        let a = Vec2::from_angle(i as f32 * TAU / 4.) * 2.65;
        let b = a.perp();
        beam(m, foot + pos(a, 0.), apex + pos(a, 0.), 0.45, 0.45, orange);
        for j in 0..12 {
            let (a, b) = if j % 2 == 0 { (a, b) } else { (b, a) };
            beam(
                m,
                foot + pos(a, j as f32 * 4.5),
                foot + pos(b, (j + 1) as f32 * 4.5),
                0.24,
                0.24,
                orange,
            );
        }
    }
    for j in 0..2 {
        let a = apex + Vec3::Y * (j as f32 * 2.7);
        beam(m, a - arm * 19., a + arm * 75., 0.97, 0.69, orange);
    }
    for j in 0..23 {
        let start = apex + arm * (j as f32 * 4. - 18.);
        beam(
            m,
            start + Vec3::Y * ((j % 2) as f32 * 2.7),
            start + arm * 4. + Vec3::Y * (((j + 1) % 2) as f32 * 2.7),
            0.39,
            0.39,
            orange,
        );
    }
    let tip = apex + Vec3::Y * 12.;
    beam(m, apex, tip, 0.83, 0.83, orange);
    for d in [-16., 34., 66.] {
        beam(m, tip, apex + arm * d, 0.19, 0.19, steel);
    }
    m.block(apex - arm * 15., Vec3::new(6., 5.3, 5.), LIMESTONE, 3.52);
    m.block(apex + arm * 4., Vec3::new(4., 3.5, 4.), slate, 3.52);
    let hook = apex + arm * 44.;
    beam(m, hook, hook - Vec3::Y * 22., 0.17, 0.17, steel);
    m.block(hook - Vec3::Y * 23., Vec3::new(1.8, 2.1, 1.8), orange, 3.52);
}
