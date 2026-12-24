//! 07/M2 R19 pure control logic for the solar219 binding. No Metal, no I/O.
//! Slots per jobs/07/binding.md: DIR 8, POOL 9, control 10. The frame key
//! (AS snapshot, S6 epoch, real DIR words, real POOL words) comes only from S6
//! `Tracker::checked_binding`; M2 adds the per-period, per-frame switch. Every
//! float gate is decided on IEEE bit patterns, the same rule the shader uses.
//! Static source only (R3–R19): not compiled, tests not run.

pub const DIR_SLOT: u64 = 8;
pub const POOL_SLOT: u64 = 9;
pub const CONTROL_SLOT: u64 = 10;
pub const DAY: u32 = 1;
pub const DUSK: u32 = 2;
/// P1 header words (HEAD_WORDS) and page words (PAGE_WORDS).
pub const MIN_DIR_WORDS: u32 = 32;
pub const PAGE_WORDS: u32 = 132;
/// P2 allocates at least 16 B for a zero-page POOL (N07-R2-01).
pub const MIN_POOL_WORDS: u32 = 4;
/// P1 v2/v3 optional tail columns. NEAR/AUX are asserted against layout.rs
/// in m2.rs; SUPER follows the R3 P1 ABI (bit 8, DIR[30]).
pub const COL_NEAR: u32 = 1;
pub const COL_AUX_EMPTY: u32 = 2;
pub const COL_AUX_COVER: u32 = 4;
pub const COL_SUPER: u32 = 8;
/// R7: P1 `layout::COL_ROWS` (row mask in the coarse page word, ABI MAGIC_ROWS).
pub const COL_ROWS: u32 = 64;

const ABS: u32 = 0x7fff_ffff;
const INF: u32 = 0x7f80_0000;
const MIN_NORMAL: u32 = 0x0080_0000;
const HALF: u32 = 0x3f00_0000;

/// Positive, normal, finite (sign bit clear, exponent neither 0 nor 255).
pub fn pos_normal(x: f32) -> bool {
    let b = x.to_bits();
    (MIN_NORMAL..INF).contains(&b)
}
/// RT enabled: finite and strictly greater than 0.5 (C02 RT_ON).
pub fn rt_on(optics: f32) -> bool {
    let b = optics.to_bits();
    b > HALF && b < INF
}
/// Finite with |x| < 65536 (C02 depth_ok); used for diagnostics only.
pub fn depth_ok(x: f32) -> bool {
    x.to_bits() & ABS < 0x4780_0000
}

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

/// P1 tail columns, independent and default off. `none`, `both` (= near+aux)
/// or any `+` joined subset of `near`, `aux`, `super`.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Columns {
    pub near: bool,
    pub aux: bool,
    pub summary: bool,
}
impl Columns {
    pub fn parse(s: &str) -> Option<Columns> {
        let mut c = Columns::default();
        if s == "none" {
            return Some(c);
        }
        for t in s.split('+') {
            match t {
                "near" => c.near = true,
                "aux" => c.aux = true,
                "super" => c.summary = true,
                "both" => {
                    c.near = true;
                    c.aux = true;
                }
                _ => return None,
            }
        }
        Some(c)
    }
    /// Column bits for one profile: day masks prove empty cells, dusk masks
    /// prove covered cells (P1 aux_mode 1 / 2).
    pub fn bits(self, period: u32) -> u32 {
        let mut b = 0;
        if self.near {
            b |= COL_NEAR;
        }
        if self.aux {
            b |= if period == DAY { COL_AUX_EMPTY } else { COL_AUX_COVER };
        }
        if self.summary {
            b |= COL_SUPER;
        }
        b
    }
}

