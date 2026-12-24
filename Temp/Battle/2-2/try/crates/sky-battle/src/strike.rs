//! Air-to-ground aiming: what the nose points at, and what a near miss reaches.
use super::*;
use sky_world::{battle, relief, HALF_EXTENT};

/// Furthest point a pilot can designate.
pub const REACH: f32 = 8000.;
/// Distance between looks at the terrain, as a share of the height above it.
/// Slopes up to 65 degrees cannot slip between two looks.
const STRIDE: f32 = 0.4;

/// Building, land or water under the nose, with the registered ID or 0.
/// None when the nose is on the sky, beyond REACH or outside the map.
pub fn designate(pose: Pose, wards: &[Ward]) -> Option<(Vec3, BuildingId)> {
    if !pose.p.is_finite() {
        return None;
    }
    let nose = pose.forward().try_normalize()?;
    let ground = ground(pose.p, nose);
    let end = pose.p + nose * ground.unwrap_or(REACH);
    let (p, id) = match battle::hit_live(pose.p, end, wards) {
        Some(hit) => (hit.point, hit.id),
        None => (ground.map(|_| end)?, 0),
    };
    (p.x.abs().max(p.z.abs()) < HALF_EXTENT as f32).then_some((p, id))
}

/// Metres along the nose to land or water.
fn ground(from: Vec3, nose: Vec3) -> Option<f32> {
    let mut t = 0.;
    while t < REACH {
        let p = from + nose * t;
        let clear = p.y - relief::floor(p.x.into(), p.z.into()) as f32;
        let step = (clear * STRIDE).max(3.).min(REACH - t);
        if let Some(part) = weapons::terrain(p, p + nose * step) {
            return Some(t + part * step);
        }
        t += step.max(0.01);
    }
    None
}

