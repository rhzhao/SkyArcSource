//! Directed flight using the regular combat, ballistics and damage clock.
//! After actual rotation on the runway the two leads follow scripted paths.
//! A missed missile, missed bomb or failed ignition is NOT corrected here.
use super::*;
use sky_battle::{Command, Kind, Pose, Status, DT};
const END: u32 = 180 * 120;
pub(super) const HANDOFF: usize = 13 * 120;
const PLANT: Vec3 = Vec3::new(1031., 31., -4043.);
pub(super) struct Sortie {
    initial: Option<(Vec3, Vec3)>,
    crash: Option<(Vec3, f32)>,
}
impl Session {
    pub fn persistent_battle(&mut self) {
        if self.sortie.is_some() {
            return;
        }
        let Some(b) = self.battle.as_mut() else {
            return;
        };
        let root = std::path::Path::new("/Volumes/SkyArcStorage/Workspace/SkyArcBattle");
        if let Err(e) = b.attach(root) {
            eprintln!("Battle landscape not loaded, saving disabled ({e})")
        }
    }
    pub fn start_sortie(&mut self) {
        *self = Self::new(1, true);
        self.start_battle();
        let b = self.battle.as_mut().expect("Arc 07");
        b.ai_enabled = false;
        b.snap.planes[0].radar = false;
        b.snap.planes[8].radar = false;
        b.scope = Default::default();
        self.sortie = Some(Sortie {
            initial: None,
            crash: None,
        });
    }
    pub fn sortie_active(&self) -> bool {
        self.sortie.is_some() && !self.sortie_done()
    }
    pub fn sortie_done(&self) -> bool {
        self.sortie.is_some() && self.cur().tick > END
    }
    pub(super) fn sortie_tick(&mut self) {
        if self.sortie_done() {
            self.paused = true;
            self.blend = 1.;
            return;
        }
        let i = self.cur().tick as usize;
        let t = i as f32 * DT;
        if i == HANDOFF {
            let f = self.cur();
            let pv = (point(f), velocity(f));
            self.sortie.as_mut().unwrap().initial = Some(pv);
        }
        let b = self.battle.as_mut().unwrap();
        b.snap.planes[8].radar = i >= 15 * 120;
        let target = &mut b.snap.planes[4];
        if target.status == Status::Flying {
            target.pose = Pose {
                p: Vec3::new(1596., 500., -7400. + t * 200.),
                v: Vec3::Z * 200.,
                q: Quat::from_rotation_y(std::f32::consts::PI),
            };
        }
        b.input = match i {
            2160 => Command {
                launch: Some(Kind::Radar),
                select: Some(5),
                ..Default::default()
            },
            6360 => Command {
                launch: Some(Kind::Bomb),
                ..Default::default()
            },
            _ => Default::default(),
        };
        let input = if i < HANDOFF {
            self.scenario.inputs[i]
        } else {
            PilotInput::default()
        };
        self.events.clear();
        self.events.push_back(input.event);
        let start = self.sortie.as_ref().unwrap().initial;
        self.step_frame(input, |f| {
            if let Some((p, v)) = start {
                fly(f, t, p, v)
            }
        });
        let s = self.sortie.as_mut().unwrap();
        if s.crash.is_none() {
            let b = &self.battle.as_ref().unwrap().snap;
            if let Some(e) = b.events.iter().find(|e| {
                e.kind == sky_battle::EventKind::Impact
                    && e.source == 5
                    && e.part == sky_battle::Part::Body
            }) {
                s.crash = Some((e.p, e.time));
            }
        }
        if self.sortie_done() {
            self.paused = true;
            self.blend = 1.
        }
    }
}

