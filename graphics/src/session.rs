mod quad;
use glam::{Mat4, Quat, Vec3};
use sky_replay::Scenario;
use sky_sim::{clock::StepClock, End, Event, Flight, Frame, PilotInput, Profile};
use std::{collections::VecDeque, time::Duration};

pub const DEMOS: [(&str, &str); 20] = [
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
    ("SOUTH SOUND", "skyarc-1,1,1640,3270,245,21590,0,137,0.293,0,1,0,1\n0,0,0,0,-,-"),
    ("COLD START", include_str!("../../fixtures/lessons/cold.csv")),
    ("WOODLAND", "skyarc-1,1,1260,2530,465,6940,0,165,0.31,0,1,0,1\n0,0,0,0,-,-"),
    ("APRON", "skyarc-1,1,1350,1110,126,6860,0,125,0.29,0,1,0,1\n0,0,0,0,X,down\n340,0,0,0,-,-"),
    ("ALPINE LAKE", "skyarc-1,1,1570,-8550,826,4850,90,134,0.345,0,1,0,1\n0,0,0,0,-,-"),
    ("GLASS RUN", "skyarc-1,1,660,2237,200,-2570,0,133,0.285,0,1,0,1\n0,0,0,0,-,-"),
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

#[cfg(feature = "apple-native")]
// Remove only the tiny pointing errors left on the two fixed-step frames.
// Keep the original transport history, its horizon-recovery decision and
// the original slerp hemisphere, even on a nearly antiparallel step.
fn display_track(raw: [Quat; 2], a: Quat, b: Quat, t: f32) -> Quat {
    let residual = |track: Quat, body: Quat| {
        let from = track * Vec3::NEG_Z;
        let to = body * Vec3::NEG_Z;
        let d = from.dot(to);
        // Allow f32 roundoff around the much smaller glam cutoff.
        if d > 0.99999 {
            let c = from.cross(to);
            Quat::from_xyzw(c.x, c.y, c.z, 1. + d)
        } else {
            // Do not steer a deliberately offset basis toward the nose.
            Quat::IDENTITY * 2.
        }
    };
    let correction = (residual(raw[0], a) * (1. - t) + residual(raw[1], b) * t).normalize();
    (correction * raw[0].slerp(raw[1], t)).normalize()
}

// Integrate at the fixed 120 Hz flight rate. Work in the aircraft frame so
// rolls, inverted flight and vertical loops never encounter a horizon clamp.
fn follow_body(previous: Quat, body: Quat) -> Quat {
    let error = body.conjugate() * previous;
    let residual = if error.w < 0. { -error } else { error }.to_scaled_axis();
    let lag = residual * (-1.0_f32 / (120. * 0.045)).exp();
    (body * Quat::from_scaled_axis(lag.clamp_length_max(8.5_f32.to_radians()))).normalize()
}

// Animation follows player travel, independent of autopilot counter-trim.
// A full pitch command moves the pair together; roll moves them oppositely.
fn surface_angles([pitch, roll]: [f32; 2], trim: [f32; 2]) -> [f32; 2] {
    let limit = 25f32.to_radians();
    let weight = pitch.abs().max(roll.abs()).min(1.);
    std::array::from_fn(|i| {
        let mixed = [roll - pitch, -roll - pitch][i];
        (mixed * limit + trim[i] * (1.-weight).powi(3)).clamp(-limit, limit)
    })
}

#[test]
fn surface_animation_has_full_authority_and_bounded_mix() {
    let limit = 25f32.to_radians();
    for s in [-1., 1.] {
        assert_eq!(surface_angles([s,0.], [0.1;2]), [-s*limit;2]);
        assert_eq!(surface_angles([0.,s], [0.1;2]), [s*limit,-s*limit]);
        assert_eq!(surface_angles([s,s], [0.1;2]), [0.,-s*limit]);
    }
}

pub struct Session {
    quad: Option<quad::Quad>,
    visual_stick: [[f32; 2]; 2],
    #[cfg(any(all(feature = "apple-native", any(test, feature = "moire-dev"), target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab"))))]
    puppet: bool,
    chase: [Quat; 2],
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
    pub weather: u8,
    pub rays: bool,
    pub visibility: u8,
    #[cfg(feature = "apple-native")]
    pub panel: crate::panel::Panel,
    pub cloud_drift: [f32; 2],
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
        Self::for_jet(demo, live, mode, false)
    }
    pub fn for_jet(demo: usize, live: bool, mode: Profile, arc49: bool) -> Self {
        assert!(!arc49 || cfg!(any()));
        Self::create(demo, live, mode, None, arc49)
    }
    pub fn is_arc49(&self) -> bool {
        self.flight.arc49()
    }
    fn create(demo: usize, live: bool, mode: Profile, quad: Option<quad::Quad>, arc49: bool) -> Self {
        // The native landing lesson keeps the Web approach start, then
        // adds braking. P always restarts the unmodified recording.
        let source = if demo == 2 && mode != Profile::Legacy && !live {
            include_str!("../../fixtures/lessons/rollout.csv")
        } else {
            DEMOS[demo].1
        };
        #[cfg(target_os = "macos")]
        let source = if live && demo == 0 {
            crate::studio::launch().unwrap_or(source)
        } else {
            source
        };
        let scenario = Scenario::parse(source).unwrap();
        let mut flight = scenario.spawn().unwrap();
        flight.set_arc49(arc49);
        flight.set_profile(mode);
        // Recordings still end when the landing is complete.
        flight.set_interactive(live);
        let drone = quad.is_some();
        let mut s = Self {
            quad,
            weather: 0,
            rays: true,
            visibility: 0,
            #[cfg(feature = "apple-native")]
            panel: Default::default(),
            cloud_drift: [0.; 2],
            pulse: Default::default(),
            mist: VecDeque::with_capacity(if drone { 0 } else { 304 }),
            frames: VecDeque::with_capacity(if drone { 2 } else { 304 }),
            demo,
            live,
            paused: false,
            stop_at_end: false,
            clock: StepClock::default(),
            blend: 1.,
            wheel: 0.,
            throttle_target: None,
            flight,
            visual_stick: [[0.; 2]; 2],
            #[cfg(any(all(feature = "apple-native", any(test, feature = "moire-dev"), target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab"))))]
            puppet: false,
            chase: [Quat::IDENTITY; 2],
            tracking: [Quat::from_rotation_y(-scenario.start.launch.heading_deg.to_radians()); 2],
            scenario,
            events: VecDeque::new(),
        };
        s.tick(Default::default());
        s
    }
    /// Fog distance in metres. Zero preserves the weather-driven default.
    pub fn visibility_m(&self) -> f32 {
        [0., 16000., 8000., 3500.][self.visibility.min(3) as usize]
    }
    pub fn set_weather(&mut self, level: u8) {
        self.weather = level.min(2);
        self.flight.set_weather(self.weather);
    }
    pub fn wind(&self) -> [f32; 3] {
        self.flight.wind()
    }
    pub fn reload(&mut self, mut other: Self) {
        other.set_weather(self.weather);
        other.rays = self.rays;
        other.visibility = self.visibility;
        #[cfg(feature = "apple-native")]
        {
            other.panel = self.panel;
        }
        *self = other;
    }
    pub fn stations(&self) -> &'static [u8] {
        match self.demo {
            14 => &[8, 11, 12, 20],
            13 => &[
                9, 15, 25, 26, 27, 28, 29, 30, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44,
                45, 48, 49, 50, 51, 67, 66, 70, 71, 72, 73, 74, 77, 78, 79, 80, 82, 83, 84,
            ],
            15 => &[14],
            17 | 1 | 2 => &[10, 13, 62, 63, 68, 69, 75, 76, 81],
            18 => &[
                18, 19, 21, 22, 23, 24, 46, 47, 52, 53, 54, 55, 56, 57, 58, 59,
            ],
            _ => &[],
        }
    }
    pub fn station(&self, current: u8) -> u8 {
        let list = self.stations();
        list.iter().position(|c| *c == current).map_or_else(
            || list.first().copied().unwrap_or(0),
            |i| list.get(i + 1).copied().unwrap_or(0),
        )
    }
    pub fn profile(&self) -> Profile {
        self.flight.profile()
    }
    pub fn switch_handling(&mut self) {
        if self.crashed() {
            return;
        }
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
    /// Ended by an accident or by leaving the map. Only a reset continues.
    pub fn crashed(&self) -> bool {
        !matches!(self.cur().end, End::Flying | End::Landed)
    }
    /// Stopped on the wheels and holding position, still under control.
    pub fn parked(&self) -> bool {
        !self.is_quad() && self.flight.parked()
    }
    pub fn toggle_gear(&mut self) {
        self.control(if self.cur().extra[12] > 0.5 {
            Event::GearUp
        } else {
            Event::GearDown
        });
    }
    pub fn control(&mut self, event: Event) {
        // A crashed recording stays a recording, so it still loops or resets.
        if self.crashed() {
            return;
        }
        if !self.live {
            self.flight.set_profile(Profile::Arcade);
            self.live = true;
            self.flight.set_interactive(true);
            // Taking over a recording that has just stopped on the runway.
            if let Some(f) = self.frames.back_mut().filter(|f| f.end == End::Landed) {
                f.end = End::Flying;
                f.extra[19] = f64::from(End::Flying as u8);
            }
        }
        if event != Event::None {
            self.events.push_back(event)
        }
    }
    pub fn tick(&mut self, input: PilotInput) {
        self.step_frame(input, |_| {});
    }
    // The recorded tour supplies the aircraft state, including the control surfaces.
    #[cfg(any(all(feature = "apple-native", any(test, feature = "moire-dev"), target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab"))))]
    pub(crate) fn puppet(&mut self) {
        self.puppet = true;
    }
    #[cfg(any(all(feature = "apple-native", test, target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab"))))]
    pub(crate) fn show_stick(&mut self, stick: [f32; 2]) {
        self.visual_stick = [stick; 2];
    }
    // Only the opt-in flight survey overrides the rendered trajectory. Run
    // the normal fixed-step integrator, and apply the pose before recording
    // chase, vapour and frame history. No changes to the simulation state.
    #[cfg(feature = "apple-native")]
    pub(crate) fn scripted(&mut self, ticks: u32, mut pose: impl FnMut(&mut Frame)) {
        while self.cur().tick < ticks && !self.finished() {
            self.step_frame(Default::default(), &mut pose);
        }
        self.blend = 1.;
    }
    fn step_frame(&mut self, mut input: PilotInput, render_pose: impl FnOnce(&mut Frame)) {
        if let Some(drone) = &mut self.quad {
            let tick = self.frames.back().map_or(1, |f| f.tick+1);
            let (frame, heading) = drone.step(input, tick);
            self.tracking = if self.frames.is_empty() { [heading;2] } else { [self.tracking[1],heading] };
            if self.frames.len() == 2 { self.frames.pop_front(); }
            self.frames.push_back(frame);
            let [wx, _, wz] = self.wind();
            self.cloud_drift[0] += wx / 120.;
            self.cloud_drift[1] += wz / 120.;
            return;
        }
        let index = self.frames.back().map_or(0, |f| f.tick as usize);
        if !self.live {
            input = self.scenario.inputs[index]
        } else {
            input.event = self.events.pop_front().unwrap_or_default();
            if let (Some(target), Some(f)) = (self.throttle_target, self.frames.back()) {
                input.throttle_rate = ((target - f.extra[0]) * 120.).clamp(-2.4, 2.4);
            }
        }
        self.visual_stick[0] = self.visual_stick[1];
        for (axis, value) in self.visual_stick[1].iter_mut().enumerate() {
            let goal = (input.axes[axis] as f32 + input.keys[axis] as f32).clamp(-1.,1.);
            *value += (goal - *value).clamp(-0.085,0.085);
        }
        #[cfg(not(any(all(feature = "apple-native", any(test, feature = "moire-dev"), target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab")))))]
        let mut f = self.flight.step(input).expect("flight integration");
        #[cfg(any(all(feature = "apple-native", any(test, feature = "moire-dev"), target_os = "macos"),
        all(target_os = "ios", feature = "a1-flight", not(feature = "jitter-lab"))))]
        let mut f = if self.puppet {
            // Keep fixed-step camera and vapour history without flying a hidden jet.
            let mut frame = *self.cur();
            frame.tick += 1;
            frame
        } else {
            self.flight.step(input).expect("flight integration")
        };
        render_pose(&mut f);
        if f.state[27] > 0.5 && !self.flight.parked() {
            self.wheel += f.extra[6] as f32 / 120.;
        }
        if self.frames.len() == 301 {
            self.frames.pop_front();
            self.mist.pop_front();
        }
        let body = attitude(&f);
        self.chase = if self.frames.is_empty() {
            [body; 2]
        } else {
            [self.chase[1], follow_body(self.chase[1], body)]
        };
        let next = transport(self.tracking[1], body * Vec3::NEG_Z);
        self.tracking = if self.frames.is_empty() {
            [next, next]
        } else {
            [self.tracking[1], next]
        };
        let [wx, _, wz] = self.wind();
        self.cloud_drift[0] += wx / 120.;
        self.cloud_drift[1] += wz / 120.;
        self.mist.push_back(self.pulse.step(&f, self.weather));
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
                self.reload(Self::for_jet(self.demo, false, self.profile(), self.is_arc49()));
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
        if self.is_quad() { return; }
        if self.cur().tick > tick {
            self.reload(Self::for_jet(self.demo, false, self.profile(), self.is_arc49()))
        }
        while self.cur().tick < tick && !self.finished() {
            self.tick(Default::default());
        }
        self.blend = 1.;
    }
    // The chase camera follows the direction of travel. Near standstill that
    // direction is only suspension motion, so ease to the nose instead.
    fn travel(&self, v: Vec3, q: Quat) -> Vec3 {
        let speed = v.length();
        if !self.flight.interactive() || self.cur().state[27] < 0.5 || speed >= 6. {
            return v;
        }
        let k = ((speed - 0.5) / 5.5).clamp(0., 1.);
        (q * Vec3::NEG_Z * speed).lerp(v, k * k * (3. - 2. * k))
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
        let mut p = point(a).lerp(point(b), t);
        if self.parked() {
            // A weighted sum of two equal map coordinates can still move
            // one float ULP as the frame fraction changes. Keep suspension
            // travel continuous, but take both fixed axes from the stop.
            let stop = point(b);
            p.x = stop.x;
            p.z = stop.z;
        }
        let [previous, current] = self.visual_stick;
        let stick = std::array::from_fn(|i| previous[i] + t * (current[i]-previous[i]));
        Sample {
            quad: self.is_quad(),
            arc49: self.is_arc49(),
            chase: self.chase[0].slerp(self.chase[1], t).normalize(),
            track: self.tracking[0].slerp(self.tracking[1], t).normalize(),
            p,
            q,
            v: self.travel(velocity(a).lerp(velocity(b), t), q),
            time: (a.tick as f32 + (b.tick - a.tick) as f32 * t) / 120.,
            tail: surface_angles(stick, [mix(39), mix(40)]),
            flap: surface_angles(stick, [0.;2]),
            act: [mix(23), mix(24), mix(25), mix(13)],
            power: [velocity(b).length(), mix(14), mix(15), b.extra[7] as f32],
            wheel: [mix(28), mix(29), mix(30), self.wheel],
        }
    }
}

