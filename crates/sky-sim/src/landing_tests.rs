//! Wheeled touchdown and rollout outcomes at the main airfield, plus the
//! hazards that must still end the flight. Deterministic: no randomness and
//! no wall clock, so each case replays bit for bit.
use crate::{Aerodynamics, End, Flight, Launch, PilotInput, Profile, Start, FUEL};
use sky_world::relief::floor;

#[derive(Clone, Copy)]
struct Case {
    x: f32,
    z: f32,
    heading: f32,
    speed: f32,
    sink: f32,
    bank: f32,
    pitch: f32,
    clearance: f32,
    gear: bool,
    brake: bool,
    weather: u8,
    mode: Profile,
    aero: Aerodynamics,
}
const BASE: Case = Case {
    x: 1160.,
    z: 7400.,
    heading: 0.,
    speed: 49.,
    sink: 1.5,
    bank: 0.,
    pitch: 2.,
    clearance: 0.4,
    gear: true,
    brake: true,
    weather: 0,
    mode: Profile::Arcade,
    aero: Aerodynamics::LocalFlow,
};
fn mul([a, b, c, d]: [f64; 4], [e, f, g, h]: [f64; 4]) -> [f64; 4] {
    [
        d * e + a * h + b * g - c * f,
        d * f - a * g + b * h + c * e,
        d * g + a * f - b * e + c * h,
        d * h - a * e - b * f - c * g,
    ]
}
/// Heading (deg, 0 = −z, 90 = +x), nose-up pitch and right-wing-down bank.
fn attitude(heading: f32, pitch: f32, bank: f32) -> [f32; 4] {
    let half = |deg: f32| f64::from(deg).to_radians() * 0.5;
    let yaw = [0., (-half(heading)).sin(), 0., (-half(heading)).cos()];
    let nose = [half(pitch).sin(), 0., 0., half(pitch).cos()];
    let roll = [0., 0., (-half(bank)).sin(), (-half(bank)).cos()];
    mul(mul(yaw, nose), roll).map(|v| v as f32)
}
struct Outcome {
    end: End,
    ticks: u32,
    /// Lowest centre-of-mass height above the contact surface while grounded.
    low: f64,
    touched: bool,
    obstacle: bool,
    last: [f32; 3],
    speed: f64,
}
fn spawn(c: Case) -> Flight {
    let gy = floor(c.x.into(), c.z.into()) as f32;
    let mut flight = Flight::new(Start {
        launch: Launch {
            xyz: [c.x, gy + 2.0 + c.clearance, c.z],
            heading_deg: c.heading,
            speed: c.speed,
            ground_y: gy,
            grounded: false,
            fuel_fraction: FUEL[1],
            temperature_delta: 0.,
        },
        lever: 0.,
        assisted: true,
        approach: c.gear,
    })
    .unwrap();
    flight.set_profile(c.mode);
    flight.set_weather(c.weather);
    flight.set_aerodynamics(c.aero);
    let h = f64::from(c.heading).to_radians();
    let (fx, fz) = (h.sin() as f32, -h.cos() as f32);
    flight
        .set_motion(
            [fx * c.speed, -c.sink, fz * c.speed],
            attitude(c.heading, c.pitch, c.bank),
        )
        .unwrap();
    flight
}
fn run(c: Case, ticks: u32, steer: impl FnMut(u32, &[f32; 76]) -> PilotInput) -> Outcome {
    drive(&mut spawn(c), c, ticks, steer)
}
fn drive(
    flight: &mut Flight,
    c: Case,
    ticks: u32,
    mut steer: impl FnMut(u32, &[f32; 76]) -> PilotInput,
) -> Outcome {
    let mut out = Outcome {
        end: End::Flying,
        ticks: 0,
        low: f64::INFINITY,
        touched: false,
        obstacle: false,
        last: [c.x, 0., c.z],
        speed: c.speed.into(),
    };
    let mut state = [0f32; 76];
    for i in 0..ticks {
        let mut input = steer(i, &state);
        input.wheel_brake |= c.brake && out.touched;
        let f = flight.step(input).unwrap();
        state = f.state;
        out.ticks = f.tick;
        out.last = [f.state[0], f.state[1], f.state[2]];
        out.speed = f.extra[6];
        if f.state[27] != 0. {
            out.touched = true;
            let bed = floor(f.state[0].into(), f.state[2].into());
            out.low = out.low.min(f64::from(f.state[1]) - bed);
        }
        out.end = f.end;
        if f.end != End::Flying {
            out.obstacle = f.end == End::Ground
                && state[27] != 0.
                && crate::field::tests::wheel_or_centre_blocked(
                    state[0].into(), state[2].into(), crate::orientation(&state),
                );
            break;
        }
    }
    out
}
fn idle(_: u32, _: &[f32; 76]) -> PilotInput {
    PilotInput::default()
}
fn safe(o: &Outcome) -> bool {
    matches!(o.end, End::Flying | End::Landed)
}

