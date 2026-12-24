//! Arm K / KR / KM / KFM / KFRM (blend246): shared conservative culling hub for `< 4 m`
//! low vegetation and its foliage shadows, strictly superset of BOTH A's plant bodies AND
//! A's 12 m grid shadows, fused cleanly with lab244's M4 mirror culling and F facade split.
//!
//! Invariants:
//! - `MARGIN = 34.5 m >= KEEP (24.0) + 6*sqrt(3) (10.392305) + 0.10 m` covers `(A_body ∪ A_shadow)`.
//! - `FARTHER = 58.7 m > KEEP + MARGIN (58.5 m)` keeps every drawn `< 4 m` plant submitted by
//!   `Geometry::grove` (`998.7 m < CROWN_END 1240 m`).
//! - K is enabled ONLY on clear sunny daytime (`clear_day`), preserving original semantics.
//! - When K branch is off (`A, M, F, FM, S, ...`), behavior is identical to `lab244`.
//! - When K branch is on and ANY component of an arm (`K`, `M`, `F`, `daylight`) is abnormal or
//!   unavailable, `select_blend` rejects atomically back to `OriginalA` (NEVER `ShadowS`, NEVER
//!   silently degrading `KM`/`KFM`/`KFRM` to a partial subset) and marks `refused = true`.
use super::leaf_hold::same;
use crate::world::Vertex;
use glam::{Vec3, Vec4};

