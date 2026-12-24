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

const MODES: [(Profile, Aerodynamics); 5] = [
    (Profile::Sim, Aerodynamics::LocalFlow),
    (Profile::Arcade, Aerodynamics::LocalFlow),
    (Profile::Sim, Aerodynamics::Reference160),
    (Profile::Arcade, Aerodynamics::Reference160),
    (Profile::Legacy, Aerodynamics::LocalFlow),
];

fn bits(s: &[f32]) -> Vec<u32> {
    s.iter().map(|v| v.to_bits()).collect()
}

/// Two flights in one process, stepped interleaved: only the instance that
/// asked for Arc 49 gets it, only in LocalFlow Sim/Arcade, only with the
/// feature. The default instance matches a flight stepped alone bit for bit.
#[test]
fn per_instance_arc49_in_one_process() {
    for (mode, aero) in MODES {
        for (speed, lever) in [(120., 1.0), (240., 0.72), (340., 1.0)] {
            let mut plain = flight(speed, lever, mode, aero);
            let mut arc = flight(speed, lever, mode, aero);
            assert!(!plain.arc49() && !arc.arc49());
            arc.set_arc49(true);
            assert!(arc.arc49());
            let mut alone = flight(speed, lever, mode, aero);
            let boosted = cfg!(feature = "arc49") && mode != Profile::Legacy
                && aero == Aerodynamics::LocalFlow;
            let mut p = Vec::new();
            let mut a = Vec::new();
            for tick in 0..120 {
                let fp = plain.step(PilotInput::default()).unwrap();
                let fa = arc.step(PilotInput::default()).unwrap();
                let fl = alone.step(PilotInput::default()).unwrap();
                assert_eq!(bits(&fp.state), bits(&fl.state), "{mode:?} {aero:?} t{tick}");
                let (sp, sa) = (fp.state, fa.state);
                if tick == 0 {
                    if boosted {
                        // Same start on the first tick: gross, ram drag and net
                        // thrust scale by the Arc 49 gain (substeps drift < 1e-4).
                        for c in [35, 51, 52] {
                            let want = sp[c] * 1.12;
                            let tol = 1e-4 * (sp[51].abs() + sp[52].abs()) + 1.;
                            assert!((sa[c] - want).abs() <= tol, "{mode:?} c{c} {} {want}", sa[c]);
                        }
                    } else {
                        assert_eq!(bits(&sp), bits(&sa), "{mode:?} {aero:?}");
                    }
                }
                p.push(sp);
                a.push(sa);
            }
            if !boosted {
                assert!(p.iter().zip(&a).all(|(x, y)| bits(x) == bits(y)));
            } else {
                // Arc 49 is faster after one second; Arc 07 is untouched.
                let v = |s: &sky_sim::Snapshot| (s[3] * s[3] + s[4] * s[4] + s[5] * s[5]).sqrt();
                assert!(v(&a[119]) > v(&p[119]), "{mode:?} {speed}");
            }
        }
    }
}

/// Switching back to false before the first tick restores Arc 07 exactly.
#[test]
fn arc49_off_is_arc07() {
    for (mode, aero) in MODES {
        let mut base = flight(240., 1.0, mode, aero);
        let mut back = flight(240., 1.0, mode, aero);
        back.set_arc49(true);
        back.set_arc49(false);
        for _ in 0..60 {
            let x = base.step(PilotInput::default()).unwrap().state;
            let y = back.step(PilotInput::default()).unwrap().state;
            assert_eq!(bits(&x), bits(&y));
        }
    }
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