#[test]
fn touchdown_on_every_airfield_surface() {
    // Runway, parallel runway, taxi lane, east satellite taxilane in front
    // of the parked tails, west apron, infield grass between the strips,
    // and the grass bay beyond the taxi end cap.
    let sites = [
        (1160., 7400.),
        (860., 7400.),
        (1276., 7400.),
        (1316., 7400.),
        (665., 5600.),
        (1010., 7400.),
        (1010., 7860.),
    ];
    for (x, z) in sites {
        for speed in [49., 70.] {
            for sink in [0.3, 2.5, 5.5] {
                for mode in [Profile::Arcade, Profile::Sim] {
                    let c = Case {
                        x,
                        z,
                        speed,
                        sink,
                        mode,
                        ..BASE
                    };
                    let o = run(c, 120 * 40, idle);
                    println!(
                        "TOUCH {mode:?} {x} {z} {speed} {sink}: {:?} t{} low {:.2} at {:?} v {:.2}",
                        o.end, o.ticks, o.low, o.last, o.speed
                    );
                    assert!(o.touched, "{x} {z} never touched");
                    assert!(safe(&o), "{mode:?} {x} {z} {speed} {sink}: {:?}", o.end);
                    // The belly probe sits 0.74 m below the centre of mass.
                    assert!(o.low > 1.0, "strut bottomed {:.2}", o.low);
                    assert!(o.speed < 1.5, "did not stop: {}", o.speed);
                    assert_eq!(o.end, End::Landed);
                }
            }
        }
    }
}

#[test]
fn rollout_across_every_boundary_with_brakes() {
    // Eastbound at 49 m/s from the parallel runway: grass, taxi lanes,
    // the main runway and onto the east taxi lane under braking.
    let c = Case {
        x: 860.,
        z: 6800.,
        heading: 90.,
        brake: false,
        ..BASE
    };
    // Braking needs about 195 m from 49 m/s. Starting just west of the main
    // runway stops on the east taxi lane, short of the freight hall that
    // bounds the apron beyond it (braking from 1180 ran into it).
    let o = run(c, 120 * 40, |_, s| PilotInput {
        wheel_brake: s[0] > 1090.,
        ..Default::default()
    });
    println!("CROSS {:?} {:?} low {:.2}", o.end, o.last, o.low);
    assert_eq!(o.end, End::Landed);
    assert!(
        o.last[0] > 1207.,
        "should have crossed the runway: {:?}",
        o.last
    );
    // S-turns at 49 m/s without brakes, weaving off both runway edges.
    let c = Case {
        brake: false,
        ..BASE
    };
    let mut leave = false;
    let mut sides = [false; 2];
    let o = run(c, 120 * 24, |i, s| {
        if sky_world::pavement(s[0], s[2]) == sky_world::Pavement::Outside && s[27] != 0. {
            sides[usize::from(s[0] > 1160.)] = true;
        }
        leave = sides[0] && sides[1];
        let _ = i;
        // Track an x target off the west edge, then off the east edge.
        let target = if sides[0] { 1240. } else { 1080. };
        let pedal = 0.03 * (target - f64::from(s[0])) - 0.25 * f64::from(s[3]);
        PilotInput {
            axes: [0., 0., pedal.clamp(-1., 1.)],
            ..Default::default()
        }
    });
    println!("WEAVE {:?} {:?} {sides:?}", o.end, o.last);
    assert!(leave, "the weave must reach grass on both sides");
    assert!(safe(&o), "{:?}", o.end);
    // Short hops: release 1.5–2.5 m above runway, taxi lane and infield.
    // A 5 m drop at this speed is a hard landing (see the hazard test).
    for (x, clearance) in [(1010., 2.5), (1160., 2.5), (1276., 1.5), (1316., 2.)] {
        let o = run(
            Case {
                x,
                clearance,
                sink: 0.5,
                ..BASE
            },
            120 * 40,
            idle,
        );
        println!("HOP {x} {clearance}: {:?} low {:.2}", o.end, o.low);
        assert_eq!(o.end, End::Landed);
    }
}

