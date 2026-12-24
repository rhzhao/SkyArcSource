//! World-fixed orthographic sun atlas. Only occupied pages are stored.
//! Each pixel represents the highest actual triangle seen from the sun.
//! Keep the ownership plane for inspection, never upload it to the phone.
use super::{lighting::Bake, Mesh, Vec3};
use std::collections::HashMap;

pub(crate) const WIDTH: usize = 4096;
const PACK: &[u8] = include_bytes!("../../assets/day-shadows.bin");
#[cfg_attr(not(any(test, target_os = "macos")), allow(dead_code))]
pub(super) struct Site {
    range: std::ops::Range<usize>,
    name: &'static str,
    center: Vec3,
    source: u32,
}

fn collecting(bake: Bake) -> bool {
    if !bake.needs(true) {
        return false;
    }
    #[cfg(target_os = "macos")]
    if crate::studio::launch().is_some() {
        return true;
    }
    cfg!(test)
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
    pub(super) fn day_site(&mut self, start: usize, name: &'static str, center: Vec3, source: u32) {
        if collecting(self.bake) && start < self.indices.len() {
            self.daylight_sites.push(Site {
                range: start..self.indices.len(),
                name,
                center,
                source,
            });
        }
    }

    // Drop the CPU mesh after its upload, before inflating the light atlas.
    pub(crate) fn day_data(&mut self) -> impl FnOnce() -> Option<Vec<u16>> + 'static {
        let enabled = self.bake.needs(true);
        let edited = self.day_override.take();
        move || enabled.then(|| edited.unwrap_or_else(|| unpack(PACK)))
    }
}

fn unpack(bytes: &[u8]) -> Vec<u16> {
    use std::io::Read;
    let packed = bytes
        .strip_prefix(b"SKYDAY01")
        .expect("daylight atlas format");
    let rows = u32::from_le_bytes(packed[..4].try_into().unwrap()) as usize;
    assert!((576..=8192).contains(&rows));
    let mut data = vec![0u16; WIDTH * rows];
    let mut reader = flate2::read::ZlibDecoder::new(&packed[4..]);
    reader
        .read_exact(bytemuck::cast_slice_mut(&mut data))
        .expect("daylight atlas");
    assert_eq!(reader.read(&mut [0]).expect("daylight checksum"), 0);
    data
}

#[cfg(target_os = "macos")]
pub(super) use build::raster;

