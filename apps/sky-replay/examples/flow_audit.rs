//! Paired CPU test on the same game, terrain, inputs and weather. No GPU.
use sky_replay::Scenario;
use sky_sim::{Aerodynamics, End, Profile};
use std::{hint::black_box, time::Instant};
const CASES: [(&str, &str); 4] = [
    (
        "sea",
        include_str!("../../../fixtures/inputs/00-skimming.csv"),
    ),
    ("yaw", include_str!("../../../fixtures/inputs/06-yaw.csv")),
    (
        "takeoff",
        include_str!("../../../fixtures/inputs/08-takeoff.csv"),
    ),
    (
        "approach",
        include_str!("../../../fixtures/inputs/09-approach.csv"),
    ),
];
fn main() {
    println!("case,weather,run,version,ticks,ns_per_tick,end,speed_mps,peak_slip_deg,mean_drag_n,min_altitude_m");
    for (name, text) in CASES {
        let scenario = Scenario::parse(text).unwrap();
        for weather in [0, 2] {
            for run in 0..=10 {
                for i in 0..2 {
                    let mut f = scenario.spawn().unwrap();
                    let variant = if (run + i) % 2 == 0 {
                        Aerodynamics::Reference160
                    } else {
                        Aerodynamics::LocalFlow
                    };
                    f.set_profile(Profile::Sim);
                    f.set_aerodynamics(variant);
                    f.set_weather(weather);
                    let mut peak = 0f32;
                    let mut drag = 0f64;
                    let mut low = f32::MAX;
                    let mut last = None;
                    let start = Instant::now();
                    for input in &scenario.inputs {
                        let frame = black_box(f.step(*input).unwrap());
                        peak = peak.max(frame.state[19].abs().to_degrees());
                        drag += frame.state[20] as f64;
                        low = low.min(frame.state[1]);
                        last = Some(frame);
                        if frame.end != End::Flying {
                            break;
                        }
                    }
                    let elapsed = start.elapsed().as_nanos();
                    let frame = last.unwrap();
                    let n = frame.tick;
                    if run > 0 {
                        println!("{name},{weather},{run},{variant:?},{n},{},{:?},{:.4},{peak:.4},{:.3},{low:.4}",elapsed/u128::from(n),frame.end,frame.extra[6],drag/f64::from(n));
                    }
                }
            }
        }
    }
}
