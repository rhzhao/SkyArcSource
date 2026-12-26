mod airfield;
mod canoes;
#[cfg(test)]
#[allow(dead_code)]
pub(crate) mod proxy;
#[cfg(test)]
mod proxy_replay;
pub(crate) mod quad;
pub(crate) mod survey;
// The old district compiler is used for the offline perimeter export. Some
// helpers (e.g. airport trim and Studio model access) are shared with flight.
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod civic_detail;
mod coral;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod dam06;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
pub(crate) mod daylight;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod district;
#[cfg(feature = "survey143")]
pub(crate) use district::beacon_data;
pub(crate) use district::downtown;
#[cfg(not(feature = "survey143"))]
pub(crate) mod kovik;
#[cfg(not(feature = "survey143"))]
pub(crate) use kovik::beacon_data;

// Solid trees in the harbour and Studio use per-vertex shade. The
// instanced crowns use the same lower-canopy falloff in grove.wgsl.
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
fn shade_tree(paint: &mut [f32; 4], height: f32) {
    let h = ((height - 0.19) / 0.46).clamp(0., 1.);
    let shade = 0.44 + 0.56 * h * h * (3. - 2. * h);
    for c in &mut paint[..3] {
        *c *= shade;
    }
}
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod expansion;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod facades;
mod fleet;
pub(super) mod grove;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
pub(crate) mod kit;
#[cfg(feature = "survey143")]
mod landmark_detail;
mod lodge;
mod mainland;
mod reflection;
mod skerries;
pub(crate) mod stream;
mod street_shadows;
#[cfg_attr(not(feature = "survey143"), allow(dead_code))]
mod streets;
pub(crate) mod vessels;
// Linear RGB + material 46. All adjoining pours use the same world-space
// expansion joints and aggregate sampled by district_paving.
const APRON_CONCRETE: [f32; 4] = [0.36, 0.338, 0.308, 46.];
pub const SPAN: f32 = sky_world::HALF_EXTENT as f32;
pub const SIDE: usize = 2 * sky_world::HALF_EXTENT as usize / 1024;
pub const NODES: usize = sky_world::relief::NODES;
pub const TILE_COUNT: usize = SIDE * SIDE;
pub mod lighting;
use bytemuck::{Pod, Zeroable};
use glam::Vec3;
use std::ops::Range;

#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
pub struct Vertex {
    pub p: [f32; 3],
    pub n: [f32; 3],
    pub paint: [f32; 4],
    pub part: f32,
}
pub struct Tile {
    pub center: Vec3,
    pub radius: f32,
    pub reach: f32,
    pub id: usize,
    pub far: Range<u32>,
}
#[derive(Default)]
pub struct Mesh {
    pub(crate) vessels: Vec<vessels::Vessel>,
    pub(crate) atlas: Option<u8>,
    pub(crate) lights: Vec<[f32; 4]>,
    bake: lighting::Bake,
    pub vertices: Vec<Vertex>,
    pub indices: Vec<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    /// First optional range (gear on aircraft, trees on near tiles, landmarks on base land).
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    daylight_sites: Vec<daylight::Site>,
    shells: Vec<reflection::Shell>,
    entries: Vec<streets::Entry>,
    #[cfg_attr(not(feature = "survey143"), allow(dead_code))]
    shops: Vec<streets::Entry>,
    screens: Vec<reflection::Shell>,
    // Lamp centre in xyz, local street elevation in w.
    lamps: Vec<glam::Vec4>,
    pub street_trees: Vec<Vertex>,
}
/// Airframe levels: full, medium (distant view and cockpit exterior) and
/// coarse (shadow, mirror and ray proxy). Every pass reads this one set.
const ARC07: [&[u8]; 3] = [
    include_bytes!("../assets/arc09.mesh") as &[u8],
    include_bytes!("../assets/arc09-lod1.mesh") as &[u8],
    include_bytes!("../assets/arc09-lod2.mesh") as &[u8],
];
/// Legacy mesh validation only. Runtime selection is always per flight.
#[cfg(test)]
const DEFAULT_ARC49: bool = cfg!(any());
#[cfg(test)]
const AIRFRAME: [&[u8]; 3] = airframe(DEFAULT_ARC49);
/// Runtime model choice. Without the arc49 feature only Arc07 exists.
const fn airframe(arc49: bool) -> [&'static [u8]; 3] {
    #[cfg(not(any()))]
    assert!(!arc49, "Arc49 airframe requires the arc49 feature");
    ARC07
}
/// Paint w offset of rigid vertices (air.wgsl returns early at w >= 100).
#[cfg_attr(not(test), allow(dead_code))]
pub(crate) const RIGID: f32 = 100.;