#[test]
fn hazards_still_end_the_flight() {
    let crash = |o: &Outcome| matches!(o.end, End::Ground | End::HardLanding | End::Water);
    let cases = [
        ("sink 9 m/s", Case { sink: 9., ..BASE }),
        (
            "5 m drop",
            Case {
                clearance: 5.,
                sink: 0.5,
                ..BASE
            },
        ),
        (
            "5 m drop grass",
            Case {
                clearance: 5.,
                sink: 0.5,
                x: 1010.,
                ..BASE
            },
        ),
        (
            "gear up",
            Case {
                gear: false,
                ..BASE
            },
        ),
        (
            "gear up grass",
            Case {
                gear: false,
                x: 1010.,
                ..BASE
            },
        ),
        ("bank 20°", Case { bank: 20., ..BASE }),
        (
            "bank 16° grass",
            Case {
                bank: 16.,
                x: 1010.,
                ..BASE
            },
        ),
        ("tail 17°", Case { pitch: 17., ..BASE }),
        (
            "nose 20° down",
            Case {
                pitch: -20.,
                sink: 3.,
                ..BASE
            },
        ),
        (
            "open sea",
            Case {
                x: 137.,
                z: 9380.,
                ..BASE
            },
        ),
        (
            "west lake",
            Case {
                x: -6800.,
                z: 4340.,
                ..BASE
            },
        ),
        (
            "far level ground",
            Case {
                x: -8692.,
                z: 5330.,
                ..BASE
            },
        ),
        (
            "far slope",
            Case {
                x: -8172.,
                z: 5650.,
                ..BASE
            },
        ),
    ];
    // Known structures and parked aircraft on level apron: the satellite
    // pier, a parked liner, the west terminal and a maintenance hangar.
    let structures = [
        ("satellite pier", 1400., 7200.),
        ("parked liner", 1330., 7300.),
        ("west terminal", 612., 6000.),
        ("hangar", 548., 6800.),
    ]
    .map(|(name, x, z)| (name, Case { x, z, ..BASE }));
    for (name, c) in cases.into_iter().chain(structures) {
        let o = run(c, 120 * 6, idle);
        println!("HAZARD {name}: {:?} t{} at {:?}", o.end, o.ticks, o.last);
        assert!(crash(&o), "{name}: {:?}", o.end);
    }
    let water = run(
        Case {
            x: 137.,
            z: 9380.,
            ..BASE
        },
        720,
        idle,
    );
    assert_eq!(water.end, End::Water);
    // Rolling west off the seawall without brakes is never safe.
    let c = Case {
        x: 520.,
        z: 6200.,
        heading: 270.,
        speed: 30.,
        brake: false,
        ..BASE
    };
    let o = run(c, 120 * 20, idle);
    println!("SEAWALL {:?} {:?}", o.end, o.last);
    assert!(crash(&o), "{:?}", o.end);
    // Taxiing east out of the gap between two stands into the pier.
    let c = Case {
        x: 1336.,
        z: 7338.,
        heading: 90.,
        speed: 12.,
        sink: 0.3,
        brake: false,
        ..BASE
    };
    let o = run(c, 120 * 20, idle);
    println!("PIER {:?} {:?}", o.end, o.last);
    assert_eq!(o.end, End::Ground, "{:?}", o.last);
    assert!(o.touched && o.last[0] > 1350., "{:?}", o.last);
}

