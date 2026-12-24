//! One shared triangulated stage for the eastern lake, rapids and tidal reach.
//! The baked bed is below subsequent Atlas edits. Stage fades under the dry
//! valley walls, so the old lake footprint no longer needs a locked perimeter.
pub const X: i32 = 2048;
pub const Z: i32 = -11008;
pub const W: usize = 1201;
pub const H: usize = 689;
const STAGE: &[u8; W * H * 2] = include_bytes!("../../../fixtures/world/catchment.bin");
const DATA: &[u8; 929 * 481 * 4] = include_bytes!("../../../fixtures/world/eastern-river.bin");
#[inline]
fn original(x: f64, z: f64) -> bool {
    (6400.0..=21248.).contains(&x) && (Z as f64..=-3328.).contains(&z)
}
#[inline]
fn get(i: usize) -> f64 {
    u16::from_le_bytes([DATA[i], DATA[i + 1]]) as f64 * 0.125
}
#[inline]
pub(crate) fn bed(x: f64, z: f64) -> Option<f64> {
    if !original(x, z) {
        return None;
    }
    let i = ((x as i32 - 6400) / 16) as usize;
    let j = ((z as i32 - Z) / 16) as usize;
    Some(get(4 * (i + j * 929)) - 512.)
}
#[inline]
pub fn contains(x: f64, z: f64) -> bool {
    original(x, z) || ((3750.0..=10336.).contains(&x) && (-8500.0..=-1100.).contains(&z))
}
#[inline]
pub fn stage(x: f64, z: f64) -> f64 {
    if !(X as f64..=21248.).contains(&x) || !(Z as f64..=0.).contains(&z) {
        return 0.;
    }
    let a = (x - X as f64) / 16.;
    let b = (z - Z as f64) / 16.;
    let i = (a as usize).min(W - 2);
    let j = (b as usize).min(H - 2);
    let at = |k: usize| {
        let n = 2 * (i + j * W + k);
        u16::from_le_bytes([STAGE[n], STAGE[n + 1]]) as f64 * 0.125
    };
    let (u, v) = (a - i as f64, b - j as f64);
    if u + v == 0. {
        return at(0);
    }
    if u + v <= 1. {
        at(0) * (1. - u - v) + at(1) * u + at(W) * v
    } else {
        at(1) * (1. - v) + at(W) * (1. - u) + at(W + 1) * (u + v - 1.)
    }
}
/// Centreline control points from tools/terrain/eastern_river.py, in metres.
/// A smoothed tangent prevents the visible current snapping at a bend.
pub fn tangent(x: f32) -> f32 {
    const ROUTE: &[(f32, f32)] = &[
        (9600., -7040.),
        (10032., -7210.),
        (10464., -7360.),
        (10768., -7300.),
        (11104., -7456.),
        (11488., -7280.),
        (11904., -7460.),
        (12384., -7280.),
        (12896., -6980.),
        (13232., -6870.),
        (13584., -7090.),
        (13872., -7392.),
        (14240., -7472.),
        (14640., -7232.),
        (15008., -7312.),
        (15360., -7696.),
        (15776., -7830.),
        (16288., -7616.),
        (16688., -7424.),
        (17040., -7510.),
        (17440., -7744.),
        (17776., -7632.),
        (18272., -7890.),
        (18800., -7616.),
        (19184., -7380.),
        (19616., -7168.),
        (20048., -7270.),
        (20672., -7472.),
        (21300., -7344.),
    ];
    let z = |u: f32| {
        let i = ROUTE.partition_point(|p| p.0 < u).clamp(1, ROUTE.len() - 1);
        let (a, p) = ROUTE[i - 1];
        let (b, q) = ROUTE[i];
        p + (q - p) * ((u - a) / (b - a)).clamp(0., 1.)
    };
    (z(x + 112.) - z(x - 112.)) / 224.
}
#[cfg(test)]
mod tests {
    use crate::{relief, water};
    #[test]
    fn unlocked_lake_and_continuous_eastward_descent() {
        for x in (7040..11600).step_by(16) {
            for z in (-10624..-4608).step_by(16) {
                assert!(!relief::locked(x as f64, z as f64));
            }
        }
        assert_eq!(water(8920., -7930.), 1264.);
        let mut last = 1264.;
        let mut overlap = Vec::new();
        for ix in (10240..=20800).step_by(16) {
            let x = ix as f64;
            let mut wet = Vec::new();
            for iz in (-8400..=-6400).step_by(16) {
                let z = iz as f64;
                let y = water(x, z);
                if relief::surface(x, z) < y - 0.2 {
                    wet.push(iz);
                    assert!(y <= last + 0.001, "uphill at {x} {z} {y} vs {last}");
                }
            }
            assert!(!wet.is_empty(), "dry at {x}");
            if ix > 10240 {
                assert!(wet.iter().any(|a| overlap.contains(a)), "gap at {x}");
            }
            if ix == 11264 {
                assert!((3..=7).contains(&wet.len()));
            }
            if ix == 16640 {
                assert!((11..=18).contains(&wet.len()));
            }
            if ix == 19712 {
                assert!(wet.len() >= 18);
            }
            last = water(x, wet[wet.len() / 2] as f64);
            overlap = wet;
        }
        assert_eq!(last, 0.);
    }
}
