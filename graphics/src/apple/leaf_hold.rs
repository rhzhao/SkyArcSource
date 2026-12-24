//! Placement of the day canopy shadow map between redraws.
//!
//! The map and the thinning of low plants need different cadences. All crowns
//! only need the map to cover their receivers, so its centre moves in 120 m
//! steps: whole texels, hence the same texel grid. Plants below 4 m vanish
//! 639..940 m from the camera and their shadows must vanish with them. They
//! are thinned from `hub`, which keeps the worst error of the 12 m grid.
//! Both values are part of the cache key, and survive a cache invalidation:
//! a forced redraw in the same frame gives the same map. Any frame that does
//! not use this path ends the history, so the next one starts from the camera.
use crate::world::Vertex;
use glam::Vec3;

/// Map centre step (1 m texels) and the error at which the centre moves.
/// The 4 m between HOLD and STEP / 2 absorb a camera swaying on a cell edge.
const STEP: f32 = 120.;
const HOLD: f32 = 64.;
/// Centre the depth range this far sunward of the eye, so that the larger step
/// never loses a caster that the 12 m grid (2048 - 6 m) would have kept.
const RISE: f32 = HOLD;
/// Half a diagonal of the former 12 m cell, 6 * sqrt(3) = 10.392.
const LOW: f32 = 10.39;
/// Greatest distance of a newly placed hub, clear of LOW after rounding.
const NEAR: f32 = 10.3;
/// A new hub lies up to four frames of camera motion ahead, never more than
/// LEAD. A swaying or slowly turning camera thus gets next to no lead, and one
/// that turns back has a margin of LOW - LEAD before the next redraw.
const LEAD: f32 = 8.;
/// Farthest move of the hub in one frame: a whole diagonal of the 12 m cell,
/// 20.785 m, as before. More low shadows must not switch at once.
const JUMP: f32 = 20.78;
/// Camera motion in one frame that counts as a cut, such as a looped replay.
const CUT: f32 = 120.;
/// Drawn half extent: HOLD + CROWN_END + CROWN + filter = 1340 m at most.
pub(crate) const HALF: u16 = 1344;
/// Size of the foliage texture, 1 m per texel.
pub(crate) const SIDE: u16 = 3072;
/// Former caster radius, plus the greatest distance from eye to map centre.
const CASTERS: f32 = 2060. + 160.;
/// Trees rise above the terrain sphere of their tile.
const TREE: f32 = 40.;
/// grove_reach() of the plants below 4 m, over all variants.
const BAND: [f32; 2] = [940. * 0.68, 940.];

