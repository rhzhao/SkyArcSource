//! In-place Dusk skyline bounds on the pinned snapshot. No extra allocation,
//! queue write or cache. A zero in either spare byte is an absent bound.
pub(super) fn prepare(data: &mut [[u8; 4]], side: usize) -> bool {
    // All validation precedes writes. A dual-sun snapshot cannot be borrowed.
    if side < 2
        || side.checked_mul(side) != Some(data.len())
        || data.iter().any(|x| x[0] != 0 || x[1] != 0)
    {
        return false;
    }
    #[inline]
    fn h(p: [u8; 4]) -> u16 {
        u16::from_be_bytes([p[2], p[3]])
    }
    #[inline]
    fn bound(delta: u16) -> u8 {
        // Always round *out*, including exact multiples. 255 means escape.
        ((delta >> 3) + 1).min(255) as u8
    }
    for j in 0..side - 1 {
        let (before, after) = data.split_at_mut((j + 1) * side);
        let row = &mut before[j * side..];
        let next = &after[..side];
        for x in 0..side - 1 {
            let a = h(row[x]);
            let b = h(row[x + 1]);
            let c = h(next[x]);
            let d = h(next[x + 1]);
            row[x][0] = bound(a - a.min(b).min(c.min(d)));
            row[x][1] = bound(a.max(b).max(c.max(d)) - a);
        }
    }
    true
}
