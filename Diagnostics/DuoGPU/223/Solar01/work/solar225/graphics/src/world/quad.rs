// Arc Q4. Local -Z is the nose. Sections are beveled and taper independently
// so that the battery, arm pivots and gimbal read from the chase camera.
use super::{Mesh, Vec3};
use glam::vec3 as v;
type Paint = [f32; 4];
const SHELL: Paint = [0.64, 0.68, 0.72, 0.];
const GREY: Paint = [0.40, 0.44, 0.48, 0.];
const RIM: Paint = [0.26, 0.29, 0.32, 1.];
const CARBON: Paint = [0.12, 0.14, 0.16, 0.];
const RUBBER: Paint = [0.062, 0.075, 0.087, 0.];
const GLASS: Paint = [0.04, 0.14, 0.23, 2.];
const GREEN: Paint = [0.01, 1., 0.37, 3.];
const RED: Paint = [1., 0.044, 0.01, 3.];
const AMBER: Paint = [1., 0.48, 0.07, 0.];
const BODY: f32 = 20.;
fn loft<const N: usize>(m: &mut Mesh, a: [Vec3; N], b: [Vec3; N], c: Paint, tag: f32) {
    for i in 0..N {
        let j = (i + 1) % N;
        m.face([a[i], a[j], b[j], b[i]], c, tag);
    }
    for ring in [a, b] {
        for i in (1..N - 1).step_by(2) {
            m.face([ring[0], ring[i], ring[i + 1], ring[i + 2]], c, tag);
        }
    }
}
fn strut(m: &mut Mesh, a: Vec3, b: Vec3, wa: f32, wb: f32, h: f32, c: Paint) {
    let d = (b - a).normalize();
    let x = if d.y.abs() > 0.9 {
        Vec3::X
    } else {
        d.cross(Vec3::Y).normalize()
    };
    let y = x.cross(d).normalize();
    let ring = |p, w: f32| {
        [
            (-0.7, 1.),
            (0.7, 1.),
            (1., 0.5),
            (1., -0.55),
            (0.7, -1.),
            (-0.7, -1.),
            (-1., -0.55),
            (-1., 0.5),
        ]
        .map(|(u, t)| p + x * (w * u) + y * (h * t))
    };
    loft(m, ring(a, wa), ring(b, wb), c, BODY);
}
fn drum(m: &mut Mesh, p: Vec3, axis: Vec3, r: f32, h: f32, c: Paint) {
    let u = Vec3::X * r;
    let w = axis.cross(u);
    let ring = |p| {
        std::array::from_fn::<_, 20, _>(|i| {
            let (s, t) = (i as f32 * std::f32::consts::TAU / 20.).sin_cos();
            p + u * s + w * t
        })
    };
    loft(m, ring(p), ring(p + axis * h), c, BODY);
}
pub(crate) fn model() -> Mesh {
    let mut mesh = Mesh::default();
    let m = &mut mesh;
    // Main two-piece magnesium hull and raised removable battery.
    strut(
        m,
        v(0., -0.045, -1.19),
        v(0., -0.05, 1.31),
        0.61,
        0.42,
        0.31,
        RIM,
    );
    strut(
        m,
        v(0., 0.16, -1.31),
        v(0., 0.19, -0.86),
        0.52,
        0.67,
        0.19,
        SHELL,
    );
    strut(
        m,
        v(0., 0.19, -0.86),
        v(0., 0.135, 1.34),
        0.67,
        0.43,
        0.19,
        SHELL,
    );
    strut(
        m,
        v(0., 0.325, -0.59),
        v(0., 0.288, 1.12),
        0.49,
        0.39,
        0.075,
        CARBON,
    );
    strut(
        m,
        v(0., 0.38, -0.56),
        v(0., 0.332, 1.09),
        0.47,
        0.37,
        0.119,
        GREY,
    );
    drum(m, v(0., 0.47, 0.38), Vec3::Y, 0.13, 0.022, CARBON);
    drum(m, v(0., 0.492, 0.38), Vec3::Y, 0.10, 0.012, GREY);
    for i in 0..4 {
        m.block(
            v((i as f32 - 1.5) * 0.092, 0.462, 0.68),
            v(0.064, 0.009, 0.042),
            GREEN,
            BODY,
        );
    }
    for i in -5..=5 {
        m.block(
            v(i as f32 * 0.042, -0.17, 1.317),
            v(0.024, 0.20, 0.026),
            RUBBER,
            BODY,
        );
    }
    m.block(v(0., 0.122, 1.35), v(0.32, 0.053, 0.022), GREEN, BODY);
    // Suspended camera, annular lens barrel and paired optical sensors.
    strut(
        m,
        v(0., -0.38, -1.35),
        v(0., -0.38, -0.79),
        0.303,
        0.26,
        0.255,
        CARBON,
    );
    for (z, r, c) in [
        (-1.35, 0.224, RIM),
        (-1.40, 0.19, RUBBER),
        (-1.45, 0.159, GLASS),
        (-1.5, 0.096, RUBBER),
        (-1.55, 0.073, GLASS),
    ] {
        drum(m, v(0., -0.38, z), Vec3::NEG_Z, r, 0.05, c);
    }
    for x in [-1., 1.] {
        strut(
            m,
            v(x * 0.37, -0.4, -1.02),
            v(x * 0.37, 0., -0.99),
            0.088,
            0.11,
            0.15,
            GREY,
        );
        for z in [-1., 1.] {
            let eye = v(x * 0.316, 0.105, z * 1.331);
            drum(m, eye, Vec3::Z * z, 0.104, 0.041, RUBBER);
            drum(
                m,
                eye + Vec3::Z * z * 0.041,
                Vec3::Z * z,
                0.065,
                0.013,
                GLASS,
            );
            let front = z < 0.;
            let root = v(
                0.49 * x,
                if front { 0.14 } else { -0.135 },
                if front { -0.87 } else { 0.62 },
            );
            let hub = v(x * 1.88, if front { 0.11 } else { 0.005 }, z * 1.52);
            let arm = |t| root.lerp(hub, t);
            drum(m, root - Vec3::Y * 0.146, Vec3::Y, 0.222, 0.292, RIM);
            drum(m, root + Vec3::Y * 0.146, Vec3::Y, 0.17, 0.044, GREY);
            strut(m, arm(0.06), arm(0.98), 0.172, 0.115, 0.106, SHELL);
            strut(m, arm(0.58), arm(0.64), 0.147, 0.144, 0.11, RIM);
            strut(m, arm(0.65), arm(0.69), 0.144, 0.141, 0.11, AMBER);
            let nav = if front { RED } else { GREEN };
            for (h, r, t, c) in [
                (-0.17, 0.185, 0.055, RIM),
                (-0.115, 0.201, 0.047, nav),
                (-0.068, 0.209, 0.182, GREY),
                (0.114, 0.192, 0.044, RUBBER),
                (0.158, 0.18, 0.11, RIM),
                (0.268, 0.145, 0.026, CARBON),
                (0.294, 0.083, 0.088, GREY),
            ] {
                drum(m, hub + Vec3::Y * h, Vec3::Y, r, t, c);
            }
            let leg = if front { hub } else { arm(0.16) };
            let foot = v(leg.x + x * 0.08, -0.80, leg.z + 0.092);
            strut(m, leg, foot, 0.084, 0.056, 0.08, GREY);
            strut(
                m,
                foot - Vec3::Z * 0.124,
                foot + Vec3::Z * 0.124,
                0.065,
                0.065,
                0.07,
                RUBBER,
            );
        }
    }
    // Keep spinning discs after the solid body. They have a separate
    // translucent pass and are excluded from the static reflection tree.
    m.cut = m.indices.len() as u32;
    for x in [-1., 1.] {
        for z in [-1., 1.] {
            let hub = v(x * 1.88, if z < 0. { 0.44 } else { 0.335 }, z * 1.52);
            let u = Vec3::X * 1.23;
            let w = Vec3::Z * 1.23;
            m.face(
                [hub - u - w, hub - u + w, hub + u + w, hub + u - w],
                CARBON,
                21.,
            );
        }
    }
    mesh
}
