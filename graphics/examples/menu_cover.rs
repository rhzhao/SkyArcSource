use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};
fn main() {
    let target = std::env::args().nth(1).expect("menu_cover <output.png>");
    let cap = Capture::new([1440, 1080], 1);
    let mut s = Session::new(13, false);
    s.seek(920);
    let opt = Settings {
        camera: 1,
        orbit: -0.48,
        look: 0.09,
        time_of_day: TimeOfDay::Day,
        ..Default::default()
    };
    for _ in 0..3 {
        cap.render(&s, opt);
    }
    cap.shot(&s, opt, std::path::Path::new(&target));
}