#[test]
fn replays_keep_their_recorded_outcome() {
    // Pre-161 Sim/Arcade replays and Legacy still end on unpaved ground.
    for (mode, aero) in [
        (Profile::Arcade, Aerodynamics::Reference160),
        (Profile::Sim, Aerodynamics::Reference160),
        (Profile::Legacy, Aerodynamics::LocalFlow),
    ] {
        let o = run(
            Case {
                x: 1010.,
                mode,
                aero,
                ..BASE
            },
            120 * 6,
            idle,
        );
        assert_eq!(o.end, End::Ground, "{mode:?} {aero:?}");
        let o = run(Case { mode, aero, ..BASE }, 120 * 6, idle);
        assert!(
            !matches!(o.end, End::Ground | End::Water),
            "{mode:?} {aero:?} {:?}",
            o.end
        );
    }
}

#[test]
fn outcomes_are_repeatable() {
    let c = Case {
        x: 860.,
        z: 6800.,
        heading: 90.,
        ..BASE
    };
    let a = run(c, 120 * 20, idle);
    let b = run(c, 120 * 20, idle);
    assert_eq!((a.end, a.ticks, a.last), (b.end, b.ticks, b.last));
}

#[test]
fn full_pedal_rollout_never_drags_a_wingtip() {
    for speed in [8., 15., 25., 35., 49., 70.] {
        for amp in [1., 0.5] {
            let c = Case {
                speed,
                brake: false,
                ..BASE
            };
            let mut bank = 0f32;
            let o = run(c, 120 * 8, |i, s| {
                // Track bank from the attitude quaternion.
                let [x, y, z, w] = [s[9], s[10], s[11], s[12]];
                if s[27] != 0. {
                    bank = bank.max(
                        (-2. * (x * y + z * w))
                            .atan2(1. - 2. * (x * x + z * z))
                            .abs(),
                    );
                }
                PilotInput {
                    axes: [0., 0., amp * (f64::from(i) * 0.012).sin()],
                    ..Default::default()
                }
            });
            println!(
                "PEDAL {speed} {amp}: {:?} bank {:.2}°",
                o.end,
                bank.to_degrees()
            );
            assert!(safe(&o), "{speed} {amp}: {:?}", o.end);
            assert!(
                bank.to_degrees() < 5.,
                "{speed} {amp}: bank {}",
                bank.to_degrees()
            );
        }
    }
}

#[test]
fn approach_start_accepts_any_heading() {
    for heading in [0., 90., 180., 270., 33.] {
        let o = run(
            Case {
                heading,
                z: 6200.,
                speed: 60.,
                brake: true,
                ..BASE
            },
            120 * 2,
            idle,
        );
        assert!(o.touched && safe(&o), "{heading}: {:?}", o.end);
    }
}

