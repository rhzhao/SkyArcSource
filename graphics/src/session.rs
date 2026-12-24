use glam::{Mat4, Quat, Vec3};
use sky_replay::Scenario;
use sky_sim::{clock::StepClock, End, Event, Flight, Frame, PilotInput, Profile};
use std::{collections::VecDeque, time::Duration};

pub const DEMOS: [(&str, &str); 14] = [
    (
        "SEA RUN",
        include_str!("../../fixtures/inputs/00-skimming.csv"),
    ),
    (
        "DEPARTURE",
        include_str!("../../fixtures/inputs/08-takeoff.csv"),
    ),
    (
        "APPROACH",
        include_str!("../../fixtures/inputs/09-approach.csv"),
    ),
    ("CLIMB", include_str!("../../fixtures/inputs/04-pitch.csv")),
    (
        "COAST",
        "skyarc-1,15,2400,1580,415,6920,7.734930234266114,194,0.275,0,1,0,1\n0,0,0,0,-,-",
    ),
    (
        "RIDGE",
        "skyarc-1,1,2100,1420,1940,2260,0,275,0.314,0,1,0,1\n0,0,0,0,-,-",
    ),
    (
        "TOUCH",
        include_str!("../../fixtures/inputs/10-contact.csv"),
    ),
    ("LEVEL", include_str!("../../fixtures/inputs/01-level.csv")),
    ("RIGHT", include_str!("../../fixtures/inputs/02-right.csv")),
    ("LEFT", include_str!("../../fixtures/inputs/03-left.csv")),
    (
        "CLOUDS",
        "skyarc-1,1,4800,1420,2410,2360,0,235,0.45,0,1,0,1\n0,0,0,0,-,-",
    ),
    ("TRANSONIC", "skyarc-1,1,1440,137,850,9380,0,317,1.2,0,1,0,1\n0,0,0,0,-,-"),
    ("VORTEX", "skyarc-1,1,1080,137,1250,9380,0,276,0.72,0,1,0,1\n0,0,0,0,-,-\n96,0.6,0.35,0,-,-\n175,0.65,0,0,-,-\n504,0,0,0,-,-"),
    ("WATERFRONT", "skyarc-1,1,2160,1700,325,1090,0,178,0.292,0,1,0,1\n0,0,0,0,-,-"),
];
pub fn point(f: &Frame) -> Vec3 {
    Vec3::from_slice(&f.state[..3])
}
pub fn velocity(f: &Frame) -> Vec3 {
    Vec3::from_slice(&f.state[3..6])
}
pub fn attitude(f: &Frame) -> Quat {
    Quat::from_slice(&f.state[9..13]).normalize()
}

// Carry a roll-free chase basis along the flight path. Near a pole, a
// projected horizontal heading is undefined. Parallel transport remains
// continuous across it, even when the aircraft itself is rolling.
fn transport(prev: Quat, front: Vec3) -> Quat {
    let rotation = Quat::from_rotation_arc(prev * Vec3::NEG_Z, front);
    let basis = (rotation * prev).normalize();
    let up = basis * Vec3::Y;
    // Gentle horizon recovery in upright flight, no roll snap when inverted.
    if up.y > 0.2 {
        let target = (Vec3::Y - front * front.y).normalize();
        let correction = front.dot(up.cross(target)).atan2(up.dot(target));
        let amount = correction.clamp(-0.009, 0.009) * ((up.y - 0.2) * 3.).min(1.);
        return (Quat::from_axis_angle(front, amount) * basis).normalize();
    }
    basis
}

