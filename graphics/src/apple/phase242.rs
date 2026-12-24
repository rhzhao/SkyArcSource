//! The second material library of a trial, held beside the original one.
//! Arms F D FD SF SD SFD draw it in every frame. `--phase242 0|1` alternates it with the
//! original every 8 committed frames. `Scene::build` compiles it. A swap only picks a reference.
use super::pick240::{self, Pick};
use super::pipeline::Programs;
use metal::DeviceRef;

const RUN: usize = 8;

/// `n` is the number of frames already committed, CSV serial - 1, lead-in included.
pub(super) fn candidate(n: usize, phase: u8) -> bool {
    ((n / RUN) % 2) ^ usize::from(phase) == 1
}

/// The `library` number of route218.csv: 2 day, 3 clear dusk, plus the tens digit of the arm.
pub(super) fn number(pick: Pick, dusk: bool) -> u8 {
    2 + u8::from(dusk) + pick.code()
}

/// What one frame should have used and what it did use.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(super) struct Use {
    pub asked: u8,
    pub candidate: bool,
    pub refused: bool,
}
impl Use {
    /// `asked` is None outside day and dusk, where no arm has a library of its own.
    pub(super) fn new(asked: Option<u8>, library: u8, wanted: bool, candidate: bool) -> Self {
        let refused = asked.is_some_and(|a| a != library || wanted != candidate);
        Self { asked: asked.unwrap_or(library), candidate, refused }
    }
}

/// Day and clear dusk of one arm. Both compiled as asked, or there is no second set at all.
/// For `--arm240 S --phase242` it is a separately compiled A, so the control run carries the
/// same memory and the same swaps as the others.
pub(super) struct Rival<P = Programs> {
    pick: Pick,
    sets: [P; 2],
}
impl Rival {
    pub(super) fn build(d: &DeviceRef, asked: Pick) -> Option<Self> {
        let before = d.current_allocated_size();
        let load = |dusk: bool| objc::rc::autoreleasepool(|| pick240::load(d, asked, dusk));
        match Self::pair(asked, load) {
            Ok(set) => {
                let bytes = d.current_allocated_size().saturating_sub(before);
                eprintln!("Duo242 candidate {} ready (+{bytes} bytes)", asked.name());
                Some(set)
            }
            Err(e) => {
                eprintln!("Duo242 candidate {} REJECTED, all frames use A: {e}", asked.name());
                None
            }
        }
    }
}
impl<P> Rival<P> {
    fn pair(asked: Pick, load: impl Fn(bool) -> Result<(P, Pick), String>) -> Result<Self, String> {
        let one = |dusk: bool| {
            let period = if dusk { "dusk" } else { "day" };
            match load(dusk) {
                Ok((set, got)) if got == asked => Ok(set),
                Ok((_, got)) => Err(format!("{period} got={}", got.name())),
                Err(e) => Err(format!("{period} {e}")),
            }
        };
        Ok(Self { pick: asked, sets: [one(false)?, one(true)?] })
    }

    pub(super) fn pipes(&self, dusk: bool) -> &P {
        &self.sets[usize::from(dusk)]
    }

