use sky_sim::{End, Event, Flight, Launch, PilotInput, Profile, Start, FUEL};

fn main_field() -> Start {
    Start {
        launch: Launch {
            xyz: [1160., 25.84, 7610.],
            ground_y: 24.,
            grounded: true,
            heading_deg: 0.,
            speed: 0.,
            fuel_fraction: FUEL[1],
            temperature_delta: 0.,
        },
        lever: 0.,
        assisted: true,
        approach: false,
    }
}

#[test]
fn cold_start_at_main_field_and_depart() {
    for mode in [Profile::Arcade, Profile::Sim, Profile::Legacy] {
        for level in 0..=2 {
            let mut flight = Flight::new(main_field()).unwrap();
            flight.set_profile(mode);
            flight.set_weather(level);
            assert!(flight.cold_start());
            for i in 0..2340 {
                let f = flight
                    .step(PilotInput {
                        keys: [i8::from((1800..1862).contains(&i)), 0, 0],
                        throttle_rate: if i >= 720 { 0.45 } else { 0. },
                        wheel_brake: i < 720,
                        event: if i == 2010 {
                            Event::GearUp
                        } else {
                            Event::None
                        },
                        ..Default::default()
                    })
                    .unwrap();
                assert_eq!(f.end, End::Flying, "{mode:?} {level} step {i}");
                if i < 720 {
                    assert!(f.extra[6] < 0.5);
                    assert_eq!(f.state[15], 0.);
                    assert_eq!(f.state[27], 1.);
                    assert!(!flight.cold_start());
                }
                if i == 180 {
                    assert_eq!(f.state[53], 0.);
                    assert!(f.state[49] > f.state[48] && f.state[49] < 25.);
                    assert!(f.state[50] < 20.);
                }
                if i == 360 {
                    assert!(f.state[53] > 0. && f.state[50] > 100.);
                }
                if i == 719 {
                    assert!(f.state[49] > 60. && f.state[50] > 400.);
                }
                if i == 2339 {
                    assert_eq!(f.state[27], 0.);
                    assert!(f.state[13] < 0.01);
                    assert!(f.extra[7] > 10.);
                    println!(
                        "Main field {mode:?} {level} at 19.5 s, speed {:.2}, AGL {:.2}",
                        f.extra[6], f.extra[7]
                    );
                }
            }
        }
    }
}

#[test]
fn cold_start_requires_a_fuelled_parked_aircraft() {
    let mut start = main_field();
    start.launch.grounded = false;
    assert!(!Flight::new(start).unwrap().cold_start());
    start.launch.grounded = true;
    start.launch.fuel_fraction = 0.;
    assert!(!Flight::new(start).unwrap().cold_start());
}

#[test]
fn weather_repeats_and_dynamic_pressure_tracks_relative_speed() {
    let mut start = main_field();
    start.launch.xyz = [0., 850., 9400.];
    start.launch.grounded = false;
    start.launch.speed = 200.;
    start.lever = 0.65;
    let mut a = Flight::new(start).unwrap();
    let mut b = Flight::new(start).unwrap();
    a.set_profile(Profile::Sim);
    b.set_profile(Profile::Sim);
    let mut prev = [0.; 3];
    for i in 0..1280 {
        if i == 12 || i == 800 {
            let level = if i == 12 { 2 } else { 0 };
            a.set_weather(level);
            b.set_weather(level);
        }
        let f = a.step(PilotInput::default()).unwrap();
        let g = b.step(PilotInput::default()).unwrap();
        assert_eq!(f.channels(), g.channels());
        let w = a.wind();
        assert_eq!(w, b.wind());
        for j in 0..3 {
            assert!((w[j] - prev[j]).abs() < 0.2);
        }
        prev = w;
        let tas2: f32 = (0..3).map(|j| (f.state[j + 3] - w[j]).powi(2)).sum();
        assert!((f.state[34] - tas2.sqrt()).abs() < 0.001);
        assert!((f.state[62] - 0.5 * f.state[61] * tas2).abs() < 0.1);
        if i == 600 {
            assert!(f.state[34] as f64 - f.extra[6] > 5.);
        }
    }
    assert_eq!(a.wind(), [0.; 3]);
}

#[test]
fn coastal_rollout() {
    let mut start = main_field();
    for [x, y, z] in [[1160., 24., 7940.], [860., 24., 7940.]] {
        start.launch.xyz = [x, y + 20., z];
        start.launch.speed = 104.;
        start.launch.ground_y = y;
        start.launch.grounded = false;
        start.approach = true;
        start.lever = 0.12;
        for mode in [Profile::Arcade, Profile::Sim] {
            for level in 0..=2 {
                let mut flight = Flight::new(start).unwrap();
                flight.set_profile(mode);
                flight.set_weather(level);
                for i in 0..3500 {
                    let f = flight
                        .step(PilotInput {
                            throttle_rate: if i >= 470 { -0.45 } else { 0. },
                            wheel_brake: i >= 470,
                            air_brake: i >= 470,
                            ..Default::default()
                        })
                        .unwrap();
                    if f.end != End::Flying || i == 3499 {
                        println!(
                            "Approach {mode:?} {level} end {:?} step {i} x {:.2} speed {:.3}",
                            f.end, f.state[0], f.extra[6]
                        );
                        assert_eq!(f.end, End::Landed);
                        assert!(f.extra[6] < 1.5);
                        // The former regional strip was 48 m wide. Validate
                        // both full-width parallels against the actual markings.
                        assert_eq!(
                            sky_world::pavement(f.state[0], f.state[2]),
                            sky_world::Pavement::Strip,
                        );
                        let tolerance = if x == sky_world::FIELD[0][0] {
                            15. // Preserve the original east runway regression limit.
                        } else {
                            sky_world::FIELD[0][2] * 0.5
                        };
                        assert!((f.state[0] - x).abs() < tolerance);
                        break;
                    }
                }
            }
        }
    }
}
