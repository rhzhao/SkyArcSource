//! CPU-only upload checks for a main-facade PSO candidate. Call once on the
//! initialized immutable bytes, with the actual index width and logical count.
//! A successful mask is evidence for source keys, never for fragment rounding.
pub const fn mask(keys: &[u8]) -> u128 {
    let (mut i, mut out) = (0, 0);
    while i < keys.len() {
        out |= 1_u128 << keys[i];
        i += 1;
    }
    out
}

pub const KEEP_A1: u128 = mask(&[
    0, 24, 25, 26, 32, 33, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 50, 57, 59, 60, 61, 62,
    63, 65, 66, 67,
]);
pub const HISTORY: u128 = mask(&[0, 32, 33, 37, 40, 43, 48]);
pub const ORDINARY: u128 = mask(&[0, 32, 33, 37, 48, 60]);
pub const GLASS_MIX: u128 = mask(&[0, 32, 33, 37, 46, 48]);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Hint {
    History,
    Ordinary,
    GlassMix,
    F,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Upload {
    pub all: u128,
    pub indexed: u128,
}

impl Upload {
    pub fn fits(self, keep: u128) -> bool {
        self.indexed != 0 && self.all & !keep == 0 && self.indexed & !self.all == 0
    }
    pub fn hint(self) -> Hint {
        for (allowed, needed, tag) in [
            (HISTORY, mask(&[37, 40, 43]), Hint::History),
            (ORDINARY, mask(&[32, 37, 60]), Hint::Ordinary),
            (GLASS_MIX, mask(&[32, 37, 46]), Hint::GlassMix),
        ] {
            if self.fits(allowed) && self.indexed & needed == needed {
                return tag;
            }
        }
        Hint::F
    }
}

// No Metal dependency, no heap allocation, no alignment requirements.
// Positive cases do not authorize overwriting the original continuous paint.w.
pub fn inspect_upload(
    vert: &[u8],
    idx: &[u8],
    nv: usize,
    ni: usize,
    width: usize,
) -> Option<Upload> {
    let all = validate_layout(vert, idx, nv, ni, width)?;
    let indexed = checked_indices(vert, idx, nv, width)?;
    Some(Upload { all, indexed })
}

// Alternative to inspect_upload. The caller supplies the original m.scenery
// order with t.far index ranges. Store this beside the SAME immutable upload.
// A stale or reordered range table must be discarded, never indexed by page ID.
pub fn inspect_ranges(
    vert: &[u8],
    idx: &[u8],
    nv: usize,
    ni: usize,
    width: usize,
    ranges: impl IntoIterator<Item = std::ops::Range<u32>>,
) -> Option<(Upload, Box<[u128]>)> {
    let all = validate_layout(vert, idx, nv, ni, width)?;
    let mut indexed = 0;
    let mut end = 0;
    let mut masks = Vec::new();
    for ix in ranges {
        if ix.start as usize != end || ix.is_empty() || ix.end as usize > ni || ix.end % 3 != 0 {
            return None;
        }
        let next = ix.end as usize;
        let mask = checked_indices(vert, &idx[end * width..next * width], nv, width)?;
        masks.push(mask);
        indexed |= mask;
        end = next;
    }
    if end != ni {
        return None;
    }
    Some((Upload { all, indexed }, masks.into_boxed_slice()))
}

fn validate_layout(vert: &[u8], idx: &[u8], nv: usize, ni: usize, width: usize) -> Option<u128> {
    if nv == 0
        || ni == 0
        || ni % 3 != 0
        || !matches!(width, 2 | 4)
        || (width == 2 && nv > 65536)
        || nv.checked_mul(24)? != vert.len()
        || ni.checked_mul(width)? != idx.len()
    {
        return None;
    }
    let mut all = 0_u128;
    for row in vert.chunks_exact(24) {
        all |= 1_u128.checked_shl(row[15] as u32)?; // Char4, high-bit values unsupported
    }
    Some(all)
}
fn checked_indices(vert: &[u8], idx: &[u8], nv: usize, width: usize) -> Option<u128> {
    let mut indexed = 0_u128;
    let lookup = |i: usize| -> Option<u8> {
        if i >= nv {
            None
        } else {
            Some(vert[i * 24 + 15])
        }
    };
    let mut tri = |a, b, c| {
        let k = lookup(a)?;
        if lookup(b)? != k || lookup(c)? != k {
            return None;
        }
        indexed |= 1_u128 << k;
        Some(())
    };
    match width {
        2 => {
            for t in idx.chunks_exact(6) {
                let at = |p: usize| u16::from_le_bytes([t[p], t[p + 1]]) as usize;
                tri(at(0), at(2), at(4))?;
            }
        }
        4 => {
            for t in idx.chunks_exact(12) {
                let at =
                    |p: usize| u32::from_le_bytes([t[p], t[p + 1], t[p + 2], t[p + 3]]) as usize;
                tri(at(0), at(4), at(8))?;
            }
        }
        _ => return None,
    }
    Some(indexed)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fake(keys: &[u8], indices: &[u32], width: usize) -> Option<Upload> {
        let mut v = vec![0; 24 * keys.len()];
        for (i, &k) in keys.iter().enumerate() {
            v[i * 24 + 15] = k;
        }
        let mut idx = Vec::new();
        for i in indices {
            idx.extend_from_slice(&i.to_le_bytes()[..width]);
        }
        inspect_upload(&v, &idx, keys.len(), indices.len(), width)
    }
    #[test]
    fn signatures_come_from_actual_references() {
        for (keys, tag) in [
            ([37, 40, 43], Hint::History),
            ([32, 37, 60], Hint::Ordinary),
            ([32, 37, 46], Hint::GlassMix),
            ([32, 37, 63], Hint::F),
        ] {
            for w in [2, 4] {
                let v = keys.map(|k| [k; 3]).concat();
                let got = fake(&v, &[0, 1, 2, 3, 4, 5, 6, 7, 8], w).unwrap();
                assert_eq!(got.hint(), tag);
                assert!(got.fits(KEEP_A1));
                assert_eq!(fake(&v, &[0, 1, 2], w).unwrap().hint(), Hint::F);
            }
        }
    }
    #[test]
    fn rejects_mixed_even_when_every_key_is_allowed() {
        for w in [2, 4] {
            assert!(fake(&[0, 32, 32], &[0, 1, 2], w).is_none());
            assert!(fake(&[32, 32, 33], &[0, 1, 2], w).is_none());
        }
    }
    #[test]
    fn absent_31_is_insufficient() {
        for k in [
            1, 6, 14, 16, 23, 27, 28, 30, 31, 34, 35, 49, 51, 52, 53, 64, 68, 127,
        ] {
            assert!(!fake(&[k; 3], &[0, 1, 2], 4).unwrap().fits(KEEP_A1));
        }
        assert!(fake(&[255; 3], &[0, 1, 2], 4).is_none());
        assert!(!fake(&[32, 32, 32, 31], &[0, 1, 2], 4)
            .unwrap()
            .fits(KEEP_A1));
    }
    #[test]
    fn range_cover_and_mixed_page() {
        let mut v = [0u8; 144];
        for (i, &k) in [32, 32, 32, 35, 35, 35].iter().enumerate() {
            v[i * 24 + 15] = k;
        }
        for w in [2, 4] {
            let idx: Vec<u8> = (0_u32..6)
                .flat_map(|i| i.to_le_bytes()[..w].to_vec())
                .collect();
            let inspect =
                |rs: &[std::ops::Range<u32>]| inspect_ranges(&v, &idx, 6, 6, w, rs.iter().cloned());
            let (page, masks) = inspect(&[0..3, 3..6]).unwrap();
            assert_eq!(Some(page), inspect_upload(&v, &idx, 6, 6, w));
            assert!(!page.fits(KEEP_A1));
            assert_eq!(masks[0] & !KEEP_A1, 0);
            assert_ne!(masks[1] & !KEEP_A1, 0);
            for bad in [
                vec![],
                vec![0..3],
                vec![0..2, 2..6],
                vec![3..6],
                vec![0..0, 0..6],
                vec![0..3, 0..6],
                vec![0..9],
            ] {
                assert!(inspect(&bad).is_none());
            }
        }
    }
    #[test]
    fn malformed() {
        assert!(fake(&[], &[], 2).is_none());
        assert!(fake(&[0; 3], &[0, 1, 2, 0], 4).is_none());
        assert!(fake(&[0; 3], &[0, 1, 3], 2).is_none());
        assert!(fake(&[0; 3], &[0, 1, u32::MAX], 4).is_none());
        assert!(inspect_upload(&[0; 71], &[0; 6], 3, 3, 2).is_none());
        assert!(inspect_upload(&[0; 72], &[0; 5], 3, 3, 2).is_none());
        assert!(inspect_upload(&[0; 72], &[0; 9], 3, 3, 3).is_none());
        assert!(inspect_upload(&[0; 72], &[0; 12], usize::MAX, 3, 4).is_none());
        assert!(inspect_upload(&[0; 72], &[0; 12], 3, usize::MAX, 4).is_none());
        assert!(inspect_upload(&vec![0; 65537 * 24], &[0; 6], 65537, 3, 2).is_none());
        assert!(inspect_upload(&vec![0; 65536 * 24], &[0; 6], 65536, 3, 2).is_some());
    }
}
