//! 07/M2 R1 pure control logic for the solar219 binding. No Metal, no I/O.
//! Slots follow the main-thread decision (jobs/07/binding.md): DIR 8, POOL 9,
//! control 10. Both real lengths, snapshot, epoch and switches come only from
//! the host. Period specialisation (library) and data version (frame key) are
//! separate inputs; every mismatch clears the period flag so the shader keeps
//! the original hardware city query.

pub const DIR_SLOT: u64 = 8;
pub const POOL_SLOT: u64 = 9;
pub const CONTROL_SLOT: u64 = 10;
pub const DAY: u32 = 1;
pub const DUSK: u32 = 2;
/// P1 v1 header/page sizes (layout.rs HEAD_WORDS, PAGE_WORDS).
pub const MIN_DIR_WORDS: u32 = 32;
pub const PAGE_WORDS: u32 = 132;

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub enum Mode {
    /// Original A1 libraries, nothing bound. Default.
    #[default]
    Off,
    Day,
    Dusk,
    Both,
    /// Variant libraries and bindings, lookup never runs (interface cost only).
    Split,
}
impl Mode {
    pub fn parse(s: &str) -> Option<Mode> {
        Some(match s {
            "off" => Mode::Off,
            "day" => Mode::Day,
            "dusk" => Mode::Dusk,
            "both" | "on" => Mode::Both,
            "split" => Mode::Split,
            _ => return None,
        })
    }
    /// Periods whose tables are built and bound.
    pub fn periods(self) -> u32 {
        match self {
            Mode::Off => 0,
            Mode::Day => DAY,
            Mode::Dusk => DUSK,
            Mode::Both | Mode::Split => DAY | DUSK,
        }
    }
    pub fn certifies(self) -> bool {
        matches!(self, Mode::Day | Mode::Dusk | Mode::Both)
    }
}

