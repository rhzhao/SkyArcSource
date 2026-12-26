//! Airport seen in SkyArcWeb, refitted for the wider native taxiways in
//! graphics/Airport.blend. Runway distances and luminaire spacing are native.
use super::{Dice, Mesh, Vec3, Vertex};
use sky_world::FIELD;
mod concourse;

const FIXTURE: [f32; 4] = [0.085, 0.114, 0.148, 0.];
const WHITE: [f32; 4] = [1., 0.94, 0.79, 1.];
const AMBER: [f32; 4] = [1., 0.66, 0.08, 1.];
const BLUE: [f32; 4] = [0.08, 0.38, 1., 1.];

impl Mesh {
    /// Single startup expansion from local panels into existing scenery
    /// tiles. The packed RGB channels are square roots of linear albedo.
    fn terminal(&mut self) {
        let [cx, cz, ..] = FIELD[0];
        let origin = Vec3::new(cx, 24., cz);
        let bytes = include_bytes!("../../assets/apron.bin");
        let mut panels = bytes.strip_prefix(b"APRON095").expect("apron format");
        self.vertices.reserve(panels.len() / 12);
        self.indices.reserve(panels.len() / 8);
        // Object boundaries from Airport.blend, in apron.py export order.
        let mut objects = [
            (3477, "airport-north"),
            (7083, "airport-south"),
            (3330, "airport-tower"),
            (1932, "airport-fire"),
            (3517, "airport-freight"),
            (2691, "airport-west"),
            (462, ""),
            (986, "airport-bridges"),
            (422, "airport-entry"),
        ]
        .into_iter();
        let mut current = objects.next();
        let mut start = self.indices.len();
        while !panels.is_empty() {
            let [flags, r, g, b] = panels[..4].try_into().unwrap();
            let part = (flags & 127) as f32;
            let len = 3 + (flags >> 7) as usize;
            let rgb = [r, g, b].map(|v| (v as f32 / 255.).powi(2));
            let paint = [rgb[0], rgb[1], rgb[2], 0.];
            panels = &panels[4..];
            let mut pts = [Vec3::ZERO; 4];
            for p in &mut pts[..len] {
                let data: [f32; 3] = bytemuck::pod_read_unaligned(&panels[..12]);
                *p = Vec3::from_array(data) + origin;
                panels = &panels[12..];
            }
            if pts[0].x < cx {
                for p in &mut pts[..len] {
                    p.x -= sky_world::PARALLEL[0];
                }
            }
            let n = (pts[1] - pts[0])
                .cross(pts[2] - pts[0])
                .normalize()
                .to_array();
            let i = self.vertices.len() as u32;
            self.vertices.extend(pts[..len].iter().map(|p| Vertex {
                p: p.to_array(),
                n,
                paint,
                part,
            }));
            self.indices.extend([i, i + 1, i + 2]);
            if len == 4 {
                self.indices.extend([i, i + 2, i + 3]);
            }
            if let Some((remaining, name)) = current.as_mut() {
                *remaining -= 1;
                if *remaining == 0 {
                    if !name.is_empty() {
                        self.day_site(start, name, origin, 0);
                    }
                    current = objects.next();
                    start = self.indices.len();
                }
            }
        }
    }