/// Walls within `radius` of a burst in the open: ID, nearest point found, distance.
/// A building behind another one is sheltered. Finished ruins are left alone.
pub(crate) fn splash(burst: Vec3, radius: f32, wards: &[Ward]) -> Vec<(BuildingId, Vec3, f32)> {
    let eye = burst + Vec3::Y; // clear of the ground it lies on
    let mut found = Vec::new();
    for b in battle::buildings() {
        let to = eye - b.center;
        let (x, z) = (b.axis, b.axis.perp());
        let flat = glam::Vec2::new(to.x, to.z);
        let local = Vec3::new(flat.dot(x), to.y, flat.dot(z));
        let near = local.clamp(-b.half, b.half);
        if near.distance(local) > radius || wards.iter().any(|w| w.id == b.id && w.collapse >= 1.) {
            continue;
        }
        let world = |l: Vec3| {
            let h = x * l.x + z * l.z;
            b.center + Vec3::new(h.x, l.y, h.y)
        };
        // Square onto the nearest face as far as the blast goes. The outline may be
        // notched there, so also look at the face from aslant and at the core.
        let square = local + (near - local).normalize_or_zero() * radius;
        let inset = Vec3::new(near.x * 0.8, near.y, near.z * 0.8);
        let core = Vec3::new(0., near.y, 0.);
        let best = [square, inset, core]
            .into_iter()
            .filter_map(|l| battle::hit_live(eye, world(l), wards))
            .filter(|h| h.id == b.id)
            .map(|h| (h.point, h.point.distance(eye)))
            .min_by(|a, b| a.1.total_cmp(&b.1));
        if let Some((p, d)) = best.filter(|c| c.1 <= radius) {
            found.push((b.id, p, d));
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::*;

    fn look(from: Vec3, at: Vec3) -> Pose {
        Pose {
            p: from,
            q: Quat::from_rotation_arc(Vec3::NEG_Z, (at - from).normalize()),
            v: Vec3::ZERO,
        }
    }

    #[test]
    fn the_nose_designates_a_wall_the_runway_and_water_but_not_the_sky() {
        for id in [29, 74] {
            let b = battle::buildings().iter().find(|b| b.id == id).unwrap();
            for k in 0..12 {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
                let from = b.center + Vec3::new(s, 0.176, -c) * 1200.;
                let (p, seen) = designate(look(from, b.center), &[]).unwrap();
                assert_eq!(seen, id, "from side {k}");
                assert!(p.distance(b.center) < b.half.length() + 5., "{p}");
            }
        }
        let runway = Vec3::new(1160., 24.07, 6200.);
        let (p, id) = designate(look(Vec3::new(1160., 800., 9000.), runway), &[]).unwrap();
        assert!(id == 0 && p.distance(runway) < 5., "{p}");

        // Straight down on a lake or the bay: the surface, not the bed.
        let wet = (-40..40).flat_map(|i| (-40..40).map(move |j| (i * 512, j * 512)));
        let deep = |&(x, z): &(i32, i32)| {
            sky_world::water(x.into(), z.into()) > relief::surface(x.into(), z.into()) + 3.
        };
        let (x, z) = wet.into_iter().find(deep).expect("water");
        let top = Vec3::new(x as f32, 3000., z as f32);
        let (p, id) = designate(look(top, top - Vec3::Y), &[]).unwrap();
        let level = sky_world::water(x.into(), z.into()) as f32;
        assert!(id == 0 && (p.y - level).abs() < 0.5, "{p} {level}");

        let up = look(top, top + Vec3::new(1., 0.2, 0.));
        assert!(designate(up, &[]).is_none());
        let high = Vec3::new(1160., REACH + 1500., 6200.);
        assert!(designate(look(high, runway), &[]).is_none(), "out of reach");
        let edge = Vec3::new(HALF_EXTENT as f32 - 100., 2000., 0.);
        assert!(designate(look(edge, edge + Vec3::new(1., -0.5, 0.)), &[]).is_none());
    }

    #[test]
    fn splash_measures_the_wall_straight_ahead_even_far_from_its_middle() {
        const RADIUS: f32 = 16.;
        let mut walls = 0;
        for b in battle::buildings().iter().filter(|b| b.id == 29 || b.id == 74) {
            let (x, z) = (b.axis, b.axis.perp());
            for (out, along, r, half) in [
                (x, z, b.half.x, b.half.z),
                (-x, z, b.half.x, b.half.z),
                (z, x, b.half.z, b.half.x),
                (-z, x, b.half.z, b.half.x),
            ] {
                for (side, gap) in [-0.9, 0., 0.9].into_iter().flat_map(|s| [(s, 6.), (s, 15.)]) {
                    let flat = out * (r + gap) + along * half * side;
                    let foot = b.center + Vec3::new(flat.x, 1. - b.half.y, flat.y);
                    let eye = foot + Vec3::Y;
                    let square = eye - Vec3::new(out.x, 0., out.y) * RADIUS;
                    let Some(wall) = battle::hit_live(eye, square, &[]).filter(|h| h.id == b.id)
                    else {
                        continue; // recessed there, or behind a neighbour
                    };
                    walls += 1;
                    let far = wall.point.distance(eye);
                    let found = splash(foot, RADIUS, &[]).into_iter().find(|f| f.0 == b.id);
                    let near = found.map(|f| f.2);
                    assert!(near.is_some_and(|d| d < far + 0.01), "{} {far} {near:?}", b.id);
                }
            }
        }
        println!("{walls} walls");
        assert!(walls >= 24);
    }

    #[test]
    fn long_looks_do_not_pass_through_ridges() {
        // Compare with the 3 m march that stops the shots themselves.
        let mut land = 0;
        for k in 0..48 {
            let (s, c) = (k as f32 * 0.7).sin_cos();
            let from = Vec3::new(300. * k as f32 - 7000., 900., 5000. - 200. * k as f32);
            let nose = Vec3::new(s, -0.12, c).normalize();
            let fine = weapons::terrain(from, from + nose * REACH).map(|t| t * REACH);
            let fast = ground(from, nose);
            assert_eq!(fine.is_some(), fast.is_some(), "{k} {fine:?} {fast:?}");
            if let (Some(a), Some(b)) = (fine, fast) {
                land += 1;
                assert!((a - b).abs() < 6., "{k} {a} {b}");
            }
        }
        assert!(land > 24, "{land}");
    }
}
