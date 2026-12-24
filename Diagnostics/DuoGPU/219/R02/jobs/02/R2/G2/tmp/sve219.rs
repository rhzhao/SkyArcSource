// Same-Trace validity proof. Each bit marks a 1024-face block containing
// an invalid or non-finite tag. Rebuild from the final material order only.
const MAGIC: u32 = 0x53564532;
pub(super) fn build<'a>(
    surfaces: impl Iterator<Item = &'a [f32; 4]>,
    n: usize,
    generation: u32,
) -> Option<Vec<u32>> {
    if generation == 0 || !(1..=1 << 24).contains(&n) {
        return None;
    }
    let rows = n.div_ceil(1024 * 128);
    let mut tail = Vec::new();
    tail.try_reserve_exact(4 * rows + 10).ok()?;
    tail.resize(4 * rows, 0u32);
    let mut lo = n;
    let mut hi = 0;
    let mut seen = 0;
    for (id, surface) in surfaces.enumerate() {
        if id >= n {
            return None;
        }
        let tag = surface[3];
        if !tag.is_finite() || tag < 0.5 {
            lo = lo.min(id);
            hi = id + 1;
            let block = id / 1024;
            tail[block / 32] |= 1u32 << (block % 32);
        }
        seen += 1;
    }
    if seen != n {
        return None;
    }
    if hi == 0 {
        lo = 0;
    }
    tail.extend_from_slice(&[
        MAGIC,
        n as u32,
        lo as u32,
        hi as u32,
        !MAGIC,
        rows as u32,
        generation,
        !generation,
        0,
        0,
    ]);
    Some(tail)
}

// Marker length is exposed only when a header in this Trace's own immutable
// extended buffer matches the generation and actual AS count. No new ABI.
pub(super) fn verified_size(bytes: usize, hdr: &[u32], n: usize, generation: u32) -> Option<u32> {
    let rows = n.div_ceil(1024 * 128);
    if generation == 0
        || !(1..=1 << 24).contains(&n)
        || bytes != 16 * (n + rows) + 40
        || hdr.len() != 8
        || hdr[0] != MAGIC
        || hdr[1] != n as u32
        || hdr[2] > hdr[3]
        || hdr[3] > n as u32
        || hdr[4] != !MAGIC
        || hdr[5] != rows as u32
        || hdr[6] != generation
        || hdr[7] != !generation
    {
        return None;
    }
    Some(bytes as u32)
}
