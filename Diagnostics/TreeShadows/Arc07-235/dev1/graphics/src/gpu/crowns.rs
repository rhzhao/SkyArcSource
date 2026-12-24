//! Sparse index in the plane perpendicular to sunlight. A single cell
//! lookup yields the actual stems whose silhouettes a sun ray may hit.
//! No depth map, screen dependencies or off-camera caster culling.
use super::{stream::Stream, world, Mesh, Vec3};
use glam::Vec2;
use std::cell::{Cell, RefCell};

const SIDE: usize = 256;
const STEP: f32 = 12.;
const HEADERS: usize = SIDE * SIDE;
pub(super) const WORDS: usize = HEADERS * (1 + PER_CELL);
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
    bins: RefCell<Vec<Vec<Stem>>>,
    key: Cell<Option<([i32; 3], super::TimeOfDay, [u64; world::TILE_COUNT / 64])>>,
}

impl Cache {
    pub(super) fn update(
        &self,
        terrain: &Stream,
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
            if !m.stems.is_empty() && (x - center.x).abs().max((z - center.z).abs()) < 2370. {
                resident[id / 64] |= 1u64 << (id % 64);
            }
        }
        let key = Some((cell, time, resident));
        if self.key.get() != key {
            let mut bins = self.bins.borrow_mut();
            // Previous staging can have been interrupted before its write.
            // Rebuild from empty cells even after a caught device panic.
            reset(&mut bins);
            let mut insert = |stem| scatter(&mut bins, stem, center, axis, up, sun, origin);
            // Street trees live in the city buffer, which has no 29-stem
            // per-cell cap. Never include them a second time here.
            for (word, mut bits) in resident.into_iter().enumerate() {
                while bits != 0 {
                    let id = word * 64 + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    for &stem in &terrain.active[&id].stems {
                        insert(stem);
                    }
                }
            }
            let bytes = truncate(&mut bins);
            if let Some(mut staging) =
                queue.write_buffer_with(buffer, 0, wgpu::BufferSize::new(bytes as u64).unwrap())
            {
                write_bins(&mut bins, staging.as_mut());
            } else {
                // Some adapters do not expose a writable staging view.
                let mut data = vec![0; bytes];
                write_bins(&mut bins, &mut data);
                queue.write_buffer(buffer, 0, &data);
            }
            self.key.set(key);
        }
        origin
    }
}

fn reset(bins: &mut Vec<Vec<Stem>>) {
    bins.resize_with(HEADERS, Vec::new);
    for bin in bins {
        if bin.capacity() > 16 {
            *bin = Vec::new();
        } else {
            bin.clear();
        }
    }
}

fn scatter(
    bins: &mut [Vec<Stem>],
    stem: Stem,
    center: Vec3,
    axis: Vec3,
    up: Vec3,
    sun: Vec3,
    origin: Vec2,
) {
    let [x, y, z, data] = stem;
    let h = (data as u32 & 511) as f32 / 14.;
    let r = ((data as u32 >> 9) & 511) as f32 / 16.;
    let p = Vec3::new(x, y + h * 0.5, z);
    let range = (p - center).length_squared();
    if range > 1820. * 1820. {
        return;
    }
    // Plants below 4 m vanish 639..940 m from the camera, before the shadow
    // range ends. The cell centre is up to 111 m away from that camera.
    if h < 4. && range > 528. * 528. {
        return;
    }
    let uv = (Vec2::new(p.dot(axis), p.dot(up)) - origin) / STEP + SIDE as f32 * 0.5;
    let e = Vec2::new(r, up.y * h * 0.5 + sun.y * r) / STEP;
    let lo = (uv - e).floor().as_ivec2();
    let hi = (uv + e).floor().as_ivec2();
    for j in lo.y.max(0)..=hi.y.min(SIDE as i32 - 1) {
        for i in lo.x.max(0)..=hi.x.min(SIDE as i32 - 1) {
            bins[j as usize * SIDE + i as usize].push(stem);
        }
    }
}

const STRIDE: usize = std::mem::size_of::<Stem>();
const PER_CELL: usize = 29;
const _: () = assert!(HEADERS * (1 + PER_CELL) <= WORDS);

// Keep the prior insertion order, tie-breaks and 29-tree cap, even on
// dense slopes. Only allocate staging for the entries we will actually use.
fn truncate(bins: &mut [Vec<Stem>]) -> usize {
    let mut total = HEADERS;
    for bin in bins {
        if bin.len() > PER_CELL {
            bin.select_nth_unstable_by(PER_CELL, |a, b| {
                ((b[3] as u32) & 511).cmp(&((a[3] as u32) & 511))
            });
            bin.truncate(PER_CELL);
        }
        total += bin.len();
    }
    total * STRIDE
}

