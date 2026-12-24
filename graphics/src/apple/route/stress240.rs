//! Three opt-in stress flights for Realtime239. Measurement only: they are new
//! routes, not Nora, and must never be compared with Nora numbers as a pair.
//! They reuse Nora's clock (2 s lead + 21 s, 690 frames at 30 Hz, photos at
//! 5, 8.8, 14.3 and 16.8 s), the Arc07 session, the throttle and the lens.
//! Metres, +X east, -Z north. Knots come from jobs/device/tools/routes.py.
use super::{nora, Pose, Quat, Vec3};
use crate::session::Session;
use glam::Mat4;

// t, position, velocity, acceleration, chase yaw offset (right positive),
// chase pitch (down positive). SI units and degrees.
type Knot = (f64, [f64; 3], [f64; 3], [f64; 3], f64, f64);

// 1 old town between two spires, lake, glass towers, river.
const CITY: [Knot; 9] = [
    (
        -2.0,
        [-190.567, 160.018, -2555.465],
        [206.3693, -12.1892, -31.0548],
        [0.1455, 0.0277, -5.5119],
        0.0,
        10.0,
    ),
    (
        1.5,
        [532.082, 117.931, -2699.546],
        [206.0441, -11.5098, -50.6947],
        [-0.9082, 0.7083, -3.5879],
        8.0,
        9.0,
    ),
    (
        5.0,
        [1239.706, 87.008, -2865.177],
        [197.016, -5.1419, -37.0553],
        [-2.4163, 2.0968, 5.4023],
        -5.0,
        7.5,
    ),
    (
        6.2,
        [1475.154, 82.0, -2908.343],
        [196.0271, -3.5571, -37.272],
        [0.5484, 0.374, -6.0507],
        -4.0,
        7.0,
    ),
    (
        8.8,
        [1983.25, 69.959, -3038.156],
        [191.7481, -6.4564, -64.262],
        [-5.9322, -1.0008, -10.9574],
        4.0,
        5.5,
    ),
    (
        11.6,
        [2483.307, 60.082, -3261.994],
        [160.2174, 4.0871, -97.2147],
        [-17.4716, 8.1281, -14.5722],
        16.0,
        5.0,
    ),
    (
        14.3,
        [2833.178, 97.985, -3591.576],
        [93.5729, 21.2346, -150.9966],
        [-28.0434, 2.4748, -22.3903],
        34.0,
        5.0,
    ),
    (
        16.8,
        [2997.606, 149.929, -4023.404],
        [47.3865, 17.1843, -186.4197],
        [-6.9231, -4.8706, -4.3474],
        14.0,
        9.0,
    ),
    (
        21.0,
        [3186.746, 175.066, -4803.143],
        [47.8062, -4.3538, -181.0197],
        [1.9082, -4.3691, 2.5419],
        0.0,
        11.0,
    ),
];
// 2 forest slope, ridge crossing, strait, wooded shore.
const RIDGE: [Knot; 9] = [
    (
        -2.0,
        [-2431.333, 374.738, -7820.059],
        [20.487, 3.7245, 255.0354],
        [3.6643, 1.6332, -0.884],
        6.0,
        11.0,
    ),
    (
        1.2,
        [-2344.672, 395.317, -7009.347],
        [34.9134, 8.9677, 251.0606],
        [5.8625, 1.0794, -2.0533],
        16.0,
        15.0,
    ),
    (
        5.0,
        [-2160.512, 421.894, -6081.077],
        [64.5163, 0.6946, 234.0945],
        [9.8542, -5.1841, -7.3368],
        10.0,
        18.0,
    ),
    (
        6.6,
        [-2043.843, 416.106, -5717.146],
        [81.8126, -8.0778, 219.9193],
        [11.6656, -5.8787, -10.7964],
        2.0,
        17.0,
    ),
    (
        8.8,
        [-1834.487, 381.283, -5266.411],
        [109.0023, -24.9195, 186.3996],
        [13.1248, -9.1853, -19.911],
        -2.0,
        13.0,
    ),
    (
        11.6,
        [-1472.471, 279.605, -4833.234],
        [151.8632, -44.5895, 120.4499],
        [17.8914, -2.6483, -25.3338],
        10.0,
        10.0,
    ),
    (
        14.3,
        [-992.498, 165.416, -4595.437],
        [204.3447, -34.4621, 59.0864],
        [18.9719, 9.086, -17.7199],
        20.0,
        8.5,
    ),
    (
        16.8,
        [-433.153, 108.957, -4485.989],
        [238.0392, -11.3385, 35.4527],
        [7.3532, 7.9261, -1.5781],
        16.0,
        9.0,
    ),
    (
        21.0,
        [600.704, 114.925, -4322.684],
        [250.4457, 11.2074, 44.6208],
        [1.3355, 3.8391, 2.8083],
        4.0,
        11.0,
    ),
];
// 3 open water head turn, coastal re-entry, city.
const TURN: [Knot; 8] = [
    (
        -2.0,
        [-778.618, 84.987, -5021.782],
        [157.4984, -8.7512, -150.401],
        [8.2779, 1.3387, 14.7305],
        0.0,
        10.0,
    ),
    (
        2.0,
        [-73.853, 62.043, -5485.204],
        [197.0124, -2.4024, -73.4937],
        [10.3802, 1.6349, 25.4084],
        -48.0,
        8.0,
    ),
    (
        5.0,
        [549.548, 59.95, -5583.01],
        [212.4301, 0.2303, 10.0089],
        [-1.4536, 0.2435, 28.9096],
        -20.0,
        8.0,
    ),
    (
        8.8,
        [1309.332, 65.972, -5343.065],
        [178.7318, 4.4916, 113.281],
        [-15.2593, 2.5233, 24.2774],
        52.0,
        7.0,
    ),
    (
        11.6,
        [1740.111, 90.22, -4939.227],
        [125.3663, 12.6985, 171.7582],
        [-23.1653, 1.9623, 16.9328],
        30.0,
        9.0,
    ),
    (
        14.3,
        [1983.137, 121.701, -4425.355],
        [51.7787, 6.8472, 204.4449],
        [-28.7349, -5.7544, 7.1739],
        -42.0,
        12.0,
    ),
    (
        16.8,
        [2035.68, 122.134, -3900.17],
        [-3.1307, -5.0187, 212.7831],
        [-13.7503, -2.6357, 0.2543],
        22.0,
        12.0,
    ),
    (
        21.0,
        [1948.062, 89.993, -3013.893],
        [-32.1686, -8.8351, 208.5327],
        [-4.0245, -0.3137, -1.1779],
        0.0,
        12.0,
    ),
];

