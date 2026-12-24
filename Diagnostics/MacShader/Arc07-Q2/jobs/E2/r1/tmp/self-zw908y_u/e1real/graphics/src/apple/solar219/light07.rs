//! 07 C02 light semantics v9 (R02 R9). Pure, std only, no GPU. NOT compiled or run in R3-R9
//! (static rounds): every test below is written, none executed.
//! v9 (additive only): `site_open` / `site_d` / `site_light`, host mirrors of the one MSL
//! site entry (`l07_origin`, `l07_site_open`, `l07_site_d`, `l07_site_light`).
//! v8 (additive only): `gate_o_ok` host mirror of `l07_gate_o` (origin precision domain).
//! v7 (additive only): Reject::BlocksUnknown.
//! Shared boundary set for S1 S2 S3 S4 S5 S6 P1. Mirror of light07.metal v6.
//! v6 (additive only): `direct_a` / `direct_fast` shared direct-term functions for M2,
//! `gate_ok` host mirror of the combined fragment gate `l07_gate`.
//! v5 (additive only): view-distance gate `view_ok_dist`, per-pass `PassKind`/`pass_ok`,
//! low-cost shared day/dusk return `town_factor` (keeps the 966-1150 nearest band and the
//! 2250-3250 view band on the original smoothstep), Reject::{PeriodMismatch, LowSun,
//! SunChanging} for the pre-ticket check in admit07.rs.
//! v3 froze the R2 names/signatures (S1 S2 S3 S6 use them) and added:
//! depth_ok / hi_ok / lo_class (strict |x|<65536, bad lo -> AMBIG), scene-first routing
//! (blocks before table, N07-R2-07), route_scene (moving lights + per-pass coherence).
//! v4 (signatures unchanged, verdicts tightened): normal-positive bit gates for sun.y /
//! sun.w and below-horizon -> None (N07-R3-02); fine-cell lo = -inf always falls back and
//! known-empty only from the EMPTY pair or coarse state metadata (N07-R3-03); one
//! orthonormality tolerance and the signed-zero / zero-pair convention (N07-R3-06);
//! zero-weight multiply gate semantics (JM-R3-01).
//! Certificates only choose the hit distance fed into the byte-identical original
//! town_sun() return expression. Any doubt -> original city_query (or HoldPrevious).
//! C02 issues no tickets and owns no epoch counter: snapshot/epoch come from S6.
#![allow(dead_code)]

pub const ORIGIN_LIFT: f32 = 0.12;
pub const T_MIN: f32 = 0.58;
pub const LIMIT: f32 = 1150.0;
pub const FADE_NEAR: f32 = 0.84 * 1150.0;
pub const VIEW_FADE: (f32, f32) = (2250.0, 3250.0);
pub const OCCLUSION: f32 = 0.94;
pub const LIT_MARGIN: f32 = 0.49;
pub const DARK_NEAR: f32 = 0.67;
pub const DARK_FAR: f32 = 965.85;
/// NearOnly: allMin > z + NEAR_FREE proves no hit with t <= FADE_NEAR (+0.15 m margin).
pub const NEAR_FREE: f32 = 966.15;
pub const PAD: f64 = 0.050;
pub const DOMAIN: f32 = 32768.0;
pub const DIR_UNIT_EPS: f32 = 4e-6;
pub const Z_LIMIT: f32 = 65536.0;
pub const Z_LIMIT_BITS: u32 = 0x4780_0000; // 65536.0f
pub const DOMAIN_BITS: u32 = 0x4700_0000; // 32768.0f
pub const EXP_MASK: u32 = 0x7f80_0000;
pub const ABS_MASK: u32 = 0x7fff_ffff;
pub const RT_ON: f32 = 0.5;
/// v4: one orthonormality tolerance for every view/projection check (P1 S1 S6), equal
/// to DIR_UNIT_EPS which S1's PAD error budget is derived from.
pub const ORTHO_EPS: f32 = 4e-6;
/// Smallest positive normal f32, as bits.
pub const NORMAL_MIN_BITS: u32 = 0x0080_0000;
/// 0.5f as bits (day selector, RT gate).
pub const HALF_BITS: u32 = 0x3f00_0000;
/// Hit distance substituted for DARK: any value <= FADE_NEAR gives the original result.
pub const DARK_D: f32 = T_MIN;
pub const UNKNOWN: [f32; 2] = [f32::INFINITY, f32::NEG_INFINITY];
pub const EMPTY: [f32; 2] = [-100000.0, -100000.0];

#[repr(i32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cert {
    Outside = -1,
    Ambig = 0,
    Lit = 1,
    Dark = 2,
    /// Only one nearest-hit query (nativeHit); its distance equals the original's.
    NearOnly = 3,
}

/// Bad-number / rejection taxonomy. Every variant except NoProof is a rejection; none
/// can ever yield Lit, Dark or NearOnly.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reject {
    RtOff,
    NoDirectSun,
    SunNonFinite,
    SunNotUnit,
    SunBelowHorizon,
    ZeroSnapshot,
    ZeroEpoch,
    KeyMismatch,
    GenMismatch,
    BlocksStale,
    BindingUnchecked,
    OriginNonFinite,
    OriginOutOfDomain,
    ZOutOfRange,
    CellOutside,
    HiNonFinite,
    RangeInverted,
    NoProof,
    // v3 additions (append-only)
    LoBad,
    SceneStale,
    LightsStale,
    PassSplit,
    // v4 additions (append-only)
    SunSubnormal,
    ViewNotOrthonormal,
    ZeroPair,
    CoarseMeta,
    // v5 additions (append-only)
    PeriodMismatch,
    LowSun,
    SunChanging,
    ViewDistance,
    // v7 additions (append-only)
    /// No blocks direction record supplied: never assumed same-generation (R7).
    BlocksUnknown,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route {
    Table,
    Original,
    HoldPrevious,
}

// ---------- bit-level edge tests (fast-math safe) ----------

/// Not Inf/NaN, decided on bits only.
#[inline]
pub fn fin(x: f32) -> bool {
    x.to_bits() & EXP_MASK != EXP_MASK
}
/// |z| < 65536 and finite, decided on bits only.
#[inline]
pub fn zok(z: f32) -> bool {
    z.to_bits() & ABS_MASK < Z_LIMIT_BITS
}
/// |x| < 32768 and finite, decided on bits only.
#[inline]
pub fn in_domain(x: f32) -> bool {
    x.to_bits() & ABS_MASK < DOMAIN_BITS
}

/// v3: a depth is any finite value with |x| < 65536 (strict), decided on bits.
/// Same predicate for z, hi, lo and allMin (decision R2: strict < 65536 everywhere).
#[inline]
pub fn depth_ok(x: f32) -> bool {
    x.to_bits() & ABS_MASK < Z_LIMIT_BITS
}
/// hi is usable iff it is bit-exact EMPTY or a depth.
#[inline]
pub fn hi_ok(hi: f32) -> bool {
    hi.to_bits() == EMPTY[0].to_bits() || depth_ok(hi)
}

