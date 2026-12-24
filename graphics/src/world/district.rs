//! Compact coastal lots. All roofs are physical meshes. At long range glass,
//! shutters and road markings integrate to a filtered material in scene.wgsl.
use super::{bed, Dice, Mesh, Vec3};
const IVORY: [f32; 4] = [0.77, 0.78, 0.72, 0.];
const ZINC: [f32; 4] = [0.145, 0.173, 0.208, 0.];
const TILES: [[f32; 4]; 4] = [
    [0.60, 0.13, 0.065, 1.],
    [0.08, 0.235, 0.28, 1.],
    [0.68, 0.387, 0.125, 1.],
    [0.2, 0.235, 0.31, 1.],
];

// Use all four corners so a planted base never hovers over a hillside.
fn foundation(x: f32, z: f32, w: f32, d: f32) -> Option<(Vec3, f32)> {
    let mut low = bed(x, z);
    let mut high = low;
    for i in [-0.5, 0.5] {
        for j in [-0.5, 0.5] {
            let y = bed(x + w * i, z + d * j);
            low = low.min(y);
            high = high.max(y);
        }
    }
    (low > 5. && high < 96. && high - low < 6.)
        .then_some((Vec3::new(x, low - 1.7, z), high - low + 1.7))
}

impl Mesh {
    fn avenue_tree(&mut self, x: f32, z: f32, rng: &mut Dice) {
        let y = bed(x, z);
        if !(5.8..84.).contains(&y) {
            return;
        }
        let p = Vec3::new(x, y - 0.84, z);
        let h = 6.2 + 5.75 * rng.next();
        let r = 1.93 + 1.52 * rng.next();
        let tint = rng.next();
        let green = [
            0.018 + 0.067 * tint,
            0.074 + 0.119 * tint,
            0.017 + 0.026 * tint,
            0.,
        ];
        let bottom = p + Vec3::Y * h * 0.27;
        let top = p + Vec3::new(tint - 0.5, h, 0.62 - tint);
        let edge = |i: i32, b: f32| {
            let az = (i % 5) as f32 * std::f32::consts::TAU / 5. + tint * 3.4;
            p + Vec3::new(
                az.sin() * r * b,
                h * (0.53 + 0.066 * az.cos()),
                r * az.cos(),
            )
        };
        // Five-sided convex crowns with independent mid and shoulder rings.
        for k in 0..5 {
            let (a, b) = (edge(k, 1.), edge(k + 1, 1.));
            let (c, d) = (
                edge(k, 0.78) + Vec3::Y * h * 0.24,
                edge(k + 1, 0.78) + Vec3::Y * h * 0.24,
            );
            self.face([a, b, d, c], green, 3.);
            self.face([c, d, top, c], green, 3.);
            self.face([b, a, bottom, b], green, 3.);
        }
        self.block(
            p,
            Vec3::new(0.48, h * 0.48, 0.48),
            [0.147, 0.094, 0.061, 0.],
            3.,
        );
    }

