//! A fixed-step simulation with no browser, platform or GPU dependencies.
#![forbid(unsafe_code)]
pub mod broken;
pub mod ordnance;
mod assist;
#[cfg(test)]
mod brake_tests;
pub mod clock;
mod field;
#[cfg(test)]
mod landing_tests;
mod input;
mod parking;
pub mod sea;
mod weather;
use assist::{length, smooth, unit, Quat, Turn, Vec3};
pub use input::{Event, PilotInput};
use input::{Keyboard, Throttle};
pub use sky_aero::{Aerodynamics, Launch, Profile, Snapshot, DT, HZ, LIVE_NET_THRUST_GAIN};
use sky_aero::{Aircraft, Command, Result};

pub const FUEL: [f32; 3] = [0.25, 4500. / 8200., 1.];
pub const WIDTH: usize = 96;
#[derive(Clone, Copy)]
pub struct Start {
    pub launch: Launch,
    pub lever: f64,
    pub assisted: bool,
    pub approach: bool,
}
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum End {
    Flying = 0,
    Water = 1,
    Outside = 2,
    Ground = 3,
    HardLanding = 4,
    Landed = 5,
}
#[derive(Clone, Copy)]
pub struct Frame {
    pub tick: u32,
    // Not part of the frozen 96-channel replay ABI.
    pub side_g: f64,
    pub state: Snapshot,
    pub extra: [f64; 20],
    pub end: End,
}
impl Frame {
    pub fn channels(&self) -> [f64; WIDTH] {
        std::array::from_fn(|i| {
            if i < 76 {
                self.state[i] as f64
            } else {
                self.extra[i - 76]
            }
        })
    }
}
fn velocities(s: &Snapshot) -> Vec3 {
    [s[3] as f64, s[4] as f64, s[5] as f64]
}
fn orientation(s: &Snapshot) -> Quat {
    unit(std::array::from_fn(|i| s[9 + i] as f64))
}
fn flag(v: bool) -> f64 {
    u8::from(v).into()
}

