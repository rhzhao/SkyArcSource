//! Opt-in Arc07 manual flight. The client still owns the clock, input mapping,
//! physics, HUD, default chase camera, streaming and presentation. The only
//! synthetic events here are fingers on the current HUD's real hit regions.
use super::{ui, Action, Client, Hit, Vec2};
use sky_sim::{Frame, Profile, HZ};

const STICK: u64 = u64::MAX;
const LEVER: u64 = u64::MAX - 1;
const DURATION: u32 = 42 * HZ;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Event {
    Waiting,
    Start,
    Flying,
    End,
    Fail(&'static str),
}

pub(super) struct Run {
    pub(super) label: String,
    pub(super) period: u8,
    marker: u8,
    last: u32,
    size: Vec2,
    interrupted: bool,
    power: Option<f64>,
    holding: bool,
}

impl Run {
    pub(super) fn new(args: &[String]) -> Option<Self> {
        let count = |flag: &str| args.iter().filter(|v| *v == flag).count();
        if count("--j-live") == 0 {
            return None;
        }
        let value = |flag: &str| {
            args.windows(2)
                .find(|v| v[0] == flag)
                .map(|v| v[1].as_str())
        };
        let label = value("--j-live").unwrap_or("");
        let period = value("--only-period").and_then(|v| v.parse::<u8>().ok());
        if ["--j-live", "--fly", "--only-period"]
            .iter()
            .any(|f| count(f) != 1)
            || label.is_empty()
            || label.len() > 48
            || label.starts_with('-')
            || !label
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
            || !matches!(period, Some(0..=3))
            || args.iter().any(|a| {
                matches!(
                    a.as_str(),
                    "--duo"
                        | "--verify"
                        | "--verify-tour"
                        | "--map"
                        | "--check-reflight"
                        | "--period"
                        | "--drone"
                        | "--arc49"
                        | "--cold"
                        | "--rt-off"
                )
            })
        {
            eprintln!("SkyArc j-live SKIP expected --fly --j-live LABEL --only-period 0..3");
            return None;
        }
        Some(Self {
            label: label.to_owned(),
            period: period?,
            marker: 0,
            last: 0,
            size: Vec2::ZERO,
            interrupted: false,
            power: None,
            holding: false,
        })
    }

    pub(super) fn interrupt(&mut self) {
        self.interrupted = true;
    }

    pub(super) fn marker(&self) -> u8 {
        self.marker
    }

    // Call before Client::controls. Start and Flying both submit normally.
    // On either terminal event the caller retires the recorder and goes Home.
    pub(super) fn step(&mut self, c: &mut Client, fly: bool) -> Event {
        let event = self.advance(c, fly).unwrap_or_else(Event::Fail);
        if matches!(event, Event::End | Event::Fail(_)) {
            if self.holding {
                release(c, STICK);
                self.holding = false;
            }
            if let Some(s) = &mut c.session {
                if s.throttle_target == self.power {
                    s.throttle_target = None;
                }
            }
        }
        event
    }

    fn advance(&mut self, c: &mut Client, fly: bool) -> Result<Event, &'static str> {
        if self.interrupted {
            return Err("interrupted");
        }
        if c.gpu.failed || c.gpu.submission_errors() != 0 {
            return Err("gpu");
        }
        let s = c.session.as_ref().ok_or("left-flight")?;
        if !s.live
            || s.demo != 0
            || s.route() != 16
            || s.is_arc49()
            || s.is_quad()
            || s.profile() != Profile::Arcade
            || s.weather != 0
            || s.visibility != 0
            || c.ui.mode != 2
            || c.ui.replay
            || c.ui.view != 0
            || c.orbit != Vec2::ZERO
            || c.ui.period != self.period
            || c.ui.quality != 1
            || !c.rt
            || c.ui.clean
            || c.ui.debug
            || c.ui.flyout != 0
            || c.trial.is_some()
        {
            return Err("flight-configuration");
        }
        if s.finished() || s.paused || c.ui.paused {
            return Err("flight-stopped");
        }
        if !fly {
            return if self.marker == 0 && !c.gpu.ready() {
                Ok(Event::Waiting)
            } else {
                Err("inactive")
            };
        }
        if !c.gpu.supports_rt() {
            return Err("hardware-rt-unavailable");
        }
        if self.marker == 0 {
            self.size = c.size;
        } else if self.size != c.size {
            return Err("layout-changed");
        }
        if !c.keys.is_empty()
            || c.touch.len() != usize::from(self.holding)
            || c.touch.contains_key(&STICK) != self.holding
            || s.throttle_target != self.power
        {
            return Err("controls-changed");
        }

        // Session::create already ran one physics tick. Use accepted live
        // simulation time so dropped display callbacks never advance the pilot.
        let f = s.cur();
        let tick = f.tick.checked_sub(1).ok_or("invalid-tick")?;
        if tick < self.last || (self.marker == 0 && tick != 0) {
            return Err("unexpected-clock");
        }
        self.last = tick;
        if tick >= DURATION {
            // The last leg must actually have crossed the Nora waterfront.
            if !(1800.0..=2500.0).contains(&f.state[0])
                || f.state[2] > -3400.
                || f.extra[8].abs() > 0.05
            {
                return Err("missed-city");
            }
            return Ok(Event::End);
        }
        let start = self.marker == 0;
        self.marker = if tick < 2 * HZ {
            1
        } else if tick < 25 * HZ {
            2
        } else if tick < 30 * HZ {
            3
        } else {
            4
        };

        // First live frame paints the real handed/large/fold-safe layout.
        let stick = (self.marker == 2).then(|| steer(f, tick));
        if tick >= HZ / 4 && self.power.is_none() {
            self.power = Some(tap_power(c, 1.2)?);
        }
        if tick >= 23 * HZ / 4 && self.power.is_some_and(|p| p > 1.) {
            self.power = Some(tap_power(c, 0.53)?);
        }
        if let Some(axes) = stick {
            if !self.holding {
                let hit = c
                    .hits
                    .iter()
                    .find(|h| matches!(h.action, Action::Stick(_)))
                    .ok_or("no-stick")?;
                press(
                    c,
                    STICK,
                    hit.action,
                    Vec2::new(hit.x + hit.w * 0.5, hit.y + hit.h * 0.5),
                )?;
                self.holding = true;
            }
            let touch = c.touch.get(&STICK).ok_or("stick-lost")?;
            let Some(Action::Stick(d)) = touch.action else {
                return Err("wrong-stick");
            };
            let p = touch.start + deflection(axes, f32::from(d));
            c.pointer(STICK, 1, p.x, p.y);
        } else if self.holding {
            release(c, STICK);
            self.holding = false;
        }
        Ok(if start { Event::Start } else { Event::Flying })
    }
}

