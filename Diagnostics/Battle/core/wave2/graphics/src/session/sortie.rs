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
        let snap = &session.battle.as_ref()?.snap;
        let t = snap.time;
        let follow = |point: Vec3, offset: Vec3, angle: f32| Some((point + offset, point, angle));
        let pilot = snap.player().pose;
        let orbital = |center: Vec3, angle: f32, r: f32, y: f32| {
            follow(center, Vec3::new(r * angle.sin(), y, r * angle.cos()), 51.)
        };
        let enemy = snap.plane(5)?;
        if (13. ..16.8).contains(&t) {
            return follow(snap.plane(9)?.pose.p, Vec3::new(49., 17., 49.), 47.);
        }
        if (20. ..26.).contains(&t) {
            if let Some(m) = snap.shots.iter().find(|s| s.kind == Kind::Radar) {
                let v = m.v.normalize_or_zero();
                return Some((m.p - 16. * v + Vec3::new(4., 3., 0.), m.p + v * 15., 48.));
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
            let target = enemy.pose.p;
            return follow(target, Vec3::new(49., 18., 64.), 43.);
        }
        if (54. ..62.).contains(&t) {
            if let Some(m) = snap.shots.iter().find(|s| s.kind == Kind::Bomb) {
                return Some((m.p + Vec3::new(6., 4., 11.), m.p + m.v * 0.045, 49.));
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
