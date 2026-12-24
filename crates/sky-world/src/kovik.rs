//! Local lattice shared by rendered terrain, the water meshes and contact.
//! Heights are absolute, in metres. NaN means the underlying regional survey wins.
pub const W: usize = 292;
pub const H: usize = 322;
pub const X: i32 = 64;
pub const Z: i32 = -5536;
const ENABLED: bool = !cfg!(any(original_survey, accepted04, feature = "survey143"));
const GRADE: &[u8; 8 * W * H] = include_bytes!("../../../graphics/assets/atlas148/grade.f32");

#[inline]
fn post(i: usize, j: usize, layer: usize) -> Option<f32> {
    let k = 8 * (j * W + i) + layer;
    let v = f32::from_le_bytes(GRADE[k..k + 4].try_into().unwrap());
    v.is_finite().then_some(v)
}
#[inline]
pub fn zone(x: f64, z: f64) -> bool {
    ENABLED
        && (X as f64..(X + 16 * (W as i32 - 1)) as f64).contains(&x)
        && (Z as f64..(Z + 16 * (H as i32 - 1)) as f64).contains(&z)
}
#[inline]
pub fn height(x: f64, z: f64) -> Option<f64> {
    if ENABLED && (1904. ..2528.).contains(&x) && (3216. ..3968.).contains(&z) {
        const CAPE: &[u8; 39 * 47 * 4] = include_bytes!("../../../graphics/assets/atlas154/cape.f32");
        let i = ((z as usize - 3216) / 16 * 39 + (x as usize - 1904) / 16) * 4;
        let y = f32::from_le_bytes(CAPE[i..i+4].try_into().unwrap());
        return y.is_finite().then_some(y as f64);
    }
    if !zone(x, z) {
        return None;
    }
    post(
        (x - X as f64) as usize / 16,
        (z - Z as f64) as usize / 16,
        0,
    )
    .map(f64::from)
}
#[inline]
pub fn stage(x: f64, z: f64) -> Option<f64> {
    if !zone(x, z) {
        return None;
    }
    let (s, t) = ((x - X as f64) / 16., (z - Z as f64) / 16.);
    let (i, j) = (s as usize, t as usize);
    let (u, v) = (s.fract(), t.fract());
    let base = post(i + usize::from(u >= 0.5), j + usize::from(v >= 0.5), 4)?;
    let get = |i, j| f64::from(post(i, j, 4).unwrap_or(base));
    let b = get(i + 1, j);
    let c = get(i, j + 1);
    Some(if u + v <= 1. {
        get(i, j) * (1. - u - v) + u * b + v * c
    } else {
        get(i + 1, j + 1) * (u + v - 1.) + b * (1. - v) + c * (1. - u)
    })
}
#[cfg(all(test, not(feature = "survey143")))]
#[test]
fn cape_grade_reaches_the_contact_mesh() {
    assert!((crate::relief::surface(2192., 3584.) - 12.).abs() < 0.1);
    assert!(crate::relief::surface(1856., 3584.) < 0.);
    assert!(crate::relief::surface(2368., 3520.) > 0.);
}
#[cfg(all(test, not(feature = "survey143")))]
#[test]
fn city_lakes_share_the_contact_surface() {
    use crate::{relief, water};
    for (x, z, y) in [
        (2464., -3328., 19.6),
        (1952., -1728., 20.8),
        (1600., -2480., 20.85),
    ] {
        assert!((water(x, z) - y).abs() < 0.002);
        assert!(relief::surface(x, z) < y);
        assert_eq!(
            relief::surface(x, z) as f32,
            relief::post(x as f32, z as f32)
        );
    }
    assert_eq!(height(1000., 6200.), None);
}

#[cfg(all(test, not(feature = "survey143")))]
#[test]
fn cascade_flows_into_the_inner_pool() {
    use crate::{relief::surface, water};
    let mut previous = f64::INFINITY;
    for (x, z) in [
        (3296., -5024.),
        (3264., -4960.),
        (3136., -4816.),
        (3344., -4464.),
        (2448., -3232.),
    ] {
        let level = water(x, z);
        assert!(surface(x, z) < level && level <= previous, "{x} {z}");
        previous = level;
    }
    for x in (2848..=3200).step_by(16) {
        assert!(surface(x as f64, -4880.) > 20.5);
    }
    for (x, z) in [(1840., -2704.), (2928., -2816.)] {
        let level = water(x, z);
        assert!((19.6..20.85).contains(&level) && surface(x, z) < level);
    }
}


#[cfg(all(test, not(feature = "survey143")))]
#[test]
fn atlas148_chute_and_removed_outfall() {
    use crate::relief::surface;
    // On each cross-section, intersect both triangular banks with the water plane.
    for z in [-4992., -4976., -4960.] {
        let depth = |x| stage(x, z).unwrap() - surface(x, z);
        let middle = depth(3264.);
        let width = [3248., 3280.].into_iter().map(|x| {
            let side = depth(x);
            assert!(side < 0. && middle > 0.);
            16. * middle / (middle - side)
        }).sum::<f64>();
        assert!((width - 9.6).abs() < 0.01, "width {width} at {z}");
    }
    assert!(stage(3856., -2784.).is_none());
    assert!(surface(2960., -5032.) > 80.);
}
