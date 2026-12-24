//! Arm K / KR (R7 · iosshadow7n): shared conservative culling hub for `< 4 m` low vegetation
//! and its foliage shadows, strictly superset of BOTH A's plant bodies AND A's 12 m grid shadows.
//!
//! Why `MARGIN = 34.5 m` (fixing Astra's R6 counterexample):
//! - Original A thins plant bodies from `eye` (`||p - eye|| <= reach`), and thins foliage shadows
//!   from A's 12 m sun-space snapped grid `c_A` (`||p - c_A|| <= reach`), where
//!   `||c_A - eye|| <= 6 * sqrt(3) = 10.392305 m`.
//! - Therefore, to guarantee strictly "never drop ANY plant body OR ANY shadow that A draws"
//!   (pairing A's occasional 12 m early orphan shadows rather than dropping them), a shared hub
//!   kept within `KEEP = 24.0 m` of `eye` must satisfy:
//!       `||p - hub|| <= ||p - c_A|| + ||c_A - eye|| + ||eye - hub|| <= reach + 6*sqrt(3) + KEEP`
//!   so `MARGIN >= KEEP + 6*sqrt(3) + float_slack = 34.392305 + float_slack`.
//!   `MARGIN = 34.5 m` leaves `10.77 cm` slack (> 55x worst-case ~2 mm f32 ULP at 24 km).
//! - Any plant kept by `hub` lies within `||p - eye|| <= reach + MARGIN + KEEP = reach + 58.5 m`,
//!   so `Geometry::grove` expands `< 4 m` submission by `FARTHER = 58.7 m` (`998.7 m < CROWN_END 1240 m`).
//! - Fallback invariant: if arm K/KR's pipelines fail to compile or are unavailable, `select_mode`
//!   ALWAYS forces fallback to `OriginalA` (never `ShadowS`) and marks `refused = true`.
use super::leaf_hold::same;
use crate::world::Vertex;
use glam::{Vec3, Vec4};

/// Greatest distance from the camera to a hub whose choice still matters.
pub(crate) const KEEP: f32 = 24.;
/// Maximum 3D displacement of A's 12 m sun-space snapped centre: 6 * sqrt(3).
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

