//! Additional architecture in the local authoring frames of district.bin.
//! All dimensions are in metres. The district cluster pass folds detail
//! ranges back into its usual material, without per-building render passes.
use super::{Mesh, Vec3};
use std::f32::consts::{PI, TAU};

type Paint = [f32; 4];
const IVORY: Paint = [0.8, 0.77, 0.67, 0.];
const STONE: Paint = [0.51, 0.43, 0.34, 0.];
const STEEL: Paint = [0.19, 0.23, 0.25, 33.];
const COPPER: Paint = [0.51, 0.24, 0.092, 33.];
const BRASS: Paint = [0.85, 0.51, 0.19, 33.];
const GREEN: Paint = [0.07, 0.24, 0.22, 33.];
const GLASS: Paint = [0.06, 0.16, 0.2, 32.];
const LAMP: Paint = [0.91, 0.81, 0.57, 13.];
const DARK: Paint = [0.036, 0.057, 0.068, 34.];
const LINE: Paint = [0.9, 0.88, 0.78, 0.];
const NEAR: f32 = 3.51;
const MID: f32 = 3.52;
const SIDES: [f32; 2] = [-1., 1.];

fn p(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3::new(x, y, z)
}

// The planner rotates clockwise in XZ. Apply one frame to both positions
// and normals at the end so local elevations stay independent of map origin.
fn site(m: &mut Mesh, origin: Vec3, yaw: f32, draw: impl FnOnce(&mut Mesh)) {
    let start = m.vertices.len();
    draw(m);
    let (s, c) = yaw.sin_cos();
    let turn = |[x, y, z]: [f32; 3]| p(c * x + s * z, y, c * z - s * x);
    for v in &mut m.vertices[start..] {
        v.p = (origin + turn(v.p)).to_array();
        v.n = turn(v.n).to_array();
    }
}

// Open-ended square tubes. Ends are seated inside their support or trim.
fn tube(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, paint: Paint, reach: f32) {
    let t = (b - a).normalize();
    let axis = if t.y.abs() > 0.9 { Vec3::Z } else { Vec3::Y };
    let u = t.cross(axis).normalize() * r;
    let v = t.cross(u);
    for (x, y) in [(u, v), (v, -u), (-u, -v), (-v, u)] {
        m.face([a + x - y, a + x + y, b + x + y, b + x - y], paint, reach);
    }
}

const ARENA: Vec3 = Vec3::new(1933.9847, 22.755, -2108.4);
const YAW: f32 = 0.003618921;

// Three decks. Each row has a back and tread, interrupted by stairs and
// entrances. Shared angles keep adjacent wedges together on the oval.
fn bowl(m: &mut Mesh) {
    const NAVY: Paint = [0.022, 0.088, 0.185, 34.];
    const BLUE: Paint = [0.036, 0.21, 0.36, 34.];
    const SHELL: f32 = 3.53;
    let point = |i: f32, row: f32, h: f32| {
        let (s, c) = (i * TAU / 44.).sin_cos();
        let r = row * 0.67;
        p((44.5 + r) * s, h, (32.5 + r) * c)
    };
    for sector in 0..44 {
        let i = sector as f32;
        for j in 0..24 {
            let r = j as f32;
            let y = 1.23 + r * 0.59;
            let seat = match j {
                7 | 15 | 23 => STEEL,
                8 | 9 | 16 => IVORY,
                _ if (sector / 2 + j / 3) % 2 == 0 => BLUE,
                _ => NAVY,
            };
            let entrance = sector % 2 == 0 && (4..=7).contains(&j);
            let aisle = if entrance { 0.44 } else { 0.17 };
            for (a, b, color) in [
                (i, i + aisle, if entrance { DARK } else { STONE }),
                (i + aisle, i + 1., seat),
            ] {
                let a0 = point(a, r, y);
                let b0 = point(b, r, y);
                let h = Vec3::Y * 0.59;
                m.face([b0, a0, a0 + h, b0 + h], color, SHELL);
                m.face(
                    [
                        a0 + h,
                        point(a, r + 1., y + 0.59),
                        point(b, r + 1., y + 0.59),
                        b0 + h,
                    ],
                    color,
                    SHELL,
                );
            }
        }
        let wall = |s, y| point(s, 24., y);
        m.face(
            [
                wall(i, 0.),
                wall(i + 1., 0.),
                wall(i + 1., 15.39),
                wall(i, 15.39),
            ],
            STEEL,
            SHELL,
        );
    }
    let mut stripe = |x, z, width, depth| {
        let a = p(x, 0.84, z);
        let u = Vec3::X * width * 0.5;
        let v = Vec3::Z * depth * 0.5;
        m.face([a - u - v, a - u + v, a + u + v, a + u - v], LINE, MID);
    };
    stripe(0., 0., 0.18, 40.);
    for s in SIDES {
        stripe(36.5 * s, 0., 0.19, 40.);
        stripe(0., 20. * s, 73., 0.19);
        stripe(25. * s, 0., 0.18, 24.);
        for side in SIDES {
            stripe(30.75 * s, side * 12., 11.5, 0.18);
        }
    }
    for j in 0..40 {
        let at = |i: i32, r| {
            let (s, c) = (i as f32 * TAU / 40.).sin_cos();
            p(s * r, 0.84, c * r)
        };
        m.face(
            [at(j, 6.), at(j, 6.2), at(j + 1, 6.2), at(j + 1, 6.)],
            LINE,
            MID,
        );
    }
}

