//! Sparse index in the plane perpendicular to sunlight. A single cell
//! lookup yields the actual stems whose silhouettes a sun ray may hit.
//! No depth map, screen dependencies or off-camera caster culling.
use super::{stream::Stream, world, Mesh, Vec3};
use glam::Vec2;
use std::cell::{Cell, RefCell};

const SIDE: usize = 256;
const STEP: f32 = 12.;
const HEADERS: usize = SIDE * SIDE;
pub(super) const WORDS: usize = HEADERS * (1 + SHARE);
type Stem = [f32; 4];
// The eye is at most half a diagonal from the centre of its 128 m cell.
const SNAP: f32 = 111.;
// Receivers lie within CROWN_END (grove.wgsl) of the eye, hence of the centre.
const RECEIVERS: f32 = 1240. + SNAP;
// canopy_visibility fades a crown to nothing this far along the sun ray.
const CAST: f32 = 700.;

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
            // All 24 integer bits of the float are in use. The top 6 hold the
            // species. Trees use 9 bits each for height and radius. Plants
            // below 4 m set the sign and need only 6 and 7, which leaves 5 for
            // the thinning variant. Round that down: a shadow may end up to
            // 10 m before its plant, never after it.
            let species = (v.paint[0] as u32) << 18;
            let data = if v.n[0] < 4. {
                let h = (v.n[0] * 14.).round().clamp(1., 55.) as u32;
                let r = (v.n[1] * 16.).round().clamp(1., 127.) as u32;
                let variant = (v.paint[2] * 32.).clamp(0., 31.) as u32;
                -((h + (r << 6) + (variant << 13) + species) as f32)
            } else {
                let h = (v.n[0] * 14.).round().clamp(56., 511.) as u32;
                let r = (v.n[1] * 16.).round().clamp(1., 511.) as u32;
                (h + (r << 9) + species) as f32
            };
            [v.p[0], v.p[1], v.p[2], data]
        })
        .collect()
}

// Height, radius and the distance at which grove_reach drops the plant. Trees
// outlast the shadow range, so theirs is not stored.
fn unpack(data: f32) -> (f32, f32, f32) {
    let bits = data.abs() as u32;
    if data < 0. {
        let variant = ((bits >> 13) & 31) as f32 / 32.;
        let r = ((bits >> 6) & 127) as f32 / 16.;
        ((bits & 63) as f32 / 14., r, 940. * (0.68 + 0.32 * variant))
    } else {
        ((bits & 511) as f32 / 14., ((bits >> 9) & 511) as f32 / 16., f32::INFINITY)
    }
}

