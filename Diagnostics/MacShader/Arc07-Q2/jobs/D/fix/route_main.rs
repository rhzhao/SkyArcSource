//! Offline driver: route_main <dir>. Reads the NN.v / NN.i page bytes written by B/r1/pages.py.
#[path = "route.rs"] mod route;
fn main() {
    let dir = std::env::args().nth(1).unwrap();
    println!("page,day,dusk");
    for page in 1..=22 {
        let read = |x| std::fs::read(format!("{dir}/{page:02}.{x}")).unwrap();
        let g = route::Glass::read(&read("v"), &read("i"), 4).expect("known upload");
        println!("{page},{:.6},{:.6}", g.idle_share([0.63, 0.92, 0.42]), g.idle_share([-0.46, 0.162, -1.]));
    }
}