/// One `--name value` (or a bare `--name` when `value` is false).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Arg<'a> {
    Absent,
    Present(Option<&'a str>),
    Invalid,
}
fn arg<'a>(args: &'a [String], name: &str, value: bool) -> Arg<'a> {
    // R22 (N07-R14-04): both `--name value` and `--name=value` are accepted
    // (the documented form of the valued switches); `--name=` with an empty
    // value, a flag given a value, or any duplicate is Invalid.
    fn eq<'b>(a: &'b str, name: &str) -> Option<&'b str> {
        a.strip_prefix(name).and_then(|rest| rest.strip_prefix('='))
    }
    let mut hits = args.iter().enumerate().filter(|(_, a)| a.as_str() == name || eq(a, name).is_some());
    match (hits.next(), hits.next()) {
        (None, _) => Arg::Absent,
        (Some(_), Some(_)) => Arg::Invalid,
        (Some((_, a)), None) if eq(a, name).is_some() => match eq(a, name) {
            Some(v) if value && !v.is_empty() => Arg::Present(Some(v)),
            _ => Arg::Invalid,
        },
        (Some((i, _)), None) if value => match args.get(i + 1) {
            Some(v) if !v.starts_with("--") => Arg::Present(Some(v.as_str())),
            _ => Arg::Invalid,
        },
        (Some(_), None) => Arg::Present(None),
    }
}
/// Argument first, else environment; anything malformed selects the default.
fn pick<T: Default>(args: &[String], name: &str, env: Option<&str>, parse: impl Fn(&str) -> Option<T>) -> T {
    match arg(args, name, true) {
        Arg::Present(Some(v)) => parse(v).unwrap_or_default(),
        Arg::Invalid | Arg::Present(None) => T::default(),
        Arg::Absent => env.and_then(&parse).unwrap_or_default(),
    }
}
/// R30 (N07-R29-05): the budget is parsed in ONE place, C02 `budget_arg`
/// (Unset / Valid(bytes) / Invalid: garbage, zero, overflow, duplicate,
/// conflict between command line and environment). M2 only collects the
/// command-line values (`--name value` and `--name=value`); a valueless flag
/// is itself invalid. Returns (MiB, invalid).
fn budget_c02(args: &[String], env: Option<&str>) -> (u32, bool) {
    use super::admit07::{budget_arg, BudgetArg07};
    const NAME: &str = "--solar07-budget-mib";
    let mut cli: Vec<&str> = Vec::new();
    let mut valueless = false;
    for (i, a) in args.iter().enumerate() {
        if let Some(v) = a.strip_prefix(NAME).and_then(|r| r.strip_prefix('=')) {
            cli.push(v);
        } else if a == NAME {
            match args.get(i + 1) {
                Some(v) if !v.starts_with("--") => cli.push(v.as_str()),
                _ => valueless = true,
            }
        }
    }
    if valueless {
        return (0, true);
    }
    match budget_arg(&cli, env) {
        BudgetArg07::Unset => (0, false),
        BudgetArg07::Valid(bytes) => (u32::try_from(bytes >> 20).unwrap_or(0), false),
        BudgetArg07::Invalid(_) => (0, true),
    }
}
fn flag(args: &[String], name: &str, env: Option<&str>) -> bool {
    match arg(args, name, false) {
        Arg::Present(_) => true,
        Arg::Invalid => false,
        Arg::Absent => env == Some("1"),
    }
}

