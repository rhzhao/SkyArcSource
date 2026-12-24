//! Battle air brake as the player feels it, plus the promise that older
//! flight models are untouched. Game tuning, not aircraft reference data.
use crate::{Aerodynamics, End, Event, Flight, Frame, Launch, PilotInput, Profile, Start, FUEL};

/// Low over the open sea, on the line flown by fixtures/inputs/01-level.csv.
fn flight(mode: Profile, lever: f64) -> Flight {
    let mut f = Flight::new(Start {
        launch: Launch {
            xyz: [137., 120., 9380.],
            heading_deg: 0.,
            speed: 250.,
            ground_y: 0.,
            grounded: false,
            fuel_fraction: FUEL[1],
            temperature_delta: 0.,
        },
        lever,
        assisted: true,
        approach: false,
    })
    .unwrap();
    f.set_profile(mode);
    f
}
fn step(f: &mut Flight, input: PilotInput) -> Frame {
    let frame = f.step(input).unwrap();
    assert_eq!(frame.end, End::Flying, "t{}", frame.tick);
    frame
}
const BRAKE: PilotInput = PilotInput {
    axes: [0.; 3],
    keys: [0; 3],
    throttle_rate: 0.,
    air_brake: true,
    wheel_brake: false,
    event: Event::None,
};
/// Seconds from 250 to 125 m/s with the air brake held.
fn stop_time(f: &mut Flight) -> f64 {
    for _ in 0..120 * 30 {
        let frame = step(f, BRAKE);
        if frame.extra[6] <= 125. {
            return f64::from(frame.tick) / 120.;
        }
    }
    panic!("still above 125 m/s after 30 s");
}

#[test]
fn braking_from_250_to_125_takes_about_14_seconds() {
    // The old model needs the throttle closed by hand. Battle Arcade does
    // that itself from a cruise setting.
    let old = stop_time(&mut flight(Profile::Arcade, 0.));
    let mut battle = flight(Profile::Arcade, 0.72);
    battle.enable_battle_aero();
    let new = stop_time(&mut battle);
    println!("BRAKE 250 to 125 m/s: LocalFlow {old:.2} s, Battle237 {new:.2} s");
    assert!((12.0..16.0).contains(&new), "{new}");
    assert!((20.0..28.0).contains(&old), "{old}");
}

#[test]
fn releasing_the_brake_returns_the_throttle() {
    let mut f = flight(Profile::Arcade, 0.72);
    f.enable_battle_aero();
    let cruise = step(&mut f, PilotInput::default());
    assert_eq!(cruise.extra[0], 0.72);
    for i in 0..240 {
        // Neither a held throttle key nor boost may move the saved lever.
        let frame = step(
            &mut f,
            PilotInput {
                throttle_rate: 0.45,
                event: if i == 120 {
                    Event::ToggleBoost
                } else {
                    Event::None
                },
                ..BRAKE
            },
        );
        assert_eq!((frame.extra[0], frame.state[47]), (0., 0.));
    }
    let back = step(&mut f, PilotInput::default());
    assert_eq!(back.extra[0], 0.72);
    assert_eq!(back.state[47], cruise.state[47]);
    let mut speed = [0.; 2];
    for i in 0..480 {
        let v = step(&mut f, PilotInput::default()).extra[6];
        if i == 120 {
            speed[0] = v;
        }
        speed[1] = v;
    }
    assert!(speed[1] > speed[0], "no acceleration: {speed:?}");
}

#[test]
fn braking_disengages_speed_hold_and_keeps_its_power_setting() {
    let mut f = flight(Profile::Arcade, 0.72);
    f.enable_battle_aero();
    let mut held = step(
        &mut f,
        PilotInput {
            event: Event::ToggleHold,
            ..Default::default()
        },
    );
    for _ in 0..240 {
        held = step(&mut f, PilotInput::default());
    }
    assert_eq!(held.state[63], 1.);
    let braking = step(&mut f, BRAKE);
    assert_eq!(
        (braking.state[63], braking.state[47], braking.extra[0]),
        (0., 0., 0.)
    );
    let back = step(&mut f, PilotInput::default());
    assert_eq!((back.state[63], back.extra[0]), (0., held.extra[0]));
}

#[test]
fn only_battle_arcade_retards_the_throttle() {
    for (mode, battle) in [
        (Profile::Sim, true),
        (Profile::Legacy, true),
        (Profile::Arcade, false),
    ] {
        let mut f = flight(mode, 0.72);
        if battle {
            f.enable_battle_aero();
        }
        for _ in 0..120 {
            let frame = step(&mut f, BRAKE);
            assert_eq!(frame.extra[0], 0.72, "{mode:?}");
            assert!(frame.state[47] > 0.6, "{mode:?}");
        }
    }
}

#[test]
fn battle_air_matches_the_old_model_until_the_brake_opens() {
    let bits = |f: &Frame| f.channels().map(f64::to_bits);
    // Legacy never uses the new version, so it may brake as well.
    for (mode, air_brake) in [
        (Profile::Arcade, false),
        (Profile::Sim, false),
        (Profile::Legacy, true),
    ] {
        let mut old = flight(mode, 0.72);
        old.set_aerodynamics(Aerodynamics::LocalFlow);
        let mut new = flight(mode, 0.72);
        new.enable_battle_aero();
        for i in 0..600 {
            let input = PilotInput {
                axes: [
                    if i < 200 { 0.3 } else { 0. },
                    if (300..360).contains(&i) { 0.4 } else { 0. },
                    0.,
                ],
                throttle_rate: if i > 400 { 0.45 } else { 0. },
                air_brake,
                ..Default::default()
            };
            let (a, b) = (step(&mut old, input), step(&mut new, input));
            assert_eq!(bits(&a), bits(&b), "{mode:?} t{}", a.tick);
        }
    }
}
