//! D3 R3: Diagnostic protection for the 29 D2/D3 ID collisions + pre-GPU input/mode/path guards
//! + full 4-period (including Night) recommended IDs + per-shot trigger/mode provenance logging.
//!
//! Bit-for-bit identical positions, camera matrices, and scripted Session state to D3 R2.
//!
//! R3 protections (all executed BEFORE `Gpu::open` and BEFORE any `FlightRenderer::new`):
//! 1. Strict `SKY261_D3` parsing (`Mode::parse_env`):
//!    - Unset / `"0"` / `"off"` => `Ok(Mode::Off)`
//!    - `"1"` / `"dev"`         => `Ok(Mode::ExactDevAspect)` (`1536/1081`)
//!    - `"2"` / `"hist"` / `"hist_aspect"` / `"exact"` => `Ok(Mode::ExactHistoricalAspect)` (`2853/2007`)
//!    - Empty string `""` or ANY unrecognized token => `Err(...)` (prevents silent fallback flipping
//!      a colliding ID such as `2088` between D3 and `S259_PATH`).
//! 2. Strict separation of explicit `S259_PATH` fixed-camera tests and `SKY261_D3` (`resolve_fixed_inputs`):
//!    - When `SKY261_D3` is ON in `fixed` mode: ANY explicit `S259_PATH` in the environment is
//!      REJECTED BEFORE `Gpu::open` (if readable, also lists exact colliding IDs such as D2's 29 IDs
//!      `2081..=2099, 2190..=2199`). Non-D3 `< 10000` IDs are also rejected (cannot silently mix).
//!    - When `SKY261_D3` is OFF in `fixed` mode: `S259_PATH` is read and EVERY requested `id < 10000`
//!      is verified to exist in `S259_PATH` BEFORE `Gpu::open` (prevents post-renderer unwrap crash
//!      when rolling back `SKY261_D3` without restoring `S259_IDS` and `S259_PATH`).
//! 3. Pre-GPU validation of `S259_IDS` and `S259_PERIODS` (`parse_ids`, `parse_periods`, `validate_fixed_plan`).
//! 4. Full 4-period recommended IDs including Night (`RECOMMENDED_4PERIOD_TREE_IDS`, `RECOMMENDED_4PERIOD_ALL_IDS`).
//! 5. Per-shot trigger/mode provenance line (`provenance_line`) logging source, mode, aspect, period,
//!    id, hist_shot, leg, k, tick, sample_time, aircraft=Arc07, rays, weather, visibility, eye, and
//!    projection diagonal (`m00`, `m11`).
//!
//! Default OFF (`SKY261_D3` unset / `"0"` / `"off"`). Mac Dev test-only (`#[cfg(all(test, feature = "dev", target_os = "macos"))]`).

use crate::session::{Sample, Session};
use glam::{Mat4, Quat, Vec3};
use std::f32::consts::TAU;
use std::ffi::OsStr;
use std::fs;

/// Aspect ratio used by historical iPhone Duo A1 captures (`[2853, 2007]` output, `[1536, 1081]` internal).
pub const HISTORICAL_ASPECT: f32 = 2853.0 / 2007.0;
/// Dev 259 offscreen internal aspect ratio (`[1536, 1081]`).
pub const DEV_INTERNAL_ASPECT: f32 = 1536.0 / 1081.0;

/// Reserved D3 ID band (`2000..=2999`), disjoint from Duo259 `path.txt` (`1..=107`) and `tour258` (`>= 10000`).
/// Note: D2's external files `jobs/D2/r2/pinned.txt` (`2081..=2099`) and `candidates.txt` (`2190..=2199`)
/// also use 29 IDs inside `2010..=2569`, so explicit `S259_PATH` and `SKY261_D3` MUST be strictly separated.
pub const ID_BAND_START: usize = 2000;
pub const ID_BAND_END: usize = 2999;
pub const ID_BASE: usize = 2000;
pub const ID_MAX: usize = 2569;

pub const PERIOD_NAMES: [&str; 4] = ["Day", "Dusk", "Sunset", "Night"];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Off,
    /// Exact `apple/route.rs` reconstruction using the caller's render-target aspect (`1536/1081`).
    ExactDevAspect,
    /// Exact `apple/route.rs` reconstruction pinning projection aspect to historical `2853/2007`.
    ExactHistoricalAspect,
}