#[test]
fn pedal_held_before_contact_through_braking_and_bounces() {
    let mut counts = [0usize; 2];
    for mode in [Profile::Sim, Profile::Arcade] {
        for (x, z) in [(1160., 7200.), (1010., 7200.), (1276., 7200.)] {
            for (speed, sink, clearance) in [(49., 2.5, 0.4), (70., 3., 0.4), (49., 0.3, 1.5)] {
                for weather in [0, 2] {
                    for side in [-1., 1.] {
                        for brake in [false, true] {
                            let c = Case {
                                mode,
                                x,
                                z,
                                speed,
                                sink,
                                clearance,
                                brake,
                                weather,
                                ..BASE
                            };
                            let o = run(c, if brake { 40 * 120 } else { 6 * 120 }, |_, _| {
                                PilotInput {
                                    axes: [0., 0., side],
                                    ..Default::default()
                                }
                            });
                            // Drifting off the east taxi lane onto the apron may
                            // reach the fire station; that must be a real footprint.
                            let blocked = o.obstacle;
                            counts[usize::from(blocked)] += 1;
                            assert!(o.touched && (safe(&o) || blocked), "{mode:?} x={x} v={speed} sink={sink} wx={weather} side={side} brake={brake} t={} at {:?} end={:?}", o.ticks, o.last, o.end);
                            if brake && !blocked {
                                assert_eq!(o.end, End::Landed);
                            }
                        }
                    }
                }
            }
        }
    }
    eprintln!("full pedal: clear={} obstacle={}", counts[0], counts[1]);
    assert_eq!(counts.iter().sum::<usize>(), 144);
}

fn player(c: Case) -> Flight {
    let mut flight = spawn(c);
    flight.set_interactive(true);
    flight
}
/// Roll out at closed throttle until the hold engages. The wheel brakes are
/// pressed after touchdown for as long as the speed exceeds `release`.
fn stop(flight: &mut Flight, release: f64, name: &str) -> crate::Frame {
    let mut brake = false;
    for _ in 0..120 * 90 {
        let f = flight
            .step(PilotInput {
                wheel_brake: brake,
                ..Default::default()
            })
            .unwrap();
        assert_eq!(f.end, End::Flying, "{name} t{}", f.tick);
        brake = f.state[27] != 0. && f.extra[6] > release;
        if flight.parked() {
            return f;
        }
    }
    panic!("{name}: never came to rest");
}

#[test]
fn a_player_can_stop_wait_and_take_off_again() {
    // Brake to a stop, or brake to taxi speed and let the aircraft coast.
    for (mode, weather, release, heading) in [
        (Profile::Arcade, 0, 0., 0.),
        (Profile::Arcade, 2, 28., 0.),
        (Profile::Sim, 0, 28., 0.),
        (Profile::Sim, 2, 0., 0.),
        (Profile::Legacy, 0, 0., 0.),
        (Profile::Legacy, 0, 12., 0.),
        (Profile::Arcade, 2, 0., 180.),
    ] {
        let name = format!("{mode:?} weather {weather} release {release} heading {heading}");
        let c = Case {
            mode,
            weather,
            heading,
            z: if heading == 0. { 7400. } else { 5000. },
            ..BASE
        };
        let mut flight = player(c);
        let at = stop(&mut flight, release, &name);
        println!("STOP {name}: t{} at {:?}", at.tick, &at.state[..3]);
        // Two minutes at closed throttle without a single control input.
        for i in 0..120 * 120 {
            let f = flight.step(PilotInput::default()).unwrap();
            assert_eq!(f.end, End::Flying, "{name}");
            assert!(flight.parked() && f.state[27] != 0., "{name} {i}");
            assert_eq!((f.state[0], f.state[2]), (at.state[0], at.state[2]));
            assert_eq!((f.state[3], f.state[5]), (0., 0.));
            assert!(
                (f.extra[10] - at.extra[10]).sin().abs() < 1e-5,
                "{name} {i}"
            );
            // The suspension settles within a few seconds of the stop.
            assert!(i < 600 || f.extra[6] < 0.05, "{name} {i}: {}", f.extra[6]);
        }
        // Low power against the wheel brakes stays put.
        for _ in 0..50 {
            flight
                .step(PilotInput {
                    throttle_rate: 0.45,
                    wheel_brake: true,
                    ..Default::default()
                })
                .unwrap();
            assert!(flight.parked(), "{name}");
        }
        let (fx, fz) = (at.extra[10].sin(), -at.extra[10].cos());
        let mut airborne = None;
        let mut before = [0f64; 2]; // speed, pitch
        for i in 0..120 * 40 {
            let f = flight
                .step(PilotInput {
                    keys: [i8::from(before[0] > 85. && before[1] < 0.14), 0, 0],
                    throttle_rate: 0.45,
                    ..Default::default()
                })
                .unwrap();
            assert_eq!(f.end, End::Flying, "{name} takeoff {i}");
            let along = f64::from(f.state[3]) * fx + f64::from(f.state[5]) * fz;
            assert!(along > -1e-4, "{name} rolled back {along}");
            before = [f.extra[6], f.extra[9]];
            if f.extra[7] > 30. {
                airborne = Some(i);
                break;
            }
        }
        println!("AGAIN {name}: airborne after {airborne:?} ticks");
        assert!(airborne.is_some(), "{name}: did not take off");
        assert!(!flight.parked());
    }
}

