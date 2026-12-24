//! 07/M2 R2 pure control logic for the solar219 binding. No Metal, no I/O.
//! Slots per jobs/07/binding.md: DIR 8, POOL 9, control 10. The frame key
//! (AS stamp, epoch, real DIR words, real POOL words) is produced only by S6
//! `Tracker::checked_binding`; M2 adds the per-period, per-frame switch and never
//! derives a stamp from the table or from GPU memory.

pub const DIR_SLOT: u64 = 8;
pub const POOL_SLOT: u64 = 9;
pub const CONTROL_SLOT: u64 = 10;
pub const DAY: u32 = 1;
pub const DUSK: u32 = 2;
/// P1 v1 header size (layout.rs HEAD_WORDS) and page size (PAGE_WORDS).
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
    /// Compile-time split variants (slots + control, lookup is `return -1`),
    /// real resources bound, flags always 0. Pure interface cost.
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

/// P1 v2 optional tail columns (mirrors layout::COL_*; m2.rs asserts equality).
pub const COL_NEAR: u32 = 1;
pub const COL_AUX_EMPTY: u32 = 2;
pub const COL_AUX_COVER: u32 = 4;

/// Independent, default-off switch for P1 tail columns: allMin for S5
/// (`near`) and the J07-01 masks (`aux`). Exactly one `--solar07-columns`
/// none|near|aux|both, else the env value, else none.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Columns {
    pub near: bool,
    pub aux: bool,
}
impl Columns {
    pub fn parse(s: &str) -> Option<Columns> {
        Some(match s {
            "none" => Columns {
                near: false,
                aux: false,
            },
            "near" => Columns { near: true, aux: false },
            "aux" => Columns { near: false, aux: true },
            "both" => Columns { near: true, aux: true },
            _ => return None,
        })
    }
    pub fn from_args(args: &[String], env: Option<&str>) -> Columns {
        let mut hits = args
            .iter()
            .enumerate()
            .filter(|(_, a)| a.as_str() == "--solar07-columns");
        match (hits.next(), hits.next()) {
            (Some((i, _)), None) => args.get(i + 1).and_then(|v| Columns::parse(v)).unwrap_or_default(),
            (Some(_), Some(_)) => Columns::default(),
            (None, _) => env.and_then(Columns::parse).unwrap_or_default(),
        }
    }
    /// P1 column bits for one profile: day masks prove empty cells, dusk
    /// masks prove covered cells (P1 aux_mode 1 / 2).
    pub fn bits(self, period: u32) -> u32 {
        let aux = if !self.aux {
            0
        } else if period == DAY {
            COL_AUX_EMPTY
        } else {
            COL_AUX_COVER
        };
        aux | if self.near { COL_NEAR } else { 0 }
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

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Source {
    Original,
    Variant,
    Split,
}

/// 07 source only when it can serve an enabled period whose published pair is
/// resident for this scene. Otherwise original A (no slots declared).
pub fn source(mode: Mode, lib: Lib, ready: u32) -> Source {
    if mode == Mode::Off || mode.periods() & lib.periods() & ready == 0 {
        Source::Original
    } else if mode == Mode::Split {
        Source::Split
    } else {
        Source::Variant
    }
}

/// Mirrors the shader selector `ray.y > 0.5f` (C02 §4.5).
pub fn period_of(sun: [f32; 3]) -> u32 {
    if sun[1] > 0.5 {
        DAY
    } else {
        DUSK
    }
}

/// MSL `struct M2Control07 { uint4 frame; uint flags; uint pad0, pad1, pad2; }`.
#[repr(C)]
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub struct Control {
    pub frame: [u32; 4],
    pub flags: u32,
    pub pad: [u32; 3],
}

/// One published pair as seen by the frame. `binding` is the S6
/// `checked_binding` result for this pair (None: S6 refused).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Bound {
    pub sun: [u32; 3],
    pub period: u32,
    pub binding: Option<[u32; 4]>,
}

/// `sun` is the frame uniform `u.sun` (xyz direction, w direct gain). Night
/// reuses the dusk direction with w = 0 and must never certify (N07-10.1).
pub fn control(mode: Mode, revoked: bool, pair: &Bound, sun: [f32; 4]) -> Control {
    let dir = [sun[0], sun[1], sun[2]];
    let frame = pair.binding.filter(|f| valid_frame(*f));
    let ok = mode.certifies()
        && !revoked
        && frame.is_some()
        && sun[3] > 0.0
        && pair.sun == dir.map(f32::to_bits)
        && period_of(dir) == pair.period
        && mode.periods() & pair.period != 0;
    Control {
        frame: frame.unwrap_or([0; 4]),
        flags: if ok { pair.period } else { 0 },
        pad: [0; 3],
    }
}

/// Same guards S4 applies on the GPU, checked again on the host.
/// POOL words may be 0 (page_cap 0, N07-10.4): S4 then never dereferences POOL.
pub fn valid_frame(f: [u32; 4]) -> bool {
    f[0] != 0 && f[1] != 0 && f[2] >= MIN_DIR_WORDS && f[3] % PAGE_WORDS == 0
}

/// Pair to bind: the one whose sun matches bit for bit, else the first
/// published pair with flags 0 (real resources, never a stub).
pub fn choose(keys: impl Iterator<Item = [u32; 3]>, sun: [f32; 4]) -> Option<usize> {
    let want = [sun[0], sun[1], sun[2]].map(f32::to_bits);
    let mut first = None;
    for (i, k) in keys.enumerate() {
        if k == want {
            return Some(i);
        }
        first.get_or_insert(i);
    }
    first
}

#[cfg(test)]
mod tests {
    use super::*;
    fn s(v: &[&str]) -> Vec<String> {
        v.iter().map(|x| x.to_string()).collect()
    }
    const DAYSUN: [f32; 4] = [0.3, 0.8, 0.52, 1.0];
    const DUSKSUN: [f32; 4] = [0.9, 0.1, 0.42, 0.24];
    const NIGHT: [f32; 4] = [0.9, 0.1, 0.42, 0.0];
    const FRAME: [u32; 4] = [7, 3, 32 + 4 * 64, 132 * 16];
    fn pair(sun: [f32; 4], period: u32) -> Bound {
        Bound {
            sun: [sun[0], sun[1], sun[2]].map(f32::to_bits),
            period,
            binding: Some(FRAME),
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
    fn columns() {
        assert_eq!(Columns::from_args(&s(&[]), None), Columns::default());
        assert_eq!(Columns::default().bits(DAY), 0);
        let both = Columns::from_args(&s(&["--solar07-columns", "both"]), None);
        assert_eq!(both.bits(DAY), COL_NEAR | COL_AUX_EMPTY);
        assert_eq!(both.bits(DUSK), COL_NEAR | COL_AUX_COVER);
        assert_eq!(Columns::from_args(&s(&[]), Some("near")).bits(DUSK), COL_NEAR);
        assert_eq!(
            Columns::from_args(&s(&["--solar07-columns", "x"]), Some("both")),
            Columns::default()
        );
        let twice = s(&["--solar07-columns", "aux", "--solar07-columns", "aux"]);
        assert_eq!(Columns::from_args(&twice, None), Columns::default());
    }
    #[test]
    fn sources() {
        assert_eq!(source(Mode::Off, Lib::Hardware, 3), Source::Original);
        assert_eq!(source(Mode::Both, Lib::Hardware, 0), Source::Original);
        assert_eq!(source(Mode::Day, Lib::Daylight, DAY), Source::Variant);
        assert_eq!(source(Mode::Day, Lib::ClearDusk, DAY | DUSK), Source::Original);
        assert_eq!(source(Mode::Dusk, Lib::ClearDusk, DAY), Source::Original);
        assert_eq!(source(Mode::Dusk, Lib::ClearDusk, DUSK), Source::Variant);
        assert_eq!(source(Mode::Split, Lib::Hardware, DUSK), Source::Split);
    }
    #[test]
    fn separate_day_dusk_flags() {
        let d = pair(DAYSUN, DAY);
        let k = pair(DUSKSUN, DUSK);
        assert_eq!(control(Mode::Both, false, &d, DAYSUN).flags, DAY);
        assert_eq!(control(Mode::Both, false, &k, DUSKSUN).flags, DUSK);
        assert_eq!(control(Mode::Dusk, false, &d, DAYSUN).flags, 0);
        assert_eq!(control(Mode::Day, false, &k, DUSKSUN).flags, 0);
        assert_eq!(control(Mode::Both, false, &d, DAYSUN).frame, FRAME);
    }
    #[test]
    fn refusals() {
        let d = pair(DAYSUN, DAY);
        let k = pair(DUSKSUN, DUSK);
        // Night: same direction as dusk, w = 0 (N07-10.1).
        assert_eq!(control(Mode::Both, false, &k, NIGHT).flags, 0);
        assert_eq!(control(Mode::Both, false, &d, DUSKSUN).flags, 0);
        let mut nudged = DAYSUN;
        nudged[0] = f32::from_bits(nudged[0].to_bits() + 1);
        assert_eq!(control(Mode::Both, false, &d, nudged).flags, 0);
        assert_eq!(control(Mode::Both, true, &d, DAYSUN).flags, 0);
        assert_eq!(control(Mode::Split, false, &d, DAYSUN).flags, 0);
        assert_eq!(
            control(Mode::Both, false, &Bound { binding: None, ..d }, DAYSUN),
            Control::default()
        );
        for bad in [
            [0, 3, 288, 2112],
            [7, 0, 288, 2112],
            [7, 3, 31, 2112],
            [7, 3, 288, 2111],
        ] {
            assert_eq!(
                control(
                    Mode::Both,
                    false,
                    &Bound {
                        binding: Some(bad),
                        ..d
                    },
                    DAYSUN
                ),
                Control::default()
            );
        }
        assert_eq!(
            control(Mode::Both, false, &Bound { period: DUSK, ..d }, DAYSUN).flags,
            0
        );
        let mut nan = DAYSUN;
        nan[3] = f32::NAN;
        assert_eq!(control(Mode::Both, false, &d, nan).flags, 0);
        // page_cap 0: POOL words 0 is a valid frame (N07-10.4).
        let empty = Bound {
            binding: Some([7, 3, 288, 0]),
            ..d
        };
        assert_eq!(control(Mode::Both, false, &empty, DAYSUN).flags, DAY);
        assert_eq!(std::mem::size_of::<Control>(), 32);
    }
    #[test]
    fn choose_real_pair() {
        let keys = [DAYSUN, DUSKSUN].map(|s| [s[0], s[1], s[2]].map(f32::to_bits));
        assert_eq!(choose(keys.iter().copied(), DUSKSUN), Some(1));
        assert_eq!(choose(keys.iter().copied(), NIGHT), Some(1));
        assert_eq!(choose(keys.iter().copied(), DAYSUN), Some(0));
        assert_eq!(choose(keys.iter().copied(), [0.0, 1.0, 0.0, 1.0]), Some(0));
        assert_eq!(choose(std::iter::empty(), DAYSUN), None);
    }
}
