//! Local lattice shared by rendered terrain, the water meshes and contact.
//! Heights are absolute, in metres. NaN means the underlying regional survey wins.
pub const W: usize = 292;
pub const H: usize = 322;
pub const X: i32 = 64;
pub const Z: i32 = -5536;
const ENABLED: bool = !cfg!(any(original_survey, accepted04, feature = "survey143"));
const GRADE: &[u8; 8 * W * H] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/src218/graphics/assets/atlas148/grade.f32");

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
        const CAPE: &[u8; 39 * 47 * 4] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/src218/graphics/assets/atlas154/cape.f32");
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
