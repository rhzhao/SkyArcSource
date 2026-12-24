//! Test-only site catalogue for comparing map edits against the Build 127 survey.
//! The game does not load a building illumination atlas.
use super::{lighting::Bake, Mesh, Vec3};
use std::collections::HashMap;

#[cfg_attr(not(all(test, feature = "survey143")), allow(dead_code))]
pub(super) struct Site {
    range: std::ops::Range<usize>,
    name: &'static str,
    center: Vec3,
}

fn collecting(bake: Bake) -> bool {
    if !bake.needs(true) {
        return false;
    }
    cfg!(all(test, feature = "survey143"))
}
pub(super) fn district_sites(bake: Bake) -> HashMap<u32, &'static str> {
    let mut owners = HashMap::new();
    if collecting(bake) {
        for line in include_str!("../../assets/day-sites.csv").lines() {
            let (name, parts) = line.split_once(',').unwrap();
            for id in parts.split_whitespace() {
                assert!(owners.insert(id.parse().unwrap(), name).is_none());
            }
        }
    }
    owners
}
impl Mesh {
    pub(super) fn day_site(
        &mut self,
        start: usize,
        name: &'static str,
        center: Vec3,
        _source: u32,
    ) {
        if collecting(self.bake) && start < self.indices.len() {
            self.daylight_sites.push(Site {
                range: start..self.indices.len(),
                name,
                center,
            });
        }
    }
}

#[cfg(all(test, feature = "survey143"))]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    fn catalogue(m: &Mesh) -> BTreeSet<String> {
        let mut sites = BTreeSet::new();
        for s in &m.daylight_sites {
            let name = if s.name.contains('.') {
                s.name.to_string()
            } else {
                format!("{}@{:.2}/{:.2}", s.name, s.center.x, s.center.z)
            };
            let visible = m.indices[s.range.clone()].chunks_exact(3).any(|t| {
                let v = m.vertices[t[0] as usize];
                !matches!(v.part, 4. | 7. | 87. | 88.)
                    && (!name.starts_with("airport-")
                        || t.iter().any(|&i| m.vertices[i as usize].p[1] >= 24.5))
            });
            if visible {
                sites.insert(name);
            }
        }
        sites
    }

    #[test]
    fn keep_estuary_edits_and_only_the_wheel_in_the_centre() {
        let (mesh, _) = crate::world::site_mesh(true, Bake::Sun(true));
        let sites = catalogue(&mesh);
        // The through highway and its supports are on the eastern edge.
        let island = crate::world::district::island;
        assert!(mesh.street_trees.iter().all(|v| !island(v.p[0], v.p[2])));
        assert!(mesh.lamps.iter().all(|p| p.x >= 525. || !island(p.x, p.z)));
        let mut piers = 0;
        for s in &mesh.shells {
            let p = s.center;
            if island(p.x, p.z) {
                assert!(
                    [(771.50, -1948.77), (672.71, -2020.94)]
                        .iter()
                        .any(|&(x, z)| (p.x - x).abs() < 0.1 && (p.z - z).abs() < 0.1)
                        && s.extent.y > 16.,
                    "island reflector outside the two highway piers at {p:?}"
                );
                piers += 1;
            }
        }
        assert_eq!(piers, 2);
        let downtown = crate::world::district::downtown;
        assert!(mesh.lamps.iter().all(|p| !downtown(p.x, p.z)));
        for s in &mesh.shells {
            let p = s.center;
            assert!(
                !downtown(p.x, p.z)
                    || ((p.x - 1929.365).abs() < 54. && (p.z + 2687.71).abs() < 25.),
                "detached reflection {p:?}"
            );
        }
        for t in mesh.indices.chunks_exact(3) {
            let v = mesh.vertices[t[0] as usize];
            let [x, _, z] = v.p;
            if x < 525. && island(x, z) {
                assert_eq!(v.part, 7., "unexpected island geometry at {x}, {z}");
            }
            if (3.5..3.54).contains(&v.part) && (24.0..=28.0).contains(&v.paint[3]) {
                let p = t
                    .iter()
                    .map(|&i| Vec3::from(mesh.vertices[i as usize].p))
                    .sum::<Vec3>()
                    / 3.;
                if downtown(p.x, p.z) {
                    // Only the new bank paving and the three short bridge
                    // approaches may cross the edge of the cleared district.
                    let quay = v.paint[3] == 27. && v.paint[2] == 8.5 && p.z > -2800.;
                    let bridge = [
                        (1780.74, -2523.93, 71.),
                        (2341.66, -2373.38, 79.),
                        (2866.44, -2537.41, 43.),
                    ]
                    .iter()
                    .any(|&(x, z, r)| (p.x - x).powi(2) + (p.z - z).powi(2) < r * r && p.y > 22.8);
                    assert!(quay || bridge, "street {p:?}");
                }
            }
        }
        let mut removed: BTreeSet<_> = include_str!("district/studio06.csv")
            .lines()
            .skip(1)
            .map(|row| row.split(',').next().unwrap())
            .collect();
        assert_eq!(removed.len(), 61 + 419);
        assert_eq!(
            removed.iter().filter(|n| n.starts_with("anchor-")).count(),
            5
        );
        // Keep the Build 127 site list immutable. The south settlement
        // consisted of 331 gabled houses and one parked rescue helicopter.
        let south: BTreeSet<_> = include_str!("district/studio06-sites.csv")
            .lines()
            .skip(1)
            .filter_map(|row| {
                let mut cols = row.split(',');
                let name = cols.nth(1).unwrap();
                let z = cols.nth(2).unwrap().parse::<f32>().unwrap();
                (z > 19000. && (name.starts_with("gable@") || name.starts_with("parked-aircraft@")))
                    .then_some(name)
            })
            .collect();
        assert_eq!(south.len(), 332);
        removed.extend(south);
        let before: BTreeSet<_> = include_str!("district/studio06-sites.csv")
            .lines()
            .skip(1)
            .map(|row| row.split(',').nth(1).unwrap())
            .collect();
        let after: BTreeSet<_> = sites.iter().map(String::as_str).collect();
        assert_eq!(before.len(), 4723);
        eprintln!(
            "Build 127 sites {}, 1214p1 sites {}",
            before.len(),
            after.len()
        );
        assert_eq!(
            before.difference(&after).copied().collect::<BTreeSet<_>>(),
            removed
        );
        assert_eq!(after.difference(&before).count(), 0);
        assert!(!after.contains("tower-11.9"));
        assert!(after.contains("anchor-wheel.0"));
    }
}

