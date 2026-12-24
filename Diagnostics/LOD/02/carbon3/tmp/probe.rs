#[path = "/Volumes/SkyArcStorage/Diagnostics/LOD/02/review6/src/footprint.rs"]
mod footprint;
use footprint::Governor;

fn relaxed(k: u32, mut gain: f32) -> f32 {
    for _ in 0..k {
        gain /= 1.05f32;
    }
    gain
}

fn fit_ratio(asked: f32, used: f32) -> f32 {
    asked / used
}

fn sim_frame(tau: f32, demand_1px: f32, cap: u32) -> (u32, u32, f32, u32) {
    let scale = 1530.0f32;
    let g0 = if tau == 0.0 { f32::INFINITY } else { scale / tau };
    let tris_at = |g: f32| -> u32 {
        if !g.is_finite() {
            7_430_000
        } else {
            let eff_tau = scale / g;
            (demand_1px * eff_tau.powf(-0.9)) as u32
        }
    };
    let wanted = tris_at(g0);
    if wanted <= cap {
        return (wanted, wanted, tau, 0);
    }
    let mut s = 0u32;
    while s + 1 < 48 && tris_at(relaxed(s + 1, g0)) > cap {
        s += 1;
    }
    let used = relaxed(s + 1, g0);
    let post = tris_at(used);
    (wanted, post, scale / used, s + 1)
}

fn main() {
    // 1. tau = 0 (gain = +INF) and extreme small gains
    for &(label, asked) in &[
        ("tau=0 (+inf)", f32::INFINITY),
        ("tau=1 (1530)", 1530.0f32),
        ("subnormal 1e-44", 1e-44f32),
        ("min subnormal", f32::from_bits(1)),
        ("zero (tau=+inf)", 0.0f32),
    ] {
        let used1 = relaxed(1, asked);
        let used48 = relaxed(48, asked);
        println!(
            "{label:16}: asked={asked:e} step1={used1:e} step48={used48:e} fit_no_overflow={} fit_step48={}",
            fit_ratio(asked, asked),
            fit_ratio(asked, used48)
        );
    }

    // 2. Governor + Fit interaction:
    // (a) target = 5.0M == capacity = 5.0M, scene wants 5.05M at 1px
    let mut g = Governor::new(5.0e6, [0.5, 2.0]);
    for f in 0..=60 {
        let tau = g.tolerance;
        let (wanted, post, eff, steps) = sim_frame(tau, 5.05e6, 5_000_000);
        g.update(u64::from(post));
        if matches!(f, 0 | 1 | 2 | 10 | 60) {
            println!("Gov(5.0M/cap5.0M) f={f:2}: gov_tau={tau:.4} steps={steps} eff_tau={eff:.4} wanted={wanted} post={post}");
        }
    }

    // (b) target = 2.5M > capacity = 2.0M (e.g. tightened mobile buffer), scene wants 3.0M at 1px
    let mut g = Governor::new(2.5e6, [0.5, 2.0]);
    for f in 0..=60 {
        let tau = g.tolerance;
        let (wanted, post, eff, steps) = sim_frame(tau, 3.0e6, 2_000_000);
        g.update(u64::from(post));
        if matches!(f, 0 | 5 | 20 | 40 | 60) {
            println!("Gov(2.5M/cap2.0M) f={f:2}: gov_tau={tau:.4} steps={steps:2} eff_tau={eff:.4} wanted={wanted} post={post}");
        }
    }

    // (c) target = 2.5M, capacity = 5.0M, sky(0.5px)->city transient (demand_1px = 3.1M => 5.78M at 0.5px)
    let mut g = Governor::new(2.5e6, [0.5, 2.0]);
    g.tolerance = 0.5;
    let mut prev_eff = 0.0f32;
    for f in 0..10 {
        let tau = g.tolerance;
        let (wanted, post, eff, steps) = sim_frame(tau, 3.1e6, 5_000_000);
        let jump = if f == 0 { 0.0 } else { (eff / prev_eff - 1.0) * 100.0 };
        prev_eff = eff;
        g.update(u64::from(post));
        println!("Transient(2.5M/cap5.0M) f={f:2}: gov_tau={tau:.4} steps={steps} eff_tau={eff:.4} ({jump:+.2}%) wanted={wanted} post={post}");
    }
}
