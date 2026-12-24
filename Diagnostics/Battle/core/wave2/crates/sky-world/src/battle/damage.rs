//! What weapons do to registered buildings, and what is left to hit afterwards.
//!
//! Ward.damage   0..=1, scars. 1 is a mortal blow. Kept for landmarks too.
//! Ward.collapse the timeline of rubble::blocks. 0 keeps the original building,
//!               anything above replaces it, 1 is the permanent ruin.
//! Ward.seed     fixed once the original is gone. The low two bits name the struck side.
use super::*;
use glam::Quat;

/// One hit of this energy fells any ordinary building.
const MORTAL: f32 = 1.5;
/// From here on a wall is breached, and the building stands damaged.
const BREACH: f32 = 0.4;
/// Cannon rounds chip a façade. They never open or fell a building.
const LIGHT: f32 = 0.3;
const CHIPPED: f32 = 0.35;
/// Rest on the timeline of rubble.rs. The frame stands until its FAILS.
const HELD: f32 = 0.30;
/// First visible instant of the breach.
const OPENED: f32 = 0.02;
const BREACH_TIME: f32 = 1.2;
/// Furthest debris outside the walls, and below or above the building.
const SCATTER: f32 = 24.;

fn find(id: BuildingId) -> Option<&'static Building> {
    let all = buildings();
    all.binary_search_by_key(&id, |b| b.id)
        .ok()
        .map(|i| &all[i])
}

/// The registered building if it may fall. None for 0, retired entries and landmarks.
pub fn destructible(id: BuildingId) -> Option<&'static Building> {
    find(id).filter(|b| b.id <= 1571)
}

/// Seconds from HELD to the ruin, slower for tall buildings. The breach comes on top.
fn fall_time(b: &Building) -> f32 {
    (1.8 * (4. * b.half.y / 9.81).sqrt()).clamp(1.95, 4.6)
}

/// Where the timeline comes to rest for this much damage.
fn rest(damage: f32) -> f32 {
    // Tolerance for the rounding of several added hits, not for a weaker bomb.
    if damage >= 1. - 1e-5 {
        1.
    } else if damage >= BREACH {
        HELD
    } else {
        0.
    }
}

/// Side of the building nearest to a world point, numbered as rubble.rs does.
fn side(b: &Building, p: Vec3) -> u32 {
    let d = Vec2::new(p.x - b.center.x, p.z - b.center.z);
    let (x, z) = (d.dot(b.axis), d.dot(b.axis.perp()));
    if b.half.x - x.abs() < b.half.z - z.abs() {
        if x < 0. {
            3
        } else {
            1
        }
    } else if z < 0. {
        2
    } else {
        0
    }
}

/// Apply one hit, as reported by a BuildingHit. Unknown and retired IDs are ignored.
/// A mortal hit opens the wall at once, advance() brings the building down.
pub fn strike(wards: &mut Vec<Ward>, id: u32, p: Vec3, energy: f32) {
    let Some(b) = find(id) else { return };
    if !p.is_finite() || !energy.is_finite() || energy <= 0. {
        return;
    }
    let i = wards.iter().position(|w| w.id == id).unwrap_or_else(|| {
        wards.push(Ward {
            id,
            ..Ward::default()
        });
        wards.len() - 1
    });
    let ward = &mut wards[i];
    if ward.collapse <= 0. {
        ward.seed = id.wrapping_mul(0x9e37_79b9) & !3 | side(b, p);
    }
    let sum = ward.damage + energy / MORTAL;
    ward.damage = if energy < LIGHT {
        ward.damage.max(sum.min(CHIPPED))
    } else {
        sum.min(1.)
    };
    if destructible(id).is_some() && rest(ward.damage) > 0. {
        ward.collapse = ward.collapse.max(OPENED);
    }
}