impl Mode {
    /// Strict parser: rejects empty `""` or unknown tokens instead of silently falling back to `Off`.
    pub fn parse_opt(raw: Option<&str>) -> Result<Self, String> {
        match raw {
            None => Ok(Self::Off),
            Some("0") | Some("off") => Ok(Self::Off),
            Some("1") | Some("dev") => Ok(Self::ExactDevAspect),
            Some("2") | Some("hist") | Some("hist_aspect") | Some("exact") => {
                Ok(Self::ExactHistoricalAspect)
            }
            Some("") => Err(
                "SKY261_D3 is set to empty string; unset it (or set 0/off) for baseline, \
                 or set 1/dev or 2/hist for D3"
                    .into(),
            ),
            Some(other) => Err(format!(
                "invalid SKY261_D3={other:?}; expected unset/0/off, 1/dev, or 2/hist"
            )),
        }
    }

    pub fn parse_env() -> Result<Self, String> {
        match std::env::var("SKY261_D3") {
            Err(std::env::VarError::NotPresent) => Ok(Self::Off),
            Err(std::env::VarError::NotUnicode(_)) => Err("SKY261_D3 is not valid UTF-8".into()),
            Ok(v) => Self::parse_opt(Some(v.as_str())),
        }
    }

    pub fn is_on(self) -> bool {
        self != Self::Off
    }

    pub fn label(self) -> &'static str {
        match self {
            Self::Off => "Off(0)",
            Self::ExactDevAspect => "ExactDevAspect(1)",
            Self::ExactHistoricalAspect => "ExactHistoricalAspect(2)",
        }
    }
}

pub struct Leg {
    pub name: &'static str,
    pub seconds: f32,
    pub photo: f32,
    pub city: bool,
}

const fn leg(name: &'static str, seconds: f32, photo: f32, city: bool) -> Leg {
    Leg {
        name,
        seconds,
        photo,
        city,
    }
}

/// Bit-identical copy of `graphics/src/apple/route.rs :: LEGS` (Build 173, 181, 182, Dev 259).
pub const LEGS: [Leg; 14] = [
    leg("掠海进场", 9., 5., false),
    leg("南部半岛", 8., 7., true),
    leg("城区拉升", 6., 3.5, true),
    leg("湖畔滚转", 5., 2., true),
    leg("北城回航", 8., 4.5, true),
    leg("低密度住宅", 5., 2., true),
    leg("高楼商业区", 7., 3.6, true),
    leg("林地低飞", 5., 2.2, false),
    leg("高海拔山脊", 5., 2.5, false),
    leg("高山湖面", 5., 2., false),
    leg("千米海岛远景", 5., 2.4, false),
    leg("海城全景", 5., 2.3, true),
    leg("高楼与住宅远景", 5., 2.5, true),
    leg("跨音速加速", 12., 7.85, false),
];

pub fn leg_start(i: usize) -> f32 {
    if i < 5 {
        LEGS[..i].iter().map(|l| l.seconds).sum()
    } else {
        0.0
    }
}

#[derive(Clone, Copy, Debug)]
pub struct RoutePose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}

fn smooth(t: f32) -> (f32, f32) {
    let u = t.clamp(0.0, 1.0);
    (u * u * (3.0 - 2.0 * u), 6.0 * u * (1.0 - u))
}

