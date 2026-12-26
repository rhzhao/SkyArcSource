//! D3 R2: Exact Dev viewpoint reconstruction for historical 181-T (pics181) and 174-G (pic) shots.
//!
//! R2 fixes per DT review:
//! 1. Pre-renderer validation (`validate_fixed_plan`) BEFORE `FlightRenderer::new()`:
//!    - Verifies every D3 shot's required `ShotSpec.period` is present in `S259_PERIODS`
//!      (prevents e.g. `2060` [Day] from silently missing Day under default `S259_PERIODS="1,2"`).
//!    - Rejects duplicate D3 IDs, duplicate periods, out-of-range periods, and invalid IDs in
//!      the reserved D3 band `2000..=2999`.
//! 2. Per-period pairing (`ids_for_period`) BEFORE `FlightRenderer::new()`:
//!    - Pairs each D3 shot strictly to its own `spec.period == period_id` (eliminates 3x
//!      cross-period duplication on `2060/2200/2340` and skips empty periods before renderer build).
//! 3. Defense-in-depth (`reconstruct_for_period`):
//!    - Takes `period_id`, asserts `spec.period == period_id` (never discards `spec`).
//! 4. Fixed-route & `S259_PATH` contract (`needs_path_file`):
//!    - Active only when `S259_ROUTE=fixed` and `SKY261_D3` is enabled.
//!    - `S259_PATH` is NOT required when all `S259_IDS` are handled by D3 (or `>= 10000` tour258);
//!      required only when legacy `path.txt` IDs are present or `SKY261_D3` is off.
//! 5. Exact `Session::scripted()` dynamics parity:
//!    - Drives `Session::new(10, true)` via `s.scripted(ticks, ...)` identically to
//!      `apple/route.rs :: fly()` and `D1/legacy_apply.py`, preserving the 301-frame history,
//!      `mist`, `cloud_drift`, throttle, retracted gear, and Arc07 invariants.
//!
//! Default OFF (`SKY261_D3` unset/0). Mac Dev `#[cfg(all(test, feature = "dev", target_os = "macos"))]` only.

use crate::session::{Sample, Session};
use glam::{Mat4, Quat, Vec3};
use std::f32::consts::TAU;

/// Aspect ratio used by historical iPhone Duo A1 captures (`[2853, 2007]` output, `[1536, 1081]` internal).
pub const HISTORICAL_ASPECT: f32 = 2853.0 / 2007.0;
/// Dev 259 offscreen internal aspect ratio (`[1536, 1081]`).
pub const DEV_INTERNAL_ASPECT: f32 = 1536.0 / 1081.0;

/// Reserved D3 ID band (`2000..=2999`), disjoint from Duo259 `path.txt` (`1..=107`) and `tour258` (`>= 10000`).
/// Valid encoded IDs: `2000 + hist_shot * 10 + pose_k` (`2010..=2569`).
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
    pub fn from_env() -> Self {
        match std::env::var("SKY261_D3").ok().as_deref() {
            Some("1") | Some("dev") => Self::ExactDevAspect,
            Some("2") | Some("hist") | Some("hist_aspect") | Some("exact") => {
                Self::ExactHistoricalAspect
            }
            _ => Self::Off,
        }
    }
    pub fn is_on(self) -> bool {
        self != Self::Off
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

/// Exact mirror of `graphics/src/apple/route.rs :: at(leg, t)`.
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
    /// Exact mirror of `graphics/src/apple/route.rs :: Pose::camera(aspect)`.
    pub fn camera(self, aspect: f32) -> (Vec3, Mat4) {
        let rot = Quat::from_rotation_y(-self.yaw.to_radians())
            * Quat::from_rotation_x(-self.pitch.to_radians());
        let eye = rot * Vec3::Z * 36.0;
        let proj = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55);
        (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
    }
}

/// Exact mirror of `graphics/src/apple/route.rs :: fly(s, i, t)` using `Session::scripted`.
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

