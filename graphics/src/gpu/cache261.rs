//! Optional macOS Dev district cache. Geometry only. No image, frame state,
//! lighting result, RT resource or GPU handle is persisted.
//!
//! The directory is explicit. Entries are immutable by source key. A miss,
//! damage or IO failure always leaves the normal C1 and Dev paths available.
use super::Mesh;

pub(super) fn get(
    m: &Mesh,
    packed: &[[u32; 6]],
    mode: &str,
    local: impl FnOnce() -> Option<Vec<u32>>,
) -> Option<Vec<u32>> {
    #[cfg(all(target_os = "macos", not(feature = "survey143")))]
    if let Some(dir) = store::directory("index", mode) {
        return store::indices(&dir, m, packed, mode, local);
    }
    let _ = (m, packed, mode);
    local()
}

#[cfg(all(target_os = "macos", not(feature = "survey143")))]
#[path = "cache261_store.rs"]
mod store;