/// All 07 switches, gathered by M2 (decision R2: default all off).
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Config {
    pub mode: Mode,
    pub columns: Columns,
    /// JC-R2-02: build the active period first (S6 profile_order).
    pub active: Option<u32>,
    /// JC-R2-02: day and dusk share one P2 scratch.
    pub share: bool,
    /// JC-01: S3 fused projection through P2 `Plan.fused`.
    pub fused: bool,
    /// S2 `dusk_view` anisotropic low-sun grid.
    pub aniso: bool,
    /// R5: P2 mirrorless page writes (`Solar::new_direct`, S3 index_strip_direct
    /// through S6 SlotLedger); falls back to the whole-pool backend on failure.
    pub direct: bool,
    /// R5: low-cost per-frame entry (S6 `checked_binding_header`, 32-word header
    /// instead of a full CPU DIR validation on a memo miss).
    pub header: bool,
    /// R5: host re-activation after a cancel (background / GPU error): keeps the
    /// AS point stream alive and rebuilds in the background, activation at a
    /// frame boundary.
    pub reactivate: bool,
    // R9: `passes` / `admit` are no longer switches. The C02 frozen light
    // ticket (issue / freeze / frame_check, main + mirror passes on one
    // ticket) is a mandatory part of publication (m2.rs `admit_frame`).
    /// R7 `--solar07-rows`: MAGIC_ROWS DIR (COL_ROWS) end to end; needs the
    /// `s4_row_mask` assembly key, else ignored (base ABI).
    pub rows: bool,
    /// R7 `--solar07-runs`: P2 `contiguous_pages(true)` (S3 2–4 page runs).
    pub runs: bool,
    /// R7 `--solar07-dayproj=<MiB>`: P2 `day_projection(true, MiB << 20)` on the
    /// day pair only; 0 = off. Capped at DAYPROJ_MAX_MIB. R8 decision: upper
    /// bound proof only (flags = FLAG_UPPER); a lower bound means the original
    /// full projection (next ladder step).
    pub dayproj_mib: u32,
    /// R8 `--solar07-quad2`: P2 2×2 local physical page order (same content,
    /// slot order only; P1/S3/S6 inside P2).
    pub quad2: bool,
    /// R14 `--solar07-budget-mib=<N>`: optional admission against P2's checked
    /// two-generation peak bound; 0 = no admission (no built-in limit: none was
    /// ever measured). Revocable by omitting it.
    pub budget_mib: u32,
    /// R27 (N07-R26-03 / R16-04): an EFFECTIVE explicit budget that is invalid
    /// (not a positive u32 MiB: zero, overflow, garbage, empty, duplicate,
    /// missing value). The candidate is stopped (A) before any Solar
    /// allocation; only a never-specified budget means "no admission".
    pub budget_bad: bool,
}
/// Upper bound for the S1 projection scratch budget (P2 falls back above it).
pub const DAYPROJ_MAX_MIB: u32 = 256;

/// Features that can be withdrawn one by one at run time (sticky mask).
/// R8: only features with a real withdrawal trigger (Slot::poll) remain.
pub const F_ROWS: u32 = 1;
pub const F_RUNS: u32 = 2;
pub const F_DAYPROJ: u32 = 4;
pub const F_DIRECT: u32 = 8;
pub const F_QUAD2: u32 = 16;

impl Config {
    /// The config with withdrawn features cleared; nothing else changes.
    pub fn without(self, withdrawn: u32) -> Config {
        let mut c = self;
        if withdrawn & F_ROWS != 0 {
            c.rows = false;
        }
        if withdrawn & F_RUNS != 0 {
            c.runs = false;
        }
        if withdrawn & F_DAYPROJ != 0 {
            c.dayproj_mib = 0;
        }
        if withdrawn & F_DIRECT != 0 {
            c.direct = false;
        }
        if withdrawn & F_QUAD2 != 0 {
            c.quad2 = false;
        }
        c
    }
}

