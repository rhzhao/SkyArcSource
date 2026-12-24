use sky_replay::{Run, Scenario};
use sky_sim::{End, Flight, HZ};
use std::{fs, path::Path};

fn case(id: &str) -> Scenario {
    let base = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../fixtures/inputs");
    Scenario::parse(&fs::read_to_string(base.join(format!("{id}.csv"))).unwrap()).unwrap()
}
fn replay(id: &str) -> Run {
    case(id).simulate().unwrap()
}

#[test]
fn thirty_seconds_inside_the_spray_layer() {
    let r = replay("00-skimming");
    assert_eq!(r.frames.len(), 30 * HZ as usize);
    let mut saw = [false; 2];
    for (i, f) in r.frames.iter().enumerate() {
        let a = f.channels();
        assert_eq!(f.tick as usize, i + 1);
        assert_eq!(f.end, End::Flying);
        assert!(a[1] > 4. && a[1] < 18. && a[90] > 0.);
        assert_eq!(a[1], a[83]);
        if a[84] > 0.22 {
            assert!(a[92] > a[91]);
            saw[0] = true;
        }
        if a[84] < -0.22 {
            assert!(a[91] > a[92]);
            saw[1] = true;
        }
    }
    assert_eq!(saw, [true, true]);
    assert!(r.frames[0].state[2] - r.frames.last().unwrap().state[2] > 7500.);
}
#[test]
fn independent_replays_repeat_bit_for_bit() {
    let input = case("00-skimming");
    let a = input.simulate().unwrap().encode();
    let b = input.simulate().unwrap().encode();
    assert_eq!(a.len(), 24 + 3600 * 772);
    assert!(a == b);
}
#[test]
fn neutral_exit_and_touch_are_distinct() {
    let n = replay("01-level");
    let cutoff = n.frames.iter().find(|f| f.channels()[90] == 0.).unwrap();
    assert!(cutoff.state[1] >= 20.);
    assert_eq!(cutoff.end, End::Flying);
    let s = case("10-contact");
    let mut sim = Flight::new(s.start).unwrap();
    for i in s.inputs {
        let f = sim.step(i).unwrap();
        if f.tick == 1157 {
            assert_eq!(f.end, End::Water);
            assert_eq!(f.channels()[90], 0.);
        } else {
            assert_eq!(f.end, End::Flying)
        }
    }
    assert!(sim.step(Default::default()).is_err());
}
#[test]
fn runway_transitions_match_recorded_ticks() {
    for (id, tick, wheels) in [("08-takeoff", 1161, 0.), ("09-approach", 442, 1.)] {
        let run = replay(id);
        let changes: Vec<_> = run
            .frames
            .windows(2)
            .filter(|w| w[0].state[27] != w[1].state[27])
            .map(|w| (w[1].tick, w[1].state[27]))
            .collect();
        assert_eq!(changes, [(tick, wheels)]);
    }
}
#[test]
fn control_assist_is_active_and_switchable() {
    let assisted = replay("11-stick");
    let raw = replay("12-raw");
    assert!(raw.frames.iter().all(|f| f.channels()[78] == 0.));
    assert!(assisted.frames.iter().any(|f| f.channels()[78] > 0.5));
    for (a, r) in assisted.frames.iter().zip(raw.frames.iter()) {
        assert_eq!(a.channels()[89], r.channels()[89]);
        assert_eq!(a.channels()[87], r.channels()[87]);
    }
}
#[test]
fn automatic_and_manual_power() {
    let r = replay("07-power");
    assert_eq!(r.frames[0].channels()[76], 1.);
    assert_eq!(r.frames[15].channels()[76], 1.2);
    assert_eq!(r.frames[60].state[63], 1.);
    assert_eq!(r.frames[268].state[63], 0.);
    assert_eq!(r.frames[220].channels()[88], 1.);
    assert_eq!(r.frames[375].channels()[88], 0.);
}
