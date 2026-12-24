use sky_lod::footprint::Governor;
// load(tolerance, frame) with a delay; reports last 6000 of 12000 frames.
fn run(delay: usize, shake: usize, load: &dyn Fn(f32, usize) -> f32) -> (usize, f32, f32, f32, f32) {
    let mut g = Governor::new(1e6, [0.5, 2.]);
    for k in 0..shake { g.update(if k % 2 == 0 { 1_080_000 } else { 930_000 }); }
    let mut late = vec![g.tolerance; delay.max(1)];
    let (mut turns, mut dir, mut over, mut sum, mut lo, mut hi, mut last) = (0, 0i32, 0usize, 0f64, 9f32, 0f32, g.tolerance);
    for f in 0..12000 {
        let l = load(late[0], f);
        let t = g.update((l * 1e6) as u64);
        late.remove(0); late.push(t);
        if f >= 6000 {
            let d = if t > last { 1 } else if t < last { -1 } else { 0 };
            if d != 0 && d != dir { turns += 1; dir = d; }
            if l > 1.0306 { over += 1 }
            sum += l as f64; lo = lo.min(t); hi = hi.max(t);
        }
        last = t;
    }
    (turns, over as f32 / 6000., (sum / 6000.) as f32, lo, hi)
}
fn main() {
    println!("smooth: any frame above +3% in the long run?");
    let mut bad = 0;
    for delay in 1..=8 { for shake in [0, 1, 2, 3, 5, 6, 7, 100] { for amp in [0.6f32, 0.8, 1.02, 1.05, 1.08, 1.2, 1.5, 1.7] { for e in [0.4f32, 0.85, 1.2, 1.8] {
        let need = amp.powf(1. / e); // tolerance that meets the target
        if !(0.5..=2.).contains(&need) { continue }
        let r = run(delay, shake, &|t, _| amp * t.powf(-e));
        if r.1 > 0. || r.0 > 0 { bad += 1; if bad < 12 { println!("delay {delay} shake {shake} amp {amp} e {e}: {r:?}"); } }
    }}}}
    println!("smooth cases with a problem: {bad}");
    println!("steps: low below 1.1, high above (turns, share over, mean, lo, hi)");
    for delay in [3, 5, 8] { for (low, high) in [(0.99, 1.035), (0.96, 1.04), (0.93, 1.08), (0.92, 1.2), (0.88, 1.08), (0.85, 1.2), (0.7, 1.4)] {
        println!("delay {delay} {low} {high}: {:?}", run(delay, 0, &|t, _| if t > 1.1 { low } else { high }));
    }}
    println!("breathing load independent of tolerance +-a, period p");
    for a in [0.02f32, 0.035, 0.05, 0.08] { for p in [2usize, 7, 30, 120, 600] {
        println!("a {a} p {p}: {:?}", run(3, 0, &|t, f| 1.1 * t.powf(-0.85) * (1. + a * (f as f32 / p as f32 * std::f32::consts::TAU).sin())));
    }}
}