/// Same basis as leaf_space() in lighting.wgsl.
fn axes(sun: Vec3) -> [Vec3; 3] {
    let right = sun.cross(Vec3::Y).normalize();
    [right, right.cross(sun), sun]
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct LeafHold {
    sun: Vec3,
    /// Camera of the last frame. Its motion, not the aircraft velocity, leads.
    eye: Vec3,
    center: [f32; 3],
    /// Absolute position from which low plants are thinned.
    pub(crate) hub: Vec3,
    /// True for arm K (shared conservative body+shadow hub), false for arm S.
    shared: bool,
}
impl LeafHold {
    fn place_center(last: Option<Self>, sun: Vec3, eye: Vec3) -> [f32; 3] {
        let mut at = axes(sun).map(|a| a.dot(eye));
        at[2] += RISE;
        match last {
            Some(l) if (0..3).all(|i| (at[i] - l.center[i]).abs() <= HOLD) => l.center,
            _ => at.map(|v| (v / STEP).round_ties_even() * STEP),
        }
    }
    /// `still(hub)` tells whether thinning from an old hub, however far, draws
    /// exactly the plants that thinning from the camera would.
    pub(crate) fn follow(
        last: Option<Self>,
        sun: Vec3,
        eye: Vec3,
        still: impl FnOnce(Vec3) -> bool,
    ) -> Self {
        let last = last.filter(|l| !l.shared && l.sun == sun && l.eye.distance(eye) <= CUT);
        let center = Self::place_center(last, sun, eye);
        let hub = match last {
            Some(l) if l.hub.distance(eye) <= LOW || still(l.hub) => l.hub,
            Some(l) => l.advance(eye),
            None => eye,
        };
        Self {
            sun,
            eye,
            center,
            hub,
            shared: false,
        }
    }
    /// Shared conservative hub for `< 4 m` plant bodies and shadows (K-family, see leaf_shared.rs).
    /// `tiles_changed(&now)` computes the tile bitmap from `now.center` and reports whether
    /// streaming tile membership already forces a foliage shadow redraw this frame.
    pub(crate) fn shared(
        last: Option<Self>,
        sun: Vec3,
        eye: Vec3,
        tiles_changed: impl FnOnce(&Self) -> bool,
        still: impl FnOnce(Vec3) -> bool,
        crowd: impl FnOnce(Vec3, Vec3) -> bool,
    ) -> Self {
        use super::leaf_shared::{AHEAD, KEEP};
        let prev = last.filter(|l| l.shared && l.sun == sun && l.eye.distance(eye) <= CUT);
        let center = Self::place_center(prev, sun, eye);
        let mut now = Self {
            sun,
            eye,
            center,
            hub: prev.map_or(eye, |l| l.hub),
            shared: true,
        };
        let streamed = tiles_changed(&now);
        let Some(l) = prev else {
            return now;
        };
        let new = eye + ((eye - l.eye) * 8.).clamp_length_max(AHEAD);
        let renew = now.center != l.center
            || streamed
            || if now.hub.distance(eye) > KEEP {
                !still(now.hub)
            } else {
                crowd(now.hub, new)
            };
        if renew {
            now.hub = new;
        }
        now
    }
    fn advance(&self, eye: Vec3) -> Vec3 {
        let ahead = eye + ((eye - self.eye) * 4.).clamp_length_max(LEAD);
        // A hub kept from afar drew what the camera would: nothing to limit.
        if self.hub.distance(eye) > LOW + JUMP {
            return ahead;
        }
        let near = self.hub + (ahead - self.hub).clamp_length_max(JUMP);
        // The error bound comes first if one frame moves too far for both.
        eye + (near - eye).clamp_length_max(NEAR)
    }
    pub(crate) fn uniform(&self) -> [f32; 4] {
        let [x, y, z] = self.center;
        [x, y, z, 0.]
    }
    /// Can a tile cast into the drawn part of the map? This depends on the map
    /// centre alone, so tiles do not enter and leave the key between steps.
    pub(crate) fn reaches(&self, tile: Vec3, radius: f32) -> bool {
        let a = axes(self.sun);
        let [x, y, z] = self.center;
        let middle = a[0] * x + a[1] * y + a[2] * z;
        let side = f32::from(HALF) + radius + TREE;
        tile.distance_squared(middle) <= (radius + CASTERS).powi(2)
            && (a[0].dot(tile) - x).abs() <= side
            && (a[1].dot(tile) - y).abs() <= side
    }
}

/// Bounds of the plants that leaf_vs thins, if there are any. Like the shader,
/// go by the height alone: the instance tail holds nothing but plants.
pub(crate) fn low_bounds(plants: &[Vertex]) -> Option<[Vec3; 2]> {
    plants
        .iter()
        .filter(|v| v.n[0] < 4.)
        .map(|v| Vec3::from(v.p))
        .fold(None, |b: Option<[Vec3; 2]>, p| {
            Some(b.map_or([p; 2], |[lo, hi]| [lo.min(p), hi.max(p)]))
        })
}

/// 1: all of these plants are within reach, -1: none is, 0: it depends.
fn side(b: &[Vec3; 2], from: Vec3, more: f32) -> i8 {
    let near = from.clamp(b[0], b[1]).distance(from);
    let far = (from - b[0]).abs().max((from - b[1]).abs()).length();
    if near > BAND[1] + more + 1. {
        -1
    } else if far < BAND[0] + more - 1. {
        1
    } else {
        0
    }
}
/// Thinning these plants from `hub` or from `eye` draws the same ones.
pub(crate) fn unaffected(b: &[Vec3; 2], eye: Vec3, hub: Vec3) -> bool {
    same(b, eye, hub, 0.)
}
/// The same for a reach conservatively enlarged by `more`.
pub(crate) fn same(b: &[Vec3; 2], one: Vec3, other: Vec3, more: f32) -> bool {
    let k = side(b, one, more);
    k != 0 && k == side(b, other, more)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::period::TimeOfDay;

    // tree_fs evaluates shade on the crown ellipsoid, up to 1.54 radii of at
    // most 20.4 m from the card whose distance limits the lookup.
    const CROWN: f32 = 34.;
    const CROWN_END: f32 = 1240.;
    const FILTER: f32 = 2.;

    fn noise(seed: &mut u32) -> f32 {
        *seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (*seed >> 8) as f32 / 16777216. * 2. - 1.
    }
    fn point(seed: &mut u32) -> Vec3 {
        Vec3::new(noise(seed), noise(seed), noise(seed))
    }
    fn offsets(l: &LeafHold, eye: Vec3) -> [f32; 3] {
        let a = axes(l.sun);
        std::array::from_fn(|i| l.center[i] - a[i].dot(eye))
    }

    #[test]
    fn constants_follow_the_shaders() {
        let grove = include_str!("../../shaders/grove.wgsl");
        let light = include_str!("lighting.wgsl");
        assert!(grove.contains("const CROWN_END:f32=1240.;"));
        assert!(grove.contains("select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant)"));
        assert!(light.contains("vec4f(delta.xy/1536.,.5-delta.z/4096.,1.)"));
        assert!(light.contains("if g.leaf_center.w>.5 {hub=g.eye.xyz;}"));
        assert!(light.contains("dist>=CROWN_END"));
        assert_eq!(SIDE, 2 * 1536);
        assert!(HOLD > STEP / 2. && STEP % 12. == 0.);
        assert!(HOLD + CROWN_END + CROWN + FILTER <= f32::from(HALF));
        assert!(HALF <= SIDE / 2 && (SIDE / 2 - HALF) % 32 == 0);
        // Away from the sun the depth range still holds every receiver.
        assert!(HOLD + RISE + CROWN_END + CROWN < 2048.);
        assert!(LEAD < NEAR && NEAR < LOW && LOW < 6. * 3f32.sqrt() && JUMP <= 12. * 3f32.sqrt());
        // Greatest distance from the eye to the centre of the map.
        assert!((2. * HOLD * HOLD + (HOLD + RISE).powi(2)).sqrt() < CASTERS - 2060.);
    }

    #[test]
    fn flight_keeps_coverage_and_the_former_low_plant_error() {
        let sun = TimeOfDay::Day.sun();
        let mut seed = 7;
        for path in 0..120 {
            let step = [5., 7.5, 10., 15.][path % 4];
            let mut eye = point(&mut seed) * Vec3::new(20000., 1500., 20000.);
            let mut dir = point(&mut seed).normalize();
            let turn = point(&mut seed) * 0.02;
            let mut hold: Option<LeafHold> = None;
            let (mut centers, mut hubs) = (0, 0);
            for _ in 0..900 {
                eye += dir * step;
                dir = (dir + turn.cross(dir)).normalize();
                // Low plants in the thinning band everywhere: the worst case.
                let next = LeafHold::follow(hold, sun, eye, |_| false);
                let [x, y, z] = offsets(&next, eye);
                assert!(x.abs() <= HOLD + 0.01 && y.abs() <= HOLD + 0.01);
                // At least the 2042 m towards the sun of the 12 m grid.
                assert!((-0.01..=2. * HOLD + 0.01).contains(&z));
                assert!(next.hub.distance(eye) <= 6. * 3f32.sqrt());
                assert!(next.center.iter().all(|v| v % STEP == 0.));
                if let Some(old) = hold {
                    centers += u32::from(old.center != next.center);
                    hubs += u32::from(old.hub != next.hub);
                    // No farther in one frame than the 12 m grid could.
                    assert!(old.hub.distance(next.hub) <= JUMP + 0.02);
                }
                hold = Some(next);
            }
            assert!(
                centers as f32 <= 900. * step * 2. / STEP,
                "{centers} centres"
            );
            assert!(hubs as f32 <= 900. * step / 17., "{hubs} hubs at {step} m");
        }
    }

    #[test]
    fn a_forced_redraw_changes_neither_this_frame_nor_the_next() {
        let sun = TimeOfDay::Day.sun();
        let step = Vec3::new(5., -0.6, 4.);
        let (mut plain, mut forced) = (None, None);
        for i in 0..200 {
            let eye = Vec3::new(-2700., 762., -7000.) + step * i as f32;
            plain = Some(LeafHold::follow(plain, sun, eye, |_| false));
            // Scene::invalidate_shadows drops the key and leaves this alone.
            for _ in 0..1 + i % 3 {
                forced = Some(LeafHold::follow(forced, sun, eye, |_| false));
                assert_eq!(plain, forced);
            }
        }
    }

    #[test]
    fn turning_back_or_swaying_does_not_redraw_every_frame() {
        let sun = TimeOfDay::Day.sun();
        let a = axes(sun);
        // On two cell edges. RISE puts the third axis on one as well.
        let edge = a[0] * 60. + a[1] * 180. + a[2] * -4.;
        let first = LeafHold::follow(None, sun, edge, |_| false);
        let mut hold = first;
        let mut coarse = std::collections::HashSet::new();
        for i in 0..200 {
            let eye = edge + (a[0] + a[1] + a[2]) * 1.5 * (i as f32).sin();
            hold = LeafHold::follow(Some(hold), sun, eye, |_| false);
            assert_eq!((hold.center, hold.hub), (first.center, first.hub));
            let c = super::super::frame::leaf_center(sun, eye, STEP);
            coarse.insert(c.map(f32::to_bits));
        }
        // Control: snapping alone moves the map back and forth here.
        assert!(coarse.len() > 1);
        // Crossing for good does, whichever way the tie was rounded.
        // Two moves, since one of this length would count as a cut.
        for far in [65., 130.] {
            let eye = edge + (a[0] + a[1]) * far;
            assert!(hold.eye.distance(eye) < CUT);
            hold = LeafHold::follow(Some(hold), sun, eye, |_| false);
        }
        assert_ne!(hold.center, first.center);

        // A paused flight, orbited slowly out and back over a hub change.
        for step in [0.05, 0.2, 1.] {
            let mut hold = LeafHold::follow(None, sun, edge, |_| false);
            let (mut hubs, mut x) = (0, 0.);
            for i in 0..600 {
                x += if (i / 150) % 2 == 0 { step } else { -step };
                let next = LeafHold::follow(Some(hold), sun, edge + a[0] * x, |_| false);
                hubs += u32::from(next.hub != hold.hub);
                hold = next;
            }
            assert!(hubs as f32 <= 600. * step / 10. + 4., "{hubs} at {step} m");
        }
    }

    #[test]
    fn a_new_sun_a_cut_or_another_mode_starts_afresh() {
        let (day, dusk) = (TimeOfDay::Day.sun(), TimeOfDay::Dusk.sun());
        let eye = Vec3::new(-2700., 762., -7000.);
        let first = LeafHold::follow(None, day, eye, |_| false);
        let moved = eye + Vec3::Y * 0.5;
        let cold = |sun, eye| LeafHold::follow(None, sun, eye, |_| true);
        assert_eq!(
            LeafHold::follow(Some(first), dusk, moved, |_| true),
            cold(dusk, moved)
        );
        // Even a hub that would still thin correctly does not outlive a cut.
        let far = eye + Vec3::X * 5000.;
        assert_eq!(
            LeafHold::follow(Some(first), day, far, |_| true),
            cold(day, far)
        );
        assert_eq!(cold(day, far).hub, far);
        // The scene stores the result of every frame, None included.
        let run = |modes: &[bool]| {
            let mut state = None;
            for (i, on) in modes.iter().enumerate() {
                let eye = eye + Vec3::X * 7.5 * i as f32;
                state = on.then(|| LeafHold::follow(state, day, eye, |_| false));
            }
            state
        };
        assert_eq!(
            run(&[true, true, true, false, true]),
            run(&[false, false, false, false, true])
        );
        assert_ne!(run(&[true; 5]), run(&[false, false, false, false, true]));
    }

    #[test]
    fn a_distant_hub_is_kept_only_when_no_plant_can_differ() {
        let mut seed = 99;
        let (mut kept, mut wrong) = (0, 0);
        for _ in 0..4000 {
            let eye = point(&mut seed) * 1500.;
            let hub = eye + point(&mut seed) * 120.;
            let low = point(&mut seed) * 1500.;
            let size = (point(&mut seed) + Vec3::ONE) * Vec3::new(500., 90., 500.);
            let b = [low, low + size];
            let same = unaffected(&b, eye, hub);
            kept += u32::from(same);
            for _ in 0..24 {
                let p = low + size * (point(&mut seed) + Vec3::ONE) * 0.5;
                let reach = 940. * (0.68 + 0.16 * (noise(&mut seed) + 1.));
                let differs = (p.distance(eye) > reach) != (p.distance(hub) > reach);
                assert!(!(same && differs));
                wrong += u32::from(differs);
            }
        }
        // Control: the test does meet kept hubs, and plants that would differ.
        assert!(kept > 200 && wrong > 200, "{kept} {wrong}");
    }

    #[test]
    fn every_former_caster_over_the_receivers_remains() {
        let sun = TimeOfDay::Day.sun();
        let a = axes(sun);
        let mut seed = 5;
        let (mut both, mut dropped) = (0, 0);
        for i in 0..20000 {
            let eye = point(&mut seed) * Vec3::new(9000., 1500., 9000.);
            let tile = eye + point(&mut seed) * 3200.;
            let radius = 760.;
            if tile.distance(eye) > radius + 2060. {
                continue;
            }
            // The map at rest, or lagging by the whole HOLD on every axis.
            let mut hold = LeafHold::follow(None, sun, eye, |_| false);
            if i % 2 == 0 {
                for (k, a) in a.iter().enumerate() {
                    let lag = if noise(&mut seed) < 0. { -HOLD } else { HOLD };
                    hold.center[k] = a.dot(eye) + lag + if k == 2 { RISE } else { 0. };
                }
            }
            // Any tree of the tile whose sun ray can meet a receiver.
            let over = (0..2).all(|i| {
                (a[i].dot(tile - eye)).abs() <= CROWN_END + CROWN + FILTER + radius + TREE
            });
            let now = hold.reaches(tile, radius);
            assert!(now || !over);
            both += u32::from(now);
            dropped += u32::from(!now);
        }
        assert!(both > 1000 && dropped > 100, "{both} {dropped}");
    }

    #[test]
    fn only_plants_below_four_metres_have_bounds() {
        let plant = |x: f32, h: f32, part: f32| Vertex {
            p: [x, 2. * x, -x],
            n: [h, 1., 0.5],
            paint: [0.; 4],
            part,
        };
        assert_eq!(low_bounds(&[]), None);
        assert_eq!(low_bounds(&[plant(1., 4., 2.), plant(2., 19., 2.)]), None);
        let v = [plant(3., 3.9, 2.), plant(-5., 0.8, 2.), plant(90., 12., 2.)];
        assert_eq!(
            low_bounds(&v),
            Some([Vec3::new(-5., -10., -3.), Vec3::new(3., 6., 5.)])
        );
    }
}