// World axes east/up/south. Aim just east of north, ease out of bank
// over seconds 18–22, and release entirely at 25 s for the city leg.
// The feedback only adjusts the thumb, never the aircraft or camera.
fn steer(f: &Frame, tick: u32) -> Vec2 {
    let t = tick as f32 / HZ as f32;
    let heading = f.state[3].atan2(-f.state[5]);
    let bank = (4. * (0.225 - heading)).clamp(-0.28, 0.48) * ((22. - t) / 4.).clamp(0., 1.);
    let climb = ((300. - f.state[1]) * 0.13).clamp(-22., 40.);
    let pitch = ((climb - f.state[4]) * 0.006).clamp(-0.24, 0.26);
    let roll = ((bank - f.extra[8] as f32) * 0.45).clamp(-0.30, 0.30);
    Vec2::new(roll, pitch) * ((t - 2.) * 2.).clamp(0., 1.)
}

// Invert the current radial dead zone with the same mapping the HUD uses.
// A centre grip has full travel, independent of handedness or stick diameter.
fn deflection(axes: Vec2, diameter: f32) -> Vec2 {
    let amplitude = axes.length();
    if amplitude < 1e-6 {
        return Vec2::ZERO;
    }
    let (mut lo, mut hi) = (0., diameter * 0.5);
    for _ in 0..16 {
        let mid = (lo + hi) * 0.5;
        if ui::stick_response(mid, 0., diameter).0 < amplitude {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    axes * ((lo + hi) * 0.5 / amplitude)
}

fn press(c: &mut Client, id: u64, action: Action, p: Vec2) -> Result<(), &'static str> {
    // Never dispatch a tap to an overlapping button or menu.
    let hit = c
        .hits
        .iter()
        .rev()
        .find(|h| p.x >= h.x && p.x < h.x + h.w && p.y >= h.y && p.y < h.y + h.h);
    if hit.map(|h| h.action) != Some(action) {
        return Err("control-obstructed");
    }
    c.pointer(id, 0, p.x, p.y);
    if c.touch.get(&id).and_then(|t| t.action) != Some(action) {
        return Err("control-rejected");
    }
    Ok(())
}

fn release(c: &mut Client, id: u64) {
    if let Some(p) = c.touch.get(&id).map(|t| t.p) {
        c.pointer(id, 2, p.x, p.y);
    }
}

fn power_point(h: &Hit, value: f32) -> Vec2 {
    let (mut lo, mut hi) = (0., h.h);
    for _ in 0..18 {
        let mid = (lo + hi) * 0.5;
        if ui::lever_response(mid, h.h) > value {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    Vec2::new(h.x + h.w * 0.5, h.y + ((lo + hi) * 0.5).max(1.))
}

fn tap_power(c: &mut Client, value: f32) -> Result<f64, &'static str> {
    let hit = c
        .hits
        .iter()
        .find(|h| h.action == Action::Lever)
        .ok_or("no-lever")?;
    let p = power_point(hit, value);
    press(c, LEVER, Action::Lever, p)?;
    release(c, LEVER);
    let s = c.session.as_mut().ok_or("left-flight")?;
    if let Some(target) = s
        .throttle_target
        .filter(|v| (*v - f64::from(value)).abs() < 0.001)
    {
        Ok(target)
    } else {
        s.throttle_target = None;
        Err("lever-rejected")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_explicit_manual_flight_accepts_a_script() {
        let parse =
            |s: &str| Run::new(&s.split_whitespace().map(str::to_owned).collect::<Vec<_>>());
        let args = "--fly --j-live test_3-a --only-period 3";
        let run = parse(args).unwrap();
        assert_eq!(
            (run.label.as_str(), run.period, run.marker()),
            ("test_3-a", 3, 0)
        );
        for bad in [
            "--fly",
            "--j-live x --only-period 0",
            "--fly --j-live ../x --only-period 0",
            "--fly --j-live x --only-period 4",
            "--fly --j-live x",
        ] {
            assert!(parse(bad).is_none());
        }
        for flag in [
            "--duo nora",
            "--check-reflight",
            "--drone",
            "--rt-off",
            "--only-period 0",
        ] {
            assert!(parse(&format!("{args} {flag}")).is_none());
        }
    }

    #[test]
    fn thumb_uses_the_existing_dead_zone_and_power_detents() {
        let size = Vec2::new(951., 669.);
        for x in [25., 480.] {
            let start = Vec2::new(x + 220., 430.);
            for d in [82., 142., 192., 231.] {
                for axes in [Vec2::ZERO, Vec2::new(-0.01, 0.03), Vec2::new(0.216, 0.227)] {
                    let p = start + deflection(axes, d);
                    let (actual, _) = ui::stick_input(start, p, d, [x, 220., 440., 420.], size);
                    assert!((actual - axes).length() < 0.0001);
                }
            }
        }
        for h in [96., 152., 182.] {
            let lever = Hit {
                x: 65.,
                y: 220.,
                w: 58.,
                h,
                action: Action::Lever,
            };
            for power in [1.2, 0.53] {
                let y = power_point(&lever, power).y - lever.y;
                assert!(y >= 0. && y < h && (ui::lever_response(y, h) - power).abs() < 0.0001);
            }
        }
    }
}