    fn apron_services(&mut self) {
        use super::expansion::trim;
        let zinc = [0.29, 0.32, 0.34, 0.];
        let apron = [0.29, 0.28, 0.26, 46.];
        // Gate openings on both approaches to the terminal and west service road.
        for side in [-1., 1.] {
            // Keep the security rails inland of the cut-back ends.
            for i in -88i32..88 {
                let point = |i: i32| {
                    let v = i as f32 * 20.;
                    let offset = if side < 0. {
                        572. - ((v.abs() - 1220.) * 0.82).clamp(0., 185.)
                    } else {
                        573. - ((v.abs() - 1335.) * 1.2).clamp(0., 208.)
                    };
                    let x = 1010. + side * (offset.min(2050. - v.abs()) - 33.);
                    Vec3::new(x, super::bed(x, 6200. + v), 6200. + v)
                };
                if side > 0. && i.abs() < 15 {
                    continue;
                }
                let (a, b) = (point(i), point(i + 1));
                trim(self, a + Vec3::Y, Vec3::new(0.18, 2.35, 0.18), FIXTURE);
                for h in [0.64, 1.95] {
                    let start = self.vertices.len();
                    trim(
                        self,
                        (a + b) * 0.5 + Vec3::Y * h,
                        Vec3::new(0.14, 0.15, 20.),
                        zinc,
                    );
                    for v in &mut self.vertices[start..] {
                        let t = (v.p[2] - a.z) / 20. - 0.5;
                        v.p[0] += (b.x - a.x) * t;
                        v.p[1] += (b.y - a.y) * t;
                    }
                }
            }
        }
        // East satellite. The alternating concourse bays share one
        // continuous glazed gallery, with a clear taxilane behind the tails.
        let concourse = self.vertices.len();
        for (i, z) in super::fleet::GATES.into_iter().enumerate() {
            let first = self.indices.len();
            let x = 1405. + if i % 2 == 0 { 0. } else { 11. };
            let p = Vec3::new(x, 24.07, z);
            let glass = [0.07, 0.165, 0.212, 32.];
            let roof = [0.62, 0.65, 0.64, 0.];
            let mut piece = |dx, y, dz, w, h, l, color| {
                trim(self, p + Vec3::new(dx, y, dz), Vec3::new(w, h, l), color)
            };
            piece(0., 4., 0., 42., 10., 64., zinc);
            piece(0., 10.3, 0., 43., 4., 64., glass);
            piece(0., 12.8, 0., 46., 1.3, 64., roof);
            for k in -3..=3 {
                piece(-21.7, 6., k as f32 * 9., 0.55, 13., 0.58, roof);
                piece(1., 13.6, k as f32 * 9., 28., 0.5, 3.9, glass);
            }
            let span = x - 21. - 1361.;
            piece(-21. - span * 0.5, 5., -7., span, 3.2, 3.9, zinc);
            piece(-21. - span * 0.5, 6.7, -7., span, 0.35, 4.2, roof);
            piece(1361. - x, 5., -5.2, 3.3, 3.4, 6.5, zinc);
            piece(1361. - x, 2., -7., 1., 4., 1., FIXTURE);
            // Interrupt the lead-in at the 7 m stand number panel.
            piece(1308.5 - x, 0.148, 0., 19., 0.025, 0.37, AMBER);
            piece(1343.5 - x, 0.148, 0., 35., 0.025, 0.37, AMBER);
            for side in [-1., 1.] {
                piece(1345. - x, 0.148, side * 26., 66., 0.025, 0.36, WHITE);
            }
            self.day_site(first, "airport-satellite", p, i as u32);
        }
        for v in &mut self.vertices[concourse..] {
            v.part = 3.53;
        }
        let west = self.vertices.len();
        // West service apron. Each marked bay serves one parked aircraft.
        for z in super::fleet::BAYS {
            let p = Vec3::new(930., 24.085, z);
            self.block(p - Vec3::Y * 0.32, Vec3::new(80., 0.32, 52.), apron, 3.);
            for side in [-1., 1.] {
                trim(
                    self,
                    p + Vec3::new(0., 0.009, side * 23.),
                    Vec3::new(79., 0.016, 0.3),
                    WHITE,
                );
            }
            trim(
                self,
                p + Vec3::new(18., 0.009, 0.),
                Vec3::new(43., 0.016, 0.27),
                AMBER,
            );
            trim(
                self,
                p + Vec3::new(-3., 0.009, 0.),
                Vec3::new(0.25, 0.016, 9.),
                AMBER,
            );
        }
        // Tugs, luggage dollies and floodlighting on the service side.
        for z in super::fleet::BAYS {
            let mast = Vec3::new(883., 24.08, z + 17.);
            trim(self, mast + Vec3::Y * 7., Vec3::new(0.28, 14., 0.28), zinc);
            trim(
                self,
                mast + Vec3::Y * 14.,
                Vec3::new(0.55, 0.62, 5.4),
                FIXTURE,
            );
            for k in -2..=2 {
                self.block(
                    mast + Vec3::new(0.32, 13.85, k as f32 * 1.1),
                    Vec3::new(0.21, 0.32, 0.81),
                    WHITE,
                    4.,
                );
            }
            for j in 0..4 {
                let car = Vec3::new(898., 24.105, z - 9. + 4.1 * j as f32);
                trim(
                    self,
                    car + Vec3::Y * 0.48,
                    Vec3::new(1.84, 0.41, 3.58),
                    FIXTURE,
                );
                trim(
                    self,
                    car + Vec3::Y * 1.04,
                    Vec3::new(1.71, 0.8, 3.05),
                    if j == 0 { [0.88, 0.42, 0.04, 0.] } else { zinc },
                );
                if j == 0 {
                    trim(
                        self,
                        car + Vec3::new(0., 1.74, -0.73),
                        Vec3::new(1.62, 0.74, 1.46),
                        [0.03, 0.082, 0.112, 32.],
                    );
                    trim(
                        self,
                        car + Vec3::new(0., 2.15, -0.73),
                        Vec3::new(1.76, 0.13, 1.60),
                        apron,
                    );
                }
                for k in [-1., 1.] {
                    trim(
                        self,
                        car + Vec3::new(0., 0.24, k * 1.1),
                        Vec3::new(1.96, 0.48, 0.52),
                        FIXTURE,
                    );
                }
            }
        }
        // Bulk storage, ring stiffeners, roof, vents and manifold.
        for row in 0..2 {
            for j in 0..3 {
                let start = self.indices.len();
                let p = Vec3::new(892. + row as f32 * 24., 24., 5360. + j as f32 * 25.);
                let at = |i: i32, r: f32, h: f32| {
                    let (s, c) = (i as f32 * std::f32::consts::TAU / 24.).sin_cos();
                    p + Vec3::new(r * c, h, r * s)
                };
                let chalk = [0.74, 0.72, 0.66, 0.];
                for i in 0..24 {
                    for (r, y, top, c) in [
                        (8., 0., 10., chalk),
                        (8.12, 0.15, 0.5, zinc),
                        (8.08, 7., 7.6, [0.46, 0.084, 0.035, 0.]),
                        (8.18, 9.7, 10., zinc),
                    ] {
                        self.face(
                            [
                                at(i, r, y),
                                at(i, r, top),
                                at(i + 1, r, top),
                                at(i + 1, r, y),
                            ],
                            c,
                            3.,
                        );
                    }
                    self.face(
                        [
                            at(i, 8.18, 10.),
                            at(i, 0.49, 10.8),
                            at(i + 1, 0.49, 10.8),
                            at(i + 1, 8.18, 10.),
                        ],
                        chalk,
                        3.,
                    );
                }
                self.block(p + Vec3::Y * 10., Vec3::new(1.2, 1.4, 1.2), zinc, 3.);
                trim(
                    self,
                    p + Vec3::new(10., 1.1, 0.),
                    Vec3::new(5., 0.41, 0.41),
                    zinc,
                );
                self.day_site(
                    start,
                    "airport-storage",
                    p - Vec3::X * sky_world::PARALLEL[0],
                    0,
                );
            }
            trim(
                self,
                Vec3::new(904. + row as f32 * 24., 25.1, 5385.),
                Vec3::new(0.56, 0.56, 51.),
                FIXTURE,
            );
        }
        for v in &mut self.vertices[west..] {
            v.p[0] -= sky_world::PARALLEL[0];
        }
    }