/// Export only the region beyond the new plan. Keep the original wheel
/// assembly by owner, not a box cut through the spokes and rim.
#[cfg(all(test, feature = "survey143"))]
#[test]
#[ignore = "offline regional mesh compiler"]
fn export_surrounds() {
    use flate2::{write::ZlibEncoder, Compression};
    use std::io::Write;
    let mut m = Mesh {
        bake: Bake::Sun(true),
        ..Default::default()
    };
    m.district(true);
    m.facades();
    m.landmark_details();
    m.civic_details();
    m.grandstands();
    m.waterfront_details();
    m.expansion();
    super::streets::populate(&mut m);
    super::dam06::apply(&mut m);
    let wheel: Vec<_> = m
        .daylight_sites
        .iter()
        .filter(|s| s.name == "anchor-wheel.0")
        .map(|s| s.range.clone())
        .collect();
    assert!(!wheel.is_empty());
    // The former north-south highway is superseded by the entire island crossing.
    // Removing the whole footprint also removes old pier proxies and lights.
    let outside =
        |x: f32, z: f32| !((510.0..4600.0).contains(&x) && (-5568.0..-672.0).contains(&z));
    let mut verts = Vec::new();
    let mut ids = Vec::new();
    let mut remap = vec![u32::MAX; m.vertices.len()];
    let mut rims = 0;
    for (i, t) in m.indices.chunks_exact(3).enumerate() {
        let p = t
            .iter()
            .map(|&j| Vec3::from(m.vertices[j as usize].p))
            .sum::<Vec3>()
            / 3.;
        if !outside(p.x, p.z) {
            if !wheel.iter().any(|r| r.contains(&(i * 3))) {
                continue;
            }
            rims += 1;
        }
        for &j in t {
            let key = &mut remap[j as usize];
            if *key == u32::MAX {
                *key = verts.len() as u32;
                verts.push(m.vertices[j as usize]);
            }
            ids.push(*key);
        }
    }
    let mut out = ZlibEncoder::new(
        std::fs::File::create("../maps/02-Kovik-v5/surrounds.z").unwrap(),
        Compression::new(5),
    );
    let mut put = |count: usize, src: &[u8]| {
        out.write_all(&(count as u32).to_le_bytes()).unwrap();
        out.write_all(src).unwrap();
    };
    put(verts.len(), bytemuck::cast_slice(&verts));
    put(ids.len(), bytemuck::cast_slice(&ids));
    for group in [&m.shells, &m.screens] {
        let shells: Vec<_> = group
            .iter()
            .filter(|s| {
                outside(s.center.x, s.center.z)
                    || ((s.center.x - 1929.).abs() < 54. && (s.center.z + 2688.).abs() < 25.)
            })
            .map(|s| s.export())
            .collect();
        put(shells.len(), bytemuck::cast_slice(&shells));
    }
    m.lamps.retain(|v| outside(v.x, v.z));
    let lamps: Vec<_> = m.lamps.iter().map(|v| v.to_array()).collect();
    put(lamps.len(), bytemuck::cast_slice(&lamps));
    m.street_trees.retain(|v| outside(v.p[0], v.p[2]));
    put(m.street_trees.len(), bytemuck::cast_slice(&m.street_trees));
    out.finish().unwrap();
    eprintln!(
        "{} wheel tris, {} retained vertices {} indices, {} lights {} trees",
        rims,
        verts.len(),
        ids.len(),
        lamps.len(),
        m.street_trees.len()
    );
}