// Can a tile hold a caster? Measure in plan from the tile's centre to the
// receivers swept towards the sun, plus half a tile diagonal and the largest
// crown. scatter() makes the same test for each stem in three dimensions.
fn feeds(tile: Vec2, sun: Vec3) -> bool {
    let sweep = Vec2::new(sun.x, sun.z) * CAST;
    let t = (tile.dot(sweep) / sweep.length_squared()).clamp(0., 1.);
    (tile - sweep * t).length() < RECEIVERS + 725. + 40.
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
            if !m.stems.is_empty() && feeds(Vec2::new(x - center.x, z - center.z), sun) {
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
            // Street trees live in the city buffer. Never include them a
            // second time here.
            for (word, mut bits) in resident.into_iter().enumerate() {
                while bits != 0 {
                    let id = word * 64 + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    for &stem in &terrain.active[&id].stems {
                        insert(stem);
                    }
                }
            }
            let bytes = fit(&mut bins, HEADERS * SHARE, center);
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
    let (h, r, reach) = unpack(data);
    let p = Vec3::new(x, y + h * 0.5, z);
    let v = p - center;
    // Sweep the receivers towards the sun. A crown outside that capsule casts
    // away from all of them, or from further than the shader's CAST.
    let gap = v - sun * v.dot(sun).clamp(0., CAST);
    if gap.length() > RECEIVERS + h * 0.5 + r {
        return;
    }
    // Low plants vanish within the shadow range. Drop those out of reach of
    // every eye in this cell. The shader fades the rest from the actual eye.
    if v.length() > reach + SNAP + h * 0.5 {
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
// Buffer size only: 30 MiB in total. A cell may hold more than its share.
const SHARE: usize = 29;
// Headers store offsets as f32.
const _: () = assert!(WORDS < 1 << 24);

// Keep every stem while the total fits in `room`, however crowded one cell is.
// Beyond that, find the largest common limit that fits, never below SHARE for
// the real buffer, and keep the stems nearest the camera cell.
fn fit(bins: &mut [Vec<Stem>], room: usize, center: Vec3) -> usize {
    let total = |cap: usize| bins.iter().map(|b| b.len().min(cap)).sum::<usize>();
    let mut used = total(usize::MAX);
    if used > room {
        let (mut cap, mut over) = (0, bins.iter().map(Vec::len).max().unwrap_or(0));
        while over - cap > 1 {
            let mid = (cap + over) / 2;
            if total(mid) <= room {
                cap = mid;
            } else {
                over = mid;
            }
        }
        used = total(cap);
        let range = |s: &Stem| (Vec3::new(s[0], s[1], s[2]) - center).length_squared();
        for bin in bins.iter_mut().filter(|b| b.len() > cap) {
            bin.select_nth_unstable_by(cap, |a, b| range(a).total_cmp(&range(b)));
            bin.truncate(cap);
        }
    }
    (HEADERS + used) * STRIDE
}

// Write both sections without reading staging memory or assuming alignment.
// Retain only small buckets. Idle scratch stays at or below 16 MiB even after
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
    let plant = |species: u32, h: f32, r: f32, variant: f32| {
        let tree = world::Vertex {
            p: [0.; 3],
            n: [h, r, 0.],
            paint: [species as f32, 0., variant, 0.],
            part: 2.,
        };
        pack(&[tree])[0][3]
    };
    for species in 0..36 {
        let data = plant(species, 31.9, 17.2, 1.);
        let bits = data as u32;
        assert!(data > 0. && bits >> 18 == species);
        assert_eq!((bits & 511, (bits >> 9) & 511), (447, 275));
        assert_eq!(unpack(data).2, f32::INFINITY);
        // The largest and smallest low plants of grove.rs, all variants.
        for (h, r) in [(3.35, 5.63), (0.75, 0.13), (3.999, 7.9)] {
            for k in 0..=100 {
                let variant = k as f32 / 100.;
                let data = plant(species, h, r, variant);
                let (height, radius, reach) = unpack(data);
                assert!(data < 0. && (-data) as u32 >> 18 == species);
                assert!(height < 4. && (height - h).abs() < 0.08);
                assert!((radius - r).abs() < 0.04);
                let early = 940. * (0.68 + 0.32 * variant) - reach;
                assert!((-0.001..9.5).contains(&early), "{variant} {early}");
            }
        }
    }
    // The shader picks its card centre by h < 4. Rounding must not cross it.
    assert!(unpack(plant(12, 4., 1., 0.)).0 >= 4.);
}

// The CPU culls with these. Shorter values would drop visible shadows and
// longer ones only waste entries, so a change on either side must show up.
#[test]
fn shader_ranges_match_the_index() {
    let grove = include_str!("../../shaders/grove.wgsl");
    let sun = include_str!("../../shaders/sun.wgsl");
    assert!(grove.contains("const CROWN_END:f32=1240.;"));
    assert!(grove.contains(
        "return select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant);"
    ));
    assert!(sun.contains("smoothstep(560.,700.,t)"));
    assert!(sun.contains("/12.+128.)") && sun.contains("crowns[bin.x+256*bin.y]"));
    assert_eq!((RECEIVERS, CAST, STEP, SIDE), (1351., 700., 12., 256));
    assert!(SNAP > 64. * 3f32.sqrt());
}

#[cfg(test)]
mod bounds {
    use super::*;
    use crate::period::TimeOfDay;

    const CENTER: Vec3 = Vec3::new(-1536., 128., -1024.);

    fn stem(p: Vec3, h: f32, r: f32, variant: f32) -> Stem {
        pack(&[world::Vertex {
            p: p.to_array(),
            n: [h, r, 0.],
            paint: [if h < 4. { 24. } else { 0. }, 0., variant, 0.],
            part: 2.,
        }])[0]
    }
    fn corners() -> impl Iterator<Item = Vec3> {
        (0..8).map(|k| {
            CENTER + Vec3::new([-64., 64.][k & 1], [-64., 64.][k >> 1 & 1], [-64., 64.][k >> 2])
        })
    }
    struct Index {
        bins: Vec<Vec<Stem>>,
        sun: Vec3,
        axis: Vec3,
        up: Vec3,
        origin: Vec2,
    }
    impl Index {
        fn new(time: TimeOfDay) -> Self {
            let sun = time.sun();
            let axis = sun.cross(Vec3::Y).normalize();
            let up = axis.cross(sun);
            let origin = Vec2::new(CENTER.dot(axis), CENTER.dot(up));
            Self { bins: vec![Vec::new(); HEADERS], sun, axis, up, origin }
        }
        fn add(&mut self, stem: Stem) {
            scatter(&mut self.bins, stem, CENTER, self.axis, self.up, self.sun, self.origin);
        }
        // The lookup of canopy_visibility.
        fn at(&self, p: Vec3) -> &[Stem] {
            let uv = (Vec2::new(p.dot(self.axis), p.dot(self.up)) - self.origin) / 12. + 128.;
            let bin = uv.floor().as_ivec2();
            assert!(bin.min_element() >= 0 && bin.max_element() < 256, "{bin}");
            &self.bins[bin.x as usize + 256 * bin.y as usize]
        }
        fn holds(&self) -> bool {
            self.bins.iter().any(|b| !b.is_empty())
        }
    }

    // Walk from receivers at the edge of the range to crowns up to CAST away.
    // Each must be in the receiver's own cell, and its tile must be resident.
    #[test]
    fn every_reachable_crown_is_in_the_receivers_cell() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            let mut index = Index::new(time);
            let (sun, axis) = (index.sun, index.axis);
            let mut want = vec![];
            for (e, eye) in corners().enumerate() {
                for k in 0..48 {
                    let turn = k as f32 * std::f32::consts::TAU / 48.;
                    for slope in [-0.6f32, 0., 0.6] {
                        let (c, s) = (slope.cos(), slope.sin());
                        let dir = Vec3::new(turn.cos() * c, s, turn.sin() * c);
                        let p = eye + dir * [1239.5, 700.][(k + e) % 2];
                        for (j, t) in [1., 90., 350., 699.].into_iter().enumerate() {
                            let (h, r) = [(4.6, 1.2), (20., 6.), (32., 19.)][(j + k) % 3];
                            let side = [-0.95, 0., 0.95][(k + e + j) % 3] * r;
                            let y = [0.03, 0.5, 0.97][(k / 3 + j) % 3] * h;
                            let root = p + sun * t - axis * side - Vec3::Y * y;
                            let tile = (root / 1024.).floor() * 1024. + 512. - CENTER;
                            assert!(feeds(Vec2::new(tile.x, tile.z), sun));
                            let stem = stem(root, h, r, 0.);
                            index.add(stem);
                            want.push((p, stem));
                        }
                    }
                }
            }
            for (p, stem) in want {
                assert!(index.at(p).contains(&stem), "{time:?} {p} {stem:?}");
            }
        }
    }

    // A low plant that is still drawn casts from any eye in the cell, even the
    // corner facing away from it. Cull it once no eye in the cell can see it.
    #[test]
    fn low_plants_last_as_long_as_they_are_drawn() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            for variant in [0., 0.5, 31. / 32.] {
                let reach = 940. * (0.68 + 0.32 * variant);
                for eye in corners() {
                    let away = (CENTER - eye).normalize();
                    let mut index = Index::new(time);
                    let near = stem(eye - away * (reach - 0.5), 3., 2., variant);
                    index.add(near);
                    let root = Vec3::new(near[0], near[1], near[2]);
                    let foot = root + Vec3::Y * 1.5 - index.sun * 3.;
                    assert!(index.at(foot).contains(&near), "{time:?} {variant} {eye}");
                }
                let mut index = Index::new(time);
                index.add(stem(CENTER + Vec3::X * (reach + SNAP + 4.), 3., 2., variant));
                assert!(!index.holds());
            }
        }
    }

    #[test]
    fn only_the_sunward_side_extends_past_the_receivers() {
        for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
            let sun = time.sun();
            for (along, kept) in [(-1380., false), (-1350., true), (1900., true), (2080., false)] {
                let mut index = Index::new(time);
                // Bounding sphere of 14 m, centred on the line to the sun.
                index.add(stem(CENTER + sun * along - Vec3::Y * 10., 20., 4., 0.));
                assert_eq!(index.holds(), kept, "{time:?} {along}");
            }
        }
    }

    #[test]
    fn crowded_cells_keep_all_until_the_total_overflows() {
        let fill = || {
            let mut bins = vec![Vec::new(); HEADERS];
            for (cell, n) in [(0, 2), (7, 40), (HEADERS - 1, 100)] {
                // Farthest first, so that the insertion order does not help.
                for k in (0..n).rev() {
                    bins[cell].push(stem(CENTER + Vec3::X * k as f32, 20., 4., 0.));
                }
            }
            bins
        };
        let full = fill();
        for (room, want) in [
            (HEADERS * SHARE, [2, 40, 100]),
            (142, [2, 40, 100]),
            (141, [2, 40, 99]),
            (102, [2, 40, 60]),
            (101, [2, 40, 59]),
            (62, [2, 30, 30]),
            (61, [2, 29, 29]),
            (0, [0, 0, 0]),
        ] {
            let mut bins = fill();
            let bytes = fit(&mut bins, room, CENTER);
            let kept = [0, 7, HEADERS - 1].map(|i| bins[i].len());
            assert_eq!(kept, want, "{room}");
            let sum: usize = kept.iter().sum();
            assert!(sum <= room && bytes == (HEADERS + sum) * STRIDE);
            for bin in &bins {
                let far = bin.iter().map(|s| s[0] - CENTER.x).fold(0., f32::max);
                assert!(far < bin.len().max(1) as f32);
            }
            if sum == 142 {
                assert!(bins == full);
            }
        }
        // The equal share always fits, so the common limit never drops below it.
        assert!((HEADERS + HEADERS * SHARE) * STRIDE == 30 << 20);
    }
}

#[cfg(test)]
mod parity {
    use super::*;
    use crate::period::TimeOfDay;

    // Plain encoder without staging or a limit per cell.
    fn plain(bins: &[Vec<Stem>], out: &mut Vec<u8>) {
        let mut words = vec![[0.; 4]; HEADERS];
        for (i, bin) in bins.iter().enumerate() {
            words[i] = [words.len() as f32, bin.len() as f32, 0., 0.];
            words.extend_from_slice(bin);
        }
        assert!(words.len() <= WORDS);
        out.clear();
        out.extend_from_slice(bytemuck::cast_slice(&words));
    }

    #[test]
    fn exact_offsets_order_and_empty_rebuild() {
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
            plain(&bins, &mut expected);
            let bytes = fit(&mut bins, HEADERS * SHARE, Vec3::ZERO);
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
                    plain(&bins, &mut old);
                } else {
                    reset(&mut reuse);
                    fill(&mut reuse);
                    new.resize(fit(&mut reuse, HEADERS * SHARE, eye), 0);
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
                ["plain", "staged"][n],
                row.len(),
                row[19],
                row[37]
            );
        }
    }
}
