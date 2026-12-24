//! A compact rim around the unmodified Web height survey. Regenerate with
//! survey.rs as a stand-alone build tool, never during loading or flight.
use super::HALF_EXTENT;

const RADIUS: usize = HALF_EXTENT as usize / 32;
const WIDTH: usize = 2 * RADIUS + 1;
const LEGACY: usize = 1025;
const MARGIN: usize = (WIDTH - LEGACY) / 2;
const EDGE: usize = MARGIN + LEGACY;
const SURVEY: &[u8; 2 * (WIDTH * WIDTH - LEGACY * LEGACY)] =
    include_bytes!("../../../fixtures/world/archipelago.u16");

// The north and south bands have full rows. The rows in between carry
// just the west and east ends. Reuse the original heights on the border.
#[inline(always)]
fn node(x: usize, z: usize) -> f64 {
    let n = if z < MARGIN {
        z * WIDTH + x
    } else if z >= EDGE {
        z * WIDTH + x - LEGACY * LEGACY
    } else {
        let start = MARGIN * WIDTH + (z - MARGIN) * 2 * MARGIN;
        if x < MARGIN {
            start + x
        } else if x >= EDGE {
            start + x - LEGACY
        } else {
            return super::node((x - MARGIN) as i32, (z - MARGIN) as i32);
        }
    };
    u16::from_le_bytes([SURVEY[n * 2], SURVEY[n * 2 + 1]]) as f64 / 16. - 256.
}

#[inline]
pub fn height(x: f64, z: f64) -> f64 {
    let (a, b) = (x / 32. + RADIUS as f64, z / 32. + RADIUS as f64);
    let i = (a as usize).min(WIDTH - 2);
    let j = (b as usize).min(WIDTH - 2);
    let (u, v) = (a - i as f64, b - j as f64);
    if u == 0. && v == 0. {
        return node(i, j);
    }
    let h = triangle(u, v, |a, b| node(i + a, j + b));
    // 32 m depth samples also drive the GPU. Apply the intertidal
    // correction to interior points only, keeping flat quays unchanged.
    if h.abs() >= 4.875 {
        return h;
    }
    let (s, t) = (u * 8., v * 8.);
    let (is, it) = (s as usize, t as usize);
    let (sx, sz) = (8 * i + is, 8 * j + it);
    let relief = if s.fract() == 0. && t.fract() == 0. {
        shore(sx, sz)
    } else {
        triangle(s.fract(), t.fract(), |a, b| shore(sx + a, sz + b))
    };
    let fade = (4.875 - h.abs()).min(1.5) / 1.5;
    h + fade * relief
}

#[inline(always)]
fn triangle(u: f64, v: f64, sample: impl Fn(usize, usize) -> f64) -> f64 {
    if u + v < 1. {
        sample(1, 0) * u + sample(0, 1) * v + sample(0, 0) * (1. - u - v)
    } else {
        sample(1, 0) * (1. - v) + sample(0, 1) * (1. - u) + sample(1, 1) * (u + v - 1.)
    }
}

#[inline]
fn grain(i: usize, j: usize) -> f64 {
    let h = (i as u32).wrapping_mul(0x49bfb3a3) ^ (j as u32).wrapping_mul(0x2365d183);
    let p = (h ^ (h >> 16)).wrapping_mul(0x45d9f3b);
    p as i32 as f64 / 2147483648.
}

// Coordinates are on the same 4 m lattice as the adaptive shore patches.
// The fan crossing a tile boundary keeps only its two 32 m endpoints.
fn shore(i: usize, j: usize) -> f64 {
    if (i | j) & 7 == 0
        || i & 255 == 0
        || j & 255 == 0
        || (i.abs_diff(8 * RADIUS + 768) < 110 && j.abs_diff(8 * RADIUS + 5136) < 182)
    {
        return 0.;
    }
    let ridge = triangle((i & 3) as f64 * 0.25, (j & 3) as f64 * 0.25, |a, b| {
        grain(i / 4 + a, j / 4 + b)
    });
    0.402 * ridge + 0.148 * grain(i, j)
}

/// Row-major 32 metre heights for graphics clients. The physics-only
/// process never requests this array. Each node matches `ground`, including
/// non-zero corrections for Web littoral patches at their first sample.
pub fn height_grid() -> &'static [f32] {
    static GRID: std::sync::OnceLock<Vec<f32>> = std::sync::OnceLock::new();
    GRID.get_or_init(unpack)
}

