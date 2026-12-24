//! A stream tile contains one compact stem record per tree, appended after
//! the opaque vertices. The tree pipeline consumes that tail as *instances*.
//! It draws the elevation and plan views of the same Blender tree.
//! Rebuild the atlas with graphics/tools/grove.py.
use super::{district, Mesh, Vertex};
use glam::Vec3;
use std::ops::Range;

// Near stems also seed the sun-ray index in gpu/crowns.rs.
// On detailed stream tiles the same two counters mark the ends of the
// overstorey and understorey ranges in the instance tail.
pub(crate) fn ranges(
    count: u32,
    tiers: Range<u32>,
    delta: Vec3,
    radius: f32,
) -> (Range<u32>, Range<u32>) {
    // Conservatively subtract the entire tile extent. Trees fade before
    // reaching the edge of the range, so crossing a boundary never changes
    // the silhouette of a visible stand.
    let near = delta.length() - radius;
    let end = if near >= 5400. {
        0
    } else if near >= 2300. {
        tiers.start
    } else if near >= 940. {
        tiers.end
    } else {
        count
    };
    let layers = if near < 330. { 24 } else { 12 };
    (0..layers, 0..end)
}

fn partition(stems: &mut [Vertex], low: f32) -> usize {
    let mut limit = 0;
    for i in 0..stems.len() {
        if stems[i].n[0] >= low {
            stems.swap(limit, i);
            limit += 1;
        }
    }
    limit
}

fn ramp(a: f32) -> f32 {
    let u = a.clamp(0., 1.);
    u * u * (3. - 2. * u)
}
fn fixed_clearance(x: f32, z: f32, atlas: Option<u8>) -> bool {
    #[cfg(not(feature = "survey143"))]
    if atlas.map_or_else(
        || super::kovik::cleared(x, z),
        |mask| super::kovik::zone(x, z) & mask != 0,
    ) {
        return true;
    }
    if atlas.is_some() {
        #[cfg(not(feature = "survey143"))]
        if super::kovik::port_clear(x, z) {
            return true;
        }
        if (-800. ..800.).contains(&x) && (-2400. ..-800.).contains(&z) {
            const CLEAR: &[u8; 20000] = include_bytes!("../../assets/atlas154/grove.bin");
            let bit =
                ((z + 2400.) as usize / 4).min(399) * 400 + ((x + 800.) as usize / 4).min(399);
            if CLEAR[bit / 8] & (1 << (bit % 8)) != 0 {
                return true;
            }
        }
        if (1904. ..2400.).contains(&x) && (3216. ..3904.).contains(&z) {
            return true;
        }
    }
    super::lodge::reserve(x, z) || district::reserve(x, z) || super::streets::on_drive(x, z)
}

fn protected(x: f32, z: f32, atlas: Option<u8>) -> bool {
    fixed_clearance(x, z, atlas)
        || sky_world::airfield_reserve(x, z)
        || sky_world::plan::studio_cleared(x, z)
        || sky_world::plan::on_plot(x, z)
        || sky_world::plan::on_lane(x, z)
}