/// v4: positive, normal, finite (rejects ±0, subnormal, negative, Inf, NaN). Bits only.
#[inline]
pub fn normal_pos(x: f32) -> bool {
    let b = x.to_bits();
    b >= NORMAL_MIN_BITS && b < EXP_MASK
}
/// v4: a direction component is ±0 or a normal finite value (subnormals rejected: FTZ).
#[inline]
pub fn comp_ok(x: f32) -> bool {
    let a = x.to_bits() & ABS_MASK;
    a == 0 || (a >= NORMAL_MIN_BITS && a < EXP_MASK)
}
/// v4: both components ±0 = zero-fill poison (S3/S4 convention). Single ±0 depths are legal.
#[inline]
pub fn zero_pair(hi: f32, lo: f32) -> bool {
    (hi.to_bits() | lo.to_bits()) & ABS_MASK == 0
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LoClass {
    /// v4: bit-exact EMPTY only: no full-cover proof, only LIT possible.
    NoProof,
    /// a depth: LIT or DARK possible, must satisfy lo <= hi.
    Proof,
    /// -inf (failed lower bound, N07-R3-03), NaN, +inf, or |lo| >= 65536 that is not
    /// EMPTY: whole cell AMBIG. -inf is meaningful only in coarse state metadata.
    Bad,
}
#[inline]
pub fn lo_class(lo: f32) -> LoClass {
    if lo.to_bits() == EMPTY[1].to_bits() {
        LoClass::NoProof
    } else if depth_ok(lo) {
        LoClass::Proof
    } else {
        LoClass::Bad
    }
}

/// Fine-cell / generic three-state test, identical to P1 `classify` and S4 `s4_fine07`.
/// Float comparisons run only on operands already proven finite.
#[inline]
pub fn classify(range: [f32; 2], z: f32) -> Cert {
    classify_why(range, z).unwrap_or(Cert::Ambig)
}

fn classify_why(range: [f32; 2], z: f32) -> Result<Cert, Reject> {
    let [hi, lo] = range;
    if !depth_ok(z) {
        return Err(Reject::ZOutOfRange);
    }
    // known-empty only as the exact EMPTY pair
    if hi.to_bits() == EMPTY[0].to_bits() {
        return if lo.to_bits() == EMPTY[1].to_bits() {
            if hi < z + LIT_MARGIN {
                Ok(Cert::Lit)
            } else {
                Err(Reject::NoProof)
            }
        } else {
            Err(Reject::RangeInverted)
        };
    }
    if !depth_ok(hi) {
        return Err(Reject::HiNonFinite);
    }
    if zero_pair(hi, lo) {
        return Err(Reject::ZeroPair);
    }
    let proof = match lo_class(lo) {
        LoClass::Bad => return Err(Reject::LoBad),
        LoClass::NoProof => false,
        LoClass::Proof => true,
    };
    if proof && !(lo <= hi) {
        return Err(Reject::RangeInverted);
    }
    if hi < z + LIT_MARGIN {
        return Ok(Cert::Lit);
    }
    if proof && lo > z + DARK_NEAR && hi < z + DARK_FAR {
        return Ok(Cert::Dark);
    }
    Err(Reject::NoProof)
}

/// P1 coarse seal state (low 2 bits). Only here may -inf be read as "no cover proof",
/// and known-empty is accepted only from the Empty state metadata.
#[repr(u32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CoarseState {
    Unknown = 0,
    Empty = 1,
    Upper = 2,
    Cover = 3,
}
impl CoarseState {
    pub fn from_bits(s: u32) -> CoarseState {
        match s {
            1 => CoarseState::Empty,
            2 => CoarseState::Upper,
            3 => CoarseState::Cover,
            _ => CoarseState::Unknown,
        }
    }
}

/// Coarse entry test driven by independent state metadata (N07-R3-03).
pub fn classify_coarse(state: u32, hi: f32, lo: f32, z: f32) -> Cert {
    classify_coarse_why(state, hi, lo, z).unwrap_or(Cert::Ambig)
}
pub fn classify_coarse_why(state: u32, hi: f32, lo: f32, z: f32) -> Result<Cert, Reject> {
    if !depth_ok(z) {
        return Err(Reject::ZOutOfRange);
    }
    let (hb, lb) = (hi.to_bits(), lo.to_bits());
    match CoarseState::from_bits(state) {
        CoarseState::Unknown => Err(Reject::NoProof),
        CoarseState::Empty => {
            if hb == EMPTY[0].to_bits() && lb == EMPTY[1].to_bits() && hi < z + LIT_MARGIN {
                Ok(Cert::Lit)
            } else {
                Err(Reject::CoarseMeta)
            }
        }
        CoarseState::Upper => {
            if !depth_ok(hi) || lb != f32::NEG_INFINITY.to_bits() {
                return Err(Reject::CoarseMeta); // includes the partial (+inf, -inf) entry
            }
            if hi < z + LIT_MARGIN {
                Ok(Cert::Lit)
            } else {
                Err(Reject::NoProof)
            }
        }
        CoarseState::Cover => {
            if !depth_ok(hi) || !depth_ok(lo) {
                return Err(Reject::CoarseMeta);
            }
            classify_why([hi, lo], z)
        }
    }
}

/// v4: the view (s, u, v) handed to any table builder or checker is orthonormal within
/// ORTHO_EPS on all six products, computed in f64 from the f32 components.
pub fn view_ok(s: [f32; 3], u: [f32; 3], v: [f32; 3]) -> Result<(), Reject> {
    if !s.iter().chain(u.iter()).chain(v.iter()).all(|x| comp_ok(*x)) {
        return Err(Reject::SunNonFinite);
    }
    let d = |a: [f32; 3], b: [f32; 3]| {
        f64::from(a[0]) * f64::from(b[0]) + f64::from(a[1]) * f64::from(b[1]) + f64::from(a[2]) * f64::from(b[2])
    };
    let e = f64::from(ORTHO_EPS);
    let unit = [d(s, s), d(u, u), d(v, v)].iter().all(|n| (n - 1.0).abs() <= e);
    let ortho = [d(u, v), d(u, s), d(v, s)].iter().all(|p| p.abs() <= e);
    if unit && ortho {
        Ok(())
    } else {
        Err(Reject::ViewNotOrthonormal)
    }
}

/// v4 (JM-R3-01): a call site `w * town_sun(..)` may skip town_sun only when w is exactly
/// ±0 (not subnormal). The multiply must be kept with 1.0 substituted: w*1.0 == w
/// bit-exactly (sign included) and equals w*town_sun because town_sun is in [0.06, 1].
#[inline]
pub fn zero_weight_ok(w: f32) -> bool {
    w.to_bits() & ABS_MASK == 0
}

/// NearOnly needs a COMPLETE lower bound over every caster in the column (allMin).
#[inline]
pub fn near_only(all_min: f32, z: f32) -> bool {
    depth_ok(z) && depth_ok(all_min) && all_min > z + NEAR_FREE
}

/// Lit -> Dark -> NearOnly. The three are mutually exclusive: allMin <= lo <= hi, so
/// NearOnly (allMin > z+966.15) contradicts Lit (hi < z+0.49) and Dark (hi < z+965.85).
pub fn classify_ext(range: [f32; 2], all_min: Option<f32>, z: f32) -> Cert {
    match classify_why(range, z) {
        Ok(c) => c,
        Err(Reject::NoProof) => match all_min {
            // allMin must not exceed hi (it is a lower bound of the same casters);
            // classify_why returned NoProof, so hi_ok(hi) holds and the compare is finite.
            Some(m) if near_only(m, z) && m <= range[0] => Cert::NearOnly,
            _ => Cert::Ambig,
        },
        Err(_) => Cert::Ambig,
    }
}

// ---------- light, generation, routing ----------

