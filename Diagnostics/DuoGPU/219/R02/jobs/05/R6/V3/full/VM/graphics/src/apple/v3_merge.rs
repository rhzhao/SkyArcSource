//! Extra VO-only experiment. Called *after* full validation of the original
//! slots and a complete separate draw of every one of them. No authorization
//! to trim, split or compact any main draw. Slot indices use half-open ranges.
use super::audit::{controls, Page, Slot, GROUP};
use std::ops::Range;

#[derive(Default)]
pub(super) struct Plan {
    pub draws: Vec<Slot>,
    source: Vec<Range<usize>>,
    pub(super) proposals: usize,
}

impl Plan {
    pub(super) fn new(slots: &[Slot], pages: &[Page]) -> Result<Self, String> {
        let mut result = Self::default();
        for (i, s) in slots.iter().enumerate() {
            if s.plane == 0 {
                continue;
            }
            let page = s
                .page
                .checked_sub(1)
                .and_then(|j| pages.get(j))
                .ok_or("missing page")?;
            let end = s.first.checked_add(s.count).ok_or("range overflow")?;
            if page.main_width != 4
                || page.width != 4
                || page.generation == 0
                || s.page == 3
                || s.tile >= page.tiles
                || s.plane > 4
                || s.count == 0
                || s.count % 3 != 0
                || s.first % 3 != 0
                || s.first < s.parent.start
                || end > s.parent.end
                || end > page.indices
            {
                return Err(format!("invalid merge slot {i}"));
            }
            if let (Some(last), Some(run)) = (result.draws.last_mut(), result.source.last_mut()) {
                if run.end == i
                    && last.page == s.page
                    && ((slots[i - 1].tile == s.tile && slots[i - 1].parent == s.parent)
                        || (slots[i - 1].tile < s.tile
                            && slots[i - 1].parent.end == s.parent.start))
                    && last.first.checked_add(last.count) == Some(s.first)
                {
                    last.count = end - last.first;
                    last.parent.end = s.parent.end;
                    run.end = i + 1;
                    continue;
                }
            }
            // These descriptors are only index ranges for count_samples.
            // A merged range has no single plane or culling bounds.
            result.draws.push(Slot {
                plane: 0,
                bounds: [0.; 6],
                ..s.clone()
            });
            result.source.push(i..i + 1);
        }
        result.proposals = result.draws.len();
        Ok(result)
    }

    // Current camera selection only. Stratify across the full retained sequence,
    // before reading any counts. No previous frame or winner is an input.
    pub(super) fn append_port(&mut self, serial: u32, slots: &[Slot]) {
        if !super::audit::port(serial) {
            return;
        }
        let kept: Vec<_> = slots
            .iter()
            .enumerate()
            .filter(|(_, s)| s.plane == 0)
            .collect();
        let n = kept.len().min(16);
        for j in 0..n {
            let (i, s) = kept[(2 * j + 1) * kept.len() / (2 * n)];
            self.draws.push(s.clone());
            self.source.push(i..i + 1);
        }
    }
    pub(super) fn positives(
        &self,
        start: usize,
        hits: &[u64],
        original: &[u64],
    ) -> Result<bool, String> {
        let mut positive = false;
        for (j, &n) in hits.iter().enumerate() {
            let i = start + j;
            if i >= self.proposals {
                let index = self.source.get(i).ok_or("missing control mapping")?.start;
                if original.get(index) != Some(&n) {
                    return Err("VM/VA control disagreement".into());
                }
                positive |= n > 0;
            }
        }
        Ok(positive)
    }

