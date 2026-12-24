//! Static occluder / reflector set for native Metal ray tracing.
//!
//! `TraceBuilder` filters the real Dev meshes (district pages, remaining
//! settlement mesh, base terrain) down to opaque static surfaces and streams
//! them into one hardware acceleration structure (`[[buffer(2)]]`). A
//! parallel `float4` per triangle (`[[buffer(3)]]`, indexed by
//! `primitive_id`) carries the reflected linear albedo in RGB and the class in
//! w: 1 = building, 0 = terrain/rock.
//!
//! Excluded: water, roads/paving ribbons (their paint is UV data), emissive
//! lamps, animated/dynamic parts, trees, degenerate and non-finite faces.
//! There is no software intersection fallback: every failure is an `Err`.

use super::ray::Rays;
use crate::world::{Mesh, Vertex};
use foreign_types::ForeignType;
use glam::Vec3;
use metal::{Buffer, CommandQueueRef, DeviceRef, MTLResourceOptions, RenderCommandEncoderRef};
use objc::runtime::{Object, BOOL, NO};
use objc::{msg_send, sel, sel_impl};

/// Fragment buffer index of the per-triangle `float4` surface table.
const SURFACE_INDEX: u64 = 3;
/// Hard triangle ceilings before device-specific trimming.
const CAP: usize = if cfg!(target_os = "ios") { 3_500_000 } else { 10_000_000 };
/// Base terrain is 32 m cells, 2048 triangles per *land* tile (sea tiles are
/// culled by `terrain_for`). Estimated reserve until the real count arrives,
/// so buildings never crowd the terrain out.
const TERRAIN_RESERVE: usize = 1_200_000;
/// Detail classes, coarse first: always-visible shells, then Kovik detail
/// tags 3 (10 km reach), 2 (5 km), 1 (2.5 km, finest). Finest goes first
/// when over budget.
const CLASSES: usize = 4;
/// Device bytes per triangle: soup 36 + surface 16 + structure/scratch.
const BYTES_PER_TRIANGLE: u64 = 36 + 16 + 112;

#[derive(Default)]
struct Store {
    points: Vec<[f32; 3]>,
    surfaces: Vec<[f32; 4]>,
}

impl Store {
    fn len(&self) -> usize {
        self.surfaces.len()
    }
    fn clear(&mut self) {
        self.points = Vec::new();
        self.surfaces = Vec::new();
    }
    fn push(&mut self, p: [Vec3; 3], surface: [f32; 4]) {
        self.points.extend(p.map(|q| q.to_array()));
        self.surfaces.push(surface);
    }
}

pub(super) struct TraceBuilder {
    classes: [Store; CLASSES],
    terrain: Store,
    /// Number of building classes still accepted (finest dropped first).
    open: usize,
}

impl Default for TraceBuilder {
    fn default() -> Self {
        Self {
            classes: Default::default(),
            terrain: Store::default(),
            open: CLASSES,
        }
    }
}

pub(super) struct Trace {
    rays: Rays,
    surfaces: Buffer,
    triangles: usize,
}

impl Trace {
    pub fn bind(&self, enc: &metal::RenderCommandEncoderRef) {
        bind(self, enc)
    }
    #[allow(dead_code)]
    pub fn triangles(&self) -> usize {
        self.triangles
    }
}

fn bind(t: &Trace, enc: &RenderCommandEncoderRef) {
    t.rays.bind(enc);
    enc.set_fragment_buffer(SURFACE_INDEX, Some(&t.surfaces), 0);
}

impl TraceBuilder {
    /// Adds the static opaque surfaces of `m`. Buildings: every district page
    /// and the remaining settlement mesh (`terrain = false`); then the base
    /// terrain from `world::terrain_for` (`terrain = true`).
    pub fn add(&mut self, m: &crate::world::Mesh, terrain: bool) {
        if terrain {
            self.add_terrain(m);
        } else {
            self.add_buildings(m);
            self.fit(CAP);
        }
    }

