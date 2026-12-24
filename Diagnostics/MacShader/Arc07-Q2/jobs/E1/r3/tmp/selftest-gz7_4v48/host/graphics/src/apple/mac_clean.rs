//! Mac offline test host only. Runs the unmodified B/r1 `select` once per
//! immutable facade upload, on the uploaded vertex and index bytes.
//! A failed selection is F. Std only.
#[path = "mac_b_route.rs"]
#[allow(dead_code)]
mod route;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Choice {
    /// None: B does not understand the upload.
    pub fb: Option<bool>,
    /// Index widening plus selection.
    pub ns: u64,
}
impl Choice {
    pub fn takes(c: Option<Choice>) -> bool { c.and_then(|c| c.fb) == Some(true) }
    pub fn label(c: Option<Choice>) -> (&'static str, u64) {
        match c {
            None => ("-", 0),
            Some(c) => (match c.fb { Some(true) => "1", Some(false) => "0", None => "none" }, c.ns),
        }
    }
}

/// Little-endian u16 or u32 indices, in upload order.
fn widen(raw: &[u8], width: usize) -> Option<Vec<u32>> {
    if !matches!(width, 2 | 4) || raw.len() % width != 0 { return None; }
    Some(raw.chunks_exact(width).map(|b| match *b {
        [a, b] => u32::from(u16::from_le_bytes([a, b])),
        [a, b, c, d] => u32::from_le_bytes([a, b, c, d]),
        _ => unreachable!(),
    }).collect())
}

pub fn choose(vertices: &[u8], indices: &[u8], width: usize) -> Choice {
    let t = std::time::Instant::now();
    let fb = widen(indices, width).and_then(|i| route::select(vertices, &i)).map(|d| d.fb);
    Choice { fb, ns: t.elapsed().as_nanos() as u64 }
}

/// Only the single-alternative path with MAC_RULE=cleanfb pays for selection.
pub fn requested() -> bool {
    let is = |k: &str, v: &str| std::env::var_os(k).is_some_and(|x| x == v);
    is("SKYARC_LAB_GATE", "P1B") && is("MAC_RULE", "cleanfb") && std::env::var_os("MAC_MULTI").is_none()
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Alternating small triangles of two materials, unshared corners.
    fn mesh(a: u8, b: u8) -> (Vec<u8>, Vec<u32>) {
        let mut v = vec![];
        for k in 0..800 {
            for p in [[0f32, 0., 0.], [0.2, 0., 0.], [0., 1., 0.]] {
                let mut r = [0u8; 24];
                for j in 0..3 { r[4 * j..4 * j + 4].copy_from_slice(&p[j].to_le_bytes()); }
                r[15] = if k % 2 == 0 { a } else { b };
                v.extend(r);
            }
        }
        (v, (0..2400).collect())
    }
    fn wide(i: &[u32]) -> Vec<u8> { i.iter().flat_map(|x| x.to_le_bytes()).collect() }
    fn short(i: &[u32]) -> Vec<u8> { i.iter().flat_map(|&x| (x as u16).to_le_bytes()).collect() }

    #[test]
    fn both_widths_reach_the_real_selector() {
        for (b, want) in [(40, true), (33, false), (54, false), (0, false)] {
            let (v, i) = mesh(0, b);
            assert_eq!(route::select(&v, &i).unwrap().fb, want);
            for (raw, w) in [(short(&i), 2), (wide(&i), 4)] {
                let c = choose(&v, &raw, w);
                assert_eq!((c.fb, Choice::takes(Some(c))), (Some(want), want), "{b} {w}");
            }
        }
    }
    #[test]
    fn index_order_is_kept() {
        let i = [65535u32, 0, 7, 258, 3, 1];
        assert_eq!(widen(&short(&i), 2).unwrap(), i);
        let i = [u32::MAX, 65536, 0, 0x01020304, 2, 1];
        assert_eq!(widen(&wide(&i), 4).unwrap(), i);
        // Grouping equal materials removes the mixing, so order must matter.
        let (v, i) = mesh(0, 40);
        let sorted: Vec<u32> = (0..2).flat_map(|p| i.chunks(3).skip(p).step_by(2).flatten().copied().collect::<Vec<_>>()).collect();
        assert_eq!(choose(&v, &wide(&sorted), 4).fb, Some(false));
    }
    #[test]
    fn failures_are_f() {
        let (v, i) = mesh(0, 40);
        let raw = wide(&i);
        let mut mixed = v.clone(); mixed[15] = 32;
        let mut foreign = v.clone(); for k in 0..3 { foreign[24 * k + 15] = 68; }
        let mut far = raw.clone(); far[..4].copy_from_slice(&u32::MAX.to_le_bytes());
        for c in [choose(&[], &raw, 4), choose(&v, &[], 4), choose(&v[1..], &raw, 4), choose(&v, &raw[1..], 4),
            choose(&v, &raw[..8], 4), choose(&v, &raw, 3), choose(&v, &raw, 0), choose(&v, &raw, 2),
            choose(&mixed, &raw, 4), choose(&foreign, &raw, 4), choose(&v, &far, 4)] {
            assert_eq!((c.fb, Choice::takes(Some(c)), Choice::label(Some(c)).0), (None, false, "none"));
        }
        assert!(!Choice::takes(None));
        assert_eq!(Choice::label(None), ("-", 0));
    }
}