/// Mirrors city_query's `optics.x < 0.5 -> miss`, made strictly conservative:
/// certify only when optics.x > 0.5 (0.5 and NaN take the original path).
#[inline]
pub fn rt_gate(optics_x: f32) -> bool {
    fin(optics_x) && optics_x > RT_ON
}
/// Mirrors no_direct_sun (sun.w <= 0). Night/twilight never certify.
/// v4: positive normal finite on bits (subnormal w, which FTZ may flush, is rejected).
#[inline]
pub fn sun_gate(sun_w: f32) -> bool {
    normal_pos(sun_w)
}
/// v4: components ±0 or normal finite, and s.y positive normal (above the horizon).
/// Check before reading s.y for the day/dusk pick.
#[inline]
pub fn sun_ok(s: [f32; 3]) -> bool {
    s.iter().all(|x| comp_ok(*x)) && normal_pos(s[1])
}
/// Day profile selector of the shader (`ray.y > 0.5`), integer compare on a vector that
/// passed `sun_ok`. Below/at the horizon or subnormal -> None (never "dusk").
#[inline]
pub fn day_of(s: [f32; 3]) -> Option<bool> {
    if sun_ok(s) {
        Some(s[1].to_bits() > HALF_BITS)
    } else {
        None
    }
}

#[inline]
fn bits(v: [f32; 3]) -> [u32; 3] {
    [v[0].to_bits(), v[1].to_bits(), v[2].to_bits()]
}

/// Build-side guard on the light direction.
/// v4 order: non-finite -> subnormal -> horizon (sun.y positive normal) -> unit length.
pub fn guard_build(sun: [f32; 3]) -> Result<(), Reject> {
    if !sun.iter().all(|x| fin(*x)) {
        return Err(Reject::SunNonFinite);
    }
    if !sun.iter().all(|x| comp_ok(*x)) {
        return Err(Reject::SunSubnormal);
    }
    if !normal_pos(sun[1]) {
        return Err(Reject::SunBelowHorizon); // ±0 or negative (subnormals caught above)
    }
    let n2 = (sun[0] as f64).powi(2) + (sun[1] as f64).powi(2) + (sun[2] as f64).powi(2);
    if ((n2 - 1.0).abs() as f32) > DIR_UNIT_EPS {
        return Err(Reject::SunNotUnit);
    }
    Ok(())
}

/// Identity of the light and S6 ticket a table was built for. C02 never increments.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LightKey {
    pub sun: [u32; 3],
    pub snapshot: u32,
    pub epoch: u32,
}

impl LightKey {
    /// `snapshot`/`epoch` must be the S6 ticket's pair (plan.layout_ticket()).
    pub fn of(sun: [f32; 3], snapshot: u32, epoch: u32) -> Result<Self, Reject> {
        guard_build(sun)?;
        if snapshot == 0 {
            return Err(Reject::ZeroSnapshot);
        }
        if epoch == 0 {
            return Err(Reject::ZeroEpoch);
        }
        Ok(Self {
            sun: bits(sun),
            snapshot,
            epoch,
        })
    }
}

/// Per-frame facts, each recorded independently by its owner (never read back from
/// the table). `publisher` = C05 Publisher::frame() Gen (seven parts, same base).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FrameGen {
    pub sun: [f32; 3],
    pub sun_w: f32,
    pub optics_x: f32,
    pub publisher: u32,
    pub accel: u32,
    pub blocks: u32,
    pub dir_snapshot: u32,
    pub dir_epoch: u32,
    pub ticket_snapshot: u32,
    pub ticket_epoch: u32,
    /// S6 tracker.checked_binding(..) returned Some for the bound DIR/POOL pair.
    pub binding_ok: bool,
}

/// v3 order (N07-R2-07): scene coherence FIRST, before sun/RT gates and before any
/// table/ticket check, so a stale `blocks` is never masked by "no table yet".
fn scene_why(f: &FrameGen) -> Result<(), (Route, Reject)> {
    let hold = Route::HoldPrevious;
    if f.publisher == 0 || f.accel == 0 {
        return Err((hold, Reject::SceneStale));
    }
    // Stale (or unbuilt) street-height limits make even the original early-out wrong
    // (N07-13): keep the previous complete frame instead of presenting a leak as "A".
    if f.blocks == 0 || f.blocks != f.accel || f.blocks != f.publisher {
        return Err((hold, Reject::BlocksStale));
    }
    if f.publisher != f.accel {
        return Err((hold, Reject::SceneStale));
    }
    Ok(())
}

fn route_why(f: &FrameGen) -> Result<(), (Route, Reject)> {
    scene_why(f)?;
    let orig = Route::Original;
    if !sun_gate(f.sun_w) {
        return Err((orig, Reject::NoDirectSun));
    }
    if !rt_gate(f.optics_x) {
        return Err((orig, Reject::RtOff));
    }
    if f.dir_snapshot == 0 || f.ticket_snapshot == 0 {
        return Err((orig, Reject::ZeroSnapshot));
    }
    if f.dir_epoch == 0 || f.ticket_epoch == 0 {
        return Err((orig, Reject::ZeroEpoch));
    }
    if f.dir_snapshot != f.accel || f.ticket_snapshot != f.accel {
        return Err((orig, Reject::GenMismatch));
    }
    if f.dir_epoch != f.ticket_epoch {
        return Err((orig, Reject::GenMismatch));
    }
    if !f.binding_ok {
        return Err((orig, Reject::BindingUnchecked));
    }
    Ok(())
}

pub fn route(f: &FrameGen) -> Route {
    match route_why(f) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

/// Per-pass binding actually used by one frame (main, shadow, mirror, probes,
/// off-screen receivers, RT). Recorded by M2 at frame start, never read back.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PassBind {
    pub snapshot: u32,
    pub epoch: u32,
}

/// Facts outside FrameGen (kept separate so the frozen FrameGen literal stays valid).
#[derive(Clone, Copy, Debug)]
pub struct SceneExtra<'a> {
    /// Generation of moving lights / fire / explosions / lightning as published.
    pub lights: u32,
    /// Every pass that will sample town_sun this frame.
    pub passes: &'a [PassBind],
}

/// All passes use one non-zero (snapshot, epoch); an empty list is coherent.
pub fn passes_coherent(passes: &[PassBind]) -> bool {
    match passes.first() {
        None => true,
        Some(first) => first.snapshot != 0 && first.epoch != 0 && passes.iter().all(|p| p == first),
    }
}

