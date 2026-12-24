//! Small cold-water colonies on shallow, rocky transects. A fan consists
//! of tapered forks in a current-aligned plane, anchored to the actual bed.
//! The water shader traces the submerged triangles through refraction.
use super::{bed, Dice, Mesh};
use glam::{Vec2, Vec3};
fn branch(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, color: [f32; 4]) {
    let v = (b - a).normalize();
    let x = v.cross(Vec3::Z).normalize_or_zero();
    let z = v.cross(x);
    let ring = |i: usize| {
        let (s, c) = (i as f32 * std::f32::consts::TAU / 5.).sin_cos();
        (x * c + z * s) * r
    };
    for i in 0..5 {
        let (p, q) = (ring(i), ring(i + 1));
        m.face([a + p, a + q, b + q * 0.54, b + p * 0.54], color, 89.);
    }
}
pub(super) fn shoal(m: &mut Mesh) {
    let mut rand = Dice(223415);
    for j in 0..36 {
        let z = 21536. + j as f32 * 2.7;
        let mut x = 3720.;
        while x > 3655. && bed(x, z) > -1.2 {
            x -= 0.5;
        }
        for _ in 0..3 {
            let u = x - 0.3 - rand.next() * 4.;
            let w = z + rand.next() * 2.;
            let h = bed(u, w);
            if !(-4.8..-1.1).contains(&h) {
                continue;
            }
            let origin = Vec3::new(u, h - 0.12, w);
            let height = (0.57 + 0.76 * rand.next()).min(-h - 0.12);
            let tint = [
                [0.68, 0.235, 0.115, 0.],
                [0.65, 0.441, 0.257, 0.],
                [0.36, 0.198, 0.182, 0.],
            ][j % 3];
            let axis = Vec2::from_angle(1.36 + 1.2 * rand.next());
            let side = Vec3::new(axis.x, 0., axis.y);
            let fork = origin + Vec3::Y * height * 0.34;
            branch(m, origin, fork, 0.115 * height, tint);
            for k in -2i32..=2 {
                let dir = side * (k as f32 * 0.22) + Vec3::Y * (0.52 - 0.046 * k.abs() as f32);
                let joint = fork + height * dir * 0.64;
                branch(m, fork, joint, 0.061 * height, tint);
                for s in [-1., 1.] {
                    branch(
                        m,
                        joint,
                        joint + height * (dir * 0.42 + side * s * 0.059),
                        0.032 * height,
                        tint,
                    );
                }
            }
        }
    }
}
#[test]
fn colonies_are_below_the_surface() {
    let mut m = Mesh::default();
    shoal(&mut m);
    assert!(m.vertices.len() > 1000);
    assert!(m
        .vertices
        .iter()
        .all(|v| v.part == 89. && v.p[1] < 0. && Vec3::from(v.n).is_finite()));
}
