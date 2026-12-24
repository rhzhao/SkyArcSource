//! Original intertidal formations. Each transect crosses an unoccupied
//! beach, away from the breakwaters, harbours and runway approaches.
use super::{bed, district, Dice, Mesh, Vertex};
use glam::{Vec2, Vec3};
use std::f32::consts::TAU;

const ROCK: f32 = 86.;
const GRASS: f32 = 3.;

// Sides, plan aspect, relief, wave-cut waist, upper ledge, crown lean,
// dry albedo. A narrow waist leaves a projecting shelf above high water.
type Outcrop = (usize, f32, f32, f32, f32, f32, [f32; 3]);
const PROFILES: [Outcrop; 12] = [
    (7, 0.61, 0.84, 0.68, 0.54, 0.17, [0.181, 0.167, 0.147]), // layered gneiss
    (6, 0.84, 1.25, 0.83, 0.83, -0.07, [0.105, 0.113, 0.128]), // basalt pillar
    (8, 0.97, 0.69, 0.96, 0.42, 0.03, [0.238, 0.212, 0.192]), // rounded granite
    (5, 0.46, 1.16, 0.65, 0.32, 0.22, [0.117, 0.130, 0.141]), // split slate
    (7, 0.69, 0.38, 0.84, 0.85, -0.09, [0.280, 0.242, 0.184]), // worn sandstone
    (6, 0.50, 0.72, 0.58, 0.79, 0.12, [0.162, 0.143, 0.124]), // undercut bench
    (8, 0.72, 1.06, 0.81, 0.63, -0.25, [0.197, 0.183, 0.171]), // tilted scarp
    (5, 0.42, 0.52, 0.91, 0.49, 0.14, [0.127, 0.121, 0.127]), // shale flake
    (7, 0.85, 0.52, 0.78, 0.68, 0.13, [0.209, 0.186, 0.161]), // granite pavement
    (8, 0.95, 0.90, 0.92, 0.30, -0.12, [0.155, 0.166, 0.161]), // glacial erratic
    (6, 0.49, 0.87, 0.71, 0.55, -0.17, [0.190, 0.137, 0.103]), // iron-stained sill
    (7, 0.55, 1.32, 0.76, 0.24, 0.21, [0.090, 0.101, 0.107]), // dark pinnacle
];

// Water and land ends of the search and a short range along the beach.
// Ordering the search from water to land also handles west-facing spits.
const BEACHES: [(f32, f32, f32, f32, usize); 6] = [
    (3655., 3890., 21415., 21828., 71),
    (1420., 1950., 11165., 11254., 14),
    (2780., 3320., 9142., 9250., 17),
    (-1860., -2470., -4096., -3910., 19),
    (1890., 2460., -8450., -8310., 18),
    (2010., 2370., -8072., -7930., 15),
];

fn surface(p: Vec2) -> f32 {
    bed(p.x, p.y)
}
fn point(p: Vec2, h: f32) -> Vec3 {
    Vec3::new(p.x, h, p.y)
}
fn crossing(mut sea: f32, mut land: f32, z: f32) -> Option<Vec2> {
    if bed(sea, z) >= 0. || bed(land, z) <= 0. {
        return None;
    }
    for _ in 0..15 {
        let x = (sea + land) * 0.5;
        if bed(x, z) < 0. {
            sea = x;
        } else {
            land = x;
        }
    }
    Some(Vec2::new((sea + land) * 0.5, z))
}

fn vertex(m: &mut Mesh, p: Vec3, n: Vec3, c: [f32; 4], part: f32) {
    m.vertices.push(Vertex {
        p: p.to_array(),
        n: n.to_array(),
        paint: c,
        part,
    });
}