/// `route` plus moving-light generation and per-pass coherence (v3, optional).
pub fn route_scene_why(f: &FrameGen, x: &SceneExtra) -> Result<(), (Route, Reject)> {
    scene_why(f)?;
    if x.lights == 0 || x.lights != f.publisher {
        return Err((Route::HoldPrevious, Reject::LightsStale));
    }
    route_why(f)?;
    if !passes_coherent(x.passes) {
        return Err((Route::Original, Reject::PassSplit));
    }
    if let Some(p) = x.passes.first() {
        if p.snapshot != f.dir_snapshot || p.epoch != f.dir_epoch {
            return Err((Route::Original, Reject::PassSplit));
        }
    }
    Ok(())
}
pub fn route_scene(f: &FrameGen, x: &SceneExtra) -> Route {
    match route_scene_why(f, x) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

#[inline]
pub fn origin(p: [f32; 3]) -> [f32; 3] {
    [p[0], p[1] + ORIGIN_LIFT, p[2]]
}
/// Shader order x*x' + y*y' + z*z' (FP32). fma contraction differs < 1 ulp.
#[inline]
pub fn proj(o: [f32; 3], s: [f32; 3]) -> f32 {
    o[0] * s[0] + o[1] * s[1] + o[2] * s[2]
}

/// Full gate with reason. `range`/`all_min` None = outside table or page absent.
pub fn diagnose(
    key: &LightKey,
    f: &FrameGen,
    p: [f32; 3],
    range: Option<[f32; 2]>,
    all_min: Option<f32>,
) -> Result<Cert, Reject> {
    if let Err((_, why)) = route_why(f) {
        return Err(why);
    }
    if key.sun != bits(f.sun) || key.snapshot != f.dir_snapshot || key.epoch != f.dir_epoch {
        return Err(Reject::KeyMismatch);
    }
    let o = origin(p);
    if !sun_ok(f.sun) {
        return Err(Reject::SunNonFinite);
    }
    if !o.iter().all(|x| fin(*x)) {
        return Err(Reject::OriginNonFinite);
    }
    if !o.iter().all(|x| in_domain(*x)) {
        return Err(Reject::OriginOutOfDomain);
    }
    let r = range.ok_or(Reject::CellOutside)?;
    let z = proj(o, f.sun);
    match classify_why(r, z) {
        Ok(c) => Ok(c),
        Err(Reject::NoProof) => match classify_ext(r, all_min, z) {
            Cert::NearOnly => Ok(Cert::NearOnly),
            _ => Err(Reject::NoProof),
        },
        Err(e) => Err(e),
    }
}

pub fn certify(key: &LightKey, f: &FrameGen, p: [f32; 3], range: Option<[f32; 2]>, all_min: Option<f32>) -> Cert {
    match diagnose(key, f, p, range, all_min) {
        Ok(c) => c,
        Err(Reject::NoProof) => Cert::Ambig,
        Err(Reject::CellOutside) => Cert::Outside,
        Err(_) => Cert::Outside,
    }
}

// ---------- coefficient semantics ----------

/// Distance substituted into the original return expression. None = run a query
/// (Ambig/Outside: original city_query; NearOnly: nativeHit only).
pub fn direct_d(c: Cert) -> Option<f32> {
    match c {
        Cert::Lit => Some(LIMIT),
        Cert::Dark => Some(DARK_D),
        _ => None,
    }
}

/// MSL smoothstep.
#[inline]
pub fn smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
/// Original town_sun return expression.
pub fn original_factor(hit_d: f32, dist: f32) -> f32 {
    1.0 - (OCCLUSION * (1.0 - smoothstep(FADE_NEAR, LIMIT, hit_d))) * (1.0 - smoothstep(VIEW_FADE.0, VIEW_FADE.1, dist))
}

// ---------- v5: view-distance bound, passes, low-cost shared return ----------

/// 3250.0f as bits. town_sun returns 1.0 before the site for dist > 3250.
pub const VIEW_MAX_BITS: u32 = 0x454b_2000;

/// v5 view-distance gate: +0 <= dist <= 3250 and finite, on bits only. Rejects -0,
/// negatives, NaN and Inf (all take the original query; dist > 3250 never reaches the
/// site because town_sun's own early-out runs first).
#[inline]
pub fn view_ok_dist(dist: f32) -> bool {
    dist.to_bits() <= VIEW_MAX_BITS
}

/// Callers of town_sun. Every pass of one frame binds the same (snapshot, epoch)
/// (`passes_coherent`); the dist argument differs per pass.
#[repr(u32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PassKind {
    /// main view: dist = distance to the camera.
    Main = 0,
    /// planar mirror pass: dist = distance to the (mirrored) camera.
    Mirror = 1,
    /// reflection probe / sky-lit sample: A1 passes the literal 0.0.
    Probe = 2,
    /// off-screen receiver sampled by another pass (same rules as Main).
    Offscreen = 3,
}

/// Per-pass dist condition. Probe: exactly +0 (the A1 literal); others: view_ok_dist.
#[inline]
pub fn pass_ok(kind: PassKind, dist: f32) -> bool {
    match kind {
        PassKind::Probe => dist.to_bits() == 0,
        _ => view_ok_dist(dist),
    }
}

/// v5 low-cost return shared by the day and dusk paths (independent switch, default off).
/// Bit-identical to `original_factor(d, dist)` under the MSL smoothstep rule (exactly 0
/// for x <= edge0, exactly 1 for x >= edge1) whenever the certificate preconditions
/// hold (Lit/Dark only with view_ok_dist(dist)). Inside 966 < d < 1150 and
/// 2250 < dist < 3250 it evaluates the original smoothstep with the original arguments.
pub fn town_factor(c: Cert, d: f32, dist: f32) -> f32 {
    if c == Cert::Lit {
        return 1.0; // original with d = 1150: (0.94 * 0) * keep = +0 for finite keep
    }
    let keep = if dist <= VIEW_FADE.0 {
        1.0
    } else {
        1.0 - smoothstep(VIEW_FADE.0, VIEW_FADE.1, dist)
    };
    if c == Cert::Dark {
        return 1.0 - (OCCLUSION * (1.0 - 0.0)) * keep; // original with any d <= 966
    }
    let near = if d <= FADE_NEAR {
        1.0
    } else if d >= LIMIT {
        0.0
    } else {
        1.0 - smoothstep(FADE_NEAR, LIMIT, d)
    };
    1.0 - (OCCLUSION * near) * keep
}

// ---------- v6: shared direct-term pieces for M2 (functions, not string rewrites) ----------

/// A's town_sun return, term by term: 1.0 - ((0.94 * (1.0 - ss(0.84*1150, 1150, d)))
/// * (1.0 - ss(2250, 3250, dist))). Same as `original_factor`.
#[inline]
pub fn direct_a(d: f32, dist: f32) -> f32 {
    original_factor(d, dist)
}
/// fast_ret shared day/dusk version (independent switch). Same as `town_factor`.
#[inline]
pub fn direct_fast(c: Cert, d: f32, dist: f32) -> f32 {
    town_factor(c, d, dist)
}
/// Host mirror of the combined fragment gate `l07_gate`: RT bit gate, sun.w positive
/// normal, sun direction ±0/normal with y positive normal, view distance +0..3250.
#[inline]
pub fn gate_ok(optics_x: f32, sun_w: f32, sun: [f32; 3], dist: f32) -> bool {
    let rt = {
        let b = optics_x.to_bits();
        b > HALF_BITS && b < EXP_MASK
    };
    rt && sun_gate(sun_w) && sun_ok(sun) && view_ok_dist(dist)
}
/// v8 host mirror of `l07_gate_o`: plus the origin precision domain |o| < 32768.
#[inline]
pub fn gate_o_ok(optics_x: f32, sun_w: f32, sun: [f32; 3], dist: f32, o: [f32; 3]) -> bool {
    gate_ok(optics_x, sun_w, sun, dist) && o.iter().all(|x| in_domain(*x))
}

// ---------- v9: host mirrors of the one MSL site entry ----------

