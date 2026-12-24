//! The buildings which stand in the Arc 07 city, measured from the district packs
//! that the game draws. Data and method: graphics/tools/kovik/registry237.py.
//!
//! An ID is the row in registry/registry.csv. Rows 1..=1571 are the 150 inventory,
//! 1572.. were added by the 152 rebuild. Eight inventory entries were demolished by
//! that rebuild. They keep their row, are absent from buildings() and never hit.
//!
//! Destructible: 1..=1571 and present in buildings(), 1563 in all. Check both before
//! creating or restoring a Ward. The three additions (1572 stadium, 1573 gallery, 1574
//! watchtower) stop a shot and take scorch marks, but must never get a Ward collapse.
//!
//! `center` and `half` box the registered footprint from the lowest ground under it
//! (center.y - half.y) to the top of the main mass. Spires, chimneys and canopies may
//! leave that box. hit() follows the real roof on a 1.5 m grid instead.
//! `material`: 0 concrete, 1 brick, 2 stone, 3 timber, 4 steel, 5 curtain glass.
use super::*;
use std::sync::LazyLock;

const TABLE: &str = include_str!("registry/registry.csv");
const ROOFS: &[u8] = include_bytes!("registry/roofs.bin");
/// Which building every face, box, lamp and beacon of the district packs belongs to,
/// zlib packed. Written by registry237.py and read by battle_districts in kovik.rs.
pub const OWNERS: &[u8] = include_bytes!("registry/owners.bin");
/// Ground contact on a slope lies below the base, so walls continue downwards.
const FOOTING: f32 = 3.;

struct Plan {
    base: f32,
    top: f32,
    reach: Vec2, // half extents of the roof grid, eaves included
    cells: [usize; 2],
    offset: usize,
}
#[derive(Default)]
struct City {
    buildings: Vec<Building>,
    plans: Vec<Plan>,
    lo: Vec3,
    hi: Vec3,
}

static CITY: LazyLock<City> = LazyLock::new(|| {
    let mut city = City {
        lo: Vec3::INFINITY,
        hi: Vec3::NEG_INFINITY,
        ..Default::default()
    };
    for (i, line) in TABLE.lines().skip(1).enumerate() {
        let row: Vec<&'static str> = line.split(',').collect();
        let id: BuildingId = row[0].parse().unwrap();
        assert_eq!(id as usize, i + 1, "registry rows are append-only");
        if row[2] == "retired" {
            continue;
        }
        let f = |k: usize| row[k].parse::<f32>().unwrap();
        let n = |k: usize| row[k].parse::<usize>().unwrap();
        let (base, height) = (f(6), f(9));
        let building = Building {
            id,
            key: row[1],
            district: row[3].parse().unwrap(),
            center: Vec3::new(f(5), base + height * 0.5, f(7)),
            half: Vec3::new(f(8), height * 0.5, f(10)),
            axis: Vec2::new(f(11), f(12)).normalize(),
            material: row[4].parse().unwrap(),
        };
        let mut plan = Plan {
            base,
            top: 0.,
            reach: Vec2::new(f(13), f(14)),
            cells: [n(15), n(16)],
            offset: n(17),
        };
        plan.top = (0..plan.cells[0] * plan.cells[1])
            .map(|k| plan.roof(k))
            .fold(0., f32::max);
        let around = Vec3::new(plan.reach.length(), 0., plan.reach.length());
        let foot = Vec3::new(building.center.x, base, building.center.z);
        city.lo = city.lo.min(foot - around - Vec3::Y * FOOTING);
        city.hi = city.hi.max(foot + around + Vec3::Y * plan.top);
        city.buildings.push(building);
        city.plans.push(plan);
    }
    city
});

impl Plan {
    /// Metres above base, 0 where the sky is open, as in a courtyard.
    fn roof(&self, cell: usize) -> f32 {
        let k = 2 * (self.offset + cell);
        u16::from_le_bytes([ROOFS[k], ROOFS[k + 1]]) as f32 * 0.01
    }