/// One build attempt of the fallback ladder (P2 degrade table): quad2 off,
/// Direct→Whole, dayproj off (full projection), runs off, rows off; then A.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Attempt {
    pub quad2: bool,
    pub direct: bool,
    pub dayproj_mib: u32,
    pub runs: bool,
    pub rows: bool,
}
/// Ladder for one pair. `rows_ok`: assembled with s4_row_mask; `uncapped`:
/// not S07_SCORE_CAP (S3: score_cap excludes Direct, runs and clusters).
/// S3 R8: clusters and runs are mutually exclusive layouts, clusters first;
/// the quad2-off step falls back to runs when runs were requested.
/// Duplicated steps are dropped.
pub fn ladder(cfg: Config, period: u32, rows_ok: bool, uncapped: bool) -> Vec<Attempt> {
    let runs = cfg.runs && uncapped;
    let quad2 = cfg.quad2 && uncapped;
    let mut a = Attempt {
        quad2,
        direct: cfg.direct && uncapped,
        // P2/S1 day_eligible: day, not fused, no COL_NEAR (all_min None), upper only.
        dayproj_mib: if period == DAY && !cfg.fused && !cfg.columns.near { cfg.dayproj_mib.min(DAYPROJ_MAX_MIB) } else { 0 },
        runs: runs && !quad2,
        rows: cfg.rows && rows_ok,
    };
    let mut out = vec![a];
    let push = |a: Attempt, out: &mut Vec<Attempt>| {
        if out.last() != Some(&a) {
            out.push(a);
        }
    };
    a.quad2 = false;
    a.runs = runs;
    push(a, &mut out);
    a.direct = false;
    push(a, &mut out);
    a.dayproj_mib = 0;
    push(a, &mut out);
    a.runs = false;
    push(a, &mut out);
    a.rows = false;
    push(a, &mut out);
    out
}
/// Whether a built attempt depends on any of the withdrawn feature bits.
pub fn uses(a: Attempt, withdrawn: u32) -> bool {
    (a.rows && withdrawn & F_ROWS != 0)
        || (a.runs && withdrawn & F_RUNS != 0)
        || (a.dayproj_mib != 0 && withdrawn & F_DAYPROJ != 0)
        || (a.direct && withdrawn & F_DIRECT != 0)
        || (a.quad2 && withdrawn & F_QUAD2 != 0)
}
/// R8 run-time degrade: the first feature, in ladder order, still used by
/// this attempt (None: nothing left to drop, the pair stays on A).
pub fn next_withdraw(a: Attempt) -> Option<u32> {
    if a.quad2 {
        Some(F_QUAD2)
    } else if a.direct {
        Some(F_DIRECT)
    } else if a.dayproj_mib != 0 {
        Some(F_DAYPROJ)
    } else if a.runs {
        Some(F_RUNS)
    } else if a.rows {
        Some(F_ROWS)
    } else {
        None
    }
}
/// Columns of one attempt: tail columns plus COL_ROWS for the row ABI.
pub fn attempt_columns(cfg: Config, period: u32, a: Attempt) -> u32 {
    cfg.columns.bits(period) | if a.rows { COL_ROWS } else { 0 }
}
/// DIR ABI implied by the columns (P2 R7: fixed at construction).
pub fn expect_abi(columns: u32) -> u32 {
    if columns & COL_ROWS != 0 {
        ABI_ROWS
    } else {
        ABI_BASE
    }
}
/// ABI the shader may accept: base always, rows only when assembled.
pub fn abi_ok(abi: u32, columns: u32, rows_assembled: bool) -> bool {
    abi == expect_abi(columns) && (abi == ABI_BASE || (abi == ABI_ROWS && rows_assembled))
}
/// Environment lookups, injected so the parser stays pure.
pub struct Env<'a> {
    pub mode: Option<&'a str>,
    pub columns: Option<&'a str>,
    pub active: Option<&'a str>,
    pub share: Option<&'a str>,
    pub fused: Option<&'a str>,
    pub aniso: Option<&'a str>,
    pub direct: Option<&'a str>,
    pub header: Option<&'a str>,
    pub reactivate: Option<&'a str>,
    pub rows: Option<&'a str>,
    pub runs: Option<&'a str>,
    pub dayproj: Option<&'a str>,
    pub quad2: Option<&'a str>,
    pub budget: Option<&'a str>,
}
impl Config {
    pub fn from_args(args: &[String], env: &Env, arm_a: bool) -> Config {
        if !arm_a {
            return Config::default();
        }
        let mode = pick(args, "--solar07", env.mode, Mode::parse);
        if mode == Mode::Off {
            return Config::default();
        }
        let active = pick(args, "--solar07-active", env.active, |s| match s {
            "day" => Some(Some(DAY)),
            "dusk" => Some(Some(DUSK)),
            _ => None,
        });
        Config {
            mode,
            columns: pick(args, "--solar07-columns", env.columns, Columns::parse),
            active,
            share: flag(args, "--solar07-share", env.share),
            fused: flag(args, "--solar07-fused", env.fused),
            aniso: flag(args, "--solar07-aniso", env.aniso),
            direct: flag(args, "--solar07-direct", env.direct),
            header: flag(args, "--solar07-header", env.header),
            reactivate: flag(args, "--solar07-reactivate", env.reactivate),
            rows: flag(args, "--solar07-rows", env.rows),
            runs: flag(args, "--solar07-runs", env.runs),
            dayproj_mib: pick(args, "--solar07-dayproj", env.dayproj, |s| {
                s.parse::<u32>().ok().filter(|m| (1..=DAYPROJ_MAX_MIB).contains(m))
            }),
            quad2: flag(args, "--solar07-quad2", env.quad2),
            budget_mib: budget_c02(args, env.budget).0, // R30: C02 budget_arg only
            budget_bad: budget_c02(args, env.budget).1,
        }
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

/// 07 source only when it can serve an enabled period whose activated pair is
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

/// Mirrors the shader selector on bits: ray.y positive normal, day above 0.5.
/// R19 (N07-R4-06): a horizontal component is ±0 or normal finite (C02 comp_ok).
pub fn comp_ok(x: f32) -> bool {
    let b = x.to_bits() & ABS;
    b == 0 || (MIN_NORMAL..INF).contains(&b)
}
pub fn period_of(sun: [f32; 3]) -> Option<u32> {
    // Full direction (N07-R4-06): y positive normal, x / z ±0 or normal finite.
    if !pos_normal(sun[1]) || !comp_ok(sun[0]) || !comp_ok(sun[2]) {
        return None;
    }
    Some(if sun[1].to_bits() > HALF { DAY } else { DUSK })
}

/// MSL `struct M2Control07 { uint4 frame; uint flags; uint version; uint pad1, pad2; }`.
/// R6: `version` (formerly pad0, same 32 B layout) = magic of the DIR ABI the
/// host bound (P1: 0x07219001 base, 0x07219002 row-mask). Host-supplied only;
/// the default S4 entries do not read it, the row-mask ABI entries require it.
#[repr(C)]
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub struct Control {
    pub frame: [u32; 4],
    pub flags: u32,
    pub version: u32,
    pub pad: [u32; 2],
}

/// P1 base DIR ABI magic (layout::MAGIC).
pub const ABI_BASE: u32 = 0x0721_9001;
/// R7: P1 row-mask DIR ABI magic (layout::MAGIC_ROWS), wired end to end.
pub const ABI_ROWS: u32 = 0x0721_9002;

/// One activated pair as seen by one frame.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Bound {
    pub sun: [u32; 3],
    pub period: u32,
    /// This frame's S6 `checked_binding` (None: S6 refused).
    pub binding: Option<[u32; 4]>,
    /// R7: P2 `Bound.abi` of the acquired pair, already checked by `abi_ok`
    /// at build; 0 = unknown (flags 0).
    pub abi: u32,
}

/// `sun` = frame `u.sun` (xyz direction, w direct gain), `optics` = `u.optics[0]`.
pub fn control(mode: Mode, revoked: bool, pair: &Bound, sun: [f32; 4], optics: f32) -> Control {
    let dir = [sun[0], sun[1], sun[2]];
    let frame = pair.binding.filter(|f| valid_frame(*f));
    let ok = mode.certifies()
        && !revoked
        && frame.is_some()
        && rt_on(optics)
        && pos_normal(sun[3])
        && pair.sun == dir.map(f32::to_bits)
        && period_of(dir) == Some(pair.period)
        && mode.periods() & pair.period != 0
        && (pair.abi == ABI_BASE || pair.abi == ABI_ROWS);
    // Refused frames carry the base magic with flags 0 (never a stale row ABI).
    let version = if ok { pair.abi } else { ABI_BASE };
    Control { frame: frame.unwrap_or([0; 4]), flags: if ok { pair.period } else { 0 }, version, pad: [0; 2] }
}

/// Host recheck of the S6 frame key. Real lengths may carry alignment tails
/// and a zero-page POOL is 4 words: no divisibility rule (N07-R2-01).
pub fn valid_frame(f: [u32; 4]) -> bool {
    f[0] != 0 && f[1] != 0 && f[2] >= MIN_DIR_WORDS && f[3] >= MIN_POOL_WORDS
}

/// Logical capacity and real buffers checked separately (N07-R2-01).
pub fn capacity_ok(page_cap: u32, logical_pool: u32, real_pool: u32, cpu_dir: usize, real_dir: u32) -> bool {
    page_cap.checked_mul(PAGE_WORDS) == Some(logical_pool)
        && logical_pool <= real_pool
        && real_pool >= MIN_POOL_WORDS
        && cpu_dir >= MIN_DIR_WORDS as usize
        && cpu_dir <= real_dir as usize
}

/// Pair to bind: the one whose sun matches bit for bit, else the first
/// activated pair with flags 0 (real resources, never a stub).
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

/// State of one registered frame's command buffer.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Run {
    /// Completed or Error: the GPU no longer uses it.
    Done,
    /// Committed or scheduled, still in flight.
    Busy,
    /// Not committed and not explicitly abandoned: it may still be committed.
    Unsent,
}
/// How many leading frames can be released, oldest first, on one queue.
/// R13: ONLY the contiguous prefix of `Done`. An `Unsent` entry stops the
/// prefix even when later entries are done: "never committed" is never
/// inferred from order; it becomes `Done` only through an explicit, identity
/// checked `Slot::abandon` (entry buffer = None). No page of a generation a
/// frame may still bind is released before every earlier entry is Done.
pub fn releasable(runs: &[Run]) -> usize {
    runs.iter().take_while(|r| **r == Run::Done).count()
}