    pub(super) fn district(&mut self) {
        // Stable lots, with room for eaves and a separate airport perimeter.
        let mut small = Dice(391);
        for (cx, cz) in [(-1150., 2440.), (-1100., 3150.), (716., 4060.)] {
            for j in -9..9 {
                for i in -13..13 {
                    if small.next() < 0.19 || j == 2 || i == -4 {
                        continue;
                    }
                    let x = cx + i as f32 * 29. + (j as f32 * 0.19).sin() * 37. + small.next() * 5.;
                    let z = cz + j as f32 * 25. + small.next() * 5.;
                    if (x - 1160.).abs() < 355. && z > 4180. {
                        continue;
                    }
                    let w = 10. + small.next() * 9.;
                    let Some((p, base)) = foundation(x, z, w, 14.) else {
                        continue;
                    };
                    let h = base + 4. + (3. * small.next()).floor() * 3.4;
                    let mut paint = IVORY;
                    paint[3] = small.next();
                    let top = TILES[(small.next() * 4.) as usize];
                    self.block(p, Vec3::new(w, h, 14.), paint, 1.);
                    let ridge = p + Vec3::Y * (h + 3.);
                    let dx = Vec3::X * (w * 0.5 + 0.51);
                    for a in [-1., 1.] {
                        let span = a * dx;
                        let down = Vec3::new(0., -3.25, 7.58 * a);
                        self.face(
                            [
                                ridge - span,
                                ridge - span + down,
                                ridge + span + down,
                                ridge + span,
                            ],
                            top,
                            3.,
                        );
                        let end = ridge + Vec3::X * w * 0.5 * a;
                        let eave = end - Vec3::Y * 3.1;
                        self.face(
                            [end, eave + Vec3::Z * 7.2 * a, eave - Vec3::Z * 7.2 * a, end],
                            paint,
                            3.,
                        );
                    }
                    if paint[3] > 0.58 {
                        self.block(
                            p + Vec3::new(w * 0.26, h, 3.),
                            Vec3::new(1.38, 3.2, 1.05),
                            ZINC,
                            3.,
                        );
                    }
                }
            }
        }
        let mut rand = Dice(713);
        let mut verge = Dice(137);
        for i in -10..32 {
            for j in 0..38 {
                // Curving avenues follow the same curves in scene.wgsl.
                let z = 320. - j as f32 * 67. + rand.next() * 9.;
                let x = 1610. + i as f32 * 60. + (z * 0.0027).sin() * 106. + rand.next() * 7.;
                let corner = z + 23.;
                let vx = 1613.5 + i as f32 * 60. + (corner * 0.0027).sin() * 106.;
                if verge.next() > 0.12 {
                    for dx in [-16., -6., 6., 16.] {
                        if verge.next() > 0.24 {
                            self.avenue_tree(vx + dx, corner, &mut verge);
                        }
                    }
                }
                if rand.next() < 0.18 {
                    for _ in 0..5 {
                        let a = x + verge.next() * 30. - 15.;
                        let b = z + verge.next() * 31. - 15.;
                        self.avenue_tree(a, b, &mut verge);
                    }
                    continue;
                }
                let w = 22. + rand.next() * 12.;
                let d = 20. + rand.next() * 16.;
                let Some((p, base)) = foundation(x, z, w, d) else {
                    continue;
                };
                let u = (x - 1830.).hypot(z + 750.);
                let h = base + 8. + rand.next().powi(2) * (22. + 176. * (-u / 460.).exp());
                let tint = rand.next();
                let paint = [
                    0.41 + 0.37 * tint,
                    0.50 + 0.21 * tint,
                    0.54 + 0.12 * tint,
                    rand.next(),
                ];
                let bank = (i + 2 * j + 10) as usize;
                let style = ((rand.next() * 5.) as usize + bank) % 5;
                let cap = p + Vec3::Y * h;
                match style {
                    0 if h > 24. => {
                        // Set-back waterfront hotels.
                        self.block(p, Vec3::new(w, h * 0.27, d), paint, 1.);
                        self.block(
                            p + Vec3::Y * h * 0.27,
                            Vec3::new(w * 0.78, h * 0.73, d * 0.81),
                            paint,
                            1.,
                        );
                        for f in 1..=(h * 0.73 / 7.1) as usize {
                            self.block(
                                cap - Vec3::Y * (f as f32 * 7.1 - 0.12),
                                Vec3::new(w * 0.86, 0.61, d * 0.88),
                                IVORY,
                                3.,
                            );
                        }
                    }
                    1 => {
                        self.block(p, Vec3::new(w, h, d), [0.067, 0.177, 0.229, 0.], 8.);
                        for s in [-1., 1.] {
                            self.block(
                                p + Vec3::X * (s * w * 0.446),
                                Vec3::new(1.87, h + 1., d + 1.1),
                                paint,
                                3.,
                            );
                        }
                    }
                    2 => {
                        // Low podium with an offset pair of apartment wings.
                        self.block(p, Vec3::new(w, h * 0.35, d), ZINC, 9.);
                        self.block(
                            p + Vec3::new(-w * 0.22, h * 0.35, -d * 0.08),
                            Vec3::new(w * 0.48, h * 0.65, d * 0.73),
                            paint,
                            1.,
                        );
                        self.block(
                            p + Vec3::new(w * 0.23, h * 0.35, d * 0.10),
                            Vec3::new(w * 0.40, h * 0.43, d * 0.68),
                            IVORY,
                            1.,
                        );
                    }
                    _ => {
                        self.block(p, Vec3::new(w, h, d), paint, 1.);
                        self.block(cap, Vec3::new(w + 1.16, 0.73, d + 1.16), ZINC, 3.);
                    }
                }
                let roof = match style {
                    2 => cap - Vec3::X * (0.22 * w),
                    3 | 4 => cap + Vec3::Y * 0.73,
                    _ => cap,
                };
                let volume = Vec3::new(w * 0.32, 1.38 + h * 0.04, d * 0.26);
                self.block(roof, volume, IVORY, 9.);
                self.block(
                    roof + Vec3::Y * volume.y,
                    Vec3::new(volume.x * 0.84, 0.47, volume.z * 0.79),
                    ZINC,
                    3.,
                );
                if style == 4 || style == 1 {
                    let row = roof - Vec3::Z * (d * 0.31);
                    for j in [-1., 0., 1.] {
                        let unit = row + Vec3::X * (j * 4.);
                        self.block(unit, Vec3::new(3., 1.38, 3.7), ZINC, 9.);
                        self.block(unit + Vec3::Y * 1.38, Vec3::new(2.64, 0.2, 3.41), IVORY, 3.);
                    }
                }
                if style == 3 {
                    self.block(
                        roof + Vec3::Z * (0.305 * d),
                        Vec3::new(w * 0.72, 0.51, d * 0.27),
                        [0.018, 0.16, 0.31, 0.],
                        8.,
                    );
                }
            }
        }
    }
}
