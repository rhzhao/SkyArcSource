//! D3 R6: Fixes DT5 (`review/DT5/audit.log`, `probe.rs`, `tour-collision.txt`) findings while
//! explicitly preserving legacy default `S259_PATH`, legal built-in ID selection (`1..=107`,
//! `tour258` `10000..=11130`, D2 tables), and bit-exact R2/R3/R4/R5 poses, cameras, 301-frame
//! history, vapour, and `VIS=0..=3` preservation.
//!
//! R6 fixes (all executed BEFORE `Gpu::open` and BEFORE `FlightRenderer::new`):
//! 1. **Prevent silent `S259_PATH` -> `tour258` substitution (`id >= 10000` collision)**:
//!    - `parse_path_file` rejects any row with `row_id >= TOUR_ID_MIN` (`10000`, e.g.
//!      `review/DT5/tour-collision.txt`) BEFORE `Gpu::open` with a `PATH/tour258 collision` error.
//!    - Adds explicit `FixedTarget` (`D3` / `Tour258` / `PathRow`) and `select_fixed_target(...)`
//!      so `duo259.rs` dispatches without silent fallback even if `positions` were injected directly,
//!      while preserving legacy default `S259_PATH` (`inputs/path.txt`, `1..=107`) and legal
//!      built-in `tour258` (`10000..=11130`) selection.
//! 2. **Reject explicit `S259_PATH` / `S259_IDS` on non-`fixed` routes (`nora`/`tour`)**:
//!    - Adds `parse_ids_env(fixed, raw_env)`: preserves legacy default `"7,5"` when `fixed && None`,
//!      returns `Ok(Vec::new())` when `!fixed && None`, and rejects any explicit `S259_IDS` on
//!      `!fixed` BEFORE `Gpu::open`.
//!    - `resolve_fixed_inputs` and `validate_fixed_plan` now reject `!fixed` whenever `mode.is_on()`,
//!      `!ids.is_empty()`, OR `path_env.is_some()` (no longer silently ignores `PATH`/`IDS` on
//!      `nora`/`tour`).
//! 3. **Numerical inverse conditioning check in `validate_pinned_row`**:
//!    - Enforces `0 < fov < 180`, finite/non-zero determinants, finite `proj`/`vp` & inverses,
//!      AND `(proj * proj_inv - I)` / `(vp * vp_inv - I)` max abs error `< 1e-2` (also catches
//!      numerically ill-conditioned near-180° angles such as `179.99999`).
//!
//! Default OFF (`SKY261_D3` unset / `"0"` / `"off"`). Mac Dev test-only
//! (`#[cfg(all(test, feature = "dev", target_os = "macos"))]`).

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
/// Note: D2's older `jobs/D2/r2/pinned.txt` (`2081..=2099`) and `candidates.txt` (`2190..=2199`)
/// used 29 IDs inside `2010..=2569` (D2 R3–R5 moved them to `3081..`), so explicit `S259_PATH`
/// and `SKY261_D3` remain strictly separated in `resolve_fixed_inputs`.
pub const ID_BAND_START: usize = 2000;
pub const ID_BAND_END: usize = 2999;
pub const ID_BASE: usize = 2000;
pub const ID_MAX: usize = 2569;

/// Valid fixed-timestamp ID range for `devroute/tour258.rs` (`DURATION = 113.0 s`, `t = (id - 10000) / 10.0`).
/// Custom `S259_PATH` tables MUST NOT define IDs `>= TOUR_ID_MIN` (would collide with `tour258`).
pub const TOUR_ID_MIN: usize = 10000;
pub const TOUR_ID_MAX: usize = 11130;

