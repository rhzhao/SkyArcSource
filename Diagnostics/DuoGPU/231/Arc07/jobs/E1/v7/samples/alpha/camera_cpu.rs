use glam::{Vec3,Quat,Mat4};
#[derive(Clone, Copy)]
pub struct Pose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}
pub const LEAD: f32 = 2.;
pub const DURATION: f32 = 21.;
pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549]; // 30 Hz, excluding lead
pub const LABELS: [&str; 5] = [
    "Nora-01 港铁",
    "Nora-02 绿穹顶",
    "Nora-03 湖心",
    "Nora-04 东岸越顶",
    "Nora-05 高楼越顶",
];
pub fn frame_time(index: usize) -> f32 {
    (index as f32 - LEAD * 30.) / 30.
}

pub fn marker(t: f32) -> usize {
    1 + PHOTOS
        .windows(2)
        .filter(|pair| t * 60. >= (pair[0] + pair[1]) as f32)
        .count()
}

// t, world position, velocity, acceleration, roll (right wing down positive),
// chase pitch. Derivatives are in SI units. The final turn targets E085,
// not the older business district on the north shore.
type Knot = (f64, [f64; 3], [f64; 3], [f64; 3], f64, f64);
const PATH: [Knot; 8] = [
    (
        -2.,
        [-825., 534., -2490.],
        [149., -18., -23.],
        [3., -1., 0.],
        0.,
        14.,
    ),
    (
        5.,
        [304., 371., -2703.],
        [175., -27., -38.],
        [6., -2., -4.3],
        -24.,
        15.8,
    ),
    (
        8.8,
        [1015., 263., -2867.],
        [199., -29., -45.],
        [6., 3., 4.5],
        31.,
        13.6,
    ),
    (
        11.1,
        [1484., 209., -2975.],
        [210., -17., -48.],
        [5., 2., 0.],
        10.,
        12.,
    ),
    (
        14.3,
        [2187., 167.6, -3122.],
        [227., -10., -47.],
        [5., 1., 0.],
        1.,
        10.65,
    ),
    (
        16.8,
        [2769., 152.6, -3238.],
        [241., 15., -44.],
        [2., 33., 1.],
        0.,
        7.8,
    ),
    (
        18.3,
        [3123., 207., -3300.],
        [231., 48., -40.],
        [-3., 0., 2.],
        0.,
        -1.,
    ),
    (
        21.,
        [3739., 321., -3398.],
        [226., 34., -33.],
        [-1., -4., 2.],
        6.,
        -1.,
    ),
];
pub fn at(t: f32) -> Pose {
    let t = (t as f64).clamp(PATH[0].0, DURATION as f64);
    let i = PATH[1..].partition_point(|k| k.0 < t);
    let (a, b) = (PATH[i], PATH[i + 1]);
    let h = b.0 - a.0;
    let u = (t - a.0) / h;
    let mut p = Vec3::ZERO;
    let mut v = Vec3::ZERO;
    for j in 0..3 {
        let (c0, c1, c2) = (a.1[j], h * a.2[j], 0.5 * h * h * a.3[j]);
        let (d, e, f) = (
            b.1[j] - c0 - c1 - c2,
            h * b.2[j] - c1 - 2. * c2,
            h * h * b.3[j] - 2. * c2,
        );
        let (c3, c4, c5) = (
            10. * d - 4. * e + 0.5 * f,
            -15. * d + 7. * e - f,
            6. * d - 3. * e + 0.5 * f,
        );
        p[j] = (c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))) as f32;
        v[j] = ((c1 + u * (2. * c2 + u * (3. * c3 + u * (4. * c4 + u * 5. * c5)))) / h) as f32;
    }
    let ease = u * u * u * (10. + u * (-15. + 6. * u));
    let bank = (a.4 + ease * (b.4 - a.4)) as f32;
    let pitch = (a.5 + ease * (b.5 - a.5)) as f32;
    // Smooth chase heading offset for the harbour and dome, independent
    // of the aircraft velocity vector. No camera cuts at the markers.
    let pan = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.];
    let offset = (pan[i] + ease * (pan[i + 1] - pan[i])) as f32;
    let heading = v.x.atan2(-v.z);
    let q = Quat::from_rotation_y(-heading)
        * Quat::from_rotation_x((v.y / v.length()).asin())
        * Quat::from_rotation_z(-bank.to_radians());
    Pose {
        p,
        v,
        q,
        bank,
        yaw: heading.to_degrees() + offset,
        pitch,
    }
}
pub fn camera(p: Pose, aspect: f32) -> (Vec3, Mat4) {
    let rot =
        Quat::from_rotation_y(-p.yaw.to_radians()) * Quat::from_rotation_x(-p.pitch.to_radians());
    let eye = rot * Vec3::Z * 30.5;
    let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55);
    (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
}