fn stadium(m: &mut Mesh) {
    // Follow the exact 44-sector, double-wave roof profile. Clasp both
    // edges with curved steel chords and suspend a second glass
    // rim above the existing opaque membrane.
    let beam = |i: i32, r: f32, lift: f32| {
        let a = TAU * i as f32 / 44.;
        let (s, c) = a.sin_cos();
        p(
            (53. + r) * s,
            22.55 + 4. * (2. * a).sin() + 0.18 * r + lift,
            (41. + r) * c,
        )
    };
    for i in 0..44 {
        let a = beam(i, -8., 0.);
        let b = beam(i, 8.5, 0.9);
        let top = beam(i, 3., 3.);
        let next = beam(i + 1, 3., 3.);
        for (u, v, r, color) in [
            (a, top, 0.22, IVORY),
            (top, b, 0.22, IVORY),
            (top, next, 0.23, STEEL),
            (a, beam(i + 1, -8., 0.), 0.28, IVORY),
            (b, beam(i + 1, 8.5, 0.9), 0.29, IVORY),
        ] {
            tube(m, u, v, r, color, MID);
        }
        tube(m, b, next, 0.105, IVORY, NEAR);
        m.face(
            [
                a,
                beam(i, -4., 0.45),
                beam(i + 1, -4., 0.45),
                beam(i + 1, -8., 0.),
            ],
            GLASS,
            MID,
        );
        let base = beam(i, 9.5, 0.);
        tube(m, base.with_y(0.), b, 0.31, STEEL, MID);
        // Upper concession windows and a lit ribbon facing the concourse.
        for (lo, hi, paint) in [(6., 9.4, GLASS), (9.4, 9.88, BRASS), (11., 11.34, LAMP)] {
            let edge = |idx, h| beam(idx, 10.3, 0.).with_y(h);
            m.face(
                [edge(i, lo), edge(i + 1, lo), edge(i + 1, hi), edge(i, hi)],
                paint,
                MID,
            );
        }
        if i % 2 == 0 {
            let j = beam(i, 10.6, 0.);
            tube(m, j.with_y(0.), j.with_y(12.8), 0.33, IVORY, MID);
        }
    }
    for s in SIDES {
        // Goals, back supports and parallel net strands.
        for j in -6_i32..=6 {
            let z = j as f32 * 0.6;
            tube(
                m,
                p(36.5 * s, 3.35, z),
                p(38.25 * s, 0.83, z),
                if j.abs() == 6 { 0.082 } else { 0.025 },
                IVORY,
                NEAR,
            );
        }
        for j in 1..5 {
            let x = (36.5 + 0.35 * j as f32) * s;
            let y = 3.35 - j as f32 * 0.504;
            tube(m, p(x, y, -3.6), p(x, y, 3.6), 0.024, IVORY, NEAR);
        }
        for t in SIDES {
            let x = 46. * s;
            let z = 38. * t;
            m.block(p(x, 31.35, z - 1.2 * t), p(11.9, 3.3, 0.26), DARK, MID);
            for u in -3..=3 {
                for row in [31.64, 33.1] {
                    m.block(
                        p(x + 1.55 * u as f32, row, z - 1.39 * t),
                        p(1.23, 1.12, 0.24),
                        LAMP,
                        NEAR,
                    );
                }
            }
            tube(m, p(x, 26., z), p(x + 5.4 * s, 31.7, z), 0.17, STEEL, MID);
            tube(m, p(x, 26., z), p(x - 5.4 * s, 31.7, z), 0.17, STEEL, MID);
        }
    }
}

