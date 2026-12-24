//! Fixed, matched viewpoints for the western mainland and south sound.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};

fn main() {
    let dir = std::env::args().nth(1).expect("terrain140 <out> [before]");
    let base = if std::env::args().nth(2).as_deref() == Some("before") {
        1
    } else {
        2
    };
    std::fs::create_dir_all(&dir).unwrap();
    let cap = Capture::new([1600, 1000], 1);
    let mut s = Session::quadcopter(1);
    for (i, (x, y, z, bearing, down)) in [
        (-18550., 3100., 3000., -88., 47.),
        (2030., 1040., 21145., 67., 38.),
        (4160., 710., 22000., -9., 25.),
    ]
    .into_iter()
    .enumerate()
    {
        for f in &mut s.frames {
            f.state[..3].copy_from_slice(&[x, y, z]);
        }
        let settings = Settings {
            camera: 0,
            orbit: -f32::to_radians(bearing),
            look: 0.17 - f32::to_radians(down),
            time_of_day: TimeOfDay::Day,
            ..Default::default()
        };
        cap.shot(
            &s,
            settings,
            &std::path::Path::new(&dir).join(format!("{:02}.png", base + i * 2)),
        );
    }
}
