//! Road-facing entrances. The local X axis follows the street and +Z
//! points towards the house. All props fit inside the existing 6.6 x 4.1 m pad.
use super::{box_at, profile, Mesh, Vec3, AMBER, DARK, IVORY, LAMP, RED, TIMBER, WOOD};

pub(super) struct Porch {
    origin: Vec3,
    tangent: Vec3,
    style: usize,
    scale: f32,
    walk: f32,
}

impl Porch {
    pub(super) fn new(origin: Vec3, tangent: Vec3, style: usize, scale: f32, walk: f32) -> Self {
        Self {
            origin,
            tangent,
            style,
            scale,
            walk,
        }
    }

    fn approach(&self, m: &mut Mesh) {
        let half = if self.scale < 0.53 { 0.86 } else { 1.29 };
        let road = self.tangent.cross(Vec3::Y);
        let path = |t: f32| {
            [-half, half].map(|x| {
                let mut p = self.origin + self.tangent * x + road * t;
                p.y = super::bed(p.x, p.z) + 0.092;
                p
            })
        };
        let stone = if self.style % 3 == 0 {
            [0.318, 0.221, 0.143, 0.]
        } else {
            super::STONE
        };
        let end = if self.scale > 0.53 { -2.04 } else { 2.08 };
        for j in 0..3 {
            let [a, b] = path(-self.walk + (self.walk + end) * j as f32 / 3.);
            let [c, d] = path(-self.walk + (self.walk + end) * (j + 1) as f32 / 3.);
            m.face([a, c, d, b], stone, 3.);
        }
    }
    fn dress(&self, m: &mut Mesh) {
        let x = self.tangent;
        let z = x.cross(Vec3::Y);
        let p = self.origin;
        let at = |u: f32, h: f32, v: f32| p + x * u + Vec3::Y * h + z * v;
        let color = [
            RED,
            [0.027, 0.148, 0.138, 0.],
            AMBER,
            [0.075, 0.16, 0.28, 0.],
        ][self.style % 4];

        // Separate the entrance from the facade texture. Open front to road.
        let panel = |m: &mut Mesh, w: f32, low: f32, h: f32, v: f32, paint, material| {
            m.face(
                [at(w, low, v), at(-w, low, v), at(-w, h, v), at(w, h, v)],
                paint,
                material,
            );
        };
        panel(m, 0.93, -0.19, 2.86, 2.12, IVORY, 3.);
        panel(m, 0.74, -0.18, 2.58, 2.084, color, WOOD);
        panel(m, 0.52, 1.56, 2.29, 2.046, DARK, 3.);
        if self.scale > 0.81 {
            box_at(m, at(0., 2.85, 1.34), x * 3., z * 1.69, 0.21, TIMBER, WOOD);
            panel(m, 0.24, 2.62, 2.78, 2.035, LAMP, 4.);
        }

        if self.scale <= 0.53 {
            // A break in the rails gives access to the front path.
            if self.scale > 0.32 {
                return;
            }
            for side in [-1., 1.] {
                let rail = |u: f32, h| at(u * side, h, -1.66);
                for u in [1.27, 3.09] {
                    let foot = rail(u, -0.31);
                    m.face(
                        [
                            foot + x * 0.11,
                            foot - x * 0.11,
                            foot - x * 0.11 + Vec3::Y * 1.54,
                            foot + x * 0.11 + Vec3::Y * 1.54,
                        ],
                        IVORY,
                        3.,
                    );
                }
                for height in [0.49, 0.96] {
                    let a = rail(2.18, height) - z * 0.057;
                    m.face(
                        [
                            a + x * 1.02,
                            a - x * 1.02,
                            a - x * 1.02 + Vec3::Y * 0.16,
                            a + x * 1.02 + Vec3::Y * 0.16,
                        ],
                        TIMBER,
                        WOOD,
                    );
                }
            }
            return;
        }
        // Keep the 2.25 m door access clear. Patio plantings alternate
        // between low timber raised beds and round sheltered picnic tables.
        let side = if self.style & 1 == 0 { 1. } else { -1. };
        let q = at(2.18 * side, 0.25, -0.12);
        if matches!(self.style % 3, 0) {
            box_at(m, q, x * 0.22, z * 0.22, 0.79, DARK, 3.);
            profile(
                m,
                q,
                &[
                    (0.78, 0.83, TIMBER, WOOD),
                    (0.91, 0.83, TIMBER, WOOD),
                    (0.91, 0., IVORY, 3.),
                ],
                6,
            );
            if self.scale > 0.7 {
                box_at(m, q + Vec3::Y * 0.9, x * 0.11, z * 0.11, 1.19, TIMBER, WOOD);
                profile(m, q, &[(2.07, 1.02, color, 3.), (2.67, 0., color, 3.)], 8);
            }
        } else {
            box_at(m, q, x * 1.41, z * 3.38, 0.51, TIMBER, WOOD);
            let leaf = [[0.062, 0.21, 0.065, 0.], [0.181, 0.292, 0.061, 0.]][self.style % 2];
            box_at(
                m,
                q + Vec3::Y * 0.5,
                x * 1.27,
                z * 3.26,
                0.33 + self.scale * 0.45,
                leaf,
                3.,
            );
        }
    }
}

pub(super) fn furnish(m: &mut Mesh, porches: &[Porch]) {
    for porch in porches {
        porch.approach(m);
        porch.dress(m);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn yard_furnishings_remain_in_the_reserved_lot() {
        let (_, porches) = super::super::village(&mut Mesh::default(), |_, _, _| {});
        let mut m = Mesh::default();
        for porch in porches {
            assert!(porch.walk > 2.1);
            let offset = m.vertices.len();
            porch.approach(&mut m);
            for v in &m.vertices[offset..] {
                let p = Vec3::from(v.p);
                assert!(v.n[1] > 0.75 && p.y > super::super::bed(p.x, p.z));
            }
            let first = m.vertices.len();
            porch.dress(&mut m);
            for v in &m.vertices[first..] {
                let d = Vec3::from(v.p) - porch.origin;
                let u = d.dot(porch.tangent).abs();
                let w = d.dot(porch.tangent.cross(Vec3::Y));
                assert!(u <= 3.31 && (-2.06..2.19).contains(&w), "{u} {w}");
                if w < 1.94 && d.y < 2.2 {
                    assert!(u > 1.1, "entrance at {:?} is blocked", porch.origin);
                }
            }
        }
    }
}
