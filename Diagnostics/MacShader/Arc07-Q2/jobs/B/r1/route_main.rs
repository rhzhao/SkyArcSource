//! Offline driver: route_main <dir>. Reads NN.v / NN.i written by pages.py.
#[path = "route.rs"] mod route;
use std::{env, fs, time::Instant};
fn main() {
    let dir = env::args().nth(1).unwrap();
    println!("page,spacing_m,groups,f_calls,fb_calls,clean,held,clean_pct,held_pct,fb,scan_ms");
    for page in 1..=22 {
        let v = fs::read(format!("{dir}/{page:02}.v")).unwrap();
        let i: Vec<u32> = fs::read(format!("{dir}/{page:02}.i")).unwrap()
            .chunks_exact(4).map(|b| u32::from_le_bytes(b.try_into().unwrap())).collect();
        let t = Instant::now();
        let d = route::select(&v, &i).unwrap();
        let ms = t.elapsed().as_secs_f64() * 1e3;
        if i.iter().all(|&x| x < 65536) {
            let short: Vec<u16> = i.iter().map(|&x| x as u16).collect();
            assert_eq!(route::select16(&v, &short).unwrap(), d);
        }
        for (c, s) in d.calls.iter().zip(route::SPACING_M) {
            let p = |x: u64| 100. * x as f64 / c.f as f64;
            println!("{page},{s},{},{},{},{},{},{:.2},{:.2},{},{ms:.2}", c.groups, c.f, c.fb, c.clean, c.held, p(c.clean), p(c.held), u8::from(d.fb));
        }
    }
}