#[cfg(any(test, target_os = "macos"))]
mod build {
    use super::*;
    use glam::{Vec2, Vec3Swizzles};
    use std::collections::BTreeMap;
    use std::fmt::Write;
    const SIDE: usize = 1536;
    const PAGE: usize = 32;
    const PITCH: usize = PAGE + 2;
    const COLS: usize = WIDTH / PITCH;
    const HEADER: usize = SIDE * SIDE / WIDTH;
    const HALF: i32 = 24576;
    type Page = Box<[u32; PAGE * PAGE]>;
    #[derive(Default)]
    struct Atlas {
        pages: BTreeMap<usize, Page>,
    }
    // All samples are at texel centres. Work in local barycentrics, retaining
    // the same depth plane across chunk boundaries, even for steep walls.
    impl Atlas {
        fn triangle(&mut self, pts: [Vec3; 3], owner: u16, slope: Vec2) {
            let [a, b, c] = pts.map(|p| p.xz() - slope * p.y);
            let (ab, ac) = (b - a, c - a);
            let det = ab.perp_dot(ac);
            if det.abs() < 0.002 {
                return;
            }
            let lo = (a.min(b).min(c) - 0.5)
                .ceil()
                .as_ivec2()
                .max(glam::IVec2::splat(-HALF));
            let hi = (a.max(b).max(c) - 0.5)
                .floor()
                .as_ivec2()
                .min(glam::IVec2::splat(HALF - 1));
            if lo.x > hi.x || lo.y > hi.y {
                return;
            }
            let u = -ac.perp() / det;
            let v = ab.perp() / det;
            for y in lo.y..=hi.y {
                for x in lo.x..=hi.x {
                    let d = Vec2::new(x as f32 + 0.5, y as f32 + 0.5) - a;
                    let f = u.dot(d);
                    let g = v.dot(d);
                    if f < -0.00001 || g < -0.00001 || f + g > 1.00001 {
                        continue;
                    }
                    let h = pts[0].y + f * (pts[1].y - pts[0].y) + g * (pts[2].y - pts[0].y);
                    let height = ((h + 128.) * 16.).round().clamp(1., 65535.) as u32;
                    let key = (height << 16) | u32::from(owner);
                    let x = (x + HALF) as usize;
                    let z = (y + HALF) as usize;
                    let tile = z / PAGE * SIDE + x / PAGE;
                    let dest = self
                        .pages
                        .entry(tile)
                        .or_insert_with(|| Box::new([0; PAGE * PAGE]));
                    let pixel = &mut dest[z % PAGE * PAGE + x % PAGE];
                    *pixel = (*pixel).max(key);
                }
            }
        }
        fn pack(&self, counts: &mut [usize]) -> (Vec<u16>, Vec<u16>) {
            let rows = HEADER + PITCH * self.pages.len().div_ceil(COLS);
            assert!(rows <= 8192 && self.pages.len() <= 65535);
            let mut atlas = vec![0u16; WIDTH * rows];
            let mut tags = Vec::new();
            if cfg!(test) {
                tags.resize(atlas.len(), 0u16);
            }
            for (slot, (&index, page)) in self.pages.iter().enumerate() {
                atlas[index] = (slot + 1) as u16;
                let base = (HEADER + slot / COLS * PITCH) * WIDTH + slot % COLS * PITCH;
                let qx = index % SIDE;
                let qy = index / SIDE;
                for y in 0..PITCH {
                    for x in 0..PITCH {
                        let border = x == 0 || x == PITCH - 1 || y == 0 || y == PITCH - 1;
                        let value = if border {
                            let u = (qx * PAGE + x).saturating_sub(1);
                            let v = (qy * PAGE + y).saturating_sub(1);
                            if u >= SIDE * PAGE || v >= SIDE * PAGE {
                                continue;
                            }
                            self.pages
                                .get(&(v / PAGE * SIDE + u / PAGE))
                                .map_or(0, |t| t[v % PAGE * PAGE + u % PAGE])
                        } else {
                            page[(y - 1) * PAGE + x - 1]
                        };
                        let at = base + y * WIDTH + x;
                        atlas[at] = (value >> 16) as u16;
                        if cfg!(test) {
                            let id = value as u16;
                            tags[at] = id;
                            if !border {
                                counts[id as usize] += 1;
                            }
                        }
                    }
                }
            }
            (atlas, tags)
        }
    }
    #[derive(Default)]
    struct Owner {
        lo: Vec3,
        hi: Vec3,
        sources: Vec<u32>,
        triangles: usize,
    }
    pub(in crate::world) fn raster(m: &Mesh) -> (Vec<u16>, Vec<u16>, String) {
        let sun = crate::world::lighting::light(true);
        let slope = sun.xz() / sun.y;
        let mut atlas = Atlas::default();
        let mut groups = BTreeMap::<String, Vec<&Site>>::new();
        for s in &m.daylight_sites {
            let name = if s.name.contains('.') {
                s.name.to_string()
            } else {
                format!("{}@{:.2}/{:.2}", s.name, s.center.x, s.center.z)
            };
            groups.entry(name).or_default().push(s);
        }
        assert!(groups.len() < 65535);
        let mut list = Vec::new();
        for (name, sites) in groups {
            let mut o = Owner {
                lo: Vec3::splat(f32::MAX),
                hi: Vec3::splat(f32::MIN),
                ..Default::default()
            };
            for s in sites {
                if s.source != u32::MAX {
                    o.sources.push(s.source);
                }
                for t in m.indices[s.range.clone()].chunks_exact(3) {
                    let v = m.vertices[t[0] as usize];
                    if v.part == 4. || v.part == 7. || v.part == 87. || v.part == 88. {
                        continue;
                    }
                    let pts = [0, 1, 2].map(|i| Vec3::from(m.vertices[t[i] as usize].p));
                    if name.starts_with("airport-") && pts.iter().all(|p| p.y < 24.5) {
                        continue;
                    }
                    for p in pts {
                        o.lo = o.lo.min(p);
                        o.hi = o.hi.max(p);
                    }
                    atlas.triangle(pts, (list.len() + 1) as u16, slope);
                    o.triangles += 1;
                }
            }
            if o.triangles > 0 {
                list.push((name, o));
            }
        }
        let mut counts = vec![0; list.len() + 1];
        let (depth, tags) = atlas.pack(&mut counts);
        let mut csv=String::from("id,building,min_x,min_y,min_z,max_x,max_y,max_z,source_triangles,sun_texels,source_ids\n");
        for (i, (name, o)) in list.iter().enumerate() {
            let [x, y, z] = o.lo.to_array();
            let [a, b, c] = o.hi.to_array();
            let sources = o
                .sources
                .iter()
                .map(u32::to_string)
                .collect::<Vec<_>>()
                .join(" ");
            writeln!(
                csv,
                "{},{name},{x:.2},{y:.2},{z:.2},{a:.2},{b:.2},{c:.2},{},{},{sources}",
                i + 1,
                o.triangles,
                counts[i + 1]
            )
            .unwrap();
        }
        eprintln!(
            "{} owners, {} pages, {}x{}, {} sun texels",
            list.len(),
            atlas.pages.len(),
            WIDTH,
            depth.len() / WIDTH,
            counts.iter().skip(1).sum::<usize>()
        );
        (depth, tags, csv)
    }
    #[test]
    fn dusk_and_night_skip_day_data() {
        for bake in [Bake::Night, Bake::Sun(false)] {
            let mut mesh = Mesh {
                bake,
                ..Default::default()
            };
            assert!(mesh.day_data()().is_none());
            assert!(district_sites(bake).is_empty());
        }
    }

