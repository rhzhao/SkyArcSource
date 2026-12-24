//! Read-only survey of the Web 0.7.4 post-carving terrain. These samples
//! are independent of flight paths, inputs and expected replay output.
#![forbid(unsafe_code)]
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
    let x = x.clamp(-16384., 16384.);
    let z = z.clamp(-16384., 16384.);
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
pub fn water(x: f64, z: f64) -> f64 {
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
    if u.abs() >= rx || v.abs() >= rx {
        return 0.;
    }
    let (s, c) = angle.sin_cos();
    if ((u * c - v * s) / rx).powi(2) + ((u * s + v * c) / rz).powi(2) < 1. {
        level
    } else {
        0.
    }
}
pub fn floor(x: f64, z: f64) -> f64 {
    ground(x, z).max(water(x, z))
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
pub fn pavement(x: f32, z: f32) -> Pavement {
    let [cx, cz, w, d] = FIELD[0];
    let [t, r, a, b] = FIELD[1];
    let [c, e, ..] = FIELD[2];
    let (u, v) = ((x - cx).abs(), (z - cz).abs());
    if u < w && v < d {
        Pavement::Strip
    } else if u <= a && v <= b && ((u - t).abs() < r || (v - c).abs() < r || (v - e).abs() < r) {
        Pavement::Taxi
    } else {
        Pavement::Outside
    }
}
pub extern "C" fn query(x: f32, z: f32) -> f32 {
    std::panic::catch_unwind(|| floor(x.into(), z.into()) as f32).unwrap_or(f32::NAN)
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
