//! Game input regression. These are response measurements, not aircraft reference data.
use sky_sim::{End, Flight, Launch, PilotInput, Profile, Start, FUEL};
fn sweep(mode: Profile, speed: f32, axis: usize, stick: f64, altitude: f32) -> [f32; 5] {
    let mut flight = Flight::new(Start {
        launch: Launch {
            xyz: [137., altitude, 9380.],
            heading_deg: 0.,
            speed,
            ground_y: 0.,
            grounded: false,
            fuel_fraction: FUEL[1],
            temperature_delta: 0.,
        },
        lever: 0.72,
        assisted: true,
        approach: false,
    })
    .unwrap();
    flight.set_profile(mode);
    let mut out = [0f32; 5];
    for i in 0..300 {
        let mut input = PilotInput::default();
        if (60..180).contains(&i) {
            input.axes[axis] = stick;
        }
        let f = flight.step(input).unwrap();
        assert_eq!(f.end, End::Flying);
        assert!(f.channels().iter().all(|x| x.is_finite()));
        let rate = f.state[if axis == 0 { 6 } else { 8 }].to_degrees();
        let norm = f.state[9..=12].iter().map(|x| x * x).sum::<f32>();
        assert!((norm - 1.).abs() < 0.001);
        if i == 60 {
            out[0] = f.state[16]
        }
        if (60..180).contains(&i) {
            out[1] = out[1].max(rate.abs());
            out[2] += rate / 120.;
            out[3] = out[3].max(f.state[17].abs());
        }
        if i >= 270 {
            out[4] = out[4].max(rate.abs());
        }
    }
    out
}
#[test]
fn speed_sweep() {
    for mode in [Profile::Arcade, Profile::Sim] {
        for alt in [1400., 7400.] {
            for speed in [240., 285., 305., 325., 335., 345., 360., 395., 455., 515.] {
                for axis in 0..2 {
                    let a = sweep(mode, speed, axis, 1., alt);
                    let b = sweep(mode, speed, axis, -1., alt);
                    let half = sweep(mode, speed, axis, 0.5, alt);
                    println!("SWEEP,{mode:?},{alt},{speed},{axis},{:.3},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2},{:.2}",a[0],a[1],a[2],a[3],a[4],b[2],half[2],b[4]);
                    assert!(a[2] * b[2] < 0.);
                    if a[0] > 0.9 {
                        let part = (half[2] / a[2]).abs();
                        assert!(part > 0.25 && part < 0.85, "half travel {part}");
                        if axis == 1 {
                            assert!((a[2] + b[2]).abs() < 0.5 && a[4] < 1.);
                        }
                    }
                }
            }
        }
    }
}
