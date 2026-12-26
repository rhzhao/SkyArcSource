//! Mac Dev opt-in, applied only to the draw-only Mesh consumed by Geometry.
//! Shared scene objects and the CPU ray inputs are unaffected.
use super::Mesh;
#[path = "local261.rs"]
mod local;

fn option() -> Option<String> {
    let mode = std::env::var("SKY261_C4").ok()?;
    if !matches!(mode.as_str(), "auto" | "local" | "corner") {
        return None;
    }
    // Avoid mixing independent experiments or an offline LOD bank with a
    // different vertex numbering. The base-page survey switch is independent.
    for name in ["SKY261_C", "SKY261_B"] {
        if let Ok(other) = std::env::var(name) {
            if !matches!(other.as_str(), "" | "0" | "base" | "off") {
                return None;
            }
        }
    }
    Some(mode)
}

pub(super) fn page(mut m: Mesh) -> Mesh {
    let Some(mode) = option() else { return m };
    #[cfg(all(test, target_os = "macos"))]
    let (before, start) = (m.vertices.len(), std::time::Instant::now());
    let count = local::compact(
        bytemuck::cast_slice_mut(&mut m.vertices),
        &mut m.indices,
        &mode,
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