    pub(super) fn record(
        &self,
        serial: u32,
        group: usize,
        pages: &[Page],
        words: &[u64],
        out: &mut impl std::io::Write,
    ) -> Result<(), String> {
        let start = group.checked_mul(GROUP).ok_or("group overflow")?;
        if start >= self.draws.len().max(1) {
            return Err("unexpected merge group".into());
        }
        let len = (self.draws.len() - start).min(GROUP);
        let counts = controls(words, len)?;
        let head = words[0];
        let tail = words[len + 2];
        if len == 0 {
            writeln!(out, "{serial},0,{head},{tail},0,0,0,0,0,0,0,0,0")
                .map_err(|e| e.to_string())?;
        }
        for (j, &hits) in counts.iter().enumerate() {
            let i = start + j;
            let s = &self.draws[i];
            let run = &self.source[i];
            let gen = pages[s.page - 1].generation;
            writeln!(
                out,
                "{serial},{group},{head},{tail},{i},{},{},{},{},{gen},{},{},{hits}",
                run.start,
                run.end,
                s.page,
                s.tile,
                s.first,
                s.first + s.count
            )
            .map_err(|e| e.to_string())?;
            if i < self.proposals && hits != 0 {
                return Err(format!(
                    "merged witness won {hits} at {serial}/{i}, slots {run:?}"
                ));
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const PAGE: Page = Page {
        generation: 7,
        tiles: 3,
        indices: 300_000,
        width: 4,
        main_width: 4,
    };
    fn slot(first: u32, plane: u8) -> Slot {
        Slot {
            page: 1,
            tile: 0,
            parent: 0..PAGE.indices,
            first,
            count: 3,
            plane,
            bounds: [0.; 6],
        }
    }

    #[test]
    fn contiguous_only_and_no_source_mutation() {
        let mut slots = [
            slot(0, 1),
            slot(3, 2),
            slot(6, 0),
            slot(9, 1),
            slot(15, 1),
            slot(18, 1),
            slot(21, 1),
        ];
        slots[5].tile = 1;
        slots[6].page = 2;
        let plan = Plan::new(&slots, &[PAGE, PAGE]).unwrap();
        assert_eq!(plan.source, [0..2, 3..4, 4..5, 5..6, 6..7]);
        assert_eq!(plan.draws[0].count, 6);
        assert_eq!(slots[0].count, 3);
        assert_eq!(plan.draws[0].plane, 0);
        let mut out = Vec::new();
        plan.record(5, 0, &[PAGE, PAGE], &[1, 0, 0, 0, 0, 0, 1, 2], &mut out)
            .unwrap();
        assert!(String::from_utf8(out)
            .unwrap()
            .starts_with("5,0,1,2,0,0,2,1,0,7,0,6,0\n"));
        assert!(plan
            .record(
                5,
                0,
                &[PAGE, PAGE],
                &[1, 0, 0, 1, 0, 0, 1, 2],
                &mut Vec::new()
            )
            .is_err());
    }

    #[test]
    fn consecutive_parents_and_real_control() {
        let mut slots = [slot(0, 1), slot(3, 2), slot(6, 3), slot(9, 0)];
        slots[0].parent = 0..3;
        for s in &mut slots[1..] {
            s.tile = 1;
            s.parent = 3..12;
        }
        let mut plan = Plan::new(&slots, &[PAGE]).unwrap();
        assert_eq!(plan.source, [0..3]);
        assert_eq!(plan.draws[0].count, 9);
        plan.append_port(250, &slots);
        assert!(plan.positives(0, &[0, 5], &[0, 0, 0, 5]).unwrap());
        assert!(plan.positives(0, &[0, 0], &[0, 0, 0, 5]).is_err());
        assert!(!plan.positives(0, &[0, 0], &[0, 0, 0, 0]).unwrap());
        assert!(plan.positives(0, &[0, 0], &[]).is_err());
    }

    #[test]
    fn never_promote_short_or_stale_or_overflow() {
        for page in [
            Page {
                main_width: 2,
                ..PAGE
            },
            Page {
                generation: 0,
                ..PAGE
            },
        ] {
            assert!(Plan::new(&[slot(0, 1)], &[page]).is_err());
        }
        assert!(Plan::new(&[slot(u32::MAX, 1)], &[PAGE]).is_err());
        assert!(Plan::new(
            &[Slot {
                page: 3,
                ..slot(44313, 1)
            }],
            &[PAGE; 3]
        )
        .is_err());
    }

    #[test]
    fn bounded_port_replay() {
        let slots: Vec<_> = (0..100).map(|i| slot(i * 3, 0)).collect();
        let mut plan = Plan::new(&slots, &[PAGE]).unwrap();
        plan.append_port(246, &slots);
        assert!(plan.draws.is_empty());
        plan.append_port(250, &slots);
        assert_eq!(plan.draws.len(), 16);
        assert_eq!(plan.source[15], 96..97);
    }
    #[test]
    fn no_proposals_and_extra_group_require_controls() {
        let empty = Plan::new(&[slot(0, 0)], &[PAGE]).unwrap();
        assert!(empty
            .record(652, 0, &[PAGE], &[0, 2], &mut Vec::new())
            .is_err());
        empty
            .record(652, 0, &[PAGE], &[1, 1, 2], &mut Vec::new())
            .unwrap();
        let source: Vec<_> = (0..=GROUP).map(|i| slot(6 * i as u32, 1)).collect();
        let plan = Plan::new(&source, &[PAGE]).unwrap();
        assert!(plan
            .record(1, 1, &[PAGE], &[1, 0, 0], &mut Vec::new())
            .is_err());
        plan.record(1, 1, &[PAGE], &[1, 0, 1, 2], &mut Vec::new())
            .unwrap();
        assert!(plan
            .record(1, 2, &[PAGE], &[1, 1, 2], &mut Vec::new())
            .is_err());
    }
}