fn athletics(m: &mut Mesh) {
    // Court boundaries were in the original near-only batch, absent from
    // the native city. A single plane per stripe avoids paper-thin boxes.
    for x in [-33., -11., 11., 33.] {
        let mut stripe = |u: f32, v: f32, w: f32, d: f32| {
            let a = p(x + u, 0.592, 12. + v);
            let b = Vec3::X * w * 0.5;
            let c = Vec3::Z * d * 0.5;
            m.face([a - b - c, a - b + c, a + b + c, a + b - c], LINE, MID);
        };
        for side in SIDES {
            for t in [7., 5.31] {
                stripe(side * t, 0., 0.19, 29.);
            }
            stripe(0., 14.5 * side, 13.81, 0.19);
            stripe(0., 7.5 * side, 10.43, 0.19);
        }
        stripe(0., 0., 0.18, 14.8);
        for side in SIDES {
            for j in -2..=2 {
                m.block(
                    p(x + 5. * j as f32, 0., 12. + 20. * side),
                    p(0.17, 4.4, 0.17),
                    DARK,
                    NEAR,
                );
            }
            for j in 1..=6 {
                m.block(
                    p(x, 0.715 * j as f32, 12. + 20. * side),
                    p(20., 0.085, 0.12),
                    STEEL,
                    NEAR,
                );
            }
        }
    }
    for u in [-45., 0., 45.] {
        for side in SIDES {
            let z = 12. + 17. * side;
            m.block(p(u, 0., z), p(0.32, 12., 0.32), STEEL, MID);
            m.block(p(u, 11.78, z), p(3.64, 0.84, 0.82), STEEL, MID);
            for s in SIDES {
                m.block(
                    p(u + s * 0.85, 11.84, z - 0.43 * side),
                    p(1.42, 0.62, 0.18),
                    LAMP,
                    NEAR,
                );
            }
        }
    }
    for s in SIDES {
        m.block(p(s * 46., 0., 12.), p(3.4, 0.48, 23.), STONE, MID);
        for j in -2..=2 {
            m.block(
                p(s * 47., 0.48, 12. + 5. * j as f32),
                p(0.28, 3.92, 0.28),
                STEEL,
                NEAR,
            );
        }
        m.block(p(s * 46., 4.4, 12.), p(4.6, 0.31, 23.), IVORY, MID);
        m.block(p(s * 46., 4.72, 12.), p(3.65, 0.13, 22.), GLASS, MID);
    }
}

fn clock(m: &mut Mesh, origin: Vec3) {
    // The native drum carries the clock casing. Add brass chapter marks,
    // a recessed ivory dial and a pair of hands in each of its four frames.
    for i in 0..4 {
        site(m, origin, PI * 0.5 * i as f32, |m| {
            let dial = |r: f32, j: i32, z: f32| {
                let (s, c) = (j as f32 * TAU / 24.).sin_cos();
                p(r * s, r * c, z)
            };
            for j in 0..24 {
                m.face(
                    [
                        dial(2.08, j, 6.46),
                        dial(2.08, j + 1, 6.46),
                        dial(2.29, j + 1, 6.46),
                        dial(2.29, j, 6.46),
                    ],
                    BRASS,
                    NEAR,
                );
                if j % 2 == 0 {
                    let inner = if j % 6 == 0 { 1.48 } else { 1.65 };
                    tube(
                        m,
                        dial(inner, j, 6.56),
                        dial(1.93, j, 6.56),
                        0.067,
                        DARK,
                        NEAR,
                    );
                }
            }
            for j in 0..12 {
                m.face(
                    [
                        dial(0., 0, 6.44),
                        dial(2.1, 2 * j + 2, 6.44),
                        dial(2.1, 2 * j + 1, 6.44),
                        dial(2.1, 2 * j, 6.44),
                    ],
                    LAMP,
                    MID,
                );
            }
            tube(m, p(0., 0., 6.69), p(-0.91, 0.58, 6.69), 0.106, DARK, NEAR);
            tube(m, p(0., 0., 6.68), p(1.24, 0.86, 6.68), 0.085, DARK, NEAR);
        });
    }
    m.block(origin + p(0., 15.8, 0.), p(0.45, 3.6, 0.45), BRASS, MID);
    m.block(origin + p(0., 18.72, 0.), p(0.84, 0.78, 0.84), BRASS, MID);
}