    /// Fraction and normal of the first contact, in the frame of the building.
    fn trace(&self, a: Vec3, d: Vec3) -> Option<(f32, Vec3)> {
        let lo = Vec3::new(-self.reach.x, -FOOTING, -self.reach.y);
        let hi = Vec3::new(self.reach.x, self.top, self.reach.y);
        let (mut t, mut end) = (0f32, 1f32);
        // Without an entry face the segment starts inside the walls.
        let mut normal = (-d).normalize_or(Vec3::Y);
        for k in 0..3 {
            if d[k] == 0. {
                if a[k] < lo[k] || a[k] > hi[k] {
                    return None;
                }
                continue;
            }
            let (u, v) = ((lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]);
            if u.min(v) > t {
                t = u.min(v);
                normal = Vec3::ZERO;
                normal[k] = -d[k].signum();
            }
            end = end.min(u.max(v));
        }
        if t > end {
            return None;
        }
        // Walk the roof cells below the segment.
        let size = [
            2. * self.reach.x / self.cells[0] as f32,
            2. * self.reach.y / self.cells[1] as f32,
        ];
        let entry = a + d * t;
        let mut cell = [0i32; 2];
        for (j, k) in [0, 2].into_iter().enumerate() {
            let last = self.cells[j] as i32 - 1;
            cell[j] = (((entry[k] - lo[k]) / size[j]).floor() as i32).clamp(0, last);
        }
        loop {
            let leave = [0, 1].map(|j| {
                let k = 2 * j;
                if d[k] == 0. {
                    return f32::INFINITY;
                }
                let edge = cell[j] + i32::from(d[k] > 0.);
                (lo[k] + edge as f32 * size[j] - a[k]) / d[k]
            });
            let side = usize::from(leave[1] < leave[0]);
            let next = leave[side].min(end);
            let roof = self.roof(cell[1] as usize * self.cells[0] + cell[0] as usize);
            if roof > 0. {
                if a.y + d.y * t <= roof + 1e-3 {
                    return Some((t, normal));
                }
                let down = (roof - a.y) / d.y;
                if d.y < 0. && down <= next {
                    return Some((down.max(t), Vec3::Y));
                }
            }
            if leave[side] >= end {
                return None;
            }
            t = t.max(next);
            normal = Vec3::ZERO;
            normal[2 * side] = -d[2 * side].signum();
            cell[side] += if d[2 * side] > 0. { 1 } else { -1 };
            if cell[side] < 0 || cell[side] >= self.cells[side] as i32 {
                return None;
            }
        }
    }
}

/// Everything registered that is on the map, in ID order. IDs have gaps, so search
/// by `id` and do not index the slice with it.
pub fn buildings() -> &'static [Building] {
    &CITY.buildings
}

/// First registered building on the segment from a to b. Terrain, trees and
/// unregistered structures do not block it. This is the intact city, weapons and wrecks
/// use hit_live().
pub fn hit(a: Vec3, b: Vec3) -> Option<BuildingHit> {
    hit_where(a, b, |_| true)
}

/// hit() among the buildings which `stands` accepts. See damage.rs for ruins.
pub(super) fn hit_where(
    a: Vec3,
    b: Vec3,
    stands: impl Fn(BuildingId) -> bool,
) -> Option<BuildingHit> {
    let city = &*CITY;
    if !a.is_finite() || !b.is_finite() {
        return None;
    }
    if a.max(b).cmplt(city.lo).any() || a.min(b).cmpgt(city.hi).any() {
        return None;
    }
    let mut best: Option<BuildingHit> = None;
    for (building, plan) in city.buildings.iter().zip(&city.plans) {
        let (x, z) = (building.axis, building.axis.perp());
        let local = |v: Vec3| {
            let v2 = Vec2::new(v.x, v.z);
            Vec3::new(v2.dot(x), v.y, v2.dot(z))
        };
        let foot = Vec3::new(building.center.x, plan.base, building.center.z);
        let Some((t, n)) = plan.trace(local(a - foot), local(b - a)) else {
            continue;
        };
        if best.is_some_and(|h| h.t <= t) || !stands(building.id) {
            continue;
        }
        best = Some(BuildingHit {
            id: building.id,
            point: a + (b - a) * t,
            normal: Vec3::new(n.x * x.x + n.z * z.x, n.y, n.x * x.y + n.z * z.y),
            t,
        });
    }
    best
}

#[cfg(test)]
mod tests {
    use super::*;
    // Free lines of fire from every side at 10 degrees. For wave 2 demolition.
    const FACTORY: (BuildingId, &str) = (29, "02-b9de108f74");
    const LAKESIDE: (BuildingId, &str) = (74, "04-df289f8e48");

