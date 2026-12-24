//! A r1 page admission. Std only, no Metal. Paste `admit` beside `packed231` in
//! geometry.rs and call it on the same uploaded bytes. Anything unproved is F.
//! `admit <materials.bin>` runs the offline pages and the negative controls.

/// Keys kept by the A r1 shader. Must match KEEP in gen.py.
pub const KEEP: u128 = mask(&[0, 24, 25, 26, 32, 33, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48,
    50, 57, 59, 60, 61, 62, 63, 65, 66, 67]);
const fn mask(k: &[u32]) -> u128 {
    let (mut m, mut i) = (0u128, 0);
    while i < k.len() { m |= 1 << k[i]; i += 1 }
    m
}

/// vert: 24-byte FacadeVertex rows, key in byte 15. idx: little-endian u16/u32.
/// True only if every uploaded key is in KEEP and no triangle mixes keys.
pub fn admit(vert: &[u8], idx: &[u8], wide: bool) -> bool {
    let nb = if wide { 4 } else { 2 };
    if vert.is_empty() || idx.is_empty() || vert.len() % 24 != 0 || idx.len() % (3 * nb) != 0 { return false }
    let key = |i: usize| vert.get(i * 24 + 15).copied();
    if !vert.chunks_exact(24).all(|r| r[15] < 128 && KEEP >> r[15] & 1 == 1) { return false }
    let at = |b: &[u8]| if wide { u32::from_le_bytes([b[0], b[1], b[2], b[3]]) as usize } else { u16::from_le_bytes([b[0], b[1]]) as usize };
    idx.chunks_exact(3 * nb).all(|t| {
        let k = key(at(t));
        k.is_some() && key(at(&t[nb..])) == k && key(at(&t[2 * nb..])) == k
    })
}

fn pack(m: &[u8]) -> (Vec<u8>, Vec<u8>) {
    let mut v = vec![0u8; m.len() * 72];
    for (i, &k) in m.iter().enumerate() { for c in 0..3 { v[(i * 3 + c) * 24 + 15] = k } }
    (v, (0..m.len() as u32 * 3).flat_map(u32::to_le_bytes).collect())
}

fn main() {
    let raw = std::fs::read(std::env::args().nth(1).expect("materials.bin")).unwrap();
    let (mut at, mut page, mut no) = (0, 0, vec![]);
    let mut first = vec![];
    while at < raw.len() {
        let n = u32::from_le_bytes(raw[at..at + 4].try_into().unwrap()) as usize;
        let m = &raw[at + 4..at + 4 + n]; at += 4 + n; page += 1;
        let (v, i) = pack(m);
        let ok = admit(&v, &i, true);
        assert_eq!(ok, !m.contains(&31), "KEEP and no31 disagree on page {page}");
        if !ok { no.push(page) }
        if page == 5 { first = m[..100].to_vec() }
    }
    assert_eq!((page, &no[..]), (22, &[19][..]));
    let base = pack(&first);
    assert!(admit(&base.0, &base.1, true));
    let mut n = 0;
    for bad in (0..=255u8).filter(|&k| k > 127 || KEEP >> k & 1 == 0) {
        let mut m = first.clone(); m[50] = bad; let (v, i) = pack(&m);
        assert!(!admit(&v, &i, true), "{bad}"); n += 1;
    }
    let mut mix = base.0.clone(); mix[15] = if mix[15] == 32 { 33 } else { 32 };
    assert!(!admit(&mix, &base.1, true));                          // allowed keys, mixed corners
    let mut far = base.1.clone(); far[..4].copy_from_slice(&u32::MAX.to_le_bytes());
    assert!(!admit(&base.0, &far, true));
    assert!(!admit(&base.0, &base.1[..8], true) && !admit(&base.0[..23], &base.1, true) && !admit(&[], &[], true));
    let narrow: Vec<u8> = (0..300u16).flat_map(u16::to_le_bytes).collect();
    assert!(admit(&base.0, &narrow, false));
    println!("22 pages, F keeps page {no:?} (its data contains 31). {n} foreign keys, mixed corners, bad index, short and empty input all rejected");
}
