// Offscreen test and isolated phone experiment only.
// Each pose is integrated from the same runway-relative initial state.
// Do not mutate the flight snapshot after the integrator has stepped.
impl Session {
    pub(crate) fn touchdown_sample(x: f32, ticks: u32) -> Self {
        use sky_sim::{Launch, Start, FUEL};
        let z = 6850.;
        let y = sky_world::relief::floor(f64::from(x), f64::from(z)) as f32;
        let mut s = Self::new(14, true);
        s.flight = Flight::new(Start {
            launch: Launch {
                xyz: [x, y + 2.7, z],
                heading_deg: 0.,
                speed: 49.,
                ground_y: y,
                grounded: false,
                fuel_fraction: FUEL[1],
                temperature_delta: 0.,
            },
            lever: 0.,
            assisted: true,
            approach: true,
        })
        .unwrap();
        s.flight.set_profile(Profile::Arcade);
        s.mist.clear();
        s.frames.clear();
        s.pulse = Default::default();
        s.wheel = 0.;
        s.blend = 1.;
        let mut brake = false;
        for _ in 0..ticks {
            s.tick(PilotInput {
                wheel_brake: brake,
                ..Default::default()
            });
            brake |= s.cur().state[27] > 0.5;
            if s.finished() {
                break;
            }
        }
        assert!(matches!(s.cur().end, End::Flying | End::Landed));
        s
    }
}
