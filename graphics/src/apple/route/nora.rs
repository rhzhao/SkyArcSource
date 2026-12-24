//! West sea → railway → old town → Nora → eastern high-rises.
//! A single opt-in benchmark. Markers never change the flight clock or the
//! 14-leg survey. All exports share the same 120 Hz timeline.
use super::{Pose, Quat, Vec3};
use crate::session::Session;
use glam::Mat4;

pub const LEAD: f32 = 2.;
pub const DURATION: f32 = 21.;
pub const PHOTOS: [usize; 4] = [150, 264, 429, 504]; // 30 Hz, excluding lead
pub const LABELS: [&str; 4] = [
    "Nora-01 港铁",
    "Nora-02 绿穹顶",
    "Nora-03 湖心",
    "Nora-04 东岸越顶",
];
pub fn frame_time(index: usize) -> f32 {
    (index as f32 - LEAD * 30.) / 30.
}

#[test]
fn fixed_marker_boundaries() {
    for index in 0..690 {
        let id = 1 + PHOTOS.windows(2)
            .filter(|pair| index * 2 >= 120 + pair[0] + pair[1])
            .count();
        assert_eq!(marker(frame_time(index)), id);
    }
    assert_eq!(frame_time(690), DURATION);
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
    if super::stress240::active().is_some() {
        return super::stress240::camera(p, aspect);
    }
    let rot =
        Quat::from_rotation_y(-p.yaw.to_radians()) * Quat::from_rotation_x(-p.pitch.to_radians());
    let eye = rot * Vec3::Z * 30.5;
    let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55);
    (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
}
pub fn fly(s: &mut Session, t: f32) -> Pose {
    if let Some(route) = super::stress240::active() {
        return super::stress240::fly(route, s, t);
    }
    let ticks = ((t + LEAD) * 120.).round() as u32;
    s.throttle_target = Some(0.57);
    s.scripted(2 + ticks, |f| {
        let p = at((f.tick - 2) as f32 / 120. - LEAD);
        f.state[..3].copy_from_slice(&p.p.to_array());
        f.state[3..6].copy_from_slice(&p.v.to_array());
        f.state[9..13].copy_from_slice(&p.q.to_array());
        f.state[16] = p.mach();
        f.extra[6] = p.v.length() as f64;
        f.extra[7] = p.agl() as f64;
    });
    at(ticks as f32 / 120. - LEAD)
}
#[test]
fn continuous_nora() {
    use std::io::Write;
    let mut file = std::env::var_os("SKYARC_NORA_TRACK")
        .filter(|_| module_path!().contains("::apple::route::"))
        .map(|path| std::fs::File::create_new(path).unwrap());
    if let Some(w) = &mut file {
        writeln!(
            w,
            "t,x,y,z,cx,cy,cz,agl,speed,bank,yaw,pitch,number,gear,throttle"
        )
        .unwrap();
    }
    let mut s = Session::new(10, true);
    let mut last = at(-LEAD);
    let mut lo = f32::MAX;
    let mut high = 0f32;
    for n in -240..=2520 {
        let t = n as f32 / 120.;
        let p = fly(&mut s, t);
        let f = s.sample();
        let eye = p.p + camera(p, 2853. / 2007.).0;
        let camera_agl = eye.y - sky_world::relief::floor(eye.x as f64, eye.z as f64) as f32;
        let a = p.agl();
        lo = lo.min(a).min(camera_agl);
        high = high.max((p.v - last.v).length() * 120.);
        let throttle = s.cur().extra[0];
        if let Some(w) = &mut file {
            writeln!(
                w,
                "{t},{},{},{},{},{},{},{a},{},{},{},{},{},{},{throttle}",
                p.p.x,
                p.p.y,
                p.p.z,
                eye.x,
                eye.y,
                eye.z,
                p.v.length(),
                p.bank,
                p.yaw,
                p.pitch,
                marker(t),
                f.act[3]
            )
            .unwrap();
        }
        if n >= 0 && PHOTOS.contains(&(n as usize / 4)) && n % 4 == 0 {
            eprintln!(
                "Nora {t}s {:?} AGL {a} v={} gear={} throttle={throttle}",
                p.p,
                p.v.length(),
                f.act[3]
            );
        }
        assert!(
            !s.is_arc49() && !s.is_quad() && !s.finished() && f.p.distance(p.p) < 0.001 && p.q.is_normalized(),
            "{t}"
        );
        assert!(f.act[3] < 0.001 && p.v.x > 140. && p.q.dot(last.q) > 0.9999);
        if n >= 0 {
            assert!((throttle - 0.57).abs() < 0.005, "{throttle}");
        }
        if n > -240 {
            assert!((p.p - last.p - (p.v + last.v) / 240.).length() < 0.001);
        }
        last = p;
    }
    eprintln!("Nora terrain min {lo}, max acceleration {high}");
    assert!(lo > 105. && high < 42.);
}
