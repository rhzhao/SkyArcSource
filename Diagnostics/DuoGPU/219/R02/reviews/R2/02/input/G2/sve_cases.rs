#[path = "sve219.rs"]
mod sve;
fn proposal(tail: &[u32], n: usize, gen: u32, id: usize) -> bool {
    if tail.len() < 10 || id >= n {
        return false;
    }
    let start = tail.len() - 10;
    let h = &tail[start..start + 8];
    if sve::verified_size(n * 16 + tail.len() * 4, h, n, gen).is_none() {
        return false;
    }
    if id < h[2] as usize || id >= h[3] as usize {
        return true;
    }
    let blk = id >> 10;
    let word = tail[4 * (blk >> 7) + ((blk >> 5) & 3)];
    word & (1 << (blk & 31)) == 0
}
fn main() {
    let mut rows = vec![[0., 0., 0., 0.5f32]; 131073];
    let n = rows.len();
    let clean = sve::build(rows.iter(), n, 17).unwrap();
    assert!((0..n).all(|i| proposal(&clean, n, 17, i)));
    for (i, v) in [
        (2, -1.),
        (1023, 0.),
        (32768, f32::NAN),
        (65535, f32::INFINITY),
        (99301, f32::NEG_INFINITY),
        (131072, f32::from_bits(0.5f32.to_bits() - 1)),
    ] {
        rows[i][3] = v;
    }
    let t = sve::build(rows.iter(), n, 18).unwrap();
    assert!(!proposal(&clean, n, 18, 2));
    assert!(!proposal(&t, n, 17, 0));
    assert!(!proposal(&t, n, 18, n));
    assert!(proposal(&t, n, 18, 0));
    assert!(!proposal(&t, n, 18, 3)); // dirty block
    assert!(proposal(&t, n, 18, 1024)); // clean block between invalid extremes
    for (id, row) in rows.iter().enumerate() {
        let proven = proposal(&t, n, 18, id);
        let w = row[3];
        assert!(!proven || w.is_finite() && w >= 0.5);
        assert_eq!(proven || !(w < 0.5), !(w < 0.5));
    }
    let mut corrupt = t.clone();
    let index = corrupt.len() - 10;
    corrupt[index] ^= 1;
    assert!(!proposal(&corrupt, n, 18, 0));
    assert!(!proposal(&t[..t.len() - 1], n, 18, 0));
    assert!(sve::build(rows.iter(), n - 1, 18).is_none());
    assert!(sve::build(rows.iter().skip(1), n, 18).is_none());
    assert!(sve::build(rows.iter(), n, 0).is_none());
    assert!(sve::build([].iter(), 0, 21).is_none());
    let dirty = vec![[0., 0., 0., -1.]; 2049];
    let all = sve::build(dirty.iter(), dirty.len(), 19).unwrap();
    assert!((0..dirty.len()).all(|i| !proposal(&all, dirty.len(), 19, i)));
    rows.reverse();
    let reordered = sve::build(rows.iter(), n, 20).unwrap();
    assert!(!proposal(&reordered, n, 20, 0));
    assert!(!proposal(&t, n, 20, 0));
    println!("PASS SVE 131073 IDs / dirty interval / masks / nonfinite / stale / reordered / corrupt / truncated / empty / boundary");
}
