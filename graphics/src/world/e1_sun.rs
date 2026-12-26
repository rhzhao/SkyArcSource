//! Inverse solar sweep of the source architecture. Per uploaded grid, no frame cache.
//! Construction only. The full shell lists, ray code and material stream are retained.
const STEP: f64 = 64.;
const SIDE: usize = 768;
const HALF: f64 = SIDE as f64 * STEP / 2.;
const LIMIT: f64 = 1150.; // sun.wgsl / town_sun
const PAD: f64 = 1.; // metres of slack, including rounding and near-parallel clamps

pub(super) type Obb = [f32; 8]; // center, half size, horizontal axis

pub(super) fn trusted(b: &Obb) -> bool {
    let [x, y, z, w, h, d, u, v] = *b;
    let len2 = u * u + v * v;
    x.abs() <= HALF as f32
        && z.abs() <= HALF as f32
        && y.abs() <= 4000.
        && y + h <= 4085.
        && [w, h, d].into_iter().all(|s| s > 0. && s <= 600.)
        && (len2 - 1.).abs() <= 0.0001
}

// A valid hit at t must overlap the receiver square translated by t*sun,
// along all four separating axes. For each axis a we intersect the time
// interval |dot(center - receiver - t*sun, a)| <= projected half-widths.
// The earliest possible t gives the highest possible receiver.
// Compensate for measured |axis|^2 because the shader projects onto the
// actual (possibly slightly non-unit) axes without normalizing them.
fn project(grid: &mut [[f32; 4]], b: Obb, sun: [f64; 3]) -> usize {
    let [cx, cy, cz, w, h, d, u, v] = b.map(f64::from);
    let [sx, sy, sz] = sun;
    let l2 = u * u + v * v;
    let top = cy + h + PAD + 8.; // town_sun compares against header.w - 8
    if top <= 0. {
        return 0;
    }
    let last = (top / sy).min(LIMIT + PAD);
    let dx = -last * sx;
    let dz = -last * sz;
    let hx = (u.abs() * w + v.abs() * d) / l2;
    let hz = (v.abs() * w + u.abs() * d) / l2;
    let bins = |p: f64, r: f64, delta: f64| {
        let bin = |x: f64| (((x + HALF) / STEP).floor() as usize).min(SIDE - 1);
        bin(p + delta.min(0.) - r - PAD)..=bin(p + delta.max(0.) + r + PAD)
    };
    let xs = bins(cx, hx, dx);
    let zs = bins(cz, hz, dz);
    let axes = [(1., 0., hx), (0., 1., hz), (u, v, w), (-v, u, d)].map(|(x, z, r)| {
        let reach = r + (STEP * 0.5 + PAD) * (x.abs() + z.abs());
        let speed = sx * x + sz * z;
        (x, z, reach, speed)
    });
    let mut writes = 0;
    for iz in zs {
        let z = cz + HALF - (iz as f64 + 0.5) * STEP;
        'cell: for ix in xs.clone() {
            let x = cx + HALF - (ix as f64 + 0.5) * STEP;
            let (mut first, mut end) = (0.0f64, last);
            for (ax, az, r, speed) in axes {
                let q = ax * x + az * z;
                // A near-parallel axis can reject distant cells without
                // dividing. Retain the entire possible drift over this sweep.
                if speed.abs() <= 1e-8 {
                    if q.abs() > r + last * speed.abs() + 1e-8 {
                        continue 'cell;
                    }
                } else {
                    let a = (q - r) / speed;
                    let b = (q + r) / speed;
                    first = first.max(a.min(b));
                    end = end.min(a.max(b));
                    if first > end {
                        continue 'cell;
                    }
                }
            }
            let ceiling = (top - sy * first).ceil() as f32;
            let slot = &mut grid[iz * SIDE + ix][3];
            if ceiling > *slot {
                *slot = ceiling;
                writes += 1;
            }
        }
    }
    writes
}

pub(super) fn sweep(
    grid: &mut [[f32; 4]],
    boxes: impl Iterator<Item = Obb> + Clone,
    sun: [f32; 3],
) -> bool {
    let n2 = sun.iter().map(|x| x * x).sum::<f32>();
    if grid.len() != SIDE * SIDE
        || !(sun[1] > 0. && (n2 - 1.).abs() < 1e-4)
        || !boxes.clone().all(|b| trusted(&b))
    {
        return false; // no partial writes. Caller retains the original sweep.
    }
    let mut writes = 0;
    let mut count = 0;
    for b in boxes {
        count += 1;
        writes += project(grid, b, sun.map(f64::from));
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!("SKY261_E sun={sun:?} shells={count} raises={writes}");
    let _ = (writes, count);
    true
}