#[allow(dead_code)] // for the run manifest
pub const NAMES: [&str; 3] = ["S1-老城玻璃水岸", "S2-密林越岭海峡", "S3-转头入城"];
/// Index with route - 1 and nora::marker(t) - 1. Same instants as nora::PHOTOS.
#[allow(dead_code)]
pub const LABELS: [[&str; 4]; 3] = [
    [
        "S1-01 老城穹顶",
        "S1-02 湖口水面",
        "S1-03 玻璃高楼",
        "S1-04 河岸楼群",
    ],
    [
        "S2-01 密林山坡",
        "S2-02 越岭临海",
        "S2-03 海峡长影",
        "S2-04 林岸掠水",
    ],
    [
        "S3-01 开阔水面",
        "S3-02 转头见城",
        "S3-03 湖城再入",
        "S3-04 球场水岸",
    ],
];

// Only test builds have this stand-in. world::proxy_replay includes route.rs a
// second time, where no apple::rt240 sibling exists. Shipping builds without
// rt240.rs fail to compile instead of silently flying Nora.
#[cfg(test)]
mod rt240 {
    pub fn route() -> u8 {
        0
    }
}
/// 0 (or any unknown value) keeps the original Nora flight.
pub fn selected() -> u8 {
    // super::super::rt240 when it exists. The block import wins over the stand-in.
    #[allow(unused_imports)]
    use super::super::*;
    rt240::route()
}
fn path(route: u8) -> Option<&'static [Knot]> {
    match route {
        1 => Some(&CITY),
        2 => Some(&RIDGE),
        3 => Some(&TURN),
        _ => None,
    }
}
pub fn active() -> Option<u8> {
    let route = selected();
    path(route).map(|_| route)
}