/// Exact mirror of `graphics/src/apple/route.rs :: at(leg, t)` (unchanged from R2).
pub fn route_at(leg: usize, t: f32) -> RoutePose {
    let mut bank = 0.0f32;
    let (p, v, yaw_offset, pitch) = match leg {
        0..=4 => {
            let u = t + leg_start(leg);
            let (rise, dr) = smooth((u - 9.0) / 6.0);
            let (pull, dp) = smooth((u - 17.0) / 7.0);
            let (east, de) = smooth((u - 16.0) / 13.0);
            let (down, dd) = smooth((u - 26.0) / 10.0);
            bank = TAU * smooth((u - 23.0) / 5.0).0;
            (
                Vec3::new(
                    1700.0 + 1000.0 * east,
                    15.0 + 165.0 * rise + 435.0 * pull - 275.0 * down,
                    3300.0 - 214.0 * u,
                ),
                Vec3::new(
                    1000.0 * de / 13.0,
                    165.0 * dr / 6.0 + 435.0 * dp / 7.0 - 275.0 * dd / 10.0,
                    -214.0,
                ),
                -10.0 * east,
                10.0 + 9.0 * pull,
            )
        }
        5 => (Vec3::new(2930.0, 195.0, -340.0 - 183.0 * t), Vec3::NEG_Z * 183.0, 3.0, 19.0),
        6 => (Vec3::new(2670.0, 263.0, -2530.0 - 185.0 * t), Vec3::NEG_Z * 185.0, -19.0, 15.0),
        7 => (Vec3::new(2310.0, 212.0, 6730.0 - 175.0 * t), Vec3::NEG_Z * 175.0, 3.0, 27.0),
        8 => (Vec3::new(6620.0, 2620.0, -5040.0 - 246.0 * t), Vec3::NEG_Z * 246.0, -10.0, 22.0),
        9 => (Vec3::new(-8110.0 + 165.0 * t, 816.0, 4410.0), Vec3::X * 165.0, -6.0, 12.0),
        10 => (Vec3::new(460.0 - 205.0 * t, 1270.0, -5250.0), Vec3::NEG_X * 205.0, 36.0, 23.0),
        11 => (Vec3::new(3300.0 - 168.0 * t, 910.0, -680.0), Vec3::NEG_X * 168.0, 49.0, 24.0),
        12 => (Vec3::new(2910.0, 580.0, -1170.0 - 184.0 * t), Vec3::NEG_Z * 184.0, -8.0, 22.0),
        13 => {
            let a = (t - 1.0).clamp(0.0, 10.0);
            let dist = 200.0 * t + 10.0 * a * a + 200.0 * (t - 11.0).max(0.0);
            (
                Vec3::new(1850.0, 690.0, 1390.0 - dist),
                Vec3::NEG_Z * (200.0 + 20.0 * a),
                4.0,
                16.0,
            )
        }
        _ => unreachable!(),
    };
    let heading = v.x.atan2(-v.z);
    let q = Quat::from_rotation_y(-heading)
        * Quat::from_rotation_x((v.y / v.length()).asin())
        * Quat::from_rotation_z(-bank);
    RoutePose {
        p,
        v,
        q,
        bank: bank.to_degrees(),
        yaw: heading.to_degrees() + yaw_offset,
        pitch,
    }
}

impl RoutePose {
    pub fn mach(self) -> f32 {
        self.v.length() / (1.4 * 287.05 * (288.15 - 0.0065 * self.p.y)).sqrt()
    }
    pub fn agl(self) -> f32 {
        self.p.y - sky_world::relief::floor(self.p.x as f64, self.p.z as f64) as f32
    }
    /// Exact mirror of `graphics/src/apple/route.rs :: Pose::camera(aspect)` (unchanged from R2).
    pub fn camera(self, aspect: f32) -> (Vec3, Mat4) {
        let rot = Quat::from_rotation_y(-self.yaw.to_radians())
            * Quat::from_rotation_x(-self.pitch.to_radians());
        let eye = rot * Vec3::Z * 36.0;
        let proj = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55);
        (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
    }
}