fn fly(f: &mut Frame, t: f32, p0: Vec3, v0: Vec3) {
    let z = Vec3::NEG_Z;
    let path = [
        (13., p0, v0),
        (
            21.,
            Vec3::new(1290., 360., 5550.),
            Vec3::new(15., 31., -212.),
        ),
        (
            40.,
            Vec3::new(1596., 730., 1520.),
            Vec3::new(-11., 4., -210.),
        ),
        (53., Vec3::new(1029., 849., -1293.), z * 220.),
        (67., Vec3::new(1029., 849., -4373.), z * 220.),
        (
            84.,
            Vec3::new(2480., 1300., -7910.),
            Vec3::new(190., 17., -130.),
        ),
        (
            105.,
            Vec3::new(6780., 1480., -7790.),
            Vec3::new(116., -6., 178.),
        ),
        (
            124.,
            Vec3::new(6470., 1150., -4010.),
            Vec3::new(-168., -22., 88.),
        ),
        (
            147.,
            Vec3::new(1750., 650., -4490.),
            Vec3::new(-171., -18., 73.),
        ),
        (
            160.,
            Vec3::new(525., 480., -2520.),
            Vec3::new(29., -10., 198.),
        ),
        (
            180.,
            Vec3::new(1760., 380., 1040.),
            Vec3::new(110., 3., 158.),
        ),
    ];
    let k = path
        .windows(2)
        .position(|w| w[1].0 >= t)
        .unwrap_or(path.len() - 2);
    let (a, p, v) = path[k];
    let (b, q, w) = path[k + 1];
    let span = b - a;
    let u = ((t - a) / span).clamp(0., 1.);
    let l = (q - p) / span;
    let c = 3. * l - 2. * v - w;
    let d = v + w - 2. * l;
    let pos = p + span * u * (v + u * (c + u * d));
    let vel = v + u * (2. * c + 3. * u * d);
    let front = vel.normalize();
    let (yaw, pitch) = ((-front.x).atan2(-front.z), front.y.asin());
    let bank = match t {
        t if (67. ..=148.).contains(&t) => -0.63 * ((t - 67.) * std::f32::consts::PI / 81.).sin(),
        t if (148. ..=180.).contains(&t) => 0.42 * ((t - 148.) * std::f32::consts::PI / 32.).sin(),
        _ => 0.,
    };
    let att = Quat::from_euler(glam::EulerRot::YXZ, yaw, pitch, bank);
    f.state[..3].copy_from_slice(&pos.to_array());
    f.state[3..6].copy_from_slice(&vel.to_array());
    f.state[6..9].fill(0.);
    f.state[9..13].copy_from_slice(&att.to_array());
    f.state[16] = vel.length() / 337.;
    f.state[17] = 0.;
    f.state[23..26].fill(0.);
    f.state[27] = 0.;
    f.extra[6] = vel.length() as f64;
    f.extra[7] = (pos.y - sky_world::query(pos.x, pos.z)) as f64;
    f.extra[8] = -bank as f64;
    f.extra[9] = pitch as f64;
    f.extra[10] = -yaw as f64;
}