    fn maintenance_apron(&mut self) {
        let first = self.vertices.len();
        use super::expansion::trim;
        let metal = [0.41, 0.49, 0.56, 0.];
        let wall = [0.665, 0.69, 0.68, 0.];
        let blue = [0.031, 0.124, 0.213, 0.];
        let glass = [0.048, 0.088, 0.112, 0.];
        // Clear-span sheds, clerestory glazing, independently tracked doors,
        // attached plant rooms and marked aprons. Doors face the taxiway.
        for (i, [x, z]) in sky_world::MAINTENANCE_HANGARS.into_iter().enumerate() {
            let start = self.indices.len();
            let p = Vec3::new(x, 24.07, z);
            let tint = if i % 3 == 1 {
                [0.48, 0.136, 0.045, 0.]
            } else {
                blue
            };
            self.block(p, Vec3::new(86., 24., 124.), wall, 3.);
            self.block(
                p + Vec3::new(-13., 0., 66.),
                Vec3::new(52., 10., 11.),
                metal,
                3.,
            );
            let mut piece =
                |x, y, z, a, b, d, c| trim(self, p + Vec3::new(x, y, z), Vec3::new(a, b, d), c);
            piece(0., 24., 0., 91., 1.6, 128., tint);
            piece(43.35, 11., 0., 1., 22., 113., glass);
            piece(44., 22., 0., 2., 2.5, 122., tint);
            for k in 0..12 {
                let u = k as f32 * 9.28 - 51.;
                piece(44., 10., u, 1.1, 19.94, 8.96, metal);
                piece(44.7, 14., u, 0.4, 3.5, 8.85, glass);
                piece(44.7, 4., u, 0.4, 0.72, 9.15, tint);
                piece(44.8, 10., u - 4.48, 0.45, 20., 0.38, wall);
            }
            for sign in [-1., 1.] {
                for k in 0..6 {
                    let x = sign * (3.8 + k as f32 * 7.5);
                    let y = 25. + (45. - x.abs()) * 0.123;
                    piece(x, y, 0., 7.55, 1.35, 127., metal);
                    piece(
                        x,
                        y + 0.8,
                        0.,
                        2.2,
                        0.3,
                        102.,
                        if k % 2 == 0 { glass } else { wall },
                    );
                }
                piece(1., 16., sign * 62.2, 79., 3., 0.8, glass);
                piece(94., 0.08, sign * 58., 98., 0.065, 0.57, WHITE);
                piece(42., 25.6, sign * 60., 0.96, 1.37, 0.96, [1., 0.09, 0., 1.]);
            }
            piece(95., 0.08, 0., 99., 0.056, 0.53, AMBER);
            piece(70., 0.08, 0., 0.48, 0.06, 13., AMBER);
            self.day_site(start, "airport-hangar", p, i as u32);
        }
        // Bunded fuel court on the west apron.
        for z in [7292., 7356., 7420.] {
            for x in [574., 637.] {
                let start = self.indices.len();
                let center = Vec3::new(x, 24.07, z);
                let pt = |i: i32, r: f32, h: f32| {
                    let (sn, cs) = (i as f32 * std::f32::consts::TAU / 32.).sin_cos();
                    center + Vec3::new(r * cs, h, r * sn)
                };
                for i in 0..32 {
                    for (r, a, b, h, c) in [
                        (24., 0., 24., 19., wall),
                        (24.18, 14., 24.18, 15.3, [0.62, 0.13, 0.046, 0.]),
                        (24.45, 18.55, 24.45, 19.3, metal),
                        (24.45, 19.3, 1.4, 21.3, wall),
                    ] {
                        self.face(
                            [pt(i, r, a), pt(i, b, h), pt(i + 1, b, h), pt(i + 1, r, a)],
                            c,
                            3.,
                        );
                    }
                }
                self.block(center + Vec3::Y * 20., Vec3::new(3., 2.4, 3.), metal, 3.);
                trim(
                    self,
                    center + Vec3::new(27., 1.2, 0.),
                    Vec3::new(7., 1., 1.),
                    metal,
                );
                self.day_site(start, "airport-tank", center, 0);
            }
        }
        for x in [542., 605., 668.] {
            trim(
                self,
                Vec3::new(x, 25.25, 7356.),
                Vec3::new(1.25, 2.5, 216.),
                metal,
            );
        }
        for z in [7248., 7464.] {
            trim(
                self,
                Vec3::new(605., 25.25, z),
                Vec3::new(132., 2.5, 1.25),
                metal,
            );
        }
        for v in &mut self.vertices[first..] {
            if v.part == 3.51 {
                v.part = 3.53;
            }
        }
    }

