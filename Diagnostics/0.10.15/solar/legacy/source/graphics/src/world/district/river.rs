//! Reconstruct both quays from the same centreline as the navigable water.
//! The survey starts at the dam and runs upstream. Lengths are in metres.
use super::super::expansion::trim;
use super::{Mesh, Vec3, Vertex};
use glam::{Vec2, Vec3Swizzles};

pub(super) const OLD_VERTICES: usize = 2804;
pub(super) const OLD_TRIANGLES: u32 = 2790;
const SAMPLES: usize = 452;
const LEVEL: f32 = 22.31;
const WALK: f32 = 22.57;
const CAP: f32 = 22.84;
const IRON: [f32; 4] = [0.045, 0.064, 0.073, 0.];
const STONE: [f32; 4] = [0.48, 0.46, 0.406, 0.];
const SHALE: [f32; 4] = [0.128, 0.151, 0.166, 0.];

// Restore the bridge decks, edge paths and abutments clipped by the
// downtown clearance polygon. Stop at the bridgeheads, not the old streets.
pub(super) fn bridge(tri: u32) -> bool {
    matches!(tri,13555..=13572|90441..=90498|90601..=90654|
        3419..=3426|40056..=40079|40186..=40212|
        13614..=13617|90753..=90767|90854..=90872)
}
pub(super) fn approach(batch: u32, ordinal: u32) -> bool {
    batch == 3 && matches!(ordinal,5847..=5873|5922..=5933|5983..=5988)
}
pub(super) fn old_wall(batch: u32, ordinal: u32) -> bool {
    batch == 3 && (4938..=5839).contains(&ordinal)
}

#[derive(Clone, Copy)]
pub(super) struct Station {
    p: Vec2,
    north: Vec2,
    s: f32,
    half: f32,
    walk: f32,
}
fn xyz(p: Vec2, h: f32) -> Vec3 {
    Vec3::new(p.x, h, p.y)
}
impl Station {
    fn point(self, d: f32, h: f32) -> Vec3 {
        xyz(self.p + self.north * d, h)
    }
}
fn ease(x: f32) -> f32 {
    let t = x.clamp(0., 1.);
    t * t * (3. - 2. * t)
}
pub(super) fn survey(vertices: &[Vertex]) -> Vec<Station> {
    let mut centers = Vec::with_capacity(SAMPLES);
    for pair in vertices[..2 * SAMPLES].chunks_exact(2) {
        assert!(pair.iter().all(|v| v.paint[3] == 31. && v.p[1] == LEVEL));
        let mut p = (Vec3::from(pair[0].p) + Vec3::from(pair[1].p)).xz() * 0.5;
        p.y = -2478. + (p.y + 2478.) * ease((p.x - 1366.) / 75.);
        centers.push(p);
    }
    let mut s = 0.;
    centers
        .iter()
        .enumerate()
        .map(|(i, &p)| {
            let a = centers[i.saturating_sub(1)];
            let b = centers[(i + 1).min(SAMPLES - 1)];
            s += p.distance(a);
            Station {
                p,
                north: -(b - a).normalize().perp(),
                s,
                half: 24. + 10. * (1. - ease(s / 200.)),
                walk: 3.5 + 5. * ease(s / 45.),
            }
        })
        .collect()
}

// Legacy paired tree instances followed the old, sometimes narrower banks.
pub(super) fn clear_walk(line: &[Station], p: &mut Vec3) {
    let q = p.xz();
    let k = line.partition_point(|a| a.p.x < q.x);
    let nearest = line[k.saturating_sub(12)..(k + 12).min(line.len())]
        .iter()
        .min_by(|a, b| a.p.distance_squared(q).total_cmp(&b.p.distance_squared(q)))
        .unwrap();
    let d = (q - nearest.p).dot(nearest.north);
    if d.abs() < nearest.half + nearest.walk + 2. && q.distance(nearest.p) < 36. {
        *p += xyz(
            nearest.north * d.signum() * (nearest.half + nearest.walk + 3. - d.abs()),
            0.,
        );
    }
}

