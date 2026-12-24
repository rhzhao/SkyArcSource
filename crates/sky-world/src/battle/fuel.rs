//! Dev wild vegetation. Reconstruct one 32 m stand on demand from the same
//! terrain and seed as the detailed tile. A fire cell is one of its sixteen
//! stratified sites, independent of camera distance and tile residency.
use crate::{plan, relief};

// Radius / height for each model in Grove.blend, in atlas order.
const RADII: [f32; 36] = [
    0.21, 0.30, 0.125, 0.48, 0.265, 0.22, 0.36, 0.52, 0.18, 0.102, 0.39, 0.235, 0.38, 0.27, 0.52,
    0.40, 0.26, 0.445, 0.49, 0.38, 0.53, 0.34, 0.22, 0.46, 0.64, 1.21, 0.87, 0.83, 0.53, 1.0,
    0.345, 0.97, 0.92, 0.48, 1.4, 0.81,
];
fn ramp(a: f32) -> f32 {
    let u = a.clamp(0., 1.);
    u * u * (3. - 2. * u)
}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

// Indexing by ground cell keeps stands stable during tile eviction, map
// expansion and changes to roads or airport clearances elsewhere.
fn patch(a: f32, b: f32) -> Dice {
    let ix = (a / 32.) as i32 as u32;
    let iz = (b / 32.) as i32 as u32;
    let seed = ix.wrapping_mul(0x9e3779b1) ^ iz.wrapping_mul(0x85ebca6b);
    Dice((seed ^ (seed >> 16)).wrapping_mul(0x7feb352d))
}

/// Position at the surface before the atlas gutter is buried. All random
/// appearance draws are consumed here so they cannot shift subsequent sites.
#[derive(Clone, Copy)]
pub struct Stem {
    pub position: [f32; 3],
    pub height: f32,
    pub radius: f32,
    pub tone: f32,
    pub species: usize,
    pub angle: f32,
    pub variant: f32,
}