pub struct Flight {
    plane: Aircraft,
    state: Snapshot,
    tick: u32,
    mode: Profile,
    assisted: bool,
    sas: bool,
    gear: bool,
    gear_auto: bool,
    grounded: bool,
    hold: bool,
    lever: Throttle,
    keys: Keyboard,
    fast_stick: [f64; 2],
    turn: Turn,
    bank: f64,
    heading: f64,
    end: End,
    touchdown: bool,
    rollout: f64,
    air_time: f64,
    took_off: bool,
    interactive: bool,
    parking: parking::Parking,
    weather: weather::Weather,
    aero: Aerodynamics,
}
impl Flight {
    pub fn new(start: Start) -> Result<Self> {
        let l = start.launch;
        if !(0.0..=1.2).contains(&start.lever) {
            return Err("invalid throttle");
        }
        let mut plane = Aircraft::with_ground(l, Some(sky_world::query))?;
        let mut state = plane.snapshot()?;
        if start.approach {
            state[4] = -2.6;
            // Pitch the launch heading up by 2.2°. Heading 0 keeps the
            // original replay values bit for bit, including signed zeros.
            let (y, w) = (f64::from(state[10]), f64::from(state[12]));
            if y == 0. {
                state[9] = 0.019_f64.sin() as f32;
                state[12] = 0.019_f64.cos() as f32;
            } else {
                let (s, c) = 0.019_f64.sin_cos();
                state[9..13].copy_from_slice(&[w * s, y * c, -y * s, w * c].map(|v| v as f32));
            }
            state[13] = 1.;
            state[14] = 0.155;
            plane.set_body(&state)?;
        }
        let mut lever = Throttle::default();
        lever.set(start.lever);
        Ok(Self {
            plane,
            state,
            tick: 0,
            mode: Profile::Legacy,
            assisted: start.assisted,
            sas: true,
            grounded: l.grounded,
            hold: false,
            gear: l.grounded || start.approach,
            gear_auto: false,
            lever,
            keys: Keyboard::default(),
            fast_stick: [0.; 2],
            turn: Turn::default(),
            bank: 0.,
            heading: (l.heading_deg as f64).to_radians(),
            end: End::Flying,
            touchdown: false,
            rollout: 0.,
            air_time: 0.,
            took_off: !l.grounded,
            interactive: false,
            parking: Default::default(),
            weather: Default::default(),
            aero: Aerodynamics::default(),
        })
    }
    /// 0 calm, 1 sea breeze, 2 gusts. Applies gradually at 120 Hz.
    pub fn set_weather(&mut self, level: u8) {
        self.weather.level = level.min(2);
    }
    pub fn wind(&self) -> [f32; 3] {
        self.weather.wind
    }
    /// Initiate the six-second game starter only on a parked, fuelled aircraft.
    pub fn cold_start(&mut self) -> bool {
        if self.tick != 0
            || !self.grounded
            || self.state[54] < 1.
            || length(velocities(&self.state)) > 0.1
        {
            return false;
        }
        self.plane.cold_start();
        true
    }
    /// A player is at the controls. A completed landing then no longer ends
    /// the flight: the aircraft stops, holds its position at closed throttle
    /// and can take off again. Crash, water and boundary rules are unchanged.
    /// Default false: recordings and measurements still finish with
    /// `End::Landed`, including a recording played through the C host, which
    /// enables this only once live controls take over. Enabling it after
    /// `Landed` resumes that flight. A crash is never revived.
    pub fn set_interactive(&mut self, on: bool) {
        self.interactive = on;
        if on && self.end == End::Landed {
            self.end = End::Flying;
        }
        if !on {
            self.parking.release();
        }
    }
    pub fn interactive(&self) -> bool {
        self.interactive
    }
    /// Stationary on its wheels with position and heading held.
    pub fn parked(&self) -> bool {
        self.parking.parked()
    }
    pub fn profile(&self) -> Profile {
        self.mode
    }
    /// Use Reference160 before the first tick when replaying pre-161 Sim/Arcade inputs.
    pub fn set_aerodynamics(&mut self, version: Aerodynamics) {
        self.aero = version;
        self.plane.set_aerodynamics(version);
    }
    /// Battle flight model: doubled air-brake drag in Sim and Arcade, and in
    /// Arcade the air brake also holds the engines at idle while airborne.
    /// Live flights only. Recordings keep the version they were flown with.
    /// Belongs to this flight: call it again after creating a new one.
    pub fn enable_battle_aero(&mut self) {
        self.set_aerodynamics(Aerodynamics::Battle237);
    }
    /// Test and scenario hook: replace the initial velocity and attitude
    /// before the first tick. Gear and spool keep their launch values.
    #[cfg(test)]
    fn set_motion(&mut self, velocity: [f32; 3], q: [f32; 4]) -> Result<()> {
        if self.tick != 0 {
            return Err("motion can only be set before the first tick");
        }
        let mut s = self.state;
        s[3..6].copy_from_slice(&velocity);
        s[6..9].fill(0.);
        s[9..13].copy_from_slice(&q);
        self.plane.apply_motion(&s)?;
        self.state = s;
        Ok(())
    }
    /// Arc 49 engine (+12 % net thrust) for this flight only; no global state.
    /// Default false in every build. Effective only with the `arc49` feature
    /// in LocalFlow Sim/Arcade; Legacy and Reference160 stay Arc 07. Call it
    /// right after `new`, before the first tick, when starting an Arc 49 session.
    pub fn set_arc49(&mut self, enabled: bool) {
        self.plane.set_arc49(enabled);
    }
    pub fn arc49(&self) -> bool {
        self.plane.arc49()
    }
    pub fn set_profile(&mut self, mode: Profile) {
        if self.mode != mode {
            self.mode = mode;
            self.fast_stick = [0.; 2];
            self.turn = Turn::default();
            self.plane.handling(mode);
        }
    }
    fn set_hold(&mut self, on: bool) {
        if on && (self.grounded || self.state[59] != 0. || self.state[60] != 0.) {
            return;
        }
        self.plane.hold(on);
        self.hold = on;
        self.lever.set(self.lever.lever);
    }
    fn pilot_event(&mut self, e: Event, agl: f64) -> Result<()> {
        match e {
            Event::GearUp if !self.grounded && agl >= 4. => {
                self.gear = false;
                self.gear_auto = false;
            }
            Event::GearDown => {
                self.gear = true;
                self.gear_auto = false;
            }
            Event::GearAuto => self.gear_auto = true,
            Event::ToggleHold => self.set_hold(!self.hold),
            Event::ToggleBoost => {
                if self.hold {
                    self.set_hold(false);
                }
                self.lever.set(if self.lever.lever > 1. { 1. } else { 1.2 });
            }
            Event::ToggleSas => self.sas = !self.sas,
            Event::Fuel(i) => {
                self.plane
                    .fuel(*FUEL.get(i as usize).ok_or("unknown fuel preset")?)?;
            }
            Event::Temperature(t) => self.plane.temperature(t.into())?,
            _ => {}
        }
        Ok(())
    }
    pub fn step(&mut self, input: PilotInput) -> Result<Frame> {
        if self.end != End::Flying {
            return Err("simulation already ended");
        }
        if !input.axes.iter().all(|v| (-1.0..=1.0).contains(v))
            || !input.keys.iter().all(|v| (-1..=1).contains(v))
            || !input.throttle_rate.is_finite()
        {
            return Err("invalid pilot input");
        }
        let above = self.state[1] as f64
            - sky_world::relief::floor(self.state[0] as f64, self.state[2] as f64);
        // Braking overrides the engine command only. The lever itself stays
        // where the pilot left it, so releasing the brake restores it exactly.
        // Throttle keys and the boost toggle are therefore ignored meanwhile.
        // Speed hold would push against the brake and is disengaged instead.
        let retard = self.aero == Aerodynamics::Battle237
            && self.mode == Profile::Arcade
            && !self.grounded
            && input.air_brake;
        if !(retard && input.event == Event::ToggleBoost) {
            self.pilot_event(input.event, above)?;
        }
        let [pitch, roll, yaw] = self.keys.sample(input);
        if (retard || input.throttle_rate != 0.) && self.hold {
            self.set_hold(false);
        }
        self.lever
            .advance(if retard { 0. } else { input.throttle_rate });
        let humidity = self.weather.advance(self.tick, &self.state[..3], above);
        let wind = self.weather.wind;
        self.plane.environment(wind, humidity)?;
        let relative =
            |s: &Snapshot| std::array::from_fn(|i| f64::from(s[3 + i]) - f64::from(wind[i]));
        let speed = length(relative(&self.state));
        if self.gear_auto {
            if above > 85. {
                self.gear = false;
            }
            if above < 65. && (speed < 135. || runway(&self.state)) {
                self.gear = true;
            }
        }
        let was_ground = self.grounded;
        let prev_vy = self.state[4];
        let near = 8. + 52. * self.state[13] as f64;
        let air = if was_ground || (self.mode == Profile::Legacy && !self.assisted) {
            0.
        } else {
            smooth(near, near + 24., above)
        };
        let density = if pitch != 0. && air > 0. {
            self.plane.density(self.state[1]) as f64
        } else {
            0.
        };
        let (mut cmd, extra) = assist::pitch_command(pitch, speed, density, air, self.sas);
        // Keep the signed replay inputs untouched. Live control shaping
        // precedes integration, without clamping the resulting attitude.
        let (cmd_in, roll_in) = if self.mode != Profile::Legacy && self.sas {
            assist::live_stick(&mut self.fast_stick, cmd, roll, self.state[16].into(), air)
        } else {
            self.fast_stick = [cmd, roll];
            (cmd, roll)
        };
        cmd = cmd_in;
        // A short, interruptible, game-only round-out on approach.
        if self.mode == Profile::Arcade
            && self.gear
            && self.sas
            && !was_ground
            && self.state[13] > 0.96
            && self.state[4] < -1.5
            && pitch.abs() < 0.15
            && (runway(&self.state)
                || sky_world::pavement(self.state[0], self.state[2]) == sky_world::Pavement::Taxi)
        {
            let ease = (1. - smooth(3., 13., above)) * (1. - smooth(0.01, 0.15, pitch.abs()));
            cmd += 0.102 * ease * smooth(1.5, 5.5, -f64::from(self.state[4]));
        }
        // Live profiles fade pedal authority with wheel height instead of
        // switching on the contact flag, so touchdown, bounces and liftoff
        // carry no step in yaw command. Full ground shaping on the wheels,
        // full air authority from about 6 m. Replay profiles keep the switch.
        let pedal = if self.live_contact() {
            let extension = smooth(0.80, 0.96, f64::from(self.state[13]));
            let ground = extension * (1. - smooth(0.5, 6., above - 2.));
            yaw + ground * (field::steer(yaw, &self.state) - yaw)
        } else {
            yaw
        };
        let mut state = self.plane.step(Command {
            pitch: cmd as f32,
            roll: roll_in as f32,
            yaw: pedal as f32,
            throttle: if retard { 0. } else { self.lever.command() },
            gear: self.gear,
            sas: self.sas,
            air_brake: input.air_brake,
            wheel_brake: input.wheel_brake,
            smooth_trim: self.mode != Profile::Legacy || self.assisted,
        })?;
        let mut extra_g = 0.;
        let mut side_g = 0.;
        self.grounded = state[27] != 0.;
        let scale = if self.grounded || self.mode != Profile::Legacy {
            0.
        } else {
            air
        };
        if let Some(corrected) = self.turn.update(
            extra,
            yaw,
            scale,
            self.state[46] as f64,
            orientation(&state),
            relative(&state),
        ) {
            // Legacy turns rotate the air-relative velocity, never the wind.
            for (i, v) in corrected.velocity.into_iter().enumerate() {
                state[3 + i] = if wind[i] == 0. {
                    v as f32
                } else {
                    (v + f64::from(wind[i])) as f32
                };
            }
            state[9..13].copy_from_slice(&corrected.q.map(|v| v as f32));
            self.plane.apply_motion(&state)?;
            side_g = corrected.side_g;
            extra_g = corrected.extra_g;
        }
        self.hold = state[63] != 0.;
        if self.hold {
            self.lever.follow(state[47] as f64);
            if self.grounded || state[59] != 0. || state[60] != 0. {
                self.set_hold(false);
                state = self.plane.snapshot()?
            }
        }
        if self.interactive && self.grounded {
            // A flamed-out engine cannot move the aircraft at any lever.
            let idle = self.lever.lever <= parking::IDLE || state[59] != 0.;
            if self.parking.settle(&mut state, idle, input.wheel_brake) {
                self.plane.apply_motion(&state)?;
            }
        } else {
            self.parking.release();
        }
        let q = orientation(&state);
        let [x, y, z, w] = q;
        let fx = -2. * (x * z + y * w);
        let fy = 2. * (x * w - y * z);
        let fz = 2. * (x * x + y * y) - 1.;
        if fx * fx + fz * fz > 1e-8 {
            self.heading = fx.atan2(-fz);
            self.bank = (-2. * (x * y + z * w)).atan2(1. - 2. * (x * x + z * z));
        }
        let v = velocities(&state);
        let speed = length(v);
        let (px, pz) = (state[0] as f64, state[2] as f64);
        let bed = sky_world::relief::surface(px, pz);
        let agl = state[1] as f64 - bed.max(sky_world::water(px, pz));
        self.state = state;
        self.tick += 1;
        self.check_contact(q, agl, was_ground, prev_vy, speed);
        let [power, left, right, slip, kick] = sea::flow(
            state[1] as f64,
            v,
            q,
            if self.end == End::Flying { bed } else { 0. },
        );
        let extra = [
            // Cockpit lever and readout follow the automatic retard.
            if retard { 0. } else { self.lever.lever },
            cmd,
            extra_g,
            state[6] as f64 + self.turn.rate[0] * scale,
            state[7] as f64 + self.turn.rate[1] * scale,
            state[8] as f64,
            speed,
            agl,
            self.bank,
            fy.clamp(-1., 1.).asin(),
            self.heading,
            roll,
            flag(self.gear),
            flag(self.sas),
            power,
            left,
            right,
            slip,
            kick,
            self.end as u8 as f64,
        ];
        if !extra.iter().all(|v| v.is_finite()) {
            return Err("non-finite simulation state");
        }
        Ok(Frame {
            side_g,
            tick: self.tick,
            state,
            extra,
            end: self.end,
        })
    }
    /// Live Sim/Arcade flights. Legacy and Reference160 replays keep the
    /// recorded ground rules and pedal response.
    fn live_contact(&self) -> bool {
        self.mode != Profile::Legacy && self.aero != Aerodynamics::Reference160
    }
    fn check_contact(&mut self, q: Quat, agl: f64, was_ground: bool, vy: f32, speed: f64) {
        let s = &self.state;
        // Legacy and pre-161 replays keep their recorded outcome. Live
        // profiles may roll on any paved or level airfield ground.
        let on_strip = if self.live_contact() {
            !self.grounded || field::rollable(s[0].into(), s[2].into(), q)
        } else if self.mode == Profile::Legacy {
            runway(s)
        } else {
            sky_world::pavement(s[0], s[2]) != sky_world::Pavement::Outside
        };
        if f64::from(s[0].abs().max(s[2].abs())) > sky_world::HALF_EXTENT - 32. {
            self.end = End::Outside;
            return;
        }
        let xyz = [s[0] as f64, s[1] as f64, s[2] as f64];
        if let Some(water) = sea::contact(xyz, agl, q) {
            self.end = if water { End::Water } else { End::Ground };
            return;
        }
        if self.grounded && !on_strip {
            self.end = if sky_world::relief::surface(xyz[0], xyz[2])
                <= sky_world::water(xyz[0], xyz[2]) + 0.001
            {
                End::Water
            } else {
                End::Ground
            };
            return;
        }
        if self.grounded {
            if !was_ground && self.took_off {
                if s[13] < 0.96 || self.bank.abs() > 0.22 || vy < -7.6 {
                    self.end = End::HardLanding;
                    return;
                }
                self.touchdown = true;
            }
            self.air_time = 0.;
            if self.touchdown {
                self.rollout += DT;
                if speed < 1.5 && self.rollout > 1. && !self.interactive {
                    self.end = End::Landed;
                }
            }
        } else {
            self.air_time += DT;
            if agl > 3. {
                self.took_off = true;
            }
            if self.air_time > 0.5 {
                self.touchdown = false;
                self.rollout = 0.;
            }
        }
    }
}
fn runway(s: &Snapshot) -> bool {
    ((s[0] - 1160.).abs() <= 59. && (s[2] - 6200.).abs() <= 1630.)
        || sky_world::pavement(s[0], s[2]) == sky_world::Pavement::Strip
}
