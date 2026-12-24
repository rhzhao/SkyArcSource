//! Mac offline test host only. Runs the B/r2 selector once per immutable facade
//! upload. It reads the uploaded vertex and index bytes in place, without a
//! temporary index array. A failed selection is F. Std only.
#[path = "mac_b_route.rs"]
#[allow(dead_code)]
mod route;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Choice {
    /// None: B does not understand the upload.
    pub fb: Option<bool>,
    /// The whole selection. Nothing is copied before it.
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

pub fn choose(vertices: &[u8], indices: &[u8], width: usize) -> Choice {
    let t = std::time::Instant::now();
    let fb = route::select_raw(vertices, indices, width).map(|d| d.fb);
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
    /// One material per row, everything else zero.
    fn rows(tags: impl IntoIterator<Item = u8>) -> Vec<u8> {
        let mut v = vec![];
        for t in tags {
            let mut r = [0u8; 24];
            r[15] = t;
            v.extend(r);
        }
        v
    }
    /// One material per triangle, unshared corners.
    fn mesh(tags: &[u8]) -> (Vec<u8>, Vec<u32>) {
        (rows(tags.iter().flat_map(|&t| [t; 3])), (0..tags.len() as u32 * 3).collect())
    }
    fn alternate(a: u8, b: u8) -> Vec<u8> { (0..800).map(|k| if k % 2 == 0 { a } else { b }).collect() }
    fn pack(i: &[u32], width: usize) -> Vec<u8> {
        i.iter().flat_map(|x| {
            assert!(width == 4 || *x < 65536);
            x.to_le_bytes().into_iter().take(width)
        }).collect()
    }
    fn refused(c: Choice) -> bool {
        (c.fb, Choice::takes(Some(c)), Choice::label(Some(c)).0) == (None, false, "none")
    }

    #[test]
    fn host_api_is_unchanged() {
        let _: fn(&[u8], &[u8], usize) -> Choice = choose;
        let _: fn() -> bool = requested;
        let c = |fb| Some(Choice { fb, ns: 7 });
        assert_eq!([None, c(None), c(Some(false)), c(Some(true))].map(Choice::takes), [false, false, false, true]);
        assert_eq!([None, c(None), c(Some(false)), c(Some(true))].map(Choice::label), [("-", 0), ("none", 7), ("0", 7), ("1", 7)]);
    }
    #[test]
    fn both_widths_reach_the_real_selector() {
        for (b, want) in [(40, true), (64, true), (33, false), (54, false), (32, false), (0, false)] {
            let (v, i) = mesh(&alternate(0, b));
            assert_eq!(route::select(&v, &i).unwrap().fb, want);
            for w in [2, 4] {
                let c = choose(&v, &pack(&i, w), w);
                assert_eq!((c.fb, Choice::takes(Some(c))), (Some(want), want), "{b} {w}");
            }
        }
    }
    /// One wall triangle beside one paving triangle. A swapped, cut or sign
    /// extended index would leave the only wall row.
    #[test]
    fn index_bytes_are_little_endian() {
        for (w, wall) in [(2, 1u32), (2, 258), (2, 32768), (2, 65535), (4, 258), (4, 65535), (4, 65536), (4, 65794)] {
            let mut v = rows(std::iter::repeat(0).take(65795));
            v[wall as usize * 24 + 15] = 40;
            let raw = pack(&[wall, wall, wall, 0, 0, 0], w);
            assert_eq!(choose(&v, &raw, w).fb, Some(true), "{w} {wall}");
            v[wall as usize * 24 + 15] = 0;
            assert_eq!(choose(&v, &raw, w).fb, Some(false), "{w} {wall}");
        }
    }
    #[test]
    fn unaligned_slices_read_the_same() {
        let (v, i) = mesh(&alternate(0, 40));
        for w in [2, 4] {
            for pad in 1..4 {
                let shift = |b: Vec<u8>| [vec![255; pad], b].concat();
                assert_eq!(choose(&shift(v.clone())[pad..], &shift(pack(&i, w))[pad..], w).fb, Some(true));
            }
        }
    }
    /// Same vertices, same triangles, another order. Order and sharing count.
    #[test]
    fn index_order_matters() {
        let (v, i) = mesh(&alternate(0, 40));
        let sorted: Vec<u32> = (0..2)
            .flat_map(|p| i.chunks(3).skip(p).step_by(2).flatten().copied().collect::<Vec<_>>()).collect();
        assert!(sorted != i && sorted.len() == i.len());
        for w in [2, 4] {
            assert_eq!(choose(&v, &pack(&i, w), w).fb, Some(true));
            assert_eq!(choose(&v, &pack(&sorted, w), w).fb, Some(false));
        }
        // Two shared rows give the same answer as unshared corners.
        let v = rows([0, 40]);
        let shared: Vec<u32> = (0..800).flat_map(|k| [k % 2; 3]).collect();
        for w in [2, 4] { assert_eq!(choose(&v, &pack(&shared, w), w).fb, Some(true)); }
    }
    #[test]
    fn share_is_one_window_in_twenty() {
        for (n, want) in [(160, true), (161, false)] {
            let mut t = vec![0u8; n];
            t[159] = 40;
            let (v, i) = mesh(&t);
            for w in [2, 4] { assert_eq!(choose(&v, &pack(&i, w), w).fb, Some(want), "{n} {w}"); }
        }
    }
    #[test]
    fn bad_buffers_are_f() {
        let (v, i) = mesh(&alternate(0, 40));
        for w in [2, 4] {
            let raw = pack(&i, w);
            assert!(refused(choose(&[], &raw, w)));
            assert!(refused(choose(&v[1..], &raw, w)));
            assert!(refused(choose(&v, &[], w)));
            assert!(refused(choose(&v, &raw[1..], w)));             // half an index
            assert!(refused(choose(&v, &raw[..raw.len() - w], w))); // half a triangle
            for wrong in [0, 1, 3, 8] { assert!(refused(choose(&v, &raw, wrong)), "{wrong}"); }
            // First row past the end and the largest value, at the first and last corner.
            for far in [2400u32, if w == 2 { 65535 } else { u32::MAX }] {
                for at in [0, i.len() - 1] {
                    let mut raw = raw.clone();
                    raw[at * w..(at + 1) * w].copy_from_slice(&far.to_le_bytes()[..w]);
                    assert!(refused(choose(&v, &raw, w)), "{w} {far} {at}");
                }
            }
        }
        assert!(refused(choose(&v, &pack(&i, 4), 2))); // the wrong width of the two
    }
    #[test]
    fn mixed_or_unknown_material_is_f() {
        let (v, i) = mesh(&alternate(0, 40));
        for w in [2, 4] {
            let raw = pack(&i, w);
            for corner in [0, 1, 2, 2397, 2398, 2399] {
                let mut mixed = v.clone();
                mixed[corner * 24 + 15] = 32;
                assert!(refused(choose(&mixed, &raw, w)), "{corner}");
            }
            for tag in [68, 127, 128, 255] {
                let mut foreign = v.clone();
                for k in 2397..2400 { foreign[k * 24 + 15] = tag; }
                assert!(refused(choose(&foreign, &raw, w)), "{tag}");
            }
        }
    }
    #[test]
    fn edit_and_undo_follow_the_bytes() {
        let (v, i) = mesh(&alternate(0, 40));
        let mut edited = v.clone();
        for r in edited.chunks_exact_mut(24).filter(|r| r[15] == 40) { r[15] = 33; }
        for w in [2, 4] {
            let raw = pack(&i, w);
            assert_eq!([&v, &edited, &v].map(|b| choose(b, &raw, w).fb), [Some(true), Some(false), Some(true)]);
        }
    }
}
