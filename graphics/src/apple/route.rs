//! Repeatable camera and aircraft path for the opt-in Metal flight test.
//! Metres, +X east, -Z north. Leg numbers never depend on capture/completion order.
use glam::{Quat, Vec3};
use std::f32::consts::TAU;

#[cfg(feature = "apple-native")]
#[path = "route/nora.rs"]
pub mod nora;

#[cfg(all(feature = "moire-dev", target_os = "macos"))]
#[path = "route/coast305.rs"]
pub mod coast305;

#[cfg(any(all(feature = "apple-native", test, target_os = "macos"),
    all(target_os = "ios", feature = "a1-flight", skyarc_t2, not(feature = "jitter-lab"))))]
#[path = "route/tour258.rs"]
pub mod tour258;

pub struct Leg {
    pub name: &'static str,
    pub seconds: f32,
    pub photo: f32,
    pub city: bool,
}
const fn leg(name: &'static str, seconds: f32, photo: f32, city: bool) -> Leg {
    Leg {
        name,
        seconds,
        photo,
        city,
    }
}
pub const LEGS: [Leg; 14] = [
    leg("掠海进场", 9., 5., false),
    leg("南部半岛", 8., 7., true),
    leg("城区拉升", 6., 3.5, true),
    leg("湖畔滚转", 5., 2., true),
    leg("北城回航", 8., 4.5, true),
    leg("低密度住宅", 5., 2., true),
    leg("高楼商业区", 7., 3.6, true),
    leg("林地低飞", 5., 2.2, false),
    leg("高海拔山脊", 5., 2.5, false),
    leg("高山湖面", 5., 2., false),
    leg("千米海岛远景", 5., 2.4, false),
    leg("海城全景", 5., 2.3, true),
    leg("高楼与住宅远景", 5., 2.5, true),
    leg("跨音速加速", 12., 7.85, false),
];
pub fn number(period: usize, leg: usize) -> usize {
    period * LEGS.len() + leg + 1
}
pub fn start(leg: usize) -> f32 {
    if leg < 5 {
        LEGS[..leg].iter().map(|l| l.seconds).sum()
    } else {
        0.
    }
}
pub fn warm(leg: usize) -> f32 {
    if (1..5).contains(&leg) {
        0.
    } else {
        2.
    }
}
#[derive(Clone, Copy)]
pub struct Pose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}
fn smooth(t: f32) -> (f32, f32) {
    let u = t.clamp(0., 1.);
    (u * u * (3. - 2. * u), 6. * u * (1. - u))
}
pub fn at(leg: usize, t: f32) -> Pose {
    let mut bank = 0.;
    let (p, v, yaw_offset, pitch) = match leg {
        0..=4 => {
            // One uninterrupted sweep, curving east during the pull-up and returning north.
            let u = t + start(leg);
            let (rise, dr) = smooth((u - 9.) / 6.);
            let (pull, dp) = smooth((u - 17.) / 7.);
            let (east, de) = smooth((u - 16.) / 13.);
            let (down, dd) = smooth((u - 26.) / 10.);
            bank = TAU * smooth((u - 23.) / 5.).0;
            (
                Vec3::new(
                    1700. + 1000. * east,
                    15. + 165. * rise + 435. * pull - 275. * down,
                    3300. - 214. * u,
                ),
                Vec3::new(
                    1000. * de / 13.,
                    165. * dr / 6. + 435. * dp / 7. - 275. * dd / 10.,
                    -214.,
                ),
                -10. * east,
                10. + 9. * pull,
            )
        }
        5 => (
            Vec3::new(2930., 195., -340. - 183. * t),
            Vec3::NEG_Z * 183.,
            3.,
            19.,
        ),
        6 => (
            Vec3::new(2670., 263., -2530. - 185. * t),
            Vec3::NEG_Z * 185.,
            -19.,
            15.,
        ),
        7 => (
            Vec3::new(2310., 212., 6730. - 175. * t),
            Vec3::NEG_Z * 175.,
            3.,
            27.,
        ),
        8 => (
            Vec3::new(6620., 2620., -5040. - 246. * t),
            Vec3::NEG_Z * 246.,
            -10.,
            22.,
        ),
        9 => (
            Vec3::new(-8110. + 165. * t, 816., 4410.),
            Vec3::X * 165.,
            -6.,
            12.,
        ),
        10 => (
            Vec3::new(460. - 205. * t, 1270., -5250.),
            Vec3::NEG_X * 205.,
            36.,
            23.,
        ),
        11 => (
            Vec3::new(3300. - 168. * t, 910., -680.),
            Vec3::NEG_X * 168.,
            49.,
            24.,
        ),
        12 => (
            Vec3::new(2910., 580., -1170. - 184. * t),
            Vec3::NEG_Z * 184.,
            -8.,
            22.,
        ),
        13 => {
            // One second at either end, integral of the 20 m/s² speed ramp in between.
            let a = (t - 1.).clamp(0., 10.);
            let dist = 200. * t + 10. * a * a + 200. * (t - 11.).max(0.);
            (
                Vec3::new(1850., 690., 1390. - dist),
                Vec3::NEG_Z * (200. + 20. * a),
                4.,
                16.,
            )
        }
        _ => unreachable!(),
    };
    let heading = v.x.atan2(-v.z);
    let q = Quat::from_rotation_y(-heading)
        * Quat::from_rotation_x((v.y / v.length()).asin())
        * Quat::from_rotation_z(-bank);
    Pose {
        p,
        v,
        q,
        bank: bank.to_degrees(),
        yaw: heading.to_degrees() + yaw_offset,
        pitch,
    }
}
impl Pose {
    pub fn mach(self) -> f32 {
        self.v.length() / (1.4 * 287.05 * (288.15 - 0.0065 * self.p.y)).sqrt()
    }
    pub fn agl(self) -> f32 {
        self.p.y - sky_world::relief::floor(self.p.x as f64, self.p.z as f64) as f32
    }
    pub fn camera(self, aspect: f32) -> (Vec3, glam::Mat4) {
        let rot = Quat::from_rotation_y(-self.yaw.to_radians())
            * Quat::from_rotation_x(-self.pitch.to_radians());
        let eye = rot * Vec3::Z * 36.;
        let proj = glam::Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55);
        (eye, proj * glam::Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
    }
}
/// Shared by the physical device and the offline Metal reference.
#[cfg(feature = "apple-native")]
pub fn fly(s: &mut crate::session::Session, i: usize, t: f32) {
    let time = t + start(i);
    let ticks = 2 + ((time + 2.) * 120.).round() as u32;
    s.scripted(ticks, |f| {
        let clock = (f.tick - 2) as f32 / 120. - 2.;
        let (k, local) = if i < 5 {
            let k = (0..5).rev().find(|&k| start(k) <= clock).unwrap_or(0);
            (k, clock - start(k))
        } else {
            (i, clock)
        };
        let p = at(k, local);
        f.state[..3].copy_from_slice(&p.p.to_array());
        f.state[3..6].copy_from_slice(&p.v.to_array());
        f.state[9..13].copy_from_slice(&p.q.to_array());
        f.state[16] = p.mach();
        f.extra[6] = p.v.length() as f64;
        f.extra[7] = p.agl() as f64;
    });
}
#[test]
fn route_clearance() {
    for (i, l) in LEGS.iter().enumerate() {
        let mut min = f32::MAX;
        for n in (-(warm(i) * 120.) as i32)..=(l.seconds * 120.) as i32 {
            let pose = at(i, n as f32 / 120.);
            min = min.min(pose.agl());
            assert!(pose.q.is_normalized());
        }
        eprintln!("{} min AGL {min}", l.name);
        assert!(min > 10., "{} AGL {min}", l.name);
        if (1..5).contains(&i) {
            let prev = at(i - 1, LEGS[i - 1].seconds);
            assert_eq!(prev.p, at(i, 0.).p);
            assert_eq!(prev.v, at(i, 0.).v);
        }
    }
    assert!(at(13, 0.).mach() < 1. && at(13, 12.).mach() > 1.);
    assert_eq!(at(13, 0.).v.length(), 200.);
    assert_eq!(at(13, 12.).v.length(), 400.);
}
