// SEA soundness cross-check: any frame the proof calls hidden is re-marched
// against the rendered-equivalent surface (sky_world::relief::surface, incl.
// 2 m shoreline patches). A sea ray in a hidden frame is a contradiction.
#![allow(dead_code)]
mod scene { include!("sea_proof.rs"); }
mod route { include!("route.rs"); }
use glam::{Mat4, Quat, Vec3, Vec4};
use std::io::Write;
const WAVE: f32 = 3.5; const GRID: f32 = 35916.; const SPAN: f32 = sky_world::HALF_EXTENT as f32;
fn march(vp: Mat4, local: Vec3, eye: Vec3, nx: usize, ny: usize, cutoff: f32) -> usize {
    let inv = vp.inverse();
    let dir = |x: f32, y: f32| { let h = inv * Vec4::new(x, y, 0.5, 1.); (h.truncate() - local * h.w).normalize() };
    let mut seen = 0;
    for j in 0..ny { for i in 0..nx {
        // include exact screen edges
        let v = dir(i as f32 / (nx - 1) as f32 * 2. - 1., j as f32 / (ny - 1) as f32 * 2. - 1.);
        if v.y >= 0. { continue; }
        let mut t = 0f32;
        loop {
            let p = eye + v * t;
            if (p.x - eye.x).abs().max((p.z - eye.z).abs()) > GRID { break; }
            if p.y <= WAVE { seen += 1; break; }
            let inside = p.x.abs() < SPAN - 1. && p.z.abs() < SPAN - 1. && t < cutoff;
            let g = if inside { sky_world::relief::surface(p.x as f64, p.z as f64) as f32 } else { f32::NEG_INFINITY };
            if p.y < g { break; }
            let gap = if g.is_finite() { p.y - g } else { p.y - WAVE };
            t += (gap / 4.).max(1.);
        }
    }}
    seen
}
fn main() {
    let out = std::path::PathBuf::from(std::env::args().nth(1).unwrap());
    let relief = scene::sea_proof::Relief::new(sky_world::relief::grid());
    let mut f = std::fs::File::create(out.join("soundness.csv")).unwrap();
    writeln!(f, "set,i,eye_x,eye_y,eye_z,yaw,pitch,aspect,cutoff,hidden,sea_rays,rays").unwrap();
    let mut contra = 0; let mut hid = 0;
    // A. all 150 leg-9 poses, fine march 192x128
    for k in 0..150 {
        let pose = route::at(9, 5. * k as f32 / 150.); let (eye, vp) = pose.camera(2853. / 2007.); let a = pose.p + eye;
        let h = relief.hidden(vp, eye, a, f32::INFINITY);
        let s = march(vp, eye, a, 192, 128, f32::INFINITY);
        if h { hid += 1; if s > 0 { contra += 1; } }
        writeln!(f, "leg9,{k},{:.1},{:.1},{:.1},,,1.4215,inf,{h},{s},24576", a.x, a.y, a.z).unwrap();
    }
    eprintln!("A leg9: hidden {hid}/150, contradictions {contra}");
    // B. leg-9 perturbations: eye +-60 m, yaw +-8 deg, pitch +-6 deg, Mac aspect 1.6
    let mut seed = 99u64;
    let mut rnd = || { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); ((seed >> 33) as f32) / (1u64 << 31) as f32 };
    let (mut bh, mut bc) = (0, 0);
    for i in 0..300 {
        let mut pose = route::at(9, 5. * rnd());
        pose.p += Vec3::new(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5) * 120.;
        pose.yaw += (rnd() - 0.5) * 16.; pose.pitch += (rnd() - 0.5) * 12.;
        let aspect = if i % 2 == 0 { 2853. / 2007. } else { 1.6 };
        let (eye, vp) = pose.camera(aspect); let a = pose.p + eye;
        let h = relief.hidden(vp, eye, a, f32::INFINITY);
        let s = if h || i % 10 == 0 { march(vp, eye, a, 128, 96, f32::INFINITY) } else { -1i64 as usize };
        if h { bh += 1; if s > 0 { bc += 1; } }
        writeln!(f, "leg9_jitter,{i},{:.1},{:.1},{:.1},{:.2},{:.2},{aspect:.4},inf,{h},{},12288", a.x, a.y, a.z, pose.yaw, pose.pitch, s as i64).unwrap();
    }
    eprintln!("B leg9 jitter: hidden {bh}/300, contradictions {bc}");
    // C. random cameras over the inner map, 80..3000 m, any yaw, pitch -60..+20
    let (mut ch, mut cc, mut n) = (0, 0, 0);
    for i in 0..6000 {
        let p = Vec3::new((rnd() * 2. - 1.) * 20000., 80. + rnd() * rnd() * 2920., (rnd() * 2. - 1.) * 20000.);
        let yaw = rnd() * 360.; let pitch = -60. + rnd() * 80.;
        let fwd = Quat::from_rotation_y(-yaw.to_radians()) * Quat::from_rotation_x(pitch.to_radians()) * Vec3::NEG_Z;
        let local = -fwd * 36.;
        let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1.42, 0.55) * Mat4::look_at_rh(local, Vec3::ZERO, Vec3::Y);
        let a = p + local;
        let cutoff = [f32::INFINITY, 21600., 10800., 4725.][i % 4];
        let h = relief.hidden(vp, local, a, cutoff);
        n += 1;
        let s = if h { march(vp, local, a, 128, 96, cutoff) } else { 0 };
        if h { ch += 1; if s > 0 { cc += 1; } }
        if h { writeln!(f, "random,{i},{:.1},{:.1},{:.1},{yaw:.2},{pitch:.2},1.42,{cutoff},{h},{s},12288", a.x, a.y, a.z).unwrap(); }
    }
    eprintln!("C random: hidden {ch}/{n}, contradictions {cc}");
    let mut m = std::fs::File::create(out.join("soundness.txt")).unwrap();
    writeln!(m, "A leg9 150 poses: hidden {hid}, contradictions {contra}\nB leg9 jitter 300: hidden {bh}, contradictions {bc}\nC random 6000: hidden {ch}, contradictions {cc}").unwrap();
}