// Cross-section vertices are shared along each ribbon, with a hard normal
// at each material break. The outer flange goes down behind the retaining wall.
fn ribbon(m: &mut Mesh, line: &[Station], edge: impl Fn(Station) -> [(Vec3, [f32; 4]); 2]) {
    for (i, &station) in line.iter().enumerate() {
        let pair = edge(station);
        let along = xyz(station.north.perp(), 0.);
        let n = (pair[1].0 - pair[0].0).cross(along).normalize().to_array();
        let k = m.vertices.len() as u32;
        m.vertices.extend(pair.map(|(p, paint)| Vertex {
            p: p.to_array(),
            n,
            paint,
            part: 3.5,
        }));
        if i != 0 {
            m.indices.extend([k - 2, k - 1, k + 1, k - 2, k + 1, k]);
        }
    }
}
fn beam(m: &mut Mesh, a: Vec3, b: Vec3, h: f32, w: f32, color: [f32; 4]) {
    let axis = (b - a).xz();
    let start = m.vertices.len();
    trim(m, Vec3::ZERO, Vec3::new(axis.length() + 0.02, h, w), color);
    let dir = axis.normalize();
    for v in &mut m.vertices[start..] {
        let [x, y, z] = v.p;
        v.p = ((a + b) * 0.5 + xyz(dir * x + dir.perp() * z, y)).to_array();
    }
}

fn furnishings(m: &mut Mesh, line: &[Station], side: f32) {
    let open = |i: usize| {
        (11..438).contains(&i)
            && [76, 174, 270, 368, 418, 443]
                .iter()
                .all(|&k| i.abs_diff(k) > 3)
    };
    let mut next = 93.;
    for (i, &a) in line.iter().enumerate() {
        if !open(i) {
            continue;
        }
        let at = |d, h| a.point(side * (a.half + d), h);
        let dir = xyz(a.north.perp(), 0.);
        trim(m, at(0.34, CAP + 0.47), Vec3::new(0.14, 0.94, 0.14), IRON);
        if open(i + 1) {
            let b = line[i + 1];
            for (h, w) in [(0.38, 0.059), (0.92, 0.1)] {
                beam(
                    m,
                    at(0.34, CAP + h),
                    b.point(side * (b.half + 0.34), CAP + h),
                    w,
                    w,
                    IRON,
                );
            }
        }
        if a.s < next - 3. {
            continue;
        }
        // Match the 31 m night pool phase. Don't bunch up after a bridge.
        next = ((a.s / 31.).round() + 1.) * 31.;
        if (a.s / 31.).round() as u32 % 2 == 0 {
            for x in [-0.92, 0.92] {
                trim(
                    m,
                    at(6.6, WALK + 0.2) + dir * x,
                    Vec3::new(0.34, 0.4, 0.34),
                    SHALE,
                );
            }
            for (d, y, w) in [(6.6, 0.46, 0.66), (6.9, 0.72, 0.12)] {
                let c = at(d, WALK + y);
                beam(
                    m,
                    c - dir * 1.26,
                    c + dir * 1.26,
                    if w > 0.2 { 0.13 } else { 0.46 },
                    w,
                    [0.335, 0.145, 0.062, 0.],
                );
            }
        } else {
            for (y, h, w, col) in [
                (0.29, 0.58, 0.37, SHALE),
                (1.94, 3.24, 0.14, IRON),
                (3.51, 0.11, 0.56, IRON),
                (3.83, 0.55, 0.33, [0.84, 0.64, 0.36, 47.]),
                (4.14, 0.09, 0.51, IRON),
            ] {
                trim(m, at(1.47, WALK + y), Vec3::new(w, h, w), col);
            }
        }
    }
}

fn landings(m: &mut Mesh) {
    // Endpoints of the last retained cross section on each north approach.
    for (left, right, y, extra) in [
        (
            [1764.8175, -2592.1016],
            [1777.7126, -2593.7488],
            23.02,
            3.14,
        ),
        ([2343.269, -2448.9482], [2362.6646, -2446.1235], 22.9, 4.6),
        (
            [2832.4167, -2556.2778],
            [2840.674, -2566.3188],
            23.046,
            3.14,
        ),
    ] {
        let l = Vec2::from(left);
        let r = Vec2::from(right);
        let axis = (r - l).normalize();
        let p = |x: f32, t: f32| xyz(l + axis * x - axis.perp() * (12. * t), y + (21.98 - y) * t);
        let w = r.distance(l);
        // Low bollards terminate vehicle access at the pedestrian plaza.
        for j in 0..=6 {
            let base = p(w * j as f32 / 6., 0.8);
            trim(m, base + Vec3::Y * 0.39, Vec3::new(0.21, 0.78, 0.21), IRON);
            trim(
                m,
                base + Vec3::Y * 0.69,
                Vec3::new(0.22, 0.075, 0.22),
                STONE,
            );
        }
        for (x1, x2, col) in [(-extra, 0., STONE), (0., w, SHALE), (w, w + extra, STONE)] {
            m.face([p(x1, 0.), p(x2, 0.), p(x2, 1.), p(x1, 1.)], col, 3.5);
        }
        for x in [-extra, w + extra] {
            let a = p(x, 0.);
            let b = p(x, 1.);
            m.face([a, b, b - Vec3::Y * 1.3, a - Vec3::Y * 1.3], SHALE, 3.5);
        }
    }
}

