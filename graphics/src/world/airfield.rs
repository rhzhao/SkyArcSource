//! Survey-aligned buildings. Runways, shoulders and taxi centre coordinates
//! come from the same FIELD as the flight surface sampler.
use super::{Dice, Mesh, Vec3};
const STONE: [f32; 4] = [0.53, 0.575, 0.59, 0.];
const TRIM: [f32; 4] = [0.085, 0.114, 0.148, 0.];
const GLASS: [f32; 4] = [0.055, 0.143, 0.194, 0.];
const ROOF: [f32; 4] = [0.24, 0.307, 0.358, 0.];
const PAINT: [f32; 4] = [0.88, 0.238, 0.026, 0.];

impl Mesh {
    fn airfield_bay(&mut self, p: Vec3, side: f32, style: i32) {
        let inward = -side * Vec3::X;
        let at = |a: f32, h: f32, b: f32| p + inward * a + Vec3::Y * h + Vec3::Z * b;
        let band = [
            PAINT,
            [0.005, 0.366, 0.393, 0.],
            [0.057, 0.162, 0.338, 0.],
            [0.728, 0.475, 0.129, 0.],
        ][style as usize];
        if style == 1 {
            // Glazed terminal, deep eaves, cantilevered passenger galleries.
            self.block(p, Vec3::new(73., 7.2, 122.), STONE, 3.);
            self.block(at(2., 7.2, 0.), Vec3::new(76., 10., 126.), GLASS, 8.);
            self.block(at(2., 11., 0.), Vec3::new(78., 0.68, 128.), STONE, 3.);
            self.block(at(1., 17.2, 0.), Vec3::new(88., 1.15, 137.), TRIM, 3.);
            self.block(at(1., 18.35, 0.), Vec3::new(84., 0.8, 133.), STONE, 3.);
            self.block(at(0., 19.15, -18.), Vec3::new(24., 4., 57.), ROOF, 9.);
            for i in -6..=6 {
                self.block(
                    at(41., 0., i as f32 * 10.),
                    Vec3::new(1.41, 17.25, 1.24),
                    STONE,
                    3.,
                );
            }
            for d in [-38., 0., 38.] {
                self.block(at(49., 5.1, d), Vec3::new(24., 4.3, 5.), STONE, 9.);
                self.block(at(59., 0., d), Vec3::new(2.2, 5.1, 2.2), TRIM, 3.);
                self.block(at(61., 4.9, d), Vec3::new(5., 4.8, 5.6), band, 3.);
            }
        } else {
            let h = [14., 18., 21., 12.][style as usize];
            self.block(p, Vec3::new(80., h, 90.), STONE, 9.);
            let z_width = if style == 2 { 39. } else { 35. };
            self.block(
                at(40.25, 0., 0.),
                Vec3::new(0.68, h - 1., z_width * 2.),
                TRIM,
                3.,
            );
            for j in -4..4 {
                let z = (j as f32 + 0.5) * z_width / 4.;
                let x = 40.84 + 0.18 * (j % 2) as f32;
                self.block(
                    at(x, 0., z),
                    Vec3::new(0.47, h - 2.2, z_width / 4. - 0.17),
                    ROOF,
                    9.,
                );
                self.block(
                    at(x + 0.26, h * 0.56, z),
                    Vec3::new(0.14, 1.96, z_width / 4. - 0.54),
                    GLASS,
                    8.,
                );
            }
            self.block(at(41.1, h - 1.75, 0.), Vec3::new(1.4, 1.59, 90.), band, 3.);
            for s in [-1., 1.] {
                self.block(
                    at(-1., h * 0.47, s * 45.25),
                    Vec3::new(69., 2.71, 0.66),
                    GLASS,
                    8.,
                );
                self.block(
                    at(-1., h * 0.47 + 2.71, s * 45.25),
                    Vec3::new(71., 0.49, 1.8),
                    band,
                    3.,
                );
                self.block(at(38., 0., s * 46.), Vec3::new(6., h + 0.2, 3.5), TRIM, 3.);
            }
            // A barrel roof with metal edge caps and skylight bands.
            let rise = [5.2, 0., 2.6, 7.9][style as usize];
            let roof = |i: usize| {
                let t = i as f32 / 12.;
                let y = h + rise * (std::f32::consts::PI * t).sin().max(0.);
                (y, 94. * t - 47.)
            };
            for i in 0..12 {
                let (a, z) = roof(i);
                let (b, v) = roof(i + 1);
                let c = if i == 4 || i == 7 { GLASS } else { ROOF };
                let mut top = [at(-43., a, z), at(-43., b, v), at(43., b, v), at(43., a, z)];
                if side > 0. {
                    top.reverse();
                }
                self.face(top, c, 3.);
                for s in [-1., 1.] {
                    let d = s * 41.3;
                    let mut face = [
                        at(d, h - 0.16, z),
                        at(d, a, z),
                        at(d, b, v),
                        at(d, h - 0.16, v),
                    ];
                    if side * s > 0. {
                        face.reverse();
                    }
                    self.face(face, STONE, 9.);
                }
            }
            self.block(at(-13., 0., 51.), Vec3::new(47., 7., 14.), ROOF, 3.);
            self.block(at(-13., 7., 51.), Vec3::new(49., 0.65, 16.), STONE, 3.);
        }
        // Airside electric tug and a tow train, outside the paved taxiway.
        let tug = at(64., 0.55, 45.);
        self.block(tug, Vec3::new(3.1, 1.48, 5.9), band, 3.);
        self.block(
            tug + Vec3::new(0., 1.48, 1.1),
            Vec3::new(2.83, 1.29, 2.32),
            GLASS,
            8.,
        );
        self.block(
            tug + Vec3::new(0., 2.77, 1.1),
            Vec3::new(3., 0.26, 2.67),
            STONE,
            3.,
        );
        for i in 0..3 {
            let train = tug - Vec3::Z * (5.8 + i as f32 * 5.1);
            self.block(train, Vec3::new(2.62, 0.74, 4.13), TRIM, 3.);
            self.block(
                train + Vec3::Y * 0.74,
                Vec3::new(2.45, 1.79, 3.96),
                STONE,
                9.,
            );
        }
    }
    pub(super) fn airfield(&mut self, rand: &mut Dice) {
        let [cx, cz, half, extent] = sky_world::FIELD[0];
        let [a, b, ..] = sky_world::FIELD[2];
        for side in [-1., 1.] {
            for j in 0..17 {
                if (j * 3 + side as i32).rem_euclid(7) == 2 || side < 0. && j == 9 {
                    continue;
                }
                let x = cx + side * (234. + 29. * rand.next());
                let z = cz - 1500. + j as f32 * 181.;
                self.airfield_bay(
                    Vec3::new(x, 23.47, z),
                    side,
                    (j * j + 2 * j + side as i32 + j / 4).rem_euclid(4),
                );
            }
            for j in 0..111 {
                let z = cz - extent + 10. + j as f32 * 30.;
                if z > cz + extent
                    || (a - (z - cz).abs()).abs() < 18.
                    || (b - (z - cz).abs()).abs() < 18.
                {
                    continue;
                }
                let p = Vec3::new(cx + side * (half - 2.), 24.03, z);
                self.block(p, Vec3::new(0.7, 0.29, 0.62), TRIM, 3.);
                self.block(
                    p + Vec3::Y * 0.29,
                    Vec3::new(0.56, 0.32, 0.49),
                    [1., 0.9, 0.53, 1.],
                    4.,
                );
                if j % 8 == 0 {
                    let marker = p + Vec3::X * side * 17.;
                    self.block(marker, Vec3::new(4.99, 1.51, 0.68), TRIM, 3.);
                    self.block(
                        marker + Vec3::Y * 1.51,
                        Vec3::new(4.99, 0.19, 0.68),
                        PAINT,
                        3.,
                    );
                }
            }
        }
        let tower = Vec3::new(cx - 178., 23.7, cz + 130.);
        self.block(tower, Vec3::new(13., 45., 12.), STONE, 9.);
        self.block(tower + Vec3::X * 6.4, Vec3::new(2., 45., 4.), GLASS, 8.);
        for i in 0..12 {
            let a = i as f32 * std::f32::consts::PI / 6.;
            let edge = |v: f32, r: f32, h: f32| tower + Vec3::new(r * v.cos(), h, r * v.sin());
            for (y, r, h, q, color, part) in [
                (40., 7., 45., 13., ROOF, 3.),
                (45., 14., 46., 14., STONE, 3.),
                (46., 10., 54., 12., GLASS, 8.),
                (54., 13., 55.9, 13., TRIM, 3.),
                (55.9, 13., 58., 5., STONE, 3.),
                (58., 5., 58.1, 0., TRIM, 3.),
            ] {
                let b = a + std::f32::consts::PI / 6.;
                self.face(
                    [edge(b, r, y), edge(a, r, y), edge(a, q, h), edge(b, q, h)],
                    color,
                    part,
                );
            }
            self.block(edge(a, 11.8, 46.), Vec3::new(0.54, 8., 0.54), STONE, 3.);
        }
        self.block(tower + Vec3::Y * 58., Vec3::new(0.78, 13., 0.78), TRIM, 3.);
        self.block(tower + Vec3::Y * 71., Vec3::splat(1.), PAINT, 4.);
    }
}