/// Mirror of `l07_site_open(o07, sun4, optics, dist)`; `o07` must already be lifted
/// once by `origin` (= MSL `l07_origin`).
#[inline]
pub fn site_open(o07: [f32; 3], sun: [f32; 4], optics_x: f32, dist: f32) -> bool {
    gate_o_ok(optics_x, sun[3], [sun[0], sun[1], sun[2]], dist, o07)
}
/// Mirror of `l07_site_d`: LIT -> 1150, DARK -> 0.58, otherwise the queried distance.
#[inline]
pub fn site_d(c: Cert, queried: f32) -> f32 {
    direct_d(c).unwrap_or(queried)
}
/// Mirror of `l07_site_light`: A's return on the substituted distance.
#[inline]
pub fn site_light(c: Cert, queried: f32, dist: f32) -> f32 {
    direct_a(site_d(c, queried), dist)
}

/// CPU model of the original shadow city_query on a list of hit distances along the
/// ray (any order, as any-hit may report any of them). Returns the set of d values
/// the original may produce; NearOnly must produce the same single value.
pub fn original_d_set(hits: &[f32]) -> Vec<f32> {
    let valid: Vec<f32> = hits.iter().copied().filter(|t| *t >= T_MIN && *t <= LIMIT).collect();
    if valid.is_empty() {
        return vec![LIMIT];
    }
    let nearest = valid.iter().copied().fold(f32::INFINITY, f32::min);
    let mut out: Vec<f32> = valid.iter().copied().filter(|t| *t <= FADE_NEAR).collect();
    if valid.iter().any(|t| *t > FADE_NEAR) {
        out.push(nearest); // any-hit returned a far hit -> nativeHit nearest
    }
    out
}
pub fn near_only_d(hits: &[f32]) -> f32 {
    hits.iter()
        .copied()
        .filter(|t| *t >= T_MIN && *t <= LIMIT)
        .fold(LIMIT, f32::min)
}

// ---------- quantisation and summaries ----------

pub fn conservative_up(x: f64) -> f32 {
    if !x.is_finite() {
        return UNKNOWN[0];
    }
    let f = x as f32;
    if (f as f64) < x {
        next_up(f)
    } else {
        f
    }
}
pub fn conservative_down(x: f64) -> f32 {
    if !x.is_finite() {
        return UNKNOWN[1];
    }
    let f = x as f32;
    if (f as f64) > x {
        -next_up(-f)
    } else {
        f
    }
}
fn next_up(f: f32) -> f32 {
    if f.is_nan() || f == f32::INFINITY {
        return f;
    }
    if f == 0.0 {
        return f32::from_bits(1);
    }
    let b = f.to_bits();
    f32::from_bits(if f > 0.0 { b + 1 } else { b - 1 })
}

/// [hi, lo, allMin] of one fine cell. allMin = -inf when unknown.
pub type Cell3 = [f32; 3];
pub const UNKNOWN3: Cell3 = [f32::INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY];

fn upper_max(a: f32, b: f32) -> f32 {
    if !fin(a) || !fin(b) {
        f32::INFINITY
    } else {
        a.max(b)
    }
}
fn lower_min(a: f32, b: f32) -> f32 {
    if !fin(a) || !fin(b) {
        f32::NEG_INFINITY
    } else {
        a.min(b)
    }
}
fn lower_max(a: f32, b: f32) -> f32 {
    match (fin(a), fin(b)) {
        (true, true) => a.max(b),
        (true, false) if !a.is_nan() => a,
        (false, true) if !b.is_nan() => b,
        _ => f32::NEG_INFINITY,
    }
}

/// Same fine cell, several triangle shards. hi max; lo max (any full-cover caster
/// suffices); allMin min. NEVER use to aggregate different cells.
pub fn merge_shards(a: Cell3, b: Cell3) -> Cell3 {
    [upper_max(a[0], b[0]), lower_max(a[1], b[1]), lower_min(a[2], b[2])]
}
/// Different fine cells -> one coarse summary. hi max; lo MIN; allMin min.
/// Any non-finite hi poisons the summary to UNKNOWN.
pub fn merge_coarse(cells: &[Cell3]) -> Cell3 {
    if cells.is_empty() {
        return UNKNOWN3;
    }
    let mut s = cells[0];
    for c in &cells[1..] {
        s = [upper_max(s[0], c[0]), lower_min(s[1], c[1]), lower_min(s[2], c[2])];
    }
    if !fin(s[0]) {
        return UNKNOWN3;
    }
    s
}
/// A summary is sound iff every certificate it can produce is also produced by each
/// summarised cell for the same z: hi_s >= hi_i, lo_s <= lo_i, allMin_s <= allMin_i.
pub fn summary_sound(sum: Cell3, cells: &[Cell3]) -> bool {
    if !fin(sum[0]) {
        return true; // UNKNOWN certifies nothing
    }
    cells.iter().all(|c| {
        fin(c[0])
            && sum[0] >= c[0]
            && (!fin(sum[1]) || (fin(c[1]) && sum[1] <= c[1]))
            && (!fin(sum[2]) || (fin(c[2]) && sum[2] <= c[2]))
    })
}

