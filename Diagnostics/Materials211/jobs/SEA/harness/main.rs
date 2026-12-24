// SEA CPU evidence. sea_proof.rs is extracted verbatim from the patched scene.rs.
#![allow(dead_code)]
mod scene { include!("sea_proof.rs"); }
mod route { include!("route.rs"); }
use glam::{Vec2, Vec3};
use std::io::Write;
use std::time::Instant;

const WAVE: f32 = 3.5;
const GRID: f32 = 35916.;
const SPAN: f32 = sky_world::HALF_EXTENT as f32;

// Independent reference: march rays through the interpolated 16 m survey
// (2 m shoreline relief via coast_post where refined is ignored; this is a
// plausibility check, not the proof). Returns rays that reach y<=WAVE above
// the survey inside the sea grid.
fn brute(vp: glam::Mat4, local: Vec3, eye: Vec3, nx: usize, ny: usize) -> usize {
    let inv = vp.inverse();
    let dir = |x: f32, y: f32| { let h = inv * glam::Vec4::new(x, y, 0.5, 1.); (h.truncate() - local * h.w).normalize() };
    let ground = |x: f32, z: f32| -> f32 {
        if x.abs() >= SPAN - 1. || z.abs() >= SPAN - 1. { return f32::NEG_INFINITY; }
        sky_world::relief::coarse(x as f64, z as f64)
    };
    let mut seen = 0;
    for j in 0..ny { for i in 0..nx {
        let v = dir((i as f32 + 0.5) / nx as f32 * 2. - 1., (j as f32 + 0.5) / ny as f32 * 2. - 1.);
        if v.y >= 0. { continue; }
        let mut t = 0f32;
        loop {
            let p = eye + v * t;
            if (p.x - eye.x).abs().max((p.z - eye.z).abs()) > GRID { break; }
            if p.y <= WAVE { seen += 1; break; }
            let g = ground(p.x, p.z);
            if p.y < g { break; }
            let gap = if g.is_finite() { p.y - g } else { p.y - WAVE };
            t += (gap / 3.).max(1.5);
        }
    }}
    seen
}

fn main() {
    let out = std::path::PathBuf::from(std::env::args().nth(1).unwrap());
    let t0 = Instant::now();
    let heights: &'static [f32] = sky_world::relief::grid();
    let grid_ms = t0.elapsed().as_secs_f64() * 1e3;
    let t1 = Instant::now();
    let relief = scene::sea_proof::Relief::new(heights);
    let build_ms = t1.elapsed().as_secs_f64() * 1e3;
    let mut csv = std::fs::File::create(out.join("poses.csv")).unwrap();
    writeln!(csv, "shot_day,shot_dusk,leg,name,k,t,eye_x,eye_y,eye_z,cutoff,hidden,us").unwrap();
    let mut summary = std::fs::File::create(out.join("summary.csv")).unwrap();
    writeln!(summary, "leg,name,shots,cutoff,samples,hidden,max_us,mean_us").unwrap();
    let mut brute_csv = std::fs::File::create(out.join("brute.csv")).unwrap();
    writeln!(brute_csv, "leg,k,t,hidden,sea_rays_of_16384").unwrap();
    for leg in 0..14 {
        let l = &route::LEGS[leg];
        let steps = 150;
        for cutoff in [f32::INFINITY, 16000. * 1.35, 8000. * 1.35, 3500. * 1.35] {
            let (mut n, mut hid, mut max_us, mut sum) = (0, 0, 0f64, 0f64);
            for k in 0..steps {
                let local_t = l.seconds * k as f32 / steps as f32;
                let pose = route::at(leg, local_t);
                let (eye, vp) = pose.camera(2853. / 2007.);
                let absolute = pose.p + eye;
                let s = Instant::now();
                let h = relief.hidden(vp, eye, absolute, cutoff);
                let us = s.elapsed().as_secs_f64() * 1e6;
                n += 1; hid += h as u32; max_us = max_us.max(us); sum += us;
                writeln!(csv, "{:02},{:02},{leg},{},{k},{local_t:.5},{:.2},{:.2},{:.2},{cutoff},{h},{us:.1}",
                    route::number(0, leg), route::number(1, leg), l.name, absolute.x, absolute.y, absolute.z).unwrap();
                if cutoff.is_infinite() && k % 15 == 0 {
                    let b = brute(vp, eye, absolute, 128, 128);
                    writeln!(brute_csv, "{leg},{k},{local_t:.5},{h},{b}").unwrap();
                    if h && b > 0 { eprintln!("CONTRADICTION leg {leg} k {k}: hidden but {b} sea rays"); }
                }
            }
            writeln!(summary, "{leg},{},{:02}/{:02}/{:02}/{:02},{cutoff},{n},{hid},{max_us:.1},{:.1}", l.name,
                route::number(0, leg), route::number(1, leg), route::number(2, leg), route::number(3, leg), sum / n as f64).unwrap();
        }
        eprintln!("leg {leg} done");
    }
    // Synthetic invariants on the real world: lowest() never exceeds the
    // minimum post over the queried box (random boxes).
    let mut seed = 12345u64;
    let mut rnd = || { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); ((seed >> 33) as f32) / (1u64 << 31) as f32 };
    let mut bad = 0;
    for _ in 0..20000 {
        let c = Vec2::new(rnd() * 2. - 1., rnd() * 2. - 1.) * (SPAN - 3000.);
        let e = Vec2::new(rnd(), rnd()) * 2500.;
        let (lo, hi) = (c - e, c + e);
        let lb = relief.lowest(lo, hi);
        let (a, b) = (((lo + SPAN) / 16.).floor().as_uvec2(), ((hi + SPAN) / 16.).ceil().as_uvec2());
        let mut m = f32::INFINITY;
        for z in a.y..=b.y { for x in a.x..=b.x { m = m.min(heights[z as usize * sky_world::relief::NODES + x as usize]); } }
        if lb > m { bad += 1; }
    }
    let mut meta = std::fs::File::create(out.join("meta.txt")).unwrap();
    writeln!(meta, "grid_ms={grid_ms:.1}\nrelief_build_ms={build_ms:.1}\nlowest_violations={bad}/20000").unwrap();
    eprintln!("grid {grid_ms:.1} ms, relief {build_ms:.1} ms, lowest violations {bad}");
}