#[cfg(test)]
mod tests {
    use super::*;
    fn s(v: &[&str]) -> Vec<String> {
        v.iter().map(|x| x.to_string()).collect()
    }
    const NOENV: Env = Env {
        mode: None,
        columns: None,
        active: None,
        share: None,
        fused: None,
        aniso: None,
        direct: None,
        header: None,
        reactivate: None,
        rows: None,
        runs: None,
        dayproj: None,
        quad2: None,
        budget: None,
    };
    const DAYSUN: [f32; 4] = [0.3, 0.8, 0.52, 1.0];
    const DUSKSUN: [f32; 4] = [0.9, 0.1, 0.42, 0.24];
    const NIGHT: [f32; 4] = [0.9, 0.1, 0.42, 0.0];
    const FRAME: [u32; 4] = [7, 3, 32 + 4 * 64, 132 * 16];
    fn pair(sun: [f32; 4], period: u32) -> Bound {
        Bound { sun: [sun[0], sun[1], sun[2]].map(f32::to_bits), period, binding: Some(FRAME), abi: ABI_BASE }
    }
    #[test]
    fn config_default_off() {
        assert_eq!(Config::from_args(&s(&[]), &NOENV, true), Config::default());
        let all = s(&[
            "--solar07",
            "both",
            "--solar07-columns",
            "near+super",
            "--solar07-active",
            "dusk",
            "--solar07-share",
            "--solar07-fused",
            "--solar07-aniso",
        ]);
        let c = Config::from_args(&all, &NOENV, true);
        assert_eq!(c.mode, Mode::Both);
        assert_eq!(c.columns, Columns { near: true, aux: false, summary: true });
        assert_eq!(c.active, Some(DUSK));
        assert!(c.share && c.fused && c.aniso);
        assert!(!c.direct && !c.header && !c.reactivate); // R5 switches default off
        let r5 = s(&["--solar07", "dusk", "--solar07-direct", "--solar07-header", "--solar07-reactivate"]);
        let c5 = Config::from_args(&r5, &NOENV, true);
        assert!(c5.direct && c5.header && c5.reactivate);
        // R9: removed switches are unknown flags now and change nothing.
        let gone = Config::from_args(&s(&["--solar07", "day", "--solar07-admit", "--solar07-passes"]), &NOENV, true);
        assert_eq!(gone, Config::from_args(&s(&["--solar07", "day"]), &NOENV, true));
        assert_eq!(Config::from_args(&all, &NOENV, false), Config::default());
        let off = s(&["--solar07-share", "--solar07-fused"]);
        assert_eq!(Config::from_args(&off, &NOENV, true), Config::default());
        let twice = s(&["--solar07", "day", "--solar07", "dusk"]);
        assert_eq!(Config::from_args(&twice, &NOENV, true).mode, Mode::Off);
        let env = Env { mode: Some("dusk"), share: Some("1"), ..NOENV };
        let e = Config::from_args(&s(&[]), &env, true);
        assert_eq!((e.mode, e.share), (Mode::Dusk, true));
        assert_eq!(Columns::parse("near+bogus"), None);
        assert_eq!(Columns::parse("both").unwrap().bits(DUSK), COL_NEAR | COL_AUX_COVER);
        assert_eq!(Columns::parse("aux").unwrap().bits(DAY), COL_AUX_EMPTY);
    }
    #[test]
    fn bit_gates() {
        assert!(rt_on(1.0) && !rt_on(0.5) && !rt_on(f32::NAN) && !rt_on(f32::INFINITY) && !rt_on(-1.0));
        assert!(pos_normal(0.24) && !pos_normal(0.0) && !pos_normal(-0.0) && !pos_normal(f32::MIN_POSITIVE / 2.0));
        assert_eq!(period_of([0.0, 0.8, 0.6]), Some(DAY));
        assert_eq!(period_of([0.0, 0.5, 0.86]), Some(DUSK));
        assert_eq!(period_of([0.0, f32::NAN, 1.0]), None);
        assert_eq!(period_of([f32::NAN, 0.8, 0.6]), None); // R19: x checked
        assert_eq!(period_of([0.0, 0.8, f32::MIN_POSITIVE / 2.0]), None); // subnormal z
        assert_eq!(period_of([-0.0, 0.8, 0.6]), Some(DAY));
        assert!(depth_ok(65535.99) && !depth_ok(65536.0) && !depth_ok(f32::NAN));
    }
    #[test]
    fn flags() {
        let d = pair(DAYSUN, DAY);
        let k = pair(DUSKSUN, DUSK);
        assert_eq!(control(Mode::Both, false, &d, DAYSUN, 1.0).flags, DAY);
        assert_eq!(control(Mode::Both, false, &k, DUSKSUN, 1.0).flags, DUSK);
        assert_eq!(control(Mode::Dusk, false, &d, DAYSUN, 1.0).flags, 0);
        assert_eq!(control(Mode::Both, false, &k, NIGHT, 1.0).flags, 0);
        assert_eq!(control(Mode::Both, false, &d, DAYSUN, f32::NAN).flags, 0);
        assert_eq!(control(Mode::Both, false, &d, DAYSUN, 0.5).flags, 0);
        assert_eq!(control(Mode::Both, true, &d, DAYSUN, 1.0).flags, 0);
        assert_eq!(control(Mode::Split, false, &d, DAYSUN, 1.0).flags, 0);
        let zero_page = Bound { binding: Some([7, 3, 288, 4]), ..d };
        assert_eq!(control(Mode::Both, false, &zero_page, DAYSUN, 1.0).flags, DAY);
        let aligned = Bound { binding: Some([7, 3, 300, 132 * 16 + 60]), ..d };
        assert_eq!(control(Mode::Both, false, &aligned, DAYSUN, 1.0).flags, DAY);
        for bad in [[0, 3, 288, 4], [7, 0, 288, 4], [7, 3, 31, 4], [7, 3, 288, 3]] {
            let b = Bound { binding: Some(bad), ..d };
            assert_eq!(control(Mode::Both, false, &b, DAYSUN, 1.0), Control { version: ABI_BASE, ..Control::default() });
        }
        let rows = Bound { abi: ABI_ROWS, ..d };
        assert_eq!(control(Mode::Both, false, &rows, DAYSUN, 1.0).version, ABI_ROWS);
        let unknown = Bound { abi: 0, ..d };
        assert_eq!(control(Mode::Both, false, &unknown, DAYSUN, 1.0), Control { frame: FRAME, version: ABI_BASE, ..Control::default() });
        assert_eq!(std::mem::size_of::<Control>(), 32);
    }
    #[test]
    fn r8_ladder_and_abi() {
        let c = Config::from_args(
            &s(&["--solar07", "both", "--solar07-rows", "--solar07-runs", "--solar07-dayproj", "64", "--solar07-direct", "--solar07-quad2"]),
            &NOENV,
            true,
        );
        assert!(c.rows && c.runs && c.direct && c.quad2);
        assert_eq!(c.dayproj_mib, 64);
        let l = ladder(c, DAY, true, true);
        assert_eq!(l.len(), 6);
        // Clusters first, runs excluded while quad2 is on (S3 R8).
        assert!(l[0].quad2 && !l[0].runs && l[0].direct && l[0].rows && l[0].dayproj_mib == 64);
        assert!(!l[1].quad2 && l[1].runs && l[1].direct);
        assert_eq!(*l.last().unwrap(), Attempt { quad2: false, direct: false, dayproj_mib: 0, runs: false, rows: false });
        assert!(ladder(c, DAY, true, false).iter().all(|a| !a.quad2 && !a.runs && !a.direct)); // score_cap
        assert!(ladder(c.without(F_QUAD2), DAY, true, true).iter().all(|a| !a.quad2));
        assert!(ladder(c, DUSK, true, true).iter().all(|a| a.dayproj_mib == 0));
        assert!(ladder(c, DAY, false, true).iter().all(|a| !a.rows));
        assert_eq!(next_withdraw(l[0]), Some(F_QUAD2));
        assert_eq!(next_withdraw(l[2]), Some(F_DAYPROJ));
        assert_eq!(next_withdraw(*l.last().unwrap()), None);
        assert!(uses(l[0], F_QUAD2) && !uses(l[1], F_QUAD2));
        assert_eq!(expect_abi(COL_ROWS | COL_NEAR), ABI_ROWS);
        assert!(abi_ok(ABI_ROWS, COL_ROWS, true) && !abi_ok(ABI_ROWS, COL_ROWS, false) && !abi_ok(ABI_BASE, COL_ROWS, true));
        assert_eq!(Config::from_args(&s(&["--solar07", "day", "--solar07-dayproj", "999"]), &NOENV, true).dayproj_mib, 0);
        // R22: the documented `--name=value` form parses like `--name value`.
        assert_eq!(Config::from_args(&s(&["--solar07=both", "--solar07-budget-mib=64"]), &NOENV, true).budget_mib, 64);
        assert!(!Config::from_args(&s(&["--solar07", "day", "--solar07-rows=1"]), &NOENV, true).rows);
    }
    #[test]
    fn capacity() {
        assert!(capacity_ok(0, 0, 4, 288, 288));
        assert!(capacity_ok(16, 2112, 2200, 288, 300));
        assert!(!capacity_ok(16, 2112, 2111, 288, 300));
        assert!(!capacity_ok(16, 2000, 2200, 288, 300));
        assert!(!capacity_ok(0, 0, 3, 288, 288));
        assert!(!capacity_ok(0, 0, 4, 289, 288));
    }
    #[test]
    fn choose_and_release() {
        let keys = [DAYSUN, DUSKSUN].map(|s| [s[0], s[1], s[2]].map(f32::to_bits));
        assert_eq!(choose(keys.iter().copied(), DUSKSUN), Some(1));
        assert_eq!(choose(keys.iter().copied(), [0.0, 1.0, 0.0, 1.0]), Some(0));
        assert_eq!(choose(std::iter::empty(), DAYSUN), None);
        use Run::*;
        assert_eq!(releasable(&[Done, Done, Busy, Done]), 2);
        assert_eq!(releasable(&[Unsent, Done]), 0); // R13: no hole crossing
        assert_eq!(releasable(&[Done, Unsent, Done]), 1);
        assert_eq!(releasable(&[Unsent, Busy]), 0);
        assert_eq!(releasable(&[Busy, Done]), 0);
        assert_eq!(releasable(&[]), 0);
    }
}
