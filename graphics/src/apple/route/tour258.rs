//! The recorded Build 258 flight of 2026-12-24 as a repeatable quality route.
//! Sea run → airport → open bay → southern suburbs → park → high-rises →
//! fjord → autumn hillside → container port → old town → west bridge → sea.
//!
//! `tour258.bin` holds one row every 1/15 s from -LEAD: position, velocity,
//! attitude, throttle, stick, then the simulator channels listed in STATE.
//! The camera is the game's own chase view, so it is not stored here.
use super::{Pose, Quat, Vec3};
use crate::session::{Sample, Session};
use glam::Mat4;

pub const LEAD: f32 = 2.;
pub const DURATION: f32 = 113.;
pub const PHOTOS: [usize; 14] = [
    15, 255, 555, 915, 1155, 1395, 1455, 1575, 1995, 2235, 2535, 2655, 3015, 3255,
]; // 30 Hz, excluding lead
pub const LABELS: [&str; 14] = [
    "T01 掠海倒影",
    "T02 机场侧转",
    "T03 机场海角",
    "T04 开阔海湾",
    "T05 南部住宅",
    "T06 城南低飞",
    "T07 游乐园",
    "T08 湖畔高楼",
    "T09 峡湾侧立",
    "T10 秋林山坡",
    "T11 集装箱港",
    "T12 老城穹顶",
    "T13 高空倒飞",
    "T14 大桥高仰角",
];
const RATE: f32 = 15.;
const WIDTH: usize = 29;
/// Engine, load, incidence, surfaces and nozzle: drives vapour and exhaust.
const STATE: [usize; 16] = [14, 15, 17, 18, 19, 23, 24, 25, 26, 48, 49, 50, 54, 55, 39, 40];
static DATA: &[u8] = include_bytes!("tour258.bin");
const ROWS: usize = DATA.len() / (4 * WIDTH);

type Row = [f32; WIDTH];
fn row(i: usize) -> Row {
    std::array::from_fn(|k| {
        let at = (i.min(ROWS - 1) * WIDTH + k) * 4;
        f32::from_le_bytes(DATA[at..at + 4].try_into().unwrap())
    })
}
fn quat(r: &Row, near: Quat) -> Quat {
    let q = Quat::from_slice(&r[6..10]);
    if q.dot(near) < 0. { -q } else { q }
}
pub fn marker(t: f32) -> usize {
    1 + PHOTOS
        .windows(2)
        .filter(|pair| t * 60. >= (pair[0] + pair[1]) as f32)
        .count()
}
fn look(t: f32) -> (Pose, Row) {
    let x = ((t.clamp(-LEAD, DURATION) + LEAD) * RATE).clamp(0., (ROWS - 2) as f32);
    let i = x as usize;
    let u = x - i as f32;
    let (a, b) = (row(i), row(i + 1));
    let vec = |r: &Row, k: usize| Vec3::from_slice(&r[k..k + 3]);
    // Cubic Hermite in position. The velocity is its exact derivative.
    let (p0, p1) = (vec(&a, 0), vec(&b, 0));
    let (m0, m1) = (vec(&a, 3) / RATE, vec(&b, 3) / RATE);
    let c2 = 3. * (p1 - p0) - 2. * m0 - m1;
    let c3 = 2. * (p0 - p1) + m0 + m1;
    let p = p0 + u * (m0 + u * (c2 + u * c3));
    let v = (m0 + u * (2. * c2 + u * 3. * c3)) * RATE;
    // Catmull-Rom on one quaternion hemisphere: no roll-rate steps at knots.
    let q1 = Quat::from_slice(&a[6..10]);
    let q0 = quat(&row(i.saturating_sub(1)), q1);
    let q2 = quat(&b, q1);
    let q3 = quat(&row(i + 2), q2);
    let q = ((q1 * 2. + (q2 - q0) * u + (q0 * 2. - q1 * 5. + q2 * 4. - q3) * (u * u)
        + (q1 * 3. - q0 - q2 * 3. + q3) * (u * u * u)) * 0.5)
        .normalize();
    let mix = std::array::from_fn(|k| a[k] + u * (b[k] - a[k]));
    let nose = q * Vec3::NEG_Z;
    let pose = Pose {
        p,
        v,
        q,
        bank: (-(q * Vec3::X).y).atan2((q * Vec3::Y).y).to_degrees(),
        pitch: -nose.y.asin().to_degrees(),
        yaw: nose.x.atan2(-nose.z).to_degrees(),
    };
    (pose, mix)
}
pub fn at(t: f32) -> Pose {
    look(t).0
}
/// The player's default chase camera, driven by the recorded attitude.
pub fn camera(sample: &Sample, aspect: f32) -> (Vec3, Mat4) {
    sample.camera_at(0, 0., 0., aspect)
}
pub fn fly(s: &mut Session, t: f32) -> Pose {
    let ticks = ((t + LEAD) * 120.).round() as u32;
    s.puppet(); // every visible channel below comes from the table
    s.scripted(2 + ticks, |f| {
        let (p, r) = look((f.tick - 2.min(f.tick)) as f32 / 120. - LEAD);
        f.state[..3].copy_from_slice(&p.p.to_array());
        f.state[3..6].copy_from_slice(&p.v.to_array());
        f.state[9..13].copy_from_slice(&p.q.to_array());
        f.state[13] = 0.;
        f.state[16] = p.mach();
        f.state[27] = 0.;
        for (k, i) in STATE.into_iter().enumerate() {
            f.state[i] = r[13 + k];
        }
        let v = p.v.as_dvec3().to_array();
        let agl = p.agl();
        f.extra[0] = r[10] as f64;
        f.extra[6] = p.v.length() as f64;
        f.extra[7] = agl as f64;
        f.extra[8] = (p.bank as f64).to_radians();
        f.extra[9] = -(p.pitch as f64).to_radians();
        f.extra[10] = (p.yaw as f64).to_radians();
        let bed = sky_world::relief::surface(p.p.x as f64, p.p.z as f64);
        let sea = sky_sim::sea::flow(p.p.y as f64, v, p.q.as_dquat().to_array(), bed);
        f.extra[14..19].copy_from_slice(&sea);
        f.end = sky_sim::End::Flying;
    });
    let (pose, r) = look(ticks as f32 / 120. - LEAD);
    s.show_stick([r[11], r[12]]);
    pose
}