pub const PERIOD_NAMES: [&str; 4] = ["Day", "Dusk", "Sunset", "Night"];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Off,
    /// Exact `apple/route.rs` reconstruction using the caller's render-target aspect (`1536/1081`).
    ExactDevAspect,
    /// Exact `apple/route.rs` reconstruction pinning projection aspect to historical `2853/2007`.
    ExactHistoricalAspect,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FixedTarget {
    /// D3 historical `apple/route.rs` reconstruction (`SKY261_D3` active, `2010..=2569`).
    D3,
    /// Built-in `devroute/tour258.rs` fixed timestamp (`10000..=11130`, disjoint from path rows).
    Tour258,
    /// Explicit or default `S259_PATH` camera row (`< 10000`, `SKY261_D3` off).
    PathRow,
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

/// Exact mirror of `graphics/src/apple/route.rs :: at(leg, t)` (unchanged from R2/R3/R4/R5).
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
    /// Exact mirror of `graphics/src/apple/route.rs :: Pose::camera(aspect)` (unchanged from R2–R5).
    pub fn camera(self, aspect: f32) -> (Vec3, Mat4) {
        let rot = Quat::from_rotation_y(-self.yaw.to_radians())
            * Quat::from_rotation_x(-self.pitch.to_radians());
        let eye = rot * Vec3::Z * 36.0;
        let proj = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55);
        (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
    }
}

/// Exact mirror of `graphics/src/apple/route.rs :: fly(s, i, t)` using `Session::scripted` (unchanged from R2–R5).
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

/// Priority 13 historical shots (Day/Dusk/Sunset; unchanged from R2–R5).
pub const PRIORITY_DEV_IDS: [usize; 13] = [
    2060, 2061, // 06 (Day,     Leg 5 低密度住宅, k=0,1) - 181-T & 174-G(k0)
    2070, 2071, // 07 (Day,     Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2200, 2201, // 20 (Dusk,    Leg 5 低密度住宅, k=0,1) - 181-T
    2210, 2211, // 21 (Dusk,    Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2340, 2341, // 34 (Sunset*, Leg 5 低密度住宅, k=0,1) - 181-T
    2350, 2351, // 35 (Sunset*, Leg 6 高楼商业区, k=0,1) - 181-T & 174-G(k0)
    2410,       // 41 (Sunset*, Leg 12 高楼与住宅远景, k=0) - 174-G(k0)
];

/// Recommended 4-period historical closure (17 shots): Priority 13 + Night `48/49` (`k=0,1`).
pub const RECOMMENDED_4PERIOD_HIST_IDS: [usize; 17] = [
    2060, 2061, 2070, 2071, // Day (0): Leg 5/6
    2200, 2201, 2210, 2211, // Dusk (1): Leg 5/6
    2340, 2341, 2350, 2351, 2410, // Sunset/Twilight (2): Leg 5/6/12
    2480, 2481, 2490, 2491, // Night (3): Leg 5/6 (pics181 k0/k1, pic174 49 k0)
];

/// Recommended full 4-period closure across all 3 legs (20 shots): adds Leg 12 companions `13/27/55`.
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

/// Exact mirror of `gpu.rs:1828-1833`: fog culling cutoff in metres (`inf` for `VIS=0`).
pub fn fog_cutoff_m(s: &Session) -> f32 {
    let vis_m = s.visibility_m();
    if vis_m > 0.0 {
        vis_m * 1.35
    } else {
        f32::INFINITY
    }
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

/// Route-aware `S259_IDS` env parser (DT5):
/// - `fixed == true`: defaults to legacy `"7,5"` when `S259_IDS` is unset (preserves legacy built-in
///   ID selection), or parses the explicit string strictly.
/// - `fixed == false` (`nora`/`tour`): returns `Ok(Vec::new())` when unset, and REJECTS any
///   explicit `S259_IDS` BEFORE `Gpu::open` so fixed IDs are never silently ignored on flight routes.
pub fn parse_ids_env(fixed: bool, raw_env: Option<&str>) -> Result<Vec<usize>, String> {
    if fixed {
        parse_ids(raw_env.unwrap_or("7,5"))
    } else if let Some(raw) = raw_env {
        Err(format!(
            "S259_IDS={raw:?} is only valid for S259_ROUTE=fixed; cannot silently ignore on \
             non-fixed route (unset S259_IDS for nora/tour)"
        ))
    } else {
        Ok(Vec::new())
    }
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
            return Err(format!(
                "invalid period_id {p} in S259_PERIODS={raw:?} (expected 0..=3)"
            ));
        }
        out.push(p);
    }
    Ok(out)
}

fn mat_inv_residual(m: Mat4, m_inv: Mat4) -> f32 {
    let prod = (m * m_inv) - Mat4::IDENTITY;
    prod.to_cols_array()
        .into_iter()
        .map(f32::abs)
        .fold(0.0f32, f32::max)
}

