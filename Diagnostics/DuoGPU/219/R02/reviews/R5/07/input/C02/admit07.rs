//! 07 C02 · single pre-ticket check (R02 R5). Host-side pure function, called ONCE before
//! S6 issues a ticket for a light direction. std + sibling `light07` + `shadow07` only.
//! NOT compiled or run (static round); tests are written, not executed.
//!
//! Failing here means: no ticket, no table build, this frame and later ones use the
//! original city_query (A) until a later call admits. Correctness never depends on an
//! admit: frame-time gates (route / route_scene / route_c05, Metal bit gates) still apply.
//! Independent switch: the host may skip admit07 entirely; S6 then keeps its own checks.
#![allow(dead_code)]

use super::light07::{self, Reject};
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

#[cfg(test)]
mod tests {
    // Written for the next compile round; NOT executed in R5.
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
}
