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

#[test]
fn drawn_gear_follows_the_interpolated_airport_surface() {
    for x in [1160., 1276., 1233.] {
        for tick in [1, 13, 21, 25, 29, 33, 41, 53, 73, 97, 121, 157, 237, 4800] {
            let s = Session::touchdown_sample(x, tick);
            let a = s.sample();
            let wheel = a.visual_gear(Some(&s));
            assert_eq!(wheel[3], a.wheel[3]);
            for (i, (x, y, z, r)) in [
                (0., -1.8, -5.13, 0.30),
                (-2.17, -1.6, 1.02, 0.4),
                (2.17, -1.6, 1.02, 0.4),
            ]
            .into_iter()
            .enumerate()
            {
                let hub = a.p + a.q * Vec3::new(x, y + wheel[i], z);
                let floor = sky_world::relief::surface(hub.x.into(), hub.z.into()) as f32;
                let gap = hub.y - floor - r;
                assert!(gap >= -0.003, "{tick} wheel {i} penetrated {gap}");
                if tick >= 41 {
                    assert!(gap.abs() < 0.003, "{tick} wheel {i} clearance {gap}");
                }
                if tick == 1 {
                    assert!(gap > 0.5);
                }
            }
        }
    }
}