pub struct Session {
    tracking: [Quat; 2],
    pulse: crate::vapour::Pulse,
    pub mist: VecDeque<crate::vapour::Mist>,
    pub frames: VecDeque<Frame>,
    pub demo: usize,
    pub live: bool,
    pub paused: bool,
    pub stop_at_end: bool,
    pub clock: StepClock,
    pub blend: f32,
    pub wheel: f32,
    pub throttle_target: Option<f64>,
    flight: Flight,
    scenario: Scenario,
    pub events: VecDeque<Event>,
}
impl Session {
    pub fn new(demo: usize, live: bool) -> Self {
        Self::with_profile(
            demo,
            live,
            if live {
                Profile::Arcade
            } else {
                Profile::Legacy
            },
        )
    }
    pub fn with_profile(demo: usize, live: bool, mode: Profile) -> Self {
        // The native landing lesson keeps the Web approach start, then
        // adds braking. P always restarts the unmodified recording.
        let source = if demo == 2 && mode != Profile::Legacy && !live {
            include_str!("../../fixtures/lessons/rollout.csv")
        } else {
            DEMOS[demo].1
        };
        let scenario = Scenario::parse(source).unwrap();
        let mut flight = Flight::new(scenario.start).unwrap();
        flight.set_profile(mode);
        let mut s = Self {
            pulse: Default::default(),
            mist: VecDeque::with_capacity(304),
            frames: VecDeque::with_capacity(304),
            demo,
            live,
            paused: false,
            stop_at_end: false,
            clock: StepClock::default(),
            blend: 1.,
            wheel: 0.,
            throttle_target: None,
            flight,
            tracking: [Quat::from_rotation_y(-scenario.start.launch.heading_deg.to_radians()); 2],
            scenario,
            events: VecDeque::new(),
        };
        s.tick(Default::default());
        s
    }
    pub fn profile(&self) -> Profile {
        self.flight.profile()
    }
    pub fn switch_handling(&mut self) {
        self.control(Event::None);
        self.flight.set_profile(match self.profile() {
            Profile::Arcade => Profile::Sim,
            Profile::Sim => Profile::Legacy,
            Profile::Legacy => Profile::Arcade,
        });
    }
    pub fn route(&self) -> u32 {
        self.scenario.route
    }
    pub fn cur(&self) -> &Frame {
        self.frames.back().unwrap()
    }
    pub fn finished(&self) -> bool {
        self.cur().end != End::Flying
            || (!self.live && self.cur().tick as usize >= self.scenario.inputs.len())
    }
    pub fn toggle_gear(&mut self) {
        self.control(if self.cur().extra[12] > 0.5 {
            Event::GearUp
        } else {
            Event::GearDown
        });
    }
    pub fn control(&mut self, event: Event) {
        if !self.live {
            self.flight.set_profile(Profile::Arcade);
        }
        self.live = true;
        if event != Event::None {
            self.events.push_back(event)
        }
    }
    pub fn tick(&mut self, mut input: PilotInput) {
        let index = self.frames.back().map_or(0, |f| f.tick as usize);
        if !self.live {
            input = self.scenario.inputs[index]
        } else {
            input.event = self.events.pop_front().unwrap_or_default();
            if let (Some(target), Some(f)) = (self.throttle_target, self.frames.back()) {
                input.throttle_rate = ((target - f.extra[0]) * 120.).clamp(-2.4, 2.4);
            }
        }
        let f = self.flight.step(input).expect("flight integration");
        if f.state[27] > 0.5 {
            self.wheel += f.extra[6] as f32 / 120.;
        }
        if self.frames.len() == 301 {
            self.frames.pop_front();
            self.mist.pop_front();
        }
        let next = transport(self.tracking[1], attitude(&f) * Vec3::NEG_Z);
        self.tracking = if self.frames.is_empty() {
            [next, next]
        } else {
            [self.tracking[1], next]
        };
        self.mist.push_back(self.pulse.step(&f));
        self.frames.push_back(f);
    }
    pub fn update(&mut self, elapsed: Duration, input: PilotInput) {
        if self.paused || elapsed > Duration::from_millis(350) {
            return;
        }
        let delta = self.clock.advance(elapsed);
        self.blend = delta.blend;
        for _ in 0..delta.steps {
            if self.finished() {
                if self.live || self.stop_at_end {
                    self.paused = true;
                    self.blend = 1.;
                    break;
                }
                let (clock, blend) = (self.clock, self.blend);
                *self = Self::with_profile(self.demo, false, self.profile());
                self.clock = clock;
                self.blend = blend;
            } else {
                self.tick(input)
            }
        }
        if self.stop_at_end && self.finished() {
            self.blend = 1.;
            self.paused = true;
        }
    }
    pub fn seek(&mut self, tick: u32) {
        if self.cur().tick > tick {
            *self = Self::with_profile(self.demo, false, self.profile())
        }
        while self.cur().tick < tick && !self.finished() {
            self.tick(Default::default());
        }
        self.blend = 1.;
    }
    pub fn sample(&self) -> Sample {
        let b = self.cur();
        let a = &self.frames[self.frames.len().saturating_sub(2)];
        let t = self.blend;
        let mix = |i: usize| a.state[i] + t * (b.state[i] - a.state[i]);
        let qa = attitude(a);
        let qb = attitude(b);
        let q = qa
            .slerp(if qa.dot(qb) < 0. { -qb } else { qb }, t)
            .normalize();
        let p = point(a).lerp(point(b), t);
        Sample {
            track: self.tracking[0].slerp(self.tracking[1], t).normalize(),
            p,
            q,
            v: velocity(a).lerp(velocity(b), t),
            time: (a.tick as f32 + (b.tick - a.tick) as f32 * t) / 120.,
            act: [mix(23), mix(24), mix(25), mix(13)],
            power: [velocity(b).length(), mix(14), mix(15), b.extra[7] as f32],
            wheel: [mix(28), mix(29), mix(30), self.wheel],
        }
    }
}