/// Bring damaged buildings to rest. Call once per simulation step.
pub fn advance(wards: &mut [Ward], dt: f32) {
    if !dt.is_finite() || dt <= 0. {
        return;
    }
    for ward in wards {
        let Some(b) = destructible(ward.id) else {
            ward.collapse = 0.; // landmarks only carry scorch marks
            continue;
        };
        let end = rest(ward.damage);
        let mut left = dt;
        if ward.collapse < end.min(HELD) {
            let rate = HELD / BREACH_TIME;
            let spent = left.min((HELD - ward.collapse) / rate);
            ward.collapse += rate * spent;
            left -= spent;
            if left > 0. {
                ward.collapse = HELD;
            }
        }
        if left > 0. && ward.collapse < end {
            ward.collapse = (ward.collapse + left * (1. - HELD) / fall_time(b)).min(1.);
        }
    }
}

/// Entry fraction and normal of a segment into a box given by centre and half size.
fn slab(a: Vec3, d: Vec3, half: Vec3) -> Option<(f32, Vec3)> {
    let (mut t, mut end) = (0f32, 1f32);
    let mut normal = (-d).normalize_or(Vec3::Y); // the segment starts inside
    for k in 0..3 {
        if d[k] == 0. {
            if a[k].abs() > half[k] {
                return None;
            }
            continue;
        }
        let near = (-half[k] * d[k].signum() - a[k]) / d[k];
        let far = (half[k] * d[k].signum() - a[k]) / d[k];
        if near > t {
            t = near;
            normal = Vec3::ZERO;
            normal[k] = -d[k].signum();
        }
        end = end.min(far);
    }
    (t <= end).then_some((t, normal))
}

/// First contact with the pieces that are drawn instead of the building.
fn ruin(b: &Building, ward: &Ward, a: Vec3, d: Vec3) -> Option<(f32, Vec3)> {
    let around = Vec2::new(b.half.x, b.half.z).length() + SCATTER;
    let reach = Vec3::new(around, b.half.y + SCATTER, around);
    slab(a - b.center, d, reach)?;
    let mut best: Option<(f32, Vec3)> = None;
    for k in rubble::blocks(b, ward.collapse, ward.seed) {
        let back: Quat = k.rotation.conjugate();
        if let Some((t, n)) = slab(back * (a - k.center), back * d, k.half) {
            if best.map_or(true, |c| t < c.0) {
                best = Some((t, k.rotation * n));
            }
        }
    }
    best
}

/// hit() for the city as it stands now. A building with collapse > 0 is replaced by
/// its remaining walls and rubble, which still answer with its ID.
pub fn hit_live(a: Vec3, b: Vec3, wards: &[Ward]) -> Option<BuildingHit> {
    if !a.is_finite() || !b.is_finite() {
        return None;
    }
    let broken = |w: &&Ward| w.collapse > 0. && destructible(w.id).is_some();
    let gone = |id| wards.iter().filter(broken).any(|w| w.id == id);
    let mut best = registry::hit_where(a, b, |id| !gone(id));
    for ward in wards.iter().filter(broken) {
        let Some((t, normal)) = destructible(ward.id).and_then(|k| ruin(k, ward, a, b - a)) else {
            continue;
        };
        if best.map_or(true, |h| t < h.t) {
            best = Some(BuildingHit {
                id: ward.id,
                point: a + (b - a) * t,
                normal,
                t,
            });
        }
    }
    best
}

#[cfg(test)]
mod tests {
    use super::*;
    const DT: f32 = 1. / 120.;
    const FACTORY: BuildingId = 29;
    const LAKESIDE: BuildingId = 74;

    fn wall(b: &Building, side: usize) -> Vec3 {
        let out = [b.axis.perp(), b.axis, -b.axis.perp(), -b.axis][side];
        let r = if side % 2 == 0 { b.half.z } else { b.half.x };
        b.center + Vec3::new(out.x, 0., out.y) * r
    }
    fn felled(id: BuildingId) -> Vec<Ward> {
        let mut wards = vec![];
        strike(&mut wards, id, wall(find(id).unwrap(), 1), MORTAL);
        advance(&mut wards, 10.);
        assert_eq!(wards[0].collapse, 1.);
        wards
    }