    /// The CSV number of `pipes`, or None if it is not part of this set.
    pub(super) fn number(&self, pipes: &P) -> Option<u8> {
        [false, true].into_iter()
            .find(|&dusk| std::ptr::eq(self.pipes(dusk), pipes))
            .map(|dusk| number(self.pick, dusk))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const ALL: [Pick; 8] = [Pick::A, Pick::F, Pick::D, Pick::Fd, Pick::H, Pick::Hf, Pick::G, Pick::Gf];

    #[test]
    fn blocks_of_eight_and_mirrored_phases() {
        for n in 0..690 {
            assert_eq!(candidate(n, 1), !candidate(n, 0), "{n}");
            assert_eq!(candidate(n, 0), candidate(n / 8 * 8, 0), "{n}");
            assert_eq!(candidate(n, 0), !candidate(n + 8, 0), "{n}");
        }
        assert!(!candidate(0, 0) && !candidate(7, 0) && candidate(8, 0) && candidate(15, 0));
        assert!(candidate(0, 1) && !candidate(8, 1) && candidate(688, 1));
        let count = |p| (0..690).filter(|&n| candidate(n, p)).count();
        assert_eq!((count(0), count(1)), (344, 346));
        // The first full measured block starts at serial 65.
        let clean = |p| (64..688).filter(|&n| candidate(n, p)).count();
        assert_eq!((clean(0), clean(1)), (312, 312));
    }

    #[test]
    fn numbers_match_the_csv_of_frag2() {
        assert_eq!(ALL.map(|p| number(p, false)), [2, 12, 22, 32, 42, 52, 62, 72]);
        assert_eq!(ALL.map(|p| number(p, true)), [3, 13, 23, 33, 43, 53, 63, 73]);
    }

    #[test]
    fn one_failed_period_rejects_both() {
        for asked in ALL {
            let set = Rival::pair(asked, |dusk| Ok((format!("{dusk}"), asked))).unwrap();
            for dusk in [false, true] {
                assert_eq!(set.pipes(dusk), &format!("{dusk}"));
                assert_eq!(set.number(set.pipes(dusk)), Some(number(asked, dusk)));
                // Equal content elsewhere is not this set. The original stays distinct from it.
                assert_eq!(set.number(&format!("{dusk}")), None);
            }
            for broken in [false, true] {
                let failed = Rival::pair(asked, |dusk| {
                    if dusk == broken { Err("no".into()) } else { Ok((0u8, asked)) }
                });
                assert!(failed.is_err());
                // pick240::load answers a failed candidate with A of the same period.
                let fallback = Rival::pair(asked, |dusk| {
                    Ok((0u8, if dusk == broken { Pick::A } else { asked }))
                });
                assert_eq!(fallback.is_ok(), asked == Pick::A);
            }
        }
    }

    #[test]
    fn every_fallback_is_marked() {
        // Asked F by day, got F.
        assert!(!Use::new(Some(12), 12, true, true).refused);
        // No candidate, the original stands in. For the control arm the numbers agree.
        assert!(Use::new(Some(12), 2, true, false).refused);
        assert!(Use::new(Some(2), 2, true, false).refused);
        // The generic hardware or raster library was drawn.
        assert!(Use::new(Some(2), 1, false, false).refused);
        assert!(Use::new(Some(13), 0, true, false).refused);
        // 246: H (42/43) and HF (52/53) accept exact matches and strictly reject A/F/D/generic fallback.
        for (asked, fallback) in [(42, 2), (43, 3), (52, 2), (53, 3), (52, 12), (53, 13), (42, 22), (43, 23)] {
            assert!(!Use::new(Some(asked), asked, true, true).refused);
            assert!(Use::new(Some(asked), fallback, true, false).refused);
            assert!(Use::new(Some(asked), fallback, true, true).refused);
            assert!(Use::new(Some(asked), 1, true, false).refused);
            assert!(Use::new(Some(asked), 0, true, false).refused);
        }
        // 246g: G (62/63) and GF (72/73) accept exact matches and strictly reject fallback to A/F/G/generic.
        for (asked, fallback) in [(62, 2), (63, 3), (72, 2), (73, 3), (72, 12), (73, 13), (72, 62), (73, 63)] {
            assert!(!Use::new(Some(asked), asked, true, true).refused);
            assert!(Use::new(Some(asked), fallback, true, false).refused);
            assert!(Use::new(Some(asked), fallback, true, true).refused);
            assert!(Use::new(Some(asked), 1, true, false).refused);
            assert!(Use::new(Some(asked), 0, true, false).refused);
        }
        // Sunset and night have no such libraries, also for F.
        for library in [1, 4] {
            for wanted in [false, true] {
                let row = Use { asked: library, candidate: false, refused: false };
                assert_eq!(Use::new(None, library, wanted, false), row);
            }
        }
    }
}
