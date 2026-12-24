//! No Metal dependencies. These checks never authorize an omission.
use std::ops::Range;

// 64 KiB maximum result buffer per encoder. One u64 at each end is a control.
pub const GROUP: usize = 8192 - 2;
pub const FRAMES: u32 = 690;

#[derive(Clone, Debug)]
pub struct Slot {
    pub page: usize,
    pub tile: usize,
    pub parent: Range<u32>,
    pub first: u32,
    pub count: u32,
    pub plane: u8,
    pub bounds: [f32; 6],
}

#[derive(Default, Clone, Copy, Eq, PartialEq, Debug)]
pub struct Totals {
    pub batches: u32,
    pub rejected: u32,
    pub selected: u64,
    pub triangles: u64,
}

pub fn validate(slots: &[Slot]) -> Result<Totals, String> {
    let mut t = Totals::default();
    let mut prev: Option<&Slot> = None;
    for (i, s) in slots.iter().enumerate() {
        if s.count == 0
            || s.first % 3 != 0
            || s.count % 3 != 0
            || s.plane > 4
            || s.first < s.parent.start
            || s.first
                .checked_add(s.count)
                .is_none_or(|end| end > s.parent.end)
            || (s.plane != 0
                && (0..3).any(|k| {
                    let (lo, hi) = (s.bounds[k], s.bounds[k + 3]);
                    !lo.is_finite() || !hi.is_finite() || lo > hi
                }))
        {
            return Err(format!("invalid range/plane/bounds slot={i} {s:?}"));
        }
        let mut first = s.parent.start;
        if let Some(p) = prev {
            let end = p.first + p.count;
            if (s.page, s.tile) == (p.page, p.tile) {
                if s.parent != p.parent {
                    return Err(format!("changed parent slot={i}"));
                }
                first = end;
            } else if (s.page, s.tile) < (p.page, p.tile)
                || end != p.parent.end
                || (s.page == p.page && s.parent.start < end)
            {
                return Err(format!("reorder/overlap/truncated parent slot={i}"));
            }
        }
        if s.first != first {
            return Err(format!(
                "hole/overlap slot={i} expected={first} got={}",
                s.first
            ));
        }
        t.batches = t.batches.checked_add(1).ok_or("slot overflow")?;
        t.selected += u64::from(s.count / 3);
        if s.plane != 0 {
            t.rejected += 1;
            t.triangles += u64::from(s.count / 3);
        }
        prev = Some(s);
    }
    if prev.is_some_and(|p| p.first + p.count != p.parent.end) {
        return Err("truncated last parent".into());
    }
    Ok(t)
}

pub fn controls(words: &[u64], len: usize) -> Result<&[u64], String> {
    if len > GROUP || words.len() != len + 2 || words[0] != 1 || words[len + 1] != 2 {
        return Err(format!(
            "bad visibility controls: len={len} head={:?} tail={:?}",
            words.first(),
            words.last()
        ));
    }
    Ok(&words[1..len + 1])
}

pub fn reject_hit(s: &Slot, samples: u64) -> Result<(), String> {
    if s.plane != 0 && samples != 0 {
        return Err(format!("V-A unsafe: passed={samples} {s:?}"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rows() -> Vec<Slot> {
        [0, 3, 6]
            .into_iter()
            .map(|first| Slot {
                page: 1,
                tile: 2,
                first,
                count: 3,
                parent: 0..9,
                bounds: [0.; 6],
                plane: u8::from(first == 3),
            })
            .collect()
    }
    #[test]
    fn order_gaps_between_visible_parents_only() {
        let mut r = rows();
        assert_eq!(
            validate(&r).unwrap(),
            Totals {
                batches: 3,
                rejected: 1,
                selected: 3,
                triangles: 1
            }
        );
        r.push(Slot {
            tile: 4,
            parent: 12..15,
            first: 12,
            ..r[0].clone()
        });
        r.push(Slot {
            page: 2,
            tile: 0,
            parent: 0..3,
            ..r[0].clone()
        });
        assert!(validate(&r).is_ok());
        r.swap(3, 4);
        assert!(validate(&r).is_err());
    }
    #[test]
    fn truncated_duplicate_and_shifted() {
        for i in 0..3 {
            let mut r = rows();
            r.remove(i);
            assert!(validate(&r).is_err());
            let mut r = rows();
            r.insert(i, r[i].clone());
            assert!(validate(&r).is_err());
            let mut r = rows();
            r[i].parent.end += 3;
            assert!(validate(&r).is_err());
        }
    }
    #[test]
    fn malformed_range_or_proof() {
        let mut r = rows();
        r[1].bounds[0] = f32::NAN;
        assert!(validate(&r).is_err());
        r[1].plane = 0;
        assert!(validate(&r).is_ok());
        for n in [0, 2, 4, u32::MAX] {
            r[1].count = n;
            assert!(validate(&r).is_err());
        }
        let mut r = rows();
        r[1].plane = 5;
        assert!(validate(&r).is_err());
    }
    #[test]
    fn both_controls_even_for_empty_batch() {
        assert!(controls(&[1, 2], 0).unwrap().is_empty());
        assert_eq!(controls(&[1, 0, 19, 2], 2).unwrap(), &[0, 19]);
        for words in [
            &[0, 0, 2][..],
            &[1, 0, 0],
            &[2, 0, 1],
            &[1, 0],
            &[1, 0, 0, 2],
        ] {
            assert!(controls(words, 1).is_err());
        }
        assert!(controls(&[], usize::MAX).is_err());
        let mut words = vec![0; GROUP + 2];
        words[0] = 1;
        words[GROUP + 1] = 2;
        assert_eq!(controls(&words, GROUP).unwrap().len(), GROUP);
        assert_eq!((GROUP + 1) * 8, 65528);
    }
    #[test]
    fn one_passing_sample_stops() {
        let r = rows();
        assert!(reject_hit(&r[0], 1).is_ok());
        assert!(reject_hit(&r[1], 0).is_ok());
        assert!(reject_hit(&r[1], 1).is_err());
        assert!(reject_hit(&r[1], u64::MAX).is_err());
    }
}
