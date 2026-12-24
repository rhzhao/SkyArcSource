//! Arc 49 build switch. The engine scaling itself is measured in sky-aero.
use sky_sim::{
    Aerodynamics, End, Flight, Launch, PilotInput, Profile, Start, FUEL, LIVE_NET_THRUST_GAIN,
};

fn flight(speed: f32, lever: f64, mode: Profile, aero: Aerodynamics) -> Flight {
    let mut f = Flight::new(Start {
        launch: Launch {
            xyz: [137., 1400., 9380.],
            heading_deg: 0.,
            speed,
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
    f.set_aerodynamics(aero);
    f
}

#[test]
fn feature_reaches_the_engine() {
    let want = 1.0;
    assert_eq!(LIVE_NET_THRUST_GAIN, want);
}

/// Military and afterburner from slow to supersonic stay finite in every
/// profile. Net thrust (35) is still gross (51) minus ram drag (52).
#[test]
fn live_and_replay_profiles_stay_consistent() {
    for (mode, aero) in [
        (Profile::Sim, Aerodynamics::LocalFlow),
        (Profile::Arcade, Aerodynamics::LocalFlow),
        (Profile::Sim, Aerodynamics::Reference160),
        (Profile::Legacy, Aerodynamics::LocalFlow),
    ] {
        for speed in [120., 240., 340., 450.] {
            for lever in [0.72, 1.0] {
                let mut f = flight(speed, lever, mode, aero);
                for _ in 0..240 {
                    let fr = f.step(PilotInput::default()).unwrap();
                    assert_eq!(fr.end, End::Flying);
                    let s = fr.state;
                    assert!(fr.channels().iter().all(|x| x.is_finite()));
                    let tol = 1e-5 * (s[51].abs() + s[52].abs()) + 1.;
                    assert!((s[35] - (s[51] - s[52])).abs() <= tol);
                }
            }
        }
    }
}
