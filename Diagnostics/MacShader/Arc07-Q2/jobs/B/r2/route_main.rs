//! Offline table for route.rs. route_main <dir of NN.v and NN.i>, as written by
//! B/r1/pages.py (u32 indices). File numbers label rows and are not an input.
#[path = "route.rs"]
#[allow(dead_code)]
mod route;
fn main() {
    let dir = std::env::args().nth(1).unwrap();
    println!("page,windows,both,both_pct,wall_triangles,r2,scan_ms");
    for page in 1..=22 {
        let read = |x: &str| std::fs::read(format!("{dir}/{page:02}.{x}")).unwrap();
        let (v, i) = (read("v"), read("i"));
        let t = std::time::Instant::now();
        let d = route::select_raw(&v, &i, 4).unwrap();
        let ms = t.elapsed().as_secs_f64() * 1e3;
        println!("{page},{},{},{:.2},{},{},{ms:.2}", d.windows, d.both, 100. * d.both as f64 / d.windows as f64, d.walls, u8::from(d.fb));
    }
}