/// Keep this in step with articulate() before classifying cutout materials.
#[cfg(any(feature = "apple-native", test))]
pub(crate) fn skin_finish(w: f32) -> f32 {
    if w >= RIGID {
        w - RIGID
    } else {
        w
    }
}
#[cfg(test)]
pub(crate) fn flight_deck() -> Mesh {
    flight_deck_for(DEFAULT_ARC49)
}
pub(crate) fn flight_deck_for(arc49: bool) -> Mesh {
    let _ = airframe(arc49);
    decode(include_bytes!("../assets/cabin.mesh"))
}
#[cfg(test)]
pub fn aircraft() -> Mesh {
    aircraft_for(DEFAULT_ARC49)
}
pub(crate) fn aircraft_for(arc49: bool) -> Mesh {
    decode(airframe(arc49)[0])
}
#[cfg(test)]
pub(crate) fn medium_aircraft() -> Mesh {
    medium_aircraft_for(DEFAULT_ARC49)
}
pub(crate) fn medium_aircraft_for(arc49: bool) -> Mesh {
    decode(airframe(arc49)[1])
}
#[cfg(test)]
pub(crate) fn outfit() -> Mesh {
    outfit_for(DEFAULT_ARC49)
}
pub(crate) fn outfit_for(arc49: bool) -> Mesh {
    let _ = airframe(arc49);
    outfit07()
}
// Flush, segmented formation strips follow the taper of the upper wing.
// Navigation lenses are visible across the wing edge, including from below.
fn outfit07() -> Mesh {
    let mut m = decode(include_bytes!("../assets/outfit.mesh"));
    for side in [-1., 1.] {
        let lens = if side < 0. {
            [1., 0.004, 0.001, 11.]
        } else {
            [0.002, 1., 0.045, 11.]
        };
        let base = Vec3::new(side * 7.956, -0.192, 1.94);
        m.block(base, Vec3::new(0.242, 0.174, 0.52), lens, 0.);
        let x = Vec3::X * 0.121;
        let z = Vec3::Z * 0.26;
        m.face(
            [base - x - z, base + x - z, base + x + z, base - x + z],
            lens,
            0.,
        );
        let skin =
            |x: f32, z: f32| Vec3::new(side * x, 0.080 - 0.051 * (x - 4.5) - 0.05 * (z - 1.7), z);
        for i in 0..3 {
            let a = 4.45 + 0.94 * i as f32;
            let b = a + 0.83;
            let mut strip = [
                skin(a, 1.654),
                skin(a, 1.746),
                skin(b, 1.746),
                skin(b, 1.654),
            ];
            if side < 0. {
                strip.reverse();
            }
            m.face(strip, [0.29, 0.79, 0.88, 10.], 0.);
        }
    }
    m
}
/// Complete the trimmed rear silhouette for the shadow and reflection
/// passes. Keep the landing gear optional, regardless of the outfit order.
#[cfg(test)]
pub(crate) fn aircraft_proxy(details: &Mesh) -> Mesh {
    aircraft_proxy_for(details, DEFAULT_ARC49)
}
/// `details` must come from outfit_for() with the same `arc49` choice.
pub(crate) fn aircraft_proxy_for(details: &Mesh, arc49: bool) -> Mesh {
    let frame = airframe(arc49);
    let mut m = decode_parts(frame[2], 0..3);
    let mut remap = vec![u32::MAX; details.vertices.len()];
    for tri in details.indices.chunks_exact(3) {
        let part = details.vertices[tri[0] as usize].part;
        if part != 9. && part != 14. {
            continue;
        }
        for &index in tri {
            let dst = &mut remap[index as usize];
            if *dst == u32::MAX {
                *dst = m.vertices.len() as u32;
                m.vertices.push(details.vertices[index as usize]);
            }
            m.indices.push(*dst);
        }
    }
    m.cut = m.indices.len() as u32;
    // The coarse tire outline is eccentric by up to 10 cm. At low sun
    // its moving shadow can miss the wheel by half a metre. Decode only
    // the articulated groups of the medium mesh. Raster, the software
    // tree and the hardware vehicle AS consume this same ordered range.
    let gear = decode_parts(frame[1], 3..u32::MAX);
    let first = m.vertices.len() as u32;
    m.vertices.extend(gear.vertices);
    m.indices
        .extend(gear.indices.into_iter().map(|v| first + v));
    m
}
pub fn decode(data: &[u8]) -> Mesh {
    decode_parts(data, 0..u32::MAX)
}
fn decode_parts(data: &[u8], parts: Range<u32>) -> Mesh {
    assert_eq!(&data[..8], b"ARC09M01");
    let u = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let mut m = Mesh::default();
    let mut cursor = 12;
    for part in 0..u(8) {
        assert_eq!(u(cursor), part);
        if part == 2 {
            m.glass_start = m.indices.len() as u32;
        }
        if part == 3 {
            m.cut = m.indices.len() as u32;
        }
        let nv = u(cursor + 4) as usize;
        let ni = u(cursor + 8) as usize;
        cursor += 12;
        if !parts.contains(&part) {
            cursor += nv * 44 + ni * 4;
            continue;
        }
        let base = m.vertices.len() as u32;
        for _ in 0..nv {
            m.vertices
                .push(bytemuck::pod_read_unaligned(&data[cursor..cursor + 44]));
            cursor += 44;
        }
        for _ in 0..ni {
            let i = u(cursor);
            assert!((i as usize) < nv);
            m.indices.push(base + i);
            cursor += 4;
        }
    }
    assert_eq!(cursor, data.len());
    m
}

pub mod water;

fn bed(x: f32, z: f32) -> f32 {
    sky_world::relief::surface(x.into(), z.into()) as f32
}
fn terrain_vertex(shade: &mut lighting::Shade, x: f32, z: f32) -> Vertex {
    terrain_vertex_with(shade, x, z, sky_world::relief::coast_post)
}
/// `shore` must return exactly what coast_post() returns for the same post.
fn terrain_vertex_with(
    shade: &mut lighting::Shade,
    x: f32,
    z: f32,
    mut shore: impl FnMut(f32, f32) -> f32,
) -> Vertex {
    let coast = x as i32 % 16 != 0 || z as i32 % 16 != 0;
    let y = if coast {
        shore(x, z)
    } else {
        sky_world::relief::post(x, z)
    };
    let r = if (y - sky_world::water(x.into(), z.into()) as f32).abs() < 6. {
        2.
    } else {
        16.
    };
    let mut get = |a: f32, b: f32| {
        let (a, b) = (a.clamp(-SPAN, SPAN), b.clamp(-SPAN, SPAN));
        if r == 2. {
            shore(a, b)
        } else if coast {
            sky_world::relief::coarse(a.into(), b.into())
        } else {
            sky_world::relief::post(a, b)
        }
    };
    let n = Vec3::new(
        get(x - r, z) - get(x + r, z),
        r * 2.,
        get(x, z - r) - get(x, z + r),
    )
    .normalize();
    Vertex {
        p: [x, y, z],
        n: n.to_array(),
        paint: shade.mask(Vec3::new(x, y, z)),
        part: 0.,
    }
}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