/// Validate a single `S259_PATH` camera row (`duo259.rs::pinned` optics & matrix conditioning):
/// - Column 0 (`row_id`) MUST stay strictly below `TOUR_ID_MIN` (`10000`) to prevent silent
///   `tour258` substitution.
/// - Column 6 (7th column, vertical FOV in degrees) MUST satisfy `0.0 < fov < 180.0`.
/// - The resulting `eye`, `proj`, `vp`, their determinants (finite & non-zero), their inverses,
///   and the numerical conditioning residuals `||proj * proj^-1 - I||_inf < 1e-2` and
///   `||vp * vp^-1 - I||_inf < 1e-2` MUST all pass (rejects `0`, `180`, `-15`, `1e-30`, `1e-20`,
///   and near-180° ill-conditioned angles such as `179.99999`).
pub fn validate_pinned_row(row: &[f32], aspect: f32) -> Result<(), String> {
    if !aspect.is_finite() || aspect <= 0.0 {
        return Err(format!("invalid render aspect {aspect} (expected finite > 0)"));
    }
    if row.len() < 14 {
        return Err(format!("expected >=14 columns in camera row (got {})", row.len()));
    }
    if let Some((col, v)) = row.iter().enumerate().find(|(_, v)| !v.is_finite()) {
        return Err(format!("non-finite float {v:?} at col {col}"));
    }
    let row_id = row[0] as usize;
    if row_id >= TOUR_ID_MIN {
        return Err(format!(
            "PATH/tour258 collision: shot id {row_id} falls in reserved tour258 band (>={TOUR_ID_MIN})"
        ));
    }
    let fov_deg = row[6];
    if !(fov_deg > 0.0 && fov_deg < 180.0) {
        return Err(format!(
            "invalid field of view {fov_deg} for shot id {row_id} (column 7 / idx 6 must satisfy 0 < fov < 180 degrees)"
        ));
    }
    let proj = Mat4::perspective_infinite_reverse_rh(fov_deg.to_radians(), aspect, 0.55);
    let rot = Quat::from_rotation_y(-row[4].to_radians())
        * Quat::from_rotation_x(-row[5].to_radians())
        * Quat::from_rotation_z(row[7].to_radians());
    let control = (8..=13).contains(&row_id);
    let eye = if control {
        Vec3::NEG_Y * 64.0
    } else {
        rot * Vec3::Z * row[11] - rot * Vec3::Y * 0.18
    };
    let vp = proj * Mat4::from_quat(rot.conjugate()) * Mat4::from_translation(-eye);
    let proj_det = proj.determinant();
    let vp_det = vp.determinant();
    let proj_inv = proj.inverse();
    let vp_inv = vp.inverse();
    let proj_err = mat_inv_residual(proj, proj_inv);
    let vp_err = mat_inv_residual(vp, vp_inv);
    let m00 = proj.col(0).x;
    let m11 = proj.col(1).y;
    let focal_ok = (1e-4..=1e4).contains(&m00) && (1e-4..=1e4).contains(&m11);
    if !eye.is_finite()
        || !proj.is_finite()
        || !focal_ok
        || !proj_det.is_finite()
        || proj_det == 0.0
        || !proj_inv.is_finite()
        || !vp.is_finite()
        || !vp_det.is_finite()
        || vp_det == 0.0
        || !vp_inv.is_finite()
        || !proj_err.is_finite()
        || !vp_err.is_finite()
        || proj_err >= 1e-2
        || vp_err >= 1e-2
    {
        return Err(format!(
            "non-finite or ill-conditioned camera projection/VP matrix for shot id {row_id} \
             (fov={fov_deg}, aspect={aspect:.6}, m00={m00:.3e}, m11={m11:.3e}, proj_err={proj_err:.3e}, vp_err={vp_err:.3e})"
        ));
    }
    Ok(())
}

/// Validate all parsed `S259_PATH` rows against the runtime render-target `aspect` BEFORE `Gpu::open`.
pub fn validate_pinned_camera_rows(rows: &[Vec<f32>], aspect: f32) -> Result<(), String> {
    if !aspect.is_finite() || aspect <= 0.0 {
        return Err(format!("invalid render aspect {aspect} (expected finite > 0)"));
    }
    for row in rows {
        validate_pinned_row(row, aspect)?;
    }
    Ok(())
}

