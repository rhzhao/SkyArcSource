//! 07 C02 · one entry for the pre-ticket check and the actual binding (R02 R6).
//! Host-side pure functions. std + sibling `light07` + `shadow07` only.
//! NOT compiled or run (static rounds R5/R6); tests are written, not executed.
//!
//! `issue` (= R5 `preflight` + period record) runs ONCE before S6 issues a ticket.
//! `bind` runs once per frame before M2 sets any period flag; its Route is frozen for
//! every pass of that frame. Failing either means the original city_query (A), or
//! HoldPrevious for scene-level incoherence. Correctness never depends on an admit:
//! the Metal bit gates still apply. Independent switch: the host may skip admit07.
#![allow(dead_code)]

use super::light07::{self, PassBind, PassKind, Reject, Route};
use super::shadow07::{self, BlocksDirs};

/// = 218 `TimeOfDay` order (period.rs).
#[repr(u32)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Period {
    Day = 0,
    Dusk = 1,
    Sunset = 2,
    Night = 3,
}
impl Period {
    pub fn from_u32(p: u32) -> Option<Period> {
        match p {
            0 => Some(Period::Day),
            1 => Some(Period::Dusk),
            2 => Some(Period::Sunset),
            3 => Some(Period::Night),
            _ => None,
        }
    }
}

/// Uploaded sun bits must have been identical for at least this many frames.
pub const MIN_STABLE: u32 = 2;
/// Below this sin(elevation) (~3 deg) no ticket is issued (same value as C05/shadow07).
pub const ADMIT_MIN_SIN: f32 = shadow07::LOW_SUN_SIN;
/// Up to this sin(elevation) the direction counts as "low sun" (reviewed dusk preset
/// LOW_SUN has y = 0.1456): S1/S2 may pick their anisotropic grids. Semantics unchanged.
pub const LOW_SUN_HI: f32 = 0.17;
/// `g.sun.w` above this reads the blocks day field (town_sun), = shadow07::BLOCK_DAY_W.
pub const DAY_W: f32 = shadow07::BLOCK_DAY_W;

#[derive(Clone, Copy, Debug)]
pub struct Preflight<'a> {
    /// Exactly the vector that will be uploaded to g.sun.xyz.
    pub sun: [f32; 3],
    /// Exactly g.sun.w.
    pub sun_w: f32,
    /// 218 TimeOfDay as u32.
    pub period: u32,
    /// Consecutive frames the uploaded sun bits have not changed (this one included).
    pub stable_frames: u32,
    /// Table view (s, u, v) the builder will use; s must equal `sun` bit for bit.
    pub view: Option<([f32; 3], [f32; 3], [f32; 3])>,
    /// Directions the live blocks buffer was projected with.
    pub blocks: Option<&'a BlocksDirs>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Admit {
    /// bits for LightKey.sun (S6 adds snapshot/epoch).
    pub key_sun: [u32; 3],
    /// table profile: ray.y > 0.5 (equal to the blocks field by step 3).
    pub day: bool,
    pub low_sun: bool,
}