#[cfg(feature = "apple-native")]
impl Session {
    /// Sample once for the initial chase view. Return the untouched pose and
    /// camera from this same session, tick and blend, including on rewind.
    pub(crate) fn arc07_initial_camera(
        &self,
        orbit: glam::Vec2,
        aspect: f32,
        h329: bool,
        interpolate_agl: bool,
    ) -> (Sample, (Vec3, Mat4)) {
        let sample = self.sample();
        if (!h329 && !interpolate_agl) || !self.live || sample.quad || sample.arc49 {
            return (sample, sample.camera_at(0, orbit.x, orbit.y, aspect));
        }
        let b = self.cur();
        let a = &self.frames[self.frames.len().saturating_sub(2)];
        let t = self.blend;
        let mut camera = sample;
        if h329 {
            camera.track = display_track(self.tracking, attitude(a), attitude(b), t);
        }
        // This copy never leaves the camera. Use the same phase as the
        // fuselage and gear, preserving exact current-step samples at t=1.
        if interpolate_agl && t < 1. {
            camera.power[3] = (a.extra[7] + f64::from(t) * (b.extra[7] - a.extra[7])) as f32;
        }
        (sample, camera.camera_at(0, orbit.x, orbit.y, aspect))
    }
}

#[derive(Clone, Copy)]
pub struct Sample {
    pub arc49: bool,
    quad: bool,
    track: Quat,
    chase: Quat,
    pub p: Vec3,
    pub q: Quat,
    pub v: Vec3,
    pub time: f32,
    pub tail: [f32; 2],
    pub flap: [f32; 2],
    pub act: [f32; 4],
    pub power: [f32; 4],
    pub wheel: [f32; 4],
}
impl Sample {
    /// The mesh pivot is measured from the fuselage datum. Sim and Arcade
    /// raise the extended nose mount by 18 cm (sky_aero::Aircraft::handling).
    /// Match the interpolated visual hub to the ground at the drawn wheel,
    /// not the previous physics tick's compression at the dynamics probe.
    /// Keep the original compression for the cockpit and replay channels.
    pub(crate) fn visual_gear(&self, session: Option<&Session>) -> [f32; 4] {
        let mut gear = self.wheel;
        if self.quad || self.act[3] <= 0.9 ||
            !session.is_some_and(|s| s.profile() != Profile::Legacy) {
            return gear;
        }
        let extension = ((self.act[3] - 0.9) / 0.085).clamp(0., 1.);
        gear[0] += 0.18 * extension * extension * (3. - 2. * extension);
        let up = self.q * Vec3::Y;
        if self.act[3] < 0.985 || self.power[3] > 5. || up.y < 0.9
            || !sky_world::airfield_reserve(self.p.x, self.p.z) {
            return gear;
        }
        let axle = self.q * Vec3::X;
        let vertical_radius = (1. - axle.y * axle.y).sqrt();
        // The visual struts follow the imported hubs. The flight solver is unchanged.
        let hubs = [
            (0., -1.80, -5.13, 0.30, 0.18),
            (-2.17, -1.60, 1.02, 0.40, 0.),
            (2.17, -1.60, 1.02, 0.40, 0.),
        ];
        for (i, (x, y, z, radius, free)) in hubs.into_iter().enumerate() {
            let hub = self.p + self.q * Vec3::new(x, y, z);
            let ground = sky_world::relief::surface(hub.x.into(), hub.z.into()) as f32;
            let stroke = (ground + radius * vertical_radius - hub.y) / up.y;
            // Bound the adjustment to normal oleo travel. A terrain step
            // under an airborne aircraft must never retract the gear.
            let weight = ((0.14 - (stroke - gear[i]).abs()) / 0.04).clamp(0., 1.);
            gear[i] += (stroke.max(free) - gear[i]) * weight * weight * (3. - 2. * weight);
        }
        gear
    }