    fn add_buildings(&mut self, m: &Mesh) {
        // Kovik pages and the clustered city tag each index range with the
        // reach of its detail level; untagged ranges are always-visible.
        let mut ranges: Vec<(u32, u32, usize)> = m
            .scenery
            .iter()
            .map(|t| (t.far.start, t.far.end, class_of(t.reach)))
            .filter(|r| r.2 != 0)
            .collect();
        ranges.sort_unstable_by_key(|r| r.0);
        let mut cursor = 0;
        for (n, tri) in m.indices.chunks_exact(3).enumerate() {
            let first = (n * 3) as u32;
            while cursor < ranges.len() && ranges[cursor].1 <= first {
                cursor += 1;
            }
            let class = match ranges.get(cursor) {
                Some(&(a, b, c)) if (a..b).contains(&first) => c,
                _ => 0,
            };
            if class >= self.open {
                continue;
            }
            let Some(v) = corners(m, tri) else { continue };
            let Some(p) = solid(&v) else { continue };
            let Some(surface) = building_surface(&v, p) else {
                continue;
            };
            self.classes[class].push(p, surface);
        }
    }

    fn add_terrain(&mut self, m: &Mesh) {
        self.terrain.points.reserve(m.indices.len());
        self.terrain.surfaces.reserve(m.indices.len() / 3);
        for tri in m.indices.chunks_exact(3) {
            let Some(v) = corners(m, tri) else { continue };
            if v[0].part == 7. || v[0].part >= 9.5 && !rock(v[0].part) {
                continue;
            }
            let Some(p) = solid(&v) else { continue };
            // Seabed below every water level never occludes or reflects.
            if p.iter().all(|q| q.y < -9.) {
                continue;
            }
            self.terrain.push(p, terrain_surface(&v, p));
        }
    }

    fn buildings(&self) -> usize {
        self.classes.iter().map(Store::len).sum()
    }

    /// Drops whole detail classes, finest first, until under `cap`.
    fn fit(&mut self, cap: usize) {
        let reserve = if self.terrain.len() > 0 {
            self.terrain.len()
        } else {
            TERRAIN_RESERVE
        };
        while self.open > 1 && self.buildings() + reserve > cap {
            self.open -= 1;
            self.classes[self.open].clear();
        }
    }

    /// Streams everything into shared Metal buffers (no intermediate CPU
    /// concatenation) and builds the hardware structure. Blocks; call from a
    /// worker. Errors are final: the caller renders without ray tracing.
    pub fn finish(mut self, d: &metal::DeviceRef, q: &metal::CommandQueueRef) -> Result<Trace, String> {
        super::ray::support(d)?;
        self.fit(device_cap(d));
        let total = self.buildings() + self.terrain.len();
        if total == 0 {
            return Err("trace: no static triangles".into());
        }
        if total > u32::MAX as usize {
            return Err(format!("trace: {total} triangles exceed Metal limits"));
        }
        let points = shared(d, (total * 36) as u64)?;
        let surfaces = shared(d, (total * 16) as u64)?;
        let (mut tp, mut ts) = (0usize, 0usize);
        let stores = self.classes.iter_mut().chain(std::iter::once(&mut self.terrain));
        for store in stores {
            unsafe {
                let src: &[u8] = bytemuck::cast_slice(&store.points);
                std::ptr::copy_nonoverlapping(src.as_ptr(), (points.contents() as *mut u8).add(tp), src.len());
                tp += src.len();
                let src: &[u8] = bytemuck::cast_slice(&store.surfaces);
                std::ptr::copy_nonoverlapping(src.as_ptr(), (surfaces.contents() as *mut u8).add(ts), src.len());
                ts += src.len();
            }
            store.clear();
        }
        debug_assert_eq!((tp, ts), (total * 36, total * 16));
        let rays = Rays::build_buffer(d, q, points, total)?;
        Ok(Trace { rays, surfaces, triangles: total })
    }
}

fn shared(d: &DeviceRef, bytes: u64) -> Result<Buffer, String> {
    unsafe {
        let raw: *mut Object = msg_send![d, newBufferWithLength:bytes options:MTLResourceOptions::StorageModeShared.bits()];
        if raw.is_null() {
            Err(format!("trace: allocation of {bytes} bytes failed"))
        } else {
            Ok(Buffer::from_ptr(raw.cast()))
        }
    }
}