/// Selects the active foliage shadow mode and whether arm K/KR was refused.
/// When arm K/KR is requested on an eligible Day frame but its pipelines are unavailable,
/// this ALWAYS forces fallback to `OriginalA` (never `ShadowS`) and sets `refused = true`.
pub(crate) fn select_mode(
    shared_arm: bool,
    pipes_ready: bool,
    shadow_arm: bool,
    day_eligible: bool,
) -> (FoliageMode, bool) {
    if !day_eligible {
        return (FoliageMode::OriginalA, false);
    }
    if shared_arm {
        if pipes_ready {
            (FoliageMode::SharedK, false)
        } else {
            (FoliageMode::OriginalA, true)
        }
    } else if shadow_arm {
        (FoliageMode::ShadowS, false)
    } else {
        (FoliageMode::OriginalA, false)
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

        // Astra's exact counterexample: (y, z) = (84, 60), plant at x = 698, R = 700,
        // camera moves x = -29 -> -5.5 with unchanged tiles.
        let p_world = from_sun(698., 84., 60.);
        let plant = [p_world.x, p_world.y, p_world.z, 700.];
        let bounds = [p_world, p_world];
        let eye0 = from_sun(-29., 84., 60.);
        let eye1 = from_sun(-5.5, 84., 60.);

        // In A: eye1 snaps to x = 0 -> A casts shadow (698 <= 700), though A body is absent (703.5 > 700).
        let a_hub = snap_a_world(sun, eye1);
        assert!(p_world.distance(a_hub) <= plant[3], "A must cast shadow");
        assert!(p_world.distance(eye1) > plant[3], "A body is absent (orphan shadow)");

        // In K: 120 m centre stays, displacement 23.5 < KEEP=24 and crowd=1 < 20 -> hub remains eye0.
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
        // Positive check: MARGIN = 34.5 keeps plant (727 <= 734.5) and pairs A's shadow.
        assert!(shown(&plant, k1.hub), "K must keep Astra counterexample plant+shadow");
        assert!(p_world.distance(eye1) <= plant[3] + FARTHER);

        // Negative control 1a: R6 MARGIN = 24.05 drops this A shadow (727 > 724.05).
        assert!(!shown_with_margin(&plant, k1.hub, 24.05));

        // leaf6a/report.md exact 2-frame Harbour shrub counterexample (120 m centre step + 19.2 m lead):
        // P = (855.016, 5.967, -2683.618), R = 672.791 m; E0 -> E1 steps 120 m cell (65.6 > HOLD 64).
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

        // Negative control 1b: 3D diagonal worst-case corner proves any margin < KEEP + 6*sqrt(3) fails.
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

        // Negative control 1c: max drawn plant eye-distance exceeds old FARTHER=48.2, fits FARTHER=58.7.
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

    /// Fallback negative control: failing K/KR MUST fall back to OriginalA (NEVER ShadowS) and set refused=true.
    #[test]
    fn fallback_always_returns_a_never_s() {
        for shared_arm in [false, true] {
            for pipes_ready in [false, true] {
                for shadow_arm in [false, true] {
                    for day_eligible in [false, true] {
                        let (mode, refused) =
                            select_mode(shared_arm, pipes_ready, shadow_arm, day_eligible);
                        if !day_eligible {
                            assert_eq!((mode, refused), (FoliageMode::OriginalA, false));
                        } else if shared_arm {
                            if pipes_ready {
                                assert_eq!((mode, refused), (FoliageMode::SharedK, false));
                            } else {
                                // Negative control: never ShadowS!
                                assert_eq!((mode, refused), (FoliageMode::OriginalA, true));
                                assert_ne!(mode, FoliageMode::ShadowS);
                            }
                        } else if shadow_arm {
                            assert_eq!((mode, refused), (FoliageMode::ShadowS, false));
                        } else {
                            assert_eq!((mode, refused), (FoliageMode::OriginalA, false));
                        }
                    }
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
        // Hot-switch safety (sync5 V3): non-empty bounds with empty plant list never goes blind.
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
        // S -> K mode switch resets hub to eye rather than keeping S's state.
        let s0 = LeafHold::follow(None, sun, eye0, |_| false);
        let s1 = LeafHold::follow(Some(s0), sun, eye1, |_| false);
        let k_from_s = LeafHold::shared(Some(s1), sun, eye1 + Vec3::X * 4., |_| false, |_| true, |_, _| false);
        assert_eq!(k_from_s.hub, eye1 + Vec3::X * 4.);
        // K -> S mode switch also resets cleanly.
        let s_from_k = LeafHold::follow(Some(k_from_s), sun, eye1 + Vec3::X * 6., |_| true);
        assert_eq!(s_from_k.hub, eye1 + Vec3::X * 6.);
        // Cross-route cut (> 120 m) resets cleanly.
        let far_route = eye0 + Vec3::Z * 500.;
        let k_cut = LeafHold::shared(Some(k_from_s), sun, far_route, |_| false, |_| true, |_, _| false);
        assert_eq!(k_cut.hub, far_route);
        // Streaming tile change piggybacks hub renewal onto the already-forced redraw.
        let k0 = LeafHold::shared(None, sun, eye0, |_| false, |_| true, |_, _| false);
        let k_keep = LeafHold::shared(Some(k0), sun, eye1, |_| false, |_| true, |_, _| false);
        assert_eq!(k_keep.hub, eye0);
        let k_stream = LeafHold::shared(Some(k0), sun, eye1, |_| true, |_| true, |_, _| false);
        assert_ne!(k_stream.hub, eye0);
        assert!(k_stream.hub.distance(eye1) <= AHEAD + 1e-3);
    }

    /// Arm A's daylight library is untouched; daylight_shared differs only in `< 4 m` thinning.
    #[test]
    fn library_differs_in_the_thinning_only() {
        let a = include_str!(concat!(env!("OUT_DIR"), "/daylight.metal"));
        let b = include_str!(concat!(env!("OUT_DIR"), "/daylight_shared.metal"));
        assert!(!a.contains("low_gone"));
        assert_eq!(b.matches("low_gone(").count(), 3, "one definition, two calls");
        for word in [
            "tracer.intersect(",
            "opaque.intersect(",
            "fragment ",
            "vertex ",
            "discard_fragment()",
        ] {
            assert!(a.contains(word), "{word}");
            assert_eq!(a.matches(word).count(), b.matches(word).count(), "{word}");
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