    #[test]
    fn one_bomb_breaks_a_building_at_once_and_fells_it_in_three_to_six_seconds() {
        let mut span = (f32::MAX, 0f32);
        for b in buildings().iter().filter(|b| b.id <= 1571) {
            let mut wards = vec![];
            strike(&mut wards, b.id, wall(b, b.id as usize % 4), MORTAL);
            let first = wards[0];
            assert!(first.damage == 1. && first.collapse > 0. && first.collapse < 0.05);
            assert_eq!(first.seed & 3, b.id % 4);
            let (mut ticks, mut last) = (0, first.collapse);
            while wards[0].collapse < 1. {
                advance(&mut wards, DT);
                ticks += 1;
                let step = wards[0].collapse - last;
                assert!(step > 0. && step < 0.01 && ticks < 1000, "{} {step}", b.id);
                last = wards[0].collapse;
                if ticks == 200 {
                    // A second bomb must not restart it or shuffle the pieces.
                    strike(&mut wards, b.id, wall(b, (b.id as usize + 1) % 4), MORTAL);
                }
            }
            let time = ticks as f32 * DT;
            assert!((3. ..=6.).contains(&time), "{} takes {time}", b.id);
            span = (span.0.min(time), span.1.max(time));
            assert_eq!((wards.len(), wards[0].seed), (1, first.seed));
            // Long steps, as after a stall, end in the same state.
            let mut coarse = vec![first];
            for _ in 0..4 {
                advance(&mut coarse, time / 4. + 0.01);
            }
            assert_eq!(coarse[0].collapse, 1.);
            advance(&mut wards, 100.);
            assert_eq!(wards[0].collapse, 1.);
        }
        println!("{:.2} to {:.2} s", span.0, span.1);
    }

    #[test]
    fn landmarks_only_scorch_and_unknown_ids_leave_no_record() {
        let mut wards = vec![];
        for id in [0, 58, 89, 127, 137, 138, 157, 158, 1475, 1575, u32::MAX] {
            strike(&mut wards, id, Vec3::ZERO, 9.);
        }
        let at = find(FACTORY).unwrap().center;
        for energy in [0., -1., f32::NAN, f32::INFINITY] {
            strike(&mut wards, FACTORY, at, energy);
        }
        strike(&mut wards, FACTORY, Vec3::NAN, 1.5);
        assert!(wards.is_empty());
        for id in 1572..=1574 {
            let b = find(id).unwrap();
            let side = Vec3::new(b.axis.x, 0., b.axis.y) * (b.half.x + 20.);
            let (from, to) = (b.center + side, b.center);
            for _ in 0..5 {
                strike(&mut wards, id, wall(b, 1), 4.);
                advance(&mut wards, 1.);
            }
            let w = wards.last_mut().unwrap();
            assert_eq!((w.id, w.damage, w.collapse), (id, 1., 0.));
            // Even a bad record cannot remove one.
            w.collapse = 1.;
            assert_eq!(hit_live(from, to, &wards).unwrap().id, id);
            advance(&mut wards, DT);
            assert_eq!(wards.last().unwrap().collapse, 0.);
        }
        assert_eq!(wards.len(), 3);
    }

    #[test]
    fn cannon_chips_and_a_light_missile_leaves_a_standing_breach() {
        let b = find(LAKESIDE).unwrap();
        let mut wards = vec![];
        for _ in 0..400 {
            strike(&mut wards, b.id, wall(b, 0), 0.055);
            advance(&mut wards, DT);
        }
        assert_eq!((wards[0].damage, wards[0].collapse), (CHIPPED, 0.));
        wards.clear();
        strike(&mut wards, b.id, wall(b, 2), 0.85);
        assert_eq!((wards[0].seed & 3, wards[0].collapse), (2, OPENED));
        advance(&mut wards, 60.);
        assert_eq!(wards[0].collapse, HELD);
        strike(&mut wards, b.id, wall(b, 1), 0.055);
        assert!(wards[0].damage > 0.5 && wards[0].seed & 3 == 2);
        strike(&mut wards, b.id, wall(b, 1), 0.85);
        advance(&mut wards, 60.);
        assert_eq!((wards[0].collapse, wards[0].seed & 3), (1., 2));
    }