    pub(crate) fn map(p:Vec3,time:f32)->Self{
        Self{p,time,quad:false,arc49:false,track:Quat::IDENTITY,chase:Quat::IDENTITY,q:Quat::IDENTITY,v:Vec3::ZERO,tail:[0.;2],flap:[0.;2],act:[0.;4],power:[0.;4],wheel:[0.;4]}
    }
    // A fixed lookout must not lose its forest as the aircraft flies away.
    pub(crate) fn streaming_focus(&self, camera: u8, eye: Vec3) -> (Vec3, Vec3) {
        if camera >= 8 {
            (self.p + eye, Vec3::ZERO)
        } else {
            (self.p, self.v)
        }
    }
    pub fn camera(&self, view: u8, orbit: f32, aspect: f32) -> (Vec3, Mat4) {
        self.camera_at(view, orbit, 0., aspect)
    }
    pub fn camera_at(&self, view: u8, orbit: f32, elevation: f32, aspect: f32) -> (Vec3, Mat4) {
        if self.quad { return self.quad_camera(view,orbit,elevation,aspect); }
        // Survey the exact streamed scene with the same depth, shaders and weather.
        let station = match view {
            77 => Some(([490., 495., -1360.], [1040., 5., -1800.], 57.)),
            78 => Some(([935., 280., -2290.], [1223., 20., -2546.], 57.)),
            79 => Some(([1880., 855., -2110.], [2370., 70., -3120.], 64.)),
            80 => Some(([4300., 1650., 4030.], [6900., 530., 1770.], 65.)),
            81 => Some(([560., 1770., 10950.], [-3220., 460., 13658.], 58.)),
            83 => Some(([96., 856., -2610.], [75., 6., -1875.], 65.)),
            84 => Some(([-276., 118., -2420.], [-95., 6., -2185.], 54.)),
            82 => Some(([3440., 1250., -12100.], [1938., 0., -15183.], 64.)),
            75 => Some(([1202., 112., 8620.], [1158., 24., 8100.], 41.)),
            76 => Some(([-4950., 2590., 9840.], [1010.,24.,6200.], 30.)),
            68 => Some(([1165.,177.,7420.], [1396.,34.,7180.], 50.)),
            69 => Some(([1290.,61.,7278.], [1365.,31.,7232.], 44.)),
            72 => Some(([2325., 35., -3192.], [2355., 23., -3188.], 43.)),
            73 => Some(([2247., 157., -3093.], [2178., 32., -3142.], 58.)),
            74 => Some(([2511., 74., -3211.], [2462., 25., -3302.], 53.)),
            71 => Some(([2490., 445., -3050.], [2390., 23., -3220.], 58.)),
            70 => Some(([2110.,478.,-1430.], [2220.,514.,-3010.], 62.)),
            66 => Some(([1383.,176.,-1997.],[1408.,28.,-1917.],52.)),
            67 => Some(([1288.,65.,-2072.],[1316.,31.,-2112.],48.)),
            65 => {
                let h = sky_world::relief::surface(1226.33, -2130.14) as f32;
                Some(([1278.,h+64.,-2076.], [1234.,h+2.,-2120.], 54.))
            }
            64 => {
                let h = sky_world::relief::surface(1226.33, -2130.14) as f32;
                Some(([1234.,h+23.,-2100.], [1223.,h+3.,-2122.], 54.))
            }
            62 => Some(([-1450., 2080., 4890.], [1010.,24.,6090.], 49.)),
            63 => Some(([1090.,349.,7630.], [650.,24.,7250.], 49.)),
            61 => Some(([3690., 12., 21583.], [3695., -1., 21575.], 51.)),
            60 => Some(([3670., 92., 21545.], [3820., 4., 21570.], 49.)),
            52 => Some(([5340., 1240., -6640.], [5070., 1100., -7345.], 56.)),
            53 => Some(([4980., 1250., -520.], [5280., 350., -1860.], 53.)),
            54 => Some(([5850., 735., -3540.], [5637., 590., -4207.], 43.)),
            55 => Some(([8490., 1220., -3910.], [9048., 1040., -4722.], 43.)),
            58 => Some(([6410., 1170., -1500.], [7070., 710., -2490.], 49.)),
            59 => Some(([5350., 1340., -4070.], [5620., 685., -5000.], 52.)),
            56 => Some(([5710., 3150., 1420.], [7270., 775., -2096.], 60.)),
            57 => Some(([-14500., 1615., 3880.], [-12600., 980., -1980.], 52.)),
            41 => Some(([2175., 128., -2397.], [2080., 63., -2580.], 51.)),
            42 => Some(([2470., 132., -2394.], [2560., 66., -2530.], 48.)),
            43 => Some(([2299., 262., -2940.], [2321., 156., -3190.], 54.)),
            49 => Some(([2524., 37., -4399.], [2529., 28., -4426.], 44.)),
            50 => Some(([3320., 36., -2034.], [3318., 29., -2007.], 48.)),
            51 => Some(([2772., 145., -4260.], [2548., 28., -4392.], 48.)),
            48 => Some(([2355., 54., -2461.], [2306., 23., -2521.], 50.)),
            45 => Some(([2940., 171., -504.], [3055., 100., -723.], 44.)),
            46 => Some(([12068., 1052., -7424.], [12320., 894., -7312.], 52.)),
            47 => Some(([9320., 1590., -8020.], [10150., 1264., -7200.], 56.)),
            44 => Some(([2512., 310., -2229.], [2255., 187., -3070.], 39.)),
            32 => Some(([1888., 106., -2572.], [1929., 80., -2688.], 56.)),
            33 => Some(([2693., 75., -1742.], [2610., 39., -1830.], 48.)),
            34 => Some(([3170., 66., -2792.], [3127., 33., -2882.], 42.)),
            35 => Some(([2072., 78., -3983.], [2036., 43., -4100.], 42.)),
            36 => Some(([2519., 67., 3517.], [2588., 36., 3393.], 43.)),
            37 => Some(([2780., 52., -64.], [2745., 36., -158.], 41.)),
            38 => Some(([2831., 54., -69.], [2890., 22., -171.], 42.)),
            39 => Some(([3271., 47., -90.], [3224., 22., -167.], 41.)),
            40 => Some(([3511., 76., -44.], [3440., 32., -158.], 48.)),
            25 => Some(([2174., 225., -2637.], [2314., 165., -2820.], 47.)),
            26 => Some(([1942., 302., -2957.], [2060., 216., -3100.], 49.)),
            27 => Some(([1788., 235., -3065.], [1620., 165., -3224.], 52.)),
            28 => Some(([2867., 259., -2734.], [2763., 194., -2848.], 48.)),
            29 => Some(([2827., 244., -3408.], [2703., 178., -3544.], 57.)),
            30 => Some(([2010., 98., -2015.], [1934., 36., -2108.], 55.)),
            8 => Some(([2390., 365., 21104.], [3370., 16., 20544.], 36.)),
            9 => Some(([2080., 405., -1610.], [2300., 120., -3190.], 45.)),
            10 => Some(([1256., 43., 6481.], [1320., 27., 6424.], 36.)),
            11 => Some(([3190., 95., 20970.], [3040., 6., 20510.], 38.)),
            12 => Some(([2690., 1170., 22600.], [3610., 160., 19500.], 48.)),
            13 => Some(([703., 52., 6248.], [655., 26., 6151.], 44.)),
            22 => Some(([-8300.2, 851.3, 6034.3], [-8320.71, 844.33, 6014.83], 26.)),
            24 => Some(([-8250., 935., 6240.], [-8465., 838., 6376.], 36.)),
            23 => Some(([-8091., 846., 5327.], [-8123., 842., 5465.], 32.)),
            21 => Some(([-7958., 744., 4889.], [-7939., 738.9, 4909.], 35.)),
            20 => Some(([3670., 8.9, 21626.], [3701., 1.25, 21572.], 32.)),
            18 => Some(([-7988., 765., 4900.], [-7936., 746., 5006.], 40.)),
            19 => Some(([-7800., 815., 4780.], [-7936., 746., 5010.], 43.)),
            17 => Some(([2720., 38., 20601.], [3110., 2., 20522.], 27.)),
            16 => Some(([2800., 58., 20540.], [3170., 8., 20544.], 42.)),
            15 => Some(([2410., 77., -1515.], [2420., 49., -1845.], 51.)),
            14 => Some(([1220., 34., 7550.], [1160., 26., 7600.], 21.)),
            _ => None,
        };
        if let Some((pos, aim, degrees)) = station {
            let eye = Vec3::from(pos) - self.p;
            let proj =
                Mat4::perspective_infinite_reverse_rh(f32::to_radians(degrees), aspect, 0.55);
            return (
                eye,
                proj * Mat4::look_at_rh(eye, Vec3::from(aim) - self.p, Vec3::Y),
            );
        }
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
        let travel = match view {
            1 => self.chase,
            5.. => Quat::IDENTITY,
            _ => travel,
        };
        let sky = travel * Vec3::Y;
        let mut eye = travel * Quat::from_rotation_y(orbit) * offset;
        if view == 1 {
            // Orbit on a sphere in the body-following frame. The focus
            // never moves with azimuth, including at the +/- pi seam.
            let angle = (0.235 + elevation).clamp(-1.28, 1.35);
            let (sin, cos) = angle.sin_cos();
            let (x, z) = orbit.sin_cos();
            // Pull back as the planform fills the vertical field of view.
            let radius = 29. + 13. * (sin.abs() - 0.24).max(0.);
            eye = travel * (focus + Vec3::new(x * cos, sin, z * cos) * radius);
        }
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
        let floor = sky_world::relief::floor(world.x as f64, world.z as f64) as f32;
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
    fn live_controls_reach_both_animated_surfaces() {
        for (pitch, roll) in [(1., 0.), (-1., 0.), (0., 1.), (0., -1.)] {
            let mut session = Session::new(0, true);
            for _ in 0..15 {
                let mut input = PilotInput::default();
                input.axes[0] = pitch;
                input.axes[1] = roll;
                session.tick(input);
            }
            let sample = session.sample();
            let limit = 25f32.to_radians();
            let expected = [(roll - pitch) as f32 * limit, (-roll - pitch) as f32 * limit];
            assert_eq!(sample.tail, expected);
            assert_eq!(sample.flap, expected);
        }
    }
    #[test]
    fn follow_through_rolls_and_loops() {
        let mut s = Session::new(13, false).sample();
        s.p.y = 8000.;
        for axis in [Vec3::NEG_Z, Vec3::X, Vec3::Y, Vec3::ONE.normalize()] {
            s.chase = Quat::IDENTITY;
            for tick in 0..=420 {
                let body = Quat::from_axis_angle(axis, (tick.min(360) as f32 * 2.).to_radians());
                s.q = if tick % 2 == 0 { body } else { -body };
                s.chase = follow_body(s.chase, s.q);
                assert!(s.chase.angle_between(body).abs() < 8.51_f32.to_radians());
                let (eye, vp) = s.camera(1, 0., 1.42);
                assert!(vp.is_finite() && eye.is_finite());
                let right = vp.project_point3(body * Vec3::X) - vp.project_point3(-body * Vec3::X);
                let bank = right.y.atan2(right.x * 1.42);
                assert!(bank.abs() < 10_f32.to_radians());
                if tick == 420 {
                    assert!(bank.abs() < 0.001);
                }
            }
        }
    }
    #[test]
    fn orbit_is_periodic() {
        let sample = Session::new(13, false).sample();
        for tilt in [-0.65, 0., 0.8] {
            let at = |a| sample.camera_at(1, a, tilt, 1.4);
            let (origin, _) = at(0.);
            let mut prev = origin;
            for degree in 1..=720 {
                let (eye, vp) = at((degree as f32).to_radians());
                assert!(eye.is_finite() && vp.is_finite());
                assert!(eye.distance(prev) < 0.6);
                if degree % 360 == 0 {
                    assert!(eye.distance(origin) < 0.001);
                }
                if degree % 360 == 180 {
                    assert!(eye.distance(origin) > 25.);
                }
                prev = eye;
            }
        }
    }
    #[test]
    fn station_views_and_squalls_survive_rewind() {
        for index in [1, 2, 13, 14, 15, 16, 17, 18] {
            let mut sim = Session::new(index, false);
            sim.set_weather(2);
            sim.rays = false;
            sim.visibility = 3;
            sim.seek(930);
            let pose = sim.cur().state;
            let sky = sim.cloud_drift;
            let mut v = sim.station(0);
            let mut visited = std::collections::BTreeSet::new();
            while v != 0 {
                assert!(visited.insert(v));
                let (eye, mat) = sim.sample().camera(v, 0., 16. / 9.);
                assert!(eye.is_finite() && mat.is_finite() && eye.length() > 1.);
                v = sim.station(v);
            }
            sim.seek(30);
            sim.seek(930);
            assert_eq!(sim.weather, 2);
            assert!(!sim.rays);
            assert_eq!(sim.visibility_m(), 3500.);
            assert_eq!(pose, sim.cur().state);
            assert_eq!(sky, sim.cloud_drift);
        }
    }
    #[test]
    fn stationary_views_stream_the_same_land_as_the_aircraft_moves() {
        let mut s = Session::new(14, false).sample();
        let (eye, _) = s.camera(8, 0., 1.);
        let station = s.streaming_focus(8, eye);
        assert_eq!(station.1, Vec3::ZERO);
        s.p += Vec3::X * 9000.;
        let (eye, _) = s.camera(8, 0., 1.);
        assert!(s.streaming_focus(8, eye).0.distance(station.0) < 0.01);
        assert_eq!(s.streaming_focus(3, eye), (s.p, s.v));
    }
    #[cfg(feature = "apple-native")]
    #[test]
    fn initial_camera_tracks_small_turns_through_a_stop() {
        for axis in [Vec3::X, Vec3::Y] {
            let mut body = Quat::IDENTITY;
            let mut raw = Quat::IDENTITY;
            for k in 1..=1260 {
                let angle = (k.min(1204) as f32 * 0.005).to_radians();
                let q = Quat::from_axis_angle(axis, angle).normalize();
                let next = transport(raw, q * Vec3::NEG_Z);
                for t in [0., 0.25, 0.5, 0.75, 1.] {
                    let sample = display_track([raw, next], body, -q, t);
                    let front = body.slerp(q, t).normalize() * Vec3::NEG_Z;
                    assert!(sample.is_normalized());
                    assert!((sample * Vec3::NEG_Z).distance(front) < 2e-6);
                }
                raw = next;
                body = q;
            }
        }
    }

    #[cfg(feature = "apple-native")]
    #[test]
    fn initial_camera_keeps_the_raw_half_turn_path() {
        let a = Quat::from_rotation_x(0.02_f32.to_radians());
        let b = Quat::from_rotation_x(std::f32::consts::PI);
        let first = transport(Quat::IDENTITY, a * Vec3::NEG_Z);
        let last = transport(first, b * Vec3::NEG_Z);
        for t in [0., 0.25, 0.5, 0.75, 1.] {
            let original = first.slerp(last, t).normalize();
            let sample = display_track([first, last], a, b, t);
            for axis in [Vec3::NEG_Z, Vec3::Y] {
                assert!((original * axis).distance(sample * axis) < 0.002);
            }
        }
    }

    #[cfg(feature = "apple-native")]
    #[test]
    fn initial_camera_agl_is_local_to_the_camera_and_independent_of_tracking() {
        let mut s = Session::new(0, true);
        let orbit = glam::Vec2::new(0.03, 0.01);
        let f = s.sample();
        assert_eq!(s.arc07_initial_camera(orbit, 1.42, false, true).1,
            f.camera_at(0, orbit.x, orbit.y, 1.42));
        s.tick(Default::default());
        s.frames[0].extra[7] = 18.;
        s.frames[1].extra[7] = 41.;
        for t in [0., 0.25, 0.5, 0.75, 1.] {
            s.blend = t;
            let f = s.sample();
            let gear = f.visual_gear(Some(&s));
            for h in [false, true] {
                for agl in [false, true] {
                    let mut expected = f;
                    if h {
                        expected.track = display_track(s.tracking,
                            attitude(&s.frames[0]), attitude(&s.frames[1]), t);
                    }
                    if agl {
                        expected.power[3] = 18. + 23. * t;
                    }
                    assert_eq!(s.arc07_initial_camera(orbit, 1.42, h, agl).1,
                        expected.camera_at(0, orbit.x, orbit.y, 1.42));
                    assert_eq!(s.sample().power[3], 41.);
                    assert_eq!(s.sample().visual_gear(Some(&s)), gear);
                }
            }
        }
        let replay = Session::new(0, false);
        let f = replay.sample();
        assert_eq!(replay.arc07_initial_camera(orbit, 1.42, true, true).1,
            f.camera_at(0, orbit.x, orbit.y, 1.42));
    }

    #[cfg(feature = "apple-native")]
    #[test]
    fn initial_camera_pairs_pose_and_view_even_when_the_time_repeats() {
        let orbit = glam::Vec2::ZERO;
        let mut s = Session::new(0, true);
        s.tick(Default::default());
        s.frames[1].extra[7] = 18.;
        s.blend = 1.;
        let old = s.sample();
        s.tick(Default::default());
        s.frames[2].extra[7] = 41.;
        s.blend = 0.;
        let (pose, view) = s.arc07_initial_camera(orbit, 1.42, false, true);
        // The prior right end and current left end share a time, but only
        // the new pose carries the current tick's non-interpolated AGL.
        assert_eq!(old.time, pose.time);
        assert_eq!(old.power[3], 18.);
        assert_eq!(pose.power[3], 41.);
        assert_eq!(pose.power, s.sample().power);
        let mut expected = pose;
        expected.power[3] = 18.;
        assert_eq!(view, expected.camera_at(0, 0., 0., 1.42));
        assert_ne!(view.0, pose.camera_at(0, 0., 0., 1.42).0);
    }

    #[cfg(feature = "apple-native")]
    #[test]
    fn initial_camera_retains_the_recovery_history() {
        let mut s = Session::new(11, true);
        let mut previous = s.tracking[1];
        for k in 1..=4320 {
            let axes = match k {
                1..=802 | 907..=1368 => [1., 0., 0.],
                803..=906 => [0., 1., 0.],
                _ => [0.; 3],
            };
            s.tick(PilotInput { axes, ..Default::default() });
            let next = transport(previous, attitude(s.cur()) * Vec3::NEG_Z);
            let (f, (eye, vp)) = s.arc07_initial_camera(glam::Vec2::ZERO, 1.42, true, true);
            assert!(eye.is_finite() && vp.is_finite());
            assert_eq!(s.tracking, [previous, next]);
            assert_eq!(s.sample().track, f.track);
            previous = next;
        }
    }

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
            let reference = s
                .scenario
                .simulate()
                .unwrap_or_else(|e| panic!("{name}: {e}"));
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
    fn land(s: &mut Session) {
        for i in 0..120 * 60 {
            s.tick(PilotInput {
                throttle_rate: if i >= 470 { -0.45 } else { 0. },
                wheel_brake: i >= 470,
                air_brake: i >= 470,
                ..Default::default()
            });
            assert!(!s.finished(), "tick {} {:?}", s.cur().tick, s.cur().end);
            if s.parked() {
                return;
            }
        }
        panic!("the aircraft never stopped");
    }
    #[test]
    fn a_live_landing_stays_under_control_and_departs_again() {
        for mode in [Profile::Arcade, Profile::Sim] {
            let mut s = Session::with_profile(2, true, mode);
            land(&mut s);
            let (at, wheel, tick) = (s.sample().p, s.wheel, s.cur().tick);
            let mut eye = None;
            for i in 0..60 * 30 {
                s.update(Duration::from_nanos(16_666_667), Default::default());
                assert!(!s.paused && !s.finished() && s.parked());
                let sample = s.sample();
                assert_eq!((sample.p.x, sample.p.z, s.wheel), (at.x, at.z, wheel));
                // The chase view must not hunt after the suspension settles.
                let view = sample.camera(0, 0., 1.6).0;
                if i > 300 {
                    if let Some(last) = eye {
                        assert!(view.distance(last) < 0.01, "{mode:?} {i}");
                    }
                }
                eye = Some(view);
            }
            assert!(s.cur().tick >= tick + 3598);
            // The same slider path as the touch client.
            s.throttle_target = Some(1.2);
            let mut airborne = false;
            for _ in 0..120 * 40 {
                let f = s.cur();
                let pull = f.extra[6] > 85. && f.extra[9] < 0.14;
                s.tick(PilotInput {
                    keys: [i8::from(pull), 0, 0],
                    ..Default::default()
                });
                assert!(!s.finished(), "{mode:?} {:?}", s.cur().end);
                if s.cur().extra[7] > 30. {
                    airborne = true;
                    break;
                }
            }
            assert!(airborne && !s.parked(), "{mode:?}");
        }
    }
    #[test]
    fn recorded_landing_ends_loops_and_can_be_taken_over() {
        let mut s = Session::with_profile(2, false, Profile::Arcade);
        s.seek(3500);
        assert!(s.finished() && !s.live && s.cur().end == End::Landed);
        s.update(Duration::from_nanos(8_333_334), Default::default());
        assert_eq!(s.cur().tick, 1);
        s.stop_at_end = true;
        s.seek(3500);
        s.update(Duration::from_nanos(8_333_334), Default::default());
        assert!(s.paused && s.finished());
        let tick = s.cur().tick;
        s.stop_at_end = false;
        s.paused = false;
        s.control(Event::None);
        assert!(s.live && !s.finished());
        for _ in 0..600 {
            s.tick(Default::default());
        }
        assert!(s.parked() && !s.finished() && s.cur().tick == tick + 600);
    }
    #[test]
    fn a_crashed_recording_cannot_be_taken_over() {
        let mut s = Session::new(6, false);
        s.stop_at_end = true;
        s.seek(1157);
        assert!(s.crashed() && s.cur().end == End::Water);
        let before = s.cur().channels();
        s.control(Event::None);
        s.control(Event::ToggleBoost);
        s.toggle_gear();
        s.switch_handling();
        assert!(!s.live && s.finished() && s.events.is_empty());
        assert_eq!(s.profile(), Profile::Legacy);
        assert_eq!(s.cur().channels(), before);
        // The recording still loops afterwards.
        s.stop_at_end = false;
        s.update(Duration::from_nanos(8_333_334), Default::default());
        assert!(!s.live && s.cur().tick == 1);
        s.control(Event::None);
        assert!(s.live && !s.crashed());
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

#[cfg(all(test, feature = "apple-native", target_os = "macos"))]
include!("../../bench/render024/roll.rs");

#[cfg(all(test, any()))]
#[test]
fn airframe_is_local_to_one_flight_and_survives_rewind() {
    let mut alt = Session::for_jet(0, false, Profile::Legacy, true);
    let mut stock = Session::new(0, false);
    for tick in [12, 3, 25] {
        alt.seek(tick);
        stock.seek(tick);
        assert!(alt.is_arc49() && alt.sample().arc49);
        assert!(!stock.is_arc49() && !stock.sample().arc49);
        assert_eq!(stock.cur().state, alt.cur().state);
    }
    alt.reload(Session::quadcopter(0));
    assert!(alt.is_quad() && !alt.sample().arc49);
    alt.reload(Session::new(10, true));
    assert!(!alt.is_quad() && !alt.is_arc49());
}
