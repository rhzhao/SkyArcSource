//! Original Web 0.7.4 survey surrounded by a continuous alpine archipelago. Samples
//! are independent of flight paths, inputs and expected replay output.
#![forbid(unsafe_code)]
mod archipelago;
pub mod eastern;
pub mod plan;
pub mod regions;
pub mod relief;
pub use archipelago::height_grid;
/// Centre to farthest edge in metres, on each horizontal axis.
pub const HALF_EXTENT: f64 = 24576.;
/// Same format as FIELD, including the parallel taxiways and turnoffs.
pub const FJORD_FIELD: [[f32; 4]; 3] = [
    [4096., 20480., 24., 820.],
    [88., 12., 145., 840.],
    [620., 225., 0., 0.],
];
pub const FJORD_ELEVATION: f64 = 12.;
pub const VILLAGE: [f32; 2] = [3456., 20544.];

static HEIGHTS: &[u8; 1025 * 1025 * 2] = include_bytes!("../../../fixtures/world/heights.u16");
static SHORE: &[u8] = include_bytes!("../../../fixtures/world/littoral.rg8");
fn node(i: i32, j: i32) -> f64 {
    let k = 2 * (i.clamp(0, 1024) as usize + 1025 * j.clamp(0, 1024) as usize);
    u16::from_le_bytes([HEIGHTS[k], HEIGHTS[k + 1]]) as f64 / 16. - 256.
}
fn word(k: usize) -> u16 {
    // k is an RG8 texel, not a byte offset.
    let at = k * 2;
    match SHORE.get(at..at + 2) {
        Some(bytes) => u16::from_be_bytes([bytes[0], bytes[1]]),
        None => 0,
    }
}
fn delta(k: usize) -> f64 {
    (word(k) as f64 - 32768.) / 512.
}
pub fn ground(x: f64, z: f64) -> f64 {
    if !x.is_finite() || !z.is_finite() {
        return 0.;
    }
    if x.abs().max(z.abs()) > 16384. {
        return archipelago::height(
            x.clamp(-HALF_EXTENT, HALF_EXTENT),
            z.clamp(-HALF_EXTENT, HALF_EXTENT),
        );
    }
    let (u, v) = (x / 32. + 512., z / 32. + 512.);
    let (i, j) = (u.floor() as i32, v.floor() as i32);
    let (a, b) = (u - i as f64, v - j as f64);
    let h = if a + b < 1. {
        node(i + 1, j) * a + node(i, j + 1) * b + (1. - a - b) * node(i, j)
    } else {
        node(i + 1, j) * (1. - b) + node(i, j + 1) * (1. - a) + (a + b - 1.) * node(i + 1, j + 1)
    };
    if i >= 1024 || j >= 1024 {
        return h;
    }
    let tile = word((j * 1024 + i) as usize);
    if tile == 0 {
        return h;
    }
    let page = tile as usize - 1;
    let s = ((x / 32.).rem_euclid(1.) * 8.).min(8. - 1e-12);
    let t = ((z / 32.).rem_euclid(1.) * 8.).min(8. - 1e-12);
    let k =
        (512 + page / 227 * 9 + t.floor() as usize) * 2048 + page % 227 * 9 + s.floor() as usize;
    let (a, b) = (s.fract(), t.fract());
    h + if a + b < 1. {
        delta(k) * (1. - a - b) + delta(k + 1) * a + delta(k + 2048) * b
    } else {
        delta(k + 2049) * (a + b - 1.) + (1. - b) * delta(k + 1) + (1. - a) * delta(k + 2048)
    }
}
pub fn lake_radius(x: f64, z: f64) -> Option<(f64, f64)> {
    let (cx, cz, level, angle, rx, rz) = if x < 0. {
        (-6800., 4340., 738., 0.27_f64, 2870., 1690.)
    } else {
        (
            8920.,
            -7930.,
            1264.,
            std::f64::consts::FRAC_PI_2 + 0.55,
            2660.,
            1440.,
        )
    };
    let (u, v) = (x - cx, z - cz);
    if u.abs() >= 1.24 * rx || v.abs() >= 1.24 * rx {
        return None;
    }
    let (s, c) = angle.sin_cos();
    let r2 = ((u * c - v * s) / rx).powi(2) + ((u * s + v * c) / rz).powi(2);
    Some((r2.sqrt(), level))
}
pub fn water(x: f64, z: f64) -> f64 {
    if let Some(h) = plan::lake(x, z) {
        return h;
    }
    if x >= 0. {
        return eastern::stage(x, z);
    }
    original_water(x, z)
}
pub(crate) fn original_water(x: f64, z: f64) -> f64 {
    lake_radius(x, z).map_or(0., |(r, level)| if r < 1. { level } else { 0. })
}
pub fn floor(x: f64, z: f64) -> f64 {
    ground(x, z).max(original_water(x, z))
}
pub fn airfield_reserve(x: f32, z: f32) -> bool {
    (x - 1010.).abs() < 703. && (z - 6200.).abs() < 2180.
}
// Shared by ground contact and the Metal/Vulkan runway material.
pub const FIELD: [[f32; 4]; 3] = [
    [1160., 6200., 47., 1620.], // center and half extents
    [116., 17., 174., 1640.],   // taxi centerline, half-width and shoulder extents
    [1190., 370., 0., 0.],      // crossways
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pavement {
    Strip,
    Taxi,
    Outside,
}
// Shared with runway() in scene.wgsl: runway separation, end crossover,
// intermediate crossover and radius for the taxiway fillets (metres).
pub const PARALLEL: [f32; 4] = [300., 1538., 780., 32.];

pub fn pavement(x: f32, z: f32) -> Pavement {
    let fjord = z > 16384.;
    let field = if fjord { FJORD_FIELD } else { FIELD };
    let [cx, cz, w, d] = field[0];
    let [t, r, a, b] = field[1];
    let [c, e, ..] = field[2];
    let [span, end, mid, turn] = PARALLEL;
    let v = (z - cz).abs();
    let u = if fjord {
        (x - cx).abs()
    } else {
        (x - cx).abs().min((x - cx + span).abs())
    };
    if u < w && v < d {
        return Pavement::Strip;
    }
    let mut dz = (v - c).abs().min((v - e).abs());
    let dx = (u - t).abs();
    if fjord {
        return if u <= a && v <= b && dx.min(dz) < r {
            Pavement::Taxi
        } else {
            Pavement::Outside
        };
    }
    if u > span * 0.5 || v > end + r {
        return Pavement::Outside;
    }
    dz = dz.min((v - end).abs()).min((v - mid).abs()).min(v);
    let inner = (x - cx + 0.5 * span).abs() < 0.5 * span;
    // The outside lanes lead to the aprons. Keep the grass safety bays at both ends.
    let link = inner
        || (v - c).abs() < turn
        || (v - e).abs() < turn
        || (x < cx - span && (v - mid).abs() < turn);
    let side = dx.min((u - w + r).max(0.));
    let corner = (turn - side).max(0.).hypot((turn - dz).max(0.));
    let exit = ((v - 920.) - 1.75 * (u - w)).abs() * 0.49614;
    let end_cap = (u - t).max(0.).hypot((v - end).max(0.)) < r;
    if (dx < r && end_cap) || (u <= t || link) && corner > turn - r || u < t && exit < r {
        Pavement::Taxi
    } else {
        Pavement::Outside
    }
}

#[test]
fn parallel_field_is_level_and_connected() {
    for cx in [860., 1160.] {
        for i in -161i32..=161 {
            let z = 6200. + i as f32 * 10.;
            for u in [-46f32, 0., 46., -116., 116.] {
                let x = cx + u;
                if u.abs() < 47. {
                    assert_eq!(pavement(x, z), Pavement::Strip);
                } else if i.abs() <= 153 {
                    assert_eq!(pavement(x, z), Pavement::Taxi);
                }
                assert!(
                    (relief::surface(x.into(), z.into()) - 24.07).abs() < 0.18,
                    "{x} {z}"
                );
            }
        }
        for side in [-1., 1.] {
            for i in 47..116 {
                assert_eq!(
                    pavement(cx + side * i as f32, 7120. + 1.75 * (i - 47) as f32),
                    Pavement::Taxi
                );
            }
        }
    }
    for v in [0., 370., 780., 1190., 1538.] {
        for x in 744..=1276 {
            for z in [6200. + v, 6200. - v] {
                assert_ne!(pavement(x as f32, z), Pavement::Outside);
            }
        }
    }
    assert_eq!(pavement(1010., 6400.), Pavement::Outside);
}
pub extern "C" fn query(x: f32, z: f32) -> f32 {
    std::panic::catch_unwind(|| relief::floor(x.into(), z.into()) as f32).unwrap_or(f32::NAN)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn browser_survey_at_eight_shores_two_lakes_runway_and_map_edges() {
        let mut count = 0;
        let mut wet = [false; 2];
        for line in include_str!("../../../fixtures/world/checkpoints.csv")
            .lines()
            .skip(1)
        {
            let v: Vec<f64> = line
                .split(',')
                .skip(1)
                .map(|s| s.parse().unwrap())
                .collect();
            let (x, z) = (v[0], v[1]);
            assert!((ground(x, z) - v[2]).abs() < 1e-8, "{line}");
            assert!((floor(x, z) - v[3]).abs() < 1e-8, "{line}");
            assert_eq!(floor(x, z) <= 0., v[3] <= 0.);
            wet[(v[2] > 0.) as usize] = true;
            count += 1;
        }
        assert_eq!(count, 8 * 1536 + 6);
        assert_eq!(wet, [true, true]);
        assert_eq!(f64::from(query(1160., 7940.)), 24.0703125);
        assert_eq!(query(137., 9380.), 0.);
    }
}