/// Priority historical shots from 181-T (`pics181`) and 174-G (`pic`).
pub const PRIORITY_DEV_IDS: [usize; 13] = [
    2060, 2061, // 06 (Day,     Leg 5 低密度住宅, k=0,1) - 181-T & 174-G
    2070, 2071, // 07 (Day,     Leg 6 高楼商业区, k=0,1) - 181-T & 174-G
    2200, 2201, // 20 (Dusk,    Leg 5 低密度住宅, k=0,1) - 181-T
    2210, 2211, // 21 (Dusk,    Leg 6 高楼商业区, k=0,1) - 181-T & 174-G
    2340, 2341, // 34 (Sunset*, Leg 5 低密度住宅, k=0,1) - 181-T
    2350, 2351, // 35 (Sunset*, Leg 6 高楼商业区, k=0,1) - 181-T & 174-G
    2410,       // 41 (Sunset*, Leg 12 高楼与住宅远景, k=0) - 174-G
];

pub fn in_d3_band(id: usize) -> bool {
    (ID_BAND_START..=ID_BAND_END).contains(&id)
}

pub fn handles_id(mode: Mode, id: usize) -> bool {
    mode.is_on() && ShotSpec::decode(id).is_some()
}

/// Whether `duo259.rs` must read `S259_PATH` in `fixed` mode.
/// - When `SKY261_D3` is OFF: always `true` (100% original Dev 259 behavior).
/// - When `SKY261_D3` is ON: `true` only if any requested `id` is a legacy `path.txt` ID
///   (`< 10000` and outside the D3 band). Pure D3 runs do NOT require `S259_PATH`.
pub fn needs_path_file(mode: Mode, ids: &[usize]) -> bool {
    if !mode.is_on() {
        return true;
    }
    ids.iter().any(|&id| id < 10000 && !in_d3_band(id))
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

    /// True when historical period 2 (direct sun +4.73°, intensity=0.12) differs from Dev 259 Twilight (-2.1°, intensity=0).
    pub fn has_period2_lighting_shift(self) -> bool {
        self.period == 2
    }
}

/// Pre-renderer plan validation. Must be called BEFORE `FlightRenderer::new()`.
///
/// Guarantees:
/// - No-op (`Ok(())`) when `mode == Mode::Off` or `!fixed` (`nora`/`tour` unaffected).
/// - Rejects any invalid period (`>= 4`) or duplicate period in `S259_PERIODS`.
/// - Rejects any invalid ID inside the reserved D3 band `2000..=2999`.
/// - Rejects duplicate D3 IDs in `S259_IDS`.
/// - Rejects any D3 shot whose `spec.period` is MISSING from `S259_PERIODS`
///   (e.g. `2060` [Day=0] under default `S259_PERIODS="1,2"` fails immediately!).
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
        if !in_d3_band(id) {
            continue;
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

/// Filter `ids` for `period_id` BEFORE `FlightRenderer::new()`:
/// - When `mode == Mode::Off`: returns `ids` unchanged.
/// - When `mode != Mode::Off`: keeps non-D3 IDs in every period (legacy Dev 259 behavior),
///   and keeps each D3 ID ONLY in its own `spec.period == period_id` (zero duplicates, zero wrong-period renders).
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

/// Exact viewpoint & Arc07 session reconstruction for historical 181-T / 174-G shots on Mac Dev.
///
/// Defense-in-depth: verifies `mode.is_on()`, `ShotSpec::decode(dev_id)`, AND `spec.period == period_id`.
/// Never discards `spec` and never renders a shot under a mismatched period.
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

    // Fresh Arc07 live session matching `trial.rs`: `Session::new(10, true)` + `route::fly(s, leg, t)`
    *s = Session::new(10, true);
    s.rays = true;
    assert!(s.live && !s.is_quad() && !s.is_arc49());

    fly_scripted(s, spec.leg, spec.t_raw());
    let sample = s.sample();
    let cam = route_at(spec.leg, spec.t_raw()).camera(aspect);

    // Verify exact 120 Hz quantized pose & 36 m camera invariants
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