#[derive(Clone, Copy)]
struct Uniforms {
    vp:[f32;16], inv:[f32;16], eye:[f32;4], origin:[f32;4],
}
pub(crate) const DAY_SUN: [f32; 3] = [0.63, 0.92, 0.42];
pub(crate) const LOW_SUN: [f32; 3] = [-0.46, 0.162, -1.];
fn light(sun: Vec3) -> Mat4 {
    Mat4::orthographic_rh(-12., 12., -12., 12., 0.01, 2250.)
        * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y)
}

/// Dev district shadow matrix, quantised to the 192 m focus cell.
fn district(sun: Vec3, focus: Vec3, p: Vec3) -> Mat4 {
    let basis = Mat4::look_to_rh(Vec3::ZERO, -sun, Vec3::Y);
    let cell = ((focus.x / 192.).round(), (focus.z / 192.).round());
    let aim = basis.transform_vector3(Vec3::new(cell.0 * 192., 35., cell.1 * 192.));
    let shift = basis.transform_vector3(p) - (aim * 0.5).round() * 2. - Vec3::Z * 3000.;
    Mat4::orthographic_rh(-2048., 2048., -2048., 2048., 0.01, 6000.)
        * Mat4::from_translation(shift)
        * basis
}

fn leaf_center(sun: Vec3, eye: Vec3, step: f32) -> [f32; 4] {
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let snap = |a: Vec3| (a.dot(eye) / step).round_ties_even() * step;
    [snap(right), snap(up), snap(sun), 0.]
}

impl Uniforms {
    /// Planar sea reflection camera (Dev `rev`): reflect about the sea
    /// plane y = -origin.y in local space and flag `origin.w` = 1.
    pub fn mirror(&self) -> Self {
        let y = self.origin[1];
        let reflect =
            Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let vp = Mat4::from_cols_array(&self.vp) * reflect;
        let mut rev = *self;
        rev.vp = vp.to_cols_array();
        rev.inv = vp.inverse().to_cols_array();
        rev.eye[1] = -2. * y - self.eye[1];
        rev.origin[3] = 1.;
        rev
    }
}


fn main(){
    for j in 0..690 {
        let local=frame_time(j);
        let ticks=((local+LEAD)*120.).round() as u32;
        let p=at(ticks as f32 /120. - LEAD);
        let (eye,vp)=camera(p,2853./2007.);
        let u=Uniforms{
            vp:vp.to_cols_array(),inv:vp.inverse().to_cols_array(),
            eye:eye.extend((2+ticks) as f32/120.).to_array(),
            origin:p.p.extend(0.).to_array(),
        };
        let mut words=vec![local.to_bits(),marker(local) as u32];
        for x in [u,u.mirror()] {
            for a in [&x.vp[..],&x.inv[..],&x.eye[..],&x.origin[..]] {
                words.extend(a.iter().map(|x| x.to_bits()));
            }
        }
        words.extend(Mat4::from_quat(p.q).to_cols_array().map(f32::to_bits));
        words.extend(p.v.normalize_or_zero().extend(0.).to_array().map(f32::to_bits));
        for (axis,power,step) in [(DAY_SUN,1.,12.), (LOW_SUN,0.24,120.)] {
            let sun=Vec3::from_array(axis).normalize();
            words.extend(sun.extend(power).to_array().map(f32::to_bits));
            words.extend(light(sun).to_cols_array().map(f32::to_bits));
            words.extend(district(sun,p.p,p.p).to_cols_array().map(f32::to_bits));
            words.extend(leaf_center(sun,p.p+eye,step).map(f32::to_bits));
        }
        println!("{:?}",words);
    }
}