fn campus(m: &mut Mesh) {
    clock(m, p(0., 36.14, -27.));
    // Arches between the nine original portico columns.
    for i in -4..4 {
        let x = (i as f32 + 0.5) * 5.91;
        for k in 0..8 {
            let edge = |j: i32, z: f32| {
                let (s, c) = (PI * j as f32 / 8.).sin_cos();
                p(x + 2.66 * c, 3.61 + s * 2.51, z)
            };
            for z in [29.65, 30.35] {
                let a = edge(k, z);
                let b = edge(k + 1, z);
                let mut q = [a, b, b.with_y(6.4), a.with_y(6.4)];
                if z > 30. {
                    q.reverse();
                }
                m.face(q, IVORY, MID);
            }
            m.face(
                [
                    edge(k, 29.65),
                    edge(k, 30.35),
                    edge(k + 1, 30.35),
                    edge(k + 1, 29.65),
                ],
                STONE,
                MID,
            );
        }
    }
    for side in SIDES {
        let x = side * 24.75;
        // North wing skylights and a stepped copper cap.
        m.block(p(x, 19.04, -36.), p(28., 0.52, 7.8), GREEN, MID);
        for i in -2..=2 {
            let dx = x + i as f32 * 5.3;
            m.block(p(dx, 19.54, -36.), p(4.94, 0.38, 6.75), GLASS, MID);
            m.block(p(dx, 19.91, -36.), p(0.13, 0.15, 6.78), COPPER, NEAR);
        }
        for i in -3..=3 {
            let z = -7. + i as f32 * 6.63;
            m.block(p(26. * side, 0., z), p(0.64, 4.8, 0.64), STONE, MID);
            m.block(p(26. * side, 4.45, z), p(1.34, 0.57, 1.48), IVORY, MID);
        }
        m.block(p(26.9 * side, 4.97, -7.), p(4.54, 0.43, 45.), GREEN, MID);
        for i in -1..=1 {
            m.block(
                p(26.9 * side, 5.38, -7. + i as f32 * 14.5),
                p(3.31, 0.17, 13.7),
                GLASS,
                MID,
            );
        }
    }
}

// Three barrel vaults per hall. Match the six-sided native barrel at its
// spring line, raise the glazed lanterns clear of the original roof ridge.
fn hall(m: &mut Mesh, width: f32, depth: f32, glasshouse: bool) {
    let bronze = if glasshouse { STEEL } else { COPPER };
    let half = width / 6.;
    for i in -1..=1 {
        let x = i as f32 * 2. * half;
        let arch = |j: i32, z: f32| {
            let (s, c) = (PI * j as f32 / 12.).sin_cos();
            p(x + (half + 0.09) * c, 11.62 + 7.97 * s, z)
        };
        for j in 0..12 {
            for k in -3..=3 {
                let z = k as f32 * (depth + 2.) / 6.;
                tube(m, arch(j, z), arch(j + 1, z), 0.126, bronze, MID);
            }
            if (glasshouse && j > 0 && j < 11) || (4..8).contains(&j) {
                let end = depth * 0.5 + 0.94;
                m.face(
                    [
                        arch(j, -end),
                        arch(j + 1, -end),
                        arch(j + 1, end),
                        arch(j, end),
                    ],
                    GLASS,
                    MID,
                );
            }
        }
        for j in [2, 4, 6, 8, 10] {
            let d = depth * 0.5 + 1.;
            tube(m, arch(j, -d), arch(j, d), 0.115, bronze, MID);
        }
        for s in SIDES {
            let end = depth * 0.5 + 1.08;
            for j in 1..12 {
                let peak = arch(j, s * end);
                tube(m, peak.with_y(11.57), peak, 0.087, bronze, NEAR);
            }
            m.block(
                p(x, 4.68, s * (end + 3.97)),
                p(2. * half, 0.27, 0.32),
                LAMP,
                MID,
            );
        }
    }
    for s in SIDES {
        for i in -4..=4 {
            m.block(
                p(width * 0.5 * s, 0., i as f32 * depth / 9.),
                p(0.61, 11.97, 0.65),
                bronze,
                MID,
            );
        }
    }
}

