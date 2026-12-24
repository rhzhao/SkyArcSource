//! Two repeatable chase camera angles, no HUD or post-capture edits.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};
fn main() {
    let dir = std::env::args().nth(1).expect("night_gallery <directory>");
    let cap = Capture::new([1920, 1350], 1);
    for (name, demo, tick, orbit, elevation) in [
        ("976-bay", 13, 1820, 38f32, 4f32),
        ("977-towers", 19, 507, -19f32, 8f32),
    ] {
        let mut s = Session::new(demo, false);
        s.seek(tick);
        let opt = Settings {
            camera: 1,
            orbit: orbit.to_radians(),
            look: elevation.to_radians(),
            time_of_day: TimeOfDay::Night,
            ..Default::default()
        };
        cap.render(&s, opt);
        cap.shot(
            &s,
            opt,
            &std::path::Path::new(&dir).join(format!("{name}.png")),
        );
    }
}
