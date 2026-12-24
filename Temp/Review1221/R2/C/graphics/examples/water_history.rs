//! Compare exactly the same high night frame after a bright and dark reflection.
//! Run on Metal via cargo run --release -p sky-arc --example water_history.
use sky_arc::{
    capture::Capture,
    gpu::{Settings, TimeOfDay},
    session::Session,
};
fn main() {
    let cap = Capture::new([800, 540], 1);
    let mut s = Session::new(5, false);
    s.seek(12);
    let mut opt = Settings {
        camera: 1,
        look: 22f32.to_radians(),
        time_of_day: TimeOfDay::Night,
        ..Default::default()
    };
    for rays in [false, true] {
        s.rays = rays;
        let mut sample = |low_time| {
            for frame in &mut s.frames {
                frame.state[1] = 45.;
            }
            opt.time_of_day = low_time;
            cap.render(&s, opt);
            for frame in &mut s.frames {
                frame.state[1] = 2171.;
            }
            opt.time_of_day = TimeOfDay::Night;
            cap.render(&s, opt)
        };
        sample(TimeOfDay::Night);
        let day = sample(TimeOfDay::Day);
        let night = sample(TimeOfDay::Night);
        let delta: usize = day
            .iter()
            .zip(&night)
            .map(|(x, y)| x.abs_diff(*y) as usize)
            .sum();
        let mae = delta as f32 / day.len() as f32;
        println!("RT {rays} high water, prior mirror day vs night, mean byte error {mae}");
        assert!(mae < 0.1);
    }
}