/// Fixed order; first failure returns. See api.md §1.
pub fn preflight(p: &Preflight) -> Result<Admit, Reject> {
    // 1. R4 precision contract on the direction
    light07::guard_build(p.sun)?;
    // 2. direct intensity
    if !light07::sun_gate(p.sun_w) {
        return Err(Reject::NoDirectSun);
    }
    // 3. period, table profile and blocks field agree
    let day = light07::day_of(p.sun).ok_or(Reject::SunBelowHorizon)?;
    let w_day = shadow07::blocks_field_day(p.sun_w).ok_or(Reject::NoDirectSun)?;
    let want = match Period::from_u32(p.period) {
        Some(Period::Day) => true,
        Some(Period::Dusk) => false,
        _ => return Err(Reject::PeriodMismatch),
    };
    if day != want || w_day != want {
        return Err(Reject::PeriodMismatch);
    }
    // 4. low sun (sun.y already positive normal by step 1, so the compare is finite)
    if p.sun[1] < ADMIT_MIN_SIN {
        return Err(Reject::LowSun);
    }
    let low_sun = p.sun[1] < LOW_SUN_HI;
    // 5. continuous light change: do not build for a direction that is still moving
    if p.stable_frames < MIN_STABLE {
        return Err(Reject::SunChanging);
    }
    // 6. builder view
    if let Some((s, u, v)) = p.view {
        light07::view_ok(s, u, v)?;
        if s.map(f32::to_bits) != p.sun.map(f32::to_bits) {
            return Err(Reject::KeyMismatch);
        }
    }
    // 7. blocks projected for this direction (else the early-out leaks before 07)
    if let Some(b) = p.blocks {
        if !shadow07::blocks_dir_ok(b, p.sun, p.sun_w) {
            return Err(Reject::BlocksStale);
        }
    }
    Ok(Admit { key_sun: p.sun.map(f32::to_bits), day, low_sun })
}

// ---------------------------------------------------------------------------
// R6: one entry, two checkpoints

/// Host constructor for the blocks directions (M2 R6 §2): pass exactly the two vectors
/// handed to 218 `sun_bounds` (`TimeOfDay::Day.sun()`, `TimeOfDay::Dusk.sun()`, already
/// normalised by glam). Bits are copied, nothing is re-normalised. None if either is
/// not a valid admitted direction (then pass `blocks: None` and S6 decides).
pub fn blocks_dirs(day_sun: [f32; 3], dusk_sun: [f32; 3]) -> Option<BlocksDirs> {
    if light07::guard_build(day_sun).is_err() || light07::guard_build(dusk_sun).is_err() {
        return None;
    }
    Some(BlocksDirs { day: day_sun.map(f32::to_bits), dusk: dusk_sun.map(f32::to_bits) })
}

/// What the pre-ticket check admitted. S6 adds its own snapshot/epoch to `admit.key_sun`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Ticketed {
    pub admit: Admit,
    pub period: u32,
}

/// Pre-ticket checkpoint: `preflight` plus the period it was admitted for.
pub fn issue(p: &Preflight) -> Result<Ticketed, Reject> {
    let admit = preflight(p)?;
    Ok(Ticketed { admit, period: p.period })
}

/// Facts recorded by M2 at the actual binding of one frame (never read back from GPU,
/// never derived from the table header).
#[derive(Clone, Copy, Debug)]
pub struct BindFacts<'a> {
    /// Actual uploads and stamps: sun, sun_w, optics, publisher/accel/blocks, DIR, ticket,
    /// binding_ok (S6 checked_binding).
    pub frame: light07::FrameGen,
    /// Actual 218 TimeOfDay of this frame.
    pub period: u32,
    /// Generation of moving lights / fire / explosions / lightning bound this frame.
    pub lights: u32,
    /// Directions the bound blocks buffer was projected with.
    pub blocks: Option<&'a BlocksDirs>,
    /// Every pass that samples town_sun this frame (main, mirror, probes, off-screen).
    pub passes: &'a [(PassKind, PassBind)],
}

