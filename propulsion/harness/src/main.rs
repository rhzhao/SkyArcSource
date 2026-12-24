//! Cross-build evidence: run with and without --features arc49 and diff.
use sky_replay::Scenario;
use sky_sim::*;
fn launch(alt: f32, speed: f32, grounded: bool) -> Launch {
    Launch { xyz: [137., alt, 9380.], heading_deg: 0., speed, ground_y: 0., grounded, fuel_fraction: FUEL[1], temperature_delta: 0. }
}
fn main() {
    println!("gain,{}", LIVE_NET_THRUST_GAIN);
    // 1. Taxi scenario from sky-replay dynamics test.
    for x in [744, 976, 1044, 1276] {
        let src=format!("skyarc-1,3,2400,{x},25.84,7000,0,0,0,24,1,0,1\n0,0,0,0,plus,-\n300,0,0,0,minus,-\n540,0,0,0,B,-");
        let s = Scenario::parse(&src).unwrap();
        let mut f = Flight::new(s.start).unwrap();
        f.set_profile(Profile::Sim);
        let mut out = vec![];
        for (i, inp) in s.inputs.into_iter().enumerate() {
            let t = f.step(inp).unwrap();
            if [1usize, 299, 480, 539, 700, 1000, 1439, 1500, 1600, 1700, 1800, 2399].contains(&i) {
                out.push(format!("t{i}:v={:.3},lever={:.3},net={:.0},thr={:.3},end={:?}", t.extra[6], t.extra[0], t.state[35], t.state[47], t.end));
            }
            if t.end != End::Flying { out.push(format!("END@{i} {:?}", t.end)); break; }
        }
        println!("taxi,{x},{}", out.join(" "));
    }
    // 2. Live LocalFlow tick-1 thrust and 10 s speed gain, several speeds and levers.
    for (mode, aero, tag) in [(Profile::Sim, Aerodynamics::LocalFlow, "SimLocal"), (Profile::Arcade, Aerodynamics::LocalFlow, "ArcLocal"), (Profile::Sim, Aerodynamics::Reference160, "SimRef160"), (Profile::Legacy, Aerodynamics::LocalFlow, "Legacy")] {
        for speed in [120f32, 240., 340., 450.] {
            for lever in [0.5f64, 0.8, 1.0, 1.2] {
                let mut f = Flight::new(Start { launch: launch(1400., speed, false), lever, assisted: true, approach: false }).unwrap();
                f.set_profile(mode); f.set_aerodynamics(aero);
                let mut first = None; let mut last = None; let mut h: u64 = 0xcbf29ce484222325;
                for i in 0..1200 {
                    let t = f.step(PilotInput::default()).unwrap();
                    for c in t.channels() { h = (h ^ c.to_bits()).wrapping_mul(0x100000001b3); }
                    if i == 0 { first = Some((t.state[35], t.state[51], t.state[52], t.state[53], t.state[47])); }
                    if t.end != End::Flying { break; }
                    last = Some((t.state[34], t.state[35], t.state[1]));
                }
                let (n0, g0, r0, ff0, thr) = first.unwrap(); let (tas, n, y) = last.unwrap();
                println!("flight,{tag},{speed},{lever},net0={n0:.2},gross0={g0:.2},ram0={r0:.2},fuel0={ff0:.5},thr={thr:.3},tas10={tas:.3},net10={n:.1},alt10={y:.1},hash={h:016x}");
            }
        }
    }
}