    fn find(id: BuildingId) -> &'static Building {
        buildings().iter().find(|b| b.id == id).unwrap()
    }

    #[test]
    fn identities_match_the_inventory_and_the_152_rebuild() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../reports");
        let keys = |name: &str| -> Vec<String> {
            let text = std::fs::read_to_string(root.join(name)).unwrap();
            // Every record starts with NN-xxxxxxxxxx. Quoted fields hold no newline.
            text.trim_start_matches('\u{feff}')
                .lines()
                .skip(1)
                .map(|l| l.split(',').next().unwrap().to_owned())
                .collect()
        };
        let inventory = keys("world150/inventory.csv");
        assert_eq!(inventory.len(), 1571);
        let mut standing: Vec<String> = inventory.clone();
        standing.retain(|k| !["03", "04", "06"].contains(&&k[..2]));
        for name in ["world152/03.csv", "world152/04.csv", "world152/06.csv"] {
            standing.extend(keys(name));
        }
        standing.sort();
        let mut live: Vec<_> = buildings().iter().map(|b| b.key.to_owned()).collect();
        live.sort();
        assert_eq!(live, standing);
        assert_eq!(live.len(), 1566);
        // The ID of an inventory key is its row, whatever 152 did to its neighbours.
        for b in buildings() {
            match inventory.iter().position(|k| k == b.key) {
                Some(i) => assert_eq!(b.id as usize, i + 1),
                None => assert!((1572..=1574).contains(&b.id), "{}", b.key),
            }
            assert_eq!(b.key[..2].parse(), Ok(b.district));
        }
        let gone = inventory.iter().filter(|k| !live.contains(k)).count();
        assert_eq!(gone, 8);
        assert_eq!(buildings().iter().filter(|b| b.id <= 1571).count(), 1563);
        assert!(buildings().windows(2).all(|w| w[0].id < w[1].id));
        for (id, key) in [FACTORY, LAKESIDE] {
            assert_eq!(find(id).key, key);
        }
    }

    #[test]
    fn every_building_stands_on_the_ground_and_can_be_hit() {
        let mut covered = Vec::new();
        for b in buildings() {
            assert!(b.center.is_finite() && b.half.min_element() > 0.5, "{b:?}");
            assert!(b.axis.is_normalized() && b.material <= 5);
            let base = b.center.y - b.half.y;
            let z = b.axis.perp();
            let i = buildings().iter().position(|c| c.id == b.id).unwrap();
            let plan = &CITY.plans[i];
            let at = |i: usize, n: usize, r: f32| (i as f32 + 0.5) / n as f32 * 2. * r - r;
            let cell = |k: usize| {
                let u = at(k % plan.cells[0], plan.cells[0], plan.reach.x);
                let v = at(k / plan.cells[0], plan.cells[1], plan.reach.y);
                Vec2::new(b.center.x, b.center.z) + b.axis * u + z * v
            };
            // The game's own contact surface under the roofed cells.
            let ground = (0..plan.cells[0] * plan.cells[1])
                .filter(|&k| plan.roof(k) > 0.)
                .map(|k| crate::relief::surface(cell(k).x.into(), cell(k).y.into()) as f32)
                .fold(f32::INFINITY, f32::min);
            assert!((base - ground).abs() < 3., "{} {base} {ground}", b.key);
            // Dive onto its own roof, highest cell first. A neighbour's eaves may cover
            // that cell across a party wall, but some cell must answer with this ID.
            let mut cells: Vec<_> = (0..plan.cells[0] * plan.cells[1])
                .filter(|&k| plan.roof(k) > 0.)
                .collect();
            cells.sort_by(|&i, &j| plan.roof(j).total_cmp(&plan.roof(i)));
            let mut above = Vec::new();
            let own = cells.iter().find(|&&k| {
                let top = Vec3::new(cell(k).x, base + plan.roof(k), cell(k).y);
                let h = hit(top + Vec3::Y * 200., top - Vec3::Y).unwrap();
                assert!(h.normal.y > 0.99 && h.point.y > top.y - 0.1);
                if h.id != b.id {
                    above.push(h.id);
                }
                h.id == b.id && (h.point.y - top.y).abs() < 0.1
            });
            assert!(own.is_some(), "{} {} is covered by {above:?}", b.id, b.key);
            if !above.is_empty() {
                above.dedup();
                covered.push((b.id, above));
            }
        }
        println!("highest cell under a neighbour: {covered:?}");
    }

    #[test]
    fn hits_agree_with_the_drawn_triangles() {
        // Nearest triangle along 280 rays into the shipped packs, computed offline.
        // 268 of them meet a building and 12 pass every one.
        let (mut struck, mut open, mut same, mut close) = (0, 0, 0, 0);
        for line in include_str!("registry/rays.csv").lines().skip(1) {
            let v: Vec<f32> = line.split(',').map(|s| s.parse().unwrap()).collect();
            let (a, b) = (Vec3::new(v[0], v[1], v[2]), Vec3::new(v[3], v[4], v[5]));
            let (id, h) = (v[6] as BuildingId, hit(a, b));
            if id == 0 {
                open += 1;
                assert!(h.is_none(), "nothing is drawn there: {h:?}");
                continue;
            }
            struck += 1;
            match h {
                Some(h) if h.id == id => {
                    same += 1;
                    close += u32::from((h.t - v[7]).abs() * a.distance(b) < 3.);
                }
                _ => println!("expected {id} at {}, got {h:?}", v[7]),
            }
        }
        println!("{same} of {struck} the same building, {close} of those within 3 m, {open} clear");
        assert_eq!((struck, open), (268, 12));
        assert!(same * 100 >= struck * 95 && close * 100 >= same * 90);
    }

    #[test]
    fn vertical_drops_name_the_building_chosen_by_weapons() {
        // Same geometry as weapons.rs::registered: from 900 m down to the box centre.
        for (id, key) in [
            (14, "02-cec5ec348d"),
            (59, "04-024593f054"),
            (253, "06-f5603b1702"),
        ] {
            let b = find(id);
            assert_eq!(b.key, key);
            let h = hit(b.center + Vec3::Y * 900., b.center).unwrap();
            assert_eq!((h.id, h.normal), (id, Vec3::Y), "{key}");
            let ground = crate::relief::surface(b.center.x.into(), b.center.z.into()) as f32;
            assert!(h.point.y > b.center.y && b.center.y > ground, "{key} {h:?}");
            println!("{id} {key} roof at {:.2}", h.point.y);
        }
    }

    #[test]
    fn additions_are_hit_but_lie_outside_the_destructible_range() {
        // Wards need both conditions: 1..=1571 and present in buildings().
        let may_fall = |id| (1..=1571).contains(&id) && buildings().iter().any(|b| b.id == id);
        assert!(may_fall(FACTORY.0) && may_fall(LAKESIDE.0));
        for id in [0, 58, 89, 127, 137, 138, 157, 158, 1475, 1572, 1573, 1574] {
            assert!(!may_fall(id), "{id}");
        }
        for b in &buildings()[1563..] {
            // Level, since a steep shot at the stadium lands on its open pitch.
            let side = Vec3::new(b.axis.x, 0., b.axis.y) * (b.half.x + 20.);
            let h = hit(b.center + side, b.center).unwrap();
            assert!(h.id == b.id && h.id > 1571, "{} {h:?}", b.key);
        }
        let pitch = find(1572).center;
        assert!(hit(pitch + Vec3::Y * 400., pitch).is_none());
    }

    #[test]
    fn missiles_reach_the_two_samples_and_pass_open_air() {
        for (id, _) in [FACTORY, LAKESIDE] {
            let b = find(id);
            for k in 0..12 {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
                let from = b.center + Vec3::new(s, 0.176, -c) * 1200.;
                let h = hit(from, b.center).unwrap();
                assert_eq!(h.id, id, "{k} {h:?}");
                assert!(h.normal.is_normalized() && h.normal.dot(b.center - from) < 0.);
                assert!((h.point - from.lerp(b.center, h.t)).length() < 0.01);
                // One 120 Hz step at a time, as weapons.rs moves a missile.
                let steps = 200;
                let mut found = None;
                for i in 0..steps {
                    let at = |i: i32| from.lerp(b.center, i as f32 / steps as f32);
                    found = hit(at(i), at(i + 1));
                    if found.is_some() {
                        break;
                    }
                }
                let step = found.unwrap();
                assert_eq!(step.id, id);
                assert!(step.point.distance(h.point) < 0.1, "{step:?} {h:?}");
            }
            let over = b.center + Vec3::Y * (b.half.y + 60.);
            assert!(hit(over - Vec3::X * 300., over + Vec3::X * 300.).is_none());
        }
        // The stadium moved in 152, its old pitch must be clear.
        let old = Vec3::new(1780.16, 24., -3429.6);
        assert!(hit(old + Vec3::Y * 100., old).is_none());
        assert_eq!(find(1572).key, "03-7e1fdae240");
        assert!(hit(Vec3::NAN, old).is_none());
        assert!(hit(Vec3::new(0., 50., 9000.), Vec3::new(0., 0., 9000.)).is_none());
    }
}