/// Binding checkpoint. Order: scene (HoldPrevious) -> agreement with the ticket
/// (Original) -> main/mirror/pass coherence (Original) -> table and ticket (Original).
pub fn bind_why(t: &Ticketed, b: &BindFacts) -> Result<(), (Route, Reject)> {
    let hold = Route::HoldPrevious;
    let orig = Route::Original;
    let f = &b.frame;
    // 1. scene layer first: publisher/accel/blocks generation, lights generation.
    //    Passes are checked below (an empty list is coherent for route_scene_why).
    let rest = light07::route_scene_why(f, &light07::SceneExtra { lights: b.lights, passes: &[] });
    if let Err((Route::HoldPrevious, why)) = rest {
        return Err((hold, why));
    }
    if let Some(dirs) = b.blocks {
        if !shadow07::blocks_dir_ok(dirs, f.sun, f.sun_w) {
            return Err((hold, Reject::BlocksStale));
        }
    }
    // 2. agreement with what was admitted before the ticket
    if f.sun.map(f32::to_bits) != t.admit.key_sun {
        return Err((orig, Reject::KeyMismatch)); // direction moved since the ticket
    }
    if !light07::sun_ok(f.sun) {
        return Err((orig, Reject::SunBelowHorizon));
    }
    if !light07::sun_gate(f.sun_w) {
        return Err((orig, Reject::NoDirectSun));
    }
    if shadow07::blocks_field_day(f.sun_w) != Some(t.admit.day)
        || light07::day_of(f.sun) != Some(t.admit.day)
        || b.period != t.period
    {
        return Err((orig, Reject::PeriodMismatch));
    }
    // 3. main + mirror + every other pass on one non-zero binding equal to the DIR
    if !b.passes.iter().any(|(k, _)| *k == PassKind::Main) {
        return Err((orig, Reject::PassSplit));
    }
    let want = PassBind { snapshot: f.dir_snapshot, epoch: f.dir_epoch };
    if want.snapshot == 0 || want.epoch == 0 || !b.passes.iter().all(|(_, p)| *p == want) {
        return Err((orig, Reject::PassSplit));
    }
    // 4. remaining route_scene checks (sun/RT gates, zero codes, DIR, ticket, binding)
    rest
}

pub fn bind(t: &Ticketed, b: &BindFacts) -> Route {
    match bind_why(t, b) {
        Ok(()) => Route::Table,
        Err((r, _)) => r,
    }
}

#[cfg(test)]
mod tests {
    // Written for the next compile round; NOT executed in R5/R6.
    use super::*;

    // DAY_SUN / LOW_SUN of period.rs normalised by hand (|s|^2 - 1 within 4e-6).
    const DAY: [f32; 3] = [0.52874, 0.77213, 0.35249];
    const DUSK: [f32; 3] = [-0.41345, 0.14561, -0.89881];