fn exchange(m: &mut Mesh) {
    site(m, p(-5., 0., -14.), 0., |m| hall(m, 76., 35., false));
    clock(m, p(41., 39.14, -13.));
    for i in -4..=4 {
        for z in [20., 32.] {
            let x = i as f32 * 11.;
            for s in SIDES {
                m.block(p(x + s * 2.74, 0., z), p(0.23, 3.66, 0.23), IVORY, NEAR);
            }
            for j in -2..=2 {
                let color = match (j + i + 6) % 3 {
                    0 => [0.76, 0.19, 0.05, 0.],
                    1 => [0.65, 0.47, 0.07, 0.],
                    _ => [0.18, 0.43, 0.07, 0.],
                };
                m.block(
                    p(x + j as f32, 2., z + 0.61),
                    p(0.87, 0.41, 1.65),
                    color,
                    NEAR,
                );
            }
        }
    }
}

const OFFICES: &[u8] = include_bytes!("../../assets/civic_towers.bin");
fn offices(m: &mut Mesh) {
    // Keep the centre of each roof clear for existing cooling stacks, solar
    // arrays and helicopter pads. Corner blades fasten outside the parapet.
    let owners=super::buildings::ids(include_str!("../civic_towers.csv"));
    for (index, record) in OFFICES.chunks_exact(28).enumerate() {
        if super::district::infill::FRAMES
            .binary_search(&(index as u32))
            .is_ok()
        {
            continue;
        }
        let [x, y, z, yaw, w, d, style]: [f32; 7] = std::array::from_fn(|i| {
            f32::from_le_bytes(record[i * 4..i * 4 + 4].try_into().unwrap())
        });
        let owner=owners[index];if super::buildings::edit(owner).is_some_and(|c|c.finish==5){continue}
        let first=m.vertices.len();
        site(m, p(x, y, z), yaw, |m| {
            let trim = if style == 4. {
                COPPER
            } else if index % 2 == 0 {
                STEEL
            } else {
                GREEN
            };
            let rise = if style == 4. { 4.2 } else { 2.6 };
            for s in SIDES {
                for t in SIDES {
                    let u = s * (w * 0.5 - 0.46);
                    let v = t * (d * 0.5 + 0.59);
                    m.block(p(u, -6.35, v), p(1.08, rise + 6.35, 0.97), trim, MID);
                    m.block(p(u, rise, v), p(1.09, 0.34, 0.99), LAMP, MID);
                }
                for h in [1.32, rise - 0.32] {
                    m.block(
                        p(0., h, s * (0.5 * d + 0.59)),
                        p(w - 0.92, 0.23, 0.29),
                        trim,
                        MID,
                    );
                }
                let side = s * (d * 0.5 + 0.54);
                let half = w * 0.5 - 0.89;
                let a = p(-half, 1.46, side);
                let b = p(half, 1.46, side);
                let r = Vec3::Y * (rise - 1.82);
                let mut q = [a, b, b + r, a + r];
                if s < 0. {
                    q.reverse();
                }
                let mut glass = GLASS;
                glass[3] = if super::district::infill::SOFT_FRAMES
                    .binary_search(&(index as u32))
                    .is_ok()
                {
                    49.
                } else {
                    GLASS[3] + super::district::ORDINARY
                };
                m.face(q, glass, MID);
            }
        });m.mark(first,owner);
    }
}

