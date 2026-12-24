//! Offline candidate search using district packets of the archived 222 build.
//! Read-only with respect to all asset and scene sources. See RUN.md for limitations.
#[path = "dyn219.rs"]
#[allow(dead_code)]
mod dyn219;

use dyn219::*;
use std::{env, fs};

fn word(raw: &[u8], pos: &mut usize) -> u32 {
    *pos += 4;
    u32::from_le_bytes(raw[*pos - 4..*pos].try_into().unwrap())
}
fn point<const N: usize>(raw: &[u8], pos: &mut usize) -> [f32; N] {
    std::array::from_fn(|_| f32::from_bits(word(raw, pos)))
}
fn ragged<const N: usize>(raw: &[u8], pos: &mut usize) -> Vec<[f32; N]> {
    let n = word(raw, pos);
    (0..n).map(|_| point(raw, pos)).collect()
}
fn main() {
    let step: i32 = env::args().nth(1).unwrap_or("8".into()).parse().unwrap();
    assert!((1..=16).contains(&step));
    let s = shell_f32();
    let g = sky_world::relief::surface;
    let w = sky_world::water;
    let terrain = Terrain {
        ground: g,
        water: w,
    };
    assert!(destination(terrain, NEAR, &[]).is_err());
    assert!(destination(terrain, FAR, &[]).is_err());
    assert!(destination(terrain, [0., 0.], &[]).is_ok());
    let radius = (s[3] * s[3] + s[5] * s[5]).sqrt();
    let mut excluded = Vec::<[f32; 4]>::new();
    let mut centres = Vec::<[f32; 3]>::new();
    let mut shells = Vec::<[f32; 12]>::new();
    let mut counts = [0usize; 7];
    // Use the full structural record's XZ AABB. This is stricter than testing vertex 0.
    for packet in 1..=8 {
        let b = fs::read(format!("{packet:02}.bin")).unwrap();
        assert_eq!(&b[..8], b"KOVIK005");
        let mut pos = 8;
        let count = word(&b, &mut pos);
        pos += 8;
        for id in 0..count {
            let (m, k) = (b[pos], b[pos + 2]);
            pos += 6;
            assert!(m == 3 || m == 4);
            let mut lo = [f32::INFINITY; 2];
            let mut hi = [f32::NEG_INFINITY; 2];
            for _ in 0..m {
                let [x, _, z] = point::<3>(&b, &mut pos);
                assert!(x.is_finite() && z.is_finite());
                lo[0] = lo[0].min(x);
                lo[1] = lo[1].min(z);
                hi[0] = hi[0].max(x);
                hi[1] = hi[1].max(z);
            }
            if (24..=27).contains(&k) {
                pos += 12;
            }
            counts[0] += 1;
            if packet == 6 && (FIRST..=LAST).contains(&id) {
                counts[1] += 1;
                continue;
            }
            if NOT_STRUCT.contains(&k) {
                continue;
            }
            counts[2] += 1;
            let ex = [
                lo[0] - BOX[3] - MARGIN,
                lo[1] - BOX[5] - MARGIN,
                hi[0] - BOX[0] + MARGIN,
                hi[1] - BOX[2] + MARGIN,
            ];
            if ex[0] <= 621. && ex[1] <= 621. && ex[2] >= -621. && ex[3] >= -621. {
                excluded.push(ex);
            }
        }
        for (id, q) in ragged::<12>(&b, &mut pos).into_iter().enumerate() {
            counts[3] += 1;
            if packet == 6 && id == SHELL_INDEX {
                assert_eq!(&s[..8], &q[..8]);
                continue;
            }
            let r = (q[3] * q[3] + q[5] * q[5]).sqrt() + radius + 8.;
            centres.push([q[0] - s[0], q[2] - s[2], r]);
            shells.push(q);
        }
        for q in ragged::<4>(&b, &mut pos) {
            counts[4] += 1;
            centres.push([q[0] - s[0], q[2] - s[2], ATTACH_R]);
        }
        for q in ragged::<9>(&b, &mut pos) {
            counts[5] += 1;
            centres.push([
                q[0] - s[0],
                q[2] - s[2],
                ATTACH_R.max(1.45 * q[4] + radius + 1.),
            ]);
        }
        assert_eq!(pos, b.len());
        let l = fs::read(format!("{packet:02}.light")).unwrap();
        assert_eq!(l.len() % 16, 0);
        let mut i = 0;
        while i < l.len() {
            let q = point::<4>(&l, &mut i);
            counts[6] += 1;
            centres.push([q[0] - s[0], q[2] - s[2], ATTACH_R]);
        }
    }
    assert_eq!(counts[1], 1626);
    eprintln!("records/own/remaining structural/shells/lamps/trees/lights {counts:?}");
    assert!(centres.iter().flatten().all(|v| v.is_finite()));
    let size = 620 / step;
    let width = 2 * size + 1;
    let idx = |x: i32, z: i32| ((z + size) * width + x + size) as usize;
    let mut grid = vec![0u8; (width * width) as usize];
    let mut fill = |x0: f32, z0: f32, x1: f32, z1: f32, flag: u8, circle: Option<[f32; 3]>| {
        let a = |x: f32| ((x - 0.05) / step as f32).ceil() as i32;
        let b = |x: f32| ((x + 0.05) / step as f32).floor() as i32;
        for i in a(x0).max(-size)..=b(x1).min(size) {
            for j in a(z0).max(-size)..=b(z1).min(size) {
                if let Some([cx, cz, r]) = circle {
                    if ((i * step) as f32 - cx).hypot((j * step) as f32 - cz) > r + 0.05 {
                        continue;
                    }
                }
                grid[idx(i, j)] |= flag;
            }
        }
    };
    for q in &excluded {
        fill(q[0], q[1], q[2], q[3], 1, None);
    }
    for &[x, z, r] in &centres {
        fill(x - r, z - r, x + r, z + r, 2, Some([x, z, r]));
    }
    println!("kind,dx,dz,distance,dy,dy_bits,terrain_min,terrain_max,relief_span,min_clearance,min_feature_margin,struct_buffer_local,grid_points");
    let mut stages = [[0usize; 5]; 2];
    for i in -size..=size {
        for j in -size..=size {
            let x = (i * step) as f32;
            let z = (j * step) as f32;
            let dist = x.hypot(z);
            let tier = if (48.0..=140.0).contains(&dist) {
                0
            } else if (380.0..=620.0).contains(&dist) {
                1
            } else {
                continue;
            };
            let st = &mut stages[tier];
            st[0] += 1;
            if grid[idx(i, j)] & 1 != 0 {
                continue;
            }
            st[1] += 1;
            if grid[idx(i, j)] & 2 != 0 {
                continue;
            }
            st[2] += 1;
            let Ok([_, dy, _]) = destination(terrain, [x, z], &shells) else {
                continue;
            };
            st[3] += 1;
            let mut min = f64::INFINITY;
            let mut max = f64::NEG_INFINITY;
            let mut clear = f64::INFINITY;
            let mut samples = 0;
            // Entire padded AABB, including both edges. At most 1 m between samples.
            let bounds = |d: f32, axis: usize| {
                let low = (BOX[axis] + d - MARGIN) as f64;
                let high = (BOX[axis + 3] + d + MARGIN) as f64;
                let count = (high - low).ceil() as usize;
                (0..=count).map(move |i| low + (high - low) * i as f64 / count as f64)
            };
            'sample: for wx in bounds(x, 0) {
                for wz in bounds(z, 2) {
                    let q = g(wx, wz);
                    let water = w(wx, wz);
                    assert!(q.is_finite() && water.is_finite());
                    clear = clear.min(q - water);
                    min = min.min(q);
                    max = max.max(q);
                    samples += 1;
                    if clear <= 0.5 || max - min > 2.0 {
                        break 'sample;
                    }
                }
            }
            if clear <= 0.5 || max - min > 2.0 {
                continue;
            }
            st[4] += 1;
            let margin = centres
                .iter()
                .map(|q| (x - q[0]).hypot(z - q[1]) - q[2])
                .fold(f32::INFINITY, f32::min);
            let house = excluded
                .iter()
                .map(|q| {
                    (q[0] - x)
                        .max(x - q[2])
                        .max(0.)
                        .hypot((q[1] - z).max(z - q[3]).max(0.))
                })
                .fold(f32::INFINITY, f32::min);
            assert!(margin > 0. && house > 0.);
            println!("{},{x},{z},{dist:.4},{dy:.8},{:08x},{min:.6},{max:.6},{:.6},{clear:.6},{margin:.4},{house:.4},{samples}",["near","far"][tier],dy.to_bits(),max-min);
        }
    }
    eprintln!("grid/clear structural/clear attachments/dry five/dry dense {stages:?}");
}