/// The automatic retard is for flight only. Holding the air brake from the
/// approach to a stop must not disturb the rollout, the parking hold, a
/// ground run-up or the next takeoff.
#[test]
fn battle_brake_allows_landing_parking_and_another_takeoff() {
    let mut flight = player(BASE);
    flight.enable_battle_aero();
    let mut touched = false;
    for _ in 0..120 * 90 {
        let f = flight
            .step(PilotInput {
                air_brake: true,
                wheel_brake: touched,
                ..Default::default()
            })
            .unwrap();
        assert_eq!(f.end, End::Flying, "t{}", f.tick);
        touched |= f.state[27] != 0.;
        if flight.parked() {
            break;
        }
    }
    assert!(touched && flight.parked());
    // On the wheels the lever works normally with the air brake still out.
    let mut last = None;
    for _ in 0..50 {
        last = Some(
            flight
                .step(PilotInput {
                    throttle_rate: 0.45,
                    air_brake: true,
                    wheel_brake: true,
                    ..Default::default()
                })
                .unwrap(),
        );
        assert!(flight.parked());
    }
    let last = last.unwrap();
    assert!(last.extra[0] > 0.18 && last.state[47] > 0.18);
    let mut before = [0f64; 2]; // speed, pitch
    for _ in 0..120 * 40 {
        let f = flight
            .step(PilotInput {
                keys: [i8::from(before[0] > 85. && before[1] < 0.14), 0, 0],
                throttle_rate: 0.45,
                ..Default::default()
            })
            .unwrap();
        assert_eq!(f.end, End::Flying, "takeoff t{}", f.tick);
        before = [f.extra[6], f.extra[9]];
        if f.extra[7] > 30. {
            return;
        }
    }
    panic!("did not take off again");
}

/// With power still set, the retard ends once the wheels are down: a tick
/// that starts airborne runs at idle, one that starts on the ground does not.
#[test]
fn battle_brake_returns_a_set_throttle_at_touchdown() {
    let mut flight = player(BASE);
    flight.enable_battle_aero();
    flight.lever.set(0.3);
    let (mut grounded, mut seen) = (false, [false; 2]);
    for _ in 0..240 {
        let f = flight
            .step(PilotInput {
                air_brake: true,
                ..Default::default()
            })
            .unwrap();
        assert_eq!(f.end, End::Flying, "t{}", f.tick);
        assert_eq!(f.extra[0], if grounded { 0.3 } else { 0. }, "t{}", f.tick);
        seen[usize::from(grounded)] = true;
        grounded = f.state[27] != 0.;
    }
    assert!(seen[0] && seen[1]);
}