/// Shared by the Dev tile builder and fuel(). Ground receives world x,z and
/// normalized stand u,v. A cleared site returns None before the species draw.
pub fn stand(
    ox: f32,
    oz: f32,
    [a, b, c, d]: [f32; 4],
    mut ground: impl FnMut(f32, f32, f32, f32) -> Option<f32>,
) -> [Option<Stem>; 16] {
    let mut plants = [None; 16];
    let h = 0.5 * (b + c);
    if !(2.0..=1420.).contains(&h) {
        return plants;
    }
    let dx = (b + d - a - c) / 64.;
    let dz = (c + d - a - b) / 64.;
    let grade = dx * dx + dz * dz;
    if grade > 1.2 {
        return plants;
    }
    let lake = crate::water((ox + 16.).into(), (oz + 16.).into()) as f32;
    if h < lake - 14. || (h > 1190. && lake < 1000.) {
        return plants;
    }
    let mut dice = patch(ox, oz);
    let wind = (0.013 * ox - 0.0108 * oz + (oz * 0.009).sin() * 1.6).sin();
    let copse = (0.005 * ox + 0.023 * oz).cos() * 0.18 + wind * 0.29;
    let moisture = (0.51 + copse + 0.13 * dx + 0.14 * dz).clamp(0., 1.);
    // Blend the treeline into gullies beside the high lake.
    // A binary altitude cutoff made a straight strip at the old water mask.
    let upland = ramp((lake - 980.) / 284.);
    let line =
        (992. + 178. * moisture) * (1. - upland) + (1360. + wind * 21. + copse * 29.) * upland;
    let growth = ramp((line - h) / 141.) * (1. - 0.84 * ramp((grade - 0.41) * 1.27));
    let richness = ramp((moisture - 0.17) * 1.75);
    // Branching gullies collect a darker, tighter canopy. Keep
    // clearings at convex brows and shift the tree line by aspect.
    let valley = ((a + d - b - c).abs() * 0.061).min(1.);
    let lee = ramp((0.5 + 0.67 * dx - 0.38 * dz).clamp(0., 1.));
    // Link open meadows through the foothills. Retain sheltered
    // copses and leave high protected forests at full density.
    let clearing = if h < 590. && crate::regions::alpine(ox, oz) < 0.1 {
        let curl = (oz * 0.0031 + (ox * 0.006).cos()).sin();
        let bands = (ox * 0.0049 + 1.4 * curl).sin() + (oz * 0.007 + wind * 0.23).sin();
        ramp((bands + 0.42) * 0.91)
            * ramp((h - 38.) / 52.)
            * ramp((515. - h) / 170.)
            * (1. - ramp(grade * 12.))
    } else {
        0.
    };
    let density = (1. - 0.992 * clearing)
        * ((0.35 + 0.57 * richness + 0.12 * lee + 0.076 * valley) * growth).min(0.99);
    if density < 0.005 {
        return plants;
    }

    let family = dice.next();
    let tint = 0.54 * dice.next() + 0.46 * moisture;
    let cold = h > 590. || lake > 1000.;
    for (site, slot) in plants.iter_mut().enumerate() {
        if dice.next() > density {
            continue;
        }
        let u = ((site % 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
        let v = ((site / 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
        let px = ox + u * 32.;
        let pz = oz + v * 32.;
        let Some(py) = ground(px, pz, u, v) else {
            continue;
        };
        let bank = py - crate::water(px.into(), pz.into()) as f32;
        if bank < 3.8 || py > line {
            continue;
        }
        let cohort = if dice.next() < 0.63 {
            family
        } else {
            dice.next()
        };
        let age = dice.next();
        let roll = dice.next();
        let pick = (cohort * 12.) as usize;
        let (k, height) = if bank < 8. || roll < 0.16 {
            let k = if bank < 25. {
                [27, 30, 32, 28][pick % 4]
            } else {
                24 + pick
            };
            (k, 0.75 + age * 2.6)
        } else if roll < 0.35 || bank < 14. {
            (12 + pick, 4.6 + 7.3 * age)
        } else {
            // Fir, larch, cedar and hemlock dominate the high
            // valleys. Willow and birch loosely follow the water.
            let k = if cold {
                [0, 4, 5, 6, 8, 1, 4, 0, 0, 8, 1, 5][pick]
            } else if bank < 48. && roll < 0.53 {
                [7, 11, 2][pick % 3]
            } else {
                pick
            };
            (k, 12. + (7. + 9. * growth + 4. * moisture) * age)
        };
        let radius = height * RADII[k] * (0.81 + 0.39 * dice.next());
        let tone = 0.48 * tint + 0.32 * dice.next() + 0.11 * lee + 0.09 * valley;
        // Consume both draws before filtering. Adjacent parcels
        // outside the plan must retain their exact species and poses.
        let angle = dice.next() * std::f32::consts::TAU;
        let variant = dice.next();

        *slot = Some(Stem {
            position: [px, py, pz],
            height,
            radius,
            tone,
            species: k,
            angle,
            variant,
        });
    }
    plants
}

/// Tile bounds of the three groups of static, graphics-only clearances.
/// Coordinates are metres, half-open. Dev's authoring test in grove.rs bakes
/// one 16-bit 2 m occupancy mask and a post-placement bit per 8 m cell.
pub const CLEARANCE_BOUNDS: [[i32; 4]; 3] = [
    [-800, -5632, 4608, -512],
    [-8512, 4928, -7808, 6464],
    [1904, 3216, 2400, 3904],
];

// Generated from fixed_clearance + post-placement exclusions in
// graphics/src/world/grove.rs::tests::fuel_mask_dev. Keep the pre-draw
// mask separate: skipping a species draw changes the rest of that stand.
const fn mask_bytes() -> usize {
    let mut bytes = 0;
    let mut i = 0;
    while i < CLEARANCE_BOUNDS.len() {
        let [x, z, east, south] = CLEARANCE_BOUNDS[i];
        bytes += 3 * ((east - x) / 8 * ((south - z) / 8)) as usize;
        i += 1;
    }
    bytes
}

const CLEARANCE: &[u8; mask_bytes()] = include_bytes!("grove-clearance.bin");

fn clearance(x: i32, z: i32) -> (u16, bool) {
    let mut start = 0;
    for [x0, z0, x1, z1] in CLEARANCE_BOUNDS {
        let width = (x1 - x0) / 8;
        if (x0 / 8..x1 / 8).contains(&x) && (z0 / 8..z1 / 8).contains(&z) {
            let i = 3 * (start + (z - z0 / 8) * width + (x - x0 / 8)) as usize;
            let bits = u16::from_le_bytes([CLEARANCE[i], CLEARANCE[i + 1]]);
            return (bits, CLEARANCE[i + 2] != 0);
        }
        start += width * ((z1 - z0) / 8);
    }
    (0, false)
}

fn cleared(x: f32, z: f32) -> bool {
    crate::airfield_reserve(x, z)
        || relief::reserved(x, z)
        || plan::studio_cleared(x, z)
        || plan::on_plot(x, z)
        || plan::on_lane(x, z)
}

fn root_height(x: f32, z: f32, _u: f32, _v: f32) -> Option<f32> {
    let i = (x / 2.).floor() as i32;
    let j = (z / 2.).floor() as i32;
    let (bits, _) = clearance(i.div_euclid(4), j.div_euclid(4));
    let bit = i.rem_euclid(4) + 4 * j.rem_euclid(4);
    if bits & (1 << bit) != 0 || cleared(x, z) {
        return None;
    }
    Some(relief::surface(x.into(), z.into()) as f32)
}

fn patch_for_cell(x: i32, z: i32) -> [Option<Stem>; 16] {
    // Euclidean division makes cell -1 the last column of stand -1.
    let ox = (x.div_euclid(4) * 32) as f32;
    let oz = (z.div_euclid(4) * 32) as f32;
    let heights = [
        (ox, oz),
        (ox + 32., oz),
        (ox, oz + 32.),
        (ox + 32., oz + 32.),
    ]
    .map(|(a, b)| relief::coast_post(a, b));
    stand(ox, oz, heights, root_height)
}

fn site(x: i32, z: i32) -> usize {
    (x.rem_euclid(4) + 4 * z.rem_euclid(4)) as usize
}

/// All actual stems exceed this load. Sparse litter stays below it.
pub const STEM_LOAD: f32 = 0.23;

// Fill small holes where real crowns overlap an empty square. No blanket
// grass fuel and no new path through a road, clearing or mixed shoreline tile.
fn litter(plants: &[Option<Stem>; 16], cx: f32, cz: f32) -> f32 {
    let mut count = 0;
    let mut touching = 0;
    for tree in plants.iter().flatten() {
        let [x, _, z] = tree.position;
        let i = (x / 8.).floor() as i32;
        let j = (z / 8.).floor() as i32;
        if clearance(i, j) != (0, false) {
            continue;
        }
        count += 1;
        let dx = ((x - cx).abs() - 4.).max(0.);
        let dz = ((z - cz).abs() - 4.).max(0.);
        if dx * dx + dz * dz <= tree.radius * tree.radius {
            touching += 1;
        }
    }
    if count >= 5 && touching >= 2 {
        0.10 + 0.10 * count as f32 / 16.
    } else {
        0.
    }
}

/// Fuel in an 8 m BurnCell at (floor(world_x/8), floor(world_z/8)).
/// Vegetation is reconstructed independently of residency, not cached per
/// frame. A mixed road/water cell is a firebreak even if its dry edge has a tree.
pub fn fuel(x: i32, z: i32) -> f32 {
    const LIMIT: i32 = crate::HALF_EXTENT as i32 / 8;
    if !(-LIMIT..LIMIT).contains(&x) || !(-LIMIT..LIMIT).contains(&z) {
        return 0.;
    }
    if clearance(x, z) != (0, false) {
        return 0.;
    }
    let (cx, cz) = ((x * 8 + 4) as f32, (z * 8 + 4) as f32);
    let mut bank = f64::INFINITY;
    // Check the centre, then both edges on each axis. Stay on the inside
    // of each half-open cell so a road in the next cell doesn't erase this one.
    for dz in [0., -3.875, 3.875] {
        for dx in [0., -3.875, 3.875] {
            let (a, b) = (cx + dx, cz + dz);
            bank = bank.min(relief::surface(a.into(), b.into()) - crate::water(a.into(), b.into()));
            if bank <= 0. || cleared(a, b) {
                return 0.;
            }
        }
    }
    let plants = patch_for_cell(x, z);
    match plants[site(x, z)] {
        Some(s) => (STEM_LOAD + 0.026 * s.height + 0.025 * s.radius).min(1.),
        None if bank >= 3.8 => litter(&plants, cx, cz),
        None => 0.,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arc07_groves_and_firebreaks() {
        for (x, z) in [(199, 29), (198, 28), (167, 36), (165, 32), (262, 14)] {
            let tree = patch_for_cell(x, z)[site(x, z)].unwrap();
            let load = fuel(x, z);
            assert!((0.69..=1.).contains(&load));
            assert!(tree.height > 18.);
            let mut canopy = 0;
            let mut gaps = 0;
            for dz in -4i32..=4 {
                for dx in -4i32..=4 {
                    let f = fuel(x + dx, z + dz);
                    if dx.abs().max(dz.abs()) <= 2 {
                        assert!(f > STEM_LOAD);
                    }
                    if f > STEM_LOAD {
                        canopy += 1;
                    } else if f > 0. {
                        gaps += 1;
                        assert!((0.1..0.21).contains(&f));
                    }
                }
            }
            assert!((60..=81).contains(&canopy));
            if (x, z) == (199, 29) {
                assert_eq!((canopy, gaps), (63, 1));
            }
            println!("cell ({x},{z}) y {:.3}, tree {:.3}, fuel {:.3}, 5x5 25, 9x9 stems {canopy} litter {gaps}",
                crate::query((x*8+4) as f32,(z*8+4) as f32),tree.height,load);
        }

        // district-runtime.bin triangle 21576, road tag 25, and a surveyed
        // street on the peninsula. The first one is near the demo trees.
        assert!(relief::reserved(1544.7854, 169.9756));
        assert!(plan::on_lane(1284., -1676.));
        assert_eq!(crate::pavement(1204., 5764.), crate::Pavement::Strip);
        for (x, z) in [(193, 21), (160, -210), (150, 720)] {
            assert_eq!(fuel(x, z), 0.);
        }
        // Open sea and the city's elevated lake.
        for (x, z) in [(199, 45), (308, -416)] {
            let (a, b) = ((x * 8 + 4) as f64, (z * 8 + 4) as f64);
            assert!(relief::surface(a, b) < crate::water(a, b));
            assert_eq!(fuel(x, z), 0.);
        }
        // The island, west lodge and eastern cape each have a static mask.
        assert!(clearance(0, -200).1);
        assert_ne!(clearance(-992, 624).0, 0);
        assert_ne!(clearance(264, 438).0, 0);
        for (x, z) in [(0, -200), (-992, 624), (264, 438)] {
            assert_eq!(fuel(x, z), 0.);
        }
    }

    #[test]
    fn dry_gaps_require_nearby_crowns() {
        let (x, z) = (202, 26);
        let (cx, cz) = ((x * 8 + 4) as f32, (z * 8 + 4) as f32);
        let mut trees = patch_for_cell(x, z);
        assert!(trees[site(x, z)].is_none());
        let load = fuel(x, z);
        assert!((0.10..0.20).contains(&load));
        assert_eq!(litter(&trees, cx, cz), load);
        println!("dry canopy gap ({x},{z}): {load} litter");

        // The same unoccupied square without overhanging crowns stays bare.
        for tree in trees.iter_mut().flatten() {
            tree.radius = 0.;
        }
        assert_eq!(litter(&trees, cx, cz), 0.);
        // Even overhanging crowns cannot seed a whole sparse or empty patch.
        let mut sparse = [None; 16];
        for (slot, tree) in sparse[..4]
            .iter_mut()
            .zip(patch_for_cell(x, z).into_iter().flatten())
        {
            *slot = Some(Stem {
                radius: 50.,
                ..tree
            });
        }
        assert_eq!(litter(&sparse, cx, cz), 0.);
        assert_eq!(litter(&[None; 16], 0., 0.), 0.);

        // A real bare spot, an urban reservation and the sea remain barriers.
        assert!(patch_for_cell(203, 32)[site(203, 32)].is_none());
        assert_eq!(fuel(203, 32), 0.);
        assert_eq!(fuel(196, 25), 0.);
        assert_eq!(fuel(199, 45), 0.);
    }

    #[test]
    fn signed_sites_and_world_limits() {
        let (i, j) = (-485, -481);
        let tree = patch_for_cell(i, j)[site(i, j)].unwrap();
        let [x, _, z] = tree.position;
        assert_eq!(((x / 8.).floor() as i32, (z / 8.).floor() as i32), (i, j));
        let low = fuel(i, j);
        assert!(low > 0. && low < 0.5);
        assert_eq!(fuel(199, 29), 1.);
        assert_eq!(fuel(i, j), low);
        for edge in [i32::MIN, -3073, 3072, i32::MAX] {
            assert_eq!(fuel(edge, 0), 0.);
            assert_eq!(fuel(0, edge), 0.);
        }
        for (x, z) in [(-3072, -3072), (3071, 3071)] {
            assert!((0.0..=1.).contains(&fuel(x, z)));
        }
    }
}
