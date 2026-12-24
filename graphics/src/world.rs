use bytemuck::{Pod, Zeroable};
use glam::Vec3;
use std::ops::Range;

#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
pub struct Vertex {
    pub p: [f32; 3],
    pub n: [f32; 3],
    pub paint: [f32; 4],
    pub part: f32,
}
pub struct Tile {
    pub center: Vec3,
    pub radius: f32,
    pub id: usize,
    pub far: Range<u32>,
}
#[derive(Default)]
pub struct Mesh {
    pub vertices: Vec<Vertex>,
    pub indices: Vec<u32>,
    pub tiles: Vec<Tile>,
    pub gear: u32,
    pub casters: Range<u32>,
}
pub fn aircraft() -> Mesh {
    decode(include_bytes!("../assets/arc09.mesh"))
}
pub fn decode(data: &[u8]) -> Mesh {
    assert_eq!(&data[..8], b"ARC09M01");
    let u = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let mut m = Mesh::default();
    let mut cursor = 12;
    for part in 0..u(8) {
        assert_eq!(u(cursor), part);
        if part == 3 {
            m.gear = m.indices.len() as u32;
        }
        let nv = u(cursor + 4) as usize;
        let ni = u(cursor + 8) as usize;
        cursor += 12;
        let base = m.vertices.len() as u32;
        for _ in 0..nv {
            m.vertices
                .push(bytemuck::pod_read_unaligned(&data[cursor..cursor + 44]));
            cursor += 44;
        }
        for _ in 0..ni {
            let i = u(cursor);
            assert!((i as usize) < nv);
            m.indices.push(base + i);
            cursor += 4;
        }
    }
    assert_eq!(cursor, data.len());
    m
}

pub fn grid(n: u32) -> Vec<u32> {
    let mut v = Vec::with_capacity((n * n * 6) as usize);
    for j in 0..n {
        for i in 0..n {
            let a = j * (n + 1) + i;
            let b = a + n + 1;
            v.extend([a, b, a + 1, a + 1, b, b + 1]);
        }
    }
    v
}

fn bed(x: f32, z: f32) -> f32 {
    sky_world::ground(x.into(), z.into()) as f32
}
fn terrain_vertex(x: f32, z: f32) -> Vertex {
    let y = bed(x, z);
    let r = if y.abs() < 15. { 5. } else { 16. };
    let n = Vec3::new(
        bed(x - r, z) - bed(x + r, z),
        r * 2.,
        bed(x, z - r) - bed(x, z + r),
    )
    .normalize();
    Vertex {
        p: [x, y, z],
        n: n.to_array(),
        paint: [0.; 4],
        part: 0.,
    }
}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