/// Greatest distance from the camera to a hub whose choice still matters.
pub(crate) const KEEP: f32 = 24.;
/// Maximum 3D displacement of A's 12 m sun-space snapped centre: 6 * sqrt(3).
#[cfg(test)]
pub(crate) const GRID_A_MAX: f32 = 10.392305;
/// Added to the reach of both `< 4 m` plant body and shadow (`>= KEEP + 6*sqrt(3) + 0.10 m`).
pub(crate) const MARGIN: f32 = 34.5;
/// How far a newly placed hub may lead camera motion (up to 8 frames, leaving 4.8 m hysteresis).
pub(crate) const AHEAD: f32 = 0.8 * KEEP;
/// Low-plant tile submission expansion in `Geometry::grove` (`> KEEP + MARGIN = 58.5 m`).
pub(crate) const FARTHER: f32 = 58.7;
/// Early-renewal cap on visible switching low plants (keeps batch switches below S's shadow peak).
const CAP: usize = 20;
/// Conservative bounding radius around a `< 4 m` plant and its adjacent shadow (h < 4 m,
/// r <= 5.63 m, rotated top card corner <= 7.96 m + PCF 2 m + height <= 11.5 m < 14 m).
const SIZE: f32 = 14.;
/// Minimum and maximum ray length down-sun for frustum visibility of shadows cast off cliffs.
const FALL_MIN: f32 = 128.;
const FALL_MAX: f32 = 2048.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum FoliageMode {
    OriginalA,
    ShadowS,
    SharedK,
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct BlendInput {
    /// Arm requests K shared low-plant hub (`K, KR, KM, KFM, KFRM`).
    pub(crate) want_k: bool,
    /// Arm requests legacy S held shadow (`S, SM, SR, SF, SD, SFD`). Mutually exclusive with `want_k`.
    pub(crate) want_s: bool,
    /// Arm requests M4 mirror tile culling on a `nora*` route (`M, SM, KM, KFM, KFRM`).
    pub(crate) want_m: bool,
    /// Frame asks for the second material library (`F, FM, KFM, KFRM`, etc.).
    pub(crate) want_f: bool,
    /// Frame is eligible for K (clear sunny daytime balanced RT flight; `use_shared_low`).
    pub(crate) clear_day: bool,
    /// Frame is eligible for legacy S (original `lab244` daytime predicate).
    pub(crate) shadow_day: bool,
    /// Frame is eligible for M4 (`use_mirror_taps`: clear day/dusk Arc07 exterior RT).
    pub(crate) mirror_eligible: bool,
    /// Specialized daylight library is active (`self.daylight.is_some() && use_daylight`).
    pub(crate) specialized: bool,
    /// Clear dusk specialization is active (`self.clear_dusk.is_some() && use_clear_dusk`).
    pub(crate) clear_dusk: bool,
    /// `self.shared_low.is_some()` (K pipelines compiled).
    pub(crate) k_pipes_ready: bool,
    /// `self.rival.is_some()` (F / second library compiled for both day and dusk).
    pub(crate) f_rival_ready: bool,
    /// `self.banks.is_some()` (M4 survey banks built from loaded heights).
    pub(crate) m_banks_ready: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct BlendDecision {
    pub(crate) foliage: FoliageMode,
    pub(crate) use_rival: bool,
    pub(crate) allow_mirror: bool,
    pub(crate) refused: bool,
}

/// Single coherent per-frame selector for `A / M / F / FM / K / KR / KM / KFM / KFRM` and legacy `S*`.
///
/// - When `!want_k`, reproduces `lab244` exactly.
/// - When `want_k`, NEVER returns `ShadowS`. K is active only in clear sunny daytime (`clear_day`,
///   and for `want_m` combinations also `mirror_eligible`). Inside that window, ALL requested
///   components (`K`, plus `M` if `want_m`, plus `F` if `want_f`) must be ready; otherwise the
///   entire frame atomically falls back to `OriginalA` with `use_rival = false`,
///   `allow_mirror = false`, and `refused = true` (zero silent degradation).
/// - Outside K's clear-day window (e.g. Clear Dusk, Sunset, Night, rain/fog, map, preview, eco),
///   K is OFF (`OriginalA`) while any active non-K components (`M`/`F`) still refuse atomically
///   if their required resources failed to initialize.
pub(crate) fn select_blend(i: BlendInput) -> BlendDecision {
    if !i.want_k {
        let foliage = if i.want_s && i.shadow_day {
            FoliageMode::ShadowS
        } else {
            FoliageMode::OriginalA
        };
        return BlendDecision {
            foliage,
            use_rival: i.specialized && i.want_f && i.f_rival_ready,
            allow_mirror: i.want_m && i.m_banks_ready && i.mirror_eligible,
            refused: false,
        };
    }

    let k_window = i.clear_day && (!i.want_m || i.mirror_eligible);
    if k_window {
        let k_ok = i.k_pipes_ready && i.specialized && !i.clear_dusk;
        let m_ok = !i.want_m || i.m_banks_ready;
        let f_ok = !i.want_f || (i.specialized && i.f_rival_ready);
        if k_ok && m_ok && f_ok {
            BlendDecision {
                foliage: FoliageMode::SharedK,
                use_rival: i.want_f,
                allow_mirror: i.want_m,
                refused: false,
            }
        } else {
            BlendDecision {
                foliage: FoliageMode::OriginalA,
                use_rival: false,
                allow_mirror: false,
                refused: true,
            }
        }
    } else {
        let m_window = i.want_m && i.mirror_eligible;
        let f_window = i.want_f && i.specialized;
        if (m_window && !i.m_banks_ready) || (f_window && !i.f_rival_ready) {
            BlendDecision {
                foliage: FoliageMode::OriginalA,
                use_rival: false,
                allow_mirror: false,
                refused: true,
            }
        } else {
            BlendDecision {
                foliage: FoliageMode::OriginalA,
                use_rival: f_window && i.f_rival_ready,
                allow_mirror: m_window && i.m_banks_ready,
                refused: false,
            }
        }
    }
}

/// Position and base reach of every `< 4 m` plant thinned by `grove_vs` and `leaf_vs`.
pub(crate) fn list(plants: &[Vertex]) -> Vec<[f32; 4]> {
    plants
        .iter()
        .filter(|v| v.n[0] < 4.)
        .map(|v| [v.p[0], v.p[1], v.p[2], 940. * (0.68 + 0.32 * v.paint[2])])
        .collect()
}

/// Conservative frustum check for a low plant `p` (world space) and its shadow cast down-sun.
/// `origin` is `s.p` (the origin of `v.vp`). Altitude-adaptive `fall` reaches sea level (-16 m)
/// from ridges/cliffs up to 1420 m elevation (fixing sync5 V2).
pub(super) fn sees(sides: &[Vec4; 4], sun: Vec3, origin: Vec3, p: Vec3) -> bool {
    let fall = ((p.y + 16.) / sun.y.max(0.05)).clamp(FALL_MIN, FALL_MAX);
    sees_with_fall(sides, sun, origin, p, fall)
}

fn sees_with_fall(sides: &[Vec4; 4], sun: Vec3, origin: Vec3, p: Vec3, fall: f32) -> bool {
    let rel = p - origin;
    let end = rel - sun * fall;
    sides
        .iter()
        .all(|s| s.dot(rel.extend(1.)).max(s.dot(end.extend(1.))) >= -SIZE)
}

fn shown_with_margin(plant: &[f32; 4], hub: Vec3, margin: f32) -> bool {
    Vec3::new(plant[0], plant[1], plant[2]).distance(hub) <= plant[3] + margin
}

fn shown(plant: &[f32; 4], hub: Vec3) -> bool {
    shown_with_margin(plant, hub, MARGIN)
}

/// Returns true if moving the shared hub from `old` to `new` would switch at least `CAP`
/// visible low plants (or if a tile in the thinning band lacks its per-plant list, e.g.
/// after a hot switch, in which case we conservatively renew rather than going blind).
pub(super) fn crowd<'a>(
    tiles: impl Iterator<Item = (&'a [Vec3; 2], &'a [[f32; 4]])>,
    old: Vec3,
    new: Vec3,
    sees: impl Fn(Vec3) -> bool,
) -> bool {
    let mut switches = 0usize;
    for (b, plants) in tiles {
        if same(b, old, new, MARGIN) {
            continue;
        }
        if plants.is_empty() {
            return true;
        }
        for p in plants {
            if shown(p, old) != shown(p, new) && sees(Vec3::new(p[0], p[1], p[2])) {
                switches += 1;
                if switches >= CAP {
                    return true;
                }
            }
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::super::leaf_hold::{low_bounds, LeafHold};
    use super::*;
    use crate::period::TimeOfDay;
    use glam::Mat4;

    fn noise(seed: &mut u32) -> f32 {
        *seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (*seed >> 8) as f32 / 16777216. * 2. - 1.
    }

    fn sun_basis(sun: Vec3) -> [Vec3; 3] {
        let right = sun.cross(Vec3::Y).normalize();
        [right, right.cross(sun), sun]
    }

    fn snap_a_world(sun: Vec3, eye: Vec3) -> Vec3 {
        let a = sun_basis(sun);
        let c = super::super::super::frame::leaf_center(sun, eye, 12.);
        a[0] * c[0] + a[1] * c[1] + a[2] * c[2]
    }

    #[test]
    fn constants_cover_a_grid_and_submission() {
        let grid_exact = 6. * 3_f32.sqrt();
        assert!((GRID_A_MAX - grid_exact).abs() < 1e-5);
        assert!(AHEAD < KEEP);
        assert!(KEEP + grid_exact + 0.05 < MARGIN);
        assert!(KEEP + MARGIN + 0.1 < FARTHER);
        assert!(940. + FARTHER < 1240., "stays inside CROWN_END");
        let s = include_str!("../../shaders/grove.wgsl");
        assert!(s.contains("select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant)"));
        assert!(940. + FARTHER + 1000. < super::super::super::geometry::DETAIL);
    }

    /// Reproduces Astra's exact R6 counterexample plus 3D corner and submission negative controls.
    #[test]
    fn astra_counterexample_and_margin_negative_controls() {
        let sun = TimeOfDay::Day.sun();
        let a = sun_basis(sun);
        let from_sun = |x: f32, y: f32, z: f32| a[0] * x + a[1] * y + a[2] * z;

        let p_world = from_sun(698., 84., 60.);
        let plant = [p_world.x, p_world.y, p_world.z, 700.];
        let bounds = [p_world, p_world];
        let eye0 = from_sun(-29., 84., 60.);
        let eye1 = from_sun(-5.5, 84., 60.);

        let a_hub = snap_a_world(sun, eye1);
        assert!(p_world.distance(a_hub) <= plant[3], "A must cast shadow");
        assert!(p_world.distance(eye1) > plant[3], "A body is absent (orphan shadow)");

        let k0 = LeafHold::shared(None, sun, eye0, |_| false, |_| false, |_, _| false);
        let k1 = LeafHold::shared(
            Some(k0),
            sun,
            eye1,
            |_| false,
            |hub| same(&bounds, eye1, hub, MARGIN),
            |old, new| crowd([(&bounds, [plant].as_slice())].into_iter(), old, new, |_| true),
        );
        assert_eq!(k1.hub, eye0);
        assert!(shown(&plant, k1.hub), "K must keep Astra counterexample plant+shadow");
        assert!(p_world.distance(eye1) <= plant[3] + FARTHER);
        assert!(!shown_with_margin(&plant, k1.hub, 24.05));

        let p_harb = Vec3::new(855.016, 5.967, -2683.618);
        let harb = [p_harb.x, p_harb.y, p_harb.z, 672.791];
        let hb = [p_harb, p_harb];
        let e0 = Vec3::new(1112.6708, 88.6995, -2071.0596);
        let e1 = Vec3::new(1116.9030, 90.0584, -2060.9976);
        assert!(p_harb.distance(snap_a_world(sun, e1)) <= harb[3], "A casts harbour shadow on frame 1");
        assert!(p_harb.distance(e1) > harb[3], "A harbour body is absent on frame 1");
        let h0 = LeafHold::shared(None, sun, e0, |_| false, |_| false, |_, _| false);
        let h1 = LeafHold::shared(
            Some(h0),
            sun,
            e1,
            |_| false,
            |hub| same(&hb, e1, hub, MARGIN),
            |_, _| false,
        );
        assert_ne!(h1.hub, e0, "120 m cell step must renew hub");
        assert!(shown(&harb, h1.hub), "K7n MARGIN=34.5 keeps leaf6a harbour counterexample");
        assert!(!shown_with_margin(&harb, h1.hub, 24.05), "R6 MARGIN=24.05 drops leaf6a harbour shadow");

        let diag = (a[0] + a[1] + a[2]).normalize();
        let eye_corner = (a[0] + a[1] + a[2]) * (-5.999);
        let c_a_corner = snap_a_world(sun, eye_corner);
        assert!(c_a_corner.length() < 1e-3, "snaps to sun-space origin");
        let hub_worst = eye_corner - diag * KEEP;
        let p_diag = c_a_corner + diag * 700.;
        let diag_plant = [p_diag.x, p_diag.y, p_diag.z, 700.];
        assert!(p_diag.distance(c_a_corner) <= 700.001);
        assert!(shown(&diag_plant, hub_worst), "MARGIN=34.5 covers 3D corner");
        assert!(!shown_with_margin(&diag_plant, hub_worst, 34.30), "34.30 < KEEP+6*sqrt(3) must fail");

        let max_eye_dist = 940. + MARGIN + KEEP;
        assert!(max_eye_dist > 940. + 48.2);
        assert!(max_eye_dist < 940. + FARTHER);
    }

    /// Cruise, crawl, full stop, hover, reverse, and camera cut: zero plants OR shadows
    /// that A draws are ever lost, and every plant drawn by K is submitted by Geometry::grove.
    #[test]
    fn nothing_a_draws_body_or_shadow_is_lost() {
        let sun = TimeOfDay::Day.sun();
        let seed = &mut 7;
        let mut eye = Vec3::new(9000., 420., -7000.);
        let plants: Vec<[f32; 4]> = (0..3000)
            .map(|_| {
                let p = eye
                    + Vec3::new(
                        noise(seed) * 1500.,
                        noise(seed) * 60. - 380.,
                        noise(seed) * 1500.,
                    );
                [p.x, p.y, p.z, 940. * (0.84 + 0.16 * noise(seed))]
            })
            .collect();
        let bounds = plants.iter().fold([Vec3::MAX, Vec3::MIN], |[lo, hi], p| {
            let p = Vec3::new(p[0], p[1], p[2]);
            [lo.min(p), hi.max(p)]
        });
        let tiles = || [(&bounds, plants.as_slice())].into_iter();
        let mut last: Option<LeafHold> = None;
        let (mut renewed, mut body_slack, mut a_shadow_slack) = (0, f32::MAX, f32::MAX);
        for n in 0..900 {
            let step = [10., 0.3, 0., -10., 0.02, 10.][n / 150];
            eye += Vec3::new(step, 0.1 * noise(seed), step * 0.4 * noise(seed));
            if n == 700 {
                eye.x += 400.;
            }
            let now = LeafHold::shared(
                last,
                sun,
                eye,
                |_| false,
                |hub| same(&bounds, eye, hub, MARGIN),
                |old, new| crowd(tiles(), old, new, |_| true),
            );
            assert!(now.hub.distance(eye) <= KEEP || same(&bounds, eye, now.hub, MARGIN));
            let a_hub = snap_a_world(sun, eye);
            for p in &plants {
                let pt = Vec3::new(p[0], p[1], p[2]);
                let d_eye = pt.distance(eye);
                let d_a = pt.distance(a_hub);
                let d_hub = pt.distance(now.hub);
                if d_eye <= p[3] {
                    assert!(shown(p, now.hub), "A body lost in frame {n}");
                    body_slack = body_slack.min(p[3] + MARGIN - d_hub);
                }
                if d_a <= p[3] {
                    assert!(shown(p, now.hub), "A shadow lost in frame {n}");
                    a_shadow_slack = a_shadow_slack.min(p[3] + MARGIN - d_hub);
                }
                if shown(p, now.hub) {
                    assert!(d_eye <= p[3] + FARTHER, "not submitted in frame {n}");
                }
            }
            renewed += usize::from(last.is_some_and(|l| l.hub != now.hub));
            last = Some(now);
        }
        assert!(body_slack < 25. && a_shadow_slack < 15., "{body_slack} {a_shadow_slack}");
        assert!(renewed > 20 && renewed < 600, "{renewed}");
    }

    /// Exhaustive state-machine proof for blend246:
    /// 1. When K is off (`A, M, F, FM, S, SM`), `select_blend` matches `lab244` exactly.
    /// 2. When K is on (`K, KR, KM, KFM, KFRM`), it NEVER returns `ShadowS`.
    /// 3. On clear sunny daytime, ANY missing component (`K`, `M`, `F`, `daylight`) triggers atomic
    ///    rejection (`OriginalA`, `use_rival = false`, `allow_mirror = false`, `refused = true`)
    ///    with ZERO silent degradation into a partial combination.
    /// 4. Outside clear sunny daytime (Dusk, rain/fog, etc.), K stays off (`OriginalA`) while M/F
    ///    follow 244 semantics and still refuse atomically if their own resources failed.
    #[test]
    fn blend_decision_never_silently_degrades_or_falls_back_to_s() {
        let base_day = BlendInput {
            want_k: false,
            want_s: false,
            want_m: false,
            want_f: false,
            clear_day: true,
            shadow_day: true,
            mirror_eligible: true,
            specialized: true,
            clear_dusk: false,
            k_pipes_ready: true,
            f_rival_ready: true,
            m_banks_ready: true,
        };

        // 1. Healthy clear day across all key arms.
        for (name, want_k, want_s, want_m, want_f, expect) in [
            ("A", false, false, false, false, BlendDecision { foliage: FoliageMode::OriginalA, use_rival: false, allow_mirror: false, refused: false }),
            ("M", false, false, true, false, BlendDecision { foliage: FoliageMode::OriginalA, use_rival: false, allow_mirror: true, refused: false }),
            ("F", false, false, false, true, BlendDecision { foliage: FoliageMode::OriginalA, use_rival: true, allow_mirror: false, refused: false }),
            ("FM", false, false, true, true, BlendDecision { foliage: FoliageMode::OriginalA, use_rival: true, allow_mirror: true, refused: false }),
            ("S", false, true, false, false, BlendDecision { foliage: FoliageMode::ShadowS, use_rival: false, allow_mirror: false, refused: false }),
            ("K", true, false, false, false, BlendDecision { foliage: FoliageMode::SharedK, use_rival: false, allow_mirror: false, refused: false }),
            ("KM", true, false, true, false, BlendDecision { foliage: FoliageMode::SharedK, use_rival: false, allow_mirror: true, refused: false }),
            ("KFM", true, false, true, true, BlendDecision { foliage: FoliageMode::SharedK, use_rival: true, allow_mirror: true, refused: false }),
        ] {
            let got = select_blend(BlendInput { want_k, want_s, want_m, want_f, ..base_day });
            assert_eq!(got, expect, "healthy clear day {name}");
        }

        // 2. Single-fault injections on K / KM / KFM / KFRM: must reject atomically back to A, never S.
        let rejected_a = BlendDecision {
            foliage: FoliageMode::OriginalA,
            use_rival: false,
            allow_mirror: false,
            refused: true,
        };
        for (name, want_m, want_f) in [("K", false, false), ("KM", true, false), ("KFM", true, true)] {
            let arm = BlendInput { want_k: true, want_m, want_f, ..base_day };
            // K pipelines missing (even if want_s were mistakenly true, never ShadowS).
            assert_eq!(select_blend(BlendInput { k_pipes_ready: false, want_s: true, ..arm }), rejected_a, "{name} no k_pipes");
            // Daylight library missing.
            assert_eq!(select_blend(BlendInput { specialized: false, ..arm }), rejected_a, "{name} no daylight");
            // Clear dusk flag mismatch on a clear_day frame.
            assert_eq!(select_blend(BlendInput { clear_dusk: true, ..arm }), rejected_a, "{name} clear_dusk mismatch");
            // M banks missing: must reject KM / KFM atomically (not degrade to K or KF).
            let no_m = select_blend(BlendInput { m_banks_ready: false, ..arm });
            assert_eq!(no_m, if want_m { rejected_a } else { select_blend(arm) }, "{name} no banks");
            // F rival missing: must reject KFM atomically (not degrade to KM or K or M).
            let no_f = select_blend(BlendInput { f_rival_ready: false, ..arm });
            assert_eq!(no_f, if want_f { rejected_a } else { select_blend(arm) }, "{name} no rival");
        }

        // 3. Clear Dusk (`clear_day = false`, `clear_dusk = true`, `mirror_eligible = true`):
        //    K is OFF (matches 244 A / M / FM), and missing M or F still refuses atomically.
        let dusk = BlendInput {
            clear_day: false,
            shadow_day: false,
            clear_dusk: true,
            ..base_day
        };
        assert_eq!(
            select_blend(BlendInput { want_k: true, ..dusk }),
            BlendDecision { foliage: FoliageMode::OriginalA, use_rival: false, allow_mirror: false, refused: false }
        );
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, ..dusk }),
            BlendDecision { foliage: FoliageMode::OriginalA, use_rival: false, allow_mirror: true, refused: false }
        );
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, want_f: true, ..dusk }),
            BlendDecision { foliage: FoliageMode::OriginalA, use_rival: true, allow_mirror: true, refused: false }
        );
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, want_f: true, f_rival_ready: false, ..dusk }),
            rejected_a
        );
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, want_f: true, m_banks_ready: false, ..dusk }),
            rejected_a
        );

        // 4. Non-clear daytime (rain/fog) or cockpit/full_mirror on KM/KFM: K stays off, never half-enables.
        let rainy_day = BlendInput { clear_day: false, mirror_eligible: false, ..base_day };
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, want_f: true, ..rainy_day }),
            BlendDecision { foliage: FoliageMode::OriginalA, use_rival: true, allow_mirror: false, refused: false }
        );
        let cockpit_day = BlendInput { mirror_eligible: false, ..base_day };
        assert_eq!(
            select_blend(BlendInput { want_k: true, want_m: true, ..cockpit_day }),
            BlendDecision { foliage: FoliageMode::OriginalA, use_rival: false, allow_mirror: false, refused: false }
        );

        // 5. Exhaustive invariant sweep over all 2^11 states with `want_k = true`:
        //    NEVER returns ShadowS; NEVER returns SharedK outside clear_day or without all required parts;
        //    NEVER returns refused=true with any active K/M/F feature.
        for bits in 0..(1u32 << 11) {
            let b = |k: u32| (bits >> k) & 1 != 0;
            let input = BlendInput {
                want_k: true,
                want_s: b(0),
                want_m: b(1),
                want_f: b(2),
                clear_day: b(3),
                shadow_day: b(4),
                mirror_eligible: b(5),
                specialized: b(6),
                clear_dusk: b(7),
                k_pipes_ready: b(8),
                f_rival_ready: b(9),
                m_banks_ready: b(10),
            };
            let d = select_blend(input);
            assert_ne!(d.foliage, FoliageMode::ShadowS);
            if d.refused {
                assert_eq!((d.foliage, d.use_rival, d.allow_mirror), (FoliageMode::OriginalA, false, false));
            }
            if d.foliage == FoliageMode::SharedK {
                assert!(input.clear_day && input.k_pipes_ready && input.specialized && !input.clear_dusk);
                assert_eq!(d.allow_mirror, input.want_m);
                assert_eq!(d.use_rival, input.want_f);
                if input.want_m {
                    assert!(input.mirror_eligible && input.m_banks_ready);
                }
                if input.want_f {
                    assert!(input.f_rival_ready);
                }
            }
        }
    }

    #[test]
    fn a_full_crowd_or_hot_switched_empty_tile_renews_the_hub() {
        let x = 680. + MARGIN + 6.;
        let row = |n: usize| -> Vec<[f32; 4]> {
            (0..n).map(|i| [x, 0., i as f32, 680.]).collect()
        };
        let bounds = [Vec3::new(x - 10., 0., 0.), Vec3::new(x + 10., 0., 40.)];
        let ask = |n: usize, new: f32, seen: bool| {
            crowd(
                [(&bounds, row(n).as_slice())].into_iter(),
                Vec3::ZERO,
                Vec3::X * new,
                |_| seen,
            )
        };
        assert!(ask(CAP, 19., true));
        assert!(!ask(CAP - 1, 19., true), "one less may wait");
        assert!(!ask(CAP, 19., false), "out of view");
        assert!(!ask(CAP, 1., true), "still the same plants");
        assert!(crowd(
            [(&bounds, [].as_slice())].into_iter(),
            Vec3::ZERO,
            Vec3::X * 19.,
            |_| false,
        ));
    }

    /// Reproduces sync5 V2: a ridge shrub at y = 270 m above the top frustum plane casts
    /// a shadow onto sea level (y = 0) inside the viewport; adaptive fall catches it while
    /// fixed 128 m misses it (negative control).
    #[test]
    fn cliff_shadow_is_seen_beyond_128m() {
        let sun = TimeOfDay::Day.sun();
        let eye = Vec3::new(0., 200., 0.);
        let vp = Mat4::perspective_infinite_reverse_rh(39_f32.to_radians(), 2853. / 2007., 0.15)
            * Mat4::look_at_rh(eye, Vec3::new(0., -180., -900.), Vec3::Y);
        let m = vp.transpose();
        let w = m.w_axis;
        let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
            .map(|p| p / p.truncate().length().max(1e-5));
        let shadow_hit = Vec3::new(0., 0., -900.);
        let cliff_shrub = shadow_hit + sun * 350.;
        assert!(cliff_shrub.y > 250.);
        assert!(!sees_with_fall(&sides, sun, Vec3::ZERO, cliff_shrub, FALL_MIN), "fixed 128 m negative control");
        assert!(sees(&sides, sun, Vec3::ZERO, cliff_shrub));
    }

    #[test]
    fn tile_stream_piggybacks_and_mode_switch_and_cross_route_reset() {
        let sun = TimeOfDay::Day.sun();
        let eye0 = Vec3::new(1000., 200., -2000.);
        let eye1 = eye0 + Vec3::X * 8.;
        let s0 = LeafHold::follow(None, sun, eye0, |_| false);
        let s1 = LeafHold::follow(Some(s0), sun, eye1, |_| false);
        let k_from_s = LeafHold::shared(Some(s1), sun, eye1 + Vec3::X * 4., |_| false, |_| true, |_, _| false);
        assert_eq!(k_from_s.hub, eye1 + Vec3::X * 4.);
        let s_from_k = LeafHold::follow(Some(k_from_s), sun, eye1 + Vec3::X * 6., |_| true);
        assert_eq!(s_from_k.hub, eye1 + Vec3::X * 6.);
        let far_route = eye0 + Vec3::Z * 500.;
        let k_cut = LeafHold::shared(Some(k_from_s), sun, far_route, |_| false, |_| true, |_, _| false);
        assert_eq!(k_cut.hub, far_route);
        let k0 = LeafHold::shared(None, sun, eye0, |_| false, |_| true, |_, _| false);
        let k_keep = LeafHold::shared(Some(k0), sun, eye1, |_| false, |_| true, |_, _| false);
        assert_eq!(k_keep.hub, eye0);
        let k_stream = LeafHold::shared(Some(k0), sun, eye1, |_| true, |_| true, |_, _| false);
        assert_ne!(k_stream.hub, eye0);
        assert!(k_stream.hub.distance(eye1) <= AHEAD + 1e-3);
    }

    /// Verifies shader orthogonality for K + M + F:
    /// - `daylight.metal` (A) is untouched (`!low_gone && !facade_landscape`).
    /// - `daylight_shared.metal` (K) adds only `low_gone` (3 occurrences), keeps all hardware RT
    ///   queries and the M4 `sea_fs` mirror contract intact.
    /// - `daylight_f.metal` (F) keeps all hardware RT queries intact, does not touch `low_gone`,
    ///   and leaves `grove_vs`/`tree_fs`/`leaf_vs`/`leaf_fs` free of `facade_landscape`.
    /// - `lighting.wgsl` carries the `g.leaf_center.w>.5` eye-hub hook and mirror skip guard.
    #[test]
    fn blend_libraries_preserve_rt_mirror_and_facade_orthogonality() {
        let a = include_str!(concat!(env!("OUT_DIR"), "/daylight.metal"));
        let k = include_str!(concat!(env!("OUT_DIR"), "/daylight_shared.metal"));
        let f = include_str!(concat!(env!("OUT_DIR"), "/daylight_f.metal"));
        let wgsl = include_str!("lighting.wgsl");

        assert!(wgsl.contains("if g.leaf_center.w>.5 {hub=g.eye.xyz;}"));
        assert!(wgsl.contains("g.origin.w>.5"));
        assert!(!a.contains("low_gone") && !a.contains("facade_landscape"));
        assert_eq!(k.matches("low_gone(").count(), 3, "one definition, two calls");
        assert!(!k.contains("facade_landscape") && !k.contains("detail_clear"));
        assert!(f.starts_with("// pick240 F\n") && f.contains("facade_landscape("));
        assert!(!f.contains("low_gone(") && !f.contains("detail_clear("));

        for (label, text) in [("K", k), ("F", f)] {
            for word in [
                "tracer.intersect(",
                "opaque.intersect(",
                "intersection_query<triangle_data>",
                "accept_any_intersection(true)",
                "fragment ",
                "vertex ",
                "discard_fragment()",
            ] {
                assert!(a.contains(word), "{word}");
                assert_eq!(text.matches(word).count(), a.matches(word).count(), "{label} {word}");
            }
            let sea = text.split_once("fragment sea_fsOutput sea_fs(").unwrap().1
                .split_once("\n}\n").unwrap().0;
            assert_eq!(sea.matches("reflected.sample(repeat_samp,").count(), 4, "{label} sea_fs taps");
            for constant in ["0.079", "0.134", "0.002", "0.998"] {
                assert!(sea.contains(constant), "{label} sea_fs {constant}");
            }
        }

        // Verify F's tree/leaf entry points do not call facade_landscape or facade_forward.
        for marker in [
            "vertex grove_vsOutput grove_vs(",
            "fragment tree_fsOutput tree_fs(",
            "vertex leaf_vsOutput leaf_vs(",
            "fragment void leaf_fs(",
        ] {
            let body = f.split_once(marker).unwrap_or_else(|| panic!("missing {marker}")).1
                .split_once("\n}\n").unwrap().0;
            assert!(!body.contains("facade_landscape") && !body.contains("facade_forward"), "{marker}");
        }
    }

    #[test]
    fn list_holds_low_plants_only() {
        let mut v: Vertex = bytemuck::Zeroable::zeroed();
        v.n[0] = 4.;
        assert!(list(&[v]).is_empty() && low_bounds(&[v]).is_none());
        v.n[0] = 3.9;
        v.paint[2] = 1.;
        assert_eq!(list(&[v]).len(), 1);
        assert!((list(&[v])[0][3] - 940.).abs() < 0.01);
    }
}