#[derive(Clone, Copy)]
pub struct Sample {
    track: Quat,
    pub p: Vec3,
    pub q: Quat,
    pub v: Vec3,
    pub time: f32,
    pub act: [f32; 4],
    pub power: [f32; 4],
    pub wheel: [f32; 4],
}
impl Sample {
    pub fn camera(&self, view: u8, orbit: f32, aspect: f32) -> (Vec3, Mat4) {
        let front = self.q * Vec3::NEG_Z;
        let dir = self.v.try_normalize().unwrap_or(front);
        let horizon = ((self.track * Vec3::Y).y - 0.5)
            .mul_add(2.25, 0.)
            .clamp(0., 1.);
        let horizon = horizon * horizon * (3. - 2. * horizon);
        let travel = self.track * Quat::from_rotation_x(-horizon * front.y.clamp(-1., 1.).asin());
        let sea = (1. - ((self.power[3] - 18.) / 23.).clamp(0., 1.)) * (1. - self.act[3]);
        let (offset, focus, fov) = match view {
            6 => (
                Vec3::new(0., 4.3, 54.),
                Vec3::new(0., -0.47 * self.p.y, 11.),
                49.,
            ),
            5 => (
                Vec3::new(8., 4.3, 54.),
                Vec3::new(0., -0.47 * self.p.y, 11.),
                49.,
            ),
            1 => (Vec3::new(20., 6.6, 19.), Vec3::new(0., -0.5, -0.6), 35.),
            2 => (Vec3::new(-18., 4.6, -25.), Vec3::new(0., 0., 0.), 34.),
            3 => (Vec3::new(-4., 24., 32.), Vec3::new(0., -1., -2.), 38.),
            4 => (Vec3::new(8.3, 2.3, 11.6), Vec3::new(0., 0., 1.3), 46.),
            _ => (
                Vec3::new(4.5 * sea, 5.45 + sea * 1.05, 30. + sea * 18.),
                Vec3::new(0., 0.18 - sea * 3.28, -2. + sea * 8.),
                39. + sea * 5.,
            ),
        };
        let travel = if view >= 5 { Quat::IDENTITY } else { travel };
        let sky = travel * Vec3::Y;
        let mut eye = travel * Quat::from_rotation_y(orbit) * offset;
        let mut target = travel * focus;
        if view == 0 {
            eye.y -= horizon * dir.y * 16.;
            let dir_mix = dir * 0.6 + front * 0.4;
            eye = eye.lerp(
                -dir_mix * 27. + sky * 4.7,
                0.5 * (1. - orbit.abs().min(1.)) * (1. - sea),
            );
            target.y += horizon * front.y * 2.;
        }
        let world = self.p + eye;
        let floor = sky_world::floor(world.x as f64, world.z as f64) as f32;
        eye.y = eye.y.max(floor + 1.3 - self.p.y);
        let up = if (target - eye).normalize().dot(sky).abs() > 0.997 {
            travel * Vec3::NEG_Z
        } else {
            sky
        };
        let wide = fov.to_radians();
        let vfov = 2. * ((wide * 0.5).tan() * (1.42 / aspect).max(1.)).atan();
        let proj = Mat4::perspective_infinite_reverse_rh(vfov, aspect, 0.55);
        (eye, proj * Mat4::look_at_rh(eye, target, up))
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn camera_crosses_vertical_four_times_without_a_flip() {
        let mut p = Session::new(0, false).sample();
        p.p = Vec3::new(0., 4200., 0.);
        p.power[3] = 4200.;
        p.track = Quat::IDENTITY;
        for camera in 0..=4 {
            let mut before = None;
            for i in 0..=2880 {
                let pitch = (i as f32 * 0.25).to_radians();
                p.q = Quat::from_rotation_x(pitch) * Quat::from_rotation_z(0.5 * pitch);
                let forward = p.q * Vec3::NEG_Z;
                p.v = forward * 220.;
                p.track = transport(p.track, forward);
                let (eye, m) = p.camera(camera, 0., 1.65);
                assert!(m.is_finite());
                let up = m.row(1).truncate().normalize();
                if let Some((last, normal)) = before {
                    assert!(
                        eye.distance(last) < 1.2 && up.dot(normal) > 0.999,
                        "camera {camera}, time {i}"
                    );
                }
                before = Some((eye, up));
            }
        }
    }
    #[test]
    fn core_handoff_preserves_state_and_removes_post_step_rotation() {
        let mut s = Session::new(3, false);
        s.seek(241);
        let a = s.cur().channels();
        assert!(a[78].abs() > 0.5);
        s.switch_handling();
        assert_eq!(s.cur().channels(), a);
        assert!(s.live && s.profile() == Profile::Sim);
        for _ in 0..310 {
            s.tick(PilotInput {
                keys: [1, 0, 1],
                ..Default::default()
            });
            let f = s.cur().channels();
            assert_eq!(f[78], 0.);
            assert_eq!(f[79..82], f[6..9]);
        }
        s.switch_handling();
        assert_eq!(s.profile(), Profile::Legacy);
        s.switch_handling();
        assert_eq!(s.profile(), Profile::Arcade);
    }
    #[test]
    fn timeline_and_handoff() {
        let mut session = Session::new(0, false);
        let base = session.scenario.simulate().unwrap();
        for i in 0..1800 {
            session.update(Duration::from_nanos(16_666_666), PilotInput::default());
            let f = session.cur();
            assert_eq!(f.channels(), base.frames[f.tick as usize - 1].channels());
            let s = session.sample();
            assert!((s.q.length() - 1.).abs() < 0.00001 && s.p.is_finite());
            if i == 1799 {
                assert_eq!(f.tick, 3600);
            }
        }
        session.seek(2480);
        session.control(Event::None);
        assert_eq!(session.profile(), Profile::Arcade);
        assert_eq!(session.cur().channels(), base.frames[2479].channels());
        session.switch_handling();
        session.switch_handling();
        session.tick(base_input());
        assert_eq!(session.cur().channels(), base.frames[2480].channels());
    }
    fn base_input() -> PilotInput {
        PilotInput {
            axes: [0., 0.3, 0.],
            ..Default::default()
        }
    }
    #[test]
    fn every_preset_matches_the_offline_solver_and_all_cameras_stay_finite() {
        for (index, (name, _)) in DEMOS.iter().enumerate() {
            let mut s = Session::new(index, false);
            let reference = s.scenario.simulate().unwrap();
            for baseline in &reference.frames {
                s.seek(baseline.tick);
                assert_eq!(
                    s.cur().channels(),
                    baseline.channels(),
                    "{name} tick {}",
                    baseline.tick
                );
                if baseline.tick % 19 == 1 {
                    for camera in 0..=6 {
                        let (eye, matrix) = s.sample().camera(camera, 0.23, 1.8);
                        assert!(
                            eye.is_finite() && matrix.is_finite(),
                            "{name} tick {} camera {camera}",
                            baseline.tick
                        );
                    }
                }
            }
            assert!(s.finished() && s.frames.len() <= 301);
            s.update(Duration::from_nanos(8_333_334), Default::default());
            assert_eq!(s.cur().tick, 1);
            assert_eq!(s.cur().channels(), reference.frames[0].channels());
        }
    }
    #[test]
    fn suspend_does_not_advance_or_consume_an_input() {
        let mut s = Session::new(0, false);
        s.control(Event::ToggleSas);
        let before = s.cur().channels();
        s.update(Duration::from_secs(8), Default::default());
        assert_eq!(s.cur().channels(), before);
        assert_eq!(s.events.len(), 1);
        s.update(Duration::from_millis(9), Default::default());
        assert!(s.events.is_empty());
        assert_eq!(s.cur().tick, 2);
    }
    #[test]
    fn end_of_capture_is_visible_even_when_a_frame_straddles_the_loop() {
        let mut s = Session::new(0, false);
        s.stop_at_end = true;
        s.seek(3597);
        s.update(Duration::from_millis(89), Default::default());
        assert!(s.paused && s.finished() && s.cur().tick == 3600);
        assert_eq!(s.sample().time, 30.);
        s.update(Duration::from_millis(36), Default::default());
        assert_eq!(s.cur().tick, 3600);
    }
    #[test]
    fn one_event_per_step() {
        let mut s = Session::new(0, false);
        s.control(Event::ToggleSas);
        s.update(Duration::from_millis(46), Default::default());
        assert_eq!(s.cur().extra[13], 0.);
        let tick = s.cur().tick;
        s.paused = true;
        s.update(Duration::from_millis(65), Default::default());
        assert_eq!(tick, s.cur().tick);
    }
}
