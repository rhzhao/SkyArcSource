//! Shared immutable map, encoded for both GPU backends at build time.
//! Each RG texel stores high and middle optical coverage, respectively.
//! Height, orientation, illumination, exposure and fine detail stay live.
//! The outer 122.88km covers the 24.576km survey + 88km maximum view ray.
use std::f32::consts::TAU;
use std::fmt::Write;

pub const N: usize = 3072;
const STEP: f32 = 80.;
const MAP: u32 = 1;
const SEED: u32 = 0x5a17c0de;
const VERSION: u32 = 2;
fn mix(x: u32) -> u32 {
    let h = x.wrapping_mul(747796405).wrapping_add(2891336453);
    let w = ((h >> ((h >> 28) + 4)) ^ h).wrapping_mul(277803737);
    (w >> 22) ^ w
}
fn random(id: u32, k: u32) -> f32 {
    (mix(id.wrapping_add(k.wrapping_mul(0x68e31da4))) >> 8) as f32 / 16777216.
}
fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
fn value(x: f32, y: f32) -> f32 {
    // Floor before signed conversion so adjacent negative cells agree.
    let a = x.floor() as i32 as u32;
    let b = y.floor() as i32 as u32;
    let u = smooth(0., 1., x - x.floor());
    let v = smooth(0., 1., y - y.floor());
    let row = |j| {
        let r = mix(j);
        random(r, a) * (1. - u) + random(r, a.wrapping_add(1)) * u
    };
    row(b) * (1. - v) + row(b.wrapping_add(1)) * v
}
pub fn generate() -> (Vec<u8>, String) {
    let mut tex = vec![0u8; N * N * 2];
    let mut records = String::from(
        "map,seed,version,layer,id,x,y,z,major,minor,angle,wavelength,opacity,phase\n",
    );
    let origin = N as f32 * 0.5;
    let key = mix(MAP ^ mix(SEED ^ mix(VERSION)));
    for layer in [1u32, 2] {
        let high = layer == 1;
        let side = if high { 5000. } else { 8000. };
        let h = if high { 8500. } else { 3000. };
        let limit = (origin * STEP / side).ceil() as i32 + 1;
        for j in -limit..limit {
            for i in -limit..limit {
                let id = mix(mix(mix(mix(key ^ layer) ^ i as u32) ^ j as u32));
                let r = |k| random(id, k);
                if r(0) > if high { 0.52 } else { 0.43 } {
                    continue;
                }
                let x = (i as f32 + r(1)) * side;
                let z = (j as f32 + r(2)) * side;
                let major = if high {
                    1300. + 2100. * r(3)
                } else {
                    1000. + 2000. * r(3)
                };
                let minor = if high {
                    major / (1.4 + 2.6 * r(4))
                } else {
                    major * (1. + 0.6 * r(4))
                };
                let angle = if high {
                    0.47 + 0.8 * (r(5) - 0.5)
                } else {
                    TAU * r(5)
                };
                let wavelength = if high { 0. } else { 350. + 650. * r(6) };
                let strength = if high {
                    0.34 + 0.50 * r(6)
                } else {
                    0.45 + 0.30 * r(9)
                };
                let phase = r(7);
                writeln!(records,"{MAP},{SEED},{VERSION},{layer},{id},{x},{h},{z},{major},{minor},{angle},{wavelength},{strength},{phase}").unwrap();
                let (sn, cs) = angle.sin_cos();
                let radius = major.max(minor) * 1.46;
                let lower = |v: f32| ((v - radius) / STEP + origin).floor() as usize;
                let upper = |v: f32| (((v + radius) / STEP + origin).ceil() as usize).min(N);
                for row in lower(z)..upper(z) {
                    let dz = (row as f32 + 0.5 - origin) * STEP - z;
                    for col in lower(x)..upper(x) {
                        let dx = (col as f32 + 0.5 - origin) * STEP - x;
                        let u = cs * dx + sn * dz;
                        let v = cs * dz - sn * dx;
                        let radius = ((u / major).powi(2) + (v / minor).powi(2)).sqrt();
                        if radius > 1.45 {
                            continue;
                        }
                        let tuft = value((x + u) / 640., (z + v) / 420.) - 0.5;
                        let fiber = value((x + u) / 1150., (z + v) / 230.) - 0.5;
                        let density = if high {
                            (1. - smooth(0.28, 1., radius + 0.55 * tuft + 0.33 * fiber))
                                * (0.76 + 0.48 * fiber)
                        } else {
                            let bend = value((x + u) / 1310., (z + v) / 990.) - 0.5;
                            let q = u / wavelength + 1.3 * bend + 0.34 * tuft + phase;
                            let gaps = value(v / 505. + 100. * r(8), q * 0.68);
                            let stripe = smooth(0.18, 0.84, 0.5 + 0.5 * (TAU * q).cos());
                            (1. - smooth(0.40, 1., radius + 0.45 * tuft))
                                * stripe
                                * smooth(0.20, 0.72, gaps)
                        };
                        let index = (row * N + col) * 2 + usize::from(!high);
                        tex[index] = tex[index].max((255. * strength * density).round() as u8);
                    }
                }
            }
        }
    }
    (tex, records)
}
