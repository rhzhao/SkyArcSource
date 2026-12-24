// rustc-only shim of sky_world::kovik::{zone, stage} for the C04 self-test.
// Same code as crates/sky-world/src/kovik.rs in the frozen src218 (ENABLED
// = true, the iOS/Mac feature set), reading the same frozen grade asset.
pub mod kovik {
    pub const W: usize = 292;
    pub const H: usize = 322;
    pub const X: i32 = 64;
    pub const Z: i32 = -5536;
    const GRADE: &[u8; 8 * W * H] = include_bytes!(
        "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/src218/graphics/assets/atlas148/grade.f32"
    );
    #[inline]
    fn post(i: usize, j: usize, layer: usize) -> Option<f32> {
        let k = 8 * (j * W + i) + layer;
        let v = f32::from_le_bytes(GRADE[k..k + 4].try_into().unwrap());
        v.is_finite().then_some(v)
    }
    #[inline]
    pub fn zone(x: f64, z: f64) -> bool {
        (X as f64..(X + 16 * (W as i32 - 1)) as f64).contains(&x)
            && (Z as f64..(Z + 16 * (H as i32 - 1)) as f64).contains(&z)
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
}
