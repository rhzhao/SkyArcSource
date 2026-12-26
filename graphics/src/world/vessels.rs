//! A light-space depth tile per moored vessel. Tiles use the exact indexed
//! survey, including rigging, and the same wave transform as the colour pass.
//! These offsets are part of the settlement, never shared across rebuilds.
use super::{lighting::Bake, Mesh};
use glam::Vec3;
use std::ops::Range;

#[derive(Clone)]
pub(crate) struct Vessel {
    pub indices: Range<u32>,
    sphere: [f32; 4],
    low: Vec3,
    high: Vec3,
    waterline: f32,
}
const TILE: u32 = 256;
const SIDE: usize = 192;
const CELL: f32 = 256.;
const SEA: f32 = 4.; // all eight wave amplitudes, including strong waves

fn columns(n: usize) -> u32 {
    (n as f64).sqrt().ceil() as u32
}
pub(crate) fn side(n: usize) -> u32 {
    (TILE * columns(n)).max(1)
}

// The last partial row of the atlas stays clear. Scissor each draw so
// even a vertex outside its declared sphere cannot touch another hull.
pub(crate) fn tile(slot: usize, count: usize) -> [u32; 3] {
    debug_assert!(slot < count);
    let n = columns(count);
    [(slot as u32 % n) * TILE, (slot as u32 / n) * TILE, TILE]
}

// Absolute bounds on waves.wgsl: |h| < 3.4 m and |grad h| < 1.1
// including phase warp and the strong-wave multiplier. Bound the actual
// packed lever arm, not a guessed ship size.
fn displacement(v: &super::Vertex) -> f32 {
    if v.part == 87. {
        // Projected onto both axes when registering the lake hulls.
        let dx = v.p[0] - (-7936. + (v.paint[3] - 2.5) * 4.8);
        return 0.076 + 0.046 * dx.hypot(v.p[1] - 738.) + 0.005;
    }
    if !(70.0..84.0).contains(&v.part) {
        return 0.;
    }
    let bits = v.paint[3] as u32;
    let dx = (bits & 4095) as f32 - 2048.;
    let dz = (bits >> 12) as f32 - 2048.;
    let strength = if v.part >= 79. { 0.39 } else { 0.76 };
    strength * (3.4 + 1.1 * dx.hypot(dz) * (0.22 / 16.))
}

pub(crate) fn register(m: &mut Mesh, first: usize) {
    let indices = &m.indices[first..];
    if indices.is_empty() {
        return;
    }
    let waterline = if m.vertices[indices[0] as usize].part == 87. {
        738.
    } else {
        0.
    };
    let mut low = Vec3::splat(f32::INFINITY);
    let mut high = -low;
    for &ix in indices {
        let v = &m.vertices[ix as usize];
        let p = Vec3::from_array(v.p);
        let axes = if v.part == 87. {
            Vec3::new(1., 1., 0.)
        } else {
            Vec3::Y
        };
        let offset = axes * displacement(v);
        low = low.min(p - offset);
        high = high.max(p + offset);
    }
    let center = (low + high) * 0.5;
    // Leave a clear border around every tile, including bilinear PCF taps.
    let radius = (high - center).length() * 1.04 + 0.25;
    m.vessels.push(Vessel {
        indices: first as u32..m.indices.len() as u32,
        sphere: center.extend(radius).to_array(),
        waterline,
        low,
        high,
    });
}

fn cell(x: f32) -> usize {
    (((x + super::SPAN) / CELL).floor() as usize).min(SIDE - 1)
}