/// Per-object invalidation semantics (S6 implements): old ∪ new ∪ swept -> UNKNOWN.
pub fn invalidate(cells: &mut [[f32; 2]], dirty: &[usize]) -> Result<usize, usize> {
    let (mut n, mut bad) = (0, 0);
    for &i in dirty {
        match cells.get_mut(i) {
            Some(c) => {
                *c = UNKNOWN;
                n += 1
            }
            None => bad += 1,
        }
    }
    if bad == 0 {
        Ok(n)
    } else {
        Err(bad)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const SUN: [f32; 3] = [0.0, 0.6, 0.8];

    fn frame() -> FrameGen {
        FrameGen {
            sun: SUN,
            sun_w: 1.0,
            optics_x: 1.0,
            publisher: 5,
            accel: 5,
            blocks: 5,
            dir_snapshot: 5,
            dir_epoch: 9,
            ticket_snapshot: 5,
            ticket_epoch: 9,
            binding_ok: true,
        }
    }

    #[test]
    fn substitution_bit_identical() {
        for dist in [0.0, 100.0, 2250.0, 2600.0, 3250.0, 4000.0] {
            let lit = original_factor(direct_d(Cert::Lit).unwrap(), dist);
            assert_eq!(lit.to_bits(), original_factor(LIMIT, dist).to_bits());
            for d in [0.58, 1.0, 500.0, 965.84, FADE_NEAR] {
                let dark = original_factor(direct_d(Cert::Dark).unwrap(), dist);
                assert_eq!(dark.to_bits(), original_factor(d, dist).to_bits(), "{d} {dist}");
            }
        }
        assert_ne!(original_factor(1000.0, 0.0), original_factor(DARK_D, 0.0));
        assert_eq!(direct_d(Cert::NearOnly), None);
        assert_eq!(direct_d(Cert::Ambig), None);
    }

    #[test]
    fn bit_edges() {
        assert!(fin(1.0) && fin(-1e5) && fin(f32::MAX) && fin(f32::from_bits(1)));
        assert!(!fin(f32::INFINITY) && !fin(f32::NEG_INFINITY) && !fin(f32::NAN));
        assert!(!fin(f32::from_bits(0x7fc0_0001)) && !fin(f32::from_bits(0xff80_0001)));
        assert!(zok(65535.996) && zok(-65535.996) && !zok(65536.0) && !zok(-65536.0) && !zok(f32::NAN));
        assert!(in_domain(32767.998) && !in_domain(32768.0) && !in_domain(-f32::INFINITY));
    }

    #[test]
    fn three_state_and_bad_numbers() {
        let z = 100.0;
        assert_eq!(classify([z + 0.48, EMPTY[1]], z), Cert::Lit);
        assert_eq!(classify([z + LIT_MARGIN, EMPTY[1]], z), Cert::Ambig);
        assert_eq!(classify([z + 50.0, z + 0.68], z), Cert::Dark);
        assert_eq!(classify([z + 50.0, z + DARK_NEAR], z), Cert::Ambig);
        assert_eq!(classify([z + DARK_FAR, z + 5.0], z), Cert::Ambig);
        assert_eq!(classify([z + 1000.0, z + 5.0], z), Cert::Ambig);
        assert_eq!(classify(EMPTY, z), Cert::Lit);
        assert_eq!(classify(UNKNOWN, z), Cert::Ambig);
        assert_eq!(classify([z + 50.0, f32::NEG_INFINITY], z), Cert::Ambig); // P1 no-proof lo
        assert_eq!(classify([z + 0.1, f32::NEG_INFINITY], z), Cert::Ambig); // v4: fine lo -inf falls back
        assert_eq!(classify([f32::NAN, f32::NAN], z), Cert::Ambig);
        assert_eq!(classify([z + 50.0, f32::NAN], z), Cert::Ambig);
        assert_eq!(classify([z + 0.1, f32::NAN], z), Cert::Ambig); // v3: bad lo -> whole cell AMBIG
        assert_eq!(classify([z + 0.1, f32::INFINITY], z), Cert::Ambig);
        assert_eq!(classify([z + 0.1, -70000.0], z), Cert::Ambig); // |lo|>=65536, not a sentinel
        assert_eq!(classify([z + 0.1, EMPTY[1]], z), Cert::Lit);
        assert_eq!(classify([-70000.0, EMPTY[1]], z), Cert::Ambig); // |hi|>=65536, not EMPTY
        assert_eq!(classify([EMPTY[0], z + 1.0], z), Cert::Ambig); // EMPTY hi with real lo: inverted
        assert_eq!(classify([z + 5.0, z + 1.0], 65536.0), Cert::Ambig); // strict <
        assert_eq!(classify([0.0, 100.0], 0.0), Cert::Ambig); // N07-12 inverted
        assert_eq!(classify([z + 5.0, z + 1.0], f32::NAN), Cert::Ambig);
        assert_eq!(classify([z + 5.0, z + 1.0], f32::INFINITY), Cert::Ambig);
        assert_eq!(classify([z + 5.0, z + 1.0], 70000.0), Cert::Ambig);
    }

    #[test]
    fn near_only_semantics() {
        let z = 10.0;
        let far = [z + 1100.0, EMPTY[1]]; // v4: EMPTY lo = no cover proof (-inf now falls back)
        assert_eq!(classify_ext(far, Some(z + 966.2), z), Cert::NearOnly);
        assert_eq!(classify_ext(far, Some(z + NEAR_FREE), z), Cert::Ambig); // equality
        assert_eq!(classify_ext(far, None, z), Cert::Ambig);
        assert_eq!(classify_ext(far, Some(f32::NAN), z), Cert::Ambig);
        assert_eq!(classify_ext(far, Some(z + 1200.0), z), Cert::Ambig); // allMin > hi: bad
        assert_eq!(classify_ext([z + 0.1, EMPTY[1]], Some(z + 999.0), z), Cert::Lit);
        // NearOnly distance equals every d the original can return
        for hits in [vec![], vec![1000.0], vec![1100.0, 970.0], vec![1149.0, 1200.0, 0.3]] {
            let set = original_d_set(&hits);
            assert!(
                set.iter().all(|d| d.to_bits() == near_only_d(&hits).to_bits()),
                "{hits:?} {set:?}"
            );
        }
        // with a near hit the original set differs -> NearOnly must not be certified there
        let set = original_d_set(&[500.0, 1000.0]);
        assert!(set.contains(&500.0));
    }

    #[test]
    fn routing_and_generation() {
        let f = frame();
        assert_eq!(route(&f), Route::Table);
        assert_eq!(route(&FrameGen { sun_w: 0.0, ..f }), Route::Original); // night N07-10
        assert_eq!(route(&FrameGen { optics_x: 0.5, ..f }), Route::Original);
        assert_eq!(
            route(&FrameGen {
                optics_x: f32::NAN,
                ..f
            }),
            Route::Original
        );
        assert_eq!(route(&FrameGen { dir_snapshot: 0, ..f }), Route::Original);
        assert_eq!(route(&FrameGen { ticket_epoch: 0, ..f }), Route::Original);
        assert_eq!(route(&FrameGen { blocks: 4, ..f }), Route::HoldPrevious); // N07-13
        // N07-R2-07: stale blocks wins over "no table yet", night and RT off
        let none = FrameGen { dir_snapshot: 0, dir_epoch: 0, ticket_snapshot: 0, ticket_epoch: 0, ..f };
        assert_eq!(route(&FrameGen { publisher: 6, accel: 6, ..none }), Route::HoldPrevious);
        assert_eq!(route(&FrameGen { blocks: 0, ..none }), Route::HoldPrevious);
        assert_eq!(route(&FrameGen { blocks: 4, sun_w: 0.0, ..f }), Route::HoldPrevious);
        assert_eq!(route(&FrameGen { blocks: 4, optics_x: 0.0, ..f }), Route::HoldPrevious);
        assert_eq!(route(&FrameGen { accel: 0, ..f }), Route::HoldPrevious);
        assert_eq!(route(&none), Route::Original); // coherent scene, table not built
        assert_eq!(route(&FrameGen { dir_snapshot: 4, ..f }), Route::Original);
        assert_eq!(route(&FrameGen { dir_epoch: 8, ..f }), Route::Original);
        assert_eq!(
            route(&FrameGen {
                publisher: 6,
                accel: 6,
                blocks: 6,
                ..f
            }),
            Route::Original
        );
        assert_eq!(route(&FrameGen { binding_ok: false, ..f }), Route::Original);
    }

    #[test]
    fn scene_lights_passes() {
        let f = frame();
        let ok = [PassBind { snapshot: 5, epoch: 9 }; 3];
        let x = SceneExtra { lights: 5, passes: &ok };
        assert_eq!(route_scene(&f, &x), Route::Table);
        assert_eq!(route_scene(&f, &SceneExtra { lights: 4, passes: &ok }), Route::HoldPrevious);
        assert_eq!(route_scene(&f, &SceneExtra { lights: 0, passes: &ok }), Route::HoldPrevious);
        let split = [PassBind { snapshot: 5, epoch: 9 }, PassBind { snapshot: 5, epoch: 8 }];
        assert_eq!(route_scene(&f, &SceneExtra { lights: 5, passes: &split }), Route::Original);
        let other = [PassBind { snapshot: 5, epoch: 8 }];
        assert_eq!(route_scene(&f, &SceneExtra { lights: 5, passes: &other }), Route::Original);
        assert_eq!(route_scene(&FrameGen { blocks: 4, ..f }, &x), Route::HoldPrevious);
        assert!(passes_coherent(&[]) && !passes_coherent(&[PassBind { snapshot: 0, epoch: 1 }]));
        assert_eq!(day_of([0.0, 0.6, 0.8]), Some(true));
        assert_eq!(day_of([f32::NAN, 0.6, 0.8]), None);
        assert_eq!(lo_class(f32::NEG_INFINITY), LoClass::Bad); // v4
        assert_eq!(lo_class(EMPTY[1]), LoClass::NoProof);
        assert_eq!(lo_class(f32::NAN), LoClass::Bad);
        assert!(depth_ok(65535.996) && !depth_ok(65536.0) && hi_ok(EMPTY[0]) && !hi_ok(-70000.0));
    }

    #[test]
    fn v9_site_entry() {
        let sun = [0.0, 0.6, 0.8, 1.0];
        let o = origin([10.0, 20.0, 30.0]);
        assert_eq!(o[1].to_bits(), (20.0f32 + ORIGIN_LIFT).to_bits()); // lifted once
        assert!(site_open(o, sun, 1.0, 100.0));
        assert!(!site_open(origin([32768.5, 0.0, 0.0]), sun, 1.0, 100.0)); // outside |o| < 32768
        assert!(site_open(origin([32767.98, 0.0, 0.0]), sun, 1.0, 100.0)); // f32 32767.98046875 is inside
        assert!(!site_open(o, [0.0, -0.6, 0.8, 1.0], 1.0, 100.0)); // below horizon
        assert!(!site_open(o, [0.0, 0.6, 0.8, 0.0], 1.0, 100.0)); // night
        assert_eq!(site_d(Cert::Lit, 7.0), LIMIT);
        assert_eq!(site_d(Cert::Dark, 7.0), DARK_D);
        assert_eq!(site_d(Cert::Ambig, 7.0), 7.0);
        assert_eq!(site_d(Cert::NearOnly, 1000.0), 1000.0);
        for dist in [0.0, 2600.0, 3250.0] {
            assert_eq!(site_light(Cert::Lit, 3.0, dist).to_bits(), original_factor(LIMIT, dist).to_bits());
            assert_eq!(site_light(Cert::Dark, 3.0, dist).to_bits(), original_factor(500.0, dist).to_bits());
            assert_eq!(site_light(Cert::Ambig, 1000.0, dist).to_bits(), original_factor(1000.0, dist).to_bits());
        }
    }

    #[test]
    fn v8_gate_origin_domain() {
        let sun = [0.0, 0.6, 0.8];
        assert!(gate_o_ok(1.0, 1.0, sun, 100.0, [100.0, 20.0, -300.0]));
        assert!(!gate_o_ok(1.0, 1.0, sun, 100.0, [32768.0, 20.0, 0.0]));
        assert!(!gate_o_ok(1.0, 1.0, sun, 100.0, [f32::NAN, 0.0, 0.0]));
        assert!(!gate_o_ok(0.5, 1.0, sun, 100.0, [0.0, 0.0, 0.0]));
    }

    #[test]
    fn v6_shared_direct_and_gate() {
        for dist in [0.0, 2250.0, 2700.0, 3250.0] {
            for d in [0.58, 966.0, 1000.0, 1150.0] {
                assert_eq!(direct_a(d, dist).to_bits(), original_factor(d, dist).to_bits());
                assert_eq!(direct_fast(Cert::Ambig, d, dist).to_bits(), direct_a(d, dist).to_bits());
            }
        }
        let sun = [0.0, 0.6, 0.8];
        assert!(gate_ok(1.0, 1.0, sun, 100.0));
        assert!(!gate_ok(0.5, 1.0, sun, 100.0) && !gate_ok(f32::NAN, 1.0, sun, 100.0));
        assert!(!gate_ok(1.0, 0.0, sun, 100.0) && !gate_ok(1.0, f32::from_bits(1), sun, 100.0));
        assert!(!gate_ok(1.0, 1.0, [0.0, -0.6, 0.8], 100.0) && !gate_ok(1.0, 1.0, sun, -0.0));
        assert!(!gate_ok(1.0, 1.0, sun, f32::NAN) && gate_ok(1.0, 1.0, sun, 0.0));
    }

    #[test]
    fn v5_view_pass_town_factor() {
        assert!(view_ok_dist(0.0) && view_ok_dist(3250.0) && view_ok_dist(2600.5));
        assert!(!view_ok_dist(-0.0) && !view_ok_dist(-1.0) && !view_ok_dist(3250.0002));
        assert!(!view_ok_dist(f32::NAN) && !view_ok_dist(f32::INFINITY));
        assert_eq!(VIEW_MAX_BITS, 3250.0f32.to_bits());
        assert!(pass_ok(PassKind::Probe, 0.0) && !pass_ok(PassKind::Probe, -0.0) && !pass_ok(PassKind::Probe, 1.0));
        assert!(pass_ok(PassKind::Mirror, 100.0) && !pass_ok(PassKind::Main, f32::NAN));
        // shared return equals the original expression on every band
        let dists = [0.0, 1000.0, 2250.0, 2250.5, 2700.0, 3249.9, 3250.0];
        for dist in dists {
            assert_eq!(town_factor(Cert::Lit, LIMIT, dist).to_bits(), original_factor(LIMIT, dist).to_bits());
            for d in [0.58, 500.0, FADE_NEAR] {
                assert_eq!(
                    town_factor(Cert::Dark, DARK_D, dist).to_bits(),
                    original_factor(d, dist).to_bits(),
                    "{d} {dist}"
                );
            }
            for d in [0.58, 966.0, 966.1, 1000.0, 1149.99, 1150.0] {
                for c in [Cert::Ambig, Cert::Outside, Cert::NearOnly] {
                    assert_eq!(
                        town_factor(c, d, dist).to_bits(),
                        original_factor(d, dist).to_bits(),
                        "{d} {dist}"
                    );
                }
            }
        }
        // NaN dist only reaches the query branches; NaN propagates as in the original
        assert!(town_factor(Cert::Ambig, 1000.0, f32::NAN).is_nan() && original_factor(1000.0, f32::NAN).is_nan());
    }

    #[test]
    fn v4_gates_coarse_zero_view() {
        let sub = f32::from_bits(1);
        // N07-R3-02: normal-positive gates, below horizon is never dusk
        assert!(normal_pos(1.0) && normal_pos(f32::MIN_POSITIVE) && !normal_pos(sub));
        assert!(!normal_pos(0.0) && !normal_pos(-0.0) && !normal_pos(-1.0) && !normal_pos(f32::INFINITY));
        assert!(comp_ok(0.0) && comp_ok(-0.0) && comp_ok(-0.5) && !comp_ok(sub) && !comp_ok(-sub));
        assert!(!sun_gate(sub) && !sun_gate(0.0) && sun_gate(0.24));
        assert_eq!(day_of([0.0, -0.5, 0.866]), None);
        assert_eq!(day_of([0.0, sub, 1.0]), None);
        assert_eq!(day_of([0.0, 0.0, 1.0]), None);
        assert_eq!(day_of([-0.41345, 0.14561, -0.89881]), Some(false));
        assert_eq!(day_of([0.0, 0.5, 0.866]), Some(false)); // exactly 0.5 is dusk, as in the shader
        assert_eq!(day_of([sub, 0.6, 0.8]), None);
        assert_eq!(guard_build([sub, 0.6, 0.8]), Err(Reject::SunSubnormal));
        assert_eq!(guard_build([0.0, -0.6, 0.8]), Err(Reject::SunBelowHorizon));
        // N07-R3-03: fine vs coarse
        let z = 100.0;
        assert_eq!(classify([EMPTY[0], f32::NEG_INFINITY], z), Cert::Ambig);
        assert_eq!(classify_coarse(1, EMPTY[0], EMPTY[1], z), Cert::Lit);
        assert_eq!(classify_coarse(1, z + 0.1, EMPTY[1], z), Cert::Ambig); // Empty meta needs the pair
        assert_eq!(classify_coarse(2, z + 0.1, f32::NEG_INFINITY, z), Cert::Lit);
        assert_eq!(classify_coarse(2, z + 0.1, EMPTY[1], z), Cert::Ambig); // Upper needs -inf lo
        assert_eq!(classify_coarse(2, f32::INFINITY, f32::NEG_INFINITY, z), Cert::Ambig); // partial
        assert_eq!(classify_coarse(2, EMPTY[0], f32::NEG_INFINITY, z), Cert::Ambig);
        assert_eq!(classify_coarse(3, z + 50.0, z + 0.68, z), Cert::Dark);
        assert_eq!(classify_coarse(3, z + 50.0, f32::NEG_INFINITY, z), Cert::Ambig);
        assert_eq!(classify_coarse(3, z + 0.1, EMPTY[1], z), Cert::Ambig); // Cover needs a real lo
        assert_eq!(classify_coarse(0, z + 0.1, EMPTY[1], z), Cert::Ambig);
        assert_eq!(classify_coarse(7, EMPTY[0], EMPTY[1], z), Cert::Ambig);
        // N07-R3-06: signed zero
        assert_eq!(classify([0.0, 0.0], 10.0), Cert::Ambig);
        assert_eq!(classify([-0.0, 0.0], 10.0), Cert::Ambig);
        assert_eq!(classify([0.0, EMPTY[1]], 10.0), Cert::Lit); // single zero depth is legal
        assert_eq!(classify([50.0, -0.0], 10.0), Cert::Ambig); // lo -0 is a legal depth; -0 < 10.67
        assert_eq!(classify([50.0, -0.0], -1.0), Cert::Dark); // -0 > -0.33 under IEEE (-0 == +0)
        assert_eq!(classify([-0.0, -5.0], 10.0), Cert::Lit);
        // orthonormal view
        assert_eq!(view_ok([0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]), Ok(()));
        assert_eq!(view_ok([0.0, 1.0, 0.0], [1.0, 0.00001, 0.0], [0.0, 0.0, 1.0]), Err(Reject::ViewNotOrthonormal));
        assert_eq!(view_ok([0.0, 1.0, 0.0], [1.0, 0.000003, 0.0], [0.0, 0.0, 1.0]), Ok(()));
        assert_eq!(view_ok([0.0, sub, 1.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), Err(Reject::SunNonFinite));
        // JM-R3-01 zero weight
        assert!(zero_weight_ok(0.0) && zero_weight_ok(-0.0) && !zero_weight_ok(sub) && !zero_weight_ok(1e-3));
        assert_eq!((-0.0f32 * 1.0).to_bits(), (-0.0f32 * 0.06).to_bits());
    }

    #[test]
    fn certify_key_and_domain() {
        let f = frame();
        let k = LightKey::of(SUN, 5, 9).unwrap();
        let p = [10.0, 20.0, 30.0];
        let z = proj(origin(p), SUN);
        let r = Some([z + 0.1, EMPTY[1]]);
        assert_eq!(certify(&k, &f, p, r, None), Cert::Lit);
        assert_eq!(
            diagnose(&LightKey::of(SUN, 5, 8).unwrap(), &f, p, r, None),
            Err(Reject::KeyMismatch)
        );
        let drift = [0.0, f32::from_bits(0.6f32.to_bits() + 1), 0.8];
        assert_eq!(
            diagnose(&k, &FrameGen { sun: drift, ..f }, p, r, None),
            Err(Reject::KeyMismatch)
        );
        assert_eq!(diagnose(&k, &f, p, None, None), Err(Reject::CellOutside));
        assert_eq!(
            diagnose(&k, &f, [40000.0, 0.0, 0.0], r, None),
            Err(Reject::OriginOutOfDomain)
        );
        assert_eq!(
            diagnose(&k, &f, [f32::NAN, 0.0, 0.0], r, None),
            Err(Reject::OriginNonFinite)
        );
        assert_eq!(
            diagnose(&k, &f, p, Some([0.0, 100.0]), None),
            Err(Reject::RangeInverted)
        );
        assert_eq!(diagnose(&k, &f, p, Some(UNKNOWN), None), Err(Reject::HiNonFinite));
        assert_eq!(LightKey::of(SUN, 0, 1), Err(Reject::ZeroSnapshot));
        assert_eq!(LightKey::of(SUN, 1, 0), Err(Reject::ZeroEpoch));
        assert_eq!(LightKey::of([0.0, 0.0, 1.0], 1, 1), Err(Reject::SunBelowHorizon));
        assert_eq!(LightKey::of([0.0, 0.7, 0.8], 1, 1), Err(Reject::SunNotUnit));
        assert_eq!(LightKey::of([f32::NAN, 0.6, 0.8], 1, 1), Err(Reject::SunNonFinite));
    }

    #[test]
    fn summaries_conservative() {
        let a = [10.0, 5.0, 2.0];
        let b = [20.0, 1.0, 0.5];
        let c = merge_coarse(&[a, b]);
        assert_eq!(c, [20.0, 1.0, 0.5]);
        assert!(summary_sound(c, &[a, b]));
        // shard merge is NOT a coarse merge: lo max would over-darken
        let wrong = merge_shards(a, b);
        assert_eq!(wrong[1], 5.0);
        assert!(!summary_sound(wrong, &[a, b]));
        assert_eq!(merge_coarse(&[a, UNKNOWN3]), UNKNOWN3);
        assert_eq!(merge_coarse(&[]), UNKNOWN3);
        assert_eq!(
            merge_shards([1.0, f32::NEG_INFINITY, 0.0], [2.0, 1.5, f32::NAN]),
            [2.0, 1.5, f32::NEG_INFINITY]
        );
        assert!(summary_sound(UNKNOWN3, &[a]));
        // J07-01 empty bit: only bit-exact EMPTY hi
        assert_eq!(classify([EMPTY[0], EMPTY[1]], -65535.0), Cert::Lit);
    }

    #[test]
    fn quantise_and_invalidate() {
        let x = 1234.567_890_123_f64;
        assert!(conservative_up(x) as f64 >= x && conservative_down(x) as f64 <= x);
        assert_eq!(conservative_up(f64::NAN), UNKNOWN[0]);
        assert_eq!(conservative_down(f64::INFINITY), UNKNOWN[1]);
        let mut cells = vec![EMPTY; 4];
        assert_eq!(invalidate(&mut cells, &[1, 2]), Ok(2));
        assert_eq!(classify(cells[1], 0.0), Cert::Ambig);
        assert_eq!(classify(cells[0], 0.0), Cert::Lit);
        assert_eq!(invalidate(&mut cells, &[9]), Err(1));
    }

    #[test]
    fn fp32_projection_margin() {
        let s = [0.0f32, 0.6, 0.8];
        for o in [
            [32767.0f32, 32767.0, 32767.0],
            [-32767.0, 1.0, 32767.0],
            [12345.678, 900.12, -31000.5],
        ] {
            let a = proj(o, s) as f64;
            let b = o[0] as f64 * s[0] as f64 + o[1] as f64 * s[1] as f64 + o[2] as f64 * s[2] as f64;
            assert!((a - b).abs() < 0.02, "{a} {b}");
        }
    }
}