/// Validate `S259_WARM` / `S259_N` / `S259_STRIDE` BEFORE `Gpu::open`:
/// - Rejects `stride == 0` in all routes (avoids `.step_by(0)` panic after GPU init).
/// - In `fixed && capture`, `duo259.rs` iterates `(0..warm + steps).step_by(stride)` and saves a
///   PNG ONLY when `i == warm`, so `warm % stride != 0` or `steps == 0` silently produces 0 PNGs.
pub fn validate_fixed_capture_schedule(
    fixed: bool,
    capture: bool,
    warm: usize,
    steps: usize,
    stride: usize,
) -> Result<(), String> {
    if stride == 0 {
        return Err("S259_STRIDE must be >= 1".into());
    }
    if fixed && capture {
        if steps == 0 {
            return Err("S259_N must be >= 1 for fixed capture".into());
        }
        if warm % stride != 0 {
            return Err(format!(
                "fixed capture frame unreachable: S259_WARM={warm} is not a multiple of \
                 S259_STRIDE={stride} (loop (0..{}).step_by({stride}) never visits i=={warm}; \
                 use S259_STRIDE=1 or a divisor of S259_WARM)",
                warm.saturating_add(steps),
            ));
        }
    }
    Ok(())
}

/// Explicit, collision-safe fixed-shot source selector used by `duo259.rs` (DT5):
/// - Guarantees NO silent substitution between `S259_PATH` rows, `tour258` (`10000..=11130`), and
///   D3 (`2010..=2569`).
/// - Explicitly preserves legacy `S259_PATH` default (`1..=107`) and legal built-in ID selection
///   (`PathRow` for `< 10000` with `Mode::Off`, `Tour258` for `10000..=11130` not in `positions`,
///   `D3` for `2010..=2569` with `mode.is_on()` and empty `positions`).
pub fn select_fixed_target(
    mode: Mode,
    id: usize,
    positions: &[Vec<f32>],
) -> Result<FixedTarget, String> {
    let in_path = positions.iter().any(|r| !r.is_empty() && (r[0] as usize) == id);
    if mode.is_on() && ShotSpec::decode(id).is_some() {
        if in_path || !positions.is_empty() {
            return Err(format!(
                "D3/PATH conflict: fixed shot id {id} cannot mix SKY261_D3={} with loaded S259_PATH rows",
                mode.label(),
            ));
        }
        return Ok(FixedTarget::D3);
    }
    if id >= TOUR_ID_MIN {
        if in_path {
            return Err(format!(
                "PATH/tour258 collision: fixed shot id {id} exists in loaded S259_PATH rows AND \
                 falls in reserved tour258 band (>={TOUR_ID_MIN}); refusing silent tour258 substitution"
            ));
        }
        if id > TOUR_ID_MAX {
            return Err(format!(
                "tour258 fixed id {id} out of range {TOUR_ID_MIN}..={TOUR_ID_MAX}"
            ));
        }
        return Ok(FixedTarget::Tour258);
    }
    if mode.is_on() {
        return Err(format!(
            "non-D3 fixed id {id} cannot be combined with SKY261_D3={}",
            mode.label(),
        ));
    }
    if in_path {
        Ok(FixedTarget::PathRow)
    } else {
        Err(format!("missing fixed id {id} in loaded S259_PATH rows"))
    }
}