impl Sortie {
    pub(super) fn camera(&self, session: &Session, p: Vec3) -> Option<(Vec3, Vec3, f32)> {
        let (mut pos, aim, fov) = self.frame(session, p)?;
        pos.y = pos.y.max(sky_world::query(pos.x, pos.z) + 4.);
        Some((pos, aim, fov))
    }
    fn frame(&self, session: &Session, p: Vec3) -> Option<(Vec3, Vec3, f32)> {
        let snap = &session.battle.as_ref()?.snap;
        // Mirror the renderer's interpolation. Never move a missile behind
        // its release point, including the first frame after a camera cut.
        let back = (session.blend.clamp(0., 1.) - 1.) * DT;
        let at = |pose: Pose| pose.p + pose.v * back;
        let t = snap.time;
        let follow = |point: Vec3, offset: Vec3, angle: f32| Some((point + offset, point, angle));
        let pilot = snap.player().pose;
        let orbital = |center: Vec3, angle: f32, r: f32, y: f32| {
            follow(center, Vec3::new(r * angle.sin(), y, r * angle.cos()), 51.)
        };
        let enemy = snap.plane(5)?;
        if (13. ..16.8).contains(&t) {
            return follow(at(snap.plane(9)?.pose), Vec3::new(49., 17., 49.), 47.);
        }
        if (20. ..26.).contains(&t) {
            if let Some(m) = snap.shots.iter().find(|s| s.kind == Kind::Radar) {
                let v = m.v.normalize_or_zero();
                let pos = m.p + m.v * back.max(-m.age.max(0.));
                return Some((pos - 16. * v + Vec3::new(4., 3., 0.), pos + v * 15., 48.));
            }
        }
        if (26. ..52.).contains(&t) {
            if let Some((at, when)) = self.crash {
                let u = (t - when).clamp(0., 12.);
                return orbital(
                    at + Vec3::Y * 15.,
                    -0.72 + u * 0.087,
                    102. + u * 10.,
                    58. + u * 5.,
                );
            }
            let target = at(enemy.pose);
            return follow(target, Vec3::new(49., 18., 64.), 43.);
        }
        if (54. ..62.).contains(&t) {
            if let Some(m) = snap.shots.iter().find(|s| s.kind == Kind::Bomb) {
                let pos = m.p + m.v * back.max(-m.age.max(0.));
                return Some((pos + Vec3::new(6., 4., 11.), pos + m.v * 0.045, 49.));
            }
        }
        if (62. ..85.).contains(&t) {
            return orbital(
                PLANT,
                0.32 + (t - 62.) * 0.041,
                182. + (t - 70.).max(0.) * 7.,
                93. + (t - 70.).max(0.) * 4.,
            );
        }
        if (141. ..154.).contains(&t) {
            return orbital(
                PLANT,
                1.6 - (t - 141.) * 0.09,
                310. - (t - 141.) * 10.,
                165. - (t - 141.) * 6.,
            );
        }
        if t >= 168. {
            let (at, _) = self.crash?;
            return orbital(at + Vec3::Y * 25., (t - 168.) * 0.086, 336., 202.);
        }
        if t >= 16.8 {
            return Some((
                p + pilot.q * Vec3::new(10., 9., 38.),
                p + pilot.q * Vec3::new(0., 0., -15.),
                47.,
            ));
        }
        None
    }
}

