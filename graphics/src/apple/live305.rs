//! Scripted Arc07 pilot for a diagnostic build only. The client still owns the clock, input mapping,
//! physics, HUD, default chase camera, streaming and presentation. The only
//! synthetic events here are fingers on the current HUD's real hit regions.
//! --j-stick extends --j-live with a second scripted input pattern over Nora.
//! Events enter at Client::pointer, bypassing UIKit and winit delivery.
#![cfg(feature = "jitter-lab")]
use super::{ui, Action, Client, FlightRegions, Hit, Vec2};
use sky_sim::{Frame, Profile, HZ};

const STICK: u64 = u64::MAX;
const LEVER: u64 = u64::MAX - 1;
const DURATION: u32 = 42 * HZ;
const REFRESH: u8 = 0x80;
const DRAG_START: u32 = 34 * HZ + HZ / 4;
const DRAG_END: u32 = 36 * HZ - HZ / 8;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Event {
    Waiting,
    Start,
    Flying,
    End,
    Fail(&'static str),
}

pub(super) struct Run {
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) slot: super::slot305::Arm,
    pub(super) label: String,
    pub(super) period: u8,
    marker: u8,
    last: u32,
    size: Vec2,
    interrupted: bool,
    power: Option<f64>,
    holding: bool,
    city_stick: bool,
    dragging: bool,
    regions: Option<FlightRegions>,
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
            || count("--j-stick") > 1
            || count("--j-clock") > 1
            || count("--j-track") > 1
            || count("--j-agl") > 1
            || (count("--j-clock") == 1 && !matches!(
                value("--j-clock"), Some("target" | "locked" | "window" | "host" | "conserved")
            ))
            || count("--quality") > 1
            || (count("--quality") == 1 && value("--quality") != Some("1"))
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
                        | "--run"
                        | "--map-only"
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
            eprintln!("SkyArc j-live SKIP expected --fly --j-live LABEL --only-period 0..3 [--quality 1] [--j-stick]");
            return None;
        }
        let city_stick = count("--j-stick") == 1;
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        let (slot, interrupted) = match super::slot305::Arm::parse(args) {
            Some(arm) => (arm, false),
            None => {
                // Retain the pilot identity on rejected arms. Its first step
                // emits a failure instead of entering regular flight timing.
                eprintln!("SkyArc j-live SKIP invalid or incompatible --j-slot");
                (super::slot305::Arm::Off, true)
            }
        };
        #[cfg(not(all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
        let interrupted = false;
        if city_stick {
            eprintln!("SkyArc j-live scripted city stick run={label}");
        }
        Some(Self {
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            slot,
            label: label.to_owned(),
            period: period?,
            marker: 0,
            last: 0,
            size: Vec2::ZERO,
            interrupted,
            power: None,
            holding: false,
            city_stick,
            dragging: false,
            regions: None,
        })
    }

    pub(super) fn interrupt(&mut self) {
        #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
        { self.slot = super::slot305::Arm::Off; }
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
            if self.dragging {
                release(c, LEVER);
                self.dragging = false;
            }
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
            self.regions = c.ui.regions.clone();
        } else if self.size != c.size {
            return Err("layout-changed");
        }
        // Host::frame clears the touch map and the last hit geometry when
        // the safe area changes, before tick can repaint. Allow exactly that
        // transition for one dirty frame, without replaying stale coordinates.
        let refresh = c.hits.is_empty()
            && c.dirty
            && c.touch.is_empty()
            && c.ui.regions.is_some()
            && self.regions != c.ui.regions;
        if self.marker & REFRESH != 0 && c.hits.is_empty() {
            return Err("layout-not-rebuilt");
        }
        let owned = c.touch.len() == usize::from(self.holding) + usize::from(self.dragging)
            && c.touch.contains_key(&STICK) == self.holding
            && c.touch.contains_key(&LEVER) == self.dragging;
        if !c.keys.is_empty() || (!refresh && !owned) || s.throttle_target != self.power {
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
            if refresh {
                return Err("layout-at-end");
            }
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

        if refresh {
            self.marker |= REFRESH;
            eprintln!("SkyArc j-live region-refresh run={} tick={tick} stick={} lever={} exclude-from-pair",
                self.label, self.holding, self.dragging);
            self.regions = c.ui.regions.clone();
            self.holding = false;
            self.dragging = false;
            return Ok(Event::Flying);
        }
        // Leave ordinary --j-live and the first 25 seconds of both routes
        // on the exact original stick and throttle schedule.
        let stick = if self.marker == 2 {
            Some(steer(f, tick))
        } else if self.city_stick && tick >= 25 * HZ {
            city_axes(f, tick)
        } else {
            None
        };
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
        if self.city_stick && (DRAG_START..DRAG_END).contains(&tick) {
            self.drag_power(c, tick)?;
        } else if self.dragging {
            release(c, LEVER);
            self.dragging = false;
        }
        Ok(if start { Event::Start } else { Event::Flying })
    }

    // Hold a second finger for 1.625 s. Cross the dry-thrust detent with
    // the normal lever path, dwell there, and return to cruise before up.
    fn drag_power(&mut self, c: &mut Client, tick: u32) -> Result<(), &'static str> {
        let hit = c
            .hits
            .iter()
            .find(|h| h.action == Action::Lever)
            .ok_or("no-lever")?;
        let (cruise, p) = drag_point(hit, tick);
        if !self.dragging {
            press(c, LEVER, Action::Lever, cruise)?;
            self.dragging = true;
        }
        c.pointer(LEVER, 1, p.x, p.y);
        self.power = c.session.as_ref().and_then(|s| s.throttle_target);
        if c.ui.lever.is_none() || self.power.is_none() {
            return Err("drag-rejected");
        }
        Ok(())
    }
}