    fn dirs() -> BlocksDirs {
        BlocksDirs { day: DAY.map(f32::to_bits), dusk: DUSK.map(f32::to_bits) }
    }
    fn base(sun: [f32; 3], w: f32, period: u32) -> Preflight<'static> {
        Preflight { sun, sun_w: w, period, stable_frames: 3, view: None, blocks: None }
    }

    #[test]
    fn presets_admit() {
        let a = preflight(&base(DAY, 1.0, 0)).unwrap();
        assert!(a.day && !a.low_sun && a.key_sun == DAY.map(f32::to_bits));
        let b = preflight(&base(DUSK, 0.24, 1)).unwrap();
        assert!(!b.day && b.low_sun);
        let d = dirs();
        assert!(preflight(&Preflight { blocks: Some(&d), ..base(DUSK, 0.24, 1) }).is_ok());
    }

    #[test]
    fn rejections_in_order() {
        assert_eq!(preflight(&base([f32::NAN, 0.7, 0.7], 1.0, 0)), Err(Reject::SunNonFinite));
        assert_eq!(preflight(&base(DAY, 0.0, 0)), Err(Reject::NoDirectSun)); // twilight / night
        assert_eq!(preflight(&base(DAY, f32::from_bits(1), 0)), Err(Reject::NoDirectSun));
        assert_eq!(preflight(&base(DAY, 1.0, 1)), Err(Reject::PeriodMismatch));
        assert_eq!(preflight(&base(DAY, 0.24, 0)), Err(Reject::PeriodMismatch)); // field disagrees
        assert_eq!(preflight(&base(DAY, 1.0, 3)), Err(Reject::PeriodMismatch));
        assert_eq!(preflight(&base(DAY, 1.0, 9)), Err(Reject::PeriodMismatch));
        // 2 deg sun: y = 0.0349, x = 0.99939
        assert_eq!(preflight(&base([0.99939, 0.0349, 0.0], 0.24, 1)), Err(Reject::LowSun));
        assert_eq!(
            preflight(&Preflight { stable_frames: 1, ..base(DAY, 1.0, 0) }),
            Err(Reject::SunChanging)
        );
        let bad_view = ([0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]);
        assert_eq!(
            preflight(&Preflight { view: Some(bad_view), ..base(DAY, 1.0, 0) }),
            Err(Reject::KeyMismatch)
        );
        let d = dirs();
        // continuous relight to a non-preset direction: blocks would leak first
        let moved = [0.6, 0.8, 0.0];
        assert_eq!(
            preflight(&Preflight { blocks: Some(&d), ..base(moved, 1.0, 0) }),
            Err(Reject::BlocksStale)
        );
        assert!(preflight(&base(moved, 1.0, 0)).is_ok()); // no blocks given: S6 decides
    }

    fn gen(sun: [f32; 3], w: f32) -> light07::FrameGen {
        light07::FrameGen {
            sun,
            sun_w: w,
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
    fn bind_checkpoint() {
        let d = dirs();
        assert_eq!(blocks_dirs(DAY, DUSK), Some(d));
        assert_eq!(blocks_dirs(DAY, [0.0, -1.0, 0.0]), None);
        let t = issue(&Preflight { blocks: Some(&d), ..base(DUSK, 0.24, 1) }).unwrap();
        assert_eq!(t.period, 1);
        let pb = PassBind { snapshot: 5, epoch: 9 };
        let mm = [(PassKind::Main, pb), (PassKind::Mirror, pb), (PassKind::Probe, pb)];
        let ok = BindFacts { frame: gen(DUSK, 0.24), period: 1, lights: 5, blocks: Some(&d), passes: &mm };
        assert_eq!(bind(&t, &ok), Route::Table);
        // scene first: stale blocks generation or lights beat everything else
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { blocks: 4, ..gen(DUSK, 0.24) }, ..ok }), Route::HoldPrevious);
        assert_eq!(bind(&t, &BindFacts { lights: 4, ..ok }), Route::HoldPrevious);
        // blocks projected for another direction
        let other = BlocksDirs { day: d.day, dusk: DAY.map(f32::to_bits) };
        assert_eq!(bind(&t, &BindFacts { blocks: Some(&other), ..ok }), Route::HoldPrevious);
        // continuous direction change since the ticket
        let turn = [DUSK[0], f32::from_bits(DUSK[1].to_bits() + 1), DUSK[2]];
        assert_eq!(bind(&t, &BindFacts { frame: gen(turn, 0.24), blocks: None, ..ok }), Route::Original);
        // intensity: night, subnormal, or a field flip
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, 0.0), ..ok }), Route::Original);
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, f32::from_bits(1)), ..ok }), Route::Original);
        assert_eq!(bind(&t, &BindFacts { frame: gen(DUSK, 0.6), blocks: None, ..ok }), Route::Original);
        // period changed
        assert_eq!(bind(&t, &BindFacts { period: 0, ..ok }), Route::Original);
        // main missing, mirror on another binding, or a zero binding
        let no_main = [(PassKind::Mirror, pb)];
        assert_eq!(bind(&t, &BindFacts { passes: &no_main, ..ok }), Route::Original);
        let split = [(PassKind::Main, pb), (PassKind::Mirror, PassBind { snapshot: 5, epoch: 8 })];
        assert_eq!(bind(&t, &BindFacts { passes: &split, ..ok }), Route::Original);
        // table / ticket layer
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { binding_ok: false, ..gen(DUSK, 0.24) }, ..ok }), Route::Original);
        assert_eq!(bind(&t, &BindFacts { frame: light07::FrameGen { optics_x: 0.5, ..gen(DUSK, 0.24) }, ..ok }), Route::Original);
    }
}
