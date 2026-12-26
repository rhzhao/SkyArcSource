//! Lake rentals tethered to the north face of the west lake jetty.
use super::{Mesh, Vec3};
const WATER: f32 = 738.;
const COLORS: [[f32; 3]; 6] = [
    [0.82, 0.172, 0.028],
    [0.037, 0.315, 0.37],
    [0.801, 0.46, 0.062],
    [0.44, 0.033, 0.045],
    [0.069, 0.213, 0.434],
    [0.68, 0.754, 0.763],
];
impl Mesh {
    pub(super) fn canoes(&mut self) {
        for (id, rgb) in COLORS.into_iter().enumerate() {
            let first = self.indices.len();
            let mark = |c: [f32; 3]| [c[0], c[1], c[2], id as f32];
            let shade = mark([0.035, 0.048, 0.059]);
            let rim = mark([0.722, 0.626, 0.427]);
            let x = -7936. + (id as f32 - 2.5) * 4.8;
            let z = 4905.2;
            let angle = (id as f32 * 1.762).sin() * 0.195;
            let (s, c) = angle.sin_cos();
            let loc =
                |w: f32, h: f32, t: f32| Vec3::new(x + w * c + s * t, WATER + h, z + c * t - s * w);
            let radius = |t: f32| (0.72 - 0.59 * (t * 0.5).powi(2)).max(0.06);
            let ring = |t: f32, k: f32| {
                let w = k * radius(t);
                let rise = 0.024 * t * t;
                [
                    loc(0., -0.18 + rise, t),
                    loc(w * 0.82, -0.042 + rise, t),
                    loc(w, 0.36 + rise, t),
                    loc(w * 0.84, 0.42 + rise, t),
                    loc(w * 0.8, 0.116 + rise, t),
                    loc(0., 0.115 + rise, t),
                ]
            };
            for k in [-1., 1.] {
                for i in -5..5 {
                    let a = ring(i as f32 * 0.42, k);
                    let b = ring((i + 1) as f32 * 0.42, k);
                    for j in 0..5 {
                        let mut panel = [a[j], a[j + 1], b[j + 1], b[j]];
                        if k < 0. {
                            panel.reverse();
                        }
                        self.face(
                            panel,
                            match j {
                                2 => rim,
                                3 | 4 => shade,
                                _ => mark(rgb),
                            },
                            87.,
                        );
                    }
                }
                let a = ring(2.1 * k, -1.);
                let b = ring(2.1 * k, 1.);
                let mut cap = [a[1], b[1], b[3], a[3]];
                if k < 0. {
                    cap.reverse();
                }
                self.face(cap, mark(rgb), 87.);
            }
            // A paddle resting on its two thwarts. Its blade is flattened
            // into six chamfered panels and follows the boat's bob and roll.
            for (a, b, wa, wb) in [
                (-1.49, -1.34, 0.023, 0.107),
                (-1.34, -0.98, 0.107, 0.114),
                (-0.98, -0.78, 0.114, 0.019),
                (-0.78, 1.21, 0.019, 0.019),
                (1.21, 1.28, 0.019, 0.075),
                (1.28, 1.37, 0.075, 0.052),
            ] {
                let oar = |t: f32, w: f32, y: f32| loc(0.13 * t + w, 0.37 + y, t);
                let wood = if b < 0. {
                    rim
                } else {
                    mark([0.331, 0.119, 0.042])
                };
                self.face(
                    [
                        oar(a, -wa, 0.02),
                        oar(b, -wb, 0.02),
                        oar(b, wb, 0.02),
                        oar(a, wa, 0.02),
                    ],
                    wood,
                    87.,
                );
                for side in [-1., 1.] {
                    self.face(
                        [
                            oar(a, side * wa, 0.),
                            oar(b, side * wb, 0.),
                            oar(b, side * wb, 0.02),
                            oar(a, side * wa, 0.02),
                        ],
                        wood,
                        87.,
                    );
                }
            }
            for v in [-0.92, 0., 0.92] {
                let w = 0.85 * radius(v);
                self.face(
                    [
                        loc(-w, 0.32, v - 0.13),
                        loc(-w, 0.32, v + 0.13),
                        loc(w, 0.32, v + 0.13),
                        loc(w, 0.32, v - 0.13),
                    ],
                    rim,
                    87.,
                );
            }
            // Ivory rub rails with a dark contrasting waterline.
            for sign in [-1., 1.] {
                for i in -5..5 {
                    let rail = |n: i32, h: f32| {
                        let t = n as f32 * 0.42;
                        loc(sign * radius(t) * 1.005, h + 0.024 * t * t, t)
                    };
                    self.face(
                        [
                            rail(i, 0.32),
                            rail(i + 1, 0.32),
                            rail(i + 1, 0.361),
                            rail(i, 0.361),
                        ],
                        rim,
                        87.,
                    );
                }
            }
            super::vessels::register(self, first);
        }
    }
}
#[test]
fn rentals_fit_the_open_water() {
    let mut m = Mesh::default();
    m.canoes();
    assert_eq!(m.vessels.len(), COLORS.len());
    assert_eq!(m.vessels.first().unwrap().indices.start, 0);
    assert_eq!(
        m.vessels.last().unwrap().indices.end as usize,
        m.indices.len()
    );
    for pair in m.vessels.windows(2) {
        assert_eq!(pair[0].indices.end, pair[1].indices.start);
    }
    assert!(m.vertices.iter().all(|v| v.p[2] < 4907.7
        && super::bed(v.p[0], v.p[2]) < 737.7
        && Vec3::from(v.n).is_normalized()));
}
