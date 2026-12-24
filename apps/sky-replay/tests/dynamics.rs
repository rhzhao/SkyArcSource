use sky_replay::Scenario;
use sky_sim::{End, Flight, Frame, Profile};

fn run(input: &str, mode: Profile) -> Vec<Frame> {
    let s = Scenario::parse(input).unwrap();
    let mut f = Flight::new(s.start).unwrap();
    f.set_profile(mode);
    let mut history = Vec::new();
    for i in s.inputs {
        let t = f.step(i).unwrap();
        assert!(t.channels().iter().all(|x| x.is_finite()));
        if mode != Profile::Legacy {
            assert_eq!(t.side_g, 0.);
            assert_eq!(t.extra[2], 0.);
            assert_eq!(&t.channels()[6..9], &t.channels()[79..82]);
        }
        history.push(t);
        if t.end != End::Flying {
            break;
        }
    }
    history
}
#[test]
fn neutral_stick_and_independent_yaw_load() {
    let yaw = include_str!("../../../fixtures/inputs/06-yaw.csv");
    let release = include_str!("../../../fixtures/inputs/12-raw.csv");
    let span = |mode| {
        let r = run(release, mode);
        let q = &r[462..552];
        let pitch = || q.iter().map(|t| t.state[6].to_degrees());
        pitch().fold(-999., f32::max) - pitch().fold(999., f32::min)
    };
    assert!(span(Profile::Legacy) > 8.);
    assert!(run(yaw, Profile::Legacy)
        .iter()
        .any(|f| f.side_g.abs() > 24.));
    for mode in [Profile::Arcade, Profile::Sim] {
        assert!(span(mode) < 0.75);
        run(yaw, mode);
    }
}
#[test]
fn takeoff_roundout_and_stop() {
    let start = include_str!("../../../fixtures/inputs/08-takeoff.csv");
    let mut landing =
        include_str!("../../../fixtures/inputs/09-approach.csv").replace("8,1160,", "8,3500,");
    landing.push_str("\n470,0,0,0,B+minus+X,-\n");
    for mode in [Profile::Sim, Profile::Arcade] {
        let climb = run(start, mode);
        assert_eq!(climb.last().unwrap().end, End::Flying);
        assert!(climb[1500].extra[7] > 3. && climb[1500].state[27] == 0.);
        let frames = run(landing.trim().replace("\n\n", "\n").as_str(), mode);
        assert_eq!(frames.last().unwrap().end, End::Landed);
        let contact = frames.iter().position(|t| t.state[27] > 0.).unwrap();
        let peak = frames[contact..contact + 48]
            .iter()
            .map(|t| t.state[17])
            .fold(0., f32::max);
        assert!(peak < if mode == Profile::Arcade { 4. } else { 7. });
    }
}
#[test]
fn taxi_both_sides_and_stop() {
    for x in [744, 976, 1044, 1276] {
        let src=format!("skyarc-1,3,1680,{x},25.84,7000,0,0,0,24,1,0,1\n0,0,0,0,plus,-\n300,0,0,0,minus,-\n540,0,0,0,B,-");
        let h = run(&src, Profile::Sim);
        assert_eq!(h.len(), 1680);
        assert!(h[480].extra[6] > 5.);
        // Identical pedal timing, but Arc 49 reaches 27.5 m/s before braking
        // and still has ~1.1 m/s at 12 s. Check both the approach and the hold.
        let stop = if sky_sim::LIVE_NET_THRUST_GAIN > 1.0 {
            assert!((26.0..29.0).contains(&h[539].extra[6]));
            assert!(h[1439].extra[6] < 1.3);
            1559
        } else {
            1439
        };
        assert!(h[stop..].iter().all(|t| t.extra[6] < 0.3));
    }
}
