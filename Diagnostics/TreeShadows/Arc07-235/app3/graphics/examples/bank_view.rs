//! Fixed river inspection views. 06–08 are the public gallery.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};
fn main() {
    let cap = Capture::new([1600, 1000], 1);
    let mut s = Session::quadcopter(1);
    let dir = std::env::args()
        .nth(1)
        .expect("bank_view <output-directory>");
    std::fs::create_dir_all(&dir).unwrap();
    for (i, (x, y, z, bearing, down)) in [
        (2530., 1550., -2290., 0., 83.),
        (2950., 41., -2620., -136., 15.),
        (1680., 176., -2418., -77., 31.),
        (3430., 234., -2660., 95., 30.),
        (2850., 190., -2490., 0., 78.),
        (1750., 202., -2490., 0., 78.),
        (1950., 32., -2508., 105., 12.),
        (2340., 138., -2390., 0., 80.),
        (2950., 41., -2620., -136., 15.),
    ]
    .into_iter()
    .enumerate()
    {
        for f in &mut s.frames {
            f.state[..3].copy_from_slice(&[x, y, z]);
        }
        let opt = Settings {
            camera: 0,
            orbit: -f32::to_radians(bearing),
            look: 0.17 - f32::to_radians(down),
            time_of_day: if i == 8 {
                TimeOfDay::Night
            } else {
                TimeOfDay::Day
            },
            ..Default::default()
        };
        cap.shot(
            &s,
            opt,
            &std::path::Path::new(&dir).join(format!("{:02}.png", 6 + i)),
        );
    }
}
