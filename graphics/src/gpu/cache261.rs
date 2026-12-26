//! C2 v2. Store immutable geometry data only. Inactive tests and any
//! invalid source or cache state fall back to the ordinary C1 route.
use super::Mesh;

/// C2 checks source bounds, reserved values and packed corner equality
/// exactly once. In every bypass case the original C1 validator runs.
pub(super) fn get(
    m: &Mesh,
    packed: &[[u32; 6]],
    mode: &str,
    local: impl FnOnce() -> Option<Vec<u32>>,
    validate: impl FnOnce(&[u32]) -> bool,
) -> Option<Vec<u32>> {
    #[cfg(all(target_os = "macos", not(feature = "survey143")))]
    if let Some(dir) = store::directory("index", mode) {
        if let Some(key) = store::input(m, packed, mode) {
            return store::indices_checked(&dir, m, packed, mode, key, local);
        }
    }
    let _ = (m, packed, mode);
    local().filter(|ix| validate(ix))
}

#[cfg(all(target_os = "macos", not(feature = "survey143")))]
#[path = "cache261_store.rs"]
mod store;

#[cfg(not(feature = "survey143"))]
pub(super) fn load(d: &super::w::Device, m: &mut Mesh, out: &mut Vec<super::Geometry>) -> bool {
    #[cfg(target_os = "macos")]
    return store::full::load(d, m, out);
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (d,m,out);
        false
    }
}