// Integrate projected crown areas on the existing 16 m irradiance grid.
// A vertex sees portions of the surrounding four stands. Small crowns
// contribute less shade, unlike an altitude-based uniform forest mask.
fn canopy(
    atlas: Option<u8>,
    bake: super::lighting::Bake,
    vertices: &mut [Vertex],
    first: usize,
    x: f32,
    z: f32,
) {
    if bake == super::lighting::Bake::Night {
        return;
    }
    let (terrain, plants) = vertices.split_at_mut(first);
    let sun = [true, false].map(|day| {
        let s = bake.direction(day);
        // A low sun is cut off by neighbouring crowns. Use a shorter
        // effective path for the understorey in the combined mask.
        s * (-0.46 / s.y.max(0.45))
    });
    for tree in plants {
        let [height, radius, _] = tree.n;
        if height < 4. {
            continue;
        }
        let area = (2.25 / 256.) * radius * radius;
        for (channel, light) in sun.iter().enumerate() {
            if !bake.needs(channel == 0) {
                continue;
            }
            let u = (tree.p[0] - x + light.x * height).clamp(0., 1024.) / 16.;
            let v = (tree.p[2] - z + light.z * height).clamp(0., 1024.) / 16.;
            let (i, j) = ((u as usize).min(63), (v as usize).min(63));
            let a = j * 65 + i;
            let (b, c) = (u - i as f32, v - j as f32);
            let k = 2 + channel;
            terrain[a].paint[k] += area * (1. - b) * (1. - c);
            terrain[a + 1].paint[k] += area * b * (1. - c);
            terrain[a + 65].paint[k] += area * (1. - b) * c;
            terrain[a + 66].paint[k] += area * b * c;
        }
    }
    for (i, v) in terrain[..4225].iter_mut().enumerate() {
        let (col, row) = (i % 65, i / 65);
        if col == 0 || row == 0 || col == 64 || row == 64 {
            // Avoid a seam between two independently streamed sets of
            // plants. Shared edge nodes use a common biome estimate.
            let [a, h, b] = v.p;
            let density = 0.22 + 0.14 * (0.013 * a - 0.0108 * b + 1.6 * (0.009 * b).sin()).sin();
            let shade = if protected(a, b, atlas) {
                0.
            } else {
                density
                    * ramp((h - 10.) / 35.)
                    * ramp((1160. - h) / 260.)
                    * ramp((v.n[1] - 0.68) * 4.)
            };
            if bake.needs(true) {
                v.paint[2] = shade;
            }
            if bake.needs(false) {
                v.paint[3] = shade;
            }
        } else {
            for k in 2..4 {
                let strength = v.paint[k];
                v.paint[k] = strength / (1. + strength);
            }
        }
    }
    // Coastal refinements duplicate the corner nodes. Sample the same
    // mask so that the denser beach mesh shares the inland light level.
    let (grid, coast) = terrain.split_at_mut(4225);
    for v in coast {
        let u = (v.p[0] - x) / 16.;
        let w = (v.p[2] - z) / 16.;
        let (col, row) = ((u as usize).min(63), (w as usize).min(63));
        let at = col + 65 * row;
        let (b, c) = (u - col as f32, w - row as f32);
        for k in 2..4 {
            let [q, r, t, s] = [at, at + 1, at + 65, at + 66].map(|j| grid[j].paint[k]);
            v.paint[k] = (q + (r - q) * b) * (1. - c) + (t + (s - t) * b) * c;
        }
    }
}
// At a 16 m / 2 m join, the coastal triangle fan is not the
// interpolation plane of either grid. Use the exact emitted triangles.
fn fan_height(m: &Mesh, span: Range<u32>, x: f32, z: f32) -> Option<f32> {
    for tri in m.indices[span.start as usize..span.end as usize].chunks_exact(3) {
        let [a, b, c] = [tri[0], tri[1], tri[2]].map(|k| Vec3::from(m.vertices[k as usize].p));
        let q = Vec3::new(x, 0., z) - a;
        let area = |u: Vec3, v: Vec3| u.x * v.z - u.z * v.x;
        let r = area(b - a, c - a);
        let (u, v) = (area(q, c - a) / r, area(b - a, q) / r);
        if u >= 0. && v >= 0. && u + v <= 1. {
            return Some(a.y + u * (b.y - a.y) + v * (c.y - a.y));
        }
    }
    None
}