    // Five-lamp bars, a transverse station and outward sequenced flashers.
    // Keep the light plane level while the embankment drops into the bay.
    fn approaches(&mut self) {
        let [cx, cz, _, extent] = FIELD[0];
        let orange = [0.72, 0.164, 0.038, 0.];
        let steel = [0.32, 0.34, 0.32, 0.];
        for x in [cx, cx - sky_world::PARALLEL[0]] {
            for side in [-1., 1.] {
                for i in 1..=12 {
                    let z = cz + side * (extent + i as f32 * 61.);
                    let bed = super::bed(x, z);
                    let deck = 24.32;
                    let p = Vec3::new(x, deck, z);
                    if bed < 22. {
                        // The first span overlaps the sea wall, the following
                        // spans share their supports. Extend feet below the tide.
                        for dx in [-1.05, 1.05] {
                            let bottom = bed.max(-4.) - 1.;
                            self.block(
                                Vec3::new(x + dx, bottom, z),
                                Vec3::new(0.64, deck - bottom, 0.64),
                                FIXTURE,
                                3.,
                            );
                            self.block(
                                p + Vec3::new(dx, -2., 0.),
                                Vec3::new(0.76, 1.65, 0.76),
                                orange,
                                3.,
                            );
                            self.block(
                                p + Vec3::new(dx, -0.8, -side * 30.5),
                                Vec3::new(0.34, 0.55, 61.),
                                FIXTURE,
                                3.,
                            );
                            self.block(
                                p + Vec3::new(dx, 0.33, -side * 30.5),
                                Vec3::new(0.09, 0.1, 61.),
                                steel,
                                3.,
                            );
                        }
                        self.block(
                            p - Vec3::new(0., 0.31, side * 30.5),
                            Vec3::new(2.45, 0.31, 61.),
                            steel,
                            3.,
                        );
                        self.block(p - Vec3::Y * 0.9, Vec3::new(5., 0.6, 1.45), orange, 3.);
                    }
                    let span = if i == 5 {
                        10
                    } else if i <= 7 {
                        2
                    } else {
                        0
                    };
                    self.block(p, Vec3::new(0.52, 0.87, 0.54), orange, 3.);
                    self.block(
                        p + Vec3::Y * 0.73,
                        Vec3::new(2. * span as f32 + 0.97, 0.23, 0.65),
                        steel,
                        3.,
                    );
                    for offset in -span..=span {
                        let socket = p + Vec3::new(offset as f32, 0.96, 0.);
                        self.block(socket, Vec3::new(0.59, 0.45, 0.54), FIXTURE, 3.);
                        let lamp = socket + Vec3::new(0., 0.04, side * 0.19);
                        self.block(lamp, Vec3::new(0.49, 0.43, 0.31), [1., 0.922, 0.76, 2.], 4.);
                    }
                }
            }
        }
    }