// Write both sections without reading staging memory or assuming alignment.
// Retain only small buckets. Scratch payload stays at or below 16 MiB even after
// visiting every patch of dense forest, plus the fixed Vec headers.
fn write_bins(bins: &mut [Vec<Stem>], dest: &mut [u8]) {
    let (headers, body) = dest.split_at_mut(HEADERS * STRIDE);
    let mut offset = 0;
    for (header, bin) in headers.chunks_exact_mut(STRIDE).zip(bins) {
        let word = [(HEADERS + offset / STRIDE) as f32, bin.len() as f32, 0., 0.];
        header.copy_from_slice(bytemuck::bytes_of(&word));
        let end = offset + bin.len() * STRIDE;
        body[offset..end].copy_from_slice(bytemuck::cast_slice(bin));
        offset = end;
        if bin.capacity() > 16 {
            *bin = Vec::new();
        }
    }
    debug_assert_eq!(offset, body.len());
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

#[cfg(test)]
mod parity {
    use super::*;
    use crate::period::TimeOfDay;

    // Frozen Build 164 encoder including the CPU copy into staging.
    fn legacy(bins: &mut [Vec<Stem>], out: &mut Vec<u8>) {
        let mut words = vec![[0.; 4]; HEADERS];
        for (i, bin) in bins.iter_mut().enumerate() {
            if bin.len() > 29 {
                bin.select_nth_unstable_by(29, |a, b| {
                    ((b[3] as u32) & 511).cmp(&((a[3] as u32) & 511))
                });
                bin.truncate(29);
            }
            words[i] = [words.len() as f32, bin.len() as f32, 0., 0.];
            words.extend_from_slice(bin);
        }
        out.clear();
        out.extend_from_slice(bytemuck::cast_slice(&words));
    }

    #[test]
    fn exact_offsets_selection_ties_and_empty_rebuild() {
        let mut bins = vec![Vec::new(); HEADERS];
        bins[1].push([5.; 4]);
        bins[3].resize(500, [9.; 4]);
        for n in [0, 1, 28, 29, 30, 64, 513] {
            reset(&mut bins);
            assert!(bins.iter().all(|b| b.is_empty() && b.capacity() <= 16));
            for (i, index) in [0, 1, HEADERS - 1].into_iter().enumerate() {
                for j in 0..n {
                    bins[index].push([i as f32, j as f32, -1., (j % 8) as f32]);
                }
            }
            let mut expected = vec![];
            legacy(&mut bins.clone(), &mut expected);
            let bytes = truncate(&mut bins);
            let mut out = vec![255; bytes + 1];
            write_bins(&mut bins, &mut out[1..]);
            assert_eq!(out[0], 255);
            assert!(out[1..] == expected);
            assert!(bins.iter().all(|b| b.capacity() <= 16));
        }
    }

    #[test]
    #[ignore = "CPU benchmark. Uses the same terrain stream source as flight."]
    #[cfg(not(feature = "survey143"))]
    fn crown_rebuild_cpu() {
        use std::time::Instant;
        let mut input = Vec::new();
        // Sample real tree instances in a 4x4 tile region. No GPU timing.
        let center = Vec3::new(-1536., 128., -1024.);
        for j in -3..=0 {
            for i in -4..=-1 {
                let id = (world::SIDE / 2).checked_add_signed(j).unwrap() * world::SIDE
                    + (world::SIDE / 2).checked_add_signed(i).unwrap();
                let m = world::detailed_map(id, TimeOfDay::Day.bake(), Some(127));
                input.extend(stems(&m));
            }
        }
        assert!(input.len() > 100);
        let mut reuse = vec![Vec::new(); HEADERS];
        let mut new = vec![];
        let mut old = vec![];
        let mut samples = [vec![], vec![]];
        for k in 0..44 {
            let sun = [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset][k % 3].sun();
            let axis = sun.cross(Vec3::Y).normalize();
            let up = axis.cross(sun);
            let eye = center + Vec3::X * ((k % 4) as f32 * 128.);
            let origin = Vec2::new(eye.dot(axis), eye.dot(up));
            let fill = |bins: &mut [Vec<Stem>]| {
                for &stem in &input {
                    scatter(bins, stem, eye, axis, up, sun, origin);
                }
            };
            for which in [k % 2, 1 - k % 2] {
                let t = Instant::now();
                if which == 0 {
                    let mut bins = vec![Vec::new(); HEADERS];
                    fill(&mut bins);
                    legacy(&mut bins, &mut old);
                } else {
                    reset(&mut reuse);
                    fill(&mut reuse);
                    new.resize(truncate(&mut reuse), 0);
                    write_bins(&mut reuse, &mut new);
                }
                if k >= 4 {
                    samples[which].push(t.elapsed().as_micros());
                }
            }
            assert!(old == new);
            assert!(new.len() > HEADERS * STRIDE);
        }
        eprintln!("trees={} rebuilt=44 byte_match=44", input.len());
        for (n, row) in samples.iter_mut().enumerate() {
            row.sort_unstable();
            eprintln!(
                "{} n={} lower_median_us={} p95_us={} sorted_us={row:?}",
                ["before", "after"][n],
                row.len(),
                row[19],
                row[37]
            );
        }
    }
}