/// `route` must be 1, 2 or 3. Position, velocity and acceleration are continuous.
pub fn at(route: u8, t: f32) -> Pose {
    pose(path(route).expect("stress route 1..=3"), t)
}
fn pose(knots: &[Knot], t: f32) -> Pose {
    let t = (t as f64).clamp(knots[0].0, knots[knots.len() - 1].0);
    let i = knots[1..].partition_point(|k| k.0 < t).min(knots.len() - 2);
    let (a, b) = (knots[i], knots[i + 1]);
    let h = b.0 - a.0;
    let u = (t - a.0) / h;
    let (mut p, mut v, mut g) = ([0f64; 3], [0f64; 3], [0f64; 3]);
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
        p[j] = c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))));
        v[j] = (c1 + u * (2. * c2 + u * (3. * c3 + u * (4. * c4 + u * 5. * c5)))) / h;
        g[j] = (2. * c2 + u * (6. * c3 + u * (12. * c4 + u * 20. * c5))) / (h * h);
    }
    let ease = u * u * u * (10. + u * (-15. + 6. * u));
    let offset = a.4 + ease * (b.4 - a.4);
    let pitch = a.5 + ease * (b.5 - a.5);
    // Coordinated turn: the lift vector carries gravity and the path acceleration.
    let heading = v[0].atan2(-v[2]);
    let side = g[0] * heading.cos() + g[2] * heading.sin();
    let bank = side.atan2(9.80665 + g[1]);
    let climb = v[1].atan2(v[0].hypot(v[2]));
    let q = Quat::from_rotation_y(-heading as f32)
        * Quat::from_rotation_x(climb as f32)
        * Quat::from_rotation_z(-bank as f32);
    Pose {
        p: Vec3::from_array(p.map(|c| c as f32)),
        v: Vec3::from_array(v.map(|c| c as f32)),
        q,
        bank: bank.to_degrees() as f32,
        yaw: (heading.to_degrees() + offset) as f32,
        pitch: pitch as f32,
    }
}
/// Nora's lens and 30.5 m chase distance. Only the direction in Pose differs.
pub fn camera(p: Pose, aspect: f32) -> (Vec3, Mat4) {
    let rot =
        Quat::from_rotation_y(-p.yaw.to_radians()) * Quat::from_rotation_x(-p.pitch.to_radians());
    let eye = rot * Vec3::Z * 30.5;
    let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55);
    (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
}
/// The same scripted 120 Hz session as nora::fly.
pub fn fly(route: u8, s: &mut Session, t: f32) -> Pose {
    let ticks = ((t + nora::LEAD) * 120.).round() as u32;
    s.throttle_target = Some(0.57);
    s.scripted(2 + ticks, |f| {
        let p = at(route, (f.tick - 2) as f32 / 120. - nora::LEAD);
        f.state[..3].copy_from_slice(&p.p.to_array());
        f.state[3..6].copy_from_slice(&p.v.to_array());
        f.state[9..13].copy_from_slice(&p.q.to_array());
        f.state[16] = p.mach();
        f.extra[6] = p.v.length() as f64;
        f.extra[7] = p.agl() as f64;
    });
    at(route, ticks as f32 / 120. - nora::LEAD)
}

#[cfg(test)]
mod tests {
    use super::*;
    const ASPECT: f32 = 2853. / 2007.;
    // Terrain and water only. Roofs and trees are checked offline in check.py.
    const MIN_AGL: [f32; 3] = [35., 52., 55.];