impl Mesh {
    fn face(&mut self, p: [Vec3; 4], col: [f32; 4], kind: f32) {
        let i = self.vertices.len() as u32;
        let n = (p[1] - p[0])
            .cross(p[2] - p[0])
            .normalize_or_zero()
            .to_array();
        self.vertices.extend(p.map(|v| Vertex {
            p: v.to_array(),
            n,
            paint: col,
            part: kind,
        }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn block(&mut self, p: Vec3, d: Vec3, c: [f32; 4], kind: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            self.face(
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                c,
                kind,
            );
        }
        self.face(
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            c,
            kind,
        );
    }
    fn decorate(&mut self, x: f32, z: f32, r: &mut Dice) {
        let dense = (x + 512.).abs() < 5300. && (z - 3600.).abs() < 6600.;
        for _ in 0..if dense { 1670 } else { 165 } {
            let a = x + 1024. * r.next();
            let b = z + 1024. * r.next();
            let y = bed(a, b);
            if !(6.0..=1010.).contains(&y) || sky_world::water(a as f64, b as f64) > y as f64 {
                continue;
            }
            if (a - 1160.).abs() < 380. && (b - 6200.).abs() < 2100. {
                continue;
            }
            if a > 1100. && a < 3300. && (-2200.0..320.).contains(&b) && y < 55. {
                continue;
            }
            let variation = 0.5 + (a * 0.011).sin() * 0.25 + (b * 0.021).cos() * 0.25;
            if r.next() > 0.32 + variation * 0.55 {
                continue;
            }
            if (bed(a - 5., b) - bed(a + 5., b)).abs() + (bed(a, b + 5.) - bed(a, b - 5.)).abs()
                > 10.5
            {
                continue;
            }
            let h = 7. + 13. * r.next();
            let p = Vec3::new(a, y - 1., b);
            let tint = r.next();
            for dx in [Vec3::X, Vec3::Z] {
                let side = dx * h * 0.29;
                let top = p + Vec3::Y * h;
                let i = self.vertices.len() as u32;
                for (position, uv) in [
                    (p - side, [-1., 0.]),
                    (p + side, [1., 0.]),
                    (top + side, [1., 1.]),
                    (top - side, [-1., 1.]),
                ] {
                    self.vertices.push(Vertex {
                        p: position.to_array(),
                        n: [0., 1., 0.],
                        paint: [uv[0], uv[1], tint, h],
                        part: 2.,
                    });
                }
                self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
            }
        }
    }
    fn landmarks(&mut self) {
        let mut rand = Dice(7);
        let chalk = [0.77, 0.78, 0.72, 0.];
        let slate = [0.22, 0.31, 0.37, 0.];
        for side in [-1., 1.] {
            for j in 0..17 {
                if (j * 3 + side as i32).rem_euclid(7) == 2 || side < 0. && j == 9 {
                    continue;
                }
                let x = 1160. + side * (220. + 40. * rand.next());
                let z = 4700. + j as f32 * 181.;
                let p = Vec3::new(x, 23.4, z);
                self.block(p, Vec3::new(84., 14., 91.), chalk, 3.);
                self.block(p + Vec3::Y * 14., Vec3::new(87., 1.7, 94.), slate, 3.);
                self.block(
                    p - Vec3::X * side * 42.,
                    Vec3::new(1.5, 11., 72.),
                    slate,
                    3.,
                );
                for n in -3..=3 {
                    self.block(
                        p + Vec3::new(-side * 43., 0., n as f32 * 11.),
                        Vec3::new(1., 12., 0.44),
                        chalk,
                        3.,
                    );
                }
                for k in [-1., 1.] {
                    self.block(
                        p + Vec3::new(-side * 9., 15., k * 21.),
                        Vec3::new(24., 1.55, 8.),
                        chalk,
                        3.,
                    );
                    self.block(
                        p + Vec3::new(-side * 23., 9., k * 45.66),
                        Vec3::new(29., 2., 1.),
                        slate,
                        3.,
                    );
                }
                self.block(
                    p + Vec3::new(-side * 70., 0., 54.),
                    Vec3::new(10., 4.8, 3.),
                    [0.82, 0.25, 0.04, 1.],
                    3.,
                );
            }
            for j in 0..111 {
                self.block(
                    Vec3::new(1160. + side * 45., 24.04, 4590. + 30. * j as f32),
                    Vec3::new(0.64, 0.8, 0.64),
                    [1., 0.91, 0.48, 1.],
                    4.,
                );
            }
        }
        for (cx, cz) in [
            (-1150., 2440.),
            (-1100., 3150.),
            (808., 4144.),
            (1580., 119.),
        ] {
            for _ in 0..318 {
                let x = cx + (rand.next() - 0.5) * 760.;
                let z = cz + (rand.next() - 0.5) * 432.;
                let y = bed(x, z);
                if !(6.0..107.).contains(&y) || (bed(x - 8., z) - bed(x + 8., z)).abs() > 8. {
                    continue;
                }
                let h = 9. + rand.next() * 16.;
                let w = 10. + rand.next() * 10.;
                let palette = [
                    [0.6, 0.13, 0.065, 1.],
                    [0.08, 0.235, 0.28, 1.],
                    [0.68, 0.387, 0.125, 1.],
                    [0.2, 0.235, 0.31, 1.],
                ];
                let top = palette[(rand.next() * 3.999) as usize];
                self.block(Vec3::new(x, y - 4., z), Vec3::new(w, h, 14.), chalk, 1.);
                for a in [-1., 1.] {
                    let v = Vec3::new(x, y - 4. + h + 3., z);
                    let dx = Vec3::X * (w * 0.55);
                    let roof = Vec3::new(0., -3., 8. * a);
                    self.face([v - dx, v + dx, v + dx + roof, v - dx + roof], top, 3.);
                }
            }
        }
        let tower = Vec3::new(984., 23.7, 6330.);
        self.block(tower, Vec3::new(12., 40., 12.), chalk, 3.);
        self.block(tower + Vec3::Y * 40., Vec3::new(22., 9., 22.), slate, 1.);
        self.block(tower + Vec3::Y * 49., Vec3::new(24., 2., 24.), chalk, 3.);
        self.block(tower + Vec3::Y * 50., Vec3::new(1., 13., 1.), slate, 3.);
        for i in -10..32 {
            for j in 0..38 {
                let z = 320. - j as f32 * 67. + rand.next() * 11.;
                let x = 1610. + i as f32 * 60. + (z * 0.0027).sin() * 106. + rand.next() * 9.;
                let y = bed(x, z);
                if !(7.0..60.).contains(&y) || rand.next() < 0.21 {
                    continue;
                }
                let w = 25. + rand.next() * 20.;
                let d = 19. + rand.next() * 27.;
                if bed(x - w * 0.5, z + d * 0.5) < 4. || bed(x + w * 0.5, z - d * 0.5) < 4. {
                    continue;
                }
                let u = (x - 1830.).hypot(z + 750.);
                let h = 13. + rand.next().powi(2) * (29. + 189. * (-u / 460.).exp());
                let p = Vec3::new(x, y - 4., z);
                let tint = rand.next();
                let wall = [
                    0.41 + 0.37 * tint,
                    0.5 + 0.21 * tint,
                    0.54 + 0.12 * tint,
                    rand.next(),
                ];
                self.block(p, Vec3::new(w, h, d), wall, 1.);
                self.block(
                    p + Vec3::Y * h,
                    Vec3::new(w * 0.61, h * 0.129, d * 0.53),
                    wall,
                    1.,
                );
            }
        }
    }
}

// The 4 m patch meets either another patch or an unsplit 32 m edge.
// Work inward from each edge, preserving exactly the endpoints used across
// LOD boundaries. A transition fan uses no skirts and never changes the survey.
fn littoral_indices(mask: usize) -> Vec<u32> {
    let mut result = Vec::with_capacity(384);
    for z in 1..7 {
        for x in 1..7 {
            let a = z * 9 + x;
            result.extend([a, a + 9, a + 1, a + 1, a + 9, a + 10]);
        }
    }
    for edge in 0..4 {
        let at = |x: u32, z: u32| match edge {
            0 => z * 9 + x,
            1 => x * 9 + 8 - z,
            2 => (8 - z) * 9 + 8 - x,
            _ => (8 - x) * 9 + z,
        };
        let outer = |i| at(i, 0);
        let inner = |i| at(i, 1);
        if mask & (1 << edge) != 0 {
            for i in 1..7 {
                result.extend([outer(if i < 4 { 0 } else { 8 }), inner(i), inner(i + 1)]);
            }
            result.extend([outer(0), inner(4), outer(8)]);
        } else {
            result.extend([outer(0), inner(1), outer(1)]);
            for i in 1..7 {
                result.extend([
                    outer(i),
                    inner(i),
                    outer(i + 1),
                    outer(i + 1),
                    inner(i),
                    inner(i + 1),
                ]);
            }
            result.extend([outer(7), inner(7), outer(8)]);
        }
    }
    result
}
fn refine(h: &[f32], a: usize) -> bool {
    let corners = [h[a], h[a + 1], h[a + 33], h[a + 34]];
    corners.iter().any(|&v| v < 5.) && corners.iter().any(|&v| v > -5.)
}

pub fn detailed(id: usize) -> Mesh {
    let (i, j) = (id % 32, id / 32);
    let mut m = Mesh::default();
    let x = (i as f32 - 16.) * 1024.;
    let z = (j as f32 - 16.) * 1024.;
    for a in 0..=32 {
        for b in 0..=32 {
            m.vertices
                .push(terrain_vertex(x + b as f32 * 32., z + a as f32 * 32.));
        }
    }
    let height: Vec<_> = m.vertices.iter().map(|p| p.p[1]).collect();
    static PATCHES: std::sync::OnceLock<Vec<Vec<u32>>> = std::sync::OnceLock::new();
    let patches = PATCHES.get_or_init(|| (0..16).map(littoral_indices).collect());
    for n in 0..32 {
        for k in 0..32 {
            let a = n * 33 + k;
            let h = [height[a], height[a + 1], height[a + 33], height[a + 34]];
            let max = h.into_iter().fold(f32::MIN, f32::max);
            let min = h.into_iter().fold(f32::MAX, f32::min);

            if max < -9. {
                continue;
            }
            if min < 5.0 && max > -5. && ((x + 512.).abs() < 6500. && (z + 512.).abs() < 11000.) {
                let first = m.vertices.len() as u32;
                for v in 0..=8 {
                    for u in 0..=8 {
                        m.vertices.push(terrain_vertex(
                            x + k as f32 * 32. + u as f32 * 4.,
                            z + n as f32 * 32. + v as f32 * 4.,
                        ));
                    }
                }
                let m0 = usize::from(n == 0 || !refine(&height, a - 33));
                let m1 = usize::from(k == 31 || !refine(&height, a + 1));
                let m2 = usize::from(n == 31 || !refine(&height, a + 33));
                let m3 = usize::from(k == 0 || !refine(&height, a - 1));
                let mask = m0 + 2 * m1 + 4 * m2 + 8 * m3;
                m.indices.extend(patches[mask].iter().map(|i| first + i));
            } else {
                let q = a as u32;
                m.indices.extend([q, q + 33, q + 1, q + 1, q + 33, q + 34]);
            }
        }
    }

    m.decorate(x, z, &mut Dice(132 ^ (id as u32).wrapping_mul(2654435761)));
    m
}
// Keep only a simplified fallback per tile and the small height field. The
// near mesh is built on demand. Deduplicate shared edges after indexing.
pub fn terrain() -> (Mesh, Vec<f32>) {
    let mut m = Mesh::default();
    let height: Vec<_> = (0..1025 * 1025)
        .map(|q| {
            bed(
                (q % 1025) as f32 * 32. - 16384.,
                (q / 1025) as f32 * 32. - 16384.,
            )
        })
        .collect();
    for j in 0..32 {
        for i in 0..32 {
            let x = (i as f32 - 16.) * 1024.;
            let z = (j as f32 - 16.) * 1024.;
            let mut high = -300.0_f32;
            let mut low = 5000.0_f32;
            let start = m.indices.len() as u32;

            for row in 0..=32 {
                let t = (j * 32 + row) * 1025 + i * 32;
                for &h in &height[t..=t + 32] {
                    low = low.min(h);
                    high = high.max(h);
                }
            }
            if high < -9. {
                continue;
            }
            // Keep boundary midpoints in the exterior tiles to prevent 32/64 m T-junctions.
            for v in 0..16 {
                for u in 0..16 {
                    let q = (j * 32 + 2 * v) * 1025 + i * 32 + u * 2;
                    let q = q as u32;
                    if u == 0 || v == 0 || u == 15 || v == 15 {
                        for (a, b, outside) in [
                            (q, q + 2050, u == 0),
                            (q + 2050, q + 2052, v == 15),
                            (q + 2052, q + 2, u == 15),
                            (q + 2, q, v == 0),
                        ] {
                            if outside {
                                let mid = (a + b) / 2;
                                m.indices.extend([a, mid, q + 1026, mid, b, q + 1026]);
                            } else {
                                m.indices.extend([a, b, q + 1026]);
                            }
                        }
                    } else {
                        m.indices
                            .extend([q, q + 2050, q + 2, q + 2, q + 2050, q + 2052]);
                    }
                }
            }
            let mid = (high + low) * 0.5;
            m.tiles.push(Tile {
                center: Vec3::new(x + 512., mid, z + 512.),
                radius: 790. + (high - low) * 0.5,
                id: j * 32 + i,
                far: start..m.indices.len() as u32,
            });
        }
    }

    let mut compact = vec![u32::MAX; 1025 * 1025];
    for index in &mut m.indices {
        let q = *index as usize;
        if compact[q] == u32::MAX {
            compact[q] = m.vertices.len() as u32;
            m.vertices.push(terrain_vertex(
                (q % 1025) as f32 * 32. - 16384.,
                (q / 1025) as f32 * 32. - 16384.,
            ));
        }
        *index = compact[q];
    }
    m.gear = m.indices.len() as u32;
    for (cx, cz, y, rx, rz, angle) in [
        (-6800., 4340., 738., 2870., 1690., 0.27),
        (
            8920.,
            -7930.,
            1264.,
            2660.,
            1440.,
            std::f32::consts::FRAC_PI_2 + 0.55,
        ),
    ] {
        let (s, c) = angle.sin_cos();
        let center = Vec3::new(cx, y, cz);
        for k in 0..128 {
            let edge = |n: i32| {
                let (sin, cos) = (n as f32 * std::f32::consts::TAU / 128.).sin_cos();
                center + Vec3::new(c * rx * cos + s * rz * sin, 0., c * rz * sin - s * rx * cos)
            };
            m.face([center, edge(k), edge(k + 1), center], [0.; 4], 7.);
        }
    }
    let start = m.indices.len() as u32;
    m.landmarks();
    m.casters = start..m.indices.len() as u32;
    crate::harbour::populate(&mut m);
    (m, height)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn every_shore_transition_is_closed_and_has_the_correct_winding() {
        for mask in 0..16 {
            let strip = littoral_indices(mask);
            let mut boundary = std::collections::BTreeMap::new();
            let mut area2 = 0;
            for t in strip.chunks_exact(3) {
                let [a, b, c] = [t[0], t[1], t[2]].map(|n| [n as i32 % 9, n as i32 / 9]);
                let d = (b[1] - a[1]) * (c[0] - a[0]) - (c[1] - a[1]) * (b[0] - a[0]);
                assert!(d > 0 && t.iter().all(|&i| i < 81));
                area2 += d;
                for i in 0..3 {
                    let edge = (t[i], t[(i + 1) % 3]);
                    if boundary.remove(&(edge.1, edge.0)).is_none() {
                        assert!(boundary.insert(edge, ()).is_none());
                    }
                }
            }
            assert_eq!(area2, 128);
            let mut cnt = [0; 4];
            for &(a, b) in boundary.keys() {
                let e = match (a, b) {
                    (i, j) if i < 9 && j < 9 => 0,
                    (i, j) if i % 9 == 8 && j % 9 == 8 => 1,
                    (i, j) if i >= 72 && j >= 72 => 2,
                    (i, j) if i % 9 == 0 && j % 9 == 0 => 3,
                    _ => panic!("internal crack in mask {mask}"),
                };
                cnt[e] += 1;
            }
            for (i, n) in cnt.into_iter().enumerate() {
                assert_eq!(n, if mask & (1 << i) == 0 { 8 } else { 1 });
            }
        }
    }
    #[test]
    fn mesh_integrity() {
        let m = aircraft();
        assert!(m.gear > 0 && (m.gear as usize) < m.indices.len());
        assert!(m
            .vertices
            .iter()
            .all(|v| v.p.iter().chain(v.n.iter()).all(|a| a.is_finite())));
        assert_eq!(m.indices.len() / 3, 595564);
    }
}