    #[test]
    fn nearest_caster_wins_and_edges_match() {
        let mut atlas = Atlas::default();
        for (height, id) in [(5., 1), (10., 2), (8., 3)] {
            atlas.triangle(
                [
                    Vec3::new(30., height, 0.),
                    Vec3::new(36., height, 0.),
                    Vec3::new(30., height, 6.),
                ],
                id,
                Vec2::ZERO,
            );
        }
        let mut counts = [0; 4];
        let (depth, ids) = atlas.pack(&mut counts);
        assert_eq!(atlas.pages.len(), 2);
        assert_eq!(counts[1..], [0, 21, 0]);
        let index = SIDE / 2 * SIDE + SIDE / 2;
        assert_eq!(&depth[index..index + 2], &[1, 2]);
        let at = (HEADER + 1) * WIDTH;
        for off in [PAGE, PAGE + 1, PITCH, PITCH + 1] {
            assert_eq!(depth[at + off], 138 * 16);
            assert_eq!(ids[at + off], 2);
        }
        assert_eq!(ids[at], 0);
    }

    #[test]
    fn baked_depth_and_ownership_match_static_scene() {
        let (mesh, _) = crate::world::site_mesh(true, Bake::Sun(true));
        let (depth, ids, csv) = raster(&mesh);
        drop(mesh);
        assert!(
            csv == include_str!("../../assets/day-owners.csv"),
            "rebuild day owner catalog"
        );
        assert!(depth == unpack(PACK), "rebuild day shadow atlas");
        assert!(
            ids == unpack(include_bytes!("../../assets/day-owners.bin")),
            "rebuild day owner atlas"
        );
    }

    #[cfg(test)]
    #[test]
    #[ignore = "regenerate offline daylight assets"]
    fn export_day_shadows() {
        use std::io::Write as _;
        use std::path::Path;
        let (mesh, _) = crate::world::site_mesh(true, Bake::Sun(true));
        let (depth, ids, csv) = raster(&mesh);
        let assets = Path::new(env!("CARGO_MANIFEST_DIR")).join("assets");
        for (file, plane) in [("day-shadows.bin", depth), ("day-owners.bin", ids)] {
            let mut packed = b"SKYDAY01".to_vec();
            packed.extend(((plane.len() / WIDTH) as u32).to_le_bytes());
            let mut encoder =
                flate2::write::ZlibEncoder::new(packed, flate2::Compression::default());
            encoder.write_all(bytemuck::cast_slice(&plane)).unwrap();
            std::fs::write(assets.join(file), encoder.finish().unwrap()).unwrap();
        }
        std::fs::write(assets.join("day-owners.csv"), csv).unwrap();
    }
}