fn rock(m: &mut Mesh, r: &mut Dice, p: Vec2, axis: Vec2, size: f32, k: usize) {
    let (sides, width, height, waist, table, lean, col) = PROFILES[k];
    let bottom = surface(p);
    let rise = size * height * (0.83 + 0.38 * r.next());
    if bottom + rise < 0.09
        || bottom > 3.65 && sky_world::water(p.x.into(), p.y.into()) <= 0.
        || district::reserve(p.x, p.y)
    {
        return;
    }
    let cross = axis.perp();
    let theta = r.next() * TAU;
    let start = m.vertices.len() as u32;
    let tone = 0.79 + r.next() * 0.34;
    let tint = (k as f32 + 0.5) / 12.;
    let top = point(p + axis * (size * lean), bottom + rise);
    vertex(
        m,
        top,
        Vec3::Y,
        [col[0] * tone, col[1] * tone, col[2] * tone, tint],
        ROCK,
    );
    for i in 0..sides {
        let angle = theta + TAU * (i as f32 + 0.29 * r.next()) / sides as f32;
        let (s, c) = angle.sin_cos();
        let radial = (axis * c + cross * (s * width)) * (size * (0.8 + 0.34 * r.next()));
        let normal = point(axis * (width * c) + cross * s, 0.).normalize();
        let split = (0.86 + 0.12 * r.next()) - c * lean * 0.34;
        let strength = tone * (0.91 + 0.12 * r.next());
        for (level, (scale, up, ny)) in [
            (1.03, 0., 0.08),
            (waist, 0.24, -0.12),
            (0.93, 0.54, 0.26),
            (table, split, 0.74),
        ]
        .into_iter()
        .enumerate()
        {
            let q = p + radial * scale + axis * (size * lean * up);
            // Each foot cuts into its own point on the sloping bed.
            let y = if level == 0 {
                surface(q).min(bottom) - 0.33 - size * 0.18
            } else {
                bottom + up * rise
            };
            let n = (normal + Vec3::Y * ny).normalize();
            let a = strength * [0.51, 0.74, 0.95, 1.][level];
            vertex(
                m,
                point(q, y),
                n,
                [col[0] * a, col[1] * a, col[2] * a, tint],
                ROCK,
            );
        }
    }
    for i in 0..sides as u32 {
        let a = start + 1 + i * 4;
        let b = start + 1 + ((i + 1) % sides as u32) * 4;
        for j in 0..3 {
            let (a, b) = (a + j, b + j);
            m.indices.extend([a, a + 1, b, a + 1, b + 1, b]);
        }
        m.indices.extend([a + 3, start, b + 3]);
    }
}

fn tussock(m: &mut Mesh, r: &mut Dice, p: Vec2) {
    if !(0.78..=3.72).contains(&surface(p)) || district::reserve(p.x, p.y) {
        return;
    }
    let h = 0.49 + 0.81 * r.next();
    let dry = r.next();
    let color = [0.092 + 0.24 * dry, 0.162 + 0.132 * dry, 0.047 + 0.046 * dry];
    let wind = Vec2::new(0.22, 0.09);
    for i in 0..10 {
        let dir = Vec2::from_angle(TAU * (i as f32 + r.next()) * 0.1);
        let q = p + dir * (r.next() * 0.34);
        let base = surface(q);
        let tip = (wind + dir * (r.next() * 0.41)) * h;
        let half = dir.perp() * (0.026 + r.next() * 0.038);
        let length = h * (0.5 + 0.59 * r.next());
        let a = m.vertices.len() as u32;
        for (offset, height, w, lum) in [
            (0., -0.55, -1., 0.36),
            (0., -0.55, 1., 0.36),
            (0.36, length * 0.60, -0.68, 0.86),
            (0.36, length * 0.60, 0.68, 0.86),
            (1., length, 0., 1.30),
        ] {
            let n = point(dir, 0.78 + offset).normalize();
            vertex(
                m,
                point(q + tip * offset + half * w, base + height),
                n,
                [color[0] * lum, color[1] * lum, color[2] * lum, 0.],
                GRASS,
            );
        }
        m.indices
            .extend([a, a + 2, a + 1, a + 1, a + 2, a + 3, a + 2, a + 4, a + 3]);
    }
}