fn unpack() -> Vec<f32> {
    fn row(output: &mut [f32], bytes: &[u8]) {
        for (v, b) in output.iter_mut().zip(bytes.chunks_exact(2)) {
            *v = u16::from_le_bytes([b[0], b[1]]) as f32 / 16. - 256.;
        }
    }
    let mut grid = vec![0.; WIDTH * WIDTH];
    const BAND: usize = WIDTH * MARGIN;
    row(&mut grid[..BAND], &SURVEY[..2 * BAND]);
    row(
        &mut grid[WIDTH * EDGE..],
        &SURVEY[SURVEY.len() - 2 * BAND..],
    );
    for z in 0..LEGACY {
        let at = 2 * (BAND + 2 * MARGIN * z);
        let start = WIDTH * (MARGIN + z);
        let output = &mut grid[start..start + WIDTH];
        row(&mut output[..MARGIN], &SURVEY[at..at + 2 * MARGIN]);
        row(
            &mut output[EDGE..],
            &SURVEY[at + 2 * MARGIN..at + 4 * MARGIN],
        );
        row(
            &mut output[MARGIN..EDGE],
            &super::HEIGHTS[z * LEGACY * 2..(z + 1) * LEGACY * 2],
        );
        if z == LEGACY - 1 {
            break;
        }
        for (x, v) in output[MARGIN..EDGE - 1].iter_mut().enumerate() {
            if let Some(page) = super::word(z * (LEGACY - 1) + x).checked_sub(1) {
                let page = page as usize;
                let index = (512 + page / 227 * 9) * 2048 + page % 227 * 9;
                *v += super::delta(index) as f32;
            }
        }
    }
    grid
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{floor, ground, pavement, Pavement, FJORD_ELEVATION, FJORD_FIELD, VILLAGE};

    #[test]
    fn display_and_contact_match_at_every_shared_vertex() {
        let grid = height_grid();
        assert_eq!(grid.len(), WIDTH * WIDTH);
        let mut intertidal = 0;
        let mut max_step = 0f32;
        for (k, &y) in grid.iter().enumerate() {
            let (i, j) = (k % WIDTH, k / WIDTH);
            let x = i as f64 * 32. - HALF_EXTENT;
            let z = j as f64 * 32. - HALF_EXTENT;
            assert_eq!(y, ground(x, z) as f32, "x={x} z={z}");
            if x.abs().max(z.abs()) > 16384. {
                if y.abs() < 4. {
                    intertidal += 1;
                }
                if i > 0 {
                    max_step = max_step.max((grid[k - 1] - y).abs());
                }
                if j > 0 {
                    max_step = max_step.max((grid[k - WIDTH] - y).abs());
                }
            }
        }
        assert!(
            max_step < 232.,
            "steepest slope changed by {max_step} m across one cell"
        );
        assert!(intertidal > 4000, "missing coast samples: {intertidal}");
    }

    #[test]
    fn unbroken_web_boundary_and_finite_overshoot() {
        for i in -1024..=1024 {
            let along = (i as f64 + 0.325) * 16.;
            for side in [-16384f64, 16384.] {
                let outside = side + side.signum() * 1e-6;
                assert!((ground(outside, along) - ground(side, along)).abs() < 1e-5);
                assert!((ground(along, outside) - ground(along, side)).abs() < 1e-5);
            }
        }
        for side in [-1., 1.] {
            for axis in [0., 16991., -21451., HALF_EXTENT] {
                assert_eq!(ground(side * 1e8, axis), ground(side * HALF_EXTENT, axis));
                assert_eq!(ground(axis, side * 1e8), ground(axis, side * HALF_EXTENT));
            }
        }
        for invalid in [f64::INFINITY, f64::NEG_INFINITY, f64::NAN] {
            assert_eq!(ground(0., invalid), 0.);
            assert_eq!(ground(invalid, 0.), 0.);
        }
    }

    #[test]
    fn approach_runway_both_taxiways_and_jetty() {
        let [cx, cz, half, run] = FJORD_FIELD[0];
        let [offset, _r, apron, _] = FJORD_FIELD[1];
        for n in -30..=30 {
            let z = cz + n as f32 * 32.;
            for i in -9..=9 {
                let x = cx + i as f32 * 32.;
                assert_eq!(ground(x.into(), z.into()), FJORD_ELEVATION);
            }
            if (z - cz).abs() < run {
                for side in [-1., 1.] {
                    assert_eq!(pavement(cx + side * (half - 1.), z), Pavement::Strip);
                    assert_eq!(pavement(cx + side * offset, z), Pavement::Taxi);
                    assert_eq!(pavement(cx + side * (apron + 1.), z), Pavement::Outside);
                }
            }
        }
        for offset in FJORD_FIELD[2][..2].iter().copied() {
            assert_eq!(pavement(cx - 53., cz + offset), Pavement::Taxi);
            assert_eq!(pavement(cx + 53., cz - offset), Pavement::Taxi);
        }
        // A wide southern approach over water, with room to continue
        // north of the airfield before reaching the original mountains.
        for z in (17664..=HALF_EXTENT as i32).step_by(8) {
            for i in -8..=8 {
                let x = cx as f64 + (16 * i) as f64;
                assert!(floor(x, z as f64) <= FJORD_ELEVATION, "x={x} z={z}");
            }
        }
        for z in (20000..=21048).step_by(4) {
            let z = z as f64;
            assert_eq!(ground(3072., z), 0.);
            assert_eq!(ground(3040., z), -7.);
            assert!(ground(2880., z) < -38.);
            assert_eq!(ground(3104., z), 4.);
            assert!(ground(VILLAGE[0] as f64, z) > 6.);
        }
    }

    #[test]
    fn coastline_meets_the_coarse_grid_at_all_new_tile_boundaries() {
        // The streaming mesh only retains the ends of each 32 m edge.
        // A detailed neighbour must leave that linear profile intact.
        for tile in -24..=24 {
            let a = (tile * 1024) as f64;
            for seg in -768..768 {
                let b = (seg * 32) as f64;
                if a.abs() <= 16384. && (-16384.0..16384.).contains(&b) {
                    continue;
                }
                for across in [false, true] {
                    let sample = |d: f64| {
                        if across {
                            ground(a, b + d)
                        } else {
                            ground(b + d, a)
                        }
                    };
                    let (start, end) = (sample(0.), sample(32.));
                    if start.min(end) >= 5. || start.max(end) <= -5. {
                        continue;
                    }
                    for k in 1..8 {
                        let v = sample(k as f64 * 4.);
                        let line = start + (end - start) * (k as f64 / 8.);
                        assert!((v - line).abs() < 1e-8, "edge={a} along={b} k={k}");
                    }
                }
            }
        }
    }

    #[test]
    fn skerries_and_navigable_inlets_have_depth_and_fine_shore() {
        // Outer islands south of the old channel now belong to the open
        // ocean. Check the remaining inner skerries separately.
        for (x, z) in [
            (532., 19840.),
            (1450., 19391.),
            (240., 20697.),
            (-135., 19490.),
            (-108., 20030.),
        ] {
            assert!(ground(x, z) > 5., "inner island {x} {z}");
        }
        for (x, z) in [
            (-1120., 20700.),
            (-114., 22050.),
            (1316., 23150.),
            (-1252., 23240.),
            (113., 21385.),
            (980., 21622.),
            (1656., 23374.),
        ] {
            assert!(ground(x, z) < -5., "outer sea {x} {z}");
        }
        for n in -1536..=1536 {
            let a = n as f64 * 16.;
            for side in [-HALF_EXTENT, HALF_EXTENT] {
                for (x, z) in [(side, a), (a, side)] {
                    assert!(crate::relief::surface(x, z) < -5., "land at edge {x} {z}");
                }
            }
        }
        assert!(ground(2304., 20640.) < -12.);
        assert_eq!(floor(2304., 20640.), 0.);
        let mut detailed = 0;
        for j in (17920..23168).step_by(32) {
            for i in (-3016..2944).step_by(32) {
                let (x, z) = (i as f64 + 8., j as f64);
                let y = ground(x + 4., z + 4.);
                let linear = (ground(x, z) * 6. + ground(x + 32., z) + ground(x, z + 32.)) / 8.;
                let offset = (y - linear).abs();
                if offset > 0.03 {
                    detailed += 1;
                }
                assert!(offset <= 0.55);
            }
        }
        assert!(detailed > 100);
    }
}