impl Mesh {
    pub(crate) fn face(&mut self, p: [Vec3; 4], col: [f32; 4], kind: f32) {
        let i = self.vertices.len() as u32;
        let n = (p[1] - p[0])
            .cross(p[2] - p[0])
            .normalize_or_zero()
            .to_array();
        self.vertices.extend(p.map(|v| Vertex {
            p: v.to_array(),
            n,
            paint: col,
            part: kind,
        }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn block(&mut self, p: Vec3, d: Vec3, c: [f32; 4], kind: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            self.face(
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                c,
                kind,
            );
        }
        self.face(
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            c,
            kind,
        );
    }
    // Sort static landmarks by neighbourhood while keeping the caster
    // interval contiguous. Bounds enclose *all* corners, not just centroids.
    fn cluster(&mut self, first: usize) {
        // Group complete city instances by projected size. Restore the
        // facade tag before the GPU sees it. Roads never use a short range.
        let mut bins = std::collections::HashMap::with_capacity(520);
        let tag = |part: f32| {
            if (3.51..=3.53).contains(&part) {
                ((part - 3.5) * 100.).round() as usize
            } else {
                0
            }
        };
        for tri in self.indices.split_off(first).chunks_exact(3) {
            let v = &self.vertices[tri[0] as usize];
            let key = (
                tag(v.part),
                (v.p[0] / 448.).floor() as i32,
                (v.p[2] / 448.).floor() as i32,
            );
            bins.entry(key)
                .or_insert_with(Vec::new)
                .extend_from_slice(tri);
        }
        let mut bins: Vec<_> = bins.into_iter().collect();
        bins.sort_unstable_by_key(|(key, _)| *key);
        for ((detail, _, _), indices) in bins {
            let start = self.indices.len();
            self.indices.extend(indices);
            self.sector(start, None, 0.);
            self.scenery.last_mut().unwrap().reach = [f32::INFINITY, 2500., 5000., 10000.][detail];
        }
        for v in &mut self.vertices {
            if tag(v.part) > 0 {
                v.part = 3.5;
            }
        }
    }
    pub fn sector(&mut self, start: usize, pivot: Option<Vec3>, padding: f32) {
        if self.indices.len() == start {
            return;
        }
        let mut lo = Vec3::splat(f32::MAX);
        let mut hi = Vec3::splat(f32::MIN);
        let mut extent = 0f32;
        for i in &self.indices[start..] {
            let p = Vec3::from(self.vertices[*i as usize].p);
            lo = lo.min(p);
            hi = hi.max(p);
            extent = extent.max(p.length_squared());
        }
        let (center, radius) = if let Some(hub) = pivot {
            (hub, extent.sqrt())
        } else {
            ((lo + hi) * 0.5, (hi - lo).length() * 0.5)
        };
        self.scenery.push(Tile {
            center,
            radius: radius + padding + 0.05,
            reach: f32::INFINITY,
            id: self.scenery.len(),
            far: start as u32..self.indices.len() as u32,
        });
    }
    fn landmarks(&mut self, instanced_trees: bool) {
        let mut rand = Dice(7);
        self.airfield(&mut rand);
        self.fleet();
        self.lodge();
        self.skerries();
        coral::shoal(self);
        #[cfg(feature = "survey143")]
        self.district(instanced_trees);
        #[cfg(not(feature = "survey143"))]
        if self.atlas.is_some() {
            kovik::components(self, instanced_trees);
        } else {
            kovik::populate(self, instanced_trees);
        }
    }
}

#[cfg(test)]
pub fn detailed(id: usize) -> Mesh {
    detailed_for(id, lighting::Bake::Survey)
}
#[cfg(test)]
pub(crate) fn detailed_for(id: usize, bake: lighting::Bake) -> Mesh {
    detailed_map(id, bake, None)
}
pub(crate) fn detailed_map(id: usize, bake: lighting::Bake, atlas: Option<u8>) -> Mesh {
    let (i, j) = (id % SIDE, id / SIDE);
    let mut m = Mesh {
        bake,
        atlas,
        ..Default::default()
    };
    let mut shade = lighting::Shade::new(bake);
    let x = i as f32 * 1024. - SPAN;
    let z = j as f32 * 1024. - SPAN;
    // Neighbouring 2 m normals read the same posts, and coast_post() is the
    // costliest part of a tile. Evaluate each post once, one step past every
    // edge included. The table lives for this call only (1 MB, shores only).
    let mut posts = Vec::<f32>::new();
    let mut shore = |a: f32, b: f32| {
        if posts.is_empty() {
            posts.resize(515 * 515, f32::NAN);
        }
        let h = &mut posts[(b - z + 2.) as usize / 2 * 515 + (a - x + 2.) as usize / 2];
        if h.is_nan() {
            *h = sky_world::relief::coast_post(a, b);
        }
        *h
    };
    for a in 0..=64 {
        for b in 0..=64 {
            m.vertices.push(terrain_vertex_with(
                &mut shade,
                x + b as f32 * 16.,
                z + a as f32 * 16.,
                &mut shore,
            ));
        }
    }
    let height: Vec<_> = m.vertices.iter().map(|p| p.p[1]).collect();
    let refine = |a: usize| {
        sky_world::relief::refine(
            x + (a % 65) as f32 * 16.,
            z + (a / 65) as f32 * 16.,
            [height[a], height[a + 1], height[a + 65], height[a + 66]],
        )
    };
    let mut fans = vec![];
    // First vertex of the latest patch in each column, 0 without one.
    let mut firsts = [0usize; 64];
    for n in 0..64 {
        for k in 0..64 {
            let above = std::mem::take(&mut firsts[k]);
            let left = if k > 0 { firsts[k - 1] } else { 0 };
            let a = n * 65 + k;
            let h = [height[a], height[a + 1], height[a + 65], height[a + 66]];
            let max = h.into_iter().fold(f32::MIN, f32::max);

            if max < -9. {
                continue;
            }
            if refine(a) {
                let first = m.vertices.len() as u32;
                firsts[k] = first as usize;
                for v in 0..=8 {
                    for u in 0..=8 {
                        // Corners and shared edges already exist at the same
                        // x and z. Keep the duplicates, skip the shading.
                        let same = match (u, v) {
                            (0 | 8, 0 | 8) => Some(a + u / 8 + v / 8 * 65),
                            (_, 0) if above > 0 => Some(above + 72 + u),
                            (0, _) if left > 0 => Some(left + v * 9 + 8),
                            _ => None,
                        };
                        let vertex = match same {
                            Some(i) => m.vertices[i],
                            None => terrain_vertex_with(
                                &mut shade,
                                x + k as f32 * 16. + u as f32 * 2.,
                                z + n as f32 * 16. + v as f32 * 2.,
                                &mut shore,
                            ),
                        };
                        m.vertices.push(vertex);
                    }
                }
                let m0 = usize::from(n == 0 || !refine(a - 65));
                let m1 = usize::from(k == 63 || !refine(a + 1));
                let m2 = usize::from(n == 63 || !refine(a + 65));
                let m3 = usize::from(k == 0 || !refine(a - 1));
                let mask = m0 + 2 * m1 + 4 * m2 + 8 * m3;
                let from = m.indices.len() as u32;
                m.indices
                    .extend(sky_world::relief::patch(mask).iter().map(|i| first + i));
                if fans.is_empty() {
                    fans.resize(64 * 64, 0..0);
                }
                fans[k + 64 * n] = from..m.indices.len() as u32;
            } else {
                let q = a as u32;
                m.indices.extend([q, q + 65, q + 1, q + 1, q + 65, q + 66]);
            }
        }
    }

    m.cut = m.indices.len() as u32;
    m.decorate(x, z, &fans);
    m
}
// Keep only a simplified fallback per tile and the small height field. The
// near mesh is built on demand. Deduplicate shared edges after indexing.
pub(crate) fn terrain_for(bake: lighting::Bake) -> (Mesh, &'static [f32]) {
    let mut m = Mesh::default();
    let height = lighting::heights();
    for j in 0..SIDE {
        for i in 0..SIDE {
            let x = i as f32 * 1024. - SPAN;
            let z = j as f32 * 1024. - SPAN;
            let mut high = -300.0_f32;
            let mut low = 5000.0_f32;
            let start = m.indices.len() as u32;

            for row in 0..=64 {
                let t = (j * 64 + row) * NODES + i * 64;
                for &h in &height[t..=t + 64] {
                    low = low.min(h);
                    high = high.max(h);
                }
            }
            if high < -9. {
                continue;
            }
            // Keep the steep cascade on the same 16 m diagonals as the water
            // even while its detailed tile is waiting to stream in.
            let cascade = x == 3072. && (z == -5120. || z == -6144.);
            // Keep boundary midpoints in the exterior tiles to prevent 16/32 m T-junctions.
            for v in 0..32 {
                for u in 0..32 {
                    let q = (j * 64 + 2 * v) * NODES + i * 64 + u * 2;
                    let q = q as u32;
                    if cascade {
                        let stride = NODES as u32;
                        for a in [q, q + 1, q + stride, q + stride + 1] {
                            m.indices.extend([
                                a,
                                a + stride,
                                a + 1,
                                a + 1,
                                a + stride,
                                a + stride + 1,
                            ]);
                        }
                    } else if u == 0 || v == 0 || u == 31 || v == 31 {
                        for (a, b, outside) in [
                            (q, q + 2 * NODES as u32, u == 0),
                            (q + 2 * NODES as u32, q + 2 * NODES as u32 + 2, v == 31),
                            (q + 2 * NODES as u32 + 2, q + 2, u == 31),
                            (q + 2, q, v == 0),
                        ] {
                            if outside {
                                let mid = (a + b) / 2;
                                m.indices.extend([
                                    a,
                                    mid,
                                    q + NODES as u32 + 1,
                                    mid,
                                    b,
                                    q + NODES as u32 + 1,
                                ]);
                            } else {
                                m.indices.extend([a, b, q + NODES as u32 + 1]);
                            }
                        }
                    } else {
                        m.indices.extend([
                            q,
                            q + 2 * NODES as u32,
                            q + 2,
                            q + 2,
                            q + 2 * NODES as u32,
                            q + 2 * NODES as u32 + 2,
                        ]);
                    }
                }
            }
            let mid = (high + low) * 0.5;
            m.tiles.push(Tile {
                center: Vec3::new(x + 512., mid, z + 512.),
                radius: 790. + (high - low) * 0.5,
                reach: f32::INFINITY,
                id: j * SIDE + i,
                far: start..m.indices.len() as u32,
            });
        }
    }

    let mut compact = vec![u32::MAX; NODES * NODES];
    let mut nodes = Vec::with_capacity(NODES * NODES / 3);
    for index in &mut m.indices {
        let q = *index as usize;
        if compact[q] == u32::MAX {
            compact[q] = nodes.len() as u32;
            nodes.push(q as u32);
        }
        *index = compact[q];
    }
    m.cut = m.indices.len() as u32;
    // Never grow the base buffers once per district. Keep the working
    // set independent of view distance and reuse shared corner nodes.
    drop(compact);
    // Only the base survey uses parallel generation. Dynamic tiles keep
    // their single bounded worker. Ordering is independent of worker count.
    let threads = std::thread::available_parallelism()
        .map_or(2, usize::from)
        .min(6);
    let count = nodes.len().div_ceil(threads);
    m.vertices.resize(nodes.len(), Vertex::zeroed());
    std::thread::scope(|scope| {
        for (chunk, ids) in m.vertices.chunks_mut(count).zip(nodes.chunks(count)) {
            scope.spawn(move || {
                let mut shade = lighting::Shade::new(bake);
                for (v, &id) in chunk.iter_mut().zip(ids) {
                    let q = id as usize;
                    *v = terrain_vertex(
                        &mut shade,
                        (q % NODES) as f32 * 16. - SPAN,
                        (q / NODES) as f32 * 16. - SPAN,
                    );
                }
            });
        }
    });
    drop(nodes);
    mainland::backdrop(&mut m, bake);
    (m, height)
}

// Match the contact lattice exactly. Cull the dry hills and batch the
// sloping surface by reach; never draw a duplicate sheet over the sea.
fn eastern_water(m: &mut Mesh) {
    use sky_world::eastern::{stage, H, W, X, Z};
    let mut ids = vec![u32::MAX; W * H];
    let point = |i: usize| {
        let x = (i % W) as f32 * 16. + X as f32;
        let z = (i / W) as f32 * 16. + Z as f32;
        Vec3::new(x, stage(x.into(), z.into()) as f32, z)
    };
    let levels: Vec<_> = (0..W * H).map(point).collect();
    for col in (0..W - 1).step_by(64) {
        let start = m.indices.len();
        for row in 0..H - 1 {
            for k in col..(col + 64).min(W - 1) {
                let a = k + row * W;
                let corners = [a, a + 1, a + W, a + W + 1];
                if corners.iter().all(|&i| levels[i].y <= 0.) {
                    continue;
                }
                if corners.iter().all(|&i| {
                    let p = levels[i];
                    sky_world::relief::post(p.x, p.z) > p.y + 5.
                }) {
                    continue;
                }
                for i in corners {
                    if ids[i] != u32::MAX {
                        continue;
                    }
                    let p = levels[i];
                    let dx = (stage(p.x as f64 - 16., p.z.into())
                        - stage(p.x as f64 + 16., p.z.into())) as f32
                        / 32.;
                    let dz = (stage(p.x.into(), p.z as f64 - 16.)
                        - stage(p.x.into(), p.z as f64 + 16.)) as f32
                        / 32.;
                    let t = (p.x - 10336.) / 240.;
                    let paint =
                        if let Some([u, v, speed, impact]) = sky_world::regions::flow(p.x, p.z) {
                            [speed, dx.hypot(dz), v.atan2(u), 1. + impact]
                        } else {
                            let strength = t.clamp(0., 1.) * (p.y / 18.).min(1.);
                            [
                                strength,
                                dx.abs(),
                                sky_world::eastern::tangent(p.x).atan(),
                                0.,
                            ]
                        };
                    let axis = Vec3::new(dx, 1., dz).normalize();
                    ids[i] = m.vertices.len() as u32;
                    m.vertices.push(Vertex {
                        p: p.to_array(),
                        n: axis.to_array(),
                        paint,
                        part: 7.,
                    });
                }
                let [a, b, c, d] = corners.map(|i| ids[i]);
                m.indices.extend([a, c, b, b, c, d]);
            }
        }
        m.sector(start, None, 0.);
    }
}

// The editor exports triangles only. Flight uses the same placements with
// instanced tree crowns and a matching shadow silhouette.
pub fn settlements() -> Mesh {
    build_settlements(false, lighting::Bake::Survey)
}
fn build_settlements(instanced_trees: bool, bake: lighting::Bake) -> Mesh {
    map_settlements(instanced_trees, bake, None)
}
pub(crate) fn map_settlements(
    instanced_trees: bool,
    bake: lighting::Bake,
    atlas: Option<u8>,
) -> Mesh {
    let (mut m, start) = map_sites(instanced_trees, bake, atlas);
    m.daylight_sites.clear();
    m.cluster(start as usize);
    m.casters = start..m.indices.len() as u32;
    // Keep wave-driven ranges out of both the static index permutation
    // and the buildings' stationary sun map. Colour and shadow now use
    // the same final indices, including on the non-RT path.
    let first = m.indices.len();
    m.canoes();
    m.sector(first, None, 0.25);
    crate::harbour::populate(&mut m);
    m
}
#[cfg(all(feature = "survey143", test))]
fn site_mesh(instanced_trees: bool, bake: lighting::Bake) -> (Mesh, u32) {
    map_sites(instanced_trees, bake, None)
}
fn map_sites(instanced_trees: bool, bake: lighting::Bake, atlas: Option<u8>) -> (Mesh, u32) {
    let mut m = Mesh {
        bake,
        atlas,
        ..Default::default()
    };
    eastern_water(&mut m);
    #[cfg(not(feature = "survey143"))]
    kovik::water(&mut m);
    skerries::canyon(&mut m);
    #[cfg(target_os = "macos")]
    crate::studio::lake_mesh(&mut m);
    let start = m.indices.len();
    {
        let (cx, cz, y, rx, rz, angle) = (-6800., 4340., 738., 2870., 1690., 0.27f32);
        let (s, c) = angle.sin_cos();
        let center = Vec3::new(cx, y, cz);
        let edge = |n: u32| {
            let (sin, cos) = (n as f32 * std::f32::consts::TAU / 128.).sin_cos();
            Vec3::new(c * rx * cos + s * rz * sin, 0., c * rz * sin - s * rx * cos)
        };
        if bake == lighting::Bake::Sunset
            || (cfg!(feature = "apple-native") && bake == lighting::Bake::Survey && atlas.is_some())
        {
            // Split the original perimeter without moving the bank. At low
            // sun the shadow can cross the lake several times along a radius.
            const RINGS: u32 = 80;
            const SECTORS: u32 = 256;
            let first = m.vertices.len() as u32;
            let legacy_shadow = bake == lighting::Bake::Sunset;
            let vertex = |point: Vec3| Vertex {
                p: point.to_array(),
                n: Vec3::NEG_Y.to_array(),
                // Negative w encodes a fixed mountain mask. Positive w is
                // reserved for rapids. This avoids a ray per vertex per frame.
                paint: [
                    0.,
                    0.,
                    0.,
                    -1. - if legacy_shadow {
                        lighting::eclipse(point, bake.direction(false))
                    } else {
                        0.
                    },
                ],
                part: 7.,
            };
            m.vertices.push(vertex(center));
            for ring in 1..=RINGS {
                let radius = ring as f32 / RINGS as f32;
                let row = m.vertices.len() as u32;
                for k in 0..SECTORS {
                    let e = edge(k / 2);
                    let offset = if k % 2 == 0 {
                        e
                    } else {
                        e.lerp(edge(k / 2 + 1), 0.5)
                    };
                    m.vertices.push(vertex(center + radius * offset));
                    let a = row + k;
                    let b = row + (k + 1) % SECTORS;
                    if ring == 1 {
                        m.indices.extend([first, a, b]);
                    } else {
                        m.indices
                            .extend([a - SECTORS, a, b, a - SECTORS, b, b - SECTORS]);
                    }
                }
            }
        } else {
            for k in 0..128 {
                m.face(
                    [center, center + edge(k), center + edge(k + 1), center],
                    [0.; 4],
                    7.,
                );
            }
        }
    }
    m.sector(start, None, 0.);
    let start = m.indices.len() as u32;
    m.landmarks(instanced_trees);
    #[cfg(feature = "survey143")]
    {
        m.facades();
        m.landmark_details();
        m.civic_details();
        m.grandstands();
        m.waterfront_details();
    }
    if atlas.is_none() {
        m.obstruction_posts();
    }
    #[cfg(feature = "survey143")]
    m.expansion();
    #[cfg(target_os = "macos")]
    crate::studio::append(&mut m);
    #[cfg(feature = "survey143")]
    {
        streets::populate(&mut m);
        dam06::apply(&mut m);
    }
    (m, start)
}

#[cfg(test)]
fn plan_faces(out: &mut impl std::io::Write, m: &Mesh, base: f32, min_area: f32) {
    // Large horizontal/roof triangles only. Their footprints retain the
    // real apron curves, hangars and wharves without every slab of paint.
    for tri in m.indices.chunks_exact(3) {
        let [a, b, c] = [0, 1, 2].map(|k| Vec3::from(m.vertices[tri[k] as usize].p));
        let area = (b - a).cross(c - a).y.abs() * 0.5;
        if area < min_area {
            continue;
        }
        let h = a.y.max(b.y).max(c.y) - base;
        if h < -0.01 {
            continue;
        }
        writeln!(
            out,
            "face {} {} {} {} {} {} {}",
            if h > 4.7 { 1 } else { 0 },
            a.x,
            a.z,
            b.x,
            b.z,
            c.x,
            c.z
        )
        .unwrap();
    }
}

#[cfg(test)]
#[test]
#[ignore = "offline map compiler, set SKYARC_ATLAS to write the survey"]
fn export_survey() {
    use std::io::Write;
    let Some(dir) = std::env::var_os("SKYARC_ATLAS") else {
        return;
    };
    let dir = std::path::PathBuf::from(dir);
    std::fs::create_dir_all(&dir).unwrap();
    let mut out = std::io::BufWriter::new(std::fs::File::create(dir.join("native.txt")).unwrap());
    let mut west = sky_world::FIELD;
    west[0][0] -= sky_world::PARALLEL[0];
    for field in [sky_world::FIELD, west] {
        writeln!(
            out,
            "field {} {} {} {} {} {} {} {} {} {}",
            field[0][0],
            field[0][1],
            field[0][2],
            field[0][3],
            field[1][0],
            field[1][1],
            field[1][2],
            field[1][3],
            field[2][0],
            field[2][1]
        )
        .unwrap();
    }
    lodge::survey(&mut out);
    crate::harbour::survey(&mut out);
    let mut airport = Mesh::default();
    airport.airfield(&mut Dice(7));
    plan_faces(&mut out, &airport, 24., 8.);
    out.flush().unwrap();
    let heights = sky_world::relief::grid();
    let mut grid = Vec::with_capacity(4 * NODES * NODES);
    for (i, h) in heights.iter().enumerate() {
        let x = (i % NODES) as f64 * 16. - sky_world::HALF_EXTENT;
        let z = (i / NODES) as f64 * 16. - sky_world::HALF_EXTENT;
        let water = sky_world::water(x, z);
        let wet = if f64::from(*h) > water {
            0
        } else if water > 0. {
            2
        } else {
            1
        };
        // Store the bed as well as water status so a brush can reclaim a
        // shallow bank without raising the entire sea or mountain lake.
        let level = ((f64::from(*h) + 512.) * 8.).round() as u16;
        let basin = if x > 0. && water > 0. && water != 1264. {
            3
        } else if water == 738. {
            1
        } else if water == 1264. {
            2
        } else {
            0
        };
        let fixed = u8::from(sky_world::relief::locked(x, z));
        grid.extend_from_slice(&level.to_le_bytes());
        grid.push(wet | (basin << 2) | (fixed << 4));
        grid.push(0);
    }
    // Slice the actual near mesh (including transition fans) at the local sea or lake level.
    // Offsets in 1/32 m fit a u16 within each 1,024 m streaming tile.
    let mut shore = std::io::BufWriter::new(std::fs::File::create(dir.join("coast.bin")).unwrap());
    for id in 0..TILE_COUNT {
        let m = detailed(id);
        let x0 = (id % SIDE) as f32 * 1024. - SPAN;
        let z0 = (id / SIDE) as f32 * 1024. - SPAN;
        let mut segments = Vec::new();
        for face in m.indices[..m.cut as usize].chunks_exact(3) {
            let mut pts = [0, 1, 2].map(|i| Vec3::from_array(m.vertices[face[i] as usize].p));
            for p in &mut pts {
                p.y -= sky_world::water(p.x.into(), p.z.into()) as f32;
            }
            let mut line = [0u16; 4];
            let mut count = 0;
            for (a, b) in [(0, 1), (1, 2), (2, 0)] {
                let (a, b) = (pts[a], pts[b]);
                if (a.y > 0.) == (b.y > 0.) {
                    continue;
                }
                let (a, b) = if a.y < b.y { (a, b) } else { (b, a) };
                let point = a.lerp(b, -a.y / (b.y - a.y));
                line[count] = (32. * (point.x - x0)).round() as u16;
                line[count + 1] = (32. * (point.z - z0)).round() as u16;
                count += 2;
            }
            if count == 4 && line[..2] != line[2..] {
                segments.push(line);
            }
        }
        if !segments.is_empty() {
            shore.write_all(&(id as u32).to_le_bytes()).unwrap();
            shore
                .write_all(&(segments.len() as u32).to_le_bytes())
                .unwrap();
            shore.write_all(bytemuck::cast_slice(&segments)).unwrap();
        }
        for tree in &m.vertices[m.glass_start as usize..] {
            let index = |v: f32| ((v + SPAN) / 16.).round() as usize;
            let k = 4 * (index(tree.p[0]) + NODES * index(tree.p[2])) + 3;
            grid[k] = grid[k].saturating_add(1);
        }
    }
    shore.flush().unwrap();
    std::fs::write(dir.join("field.bin"), grid).unwrap();
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn contact_tracks_generated_relief_and_transition_fans() {
        let mut samples = 0;
        let mut coast_faces = 0;
        for (col, row) in [
            (-23, 3),
            (-18, -9),
            (2, 20),
            (3, 20),
            (1, -4),
            (-7, -4),
            (1, 6),
            (-8, 4),
            (9, -9),
            (10, -8),
            (13, -7),
            (15, -8),
            (17, -8),
        ] {
            let tile = detailed((row + 24) as usize * SIDE + (col + 24) as usize);
            for tri in tile.indices[..tile.cut as usize]
                .chunks_exact(3)
                .step_by(13)
            {
                let [a, b, c] =
                    [0, 1, 2].map(|i| Vec3::from_array(tile.vertices[tri[i] as usize].p));
                let p = a + (b - a) * 0.25 + (c - a) * 0.25;
                let y = sky_world::relief::surface(p.x as f64, p.z as f64) as f32;
                assert!((p.y - y).abs() < 0.001, "{p} vs {y}");
                coast_faces += usize::from(tri[0] >= 4225);
                samples += 1;
            }
        }
        assert!(samples > 1500 && coast_faces > 100);
    }
    #[test]
    fn shared_coast_samples_equal_direct_ones() {
        use lighting::Bake::*;
        let bits = |v: &Vertex| {
            let ([x, y, z], [i, j, k]) = (v.p, v.n);
            [x, y, z, i, j, k, v.paint[0], v.paint[1]].map(f32::to_bits)
        };
        let mut varied = 0;
        // Kovik west shore, city lakes and harbour, airport quay, both
        // mountain lakes, and a shore on the clamped map border.
        for (col, row) in [
            (0, -2),
            (2, -3),
            (1, -1),
            (1, 6),
            (-7, 3),
            (8, -8),
            (-24, 20),
        ] {
            let id = (row + 24) as usize * SIDE + (col + 24) as usize;
            let mut masks = std::collections::HashSet::new();
            for bake in [Sun(true), Sun(false), Sunset, Night, Survey] {
                let m = detailed_map(id, bake, Some(127));
                let (grid, coast) = m.vertices[..m.glass_start as usize].split_at(65 * 65);
                assert!(coast.len() > 81 && coast.len() % 81 == 0, "{col} {row}");
                // Independent shoreline samples, with no copied vertices.
                let mut direct_shade = lighting::Shade::new(bake);
                let mut check = |part: &[Vertex], side: usize, step: f32, x: f32, z: f32| {
                    for (i, v) in part.iter().enumerate() {
                        let (a, b) = ((i % side) as f32 * step, (i / side) as f32 * step);
                        let direct = terrain_vertex(&mut direct_shade, x + a, z + b);
                        assert_eq!(bits(v), bits(&direct), "{col} {row} {bake:?} {i}");
                    }
                };
                check(grid, 65, 16., col as f32 * 1024., row as f32 * 1024.);
                for patch in coast.chunks_exact(81) {
                    check(patch, 9, 2., patch[0].p[0], patch[0].p[2]);
                }
                masks.insert(
                    grid.iter()
                        .map(|v| [bits(v)[6], bits(v)[7]])
                        .collect::<Vec<_>>(),
                );
            }
            varied += usize::from(masks.len() == 5);
        }
        // The comparison must be able to tell every period apart.
        assert!(varied > 0);
    }
    /// Whole meshes, trees and canopy included. Run on two revisions and
    /// compare the `tile` lines.
    #[test]
    #[ignore = "full map digest, run --release -- --ignored --nocapture"]
    fn detailed_map_digest() {
        use lighting::Bake::*;
        let logs = std::thread::scope(|scope| {
            [Sun(true), Sun(false), Sunset, Night, Survey]
                .map(|bake| {
                    scope.spawn(move || {
                        let start = std::time::Instant::now();
                        let mut log = String::new();
                        for id in 0..TILE_COUNT {
                            let m = detailed_map(id, bake, Some(127));
                            let ends = [m.cut, m.glass_start, m.casters.start, m.casters.end];
                            let parts: [&[u8]; 3] = [
                                bytemuck::cast_slice(&m.vertices),
                                bytemuck::cast_slice(&m.indices),
                                bytemuck::cast_slice(&ends),
                            ];
                            let mut hash = 0xcbf29ce484222325u64;
                            for &byte in parts.into_iter().flatten() {
                                hash = (hash ^ u64::from(byte)).wrapping_mul(0x100000001b3);
                            }
                            log +=
                                &format!("tile {bake:?} {id} {} {hash:016x}\n", m.vertices.len());
                        }
                        eprintln!("{bake:?} {:?}", start.elapsed());
                        log
                    })
                })
                .map(|job| job.join().unwrap())
        });
        print!("\n{}", logs.concat());
    }
    #[test]
    fn every_shore_transition_is_closed_and_has_the_correct_winding() {
        for mask in 0..16 {
            let strip = sky_world::relief::patch(mask);
            let mut boundary = std::collections::BTreeMap::new();
            let mut area2 = 0;
            for t in strip.chunks_exact(3) {
                let [a, b, c] = [t[0], t[1], t[2]].map(|n| [n as i32 % 9, n as i32 / 9]);
                let d = (b[1] - a[1]) * (c[0] - a[0]) - (c[1] - a[1]) * (b[0] - a[0]);
                assert!(d > 0 && t.iter().all(|&i| i < 81));
                area2 += d;
                for i in 0..3 {
                    let edge = (t[i], t[(i + 1) % 3]);
                    if boundary.remove(&(edge.1, edge.0)).is_none() {
                        assert!(boundary.insert(edge, ()).is_none());
                    }
                }
            }
            assert_eq!(area2, 128);
            let mut cnt = [0; 4];
            for &(a, b) in boundary.keys() {
                let e = match (a, b) {
                    (i, j) if i < 9 && j < 9 => 0,
                    (i, j) if i % 9 == 8 && j % 9 == 8 => 1,
                    (i, j) if i >= 72 && j >= 72 => 2,
                    (i, j) if i % 9 == 0 && j % 9 == 0 => 3,
                    _ => panic!("internal crack in mask {mask}"),
                };
                cnt[e] += 1;
            }
            for (i, n) in cnt.into_iter().enumerate() {
                assert_eq!(n, if mask & (1 << i) == 0 { 8 } else { 1 });
            }
        }
    }
    #[test]
    fn scenery_batches_cover_all_static_geometry_without_gaps() {
        let m = settlements();
        // No quay, vessels, runway, village or lights in the former settlement.
        let cleared =
            |x: f32, z: f32| (2700. ..4450.).contains(&x) && (19560. ..21360.).contains(&z);
        for v in &m.vertices {
            assert!(
                !cleared(v.p[0], v.p[2]),
                "unexpected south coast object {:?}",
                v.p
            );
        }
        assert!(m.lamps.iter().all(|p| !cleared(p.x, p.z)));
        assert!(m.shells.iter().all(|s| !cleared(s.center.x, s.center.z)));
        // Each packed static buffer must fit the baseline mobile device limit.
        assert!(m.vertices.len() * 28 <= 256 * 1024 * 1024);
        assert!(m.indices.len() * 4 <= 256 * 1024 * 1024);
        eprintln!(
            "Scenery GPU: {} vertices / {} indices",
            m.vertices.len(),
            m.indices.len()
        );
        assert!(m.vertices.iter().all(|v| !(3.5 < v.part && v.part < 3.54)));
        let mut cursor = m.cut;
        for batch in &m.scenery {
            assert_eq!(cursor, batch.far.start);
            assert!(batch.radius > 0. && batch.radius.is_finite());
            for &i in &m.indices[batch.far.start as usize..batch.far.end as usize] {
                let v = m.vertices[i as usize];
                if v.part < 9.5 {
                    assert!(batch.center.distance(Vec3::from(v.p)) <= batch.radius);
                }
            }
            cursor = batch.far.end;
        }
        assert_eq!(cursor as usize, m.indices.len());
        assert!(m.scenery.len() > 40);
    }
    #[test]
    fn solid_and_cutout_indices_remain_separate() {
        let mut card_count = 0;
        // Sample both the treeless seawall and a forested column.
        for j in SIDE / 2..SIDE / 2 + 8 {
            for column in [SIDE / 2, SIDE / 2 + 5] {
                let m = detailed(j * SIDE + column);
                assert_eq!(m.cut % 3, 0);
                for (slot, v) in m.vertices.iter().enumerate() {
                    let tree = v.part == 2.;
                    assert_eq!(tree, slot >= m.glass_start as usize);
                    if tree {
                        assert!(!sky_world::airfield_reserve(v.p[0], v.p[2]));
                    }
                    card_count += usize::from(tree);
                }
                assert!(m.indices.iter().all(|&i| i < m.glass_start));
                assert_eq!(m.cut as usize, m.indices.len());
            }
        }
        assert!(card_count > 0);
        let mut scenery = Mesh::default();
        scenery.landmarks(false);
        assert!(scenery
            .vertices
            .iter()
            .all(|v| v.part != 2. && Vec3::from(v.n).is_normalized()));
    }
    #[cfg(not(any()))]
    #[test]
    fn moving_tail_is_two_whole_shells_on_all_levels() {
        for bytes in [
            include_bytes!("../assets/arc09.mesh").as_slice(),
            include_bytes!("../assets/arc09-lod1.mesh").as_slice(),
            include_bytes!("../assets/arc09-lod2.mesh").as_slice(),
        ] {
            let m = decode(bytes);
            let mut limits = [(f32::INFINITY, f32::NEG_INFINITY); 2];
            for tri in m.indices.chunks_exact(3) {
                let vertices = [0, 1, 2].map(|i| m.vertices[tri[i] as usize]);
                if vertices.iter().any(|v| v.part == 15.) {
                    let side = vertices[0].p[0] > 0.;
                    for v in vertices {
                        assert!(v.part == 15. && (v.p[0] > 0.) == side);
                        let (lo, hi) = &mut limits[side as usize];
                        *lo = lo.min(v.p[2]);
                        *hi = hi.max(v.p[2]);
                    }
                }
            }
            assert!(limits.iter().all(|&(a, b)| a < 4. && b > 7.5));
        }
    }
    #[cfg(not(any()))]
    #[test]
    fn swept_deck_is_complete_on_every_pass() {
        let details = outfit();
        let proxy = aircraft_proxy(&details);
        let base = decode(include_bytes!("../assets/arc09-lod2.mesh"));
        let added = &proxy.indices[base.cut as usize..proxy.cut as usize];
        let mid = decode(include_bytes!("../assets/arc09-lod1.mesh"));
        let gear = |m: &Mesh| {
            m.indices[m.cut as usize..]
                .iter()
                .map(|&i| {
                    let v = m.vertices[i as usize];
                    (v.part as u8, v.p)
                })
                .collect::<Vec<_>>()
        };
        let wheels = gear(&proxy);
        assert_eq!(wheels, gear(&mid));
        // Support distance over a full roll, independent of outlet order.
        for (id, y, z, r) in [
            (4, -1.70, -5.13, 0.30),
            (6, -1.60, 1.02, 0.40),
            (8, -1.60, 1.02, 0.40),
        ] {
            for step in 0..120 {
                let (a, b) = (step as f32 * std::f32::consts::TAU / 120.).sin_cos();
                let support = wheels
                    .iter()
                    .filter(|v| v.0 == id)
                    .map(|(_, p)| (p[1] - y) * a + (p[2] - z) * b)
                    .fold(f32::NEG_INFINITY, f32::max);
                assert!(
                    (support - r).abs() < 0.009,
                    "gear {id} at {step}: {support}"
                );
            }
        }
        let mut expected = Vec::new();
        for tri in details.indices.chunks_exact(3) {
            let [a, b, c] = [0, 1, 2].map(|i| details.vertices[tri[i] as usize]);
            if a.part != 9. && a.part != 14. {
                continue;
            }
            assert_eq!(a.part, b.part);
            assert_eq!(b.part, c.part);
            let [p, q, r] = [a, b, c].map(|v| Vec3::from(v.p));
            assert!((q - p).cross(r - p).length_squared() > 1e-14);
            for v in [a, b, c] {
                assert!(Vec3::from(v.n).is_normalized());
                expected.push((v.part, v.p));
            }
        }
        assert!(expected.len() > 3000);
        assert!(added
            .iter()
            .map(|&i| {
                let v = proxy.vertices[i as usize];
                (v.part, v.p)
            })
            .eq(expected));
        for side in [-1., 1.] {
            let tip = |start: f32, end: f32, up: bool| {
                details
                    .vertices
                    .iter()
                    .filter(|v| {
                        let x = side * v.p[0];
                        v.part == 9. && x >= start && x <= end && (v.p[1] > 0.) == up
                    })
                    .map(|v| v.p[2])
                    .fold(0f32, f32::max)
            };
            let top = tip(0.89, 0.96, true);
            let lower = tip(0.89, 0.96, false);
            assert!(top > 7.1 && top < 7.4 && lower < top - 0.1);
            assert!(top > tip(1.48, 1.62, true) + 0.2);
        }
        for bytes in [
            include_bytes!("../assets/arc09.mesh").as_slice(),
            include_bytes!("../assets/arc09-lod1.mesh").as_slice(),
            include_bytes!("../assets/arc09-lod2.mesh").as_slice(),
        ] {
            for v in decode(bytes).vertices {
                let [x, y, z] = v.p;
                // The former round hardware and moving root edges must
                // never show up inside the dark mouth.
                if z > 6.29 && y.abs() < 0.79 {
                    assert!(
                        x.abs() > 1.77,
                        "unexpected geometry in rear cutout {x} {y} {z}"
                    );
                }
            }
        }
    }
    #[cfg(not(any()))]
    #[test]
    fn mesh_integrity() {
        let m = aircraft();
        assert!(m.cut > 0 && (m.cut as usize) < m.indices.len());
        assert!(m
            .vertices
            .iter()
            .all(|v| v.p.iter().chain(v.n.iter()).all(|a| a.is_finite())));
        assert_eq!(m.indices.len() / 3, 478828);
        assert!(m.glass_start < m.cut && m.glass_start > 0);
        let detail = outfit();
        for side in [-1., 1.] {
            let count = |tag| {
                detail
                    .vertices
                    .iter()
                    .filter(|v| v.paint[3] == tag && v.p[0] * side > 0.)
                    .count()
            };
            let recess = detail
                .vertices
                .iter()
                .filter(|v| v.paint[3] == 9. && v.p[0] * side > 0.);
            let mut span = Vec3::ZERO;
            for v in recess {
                assert_eq!(v.part, 9.);
                span = span.max((Vec3::from_array(v.p) - Vec3::X * (side * 0.925)).abs());
            }
            assert!(span.x > 0.69 && span.y > 0.22 && (2.7..3.1).contains(&(span.x / span.y)));
            assert!(count(12.) > 0);
            assert_eq!(count(10.), 12);
            assert_eq!(count(11.), 24);
        }
        assert!(detail.indices.len() > 30000);
    }
    /// The air.wgsl early return keys on paint w alone. Both the default
    /// and the Arc49 shader path depend on this split.
    #[test]
    fn rigid_tag_matches_the_selected_airframe() {
        let shader = include_str!("../shaders/air.wgsl");
        assert!(shader.contains("if v.c.w>=100. {"));
        assert!(shader.contains("vec4f(v.c.rgb,v.c.w-100.)"));
        assert!(shader.contains("select(v.part,1.,v.part==0.)"));
        assert!(shader.contains("if x>3.8 && s.occlusion.x<.5 {"));
        // Native skin_fs strips exactly these two discards from air_fs.
        assert!(shader.contains("\n if !at_night() && (abs(s.paint.w-10.)"));
        assert!(shader.contains("\n if g.seat.w>.5 && g.origin.w<.5 && (glass ||"));
        let rigid = |v: &Vertex| v.paint[3] >= RIGID;
        let detail = outfit();
        let proxy = aircraft_proxy(&detail);
        if cfg!(any()) {
            assert!(detail.vertices.iter().any(rigid));
            assert!(proxy.vertices.iter().filter(|v| v.part <= 2.).all(rigid));
        } else {
            for bytes in AIRFRAME {
                assert!(!decode(bytes).vertices.iter().any(rigid));
            }
            assert!(!detail.vertices.iter().any(rigid));
            assert!(!proxy.vertices.iter().any(rigid));
        }
    }
    /// JET04: both airframes from one process via the runtime selector.
    #[test]
    fn runtime_selector_keeps_arc07_and_matches_legacy() {
        let rigid = |v: &Vertex| v.paint[3] >= RIGID;
        let a = aircraft_for(false);
        assert_eq!(a.indices.len() / 3, 478828);
        assert!(!a.vertices.iter().any(rigid));
        let detail = outfit_for(false);
        assert!(!detail.vertices.iter().any(rigid));
        let proxy = aircraft_proxy_for(&detail, false);
        assert!(!proxy.vertices.iter().any(rigid));
        let gear = |m: &Mesh| {
            m.indices[m.cut as usize..]
                .iter()
                .map(|&i| {
                    let v = m.vertices[i as usize];
                    (v.part as u8, v.p)
                })
                .collect::<Vec<_>>()
        };
        assert_eq!(gear(&proxy), gear(&medium_aircraft_for(false)));
        assert_eq!(
            flight_deck_for(false).indices,
            decode(include_bytes!("../assets/cabin.mesh")).indices
        );
        // Legacy entry points still follow the compile-time choice.
        let d = DEFAULT_ARC49;
        assert_eq!(aircraft().indices, aircraft_for(d).indices);
        assert_eq!(medium_aircraft().indices, medium_aircraft_for(d).indices);
        assert_eq!(outfit().indices, outfit_for(d).indices);
        assert_eq!(flight_deck().indices, flight_deck_for(d).indices);
        assert_eq!(
            aircraft_proxy(&outfit()).indices,
            aircraft_proxy_for(&outfit_for(d), d).indices
        );
    }
    #[cfg(not(any()))]
    #[test]
    #[should_panic(expected = "arc49 feature")]
    fn arc49_choice_needs_the_feature() {
        let _ = aircraft_for(true);
    }
}
