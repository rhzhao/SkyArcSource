//! Identical controls, independent solvers. Profile comparison is separate from Web parity.
use sky_replay::Scenario;
use sky_sim::{End, Flight, Profile};
use std::{env, fmt::Write, fs};
fn main() {
    let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../fixtures/inputs");
    let mut csv=String::from("name,profile,steps,first_wow_change,peak_normal_g,peak_added_side_g,settled_pitch_span_deg_s,vertical_at_contact,contact_peak_g,ground_speed_end,end\n");
    for name in [
        "00-skimming",
        "04-pitch",
        "06-yaw",
        "08-takeoff",
        "09-approach",
        "11-stick",
        "12-raw",
        "taxi",
        "rollout",
    ] {
        for profile in [Profile::Legacy, Profile::Sim, Profile::Arcade] {
            if name == "taxi" && profile == Profile::Legacy {
                continue;
            }
            let source=match name{
      "taxi" => "skyarc-1,3,1440,1276,25.84,7000,0,0,0,24,1,0,1\n0,0,0,0,plus,-\n300,0,0,0,minus,-\n540,0,0,0,B,-".into(),
      "rollout" => include_str!("../../../fixtures/lessons/rollout.csv").into(),
      _ => fs::read_to_string(root.join(format!("{name}.csv"))).unwrap(),
    };
            let scenario = Scenario::parse(&source).unwrap();
            let mut f = Flight::new(scenario.start).unwrap();
            f.set_profile(profile);
            let mut old = scenario.start.launch.grounded;
            let (mut low, mut high, mut peak, mut lat, mut touchdown, mut shock) =
                (1e5_f32, -1e5_f32, -100_f32, 0_f64, 0_f32, 0_f32);
            let mut edge = 0;
            let mut final_step = None;
            for &input in &scenario.inputs {
                let fr = f.step(input).expect("integrate");
                let a = &fr.state;
                let wow = a[27] > 0.5;
                if old != wow && edge == 0 {
                    edge = fr.tick;
                    touchdown = a[4];
                }
                if edge != 0 && fr.tick < edge + 48 && !scenario.start.launch.grounded {
                    shock = shock.max(a[17]);
                }
                old = wow;
                peak = peak.max(a[17]);
                lat = lat.max(fr.side_g.abs());
                if fr.tick as usize + 90 > scenario.inputs.len() {
                    low = low.min(a[6]);
                    high = high.max(a[6]);
                }
                if profile != Profile::Legacy {
                    assert_eq!((fr.side_g, fr.extra[2]), (0., 0.));
                }
                final_step = Some(fr);
                if fr.end != End::Flying {
                    break;
                }
            }
            let last = final_step.unwrap();
            let span = if high >= low {
                (high - low).to_degrees()
            } else {
                0.
            };
            let speed = last.extra[6];
            writeln!(csv,"{name},{profile:?},{},{edge},{peak:.3},{lat:.3},{span:.4},{touchdown:.3},{shock:.3},{speed:.3},{:?}",last.tick,last.end).unwrap();
        }
    }
    print!("{csv}");
    if let Some(path) = env::args_os().nth(1) {
        fs::write(path, csv).unwrap()
    }
}