impl Mesh {
    pub(super) fn skerries(&mut self) {
        for (j, (water, land, a, b, count)) in BEACHES.into_iter().enumerate() {
            let mut r = Dice(0x99413344 + j as u32);
            for i in 0..count {
                // Moisture bands and the breaking surf leave sandy gaps.
                let z = a + (b - a) * (i as f32 + r.next() * 0.81) / count as f32;
                let close = j == 0 && (z - 21572.).abs() < 55.;
                if !close && (z * 0.064).sin() + r.next() < 0.03 {
                    continue;
                }
                let Some(p) = crossing(water, land, z) else {
                    continue;
                };
                let slope = Vec2::new(
                    bed(p.x + 5., z) - bed(p.x - 5., z),
                    bed(p.x, z + 5.) - bed(p.x, z - 5.),
                );
                // Steep headland on the outer bend of the eastern fjord.
                // Reduce rock span on its near-vertical faces.
                let steep = j == 2 && slope.length() > 8.3;
                if !(0.24..=17.5).contains(&slope.length()) || (j != 2 && slope.length() > 8.3) {
                    continue;
                }
                let normal = slope.normalize();
                let along = normal.perp();
                let dir = Vec2::from_angle(0.72 * r.next() - 0.36).rotate(along);
                let k = (i + j * 3) % 12;
                let width = if steep {
                    0.96 + 0.69 * r.next()
                } else if close {
                    1.95 + 1.92 * r.next()
                } else {
                    1.28 + 2.8 * r.next()
                };
                let centre = p + normal * ((r.next() - 0.31) * width);
                rock(self, &mut r, centre, dir, width, k);
                for s in 0..if close { 13 } else { 7 } {
                    let offset = Vec2::from_angle(TAU * r.next());
                    let pos = centre
                        + (along * offset.x + normal * offset.y)
                            * (width * (0.83 + r.next() * 1.36));
                    let scale = width * (0.10 + 0.47 * r.next().powi(2));
                    rock(self, &mut r, pos, dir, scale, (k + 1 + s) % 12);
                }
                for _ in 0..if close { 8 } else { 3 } {
                    let t = p + normal * (2.6 + r.next() * 13.5) + along * (r.next() * 6. - 3.);
                    tussock(self, &mut r, t);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::{detailed, SIDE};
    use super::*;
    use std::collections::HashMap;
    fn patch(p: Vec3) -> (i32, i32) {
        ((p.x / 32.).floor() as i32, (p.z / 32.).floor() as i32)
    }
    #[test]
    fn rock_and_grass_roots_intersect_beach_triangles() {
        let mut m = Mesh::default();
        m.skerries();
        assert!(m.vertices.len() < 36000 && m.indices.len() < 44000 * 3);
        let mut strips = [0; 6];
        let mut groups = [0; 12];
        let mut grass = 0;
        let mut foreground = [0; 2];
        let mut coast = HashMap::<(i32, i32), Vec<[Vec3; 3]>>::new();
        let mut roots = Vec::new();
        let mut at = 0;
        while at < m.vertices.len() {
            let v = m.vertices[at];
            // Camera 20 looks from open water to the east bank of the
            // inlet. A strand on the opposite bank would be out of shot.
            if (v.p[0] - 3701.).abs() < 22. && (v.p[2] - 21572.).abs() < 19. {
                foreground[usize::from(v.part == GRASS)] += 1;
            }
            if v.part == ROCK {
                let i = (v.paint[3] * 12.) as usize;
                let sides = PROFILES[i].0;
                groups[i] += 1;
                let strip = BEACHES
                    .iter()
                    .position(|&(_, _, a, b, _)| (a - 22. ..b + 22.).contains(&v.p[2]))
                    .unwrap();
                strips[strip] += 1;
                for j in 0..sides {
                    roots.push(Vec3::from(m.vertices[at + 1 + j * 4].p));
                }
                at += 1 + sides * 4;
            } else {
                assert_eq!(v.part, GRASS);
                grass += 1;
                for j in 0..10 {
                    roots.push(Vec3::from(m.vertices[at + j * 5].p));
                    roots.push(Vec3::from(m.vertices[at + j * 5 + 1].p));
                }
                at += 50;
            }
        }
        for v in &m.vertices {
            let [x, y, z] = v.p;
            assert!(y <= 7. && y.is_finite() && (Vec3::from(v.n).length() - 1.).abs() < 1e-4);
            assert!(
                !district::reserve(x, z)
                    && sky_world::pavement(x, z) == sky_world::Pavement::Outside
            );
            if z > 16000. {
                assert!(x < 3880. && z > 21380.);
            }
        }
        for tri in m.indices.chunks_exact(3) {
            let [a, b, c] = [tri[0], tri[1], tri[2]].map(|i| Vec3::from(m.vertices[i as usize].p));
            assert!((c - a).cross(b - a).length_squared() > 1e-12);
        }
        let tiles = roots
            .iter()
            .map(|p| {
                let (i, j) = patch(*p);
                (j.div_euclid(32) + SIDE as i32 / 2) as usize * SIDE
                    + (i.div_euclid(32) + SIDE as i32 / 2) as usize
            })
            .collect::<std::collections::BTreeSet<_>>();
        for tile in tiles {
            let terrain = detailed(tile);
            for tri in terrain.indices.chunks_exact(3) {
                let [a, b, c] =
                    [tri[0], tri[1], tri[2]].map(|i| Vec3::from(terrain.vertices[i as usize].p));
                coast
                    .entry(patch((a + b + c) / 3.))
                    .or_default()
                    .push([a, b, c]);
            }
        }
        let mut bad = vec![];
        for &p in &roots {
            let h = coast[&patch(p)]
                .iter()
                .find_map(|&[a, b, c]| {
                    let cross = |v: Vec3, w: Vec3| v.x * w.z - v.z * w.x;
                    let denom = cross(b - a, c - a);
                    let (u, v) = (cross(p - a, c - a) / denom, cross(b - a, p - a) / denom);
                    (u >= 0. && v >= 0. && u + v <= 1.)
                        .then_some(a.y + (b.y - a.y) * u + (c.y - a.y) * v)
                })
                .unwrap();
            if p.y > h {
                bad.push((p, p.y - h));
            }
        }
        println!("{} rocks, {grass} tufts, {strips:?} strips, {groups:?} profiles, {} triangles, {} vertices, {} roots, {} floating",groups.iter().sum::<i32>(),m.indices.len()/3,m.vertices.len(),roots.len(),bad.len());
        assert!(bad.is_empty(), "{:?}", &bad[..bad.len().min(6)]);
        println!("camera 20 {} rocks, {} tufts", foreground[0], foreground[1]);
        assert!(foreground[0] > 30 && foreground[1] > 8);
        assert!(
            groups.iter().all(|count| *count > 10)
                && strips.iter().all(|count| *count > 0)
                && grass > 100
        );
    }
}

// Discontinuous fans of scree, with larger split blocks close to the plunge.
// Search from the channel outward instead of assuming a constant bank width.
pub(super) fn canyon(m: &mut Mesh) {
    let mut rng = Dice(242509);
    for line in sky_world::regions::routes() {
        let mut start = m.indices.len();
        for (i, [x, z]) in line.step_by(13).enumerate() {
            if i % 24 == 0 {
                m.sector(start, None, 0.);
                start = m.indices.len();
            }
            let Some([u, v, rate, _]) = sky_world::regions::flow(x.round(), z.round()) else {
                continue;
            };
            let tangent = Vec2::new(u, v).normalize();
            let level = sky_world::water(x.into(), z.into()) as f32;
            if level < 4. {
                continue;
            }
            let axis = tangent.rotate(Vec2::from_angle(0.61 * rng.next() - 0.31));
            let mut bank = Vec2::new(x, z);
            let side = if rng.next() < 0.5 { -1. } else { 1. };
            let across = tangent.perp() * side;
            for _ in 0..60 {
                if surface(bank) >= level - 2. {
                    break;
                }
                bank += across * 4.;
            }
            if (surface(bank) - level).abs() > 13. {
                continue;
            }
            let scale = 1.7 + (4. + 9. * rate) * rng.next().powi(2);
            for j in 0..5 {
                let q = bank
                    + (tangent * (rng.next() - 0.5) + across * (rng.next() - 0.32)) * scale * 3.;
                let radius = scale * (0.65 + rng.next() * 0.63) / (1. + j as f32 * 0.65);
                let k = (rng.next() * 12.) as usize;
                if surface(q) + radius > level
                    && (surface(q + tangent * radius) - surface(q - tangent * radius)).abs()
                        < radius * 2.8
                {
                    rock(m, &mut rng, q, axis, radius, k);
                }
            }
        }
        m.sector(start, None, 0.);
    }
}
