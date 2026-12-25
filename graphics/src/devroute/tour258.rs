//! The recorded Build 258 flight of 2026-12-24 as a repeatable quality route.
//! Sea run → airport → open bay → southern suburbs → park → high-rises →
//! fjord → autumn hillside → container port → old town → west bridge → sea.
//!
//! `tour258.bin` holds one row every 1/15 s from -LEAD: position, velocity,
//! attitude, throttle, stick, then the simulator channels listed in STATE.
//! The camera is the game's own chase view, so it is not stored here.
//!
//! Mac Dev port of SideChat/2026-12-24-Flight-Tour258. Data, interpolation and
//! channels are unchanged. `fly` also rejects a wrong session or clock.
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
/// Clock of a 30 Hz frame, counting the lead. Photo n is frame 60 + PHOTOS[n].
pub fn frame_time(index: usize) -> f32 {
    (index as f32 - LEAD * 30.) / 30.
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
/// Advance a new live Arc07 session to `t` seconds, in [-LEAD, DURATION].
/// Every 120 Hz step in between is played, so chase lag, vapour and history
/// do not depend on the caller's frame rate. The clock never runs backwards.
pub fn fly(s: &mut Session, t: f32) -> Pose {
    assert!((-LEAD..=DURATION).contains(&t), "tour258 clock {t}");
    assert!(s.live && !s.is_quad() && !s.is_arc49(), "tour258 needs a live Arc07");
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
    assert_eq!(s.cur().tick, 2 + ticks, "tour258 needs a new session per pass");
    let (pose, r) = look(ticks as f32 / 120. - LEAD);
    s.show_stick([r[11], r[12]]);
    pose
}

#[test]
fn continuous_tour() {
    assert_eq!(DATA.len(), ROWS * WIDTH * 4);
    assert!(ROWS as f32 > (LEAD + DURATION) * RATE);
    let mut s = Session::new(10, true);
    let mut last = at(-LEAD);
    let (mut low, mut camera_low, mut acc, mut turn) = (f32::MAX, f32::MAX, 0f32, 0f32);
    let (mut eye_step, mut mist) = (0f32, 0f32);
    let mut eye_last: Option<Vec3> = None;
    let mut seen = [false; 14];
    for n in -240..=(DURATION as i32 * 120) {
        let t = n as f32 / 120.;
        let p = fly(&mut s, t);
        let f = s.sample();
        assert!(!s.finished() && !s.is_arc49() && !s.is_quad(), "{t}");
        assert!(f.p.distance(p.p) < 0.001 && p.q.is_normalized() && f.act[3] == 0., "{t}");
        let eye = p.p + camera(&f, 2854. / 2008.).0;
        low = low.min(p.agl());
        camera_low = camera_low
            .min(eye.y - sky_world::relief::floor(eye.x as f64, eye.z as f64) as f32);
        mist = mist.max(s.mist.back().unwrap().wing);
        if n > -240 {
            // f32 metres at 9 km resolve about 1 mm.
            assert!((p.p - last.p - (p.v + last.v) / 240.).length() < 0.006, "{t}");
            acc = acc.max((p.v - last.v).length() * 120.);
            turn = turn.max(p.q.angle_between(last.q).to_degrees() * 120.);
            eye_step = eye_step.max((eye - eye_last.unwrap()).length() * 120.);
        }
        eye_last = Some(eye);
        if t >= 0. { seen[marker(t) - 1] = true; }
        last = p;
    }
    eprintln!("Tour min AGL {low}, camera {camera_low}, max accel {acc}, turn {turn} deg/s, eye {eye_step} m/s, wing vapour {mist}");
    assert!(seen.iter().all(|v| *v));
    for (i, photo) in PHOTOS.into_iter().enumerate() {
        assert_eq!(marker(photo as f32 / 30.), i + 1);
    }
    assert!(low > 7.5 && camera_low > 1.2 && acc < 110. && turn < 400.);
}
#[test]
fn tour_ignores_frame_rate() {
    // 19 FPS, 60 FPS and one jump must meet the same aircraft and camera.
    let run = |step: f32| {
        let mut s = Session::new(10, true);
        let mut t = -LEAD;
        while t < 30. {
            fly(&mut s, t);
            t += step;
        }
        fly(&mut s, 30.);
        let f = s.sample();
        (f.p, camera(&f, 1.42).0)
    };
    let a = run(1. / 60.);
    for step in [1. / 19., 40.] {
        assert_eq!(a, run(step));
    }
}
#[test]
fn photo_frames_match_the_catalogue() {
    assert_eq!(frame_time(0), -LEAD);
    assert_eq!(frame_time(((LEAD + DURATION) * 30.) as usize), DURATION);
    for (i, photo) in PHOTOS.into_iter().enumerate() {
        let t = frame_time(photo + 60);
        assert!((t - photo as f32 / 30.).abs() < 1e-4);
        assert_eq!(marker(t), i + 1);
        assert!(LABELS[i].starts_with(&format!("T{:02} ", i + 1)));
    }
}
#[test]
fn tour_leaves_player_flight_unchanged() {
    let run = |s: &mut Session| {
        for _ in 0..240 {
            s.tick(Default::default());
        }
        (s.cur().tick, s.cur().state)
    };
    let mut player = Session::new(10, true);
    let start = player.cur().state;
    let want = run(&mut player);
    assert_ne!(start, want.1); // the control really integrates physics

    let mut s = Session::new(10, true);
    fly(&mut s, 1.);
    let held = s.cur().state;
    s.tick(Default::default());
    assert_eq!(held, s.cur().state); // the marked session does not
    s.reload(Session::new(10, true));
    assert_eq!(run(&mut s), want); // and the mark ends with that session
}
#[test]
#[should_panic(expected = "new session per pass")]
fn tour_rejects_a_rewind() {
    let mut s = Session::new(10, true);
    fly(&mut s, 1.);
    fly(&mut s, 0.5);
}
#[test]
#[should_panic(expected = "live Arc07")]
fn tour_rejects_a_recording() {
    fly(&mut Session::new(10, false), -LEAD);
}
#[cfg(any())]
#[test]
#[should_panic(expected = "live Arc07")]
fn tour_rejects_arc49() {
    fly(&mut Session::for_jet(10, true, sky_sim::Profile::Arcade, true), -LEAD);
}