/// Triangle budget from the device's recommended working set (about a fifth
/// of it for the static trace set), never above the compile-time cap.
fn device_cap(d: &DeviceRef) -> usize {
    let obj = d as *const DeviceRef as *mut Object;
    let responds: BOOL = unsafe { msg_send![obj, respondsToSelector: sel!(recommendedMaxWorkingSetSize)] };
    if responds == NO {
        return CAP / 2;
    }
    let set: u64 = unsafe { msg_send![obj, recommendedMaxWorkingSetSize] };
    if set == 0 {
        return CAP / 2;
    }
    ((set / 5 / BYTES_PER_TRIANGLE) as usize).clamp(TERRAIN_RESERVE + 500_000, CAP)
}

fn class_of(reach: f32) -> usize {
    if !reach.is_finite() {
        0
    } else if reach > 7500. {
        1
    } else if reach > 3750. {
        2
    } else {
        3
    }
}

fn corners(m: &Mesh, tri: &[u32]) -> Option<[Vertex; 3]> {
    let get = |i: u32| m.vertices.get(i as usize).copied();
    Some([get(tri[0])?, get(tri[1])?, get(tri[2])?])
}

/// Finite, non-degenerate positions.
fn solid(v: &[Vertex; 3]) -> Option<[Vec3; 3]> {
    let p = v.map(|a| Vec3::from(a.p));
    if !p.iter().all(|q| q.is_finite()) {
        return None;
    }
    let area2 = (p[1] - p[0]).cross(p[2] - p[0]).length_squared();
    (area2 > 1e-6).then_some(p)
}

/// Ridge/cliff landmarks that shade like terrain.
fn rock(part: f32) -> bool {
    part == 86. || part == 89.
}

fn building_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> Option<[f32; 4]> {
    let part = v[0].part;
    if rock(part) {
        return Some(terrain_surface(v, p));
    }
    // Kovik district faces: paint = squared sRGB (linear), w = material id.
    // Cluster restores detail tags 3.51..3.53 to 3.5; accept both.
    let district = (3.495..3.535).contains(&part);
    let architecture = matches!(part, 1. | 3. | 8. | 9. | 85. | 90.);
    if !district && !architecture {
        // 0 ground, 2 trees, 4 lamps, 5–7 water/animated, 10–84/87/88
        // animated or emissive props, 91+ hidden in optics passes.
        return None;
    }
    let k = v[0].paint[3];
    if district {
        // Roads/paths (UV ribbons), water/pools, emissive lamp heads,
        // apron/plaza paving.
        let road = (23.5..28.5).contains(&k);
        let water = k == 31. || k == 51. || k == 52.;
        if road || water || k == 47. || k == 46. {
            return None;
        }
    }
    if part == 90. && k == 4. {
        return None;
    }
    let mut c = Vec3::ZERO;
    for a in v {
        c += Vec3::new(a.paint[0], a.paint[1], a.paint[2]);
    }
    let c = (c / 3.).clamp(Vec3::ZERO, Vec3::ONE);
    if !c.is_finite() {
        return None;
    }
    Some([c.x, c.y, c.z, 1.])
}

fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Noise-free mean of Dev's `ridge_color` + snow + beach blend.
fn terrain_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    let centre = (p[0] + p[1] + p[2]) / 3.;
    let mut n = v.iter().map(|a| Vec3::from(a.n)).sum::<Vec3>().normalize_or_zero();
    if n == Vec3::ZERO || !n.is_finite() {
        n = (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero();
    }
    let up = n.y.abs();
    let rock = smoothstep(0.166, 0.51, 1. - up + 0.08);
    // Mean grass/forest mix; tree clumps thin out above 700–1120 m.
    let grass = Vec3::new(0.046, 0.088, 0.042) * (0.78 + 0.17 * smoothstep(700., 1120., centre.y));
    let crag = Vec3::new(0.105, 0.098, 0.088);
    let mut c = grass.lerp(crag, rock);
    // SNOW_START = 1340 m, full by SNOW_BASE 1600 m; snow holds on gentle slopes.
    let snow = smoothstep(1340., 1600., centre.y) * smoothstep(0.35, 0.75, up);
    c = c.lerp(Vec3::new(0.72, 0.75, 0.80), snow);
    c = Vec3::new(0.50, 0.376, 0.198).lerp(c, smoothstep(0.55, 5.8, centre.y));
    [c.x, c.y, c.z, 0.]
}
