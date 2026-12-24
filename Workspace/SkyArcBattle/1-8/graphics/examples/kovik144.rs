//! Reproducible city survey. Each station has a stable public image number.
//! Enter a drone camera position (x, altitude, z), compass bearing and pitch.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};
fn main() {
    let mut args = std::env::args().skip(1);
    let dir = std::path::PathBuf::from(
        args.next()
            .expect("kovik144 <output-directory> [shot numbers]"),
    );
    std::fs::create_dir_all(&dir).unwrap();
    let selected: Vec<usize> = args.map(|v| v.parse().unwrap()).collect();
    let mut s = Session::quadcopter(1);
    let mut cap = None;
    let mut period = None;
    for (i, (x, y, z, bearing, down)) in [
        (200., 1710., -715., 42., 32.),
        (1595., 71., -2575., -17., 19.),
        (1811., 66., -2480., 196., 13.),
        (2531., 128., -3380., -41., 8.),
        (716., 141., -3660., 42., 18.),
        (3701., 84., -3444., 49., 16.),
        (1480., 215., -3335., 56., 26.),
        (2322., 159., -2310., -37., 19.),
        (2530., 101., -2000., -54., 19.),
        (1106., 146., -2260., 19., 18.),
        (288., 233., -2650., 42., 21.),
        (1545., 117., -4545., 68., 13.),
        (1118., 98., -3325., 122., 14.),
        (2686., 142., -3408., -56., 13.),
    ]
    .into_iter()
    .enumerate()
    {
        if !selected.is_empty() && !selected.contains(&(i + 1)) {
            continue;
        }
        let next = match i + 1 {
            13 => TimeOfDay::Sunset,
            14 => TimeOfDay::Night,
            _ => TimeOfDay::Day,
        };
        if period != Some(next) {
            drop(cap.take());
            cap = Some(Capture::for_period([1920, 1200], 4, next));
            period = Some(next);
        }
        for f in &mut s.frames {
            f.state[..3].copy_from_slice(&[x, y, z]);
        }
        let opt = Settings {
            camera: 0,
            orbit: -f32::to_radians(bearing),
            look: 0.17 - f32::to_radians(down),
            time_of_day: next,
            ..Default::default()
        };
        cap.as_ref()
            .unwrap()
            .shot(&s, opt, &dir.join(format!("{:02}.png", i + 1)));
    }
}
