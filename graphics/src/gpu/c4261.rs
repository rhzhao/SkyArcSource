//! Mac Dev opt-in, applied only to the draw-only Mesh consumed by Geometry.
//! Shared scene objects and the CPU ray inputs are unaffected.
use super::Mesh;
#[path = "local261.rs"]
mod local;

fn option() -> Option<&'static str> {
    crate::world::kovik::c4options::mode()
        .filter(|mode| matches!(*mode, "auto" | "local" | "corner"))
}

pub(super) fn page(mut m: Mesh) -> Mesh {
    let Some(mode) = option() else { return m };
    #[cfg(all(test, target_os = "macos"))]
    let (before, start) = (m.vertices.len(), std::time::Instant::now());
    let count = local::compact(
        bytemuck::cast_slice_mut(&mut m.vertices),
        &mut m.indices,
        mode,
    );
    if let Some(n) = count {
        m.vertices.truncate(n);
    }
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C4_TRACE").as_deref() == Ok("1") {
        eprintln!(
            "C4 mode={mode} active={} vertices={before} kept={} corners={} cpu_us={}",
            count.is_some(),
            m.vertices.len(),
            m.indices.len(),
            start.elapsed().as_micros()
        );
    }
    m
}