/// Exact mirror of `graphics/src/apple/route.rs :: fly(s, i, t)` using `Session::scripted` (unchanged from R2).
pub fn fly_scripted(s: &mut Session, i: usize, t: f32) {
    let time = t + leg_start(i);
    let ticks = 2 + ((time + 2.0) * 120.0).round() as u32;
    s.scripted(ticks, |f| {
        let clock = (f.tick - 2) as f32 / 120.0 - 2.0;
        let (k, local) = if i < 5 {
            let k = (0..5).rev().find(|&k| leg_start(k) <= clock).unwrap_or(0);
            (k, clock - leg_start(k))
        } else {
            (i, clock)
        };
        let p = route_at(k, local);
        f.state[..3].copy_from_slice(&p.p.to_array());
        f.state[3..6].copy_from_slice(&p.v.to_array());
        f.state[9..13].copy_from_slice(&p.q.to_array());
        f.state[16] = p.mach();
        f.extra[6] = p.v.length() as f64;
        f.extra[7] = p.agl() as f64;
    });
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ShotSpec {
    pub dev_id: usize,
    pub hist_shot: usize, // 1..=56
    pub period: usize,    // 0=Day, 1=Dusk, 2=Sunset/Twilight, 3=Night
    pub leg: usize,       // 0..14
    pub pose_k: usize,    // 0..10 (pics181 uses k=0,1; pic174 uses k=0)
}

/// Priority 13 historical shots (Day/Dusk/Sunset; unchanged from R2).
pub const PRIORITY_DEV_IDS: [usize; 13] = [
    2060, 2061, // 06 (Day,     Leg 5 低密度住宅, k=0,1) - 181-T & 174-G(k0)
    2070, 2071, // 07 (Day,     Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2200, 2201, // 20 (Dusk,    Leg 5 低密度住宅, k=0,1) - 181-T
    2210, 2211, // 21 (Dusk,    Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2340, 2341, // 34 (Sunset*, Leg 5 低密度住宅, k=0,1) - 181-T
    2350, 2351, // 35 (Sunset*, Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2410,       // 41 (Sunset*, Leg 12 高楼与住宅远景, k=0) - 174-G(k0)
];

/// Recommended 4-period historical closure (17 shots): Priority 13 + Night `48/49` (`k=0,1`, logged in pics181 & 49 k0 in pic174).
pub const RECOMMENDED_4PERIOD_HIST_IDS: [usize; 17] = [
    2060, 2061, 2070, 2071, // Day (0): Leg 5/6
    2200, 2201, 2210, 2211, // Dusk (1): Leg 5/6
    2340, 2341, 2350, 2351, 2410, // Sunset/Twilight (2): Leg 5/6/12
    2480, 2481, 2490, 2491, // Night (3): Leg 5/6 (pics181 k0/k1, pic174 49 k0)
];

/// Recommended full 4-period closure across all 3 legs (20 shots): adds derived Leg 12 companions `13(Day)/27(Dusk)/55(Night)`.
pub const RECOMMENDED_4PERIOD_ALL_IDS: [usize; 20] = [
    2060, 2061, 2070, 2071, 2130, // Day (0): Leg 5/6/12
    2200, 2201, 2210, 2211, 2270, // Dusk (1): Leg 5/6/12
    2340, 2341, 2350, 2351, 2410, // Sunset/Twilight (2): Leg 5/6/12
    2480, 2481, 2490, 2491, 2550, // Night (3): Leg 5/6/12
];

pub fn in_d3_band(id: usize) -> bool {
    (ID_BAND_START..=ID_BAND_END).contains(&id)
}

pub fn handles_id(mode: Mode, id: usize) -> bool {
    mode.is_on() && ShotSpec::decode(id).is_some()
}

/// Strict parser for comma-separated `S259_IDS` (rejects empty/whitespace/malformed entries before GPU).
pub fn parse_ids(raw: &str) -> Result<Vec<usize>, String> {
    if raw.trim().is_empty() {
        return Err("S259_IDS is empty".into());
    }
    let mut out = Vec::new();
    for tok in raw.split(',') {
        if tok.is_empty() || tok.trim() != tok {
            return Err(format!("invalid empty/padded token in S259_IDS={raw:?}"));
        }
        let id = tok
            .parse::<usize>()
            .map_err(|_| format!("invalid integer {tok:?} in S259_IDS={raw:?}"))?;
        out.push(id);
    }
    Ok(out)
}

/// Strict parser for comma-separated `S259_PERIODS` (rejects empty/whitespace/malformed/out-of-range before GPU).
pub fn parse_periods(raw: &str) -> Result<Vec<usize>, String> {
    if raw.trim().is_empty() {
        return Err("S259_PERIODS is empty".into());
    }
    let mut out = Vec::new();
    for tok in raw.split(',') {
        if tok.is_empty() || tok.trim() != tok {
            return Err(format!("invalid empty/padded token in S259_PERIODS={raw:?}"));
        }
        let p = tok
            .parse::<usize>()
            .map_err(|_| format!("invalid period {tok:?} in S259_PERIODS={raw:?}"))?;
        if p >= 4 {
            return Err(format!("invalid period_id {p} in S259_PERIODS={raw:?} (expected 0..=3)"));
        }
        out.push(p);
    }
    Ok(out)
}

fn parse_path_file(path: &OsStr) -> Result<Vec<Vec<f32>>, String> {
    if path.is_empty() {
        return Err("S259_PATH is set to empty string".into());
    }
    let text = fs::read_to_string(path)
        .map_err(|e| format!("failed to read S259_PATH={}: {e}", path.to_string_lossy()))?;
    let mut rows = Vec::new();
    for (lineno, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let vals: Vec<f32> = trimmed
            .split_whitespace()
            .map(|v| {
                v.parse::<f32>().map_err(|_| {
                    format!(
                        "malformed float {v:?} at {}:{}",
                        path.to_string_lossy(),
                        lineno + 1
                    )
                })
            })
            .collect::<Result<_, _>>()?;
        if vals.len() < 14 {
            return Err(format!(
                "expected >=14 columns at {}:{} (got {})",
                path.to_string_lossy(),
                lineno + 1,
                vals.len()
            ));
        }
        rows.push(vals);
    }
    if rows.is_empty() {
        return Err(format!("S259_PATH={} has no camera rows", path.to_string_lossy()));
    }
    Ok(rows)
}

impl ShotSpec {
    pub fn decode(dev_id: usize) -> Option<Self> {
        if !(ID_BASE + 10..=ID_MAX).contains(&dev_id) {
            return None;
        }
        let rem = dev_id - ID_BASE;
        let hist_shot = rem / 10;
        let pose_k = rem % 10;
        if !(1..=4 * LEGS.len()).contains(&hist_shot) || pose_k >= 10 {
            return None;
        }
        let zero = hist_shot - 1;
        Some(Self {
            dev_id,
            hist_shot,
            period: zero / LEGS.len(),
            leg: zero % LEGS.len(),
            pose_k,
        })
    }

    pub fn encode(hist_shot: usize, pose_k: usize) -> Option<usize> {
        if !(1..=4 * LEGS.len()).contains(&hist_shot) || pose_k >= 10 {
            return None;
        }
        Some(ID_BASE + hist_shot * 10 + pose_k)
    }

    pub fn t_raw(self) -> f32 {
        LEGS[self.leg].photo + (self.pose_k as f32) / 45.0
    }

    pub fn ticks(self) -> u32 {
        let time = self.t_raw() + leg_start(self.leg);
        2 + ((time + 2.0) * 120.0).round() as u32
    }

    pub fn t_quant(self) -> f32 {
        let clock = (self.ticks() - 2) as f32 / 120.0 - 2.0;
        if self.leg < 5 {
            clock - leg_start(self.leg)
        } else {
            clock
        }
    }

    pub fn has_period2_lighting_shift(self) -> bool {
        self.period == 2
    }
}

/// Pre-GPU plan validation for D3 fixed shots (called by `resolve_fixed_inputs` BEFORE `Gpu::open`).
pub fn validate_fixed_plan(
    mode: Mode,
    fixed: bool,
    periods: &[usize],
    ids: &[usize],
) -> Result<(), String> {
    if !mode.is_on() || !fixed {
        return Ok(());
    }
    if periods.is_empty() {
        return Err("S259_PERIODS is empty".into());
    }
    if ids.is_empty() {
        return Err("S259_IDS is empty".into());
    }
    let mut seen_periods = [false; 4];
    for &p in periods {
        if p >= 4 {
            return Err(format!("invalid period_id {p} (expected 0..=3)"));
        }
        if seen_periods[p] {
            return Err(format!("duplicate period_id {p} in S259_PERIODS={periods:?}"));
        }
        seen_periods[p] = true;
    }

    let mut seen_d3_ids = Vec::with_capacity(ids.len());
    for &id in ids {
        if id >= 10000 {
            continue; // tour258 fixed timestamp shot
        }
        if !in_d3_band(id) {
            return Err(format!(
                "non-D3 fixed id {id} cannot be combined with SKY261_D3={}; \
                 unset SKY261_D3 (with S259_PATH) for path-based shots, or use D3 ids in {ID_BASE}..={ID_MAX}",
                mode.label()
            ));
        }
        let spec = ShotSpec::decode(id).ok_or_else(|| {
            format!(
                "invalid D3 shot id {id} in reserved band {ID_BAND_START}..={ID_BAND_END} \
                 (valid: 2000 + hist_shot*10 + pose_k with hist_shot in 1..=56, pose_k in 0..=9)"
            )
        })?;
        if seen_d3_ids.contains(&id) {
            return Err(format!("duplicate D3 shot id {id} in S259_IDS"));
        }
        seen_d3_ids.push(id);
        if !seen_periods[spec.period] {
            return Err(format!(
                "D3 shot {} (hist {:02} k={}, {}) requires period {} ({}), missing from S259_PERIODS={periods:?}",
                spec.dev_id,
                spec.hist_shot,
                spec.pose_k,
                LEGS[spec.leg].name,
                spec.period,
                PERIOD_NAMES[spec.period],
            ));
        }
    }
    Ok(())
}

/// Unified pre-GPU resolver for `duo259.rs` (MUST run BEFORE `Gpu::open` and BEFORE `FlightRenderer::new`).
///
/// Enforces strict separation between explicit `S259_PATH` fixed-camera tests and `SKY261_D3`:
/// - `!fixed` (`nora`/`tour`): returns `Ok(Vec::new())` (unaffected).
/// - `fixed && mode.is_on()`:
///     1. REJECTS any explicit `S259_PATH` in the environment (listing exact colliding IDs if present
///        in the path file, e.g. all 29 D2 IDs `2081..=2099, 2190..=2199`).
///     2. Validates all `periods` and `ids` via `validate_fixed_plan` (no non-D3 `<10000` IDs, no
///        missing periods, no duplicates, no invalid D3-band IDs).
///     3. Returns `Ok(Vec::new())`.
/// - `fixed && !mode.is_on()` (`Mode::Off`):
///     1. Requires non-empty readable `S259_PATH` when any `id < 10000` (and reads `S259_PATH` as in Dev 259).
///     2. Verifies EVERY requested `id < 10000` exists in `S259_PATH` BEFORE `Gpu::open` (prevents
///        post-renderer unwrap crash if `SKY261_D3` was turned off without restoring `S259_IDS` + `S259_PATH`).
///     3. Returns `Ok(positions)`.
pub fn resolve_fixed_inputs(
    mode: Mode,
    fixed: bool,
    periods: &[usize],
    ids: &[usize],
    path_env: Option<&OsStr>,
) -> Result<Vec<Vec<f32>>, String> {
    if !fixed {
        return Ok(Vec::new());
    }
    if mode.is_on() {
        if let Some(path) = path_env {
            if path.is_empty() {
                return Err(
                    "D3/PATH conflict: empty S259_PATH is set while SKY261_D3 is active; \
                     unset S259_PATH for D3 runs"
                        .into(),
                );
            }
            let colliding: Vec<usize> = parse_path_file(path)
                .map(|rows| {
                    let path_ids: Vec<usize> = rows.iter().map(|r| r[0] as usize).collect();
                    ids.iter()
                        .copied()
                        .filter(|id| path_ids.contains(id))
                        .collect()
                })
                .unwrap_or_default();
            if !colliding.is_empty() {
                return Err(format!(
                    "D3/PATH collision: id(s) {colliding:?} exist in explicit S259_PATH={} \
                     while SKY261_D3={} is active; explicit S259_PATH fixed-camera tests and D3 \
                     cannot silently mix (unset SKY261_D3 for path-based shots, or unset S259_PATH for D3)",
                    path.to_string_lossy(),
                    mode.label(),
                ));
            }
            return Err(format!(
                "D3/PATH conflict: explicit S259_PATH={} cannot be combined with SKY261_D3={}; \
                 unset S259_PATH for D3 runs, or unset SKY261_D3 for path-based fixed runs",
                path.to_string_lossy(),
                mode.label(),
            ));
        }
        validate_fixed_plan(mode, true, periods, ids)?;
        return Ok(Vec::new());
    }

    // Mode::Off in fixed route: original path-based flow, with pre-GPU missing-row protection.
    let needs_rows = ids.iter().any(|&id| id < 10000);
    let path = match path_env {
        Some(p) => p,
        None if !needs_rows => return Ok(Vec::new()),
        None => {
            return Err(
                "S259_PATH is required for fixed route when SKY261_D3 is off \
                 (to roll back from D3, restore both S259_IDS and S259_PATH)"
                    .into(),
            );
        }
    };
    let positions = parse_path_file(path)?;
    let mut missing = Vec::new();
    for &id in ids {
        if id < 10000 && !positions.iter().any(|row| row[0] as usize == id) {
            missing.push(id);
        }
    }
    if !missing.is_empty() {
        return Err(format!(
            "missing fixed id(s) {missing:?} in S259_PATH={} while SKY261_D3 is off \
             (if rolling back from D3, restore both S259_IDS and S259_PATH)",
            path.to_string_lossy(),
        ));
    }
    Ok(positions)
}

/// Filter `ids` for `period_id` BEFORE `FlightRenderer::new()` (unchanged semantics from R2).
pub fn ids_for_period(mode: Mode, period_id: usize, ids: &[usize]) -> Vec<usize> {
    if !mode.is_on() {
        return ids.to_vec();
    }
    ids.iter()
        .copied()
        .filter(|&id| match ShotSpec::decode(id) {
            Some(spec) => spec.period == period_id,
            None => !in_d3_band(id),
        })
        .collect()
}

/// Exact viewpoint & Arc07 session reconstruction (bit-for-bit identical to R2).
pub fn reconstruct_for_period(
    s: &mut Session,
    mode: Mode,
    period_id: usize,
    dev_id: usize,
    caller_aspect: f32,
) -> Result<(ShotSpec, Sample, (Vec3, Mat4)), String> {
    if !mode.is_on() {
        return Err("SKY261_D3 is off".into());
    }
    let spec = ShotSpec::decode(dev_id)
        .ok_or_else(|| format!("id {dev_id} is not a valid D3 shot id"))?;
    if spec.period != period_id {
        return Err(format!(
            "period mismatch: D3 shot {} (hist {:02} k={}) belongs to period {} ({}), not period_id {} ({})",
            spec.dev_id,
            spec.hist_shot,
            spec.pose_k,
            spec.period,
            PERIOD_NAMES[spec.period],
            period_id,
            PERIOD_NAMES.get(period_id).copied().unwrap_or("invalid"),
        ));
    }
    let aspect = match mode {
        Mode::Off => unreachable!(),
        Mode::ExactDevAspect => caller_aspect,
        Mode::ExactHistoricalAspect => HISTORICAL_ASPECT,
    };

    *s = Session::new(10, true);
    s.rays = true;
    assert!(s.live && !s.is_quad() && !s.is_arc49());

    fly_scripted(s, spec.leg, spec.t_raw());
    let sample = s.sample();
    let cam = route_at(spec.leg, spec.t_raw()).camera(aspect);

    let expected = route_at(spec.leg, spec.t_quant());
    assert!(
        (sample.p - expected.p).length() < 1e-3,
        "D3 pose drift on shot {} k={}: got {:?}, want {:?}",
        spec.hist_shot,
        spec.pose_k,
        sample.p,
        expected.p
    );
    assert!((cam.0.length() - 36.0).abs() < 1e-4);
    assert!(cam.1.is_finite());

    Ok((spec, sample, cam))
}

/// Single-line per-shot trigger & mode provenance log (DT2 Finding 2: actual tick, projection,
/// aircraft, weather, visibility, and view source; emitted once per shot, zero frame-loop cost).
pub fn provenance_line(
    mode: Mode,
    spec: ShotSpec,
    s: &Session,
    sample: Sample,
    cam: (Vec3, Mat4),
    caller_aspect: f32,
) -> String {
    let aspect = match mode {
        Mode::Off => caller_aspect,
        Mode::ExactDevAspect => caller_aspect,
        Mode::ExactHistoricalAspect => HISTORICAL_ASPECT,
    };
    let proj = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55)
        .to_cols_array();
    let abs_eye = sample.p + cam.0;
    format!(
        "D3 active source=d3_route mode={} aspect={aspect:.6} period={}({}) id={} hist={:02} \
         leg={}({}) k={} tick={} sample_t={:.6} aircraft={} rays={} weather={} vis={} \
         eye=({:.3},{:.3},{:.3}) proj_m00={:.6} proj_m11={:.6} history={}",
        mode.label(),
        spec.period,
        PERIOD_NAMES[spec.period],
        spec.dev_id,
        spec.hist_shot,
        spec.leg,
        LEGS[spec.leg].name,
        spec.pose_k,
        s.cur().tick,
        sample.time,
        if sample.arc49 { "Arc49" } else { "Arc07" },
        u8::from(s.rays),
        s.weather,
        s.visibility,
        abs_eye.x,
        abs_eye.y,
        abs_eye.z,
        proj[0],
        proj[5],
        s.frames.len(),
    )
}
