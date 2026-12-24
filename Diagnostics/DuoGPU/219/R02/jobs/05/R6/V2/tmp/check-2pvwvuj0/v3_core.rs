//! No Metal dependencies. These checks never authorize an omission.
use std::ops::Range;

// 64 KiB maximum result buffer per encoder. One u64 at each end is a control.
pub const GROUP: usize = 8192 - 3;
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

// 218 embeds eight KOVIK005 packets. Page zero is an unrelated dynamic
// survey mesh. No missing or noncompact packet is an acceptable proof.
pub const FROZEN: &[(usize, u32)] = &[
    (39, 594294),
    (21, 1492548),
    (19, 59772),
    (19, 372507),
    (12, 1499892),
    (36, 1493970),
    (15, 1497126),
    (18, 1497288),
    (20, 1497768),
    (42, 429333),
    (13, 454611),
    (18, 1496943),
    (21, 1497147),
    (6, 1497219),
    (21, 1496796),
    (9, 1497534),
    (6, 1498164),
    (26, 1428537),
    (32, 1492560),
    (14, 1489896),
    (4, 412869),
    (44, 401946),
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Page {
    pub generation: u64,
    pub tiles: usize,
    pub indices: u32,
    pub width: u32,
    pub main_width: u32,
}

// Independent reconstruction of the 218 subset calls, including the base
// survey page. Compare with the real draw sequence and V1 frame ledger.
#[derive(Default, Debug, PartialEq, Eq)]
pub struct Summary {
    pub pages: usize,
    pub parents: usize,
    pub draws: usize,
    pub uploads: u64,
    pub parent_hash: u64,
    pub a_hash: u64,
}
fn append(h: &mut u64, fields: &[u64]) {
    for x in fields {
        *h = (*h ^ *x).wrapping_mul(0x100000001b3);
    }
}
impl Summary {
    pub fn page(
        &mut self,
        page: usize,
        generation: u64,
        width: u32,
        entries: impl Iterator<Item = (usize, Range<u32>, u32)>,
    ) -> Result<Vec<Range<u32>>, String> {
        if self.pages != page || !matches!(width, 2 | 4) || (generation == 0) != (page == 0) {
            return Err("wrong A page sequence".into());
        }
        self.pages += 1;
        append(&mut self.uploads, &[page as u64, generation, width.into()]);
        let mut runs: Vec<Range<u32>> = Vec::new();
        let mut last = None;
        for (tile, ix, reach) in entries {
            if ix.is_empty()
                || ix.start % 3 != 0
                || ix.end % 3 != 0
                || last.is_some_and(|i| i >= tile)
            {
                return Err("invalid A parent".into());
            }
            last = Some(tile);
            self.parents += 1;
            append(
                &mut self.parent_hash,
                &[
                    page as u64,
                    tile as u64,
                    ix.start.into(),
                    ix.end.into(),
                    reach.into(),
                ],
            );
            match runs.last_mut() {
                Some(r) if r.end > ix.start => return Err("overlapping A parents".into()),
                Some(r) if r.end == ix.start => r.end = ix.end,
                _ => runs.push(ix),
            }
        }
        self.draws += runs.len();
        append(
            &mut self.a_hash,
            &[page as u64, width.into(), runs.len() as u64],
        );
        for r in &runs {
            append(&mut self.a_hash, &[r.start.into(), r.end.into()]);
        }
        Ok(runs)
    }
}

#[derive(Debug, PartialEq, Eq, Clone)]
pub struct Draw {
    pub object: usize,
    pub generation: u64,
    pub width: u64,
    pub range: Range<u32>,
}
pub fn actual(planned: &[Draw], observed: Option<&[Draw]>) -> Result<(), String> {
    let seen = observed.ok_or("no draw tap")?;
    if seen == planned {
        return Ok(());
    }
    let ix = planned.iter().zip(seen).take_while(|(a, b)| a == b).count();
    Err(format!(
        "A draw mismatch at {ix}, planned {} actual {}",
        planned.len(),
        seen.len()
    ))
}

pub fn inventory(pages: &[Page]) -> Result<(), String> {
    if pages.len() != FROZEN.len() {
        return Err("incomplete compact page set".into());
    }
    for (i, p) in pages.iter().enumerate() {
        if p.generation == 0
            // atlas150/02 page 1 is short in A. VO uses a separate aligned
            // u32 witness copy for its odd starts. Never widen the main draw.
            || p.main_width != if i==2 {2} else {4}
            || p.width!=4
            || (p.tiles, p.indices) != FROZEN[i]
            || pages[..i].iter().any(|x| x.generation == p.generation)
        {
            return Err(format!("bad upload/shape page={} {p:?}", i + 1));
        }
    }
    Ok(())
}

pub fn coverage(
    pages: &[Page],
    expected: &[(usize, usize, Range<u32>)],
    slots: &[Slot],
) -> Result<Totals, String> {
    inventory(pages)?;
    // A fully checked view may legitimately select no compact parents.
    // Never let empty observation alone stand in for a successful visit.
    if expected.is_empty() && slots.is_empty() {
        return Ok(Totals::default());
    }
    let t = validate(slots)?;
    let mut parents = expected.iter();
    let mut last = None;
    let (mut kept, mut suffix) = (false, false);
    for s in slots {
        // Exactly one kept interval (possibly empty) per A draw. A
        // contiguous pair of selected parents is still a single draw.
        if last != Some((s.page, s.first)) {
            kept = false;
            suffix = false;
        }
        if s.plane == 0 {
            if suffix {
                return Err("interior hole in A draw".into());
            }
            kept = true;
        } else if kept {
            suffix = true;
        }
        last = Some((s.page, s.first + s.count));
        let Some(p) = s.page.checked_sub(1).and_then(|i| pages.get(i)) else {
            return Err("missing page".into());
        };
        if s.tile >= p.tiles
            || s.parent.end > p.indices
            || (p.width == 2 && s.first % 2 != 0)
            || (p.main_width == 2 && s.plane != 0)
        {
            return Err("invalid tile or unaligned index".into());
        }
        if s.parent.start == s.first && parents.next() != Some(&(s.page, s.tile, s.parent.clone()))
        {
            return Err("skipped or substituted selected parent".into());
        }
    }
    if parents.next().is_some() {
        return Err("missing last selected parent".into());
    }
    Ok(t)
}

pub fn validate(slots: &[Slot]) -> Result<Totals, String> {
    if slots.is_empty() {
        return Err("empty VO frame".into());
    }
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

// Lead frames occupy [1,60]. 6.18 <= (serial-61)/30 < 7.18.
pub fn port(serial: u32) -> bool {
    (247..=276).contains(&serial)
}

#[derive(Default)]
pub struct Evidence {
    port_visible: bool,
    port_candidate: bool,
}
impl Evidence {
    pub fn note(&mut self, serial: u32, proposal: bool, samples: u64) {
        self.port_visible |= port(serial) && samples > 0;
        self.port_candidate |= port(serial) && proposal;
    }
    pub fn complete(&self) -> bool {
        self.port_visible && self.port_candidate
    }
}

pub fn controls(words: &[u64], len: usize) -> Result<&[u64], String> {
    if len > GROUP || words.len() != len + 3 || words[0] != 1 || words[len + 1..] != [1, 2] {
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
    fn missing_or_invalid_upload() {
        let mut pages: Vec<_> = FROZEN
            .iter()
            .enumerate()
            .map(|(i, &(tiles, indices))| Page {
                generation: i as u64 + 1,
                tiles,
                indices,
                width: 4,
                main_width: if i == 2 { 2 } else { 4 },
            })
            .collect();
        let mut r = rows();
        let one = [(1, 2, 0..9)];
        assert!(coverage(&pages, &one, &r).is_err());
        r[0].plane = 1;
        r[1].plane = 0;
        pages[2].main_width = 4;
        assert!(coverage(&pages, &one, &r).is_err());
        pages[2].main_width = 2;
        r[2].plane = 2;
        let mut adjacent = r.clone();
        adjacent.push(Slot {
            tile: 3,
            parent: 9..12,
            first: 9,
            plane: 0,
            ..r[2].clone()
        });
        assert!(coverage(&pages, &[(1, 2, 0..9), (1, 3, 9..12)], &adjacent).is_err());
        adjacent[3].first = 12;
        adjacent[3].parent = 12..15;
        assert!(coverage(&pages, &[(1, 2, 0..9), (1, 3, 12..15)], &adjacent).is_ok());
        assert!(coverage(&pages, &one, &r).is_ok());
        assert_eq!(coverage(&pages, &[], &[]).unwrap(), Totals::default());
        assert!(coverage(&pages, &one, &[]).is_err());
        assert!(coverage(&pages[1..], &[], &[]).is_err());
        assert!(actual(&[], None).is_err());
        assert!(actual(&[], Some(&[])).is_ok());
        assert!(coverage(&pages, &[], &r).is_err());
        assert!(coverage(&pages, &[(1, 2, 0..9), (3, 0, 0..3)], &r).is_err());
        pages[0].width = 2;
        assert!(coverage(&pages, &one, &r).is_err());
        pages[0].width = 4;
        pages[0].generation = 0;
        assert!(coverage(&pages, &one, &r).is_err());
        pages[0].generation = 2;
        assert!(coverage(&pages, &one, &r).is_err());
        pages[0].generation = 1;
        pages[5].indices += 3;
        assert!(coverage(&pages, &one, &r).is_err());
        pages[5].indices -= 3;
        pages.pop();
        assert!(coverage(&pages, &one, &r).is_err());
    }
    #[test]
    fn physical_split_rejected_even_with_identical_elements() {
        let d = Draw {
            object: 1,
            generation: 3,
            width: 2,
            range: 0..9,
        };
        let plan = std::slice::from_ref(&d);
        let split = [
            Draw {
                range: 0..3,
                ..d.clone()
            },
            Draw {
                range: 3..9,
                ..d.clone()
            },
        ];
        assert!(actual(plan, Some(plan)).is_ok());
        assert!(actual(plan, None).is_err());
        assert!(actual(plan, Some(&split)).is_err());
        for wrong in [
            Draw {
                width: 4,
                ..d.clone()
            },
            Draw {
                object: 8,
                ..d.clone()
            },
            Draw {
                generation: 4,
                ..d.clone()
            },
        ] {
            assert!(actual(plan, Some(&[wrong])).is_err());
        }
    }
    #[test]
    fn parent_lod_and_draw_identity() {
        let make = |reach: u32, segments: &[(usize, Range<u32>)]| {
            let mut out = Summary::default();
            out.page(0, 0, 4, std::iter::empty()).unwrap();
            out.page(
                1,
                9,
                4,
                segments.iter().map(|(i, r)| (*i, r.clone(), reach)),
            )
            .unwrap();
            out
        };
        let a = make(5, &[(0, 0..6), (1, 6..12), (3, 15..18)]);
        let b = make(5, &[(0, 0..12), (3, 15..18)]);
        let c = make(6, &[(0, 0..6), (1, 6..12), (3, 15..18)]);
        assert_eq!((a.pages, a.parents, a.draws), (2, 3, 2));
        assert_ne!(a.parent_hash, b.parent_hash);
        assert_ne!(a.parent_hash, c.parent_hash);
        assert_eq!(a.a_hash, b.a_hash);
        assert_eq!(a.a_hash, c.a_hash);
        assert_ne!(
            a.a_hash,
            make(5, &[(0, 0..6), (1, 9..12), (3, 15..18)]).a_hash
        );
    }
    #[test]
    fn no_vacuous_seal() {
        assert_eq!((1..=FRAMES).filter(|&i| port(i)).count(), 30);
        let mut e = Evidence::default();
        e.note(246, true, 0);
        e.note(277, true, 0);
        e.note(247, false, 20);
        assert!(!e.complete());
        e.note(276, true, 0);
        assert!(e.complete());
        let mut no_visible = Evidence::default();
        no_visible.note(247, true, 0);
        no_visible.note(246, false, 8);
        no_visible.note(277, false, 8);
        assert!(!no_visible.complete());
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
    fn three_controls_even_for_empty_batch() {
        assert!(controls(&[1, 1, 2], 0).unwrap().is_empty());
        assert_eq!(controls(&[1, 0, 19, 1, 2], 2).unwrap(), &[0, 19]);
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
        let mut words = vec![0; GROUP + 3];
        words[0] = 1;
        words[GROUP + 1] = 1;
        words[GROUP + 2] = 2;
        assert_eq!(controls(&words, GROUP).unwrap().len(), GROUP);
        assert_eq!((GROUP + 2) * 8, 65528);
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