    /// First broken rule of a 120 Hz pose sequence.
    fn defect(poses: &[Pose], floor: f32) -> Option<&'static str> {
        for w in poses.windows(2) {
            let (a, b) = (w[0], w[1]);
            if (b.p - a.p - (a.v + b.v) / 240.).length() > 0.003 {
                return Some("position");
            }
            if (b.v - a.v).length() * 120. > 42. {
                return Some("acceleration");
            }
            if !b.q.is_normalized() || a.q.dot(b.q).abs() < 0.9999 {
                return Some("attitude");
            }
            if b.agl() < floor {
                return Some("altitude");
            }
        }
        None
    }
    fn samples(route: u8) -> Vec<Pose> {
        (-240..=2520).map(|n| at(route, n as f32 / 120.)).collect()
    }
    #[test]
    fn unknown_routes_keep_nora() {
        for route in [0, 4, 239, 255] {
            assert!(path(route).is_none());
        }
        for route in 1..=3 {
            let k = path(route).unwrap();
            assert_eq!(
                (k[0].0, k[k.len() - 1].0),
                (-nora::LEAD as f64, nora::DURATION as f64)
            );
            assert!(k.windows(2).all(|w| w[0].0 < w[1].0));
            for photo in nora::PHOTOS {
                assert!(k.iter().any(|k| (k.0 - photo as f64 / 30.).abs() < 1e-6));
            }
        }
    }
    #[test]
    fn selector_is_the_apple_one() {
        fn name<F>(_: F) -> &'static str {
            std::any::type_name::<F>()
        }
        #[allow(unused_imports)]
        use super::super::super::*;
        // Outside apple::route only the stand-in is visible.
        if module_path!().contains("::apple::route::") {
            assert!(name(rt240::route).contains("::apple::rt240::"));
        }
    }
    #[test]
    fn clean_routes_pass_and_damaged_ones_fail() {
        for route in 1..=3u8 {
            let good = samples(route);
            let floor = MIN_AGL[route as usize - 1];
            assert_eq!(defect(&good, floor), None, "route {route}");
            let mut bad = good.clone();
            bad[900].p.x += 0.5;
            assert_eq!(defect(&bad, floor), Some("position"));
            let mut bad = good.clone();
            bad[900].q = bad[900].q * Quat::from_rotation_z(0.1);
            assert_eq!(defect(&bad, floor), Some("attitude"));
            let mut bad = good.clone();
            bad.iter_mut().for_each(|p| p.p.y -= 60.);
            assert_eq!(defect(&bad, floor), Some("altitude"));
        }
    }
    /// SKYARC_STRESS_TRACK=<existing dir> writes one 120 Hz CSV per route.
    #[test]
    fn flown_session_matches_the_route() {
        use std::io::Write;
        let dir = std::env::var_os("SKYARC_STRESS_TRACK")
            .filter(|_| module_path!().contains("::apple::route::"));
        for route in 1..=3u8 {
            let mut file = dir.as_ref().map(|d| {
                let path = std::path::Path::new(d).join(format!("stress{route}-rust.csv"));
                let mut f = std::fs::File::create_new(path).unwrap();
                writeln!(f, "t,x,y,z,cx,cy,cz,agl,speed,bank,yaw,pitch").unwrap();
                f
            });
            let mut s = Session::new(10, true);
            for n in -240..=2520 {
                let t = n as f32 / 120.;
                let p = fly(route, &mut s, t);
                let f = s.sample();
                let (offset, vp) = camera(p, ASPECT);
                assert_eq!((offset, vp), nora_lens(p));
                let eye = p.p + offset;
                assert!(eye.y - sky_world::relief::floor(eye.x as f64, eye.z as f64) as f32 > 30.);
                assert!(!s.is_arc49() && !s.is_quad() && !s.finished());
                assert!(f.p.distance(p.p) < 0.002 && f.act[3] < 0.001, "{route} {t}");
                if n >= 0 {
                    assert!((s.cur().extra[0] - 0.57).abs() < 0.005);
                }
                if let Some(w) = &mut file {
                    writeln!(
                        w,
                        "{t},{},{},{},{},{},{},{},{},{},{},{}",
                        p.p.x,
                        p.p.y,
                        p.p.z,
                        eye.x,
                        eye.y,
                        eye.z,
                        p.agl(),
                        p.v.length(),
                        p.bank,
                        p.yaw,
                        p.pitch
                    )
                    .unwrap();
                }
            }
        }
    }
    // nora::camera forwards here for routes 1..=3, so spell its lens out once more.
    fn nora_lens(p: Pose) -> (Vec3, Mat4) {
        let eye = Quat::from_rotation_y(-p.yaw.to_radians())
            * Quat::from_rotation_x(-p.pitch.to_radians())
            * Vec3::Z
            * 30.5;
        (
            eye,
            Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), ASPECT, 0.55)
                * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y),
        )
    }
}