    pub(super) fn airfield(&mut self, _rand: &mut Dice) {
        self.approaches();
        self.terminal();
        self.apron_services();
        concourse::build(self);
        self.maintenance_apron();
        let [cx, cz, half, extent] = FIELD[0];
        let [taxi, radius, ..] = FIELD[1];
        for center in [cx, cx - sky_world::PARALLEL[0]] {
            for side in [-1., 1.] {
                for i in -53..=53 {
                    let t = i as f32 * 30.;
                    if sky_world::pavement(center + side * (taxi - radius - 1.), cz + t)
                        != sky_world::Pavement::Outside
                    {
                        continue;
                    }
                    for (dx, tint) in [
                        (
                            half - 2.,
                            if extent - t.abs() < 600. {
                                AMBER
                            } else {
                                WHITE
                            },
                        ),
                        (taxi - radius - 0.5, BLUE),
                    ] {
                        if dx > half && t.abs() > sky_world::PARALLEL[1] {
                            continue;
                        }
                        let p = Vec3::new(center + side * dx, 24.02, cz + t);
                        self.block(p, Vec3::new(0.58, 0.105, 0.58), FIXTURE, 3.);
                        self.block(p + Vec3::Y * 0.105, Vec3::new(0.4, 0.145, 0.4), tint, 4.);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_world::{pavement, Pavement};

    #[test]
    fn each_runway_end_has_a_continuous_light_axis_over_water() {
        let mut mesh = Mesh::default();
        mesh.approaches();
        let [cx, cz, _, extent] = FIELD[0];
        for x in [cx, cx - sky_world::PARALLEL[0]] {
            for side in [-1., 1.] {
                for i in 1..=12 {
                    let z = cz + side * (extent + 61. * i as f32);
                    assert!(mesh.vertices.iter().any(|v| v.part == 4.
                        && (v.p[0] - x).abs() < 0.5
                        && (v.p[2] - z).abs() < 0.5
                        && v.p[1] > 25.));
                    if i == 12 {
                        assert!(super::super::bed(x, z) < 0.);
                    }
                }
            }
        }
    }

    #[test]
    fn maintenance_stands_on_reclaimed_ground() {
        let mut mesh = Mesh::default();
        mesh.maintenance_apron();
        for v in &mesh.vertices {
            let [x, _, z] = v.p;
            let h = sky_world::relief::surface(x as f64, z as f64);
            assert!((h - 24.07).abs() < 0.15, "{x} {z} {h}");
        }
    }

    #[test]
    fn aprons_keep_the_surveyed_taxiways_and_exhibition_stands_clear() {
        let mut mesh = Mesh::default();
        mesh.airfield(&mut Dice(7));
        mesh.fleet();
        for z in super::super::fleet::GATES {
            for x in [1314., 1348., 1376., 1410.] {
                assert!(
                    (sky_world::relief::surface(x, z.into()) - 24.07).abs() < 0.15,
                    "stand {x} {z} has height {}",
                    sky_world::relief::surface(x, z.into())
                );
            }
        }
        let tris = mesh.indices.len() / 3;
        assert!((335_000..392_000).contains(&tris), "{tris}");
        assert!(mesh
            .indices
            .iter()
            .all(|&i| (i as usize) < mesh.vertices.len()));
        for v in &mesh.vertices {
            assert!(Vec3::from_array(v.n).is_normalized());
            let [x, y, z] = v.p;
            if y < 24.4 || z > 16000. {
                continue;
            }
            assert_eq!(pavement(x, z), Pavement::Outside, "{:?}", v.p);
            if v.part == 90. {
                continue;
            }
            for (sx, sz, dx, dz, h) in [
                (660., 6070., 7., 9., 5.),
                (660., 6190., 18., 10., 6.),
                (1314.5, 6425., 19., 19., 11.),
            ] {
                assert!(
                    y > 24.1 + h || (x - sx).abs() > dx || (z - sz).abs() > dz,
                    "{:?}",
                    v.p
                );
            }
        }
        // The public shuttle and tug trains stay in their own two bays,
        // outside both static displays. Each must have tyres on the slab
        // and nonempty bodywork above the height of the guide markings.
        for (x, z, dx, dz, h) in [
            (664., 6159., 7., 3., 3.),
            (1311., 6397., 7., 2., 3.),
            (690., 6190., 2.3, 9., 1.5),
            (1316., 6452., 11., 2., 1.5),
        ] {
            let mut contacts = 0;
            let mut highest = 0.0_f32;
            for v in &mesh.vertices {
                let [a, b, c] = v.p;
                if (a - x).abs() <= dx && (c - z).abs() <= dz {
                    highest = highest.max(b - 24.1);
                    if (b - 24.1).abs() < 0.005 && v.paint[0] < 0.05 {
                        contacts += 1;
                    }
                }
            }
            assert!(highest >= h && contacts >= 8, "empty stand at {x}, {z}");
        }
        // Same west curb coordinates used by the city's Airport Parkway.
        for (x, y, z) in [
            (1415.638, 26.916, 6013.392),
            (1415.747, 26.810, 6027.417),
            (1415.886, 26.709, 6041.438),
            (1418.6, 25.622, 6335.12),
            (1418.6, 25.477, 6349.113),
            (1418.6, 25.384, 6363.106),
        ] {
            let curb = Vec3::new(x, y, z);
            assert!(mesh
                .vertices
                .iter()
                .any(|v| Vec3::from_array(v.p).distance(curb) < 0.01));
        }
    }
}
