// B remaps address IDs, never owner ranges. Check the actual shared position
// array after data restoration; an unproven frame keeps its original mirror.
// The original index stream uses map[m.indices[i]] in original corner order.
fn same_positions(m: &Mesh, remap: &[u32], stride: usize, bytes: &[u8]) -> bool {
    if stride != 24 || bytes.len() % stride != 0 || remap.len() != m.vertices.len() {
        return false;
    }
    m.vertices.iter().zip(remap).all(|(vertex, &id)| {
        let Some(start) = (id as usize).checked_mul(stride) else {
            return false;
        };
        let Some(packed) = bytes.get(start..).and_then(|v| v.get(..12)) else {
            return false;
        };
        vertex
            .p
            .iter()
            .zip(packed.chunks_exact(4))
            .all(|(x, word)| x.is_finite() && word == x.to_ne_bytes())
    })
}

// The loader is called synchronously inside Build. No writes to B, no work
// proportional to vertex count when E2 is off, outside a flight, or sky-only.
pub(super) fn verify_shared(m: &Mesh, remap: &[u32], stride: usize, bytes: &[u8]) {
    if !CAPTURE.with(|v| v.get())
        || !SHARED_OK.with(|v| v.get())
        || mode().is_none_or(Mode::sky_only)
    {
        return;
    }
    #[cfg(all(test, target_os = "macos"))]
    let time = TRACE.with(|v| v.get().map(|t| (t, std::time::Instant::now())));
    if !same_positions(m, remap, stride, bytes) {
        SHARED_OK.with(|v| v.set(false));
        #[cfg(all(test, target_os = "macos"))]
        eprintln!("SKY261_E2 provisional B coordinates unverified");
    }
    #[cfg(all(test, target_os = "macos"))]
    if let Some((mut t, start)) = time {
        t.shared += m.vertices.len();
        t.shared_time += start.elapsed();
        TRACE.with(|v| v.set(Some(t)));
    }
}
