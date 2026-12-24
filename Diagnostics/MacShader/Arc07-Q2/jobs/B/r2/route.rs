//! B/r2 page selector for the shared wall exit. Std only. Input is the exact
//! bytes of one upload: 24-byte FacadeVertex rows and its index buffer. It takes
//! no page id, place, camera, time or frame.
//!
//! R2 can save work only when a wall fragment shares a SIMD group with a
//! fragment that already uses the ordinary tail. This counts index windows that
//! hold both. Metal, glass, panes, lamps and 1..=5 get no credit in either
//! direction, since R2 leaves their code path alone. Index order is a stand-in
//! for neighbourhood, not a model of the hardware. SHARE is an assumption that
//! no timing supports yet. F and R2 follow the same material rules, so a poor
//! choice costs time, not correctness.

pub const STRIDE: usize = 24;
/// Eight quads fill one 32-wide group, so eight small triangles can share one.
pub const WINDOW: usize = 8;
/// R2 is chosen when at least one window in SHARE holds both kinds.
pub const SHARE: u64 = 20;

const WALL: u8 = 1;
const TAIL: u8 = 2;

/// None: this material byte is not known to F's facade upload.
fn kind(m: u8) -> Option<u8> {
    Some(match m {
        38..=45 | 64 => WALL,
        // Own exit in F: lamps and water, trims, glass, panes, 31.
        31..=35 | 37 | 47 | 49 | 51..=60 | 63 => 0,
        // Own exit when vertical, ordinary tail when level: not credited.
        1..=5 => 0,
        0 | 6..=30 | 36 | 46 | 48 | 50 | 61 | 62 | 65..=67 => TAIL,
        _ => return None,
    })
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Decision {
    /// Use the R2 library. The name keeps the existing host call unchanged.
    pub fb: bool,
    pub windows: u64,
    pub both: u64,
    pub walls: u64,
}

fn scan(vertices: &[u8], count: usize, mut index: impl FnMut(usize) -> usize) -> Option<Decision> {
    if vertices.is_empty() || vertices.len() % STRIDE != 0 || count == 0 || count % 3 != 0 { return None; }
    let rows = vertices.len() / STRIDE;
    let mut tag = |k: usize| { let i = index(k); (i < rows).then(|| vertices[i * STRIDE + 15]) };
    let (mut d, mut seen) = (Decision::default(), 0u8);
    let triangles = count / 3;
    for t in 0..triangles {
        let m = tag(3 * t)?;
        if tag(3 * t + 1)? != m || tag(3 * t + 2)? != m { return None; }
        let k = kind(m)?;
        d.walls += u64::from(k == WALL);
        seen |= k;
        if t % WINDOW == WINDOW - 1 || t + 1 == triangles {
            d.windows += 1;
            d.both += u64::from(seen == WALL | TAIL);
            seen = 0;
        }
    }
    d.fb = d.both > 0 && d.both * SHARE >= d.windows;
    Some(d)
}

/// Widened indices, as the current host passes them. None means draw with F.
pub fn select(vertices: &[u8], indices: &[u32]) -> Option<Decision> {
    scan(vertices, indices.len(), |k| indices[k] as usize)
}

/// Uploaded little-endian u16 or u32 index bytes, read in place without a copy.
pub fn select_raw(vertices: &[u8], indices: &[u8], width: usize) -> Option<Decision> {
    if !matches!(width, 2 | 4) || indices.len() % width != 0 { return None; }
    scan(vertices, indices.len() / width, |k| {
        let b = &indices[k * width..(k + 1) * width];
        b.iter().rev().fold(0usize, |a, &x| a << 8 | usize::from(x))
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn mesh(tags: &[u8]) -> (Vec<u8>, Vec<u32>) {
        let mut v = vec![0u8; tags.len() * 3 * STRIDE];
        for (k, row) in v.chunks_exact_mut(STRIDE).enumerate() { row[15] = tags[k / 3]; }
        (v, (0..tags.len() as u32 * 3).collect())
    }
    fn alternate(a: u8, b: u8) -> Vec<u8> { (0..800).map(|k| if k % 2 == 0 { a } else { b }).collect() }
    fn bytes(i: &[u32], width: usize) -> Vec<u8> { i.iter().flat_map(|x| x.to_le_bytes()[..width].to_vec()).collect() }

    #[test]
    fn only_wall_and_tail_earn_credit() {
        for wall in (38..=45).chain([64]) {
            let (v, i) = mesh(&alternate(0, wall));
            let d = select(&v, &i).unwrap();
            assert_eq!((d.fb, d.windows, d.both, d.walls), (true, 100, 100, 400));
        }
        for other in [31, 32, 33, 34, 35, 37, 47, 54, 58, 59, 60, 63, 3] {
            for base in [0, 40] {
                let (v, i) = mesh(&alternate(base, other));
                assert_eq!(select(&v, &i).unwrap().both, 0, "{base} {other}");
            }
        }
    }
    #[test]
    fn separated_materials_stay_on_f() {
        let mut t = alternate(0, 40);
        t.sort();
        let (v, i) = mesh(&t);
        let d = select(&v, &i).unwrap();
        assert_eq!((d.fb, d.both, d.walls), (false, 0, 400));
    }
    #[test]
    fn share_boundary_and_short_last_window() {
        let mut t = vec![0u8; 160]; // 20 windows
        t[159] = 40;
        let (v, i) = mesh(&t);
        assert!(select(&v, &i).unwrap().fb);
        t.push(0); // the 21st, partial window drops the share below 1 in 20
        let (v, i) = mesh(&t);
        let d = select(&v, &i).unwrap();
        assert_eq!((d.fb, d.windows, d.both), (false, 21, 1));
    }
    #[test]
    fn both_index_widths_agree() {
        let (v, i) = mesh(&alternate(0, 40));
        for w in [2, 4] { assert_eq!(select_raw(&v, &bytes(&i, w), w), select(&v, &i)); }
    }
    #[test]
    fn unknown_uploads_are_f() {
        let (v, i) = mesh(&alternate(0, 40));
        let raw = bytes(&i, 4);
        assert_eq!(select(&[], &i), None);
        assert_eq!(select(&v[1..], &i), None);
        assert_eq!(select(&v, &[]), None);
        assert_eq!(select(&v, &i[1..]), None);
        assert_eq!(select_raw(&v, &raw[1..], 4), None);
        assert_eq!(select_raw(&v, &raw, 3), None);
        assert_eq!(select_raw(&v, &raw, 0), None);
        let mut far = i.clone();
        far[5] = u32::MAX;
        assert_eq!(select(&v, &far), None);
        let mut mixed = v.clone();
        mixed[15] = 32;
        assert_eq!(select(&mixed, &i), None);
        for bad in [68, 127, 128, 255] {
            let (v, i) = mesh(&alternate(0, bad));
            assert_eq!(select(&v, &i), None, "{bad}");
        }
    }
    #[test]
    fn edit_and_undo_follow_the_bytes() {
        let (old, i) = mesh(&alternate(0, 40));
        let (new, _) = mesh(&alternate(0, 33));
        let first = select(&old, &i);
        assert!(first.unwrap().fb && !select(&new, &i).unwrap().fb);
        assert_eq!(select(&old, &i), first);
    }
}