impl Mesh {
    pub(super) fn obstruction_posts(&mut self) {
        let owners=super::buildings::ids(include_str!("../obstruction.csv"));
        let mut active=owners.into_iter().enumerate().filter(|(i,_)|super::district::infill::LIGHTS.binary_search(&(*i as u32)).is_err()).map(|(_,id)|id);
        for row in super::beacon_data().chunks_exact(16) {
            let first=self.vertices.len();
            let [x, y, z, _]: [f32; 4] = bytemuck::pod_read_unaligned(row);
            self.block(p(x, y - 0.07, z), p(0.42, 0.24, 0.42), STEEL, NEAR);
            self.block(p(x, y + 0.17, z), p(0.14, 0.71, 0.14), DARK, NEAR);
            self.block(
                p(x, y + 0.88, z),
                p(0.31, 0.32, 0.31),
                [0.43, 0.012, 0.007, 34.],
                MID,
            );
            if crate::studio::launch().is_none(){self.mark(first,active.next().unwrap());}
        }
    }
    pub(super) fn grandstands(&mut self) {
        let first = self.indices.len();
        site(self, ARENA, YAW, bowl);
        self.day_site(first, "anchor-stadium.0", ARENA, u32::MAX);
    }
    pub(super) fn waterfront_details(&mut self) {
        site(self, p(2745.36, 47.96, -157.996), -0.02, |m| {
            clock(m, Vec3::ZERO);
            // Copper seams follow the four hips of the clock roof.
            for s in SIDES {
                for t in SIDES {
                    tube(
                        m,
                        p(6.96 * s, 3.4, 6.96 * t),
                        p(0., 16.49, 0.),
                        0.124,
                        COPPER,
                        MID,
                    );
                }
            }
            for y in [-3.62, 2.87] {
                m.block(p(0., y, 0.), p(13.47, 0.23, 13.47), BRASS, MID);
            }
        });
        for (centre, angle, w, d, ferry) in [
            (p(2890.37, 12.82, -170.986), 0.045, 96., 47., false),
            (p(3224.32, 12.82, -166.987), -0.08, 61., 42., true),
        ] {
            site(self, centre, angle, |m| {
                hall(m, w, d, ferry);
                // Separate market counters from the boarding gates. These
                // bays occupy the colonnade between the shell and the stalls.
                let half = w / 20.;
                for i in 0..10 {
                    let x = half * (2 * i - 9) as f32;
                    let z = d * 0.5 + 5.5;
                    let paint = if ferry {
                        STEEL
                    } else if i % 2 == 0 {
                        COPPER
                    } else {
                        GREEN
                    };
                    m.block(p(x, 4.64, z), p(half * 1.89, 0.49, 0.33), paint, MID);
                    for side in SIDES {
                        let end = x + side * half * 0.83;
                        tube(
                            m,
                            p(end, 4.66, z),
                            p(end, 7.27, z - 3.8),
                            0.085,
                            STEEL,
                            NEAR,
                        );
                    }
                    if ferry {
                        m.block(p(x, 3.66, z), p(half * 1.43, 0.9, 0.26), DARK, NEAR);
                        m.block(p(x, 3.94, z + 0.16), p(half * 0.82, 0.15, 0.09), LAMP, NEAR);
                    } else {
                        m.block(p(x, 0., z - 0.68), p(half * 1.72, 1.13, 1.24), STONE, NEAR);
                        m.block(
                            p(x, 1.13, z - 0.68),
                            p(half * 1.78, 0.16, 1.31),
                            STEEL,
                            NEAR,
                        );
                    }
                }
            });
        }
    }
    pub(super) fn civic_details(&mut self) {
        // Coordinates retain the spiral lot search offsets (not the
        // metre-rounded labels printed by the atlas).
        let first = self.indices.len();
        site(self, ARENA, YAW, stadium);
        self.day_site(first, "anchor-stadium.0", ARENA, u32::MAX);
        site(self, p(1750., 22.81, -2000.), 0.36, athletics);
        site(self, p(2610., 22.81, -1830.), 0.36, campus);
        site(self, p(2029.9797, 22.81, -4090.311), -0.13086243, exchange);
        site(self, p(3124.6797, 22.81, -2873.2009), -0.29312504, |m| {
            site(m, p(0., 0., -9.), 0., |m| hall(m, 72., 38., true))
        });
        offices(self);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn low_lying_port_sites_use_their_own_datum() {
        let mut m = Mesh::default();
        m.waterfront_details();
        assert!(m.vertices.len() < 18000);
        assert!(m.vertices.iter().all(|v| {
            Vec3::from(v.p).is_finite()
                && Vec3::from(v.n).is_normalized()
                && (12.6..68.).contains(&v.p[1])
        }));
    }
    #[test]
    fn bowl_has_three_clear_tiers_and_the_field_is_unobstructed() {
        let mut m = Mesh::default();
        bowl(&mut m);
        assert!(m.vertices.len() < 18000);
        for v in &m.vertices {
            let [x, y, z] = v.p;
            assert!(Vec3::from(v.n).is_normalized());
            assert!(y >= 0. && y < 15.5);
            if v.part == 3.53 {
                assert!(x.abs() > 36.5 || z.abs() > 20.);
            }
        }
    }
    #[test]
    fn civic_geometry_is_finite_anchored_and_bounded() {
        let mut m = Mesh::default();
        m.civic_details();
        eprintln!(
            "civic details: {} vertices, {} triangles",
            m.vertices.len(),
            m.indices.len() / 3
        );
        assert!(!OFFICES.is_empty() && OFFICES.len() % 28 == 0);
        assert!(m.vertices.len() < 50_000);
        for v in &m.vertices {
            assert!(Vec3::from(v.n).is_normalized() && Vec3::from(v.p).is_finite());
            assert!(v.p[1] >= 22.7);
            assert!(matches!(v.part, NEAR | MID));
        }
        for tri in m.indices.chunks_exact(3) {
            let [a, b, c] = [0, 1, 2].map(|j| Vec3::from(m.vertices[tri[j] as usize].p));
            let normal = Vec3::from(m.vertices[tri[0] as usize].n);
            assert!(
                (b - a).cross(c - a).dot(normal) > 0.0001,
                "reversed or collapsed face: {a} {b} {c}"
            );
        }
    }

    #[test]
    fn glass_roof_normals_face_sky() {
        let mut m = Mesh::default();
        hall(&mut m, 72., 38., true);
        hall(&mut m, 76., 35., false);
        let roof: Vec<_> = m.vertices.iter().filter(|v| v.paint == GLASS).collect();
        assert_eq!(roof.len(), (10 + 4) * 3 * 4);
        assert!(roof.iter().all(|v| v.n[1] > 0.));
        let mut stadium_mesh = Mesh::default();
        stadium(&mut stadium_mesh);
        assert!(stadium_mesh
            .vertices
            .iter()
            .filter(|v| v.paint == GLASS && v.p[1] > 13.)
            .all(|v| v.n[1] > 0.));
    }

    #[test]
    fn original_venue_frames_and_roof_clearances() {
        let mut m = Mesh::default();
        m.civic_details();
        let hit = |p: Vec3| m.vertices.iter().any(|v| Vec3::from(v.p).distance(p) < 1.);
        // Surveyed bell-tower and athletics locations are rotated about site
        // centres, not about the centre of a rounded Atlas parcel.
        assert!(hit(p(2600.49, 77.7, -1855.27)));
        assert!(hit(p(
            1750. + 29. * 0.36_f32.sin(),
            34.8,
            -2000. + 29. * 0.36_f32.cos()
        )));
        let mut m = Mesh::default();
        offices(&mut m);
        assert!(m.vertices.iter().all(|v| v.p[1] > 77.));
        assert_eq!(
            m.vertices
                .iter()
                .filter(
                    |v| v.paint[3] == GLASS[3] + super::super::district::ORDINARY
                        || v.paint[3] == 49.
                )
                .count(),
            (OFFICES.len() / 28 - super::super::district::infill::FRAMES.len()) * 2 * 4
        );
    }
}