// Only one directory read for open ocean. Union both fixed suns for the
// interactive survey. The camera and wave phase are intentionally absent:
// the grid covers ALL receiver positions of all supported displacements.
pub(super) fn append(data: &mut Vec<[f32; 4]>, ships: &[Vessel], bake: Bake) {
    assert_eq!(super::SPAN * 2., SIDE as f32 * CELL);
    if ships.is_empty() || bake == Bake::Night {
        data.push([0.; 4]);
        return;
    }
    let start = data.len();
    let grid = start + 1 + ships.len();
    data.push([
        ships.len() as f32,
        columns(ships.len()) as f32,
        grid as f32,
        0.,
    ]);
    data.extend(ships.iter().map(|v| v.sphere));
    let mut cells = std::collections::BTreeMap::<usize, Vec<usize>>::new();
    let mut sea_ceiling = 0_f32;
    for (id, ship) in ships.iter().enumerate() {
        if ship.waterline == 0. {
            sea_ceiling = sea_ceiling.max(ship.high.y);
        }
        for day in [true, false] {
            if !bake.needs(day) {
                continue;
            }
            let sun = bake.direction(day);
            if sun.y <= 0. {
                continue;
            }
            let reach = -sun * ((ship.high.y - ship.waterline + SEA).max(0.) / sun.y);
            let lo = ship.low + reach.min(Vec3::ZERO) - Vec3::splat(3.);
            let hi = ship.high + reach.max(Vec3::ZERO) + Vec3::splat(3.);
            for z in cell(lo.z)..=cell(hi.z) {
                for x in cell(lo.x)..=cell(hi.x) {
                    let ids = cells.entry(z * SIDE + x).or_default();
                    if ids.last() != Some(&id) {
                        ids.push(id);
                    }
                }
            }
        }
    }
    // Keep the sea and lake bands separate. A 738 m rental should not
    // turn on the atlas lookup on every hillside above the tallest mast.
    data[start][3] = sea_ceiling;
    data.resize(grid + SIDE * SIDE, [0.; 4]);
    for (i, ids) in cells {
        let a = data.len();
        data.extend(ids.iter().map(|&id| [id as f32, 0., 0., 0.]));
        data[grid + i] = [a as f32, data.len() as f32, 0., 0.];
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    // Reordering buildings in cluster() used to invalidate the ranges of
    // all six lake rentals. A test against isolated hull meshes can't see it.
    #[test]
    fn settlement_preserves_vessel_ranges_and_separates_static_casters() {
        for atlas in [Some(127), None] {
            let m = super::super::map_settlements(true, Bake::Survey, atlas);
            let mut end = 0;
            let mut total = [0; 2];
            let mut stale = vec![];
            let mut duplicate = vec![];
            for (slot, boat) in m.vessels.iter().enumerate() {
                let r = &boat.indices;
                assert!(r.start >= end && !r.is_empty() && r.len() % 3 == 0);
                end = r.end;
                let lake = boat.waterline == 738.;
                total[usize::from(lake)] += 1;
                let center = Vec3::from_slice(&boat.sphere);
                let model = m.indices[r.start as usize..r.end as usize]
                    .iter()
                    .all(|&ix| {
                        let v = &m.vertices[ix as usize];
                        let belongs = if lake {
                            v.part == 87. && v.paint[3] == slot as f32
                        } else {
                            v.part == 5. || (70.0..84.0).contains(&v.part)
                        };
                        let p = Vec3::from_array(v.p);
                        belongs
                            && p.cmpge(boat.low).all()
                            && p.cmple(boat.high).all()
                            && center.distance(p) < boat.sphere[3]
                    });
                let visible = m
                    .scenery
                    .iter()
                    .any(|t| t.far.start <= r.start && t.far.end >= r.end);
                if !model || !visible {
                    stale.push(slot);
                }
                if m.casters.start < r.end && m.casters.end > r.start {
                    duplicate.push(slot);
                }
            }
            eprintln!("atlas {atlas:?} sea/lake {total:?} misbound {stale:?} static {duplicate:?}");
            assert_eq!(total, [26, 6]);
            assert!(stale.is_empty() && duplicate.is_empty());
        }
    }

    #[test]
    fn vessel_atlas_rows_are_disjoint_after_adding_lake() {
        let mut m = Mesh::default();
        m.canoes();
        crate::harbour::populate(&mut m);
        let n = m.vessels.len();
        let mut rects = std::collections::BTreeSet::new();
        let mut data = Vec::new();
        append(&mut data, &m.vessels, Bake::Survey);
        assert!(data[0][3] > 0. && data[0][3] < 60.);
        let grid = data[0][2] as usize;
        for (slot, v) in m.vessels.iter().enumerate() {
            let [x, y, w] = tile(slot, n);
            assert!(x + w <= side(n) && y + w <= side(n) && rects.insert([x, y]));
            if v.waterline == 0. {
                assert!(v.high.y <= data[0][3]);
            } else {
                assert_eq!(v.waterline, 738.);
                assert!(v.high.y < 743. && v.low.y > 733.);
            }
            for day in [true, false] {
                let light = Bake::Survey.direction(day);
                for &ix in &m.indices[v.indices.start as usize..v.indices.end as usize] {
                    let a = &m.vertices[ix as usize];
                    let p = Vec3::from(a.p);
                    for sign in [-1., 1.] {
                        let q = p + Vec3::Y * (sign * displacement(a));
                        let r = q - light * ((q.y - v.waterline + SEA).max(0.) / light.y);
                        let record = data[grid + cell(r.x) + SIDE * cell(r.z)];
                        assert!(data[record[0] as usize..record[1] as usize]
                            .iter()
                            .any(|e| e[0] as usize == slot));
                    }
                }
            }
        }
    }

    #[test]
    fn harbour_indexes_actual_hulls_and_both_ends_of_every_solar_projection() {
        let mut m = Mesh::default();
        crate::harbour::populate(&mut m);
        eprintln!(
            "vessel tiles={} side={}",
            m.vessels.len(),
            side(m.vessels.len())
        );
        assert!(m.vessels.len() >= 18);
        let mut night = vec![];
        append(&mut night, &m.vessels, Bake::Night);
        assert_eq!(night, [[0.; 4]]);
        let mut flags = [false; 2];
        for bake in [Bake::Survey, Bake::Sun(true), Bake::Sun(false)] {
            let mut data = Vec::new();
            append(&mut data, &m.vessels, bake);
            let grid = data[0][2] as usize;
            let mut last = 0;
            for (id, v) in m.vessels.iter().enumerate() {
                assert!(v.indices.start >= last);
                last = v.indices.end;
                let [x, y, z, r] = v.sphere;
                if bake == Bake::Survey {
                    eprintln!(
                        "ship {id:02} x={x:.1} y={y:.1} z={z:.1} r={r:.1} tris={}",
                        v.indices.len() / 3
                    );
                }
                for &ix in &m.indices[v.indices.start as usize..v.indices.end as usize] {
                    let a = &m.vertices[ix as usize];
                    assert!(a.part == 5. || (70.0..84.0).contains(&a.part));
                    flags[usize::from(a.part != 5.)] = true;
                    for sign in [-1., 1.] {
                        let p = Vec3::from_array(a.p) + Vec3::Y * (sign * displacement(a));
                        assert!(p.distance(Vec3::new(x, y, z)) < r * 0.97);
                        for day in [true, false] {
                            if !bake.needs(day) {
                                continue;
                            }
                            let sun = bake.direction(day);
                            let q = p - sun * ((p.y + SEA).max(0.) / sun.y);
                            let h = data[grid + cell(q.x) + SIDE * cell(q.z)];
                            assert_eq!(
                                data[h[0] as usize..h[1] as usize]
                                    .iter()
                                    .filter(|a| a[0] == id as f32)
                                    .count(),
                                1
                            );
                        }
                    }
                }
            }
        }
        assert_eq!(flags, [true, true]);
    }
}
