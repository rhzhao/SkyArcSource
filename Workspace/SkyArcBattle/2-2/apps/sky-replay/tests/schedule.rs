use sky_replay::Scenario;
use sky_sim::{clock::StepClock, Flight};
use std::time::Duration;

#[test]
fn graphics_schedule_cannot_move_an_input_edge_or_change_a_flight() {
    let schedules: &[&[u64]] = &[
        &[33_333_333],
        &[16_666_667],
        &[8_333_333],
        &[6_944_444],
        &[3_000_000, 0, 47_600_000, 4_000_000, 12_333_330, 102_600_000],
    ];
    for text in [
        include_str!("../../../fixtures/inputs/00-skimming.csv"),
        include_str!("../../../fixtures/inputs/07-power.csv"),
        include_str!("../../../fixtures/inputs/08-takeoff.csv"),
        include_str!("../../../fixtures/inputs/10-contact.csv"),
        include_str!("../../../fixtures/inputs/11-stick.csv"),
    ] {
        let s = Scenario::parse(text).unwrap();
        let base = s.simulate().unwrap();
        for pattern in schedules {
            let mut sim = Flight::new(s.start).unwrap();
            let mut time = StepClock::default();
            let mut tick = 0;
            for nanos in pattern.iter().cycle() {
                let frame = time.advance(Duration::from_nanos(*nanos));
                for _ in 0..frame.steps {
                    if tick == base.frames.len() {
                        break;
                    }
                    let f = sim.step(s.inputs[tick]).unwrap();
                    assert_eq!(
                        f.channels(),
                        base.frames[tick].channels(),
                        "tick {}",
                        tick + 1
                    );
                    tick += 1;
                }
                if tick == base.frames.len() {
                    break;
                }
            }
            assert_eq!(tick, base.frames.len());
        }
    }
}