fn drag_point(hit: &Hit, tick: u32) -> (Vec2, Vec2) {
    let cruise = power_point(hit, 0.53);
    // The detent is a plateau, so interpolate its centre between two
    // non-detent points on the same linear track.
    let dry = cruise.lerp(power_point(hit, 1.15), (1. - 0.53) / (1.15 - 0.53));
    let dt = (tick - DRAG_START) as f32 / HZ as f32;
    let p = cruise.lerp(dry, (dt.min(1.5 - dt) / 0.6).clamp(0., 1.));
    (cruise, p)
}

// Small, smoothly tapered corrections, separated by genuine finger lifts.
// A small roll feedback keeps the exit level across different display rates.
fn city_axes(f: &Frame, tick: u32) -> Option<Vec2> {
    let t = tick as f32 / HZ as f32;
    let (start, end) = [(25.5, 30.75), (31.25, 37.5), (38., 41.5)]
        .into_iter()
        .find(|&(a, b)| t >= a && t < b)?;
    let phase = std::f32::consts::TAU * (t - start) / (end - start);
    let gain = ((t - start).min(end - t) / 0.4).clamp(0., 1.);
    let roll = 0.041 * (phase * 3.).sin() - 0.5 * f.extra[8] as f32;
    let pitch = 0.040 * (phase * 2.).sin();
    Some(Vec2::new(roll.clamp(-0.065, 0.065), pitch) * gain)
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
        assert!(
            parse(&format!("{args} --quality 1 --j-stick"))
                .unwrap()
                .city_stick
        );
        assert!(!run.city_stick);
        for flag in [
            "--quality 0",
            "--quality 2",
            "--quality",
            "--quality 1 --quality 1",
            "--quality x",
            "--run conflicting",
            "--j-stick --j-stick",
            "--j-clock",
            "--j-clock conserve",
            "--j-clock conserved --j-clock target",
            "--j-track --j-track",
            "--j-agl --j-agl",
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

    #[test]
    fn folded_stick_edges_stay_within_one_axis_range() {
        let size = Vec2::new(678., 466.);
        for (start, sign, x) in [
            (Vec2::new(20., 454.), -1., 18.),
            (Vec2::new(658., 454.), 1., 450.),
        ] {
            let zone = [x, 335., 210., 125.];
            let d = 186.;
            let delta = deflection(Vec2::new(sign * 0.035, 0.035), d);
            let (out, tip) = ui::stick_input(start, start + delta, d, zone, size);
            // Both outward and downward directions are compressed here.
            // Centre-grip inversion alone does not reproduce edge authority.
            assert!(out.x * sign > 0.035 && out.y > 0.035 && out.length() <= 1.0001);
            assert!(tip.x.abs() <= 16. && tip.y <= 10.);
            assert_eq!(ui::stick_input(start, start, d, zone, size).0, Vec2::ZERO);
        }
    }

    #[test]
    fn arc07_routes_cross_nora_on_the_live_physics_clock() {
        use std::time::Duration;
        let lever = Hit {
            x: 40.,
            y: 220.,
            w: 58.,
            h: 150.,
            action: Action::Lever,
        };
        for extra in [false, true] {
            let mut session = crate::session::Session::new(0, true);
            assert!(session.live && !session.is_arc49() && !session.is_quad());
            let mut seen_drag = false;
            while session.cur().tick <= DURATION {
                let tick = session.cur().tick - 1;
                let axes = if (2 * HZ..25 * HZ).contains(&tick) {
                    steer(session.cur(), tick)
                } else if extra {
                    city_axes(session.cur(), tick).unwrap_or_default()
                } else {
                    Vec2::ZERO
                };
                let pos = if extra && (DRAG_START..DRAG_END).contains(&tick) {
                    seen_drag = true;
                    drag_point(&lever, tick).1
                } else {
                    power_point(&lever, if tick < 23 * HZ / 4 { 1.2 } else { 0.53 })
                };
                if tick >= HZ / 4 {
                    session.throttle_target =
                        Some(f64::from(ui::lever_response(pos.y - lever.y, lever.h)).min(1.2));
                }
                let start = Vec2::new(220., 400.);
                let (stick, _) = ui::stick_input(
                    start,
                    start + deflection(axes, 192.),
                    192.,
                    [20., 220., 420., 420.],
                    Vec2::new(951., 669.),
                );
                session.update(
                    Duration::from_millis(33),
                    sky_sim::PilotInput {
                        axes: [stick.y.into(), stick.x.into(), 0.],
                        ..Default::default()
                    },
                );
                assert!(!session.finished() && !session.paused && session.cur().tick > tick + 1);
            }
            let f = session.cur();
            assert_eq!(seen_drag, extra);
            assert!(
                (1800.0..=2500.0).contains(&f.state[0])
                    && f.state[2] <= -3400.
                    && f.extra[8].abs() <= 0.05
            );
        }
    }
}