    #[test]
    fn shots_meet_the_ruin_and_no_longer_the_building() {
        for id in [FACTORY, LAKESIDE] {
            let b = find(id).unwrap();
            let wards = felled(id);
            let other = felled(if id == FACTORY { LAKESIDE } else { FACTORY });
            let (mut low, mut over) = (0, 0);
            for k in 0..12 {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
                let out = Vec3::new(s, 0., -c);
                // Level at 85 % of the height, just across this one plot.
                let high = b.center + Vec3::Y * 0.7 * b.half.y;
                let r = b.half.x.hypot(b.half.z) + 1.;
                let (from, to) = (high + out * r, high - out * r);
                if hit(from, to).is_some_and(|h| h.id == id) {
                    over += 1;
                    let same = hit_live(from, to, &other).unwrap();
                    assert_eq!(same.t, hit(from, to).unwrap().t);
                    let left = hit_live(from, to, &wards);
                    assert!(left.map_or(true, |h| h.id != id), "{id} {left:?}");
                }
                // A bomb into the plot still lands on what is left.
                let foot = b.center - Vec3::Y * b.half.y;
                let h = hit_live(foot + out * 6. + Vec3::Y * 400., foot, &wards).unwrap();
                assert!(h.id == id && h.normal.is_normalized(), "{h:?}");
                assert!(h.point.y - foot.y < b.half.y, "{h:?}");
                low += 1;
            }
            assert!(over >= 8 && low == 12, "{id}: {over}");
        }
        assert!(hit_live(Vec3::NAN, Vec3::ZERO, &felled(FACTORY)).is_none());
    }

    #[test]
    fn only_the_full_energy_is_mortal() {
        let b = find(FACTORY).unwrap();
        let after = |hits: &[f32]| {
            let mut wards = vec![];
            for &energy in hits {
                strike(&mut wards, b.id, wall(b, 0), energy);
            }
            advance(&mut wards, 60.);
            wards[0].collapse
        };
        assert_eq!(after(&[1.499]), HELD);
        assert_eq!(after(&[0.5, 0.5, 0.499]), HELD);
        assert_eq!(after(&[1.5]), 1.);
        for (n, energy) in [(2, 0.75), (3, 0.5), (4, 0.375), (5, 0.3)] {
            assert_eq!(after(&vec![energy; n]), 1., "{n} times {energy}");
        }
    }

    #[test]
    fn the_broad_box_encloses_all_debris() {
        for b in buildings().iter().filter(|b| b.id <= 1571) {
            let mut wards = vec![];
            strike(&mut wards, b.id, wall(b, b.id as usize % 4), MORTAL);
            let around = Vec2::new(b.half.x, b.half.z).length() + SCATTER;
            for collapse in [HELD, 0.6, 1.] {
                for k in rubble::blocks(b, collapse, wards[0].seed) {
                    let m = glam::Mat3::from_quat(k.rotation);
                    let size = m.x_axis.abs() * k.half.x
                        + m.y_axis.abs() * k.half.y
                        + m.z_axis.abs() * k.half.z;
                    let d = (k.center - b.center).abs() + size;
                    let inside = d.x < around && d.z < around && d.y < b.half.y + SCATTER;
                    assert!(inside, "{} {collapse} {d} {around}", b.id);
                }
            }
        }
    }

    #[test]
    fn each_piece_of_both_ruins_answers_with_its_own_building() {
        for id in [FACTORY, LAKESIDE] {
            let b = find(id).unwrap();
            let wards = felled(id);
            let pieces = rubble::blocks(b, 1., wards[0].seed);
            let (mut own, mut other) = (0, 0);
            for k in &pieces {
                // From inside the piece, then from above down to its centre.
                let up = k.center + Vec3::Y * 90.;
                for (from, to) in [(k.center, up), (up, k.center)] {
                    let (t, _) = ruin(b, &wards[0], from, to - from).unwrap();
                    assert!(from != k.center || t == 0., "{id} {t}");
                    // Only an undamaged neighbour at least as close may answer instead.
                    let next = registry::hit_where(from, to, |i| i != id);
                    let expected = match next {
                        Some(h) if h.t <= t => (h.id, h.t),
                        _ => (id, t),
                    };
                    let h = hit_live(from, to, &wards).unwrap();
                    assert_eq!((h.id, h.t), expected);
                    if h.id == id {
                        own += 1;
                    } else {
                        other += 1;
                    }
                }
            }
            println!(
                "{id}: {} pieces, {own} own, {other} neighbour",
                pieces.len()
            );
            assert!(own > pieces.len());
        }
    }
}