impl Mesh {
    pub(super) fn decorate(&mut self, x: f32, z: f32, fans: &[Range<u32>]) {
        self.glass_start = self.vertices.len() as u32;
        // Reuse the vertices already sampled by detailed(). Each patch has
        // two independent planar slopes and four-by-four stratified sites.
        for j in 0..32 {
            for i in 0..32 {
                // Preserve the original density and stable seeding per 32 m stand.
                let at = 2 * i + j * 130;
                let corners = [at, at + 2, at + 130, at + 132].map(|q| self.vertices[q].p[1]);
                let ox = x + 32. * i as f32;
                let oz = z + 32. * j as f32;
                let plants = sky_world::battle::fuel::stand(ox, oz, corners, |px, pz, u, v| {
                    if protected(px, pz, self.atlas) {
                        return None;
                    }
                    let (sx, sz) = ((u * 2.) as usize, (v * 2.) as usize);
                    let q = at + sx + 65 * sz;
                    let [sw, se, nw, ne] =
                        [q, q + 1, q + 65, q + 66].map(|p| self.vertices[p].p[1]);
                    let (fu, fv) = (u * 2. - sx as f32, v * 2. - sz as f32);
                    let py = if let Some(span) = fans
                        .get(2 * i + sx + 64 * (j * 2 + sz))
                        .filter(|s| !s.is_empty())
                    {
                        fan_height(self, span.clone(), px, pz).unwrap_or_else(|| super::bed(px, pz))
                    } else if fu + fv <= 1. {
                        sw + fu * (se - sw) + fv * (nw - sw)
                    } else {
                        ne + (1. - fu) * (nw - ne) + (1. - fv) * (se - ne)
                    };
                    Some(py)
                });
                let terrain = self.vertices[at].paint;
                // The fraction stores low-sun exposure, the integer high sun.
                let occlusion = (terrain[0] * 255.).round() + 0.5 * terrain[1];
                for tree in plants.into_iter().flatten() {
                    let [px, py, pz] = tree.position;
                    let height = tree.height;
                    if district::downtown(px, pz) || district::island(px, pz) {
                        continue;
                    }
                    self.vertices.push(Vertex {
                        // The two transparent gutter pixels and first bark
                        // pixels must be below the surface even on steep faces.
                        p: [px, py - height * 0.06 - 0.11, pz],
                        n: [height, tree.radius, tree.tone],
                        paint: [tree.species as f32, tree.angle, tree.variant, occlusion],
                        part: 2.,
                    });
                }
            }
        }

        canopy(
            self.atlas,
            self.bake,
            &mut self.vertices,
            self.glass_start as usize,
            x,
            z,
        );
        let stems = &mut self.vertices[self.glass_start as usize..];
        let tall = partition(stems, 12.);
        let mid = tall + partition(&mut stems[tall..], 4.);
        self.casters = tall as u32..mid as u32;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Extract the private static vegetation exclusions, not a snapshot of
    // tree density. Terrain edits, water and Studio plots remain live inputs.
    #[cfg(not(feature = "survey143"))]
    #[test]
    fn fuel_mask_dev() {
        use sky_world::battle::fuel::CLEARANCE_BOUNDS;
        let path = std::env::var_os("SKYARC_FUEL_MASK");
        let mut bytes = Vec::new();
        let mut blocked = 0;
        for [x0, z0, x1, z1] in CLEARANCE_BOUNDS {
            for z in (z0..z1).step_by(8) {
                for x in (x0..x1).step_by(8) {
                    let mut site_mask = 0u16;
                    let mut post = false;
                    for index in 0..16 {
                        let a = (x + 1 + 2 * (index % 4)) as f32;
                        let b = (z + 1 + 2 * (index / 4)) as f32;
                        if fixed_clearance(a, b, Some(127)) {
                            site_mask |= 1 << index;
                        }
                        post |= district::downtown(a, b)
                            || district::island(a, b)
                            || super::super::dam06::on_new_road(a, b);
                    }
                    bytes.extend_from_slice(&site_mask.to_le_bytes());
                    bytes.push(u8::from(post));
                    blocked += usize::from(site_mask != 0 || post);
                }
            }
        }
        assert!(blocked > 1000);
        eprintln!(
            "Dev grove exclusions: {} bytes, {blocked} firebreaks",
            bytes.len()
        );
        if let Some(path) = path {
            std::fs::write(path, bytes).unwrap();
        } else {
            let packaged =
                include_bytes!("../../../crates/sky-world/src/battle/grove-clearance.bin");
            assert!(
                bytes == packaged.as_slice(),
                "Dev forest exclusions need rebuilding"
            );
        }
    }

    #[cfg(not(feature = "survey143"))]
    #[test]
    fn fuel_matches_dev_grove() {
        use super::super::{detailed_map, lighting::Bake, SIDE};
        use sky_world::battle::fuel::{fuel, STEM_LOAD};

        // These four small footprints stay inside their own tiles. Exclusions
        // are checked against the actual renderer, not its exported mask.
        for (i, j) in [(199i32, 29i32), (199, 42), (651, 517), (-485, -481)] {
            let col = (SIDE as i32 / 2 + i.div_euclid(128)) as usize;
            let row = (SIDE as i32 / 2 + j.div_euclid(128)) as usize;
            let tile = detailed_map(row * SIDE + col, Bake::Night, Some(127));
            let trees = &tile.vertices[tile.glass_start as usize..];
            let mut matched = 0;
            let mut gaps = 0;
            for z in j - 4..=j + 4 {
                for x in i - 4..=i + 4 {
                    let load = fuel(x, z);
                    let tree = trees.iter().find(|tree| {
                        (tree.p[0] / 8.).floor() as i32 == x && (tree.p[2] / 8.).floor() as i32 == z
                    });
                    let (cx, cz) = ((x * 8 + 4) as f32, (z * 8 + 4) as f32);
                    let blocked = [0., -3.875, 3.875].into_iter().any(|dz| {
                        [0., -3.875, 3.875].into_iter().any(|dx| {
                            let (a, b) = (cx + dx, cz + dz);
                            protected(a, b, Some(127))
                                || district::downtown(a, b)
                                || district::island(a, b)
                                || super::super::dam06::on_new_road(a, b)
                                || sky_world::relief::surface(a.into(), b.into())
                                    <= sky_world::water(a.into(), b.into())
                        })
                    });
                    if blocked {
                        assert_eq!(load, 0., "barrier at ({x},{z})");
                        continue;
                    }
                    assert_eq!(tree.is_some(), load > STEM_LOAD, "mismatch at ({x},{z})");
                    if let Some(tree) = tree {
                        if (x, z) == (199, 29) {
                            assert!((tree.n[0] - 31.18).abs() < 0.01);
                        }
                        matched += 1;
                    } else if load > 0. {
                        let overlapping = trees
                            .iter()
                            .filter(|tree| {
                                let dx = ((tree.p[0] - cx).abs() - 4.).max(0.);
                                let dz = ((tree.p[2] - cz).abs() - 4.).max(0.);
                                dx * dx + dz * dz <= tree.n[1] * tree.n[1]
                            })
                            .count();
                        assert!(overlapping >= 2, "bare gap at ({x},{z})");
                        gaps += 1;
                    }
                }
            }
            assert!(matched > 0);
            if (i, j) == (199, 29) {
                assert_eq!((matched, gaps), (63, 1));
            }
            eprintln!("Dev grove ({i},{j}) 9x9: {matched} stems, {gaps} dry canopy gaps");
        }
    }

    #[test]
    fn planned_districts_exclude_wild_trees_before_canopy_shading() {
        use super::super::{detailed_for, lighting::Bake, SIDE};
        let mut outside = 0;
        for z in -4..=-1 {
            for x in -1..=3 {
                let id =
                    (SIDE / 2).wrapping_add_signed(z) * SIDE + (SIDE / 2).wrapping_add_signed(x);
                let m = detailed_for(id, Bake::Night);
                for tree in &m.vertices[m.glass_start as usize..] {
                    let [x, _, z] = tree.p;
                    assert!(
                        !district::island(x, z) && !district::downtown(x, z),
                        "{x} {z}"
                    );
                    outside += 1;
                }
            }
        }
        assert!(outside > 100);
    }
    #[test]
    fn canopy_masks_track_both_suns_and_join_across_tiles() {
        use super::super::{detailed, SIDE};
        let id = (SIDE / 2 + 4) * SIDE + SIDE / 2 + 5;
        let a = detailed(id);
        let b = detailed(id + 1);
        let mut shifted = 0;
        for tree in &a.vertices[..a.glass_start as usize] {
            let [_day, _evening, d, e] = tree.paint;
            assert!((0.0..=1.0).contains(&d) && (0.0..=1.0).contains(&e));
            shifted += usize::from((d - e).abs() > 0.015);
        }
        assert!(shifted > 10);
        for j in 0..65 {
            assert_eq!(a.vertices[65 * j + 64].paint, b.vertices[65 * j].paint);
        }
    }

    #[test]
    fn all_pairs_of_blender_views_are_distinct_and_in_bounds() {
        let atlas = include_bytes!("../../assets/grove.rgba8");
        assert_eq!(atlas.len(), 1024 * 1024 * 4);
        let mut signatures = std::collections::BTreeSet::new();
        for k in 0..72 {
            let mut count = 0;
            let mut signature = 1_u64;
            for y in 0..112 {
                for x in 0..128 {
                    let i = (y + k / 8 * 112) * 1024 + x + k % 8 * 128;
                    let a = atlas[i * 4 + 3];
                    if a > 0 {
                        assert!((1..127).contains(&x) && (1..111).contains(&y));
                        count += 1;
                    }
                    signature = signature.wrapping_mul(1000003) ^ u64::from(a);
                }
            }
            assert!(count > 2000 && count < 128 * 112 * 8 / 10);
            assert!(signatures.insert(signature));
            let mut small = 0;
            for y in 1008..1024 {
                for x in 0..14 {
                    let alpha = atlas[4 * (1024 * y + k * 14 + x) + 3];
                    if y == 1008 || y == 1023 || x == 0 || x == 13 {
                        assert_eq!(alpha, 0);
                    }
                    small += usize::from(alpha >= 106);
                }
            }
            let ratio = (128 * 112 * small) as f32 / (12 * 14 * count) as f32;
            assert!((0.90..1.10).contains(&ratio), "tile {k}: coverage {ratio}");
        }
    }

    #[test]
    fn trunks_intersect_drawn_hillsides() {
        use super::super::{detailed, SIDE};
        // Inspect actual triangles (including the 2 m transition fans)
        // near the woodland flight path, lake and outer fjord.
        let mut n = 0;
        for (tx, tz) in [(2, 5), (2, 6), (5, 4), (-4, 4), (3, 19), (4, 20)] {
            let m =
                detailed((tz + SIDE as i32 / 2) as usize * SIDE + (tx + SIDE as i32 / 2) as usize);
            let cell = |p: Vec3| {
                let u = p.x / 32. - (tx * 32) as f32;
                let v = p.z / 32. - (tz * 32) as f32;
                u as usize + v as usize * 32
            };
            let mut tris = vec![Vec::new(); 32 * 32];
            for tri in m.indices.chunks_exact(3) {
                let [a, b, c] =
                    [tri[0], tri[1], tri[2]].map(|i| Vec3::from(m.vertices[i as usize].p));
                tris[cell((a + b + c) / 3.)].push([a, b, c]);
            }
            for stem in &m.vertices[m.glass_start as usize..] {
                let root = Vec3::from(stem.p);
                let on_surface = tris[cell(root)].iter().any(|&[a, b, c]| {
                    let cross = |a: Vec3, b: Vec3| a.x * b.z - a.z * b.x;
                    let denom = cross(b - a, c - a);
                    let u = cross(root - a, c - a) / denom;
                    let v = cross(b - a, root - a) / denom;
                    let surface = a.y + u * (b.y - a.y) + v * (c.y - a.y);
                    u >= 0. && v >= 0. && u + v <= 1. && root.y + stem.n[0] * 0.03 <= surface
                });
                assert!(on_surface, "floating tree at {root:?}");
                n += 1;
            }
        }
        assert!(n > 1000);
    }

    #[test]
    fn vegetation_ranges_are_conservative_and_omit_empty_tiers() {
        for (near, want) in [
            (0, (24, 96)),
            (350, (12, 96)),
            (939, (12, 96)),
            (940, (12, 80)),
            (2300, (12, 61)),
            (5399, (12, 61)),
            (5400, (12, 0)),
        ] {
            let (layers, instances) = ranges(96, 61..80, Vec3::X * (near + 810) as f32, 810.);
            assert_eq!((layers.len(), instances.len()), want);
        }
    }

    // Reproduce the independent SkyArcWeb/tests/valley.mjs comparison.
    // The old land area is compared separately, so the new rim cannot
    // inflate the count. Omit urban/garden trees in both surveys.
    #[test]
    #[ignore = "full map audit, run --release -- --ignored --nocapture"]
    fn full_forest_census() {
        let mut counts = [0u32; 36];
        let mut legacy = 0;
        let mut slope = 0;
        let mut upper = 0;
        let mut valley = 0;
        let mut peak = 0;
        let mut land = Mesh::default();
        for j in -24..24 {
            for i in -24..24 {
                let (x, z) = ((i * 1024) as f32, (j * 1024) as f32);
                land.vertices.clear();
                for l in 0..65 {
                    for k in 0..65 {
                        let u = x + k as f32 * 16.;
                        let v = z + l as f32 * 16.;
                        land.vertices.push(Vertex {
                            p: [u, super::super::bed(u, v), v],
                            n: [0., 1., 0.],
                            paint: [0.; 4],
                            part: 0.,
                        });
                    }
                }
                land.decorate(x, z, &[]);
                let stems = &land.vertices[land.glass_start as usize..];
                peak = peak.max(stems.len());
                for (q, stem) in stems.iter().enumerate() {
                    let [u, root, v] = stem.p;
                    let k = stem.paint[0] as usize;
                    assert!(k < 36);
                    assert_eq!(k >= 12, q >= land.casters.start as usize);
                    assert_eq!(k >= 24, q >= land.casters.end as usize);
                    assert!(!protected(u, v, None));
                    let y = root + stem.n[0] * 0.06 + 0.11;
                    assert!(y > sky_world::water(u.into(), v.into()) as f32 + 3.79);
                    counts[k] += 1;
                    if u.abs() > 15400. || v.abs() > 15400. {
                        continue;
                    }
                    legacy += 1;
                    if y >= 300.
                        && f32::hypot(
                            super::super::bed(u + 5., v) - super::super::bed(u - 5., v),
                            super::super::bed(u, v + 5.) - super::super::bed(u, v - 5.),
                        ) > 1.
                    {
                        slope += 1;
                    }
                    if (900.0..1200.).contains(&y) {
                        upper += 1;
                    }
                    if (u - 5210.).powi(2) + (v - 4140.).powi(2) < 90000. {
                        valley += 1;
                    }
                }
            }
        }
        println!("Census: total {} original {legacy} slopes {slope} upperBand {upper} valley {valley} peakPerTile {peak} species {counts:?}",counts.iter().sum::<u32>());
        assert!(legacy >= 840892 && slope >= 664408 && upper >= 87454 && valley >= 1721);
        assert!(counts.iter().all(|n| *n > 1000));
    }
}
