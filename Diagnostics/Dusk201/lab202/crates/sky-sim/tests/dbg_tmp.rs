use sky_sim::{End, Flight, Launch, PilotInput, Profile, Start, FUEL};
#[test] fn weave() {
    let gy = 24.07f32;
    let mut f = Flight::new(Start { launch: Launch { xyz: [1160., gy + 2.4, 7400.], heading_deg: 0., speed: 49., ground_y: gy, grounded: false, fuel_fraction: FUEL[1], temperature_delta: 0. }, lever: 0., assisted: true, approach: true }).unwrap();
    f.set_profile(Profile::Arcade);
    for i in 0..1440u32 {
        let r = f.step(PilotInput { axes: [0., 0., (f64::from(i) * 0.012).sin()], ..Default::default() }).unwrap();
        if i % 10 == 0 || r.end != End::Flying {
            println!("t{i} x {:.1} y {:.3} z {:.1} v {:.1},{:.2},{:.1} gnd {} bank {:.2} pitch {:.2} hdg {:.1} yawrate {:.3} spd {:.1} end {:?}", r.state[0], r.state[1], r.state[2], r.state[3], r.state[4], r.state[5], r.state[27], r.extra[8].to_degrees(), r.extra[9].to_degrees(), r.extra[10].to_degrees(), r.state[7], r.extra[6], r.end);
        }
        if r.end != End::Flying { break; }
    }
}
