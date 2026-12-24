//! Sparse index in the plane perpendicular to sunlight. A single cell
//! lookup yields the actual stems whose silhouettes a sun ray may hit.
//! No depth map, screen dependencies or off-camera caster culling.
use super::{stream::Stream, world, Mesh, Vec3};
use glam::Vec2;
use std::cell::Cell;

const SIDE: usize = 128;
const STEP: f32 = 12.;
const HEADERS: usize = SIDE * SIDE;
pub(super) const WORDS: usize = HEADERS + 480_000;
type Stem = [f32; 4];

pub(super) fn stems(m: &Mesh) -> Vec<Stem> {
    if m.cut as usize != m.indices.len()
        || m.glass_start == 0
        || !m.tiles.is_empty()
        || !m.scenery.is_empty()
    {
        return Vec::new();
    }
    pack(&m.vertices[m.glass_start as usize..])
}
pub(super) fn pack(points: &[world::Vertex]) -> Vec<Stem> {
    points
        .iter()
        .filter(|v| v.part == 2.)
        .map(|v| {
            // 9 bits each for height and radius, 6 for species. Encode
            // species separately in the sign/exponent-free integer range.
            let h = (v.n[0] * 14.).round().clamp(1., 511.) as u32;
            let r = (v.n[1] * 16.).round().clamp(1., 511.) as u32;
            debug_assert!(h < 512 && r < 512);
            [
                v.p[0],
                v.p[1],
                v.p[2],
                (h + (r << 9) + ((v.paint[0] as u32) << 18)) as f32,
            ]
        })
        .collect()
}

#[derive(Default)]
pub(super) struct Cache {
    key: Cell<Option<([i32; 3], super::TimeOfDay, [u64; world::TILE_COUNT / 64])>>,
}

impl Cache {
    pub(super) fn update(
        &self,
        terrain: &Stream,
        street: &[Stem],
        eye: Vec3,
        time: super::TimeOfDay,
        queue: &wgpu::Queue,
        buffer: &wgpu::Buffer,
    ) -> Vec2 {
        let sun = time.sun();
        let axis = sun.cross(Vec3::Y).normalize();
        let up = axis.cross(sun);
        let cell = (eye / 128.).round().as_ivec3().to_array();
        let center = Vec3::from_array(cell.map(|i| i as f32 * 128.));
        let origin = Vec2::new(center.dot(axis), center.dot(up));
        let mut resident = [0u64; world::TILE_COUNT / 64];
        for (&id, m) in &terrain.active {
            let x = (id % world::SIDE) as f32 * 1024. + 512. - world::SPAN;
            let z = (id / world::SIDE) as f32 * 1024. + 512. - world::SPAN;
            if !m.stems.is_empty() && (x - center.x).abs().max((z - center.z).abs()) < 1750. {
                resident[id / 64] |= 1u64 << (id % 64);
            }
        }
        if self.key.replace(Some((cell, time, resident))) != Some((cell, time, resident)) {
            let mut bins = vec![Vec::new(); HEADERS];
            let mut insert = |stem: Stem| {
                let [x, y, z, data] = stem;
                let h = (data as u32 & 511) as f32 / 14.;
                let r = ((data as u32 >> 9) & 511) as f32 / 16.;
                let p = Vec3::new(x, y + h * 0.5, z);
                if (p - center).length_squared() > 1200. * 1200. {
                    return;
                }
                let uv = (Vec2::new(p.dot(axis), p.dot(up)) - origin) / STEP + 64.;
                let e = Vec2::new(r, up.y * h * 0.5 + sun.y * r) / STEP;
                let lo = (uv - e).floor().as_ivec2();
                let hi = (uv + e).floor().as_ivec2();
                for j in lo.y.max(0)..=hi.y.min(127) {
                    for i in lo.x.max(0)..=hi.x.min(127) {
                        bins[j as usize * SIDE + i as usize].push(stem);
                    }
                }
            };
            for &tree in street {
                insert(tree);
            }
            for (word, mut bits) in resident.into_iter().enumerate() {
                while bits != 0 {
                    let id = word * 64 + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    for &stem in &terrain.active[&id].stems {
                        insert(stem);
                    }
                }
            }
            let mut words = vec![[0.; 4]; HEADERS];
            for (i, bin) in bins.iter_mut().enumerate() {
                // Fixed bound even for steep, densely wooded slopes.
                if bin.len() > 29 {
                    bin.select_nth_unstable_by(29, |a, b| {
                        ((b[3] as u32) & 511).cmp(&((a[3] as u32) & 511))
                    });
                    bin.truncate(29);
                }
                words[i] = [words.len() as f32, bin.len() as f32, 0., 0.];
                words.extend_from_slice(bin);
            }
            debug_assert!(words.len() <= WORDS);
            queue.write_buffer(buffer, 0, bytemuck::cast_slice(&words));
        }
        origin
    }
}

#[test]
fn all_tree_species_survive_the_float_index() {
    for species in 0..36 {
        let tree = world::Vertex {
            p: [0.; 3],
            n: [31.9, 17.2, 0.],
            paint: [species as f32, 0., 0., 0.],
            part: 2.,
        };
        let bits = pack(&[tree])[0][3] as u32;
        assert_eq!(bits >> 18, species);
        assert_eq!(bits & 511, 447);
        assert_eq!((bits >> 9) & 511, 275);
    }
}