/// Strict parser for `S259_PATH` camera files (DT3 + DT4 + DT5 hygiene):
/// - Column 0 MUST parse as an unsigned integer (`usize`) `< TOUR_ID_MIN` (`10000`) with exact
///   `f32` round-trip (rejects `3088.5`, `-1`, `NaN`, and `10000+` tour258 collisions!).
/// - Rejects duplicate integer IDs inside the same file.
/// - Requires `>= 14` columns, all finite floats, `0 < fov < 180`, and well-conditioned `proj`/`vp`.
fn parse_path_file(path: &OsStr) -> Result<Vec<Vec<f32>>, String> {
    if path.is_empty() {
        return Err("S259_PATH is set to empty string".into());
    }
    let text = fs::read_to_string(path)
        .map_err(|e| format!("failed to read S259_PATH={}: {e}", path.to_string_lossy()))?;
    let mut rows = Vec::new();
    let mut seen_row_ids = Vec::new();
    for (lineno, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let toks: Vec<&str> = trimmed.split_whitespace().collect();
        if toks.len() < 14 {
            return Err(format!(
                "expected >=14 columns at {}:{} (got {})",
                path.to_string_lossy(),
                lineno + 1,
                toks.len()
            ));
        }
        let row_id = toks[0].parse::<usize>().map_err(|_| {
            format!(
                "invalid integer shot id {:?} at {}:{} (column 0 must be an unsigned integer)",
                toks[0],
                path.to_string_lossy(),
                lineno + 1
            )
        })?;
        if row_id >= TOUR_ID_MIN {
            return Err(format!(
                "PATH/tour258 collision: shot id {row_id} in S259_PATH={} at line {} falls in \
                 reserved tour258 band (>={TOUR_ID_MIN}); custom path tables must use ids < {TOUR_ID_MIN}",
                path.to_string_lossy(),
                lineno + 1
            ));
        }
        let row_id_f32 = row_id as f32;
        if !row_id_f32.is_finite() || (row_id_f32 as usize) != row_id {
            return Err(format!(
                "shot id {row_id} at {}:{} cannot be represented exactly in f32",
                path.to_string_lossy(),
                lineno + 1
            ));
        }
        if seen_row_ids.contains(&row_id) {
            return Err(format!(
                "duplicate shot id {row_id} in S259_PATH={} at line {}",
                path.to_string_lossy(),
                lineno + 1
            ));
        }
        seen_row_ids.push(row_id);

        let mut vals = Vec::with_capacity(toks.len());
        vals.push(row_id_f32);
        for (col, tok) in toks.iter().enumerate().skip(1) {
            let v = tok.parse::<f32>().map_err(|_| {
                format!(
                    "malformed float {tok:?} at {}:{} col {}",
                    path.to_string_lossy(),
                    lineno + 1,
                    col
                )
            })?;
            if !v.is_finite() {
                return Err(format!(
                    "non-finite float {tok:?} at {}:{} col {}",
                    path.to_string_lossy(),
                    lineno + 1,
                    col
                ));
            }
            vals.push(v);
        }
        validate_pinned_row(&vals, DEV_INTERNAL_ASPECT).map_err(|e| {
            format!("{} at {}:{}", e, path.to_string_lossy(), lineno + 1)
        })?;
        rows.push(vals);
    }
    if rows.is_empty() {
        return Err(format!(
            "S259_PATH={} has no camera rows",
            path.to_string_lossy()
        ));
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

/// Shared pre-GPU validation for ALL `fixed` runs (`Mode::Off` AND `Mode::is_on()`):
/// - Rejects empty/out-of-range/duplicate `period_id`s.
/// - Rejects empty or duplicate `id`s (covers path IDs, D3 IDs, and `tour258` IDs `>= 10000`).
/// - Bounds `tour258` IDs to `10000..=11130` (`0.0..=113.0 s`, matching `devroute/tour258.rs`).
fn validate_common_fixed(periods: &[usize], ids: &[usize]) -> Result<[bool; 4], String> {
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

    let mut seen_ids = Vec::with_capacity(ids.len());
    for &id in ids {
        if seen_ids.contains(&id) {
            return Err(format!("duplicate fixed shot id {id} in S259_IDS={ids:?}"));
        }
        seen_ids.push(id);
        if id >= TOUR_ID_MIN && id > TOUR_ID_MAX {
            return Err(format!(
                "tour258 fixed id {id} out of range {TOUR_ID_MIN}..={TOUR_ID_MAX} \
                 (t={:.1}s exceeds tour258::DURATION=113.0s)",
                (id - TOUR_ID_MIN) as f32 / 10.0,
            ));
        }
    }
    Ok(seen_periods)
}

/// Pre-GPU plan validation (called by `resolve_fixed_inputs` BEFORE `Gpu::open`).
/// On `!fixed` (`nora`/`tour`), rejects both active `SKY261_D3` and non-empty `ids`.
pub fn validate_fixed_plan(
    mode: Mode,
    fixed: bool,
    periods: &[usize],
    ids: &[usize],
) -> Result<(), String> {
    if !fixed {
        if mode.is_on() {
            return Err(format!(
                "SKY261_D3={} requires S259_ROUTE=fixed; cannot silently ignore D3 preset on \
                 non-fixed route (unset SKY261_D3 or set 0/off for nora/tour)",
                mode.label(),
            ));
        }
        if !ids.is_empty() {
            return Err(format!(
                "S259_IDS={ids:?} is only valid for S259_ROUTE=fixed; cannot silently ignore on \
                 non-fixed route (unset S259_IDS for nora/tour)"
            ));
        }
        return Ok(());
    }
    let seen_periods = validate_common_fixed(periods, ids)?;
    if !mode.is_on() {
        return Ok(());
    }

    for &id in ids {
        if id >= TOUR_ID_MIN {
            continue; // tour258 fixed timestamp shot (already bounded & deduplicated above)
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
/// Enforces:
/// - `!fixed` (`nora`/`tour`):
///     - REJECTS `mode.is_on()`, non-empty `ids`, OR `path_env.is_some()` BEFORE `Gpu::open`
///       (never silently ignores `SKY261_D3`, `S259_IDS`, or `S259_PATH` on non-fixed routes).
///     - Returns `Ok(Vec::new())` when `Mode::Off && ids.is_empty() && path_env.is_none()`.
/// - `fixed && mode.is_on()`:
///     1. REJECTS any explicit `S259_PATH` in the environment (listing exact colliding IDs if present
///        in the path file, e.g. all 29 D2 R2 IDs `2081..=2099, 2190..=2199`).
///     2. Validates all `periods` and `ids` via `validate_fixed_plan`.
///     3. Returns `Ok(Vec::new())`.
/// - `fixed && !mode.is_on()` (`Mode::Off`):
///     1. Runs `validate_common_fixed` (no duplicate periods/IDs, `tour258` in `10000..=11130`).
///     2. Preserves legacy default `S259_PATH` (`inputs/path.txt`, IDs `1..=107`) and legal built-in
///        ID selection (`PathRow` for `< 10000`, `Tour258` for `10000..=11130`).
///     3. Rejects any `S259_PATH` row with `row_id >= 10000` (`PATH/tour258 collision`, e.g.
///        `review/DT5/tour-collision.txt`), invalid FOV, ill-conditioned matrix, or missing `<10000` ID.
///     4. Verifies every requested `id` through `select_fixed_target` BEFORE `Gpu::open`.
pub fn resolve_fixed_inputs(
    mode: Mode,
    fixed: bool,
    periods: &[usize],
    ids: &[usize],
    path_env: Option<&OsStr>,
) -> Result<Vec<Vec<f32>>, String> {
    if !fixed {
        if mode.is_on() {
            return Err(format!(
                "SKY261_D3={} requires S259_ROUTE=fixed; cannot silently ignore D3 preset on \
                 non-fixed route (unset SKY261_D3 or set 0/off for nora/tour)",
                mode.label(),
            ));
        }
        if !ids.is_empty() {
            return Err(format!(
                "S259_IDS={ids:?} is only valid for S259_ROUTE=fixed; cannot silently ignore on \
                 non-fixed route (unset S259_IDS for nora/tour)"
            ));
        }
        if let Some(path) = path_env {
            return Err(format!(
                "S259_PATH={} is only valid for S259_ROUTE=fixed; cannot silently ignore on \
                 non-fixed route (unset S259_PATH for nora/tour)",
                path.to_string_lossy(),
            ));
        }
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
        for &id in ids {
            select_fixed_target(mode, id, &[])?;
        }
        return Ok(Vec::new());
    }

    // Mode::Off in fixed route: unified pre-GPU checks + strict path parsing + missing-row protection.
    validate_common_fixed(periods, ids)?;
    let needs_rows = ids.iter().any(|&id| id < TOUR_ID_MIN);
    let path = match path_env {
        Some(p) => p,
        None if !needs_rows => {
            for &id in ids {
                select_fixed_target(mode, id, &[])?;
            }
            return Ok(Vec::new());
        }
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
        if id < TOUR_ID_MIN && !positions.iter().any(|row| row[0] as usize == id) {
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
    for &id in ids {
        select_fixed_target(mode, id, &positions)?;
    }
    Ok(positions)
}

/// Filter `ids` for `period_id` BEFORE `FlightRenderer::new()` (unchanged semantics from R2–R5).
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

/// Exact viewpoint & Arc07 session reconstruction (preserves caller `s.visibility` and `s.weather`;
/// bit-for-bit identical to R2–R5 for `VIS=0`, and preserves `VIS=1/2/3` fog boundaries cleanly).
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
    let saved_visibility = s.visibility;
    let saved_weather = s.weather;
    if saved_visibility > 3 {
        return Err(format!(
            "invalid session visibility {saved_visibility} (expected 0..=3)"
        ));
    }
    if saved_weather > 2 {
        return Err(format!(
            "invalid session weather {saved_weather} (expected 0..=2)"
        ));
    }
    let aspect = match mode {
        Mode::Off => unreachable!(),
        Mode::ExactDevAspect => caller_aspect,
        Mode::ExactHistoricalAspect => HISTORICAL_ASPECT,
    };
    if !aspect.is_finite() || aspect <= 0.0 {
        return Err(format!("invalid render aspect {aspect} (expected finite > 0)"));
    }

    *s = Session::new(10, true);
    s.rays = true;
    s.visibility = saved_visibility;
    if saved_weather != 0 {
        s.set_weather(saved_weather);
    }
    assert!(s.live && !s.is_quad() && !s.is_arc49());
    assert_eq!(s.visibility, saved_visibility);
    assert_eq!(s.weather, saved_weather);

    fly_scripted(s, spec.leg, spec.t_raw());
    assert_eq!(s.visibility, saved_visibility);
    assert_eq!(s.weather, saved_weather);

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
    assert!(cam.0.is_finite() && cam.1.is_finite() && cam.1.inverse().is_finite());

    Ok((spec, sample, cam))
}

/// Single-line per-shot trigger & mode provenance log (emitted once per shot, zero frame-loop cost).
/// Recovers `proj_m00`/`proj_m11` directly from `cam.1`, asserts finiteness & invertibility of
/// both `cam.1` and the recovered projection matrix, and reports `vis`, `vis_m`, and `cutoff_m`.
pub fn provenance_line(
    mode: Mode,
    spec: ShotSpec,
    s: &Session,
    sample: Sample,
    cam: (Vec3, Mat4),
    caller_aspect: f32,
) -> String {
    let aspect = match mode {
        Mode::Off | Mode::ExactDevAspect => caller_aspect,
        Mode::ExactHistoricalAspect => HISTORICAL_ASPECT,
    };
    assert!(
        cam.0.is_finite() && cam.1.is_finite() && cam.1.inverse().is_finite(),
        "D3 non-finite or singular VP matrix for id {}",
        spec.dev_id,
    );
    let view = Mat4::look_at_rh(cam.0, Vec3::ZERO, Vec3::Y);
    let actual_proj_mat = cam.1 * view.inverse();
    assert!(
        actual_proj_mat.is_finite() && actual_proj_mat.inverse().is_finite(),
        "D3 non-finite or singular projection matrix for id {}",
        spec.dev_id,
    );
    let actual_proj = actual_proj_mat.to_cols_array();
    let expected_proj =
        Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55).to_cols_array();
    assert!(
        (actual_proj[0] - expected_proj[0]).abs() < 1e-4
            && (actual_proj[5] - expected_proj[5]).abs() < 1e-4,
        "D3 projection mismatch for id {}: actual=({},{}) expected=({},{})",
        spec.dev_id,
        actual_proj[0],
        actual_proj[5],
        expected_proj[0],
        expected_proj[5],
    );
    let vp_cols = cam.1.to_cols_array();
    let abs_eye = sample.p + cam.0;
    let vis_m = s.visibility_m();
    let cutoff = fog_cutoff_m(s);
    let cutoff_str = if cutoff.is_finite() {
        format!("{cutoff:.0}")
    } else {
        "inf".to_string()
    };
    format!(
        "D3 active source=d3_route mode={} aspect={aspect:.6} period={}({}) id={} hist={:02} \
         leg={}({}) k={} tick={} sample_t={:.6} aircraft={} rays={} weather={} vis={} \
         vis_m={vis_m:.0} cutoff_m={cutoff_str} eye=({:.3},{:.3},{:.3}) \
         proj_m00={:.6} proj_m11={:.6} vp00={:.6} vp11={:.6} history={}",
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
        actual_proj[0],
        actual_proj[5],
        vp_cols[0],
        vp_cols[5],
        s.frames.len(),
    )
}
