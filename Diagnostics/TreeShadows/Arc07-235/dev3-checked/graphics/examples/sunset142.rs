//! Matched low-sun views, each with its own single-period terrain masks.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};

fn main() {
    let dir = std::env::args().nth(1).expect("sunset142 <out> [dusk]");
    let dusk = std::env::args().nth(2).as_deref() == Some("dusk");
    let time = if dusk {
        TimeOfDay::Dusk
    } else {
        TimeOfDay::Sunset
    };
    std::fs::create_dir_all(&dir).unwrap();
    let cap = Capture::for_period([1600, 1000], 1, time);
    let mut s = Session::quadcopter(1);
    for (i, (x, y, z, bearing, down)) in [
        (860., 580., 7650., -23., -1.),
        (3112., 12., 9224., 9., 19.),
        (-6300., 1200., 5320., -41., -3.),
        (-6820., 748., 3294., 40., 22.),
        (9050., 1580., -7500., 118., 5.),
        (137., 8.6, 9380., -15., 4.),
        (-7280., 746., 5432., 115., 18.),
    ]
    .into_iter()
    .enumerate()
    {
        for f in &mut s.frames {
            f.tick = if i == 3 { 1 } else { 124 };
            f.state[..3].copy_from_slice(&[x, y, z]);
        }
        let settings = Settings {
            camera: 0,
            orbit: -f32::to_radians(bearing),
            look: 0.17 - f32::to_radians(down),
            time_of_day: time,
            ..Default::default()
        };
        let name = format!("{:02}.png", i + 1);
        cap.shot(&s, settings, &std::path::Path::new(&dir).join(name));
    }
}