/// Raw, ungraded 143 geometry for the independent Build 145 component compiler.
/// Include site ownership so façades, roofs and structural details are retired together.
#[cfg(all(test, feature = "survey143"))]
#[test]
#[ignore = "offline module compiler"]
fn export_atlas143() {
    use std::io::Write;
    let mut m = Mesh {
        bake: Bake::Sun(true),
        ..Default::default()
    };
    m.district(true);
    m.facades();
    m.landmark_details();
    m.civic_details();
    m.grandstands();
    m.waterfront_details();
    m.expansion();
    super::streets::populate(&mut m);
    super::dam06::apply(&mut m);
    let mut out = std::io::BufWriter::new(
        std::fs::File::create(std::env::var_os("ATLAS_SURVEY").unwrap()).unwrap(),
    );
    let mut put = |n: usize, data: &[u8]| {
        out.write_all(&(n as u32).to_le_bytes()).unwrap();
        out.write_all(data).unwrap();
    };
    put(m.vertices.len(), bytemuck::cast_slice(&m.vertices));
    put(m.indices.len(), bytemuck::cast_slice(&m.indices));
    for group in [&m.shells, &m.screens] {
        let v: Vec<_> = group.iter().map(|s| s.export()).collect();
        put(v.len(), bytemuck::cast_slice(&v));
    }
    let lamps: Vec<_> = m.lamps.iter().map(|v| v.to_array()).collect();
    put(lamps.len(), bytemuck::cast_slice(&lamps));
    put(m.street_trees.len(), bytemuck::cast_slice(&m.street_trees));
    let mut owners = HashMap::new();
    let mut sites = vec![0u32; m.indices.len() / 3];
    for s in &m.daylight_sites {
        let id = if s.name == "anchor-wheel.0" {
            1
        } else if matches!(s.name, "kit" | "plot" | "plaza") {
            5000 + s.range.start as u32 / 3
        } else {
            let next = owners.len() as u32 + 2;
            *owners.entry(s.name).or_insert(next)
        };
        sites[s.range.start / 3..s.range.end / 3].fill(id);
    }
    put(sites.len(), bytemuck::cast_slice(&sites));
    put(super::beacon_data().len() / 16, super::beacon_data());
    out.flush().unwrap();
}
