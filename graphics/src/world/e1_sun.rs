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
fn project<const SCALE: usize>(
    b: Obb,
    sun: [f64; 3],
    mut stamp: impl FnMut(usize, usize, f32) -> bool,
) -> usize {
    let step = STEP / (SCALE as f64);
    let side = SIDE * SCALE;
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
        let bin = |x: f64| (((x + HALF) / step).floor() as usize).min(side - 1);
        bin(p + delta.min(0.) - r - PAD)..=bin(p + delta.max(0.) + r + PAD)
    };
    let xs = bins(cx, hx, dx);
    let zs = bins(cz, hz, dz);
    let axes = [(1., 0., hx), (0., 1., hz), (u, v, w), (-v, u, d)].map(|(x, z, r)| {
        let reach = r + (step * 0.5 + PAD) * (x.abs() + z.abs());
        let speed = sx * x + sz * z;
        (x, z, reach, speed)
    });
    let mut writes = 0;
    for iz in zs {
        let z = cz + HALF - (iz as f64 + 0.5) * step;
        'cell: for ix in xs.clone() {
            let x = cx + HALF - (ix as f64 + 0.5) * step;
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
            writes += usize::from(stamp(ix, iz, ceiling));
        }
    }
    writes
}

pub(super) fn sweep(
    grid: &mut [[f32; 4]],
    boxes: impl Iterator<Item = Obb> + Clone,
    sun: [f32; 3],
) -> bool {
    if grid.len() != SIDE * SIDE || !valid_direction(sun) || !boxes.clone().all(|b| trusted(&b)) {
        return false; // no partial writes. Caller retains the original sweep.
    }
    let mut writes = 0;
    let mut count = 0;
    for b in boxes {
        count += 1;
        writes += project::<1>(b, sun.map(f64::from), |x, z, h| {
            let dst = &mut grid[z * SIDE + x][3];
            let raised = *dst < h;
            *dst = dst.max(h);
            raised
        });
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!("SKY261_E sun={sun:?} shells={count} raises={writes}");
    let _ = (writes, count);
    true
}

fn valid_direction(s: [f32; 3]) -> bool {
    let n2 = s.into_iter().map(|v| v * v).sum::<f32>();
    s[1] > 0. && (n2 - 1.).abs() < 1e-4
}

// street_shadows::append always ends with two four-word descriptors.
// Existing tree pointers are absolute and all precede these descriptors.
// Paving and city_bounds share the final 128² words. Inserting immediately
// before both trailers preserves every original absolute and relative index.
const TRAILER: usize = 128 * 128 + 8;
const CELLS: usize = SIDE * SIDE;
const MAX_WORDS: usize = 1 << 24; // addresses must be exactly representable f32
const MAX_EXTRA: usize = 1 << 18; // up to 4 MiB per private table

// Only nonempty 64 m cells get a page. One page is four 16-byte words,
// one row of four upward-rounded 16 m receiver ceilings in each word.
// The coarse .w field is an absolute page index, zero for unoccupied cells.
// Failure discards the entire private city grid; no changes to the Mesh.
pub(super) fn fine(
    data: &mut Vec<[f32; 4]>,
    boxes: impl Iterator<Item = Obb> + Clone,
    directions: [Option<[f32; 3]>; 2],
) -> bool {
    if data.len() < CELLS + TRAILER
        || data.len() >= MAX_WORDS
        || data[..CELLS].iter().any(|h| h[3] != 0.)
        || !directions.iter().any(Option::is_some)
        || !directions.into_iter().flatten().all(valid_direction)
        || !boxes.clone().all(|b| trusted(&b))
    {
        return false;
    }
    let start = data.len() - TRAILER;
    let capacity = MAX_EXTRA.min(MAX_WORDS - 1 - data.len());
    let mut pages = Vec::<[f32; 4]>::new();
    let mut overflow = false;
    for sun in directions.into_iter().flatten() {
        for b in boxes.clone() {
            project::<4>(b, sun.map(f64::from), |x, z, h| {
                if h <= 0. || overflow {
                    return false;
                }
                let entry = &mut data[(z >> 2) * SIDE + (x >> 2)][3];
                if *entry == 0. {
                    if pages.len() + 4 > capacity || pages.try_reserve(4).is_err() {
                        overflow = true;
                        return false;
                    }
                    *entry = (start + pages.len()) as f32;
                    pages.extend_from_slice(&[[0.; 4]; 4]);
                }
                let i = (*entry as usize) - start + (z & 3);
                let v = &mut pages[i][x & 3];
                let raised = *v < h;
                *v = v.max(h);
                raised
            });
            if overflow {
                return false;
            }
        }
    }
    if data.try_reserve(pages.len()).is_err() {
        return false;
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!(
        "SKY261_E R3 sun16 pages={} words={} bytes={}",
        pages.len() / 4,
        pages.len(),
        pages.len() * 16
    );
    // The trailer is moved once. No tree or vessel record moves.
    let prev = data.len();
    data.resize(prev + pages.len(), [0.; 4]);
    data.copy_within(start..prev, start + pages.len());
    data[start..start + pages.len()].copy_from_slice(&pages);
    true
}