pub(super) fn build(m: &mut Mesh, line: &[Station]) {
    ribbon(m, line, |a| {
        [1., -1.].map(|sign| (a.point(sign * a.half, LEVEL), [0.036, sign, 0.298, 31.]))
    });
    for side in [1., -1.] {
        let order = |mut pair: [(Vec3, [f32; 4]); 2]| {
            if side > 0. {
                pair.reverse()
            }
            pair
        };
        for (d, h, e, k, c) in [
            (0., LEVEL, 0., CAP - 0.12, SHALE),
            (0., CAP - 0.12, 0., CAP, STONE),
            (0., CAP, 0.68, CAP, STONE),
            (0.68, CAP, 0.68, WALK, SHALE),
        ] {
            ribbon(m, line, |a| {
                order([
                    (a.point(side * (a.half + d), h), c),
                    (a.point(side * (a.half + e), k), c),
                ])
            });
        }
        ribbon(m, line, |a| {
            order([
                (
                    a.point(side * (a.half + 0.68), WALK),
                    [a.s, -4.25, 8.5, 27.],
                ),
                (
                    a.point(side * (a.half + a.walk), WALK),
                    [a.s, 4.25, 8.5, 27.],
                ),
            ])
        });
        ribbon(m, line, |a| {
            order([
                (a.point(side * (a.half + a.walk), WALK), STONE),
                (
                    a.point(
                        side * (a.half + a.walk),
                        if a.s < 55. { -12. } else { 21.85 },
                    ),
                    STONE,
                ),
            ])
        });
        furnishings(m, line, side);
    }
    landings(m);
}

#[cfg(test)]
pub(super) fn check(m: &Mesh) {
    let water: Vec<_> = m
        .vertices
        .iter()
        .filter(|v| v.part == 3.5 && v.paint[3] == 31.)
        .map(|v| Vec3::from(v.p))
        .collect();
    assert_eq!(water.len(), 2 * SAMPLES);
    let mut previous = None;
    let mut distance = 0.;
    let mut last_width = 68.;
    for pair in water.chunks_exact(2) {
        let center = (pair[0] + pair[1]) * 0.5;
        let width = pair[0].distance(pair[1]);
        assert_eq!((pair[0].y, pair[1].y), (LEVEL, LEVEL));
        if let Some(p) = previous {
            distance += center.distance(p)
        }
        if distance < 200. {
            assert!((48. - 0.001..=last_width + 0.001).contains(&width));
        } else {
            assert!((width - 48.).abs() < 0.001, "width {width} at {center}");
        }
        last_width = width;
        previous = Some(center);
    }
    assert!(distance > 2640.);
    assert_eq!(water[0], Vec3::new(1360., LEVEL, -2512.));
    assert_eq!(water[1], Vec3::new(1360., LEVEL, -2444.));
    let mut counts = [0usize; 2];
    for tri in m.indices.chunks_exact(3) {
        let a = m.vertices[tri[0] as usize];
        if a.part != 3.5 {
            continue;
        }
        let kind = if a.paint[3] == 31. {
            0
        } else if a.paint[3] == 27. && a.paint[2] == 8.5 {
            1
        } else {
            continue;
        };
        let p = |i: usize| Vec3::from(m.vertices[tri[i] as usize].p);
        assert!((p(1) - p(0)).cross(p(2) - p(0)).y > 0.);
        counts[kind] += 1;
    }
    assert_eq!(counts, [2 * (SAMPLES - 1), 4 * (SAMPLES - 1)]);
}