/// The ground hold must not shorten a landing. An interactive rollout matches
/// the plain sky-aero one bit for bit, wheel brakes down to walking pace and
/// a fast unbraked roll at closed throttle alike.
#[test]
fn interactive_rollout_keeps_the_original_stopping_distance() {
    for mode in [Profile::Arcade, Profile::Sim, Profile::Legacy] {
        for speed in [49., 70.] {
            for weather in [0, 2] {
                // Legacy accepts only the runway: keep it to the calm case.
                if mode == Profile::Legacy && (speed > 49. || weather != 0) {
                    continue;
                }
                for brake in [true, false] {
                    let name = format!("{mode:?} {speed} weather {weather} brake {brake}");
                    let c = Case {
                        mode,
                        speed,
                        weather,
                        ..BASE
                    };
                    let (mut plain, mut live) = (spawn(c), player(c));
                    let (mut touched, mut landed) = (false, None);
                    for _ in 0..if brake { 120 * 40 } else { 120 * 5 } {
                        let input = PilotInput {
                            wheel_brake: brake && touched,
                            ..Default::default()
                        };
                        let a = plain.step(input).unwrap();
                        let b = live.step(input).unwrap();
                        assert_eq!(a.state, b.state, "{name} t{}", a.tick);
                        assert_eq!(b.end, End::Flying, "{name} t{}", a.tick);
                        touched |= a.state[27] != 0.;
                        if a.end != End::Flying {
                            landed = Some(a);
                            break;
                        }
                        assert!(brake || a.extra[6] > 35., "{name}: too slow to compare");
                    }
                    assert!(touched, "{name}");
                    if let Some(a) = landed {
                        assert_eq!(a.end, End::Landed, "{name}");
                        let z = a.state[2];
                        // Only the last 1.5 m/s remain once a recording ends.
                        let mut stopped = false;
                        for _ in 0..240 {
                            let f = live
                                .step(PilotInput {
                                    wheel_brake: true,
                                    ..Default::default()
                                })
                                .unwrap();
                            stopped = live.parked();
                            if stopped {
                                println!("MATCH {name}: t{} z {z} + {:.3}", a.tick, z - f.state[2]);
                                assert!((z - f.state[2]).abs() < 1., "{name}");
                                break;
                            }
                        }
                        assert!(stopped, "{name}: never parked");
                    }
                    assert_eq!(landed.is_some(), brake, "{name}");
                }
            }
        }
    }
}

#[test]
fn recordings_still_finish_and_can_be_resumed() {
    let mut flight = spawn(BASE);
    let mut last = None;
    for _ in 0..120 * 40 {
        let f = flight
            .step(PilotInput {
                wheel_brake: true,
                ..Default::default()
            })
            .unwrap();
        last = Some(f);
        if f.end != End::Flying {
            break;
        }
    }
    let last = last.unwrap();
    assert_eq!(last.end, End::Landed);
    assert!(!flight.parked());
    assert!(flight.step(PilotInput::default()).is_err());
    flight.set_interactive(true);
    let f = flight.step(PilotInput::default()).unwrap();
    assert_eq!((f.end, f.tick), (End::Flying, last.tick + 1));
    let at = stop(&mut flight, f64::INFINITY, "resumed");
    assert!((at.state[2] - last.state[2]).abs() < 2.);
}

#[test]
fn crashes_still_end_an_interactive_flight() {
    for (name, c, end) in [
        ("sink 9 m/s", Case { sink: 9., ..BASE }, None),
        (
            "gear up",
            Case {
                gear: false,
                ..BASE
            },
            None,
        ),
        ("bank 20", Case { bank: 20., ..BASE }, None),
        (
            "far level ground",
            Case {
                x: -8692.,
                z: 5330.,
                ..BASE
            },
            None,
        ),
        (
            "parked liner",
            Case {
                x: 1330.,
                z: 7300.,
                ..BASE
            },
            Some(End::Ground),
        ),
        (
            "open sea",
            Case {
                x: 137.,
                z: 9380.,
                ..BASE
            },
            Some(End::Water),
        ),
    ] {
        let mut flight = player(c);
        let o = drive(&mut flight, c, 720, idle);
        println!("PLAYER {name}: {:?}", o.end);
        match end {
            Some(end) => assert_eq!(o.end, end, "{name}"),
            None => assert!(
                matches!(o.end, End::Ground | End::HardLanding),
                "{name}: {:?}",
                o.end
            ),
        }
        // Declaring the flight interactive never revives a crash.
        flight.set_interactive(true);
        assert!(flight.step(PilotInput::default()).is_err(), "{name}");
    }
}