/// Same lake shot, one real missile fired straight into #74. Keep scene, sun,
/// clock and viewpoint fixed. Only the battle clock advances between captures.
#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "Mac Metal, isolated battle without saving"]
fn lake_shot_changes_tower_and_water() {
    use crate::{
        capture::Capture,
        gpu::{Settings, TimeOfDay},
    };
    use sky_battle::{Battle, EventKind};
    let tower = sky_world::battle::buildings()
        .iter()
        .find(|b| b.id == 74)
        .unwrap();
    let c = tower.center;
    let eye = Vec3::new(2145., 53., -3335.);
    let aim = Vec3::new(c.x, 25., c.z);
    let lake = sky_world::water(eye.x as f64, eye.z as f64) as f32;
    assert!(lake > sky_world::relief::surface(eye.x as f64, eye.z as f64) as f32);
    let mut session = Session::new(0, false);
    session.seek(200);
    session.rays = true;
    let q = Quat::from_mat4(&Mat4::look_at_rh(eye, aim, Vec3::Y).inverse());
    for f in &mut session.frames {
        f.state[..3].copy_from_slice(&eye.to_array());
        f.state[3..6].fill(0.);
        f.state[9..13].copy_from_slice(&q.to_array());
    }
    let pose = Pose {
        p: c + Vec3::Y * 950.,
        v: Vec3::NEG_Y * 180.,
        q: Quat::from_rotation_x(-std::f32::consts::FRAC_PI_2),
    };
    let mut b = Battle::new(pose);
    b.ai_enabled = false;
    for p in &mut b.snap.planes[1..] {
        p.status = Status::Gone
    }
    const SIZE: [u32; 2] = [1600, 900];
    let cap = Capture::for_period(SIZE, 1, TimeOfDay::Day);
    let settings = Settings {
        camera: 7,
        time_of_day: TimeOfDay::Day,
        ..Default::default()
    };
    let mut image = |b: &Battle, name: &str| {
        let mut state = Battle::new(pose);
        state.snap = b.snap.clone();
        // Only test building geometry. Atmospheric effects, flaming sprites
        // and aircraft would make it impossible to attribute lake changes.
        state.snap.events.clear();
        state.snap.fires.clear();
        state.snap.shots.clear();
        for p in &mut state.snap.planes {
            p.status = Status::Gone
        }
        session.battle = Some(state);
        let bytes = cap.render(&session, settings);
        if let Some(path) = std::env::var_os("SKYARC_LAKE_SHOTS") {
            let dest = std::path::Path::new(&path).join(name);
            let mut png = png::Encoder::new(
                std::io::BufWriter::new(std::fs::File::create(dest).unwrap()),
                SIZE[0],
                SIZE[1],
            );
            png.set_color(png::ColorType::Rgba);
            png.set_depth(png::BitDepth::Eight);
            png.write_header()
                .unwrap()
                .write_image_data(&bytes)
                .unwrap();
        }
        bytes
    };
    let before = image(&b, "09.png");
    b.input = Command {
        launch: Some(Kind::Ground),
        aim: Some(c),
        ..Default::default()
    };
    let mut hit = false;
    let mut breach = false;
    for _ in 0..120 * 12 {
        b.step(pose, Vec3::ZERO, DT);
        hit |= b
            .snap
            .events
            .iter()
            .any(|e| e.building == 74 && e.kind == EventKind::BuildingHit && e.source == 1);
        if let Some(w) = b.snap.wards.iter().find(|w| w.id == 74) {
            if w.collapse > 0. && w.collapse < 1. {
                breach = true;
            }
            if w.collapse >= 1. {
                break;
            }
        }
    }
    assert!(
        hit && breach && b.snap.wards.iter().any(|w| w.id == 74 && w.collapse == 1.),
        "{:?}",
        b.snap.wards
    );
    let after = image(&b, "10.png");
    let mut changed = [0usize; 3];
    for (i, (a, b)) in before
        .chunks_exact(4)
        .zip(after.chunks_exact(4))
        .enumerate()
    {
        let (x, y) = (i % 1600, i / 1600);
        if a.iter().zip(b).take(3).any(|(p, q)| p.abs_diff(*q) > 8) {
            if (620..980).contains(&x) && (150..432).contains(&y) {
                changed[0] += 1
            }
            if (620..980).contains(&x) && (520..840).contains(&y) {
                changed[1] += 1
            }
            if x < 200 && y < 130 {
                changed[2] += 1
            }
        }
    }
    eprintln!("74 {c:?} water={lake} roof/under shoreline/corner changed {changed:?}");
    assert!(
        changed[0] > 300 && changed[1] > 80,
        "both the tower and its reflection should change"
    );
}

#[test]
fn director_follows_the_drawn_missile_over_land_and_gear_is_up() {
    let mut s = Session::new(1, true);
    s.start_sortie();
    s.seek(22 * 120);
    let m = *s
        .battle
        .as_ref()
        .unwrap()
        .snap
        .shots
        .iter()
        .find(|m| m.kind == Kind::Radar)
        .unwrap();
    for f in [0., 0.3, 0.99, 1.] {
        s.blend = f;
        let sample = s.sample();
        assert!(sample.act[3] < 0.01, "gear {:?}", sample.act);
        let (pos, aim, _) = sample.director.unwrap();
        assert!(pos.y > sky_world::query(pos.x, pos.z) + 1.);
        let expected = m.p + m.v * ((f - 1.) * DT) + m.v.normalize() * 15.;
        assert!(expected.distance(aim) < 0.01);
        assert_eq!(sample.streaming_focus(0, Vec3::ZERO).0, pos);
    }
    s.seek(15 * 120);
    assert!(s.sortie_active());
    assert!(s.sample().director.is_some());
}