/// Exactly one `--solar07 <mode>`; otherwise the environment value; anything
/// duplicated, unknown or outside the plain A arm selects Off.
pub fn from_args(args: &[String], env: Option<&str>, arm_a: bool) -> Mode {
    if !arm_a {
        return Mode::Off;
    }
    let mut hits = args.iter().enumerate().filter(|(_, a)| a.as_str() == "--solar07");
    match (hits.next(), hits.next()) {
        (Some((i, _)), None) => args.get(i + 1).and_then(|v| Mode::parse(v)).unwrap_or(Mode::Off),
        (Some(_), Some(_)) => Mode::Off,
        (None, _) => env.and_then(Mode::parse).unwrap_or(Mode::Off),
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Lib {
    /// Generic RT library: any clock, weather or feature bits.
    Hardware,
    /// Day and Dusk at their exact preset suns (gain 1 / 0.24).
    Daylight,
    /// Daylight with g.sun.w = 0.24, clear dusk only.
    ClearDusk,
}
impl Lib {
    pub fn periods(self) -> u32 {
        match self {
            Lib::Hardware | Lib::Daylight => DAY | DUSK,
            Lib::ClearDusk => DUSK,
        }
    }
}

/// Compile the 07 variant only when it can serve an enabled period whose
/// table pair is actually resident for this scene. Otherwise original A.
pub fn use_variant(mode: Mode, lib: Lib, ready: u32) -> bool {
    mode != Mode::Off && mode.periods() & lib.periods() & ready != 0
}

/// Mirrors the shader selector `ray.y > 0.5f` (C02 §4.5, SS07 head choice).
pub fn period_of(sun: [f32; 3]) -> u32 {
    if sun[1] > 0.5 {
        DAY
    } else {
        DUSK
    }
}

/// Identity of one immutable DIR/POOL pair as uploaded. Lengths are the real
/// Metal buffer lengths in u32 words, never fields read back from the table.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct PairKey {
    pub sun: [u32; 3],
    pub snapshot: u32,
    pub epoch: u32,
    pub dir_words: u32,
    pub pool_words: u32,
    pub period: u32,
}

/// MSL `struct M2Control07 { uint4 frame; uint flags; uint pad0, pad1, pad2; }`.
/// frame = (AS snapshot, epoch, DIR words, POOL words) for S4 `sun219_checked`.
#[repr(C)]
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub struct Control {
    pub frame: [u32; 4],
    pub flags: u32,
    pub pad: [u32; 3],
}

pub fn control(mode: Mode, live_snapshot: u32, revoked: bool, key: &PairKey, sun: [f32; 3]) -> Control {
    let ok = mode.certifies()
        && !revoked
        && live_snapshot != 0
        && key.snapshot == live_snapshot
        && key.epoch != 0
        && key.dir_words >= MIN_DIR_WORDS
        && key.pool_words >= PAGE_WORDS
        && key.sun == sun.map(f32::to_bits)
        && period_of(sun) == key.period
        && mode.periods() & key.period != 0;
    Control {
        frame: [key.snapshot, key.epoch, key.dir_words, key.pool_words],
        flags: if ok { key.period } else { 0 },
        pad: [0; 3],
    }
}

/// Pair to bind for this frame: the one whose sun matches bit for bit, else
/// the first resident pair with flags 0 (real resources, never a stub).
pub fn choose(keys: impl Iterator<Item = [u32; 3]>, sun: [f32; 3]) -> Option<usize> {
    let want = sun.map(f32::to_bits);
    let mut first = None;
    for (i, k) in keys.enumerate() {
        if k == want {
            return Some(i);
        }
        first.get_or_insert(i);
    }
    first
}

/// Page-aligned full-width strips, about one per worker.
pub fn strips(h: u32, workers: u32) -> Vec<(u32, u32)> {
    let pages = h.div_ceil(8).max(1);
    let per = pages.div_ceil(workers.max(1)).max(1) * 8;
    (0..h).step_by(per as usize).map(|y0| (y0, (y0 + per).min(h))).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    fn s(v: &[&str]) -> Vec<String> {
        v.iter().map(|x| x.to_string()).collect()
    }
    const DAYSUN: [f32; 3] = [0.3, 0.8, 0.52];
    const DUSKSUN: [f32; 3] = [0.9, 0.1, 0.42];
    fn key(sun: [f32; 3], period: u32) -> PairKey {
        PairKey {
            sun: sun.map(f32::to_bits),
            snapshot: 7,
            epoch: 1,
            dir_words: 32 + 4 * 64,
            pool_words: 132 * 16,
            period,
        }
    }
    #[test]
    fn switches() {
        assert_eq!(from_args(&s(&["x"]), None, true), Mode::Off);
        assert_eq!(from_args(&s(&["--solar07", "day"]), None, true), Mode::Day);
        assert_eq!(from_args(&s(&["--solar07", "dusk"]), Some("both"), true), Mode::Dusk);
        assert_eq!(
            from_args(&s(&["--solar07", "day", "--solar07", "dusk"]), None, true),
            Mode::Off
        );
        assert_eq!(from_args(&s(&["--solar07", "bogus"]), None, true), Mode::Off);
        assert_eq!(from_args(&s(&["--solar07"]), None, true), Mode::Off);
        assert_eq!(from_args(&s(&[]), Some("split"), true), Mode::Split);
        assert_eq!(from_args(&s(&["--solar07", "both"]), None, false), Mode::Off);
    }
    #[test]
    fn variants_need_resident_tables() {
        assert!(!use_variant(Mode::Off, Lib::Hardware, 3));
        assert!(!use_variant(Mode::Both, Lib::Hardware, 0));
        assert!(use_variant(Mode::Day, Lib::Daylight, DAY));
        assert!(!use_variant(Mode::Day, Lib::ClearDusk, DAY | DUSK));
        assert!(!use_variant(Mode::Dusk, Lib::ClearDusk, DAY));
        assert!(use_variant(Mode::Dusk, Lib::ClearDusk, DUSK));
        assert!(use_variant(Mode::Split, Lib::Hardware, DUSK));
    }
    #[test]
    fn separate_day_dusk_flags() {
        let d = key(DAYSUN, DAY);
        let k = key(DUSKSUN, DUSK);
        assert_eq!(control(Mode::Both, 7, false, &d, DAYSUN).flags, DAY);
        assert_eq!(control(Mode::Both, 7, false, &k, DUSKSUN).flags, DUSK);
        assert_eq!(control(Mode::Dusk, 7, false, &d, DAYSUN).flags, 0);
        assert_eq!(control(Mode::Day, 7, false, &k, DUSKSUN).flags, 0);
        // Wrong sun, stale snapshot, revoked, split, short buffers: original query.
        assert_eq!(control(Mode::Both, 7, false, &d, DUSKSUN).flags, 0);
        let mut nudged = DAYSUN;
        nudged[0] = f32::from_bits(nudged[0].to_bits() + 1);
        assert_eq!(control(Mode::Both, 7, false, &d, nudged).flags, 0);
        assert_eq!(control(Mode::Both, 8, false, &d, DAYSUN).flags, 0);
        assert_eq!(
            control(Mode::Both, 0, false, &PairKey { snapshot: 0, ..d }, DAYSUN).flags,
            0
        );
        assert_eq!(control(Mode::Both, 7, true, &d, DAYSUN).flags, 0);
        assert_eq!(control(Mode::Split, 7, false, &d, DAYSUN).flags, 0);
        assert_eq!(
            control(Mode::Both, 7, false, &PairKey { pool_words: 131, ..d }, DAYSUN).flags,
            0
        );
        assert_eq!(
            control(Mode::Both, 7, false, &PairKey { dir_words: 31, ..d }, DAYSUN).flags,
            0
        );
        assert_eq!(
            control(Mode::Both, 7, false, &PairKey { epoch: 0, ..d }, DAYSUN).flags,
            0
        );
        // Pair built under the wrong selector never certifies.
        assert_eq!(
            control(Mode::Both, 7, false, &PairKey { period: DUSK, ..d }, DAYSUN).flags,
            0
        );
        // Frame always carries the real key so S4 can check it independently.
        assert_eq!(control(Mode::Both, 7, true, &d, DAYSUN).frame, [7, 1, 288, 2112]);
        assert_eq!(std::mem::size_of::<Control>(), 32);
    }
    #[test]
    fn choose_real_pair() {
        let keys = [DAYSUN.map(f32::to_bits), DUSKSUN.map(f32::to_bits)];
        assert_eq!(choose(keys.iter().copied(), DUSKSUN), Some(1));
        assert_eq!(choose(keys.iter().copied(), DAYSUN), Some(0));
        assert_eq!(choose(keys.iter().copied(), [0.0, 1.0, 0.0]), Some(0));
        assert_eq!(choose(std::iter::empty(), DAYSUN), None);
    }
    #[test]
    fn strip_cover() {
        for (h, w) in [(2048, 4), (1024, 3), (8, 4), (1536, 1), (16, 8)] {
            let v = strips(h, w);
            assert_eq!(v[0].0, 0);
            assert_eq!(v.last().unwrap().1, h);
            for p in v.windows(2) {
                assert_eq!(p[0].1, p[1].0);
            }
            assert!(v
                .iter()
                .all(|r| r.0 % 8 == 0 && r.1 > r.0 && (r.1 % 8 == 0 || r.1 == h)));
            assert!(v.len() as u32 <= w);
        }
    }
}
