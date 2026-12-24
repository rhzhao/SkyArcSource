// Appended to footprint.rs of the private copy.
#[cfg(test)]
mod attack {
    use super::*;
    /// Runs `load(frame, tolerance)` (share of the target) with 3 frames of delay.
    /// Prints: share of late frames off by >10 %, longest run off by >10 % while a
    /// tolerance in range would meet the target, turns, largest step.
    fn fly(name: &str, frames: usize, warm: usize, load: impl Fn(usize, f32) -> f32) -> (usize, usize) {
        let range = [0.5f32, 2.];
        let mut g = Governor::new(1e6, range);
        let mut late = [g.tolerance; 3];
        let (mut run, mut worst, mut at, mut turns, mut bad, mut over) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
        let (mut last, mut dir, mut most) = (g.tolerance, 0f32, 0f32);
        for k in 0..frames {
            let l = load(k, late[0]);
            let t = g.update((l * 1e6) as u64);
            most = most.max((t / last).ln().abs());
            if k >= warm {
                let d = (t / last).ln();
                if d != 0. { if d.signum() != dir && dir != 0. { turns += 1; } dir = d.signum(); }
                let can = load(k, range[1]) <= 1.1 && load(k, range[0]) >= 0.9;
                if l.ln().abs() > 0.1 { bad += 1; }
                if l > 1.1 { over += 1; }
                if l.ln().abs() > 0.1 && can { run += 1; if run > worst { worst = run; at = k; } } else { run = 0; }
            }
            last = t;
            late = [late[1], late[2], t];
        }
        println!("GOV {name:44} off>10% {:5.1}%  over>10% {:5.1}%  longest {worst:5} frames (ends {at})  turns {turns:4}  step {most:.4}  tau {last:.3}", 100. * bad as f32 / (frames - warm) as f32, 100. * over as f32 / (frames - warm) as f32);
        assert!(most <= 0.02 + 1e-6, "{name}: step {most}");
        (worst, turns)
    }
    #[test]
    fn sequences() {
        let e = 0.85f32;
        let cont = move |k: f32, t: f32| k * t.powf(-e);
        // Rest first: a step load around tau 1.1, then the world changes.
        for (lo, hi, after) in [(0.93, 1.08, 1.8), (0.93, 1.08, 1.4), (0.93, 1.08, 0.6), (0.85, 1.2, 1.6), (0.85, 1.2, 0.6)] {
            for wait in [600usize, 700, 777] {
                fly(&format!("rest {lo}/{hi} {wait}, then {after}/tau^e"), wait + 900, wait, move |k, t| if k < wait { if t > 1.1 { lo } else { hi } } else { cont(after, t) });
            }
        }
        // The same after a load that was simply met.
        for (a, b) in [(1.2, 1.9), (1.5, 0.7), (0.7, 1.5)] {
            fly(&format!("met {a}, then {b}"), 1500, 600, move |k, t| cont(if k < 600 { a } else { b }, t));
        }
        // Cuts: two places, each held for a while.
        for half in [30usize, 60, 120, 180, 240, 290, 400] {
            for (a, b) in [(1.5, 0.67), (1.25, 0.8)] {
                fly(&format!("cuts {a}/{b} every {half}"), 6000, 600, move |k, t| cont(if k / half % 2 == 0 { a } else { b }, t));
            }
        }
        // Waves and drift.
        for period in [60f32, 180., 600., 1800., 6000.] {
            fly(&format!("wave 40 % over {period}"), 12000, 600, move |k, t| cont((0.34 * (k as f32 / period * std::f32::consts::TAU).sin()).exp(), t));
        }
        fly("drift 1 -> 1.6 in 20000", 20000, 600, move |k, t| cont(1. + 0.6 * k as f32 / 20000., t));
        fly("drift 1.6 -> 0.7 in 20000", 20000, 600, move |k, t| cont(1.6 - 0.9 * k as f32 / 20000., t));
        // Noise from frame to frame, repeatable.
        let noise = |k: usize, a: f32| { let x = (k as u32).wrapping_mul(2654435761) ^ 0x9e3779b9; let x = (x ^ x >> 15).wrapping_mul(0x85ebca6b); ((x >> 8) as f32 / 16777216. * 2. - 1.) * a };
        for a in [0.04, 0.08, 0.15, 0.3] {
            fly(&format!("noise {a} at 1.3"), 12000, 600, move |k, t| cont(1.3, t) * noise(k, a).exp());
        }
        // Alternating for long, then still.
        for (hi, lo) in [(1.08, 0.93), (1.3, 0.75), (1.05, 0.96)] {
            for n in [101usize, 1000, 5001] {
                for after in [1.8f32, 1.09, 0.6] {
                    fly(&format!("shake {hi}/{lo} {n}, then {after}"), n + 1200, n + 60, move |k, t| if k < n { if k % 2 == 0 { hi } else { lo } } else { cont(after, t) });
                }
            }
        }
        // Slow shake for ever, load that follows tau otherwise.
        // Step loads with a little noise, as in flight.
        for a in [0., 0.02, 0.04, 0.06] {
            for (lo, hi) in [(0.93, 1.08), (0.85, 1.2), (0.7, 1.4)] {
                fly(&format!("jump {lo}/{hi} noise {a}"), 12000, 600, move |k, t| (if t > 1.1 { lo } else { hi }) * noise(k, a).exp());
            }
        }
        // Steep but continuous: a solution always exists.
        for p in [2f32, 3., 4., 6., 12., 24.] {
            fly(&format!("steep tau^-{p}"), 12000, 600, move |_, t| (t / 1.1).powf(-p).clamp(0.2, 5.));
        }
    }
    /// Many random worlds made of holds, ramps and cuts. Every place can be met.
    #[test]
    fn random_worlds() {
        let mut seed = 0x1234_5678_9abc_def1u64;
        let mut dice = move || { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; (seed >> 11) as f32 / (1u64 << 53) as f32 };
        let mut longest = vec![];
        for _ in 0..400 {
            let mut w: Vec<f32> = vec![];
            let mut x = 0f32;
            while w.len() < 6000 {
                let n = 20 + (dice() * 500.) as usize;
                let y = (dice() - 0.5) * 1.0;
                let ramp = dice() < 0.5;
                for k in 0..n { w.push(if ramp { x + (y - x) * k as f32 / n as f32 } else { y }); }
                x = y;
            }
            let mut g = Governor::new(1e6, [0.5, 2.]);
            let mut late = [1f32; 3];
            let (mut run, mut worst) = (0, 0);
            for &w in &w[..6000] {
                let l = w.exp() * late[0].powf(-0.85);
                late = [late[1], late[2], g.update((l * 1e6) as u64)];
                if l.ln().abs() > 0.1 { run += 1; worst = worst.max(run); } else { run = 0; }
            }
            longest.push(worst);
        }
        longest.sort_unstable();
        println!("GOV random worlds: longest time off by >10 %: median {} p90 {} max {}", longest[200], longest[360], longest[399]);
    }
}
