/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/02/R2/G2/tmp/replay_trace.rs:

//! Static occluder / reflector set for native Metal ray tracing.
//!
//! Keep architecture and relief in separate Metal acceleration structures.
//! The height survey can reflect mountains without casting the coarse mesh's
//! shadow over the detailed ground beneath it. Buildings carry linear RGB
//! and an exactly representable normal/material key at buffer 3. Coral
//! preserves its own colour and uses -1. Independent aircraft models are
//! queried in model space, including the moving tails and landing gear.
//!
//! Excluded: water, roads/paving ribbons (their paint is UV data), emissive
//! lamps, animated/dynamic parts, trees, degenerate and non-finite faces.
//! There is no software intersection fallback: every failure is an `Err`.

#[path = "gb219.rs"]
mod g2;
#[path = "g2_generation.rs"]
mod g2_generation;

use super::ray::Rays;
use super::render::shared;
use crate::world::{Mesh, Vertex};
use glam::Vec3;
use metal::{Buffer, DeviceRef, RenderCommandEncoderRef};
use objc::runtime::{Object, BOOL, NO};
use objc::{msg_send, sel, sel_impl};

/// Fragment buffer index of the per-triangle `float4` surface table.
const SURFACE_INDEX: u64 = 3;
/// These limits apply to reflection / shadow geometry only. Rasterization
/// always draws the same detailed buildings and near terrain on both targets.
const MOBILE_CAP: usize = 5_800_000;
const DESKTOP_CAP: usize = 10_000_000;
/// Detail classes, coarse first: always-visible shells, then Kovik detail
/// tags 3 (10 km reach), 2 (5 km), 1 (2.5 km, finest). Finest goes first
/// when over budget.
// On constrained devices insert a separate priority tier between the
// 10 km shells and ordinary 5 km detail. Never split a tier at a page edge.
const CLASSES: usize = 5 + cfg!(all(test, target_os = "macos")) as usize;

#[cfg(all(test, target_os = "macos"))]
fn fine_tier(class: usize, tier: usize, v: &Vertex) -> usize {
    if class == 3 && v.part == 3.5 && matches!(v.paint[3], 6. | 14. | 43.) {
        3
    } else {
        tier + usize::from(tier >= 3)
    }
}

fn trace_tier(class: usize, cap: usize, v: &Vertex) -> usize {
    if class < 2 || cap >= 7_500_000 {
        return class;
    }
    // Survey roof membranes, masonry and timber cladding carry the
    // residential silhouette. Preserve both sides of the timber grain.
    if class == 2
        && (3.495..3.535).contains(&v.part)
        && matches!(v.paint[3], 6. | 35. | 39. | 43. | 44.)
    {
        return 2;
    }
    class + 1
}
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
    terrain: Vec<[f32; 3]>,
    indices: Vec<u32>,
    /// Number of building classes still accepted (finest dropped first).
    open: usize,
    cap: usize,
}

impl TraceBuilder {
    pub fn new(d: &DeviceRef) -> Self {
        Self {
            classes: Default::default(),
            terrain: Vec::new(),
            indices: Vec::new(),
            open: CLASSES,
            cap: device_cap(d),
        }
    }
}

pub(super) struct Trace {
    g2_generation: u32,
    rays: Rays,
    terrain: Rays,
    surfaces: Buffer,
    // JET03: one Vehicle BLAS per loaded airframe type (Arc07 at 0, Arc49
    // at 1 when present) plus the quadcopter. Selected per bind, no global.
    jets: Vec<Vehicle>,
    drone: Vehicle,
}

struct Vehicle {
    rays: Rays,
    paint: Buffer,
}
impl Vehicle {
    fn new(
        d: &DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        m: &Mesh,
    ) -> Result<Self, String> {
        let mut store = Store::default();
        // Per-rigid-part bounds are in the same unshifted frame as the
        // inverse-animated rays. Never approximate accepted intersections.
        let mut lo = [Vec3::splat(f32::INFINITY); 9];
        let mut hi = [-lo[0]; 9];
        for tri in m.indices.chunks_exact(3) {
            let Some(v) = corners(m, tri) else {
                continue;
            };
            let Some(p) = solid(&v) else {
                continue;
            };
            let part = v[0].part as usize;
            let group = match part {
                15 => 1 + usize::from(p[0].x > 0.),
                0..=2 | 9 | 14 | 20 => 0,
                3..=8 => part,
                _ => continue,
            };
            // Bound each local query to the enclosing sphere. Separating
            // rigid groups by 64 m keeps all nine in a single Metal BLAS.
            for pt in p {
                lo[group] = lo[group].min(pt);
                hi[group] = hi[group].max(pt);
            }
            let shift = Vec3::X * (group as f32 * 64.);
            let rgb = if part == 2 {
                Vec3::new(0.034, 0.096, 0.155)
            } else {
                (v.iter().map(|v| Vec3::from_slice(&v.paint)).sum::<Vec3>() / 3.)
                    .max(Vec3::ZERO)
                    .powf(1.78)
            };
            let face = (p[1] - p[0]).cross(p[2] - p[0]);
            store.push(
                p.map(|a| a + shift),
                rgb.extend(encode_face(face, 0.)).to_array(),
            );
        }
        let rays = Rays::build(d, q, gate, &store.points)?;
        // Store a fixed 18-word prefix before the material table. Pad for
        // the packed transform, interpolation and near-parallel directions.
        for i in 0..9 {
            let valid = lo[i].is_finite();
            let pad = Vec3::splat(0.08);
            store.surfaces.push(
                (if valid { lo[i] - pad } else { Vec3::ZERO })
                    .extend(valid as u8 as f32)
                    .to_array(),
            );
            store.surfaces.push(
                (if valid { hi[i] + pad } else { Vec3::ZERO })
                    .extend(0.)
                    .to_array(),
            );
        }
        store.surfaces.rotate_right(18);
        let paint = super::render::buffer(d, bytemuck::cast_slice(&store.surfaces))
            .ok_or("vehicle material allocation")?;
        Ok(Self { rays, paint })
    }
}

impl Trace {
    // Caller retains this Trace (including slots 2/3) until completion.
    pub(super) fn g2_replay_sizes(&self, count: u32) -> Option<[u32; 4]> {
        if self.g2_generation == 0 || count == 0 {
            return None;
        }
        Some([
            self.rays.triangles() as u32,
            self.surfaces.length() as u32,
            self.g2_generation,
            count,
        ])
    }

    /// Arc07 (or the only loaded type) when Arc49 is absent.
    fn vehicle(&self, quad: bool, arc49: bool) -> &Vehicle {
        if quad {
            &self.drone
        } else {
            self.jets.get(usize::from(arc49)).unwrap_or(&self.jets[0])
        }
    }
    /// Legacy entry: the first airframe given to `finish`/`finish_fleet`.
    #[allow(dead_code)] // JET03 legacy callers
    pub fn bind(&self, enc: &RenderCommandEncoderRef, quad: bool) {
        self.bind_for(enc, quad, false)
    }
    pub fn bind_for(&self, enc: &RenderCommandEncoderRef, quad: bool, arc49: bool) {
        self.rays.bind(enc, 2);
        enc.set_fragment_buffer(SURFACE_INDEX, Some(&self.surfaces), 0);
        self.terrain.bind(enc, 5);
        let plane = self.vehicle(quad, arc49);
        plane.rays.bind(enc, 6);
        enc.set_fragment_buffer(7, Some(&plane.paint), 0);
    }
    pub fn triangles(&self) -> usize {
        self.rays.triangles() + self.terrain.triangles()
    }
    #[allow(dead_code)] // JET03 legacy callers
    pub fn sizes(&self, block_count: usize, quad: bool) -> [u32; 3] {
        self.sizes_for(block_count, quad, false)
    }
    /// Must use the same (quad, arc49) as the paired `bind_for`.
    pub fn sizes_for(&self, block_count: usize, quad: bool, arc49: bool) -> [u32; 3] {
        [
            block_count,
            self.rays.triangles(),
            self.vehicle(quad, arc49).rays.triangles() + 18,
        ]
        .map(|n| n as u32 * 16)
    }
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
            self.fit(self.cap);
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
        #[cfg(all(test, target_os = "macos"))]
        let extra = self.cap == MOBILE_CAP && std::env::var_os("SKYARC_FINE_CASTERS").is_some();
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
            let tier = trace_tier(class, self.cap, &v[0]);
            #[cfg(all(test, target_os = "macos"))]
            let tier = if extra {
                fine_tier(class, tier, &v[0])
            } else {
                tier
            };
            let class = tier;
            if class >= self.open {
                continue;
            }
            let Some(p) = solid(&v) else { continue };
            let Some(surface) = building_surface(&v, p) else {
                continue;
            };
            self.classes[class].push(p, surface);
        }
    }

    // Project the exact hardware blockers onto the receiving cells for
    // each sun. Additional classes removed later by the memory budget
    // can only make the upper bounds more conservative.
    pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {
        use crate::period::TimeOfDay;
        const N: i32 = 768;
        const CELL: f32 = 64.;
        let idx = |x: i32, z: i32| (x + z * N) as usize;
        let cell = |x: f32| ((x + 24576.) / CELL).floor() as i32;
        let mut tops = vec![f32::NEG_INFINITY; (N * N) as usize];
        for store in &self.classes {
            for t in store.points.chunks_exact(3) {
                let [a, b, c] = [Vec3::from(t[0]), Vec3::from(t[1]), Vec3::from(t[2])];
                let lo = a.min(b).min(c) - Vec3::splat(0.125);
                let hi = a.max(b).max(c) + Vec3::splat(0.125);
                for z in cell(lo.z).max(0)..=cell(hi.z).min(N - 1) {
                    for x in cell(lo.x).max(0)..=cell(hi.x).min(N - 1) {
                        let h = &mut tops[idx(x, z)];
                        *h = h.max(hi.y);
                    }
                }
            }
        }
        let project = |sun: Vec3| {
            let mut bounds = vec![0u16; tops.len()];
            for (i, top) in tops.iter().copied().enumerate() {
                if top <= -8. {
                    continue;
                }
                // Nearest sample on [0,1150] is within 32 m, and rounding
                // the horizontal offset moves it by at most another 32 m.
                for step in 0..=18 {
                    let offset = sun * (step as f32);
                    let h = top + 8. - sun.y * ((step as f32 - 0.5) * CELL).max(0.);
                    if h <= 0. {
                        break;
                    }
                    let h = h.ceil().min(4095.) as u16;
                    let x = i as i32 % N - offset.x.round() as i32;
                    let z = i as i32 / N - offset.z.round() as i32;
                    for j in (z - 1).max(0)..=(z + 1).min(N - 1) {
                        for k in (x - 1).max(0)..=(x + 1).min(N - 1) {
                            let b = &mut bounds[idx(k, j)];
                            *b = (*b).max(h);
                        }
                    }
                }
            }
            bounds
        };
        let day = project(TimeOfDay::Day.sun());
        let dusk = project(TimeOfDay::Dusk.sun());
        // The former third corridor is obsolete. Keep the low 12-bit
        // source field intact for the generic grid and the two live bounds in z.
        for (i, block) in blocks.iter_mut().take(tops.len()).enumerate() {
            let x = i as i32 % N;
            let z = i as i32 / N;
            // The reflection grid omits some real blockers. Its w cannot
            // tighten a bound derived from the hardware triangle stream.
            // Near the map boundary an off-grid caster may be within reach.
            let guard = x.min(z).min(N - 1 - x).min(N - 1 - z) < 20;
            let cap = |h: u16| if guard { 4095 } else { u32::from(h) };
            block[2] = (cap(day[i]) | (cap(dusk[i]) << 12)) as f32;
            debug_assert!((0.0..=4095.).contains(&block[3]) && block[3].fract() == 0.);
        }
    }

    fn add_terrain(&mut self, m: &Mesh) {
        let first = if self.cap < 7_500_000 {
            // Retain the actual surveyed heights, full detail on islands,
            // and the western extension (indices after m.cut).
            self.mobile_relief(crate::world::lighting::heights());
            m.cut as usize
        } else {
            self.indices.reserve(m.indices.len());
            0
        };
        for tri in m.indices[first..].chunks_exact(3) {
            let Some(v) = corners(m, tri) else { continue };
            if v[0].part == 7. || v[0].part >= 9.5 && !rock(v[0].part) {
                continue;
            }
            let Some(p) = solid(&v) else { continue };
            // Seabed below every water level never occludes or reflects.
            if p.iter().all(|q| q.y < -9.) {
                continue;
            }
            if rock(v[0].part) {
                self.classes[0].push(p, rock_surface(&v, p));
            } else if self.cap >= 7_500_000 {
                self.indices.extend_from_slice(tri);
            } else {
                self.terrain.extend(p.map(|a| a.to_array()));
            }
        }
    }

    // Spend mobile reflection triangles along the coast and in the
    // playable city/fjord. A coarse cell on the far side of a 2:1 seam
    // shares its midpoint with the fine cells so no bright slit appears.
    fn mobile_relief(&mut self, h: &[f32]) {
        use crate::world::{NODES, SPAN};
        const W: usize = (NODES - 1) / 4;
        let point = |x: usize, z: usize| {
            [
                x as f32 * 16. - SPAN,
                h[z * NODES + x],
                z as f32 * 16. - SPAN,
            ]
        };
        let mut fine = vec![false; W * W];
        for z in 0..W {
            for x in 0..W {
                let dx = x as f32 * 64. + 32. - SPAN;
                let dz = z as f32 * 64. + 32. - SPAN;
                let mut min = f32::INFINITY;
                let mut max = f32::NEG_INFINITY;
                for j in 0..=2 {
                    for i in 0..=2 {
                        let y = h[(4 * z + 2 * j) * NODES + 4 * x + 2 * i];
                        min = min.min(y);
                        max = max.max(y);
                    }
                }
                fine[z * W + x] = dx * dx + dz * dz < 10240. * 10240. || (min < 3. && max >= -9.);
            }
        }
        let mut push = |a: [f32; 3], b: [f32; 3], c: [f32; 3]| {
            if a[1].max(b[1]).max(c[1]) >= -9. {
                self.terrain.extend([a, b, c]);
            }
        };
        for z in 0..W {
            for x in 0..W {
                let (u, v) = (x * 4, z * 4);
                let k = z * W + x;
                if fine[k] {
                    for (a, b) in [(u, v), (u + 2, v), (u, v + 2), (u + 2, v + 2)] {
                        let (l, r) = (point(a, b + 2), point(a + 2, b));
                        push(point(a, b), l, r);
                        push(r, l, point(a + 2, b + 2));
                    }
                } else {
                    let split = [
                        x > 0 && fine[k - 1],
                        z + 1 < W && fine[k + W],
                        x + 1 < W && fine[k + 1],
                        z > 0 && fine[k - W],
                    ];
                    let corner = [
                        point(u, v),
                        point(u, v + 4),
                        point(u + 4, v + 4),
                        point(u + 4, v),
                    ];
                    let [a, b, c, d] = corner;
                    if !split.contains(&true) {
                        push(a, b, d);
                        push(d, b, c);
                        continue;
                    }
                    let mid = [
                        point(u, v + 2),
                        point(u + 2, v + 4),
                        point(u + 4, v + 2),
                        point(u + 2, v),
                    ];
                    let centre = point(u + 2, v + 2);
                    for i in 0..4 {
                        let (p, q) = (corner[i], corner[(i + 1) % 4]);
                        if split[i] {
                            push(p, mid[i], centre);
                            push(mid[i], q, centre);
                        } else {
                            push(p, q, centre);
                        }
                    }
                }
            }
        }
    }
    fn buildings(&self) -> usize {
        self.classes.iter().map(Store::len).sum()
    }

    /// Drops whole detail classes, finest first, until under `cap`.
    fn fit(&mut self, cap: usize) {
        let reserve = if !self.terrain.is_empty() || !self.indices.is_empty() {
            (self.terrain.len() + self.indices.len()) / 3
        } else {
            if self.cap < 7_500_000 {
                2_000_000
            } else {
                3_920_000
            }
        };
        while self.open > 1 && self.buildings() + reserve > cap {
            self.open -= 1;
            self.classes[self.open].clear();
        }
    }

    /// Streams everything into shared Metal buffers (no intermediate CPU
    /// concatenation) and builds the hardware structure. Blocks; call from a
    /// worker. Errors are final: the caller renders without ray tracing.
    #[allow(dead_code)] // JET03 legacy callers
    pub fn finish(
        self,
        d: &metal::DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        survey: &metal::BufferRef,
        proxy: &Mesh,
        drone: &Mesh,
    ) -> Result<Trace, String> {
        self.finish_fleet(d, q, gate, survey, std::slice::from_ref(proxy), drone)
    }
    /// `proxies[i]` is the ray proxy of airframe type i (0 = Arc07,
    /// 1 = Arc49), in the same order the scene's raster fleet uses.
    pub fn finish_fleet(
        mut self,
        d: &metal::DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        survey: &metal::BufferRef,
        proxies: &[Mesh],
        drone: &Mesh,
    ) -> Result<Trace, String> {
        if proxies.is_empty() {
            return Err("trace: no airframe proxy".into());
        }
        super::ray::support(d)?;
        self.fit(self.cap);
        let count = (self.terrain.len() + self.indices.len()) / 3;
        let total = self.buildings();
        if count + total > self.cap {
            return Err(format!(
                "mandatory RT geometry {} exceeds budget {}",
                count + total,
                self.cap
            ));
        }
        let levels = self.classes.each_ref().map(Store::len);
        if total == 0 {
            return Err("trace: no static triangles".into());
        }
        if total > (1 << 24) {
            return Err(format!("trace: {total} triangles exceed Metal limits"));
        }
        // Build the largest AS before any other structures are resident.
        // Each input class is consumed in the original primitive order.
        let points = concatenate(
            d,
            total * 3,
            self.classes
                .each_mut()
                .map(|v| std::mem::take(&mut v.points)),
            &[],
        )?;
        let g2_generation = g2_generation::next("replay");
        let marks = if g2_generation != 0 && points.length() == (total * 36) as u64 {
            // SAFETY: concatenate initialized exactly 3 * total packed
            // float3s before the first GPU read of this Shared allocation.
            let soup = unsafe {
                std::slice::from_raw_parts(points.contents().cast::<[f32; 3]>(), total * 3)
            };
            g2::build(soup, total, g2_generation)
        } else {
            None
        };
        if g2_generation != 0 && marks.is_none() {
            eprintln!("G2 fallback: no proof for generation {g2_generation}");
        }
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(
            d,
            total,
            self.classes.map(|v| v.surfaces),
            marks.as_deref().unwrap_or_default(),
        )?;
        drop(marks);
        let terrain = if self.cap >= 7_500_000 {
            Rays::survey(d, q, gate, survey, &self.indices)?
        } else {
            let positions = super::render::buffer(d, bytemuck::cast_slice(&self.terrain))
                .ok_or("relief buffer allocation")?;
            drop(self.terrain);
            Rays::build_buffer(d, q, gate, positions, count)?
        };
        eprintln!(
            "A1 RT detail levels {:?} · relief {} · target {}",
            levels,
            terrain.triangles(),
            self.cap
        );
        let jets = proxies
            .iter()
            .map(|proxy| Vehicle::new(d, q, gate, proxy))
            .collect::<Result<Vec<_>, _>>()?;
        let drone = Vehicle::new(d, q, gate, drone)?;
        Ok(Trace {
            g2_generation,
            rays,
            terrain,
            surfaces,
            jets,
            drone,
        })
    }
}

fn concatenate<T: bytemuck::Pod>(
    d: &DeviceRef,
    count: usize,
    chunks: [Vec<T>; CLASSES],
    tail: &[u32],
) -> Result<Buffer, String> {
    let bytes = count
        .checked_mul(std::mem::size_of::<T>())
        .ok_or("ray: allocation overflow")?;
    let extra: &[u8] = bytemuck::cast_slice(tail);
    let (out, append) = if extra.is_empty() {
        (shared(d, bytes as u64)?, false)
    } else {
        match bytes
            .checked_add(extra.len())
            .and_then(|n| shared(d, n as u64).ok())
        {
            Some(buffer) => (buffer, true),
            None => {
                eprintln!("G2 fallback: optional surface extension unavailable");
                (shared(d, bytes as u64)?, false)
            }
        }
    };
    let mut offset = 0;
    for chunk in chunks {
        let src: &[u8] = bytemuck::cast_slice(&chunk);
        assert!(src.len() <= bytes - offset);
        // SAFETY: the new Shared allocation has no GPU users. The checked
        // range belongs to this chunk only, and the sources are distinct.
        unsafe {
            std::ptr::copy_nonoverlapping(
                src.as_ptr(),
                out.contents().cast::<u8>().add(offset),
                src.len(),
            );
        }
        offset += src.len();
    }
    assert_eq!(offset, bytes);
    if append {
        // SAFETY: append is set only for the checked extended allocation.
        // No existing material byte is overwritten or moved.
        unsafe {
            std::ptr::copy_nonoverlapping(
                extra.as_ptr(),
                out.contents().cast::<u8>().add(bytes),
                extra.len(),
            );
        }
    }
    Ok(out)
}

/// Triangle budget from the device's recommended working set (about a fifth
/// of it for the static trace set), never above the compile-time cap.
fn device_cap(d: &DeviceRef) -> usize {
    let cap = if super::mobile_profile() {
        MOBILE_CAP
    } else {
        DESKTOP_CAP
    };
    let obj = d as *const DeviceRef as *mut Object;
    let responds: BOOL =
        unsafe { msg_send![obj, respondsToSelector: sel!(recommendedMaxWorkingSetSize)] };
    if responds == NO {
        return cap;
    }
    let set: u64 = unsafe { msg_send![obj, recommendedMaxWorkingSetSize] };
    if set == 0 {
        return cap;
    }
    ((set / 5 / BYTES_PER_TRIANGLE) as usize).clamp(MOBILE_CAP, cap)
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
    (area2 > 1e-10).then_some(p)
}

/// Ridge/cliff landmarks that shade like terrain.
fn rock(part: f32) -> bool {
    part == 86. || part == 89.
}

fn rock_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    if v[0].part == 89. {
        let [r, g, b, _] = v[0].paint;
        [r, g, b, -1.]
    } else {
        terrain_surface(v, p)
    }
}

// Octahedral 8+8 bit normal and eight material bits fit exactly into the
// integer precision of float32. Reserve zero for the elevation field.
fn encode_face(normal: Vec3, finish: f32) -> f32 {
    let v = normal / normal.abs().element_sum();
    let mut q = v.truncate();
    if v.z < 0. {
        q = glam::Vec2::new(
            (1. - v.y.abs()).copysign(v.x),
            (1. - v.x.abs()).copysign(v.y),
        );
    }
    let b = ((q + glam::Vec2::ONE) * 127.5).round().as_uvec2();
    let k = (finish.round().clamp(-1., 253.) as i32 + 2) as u32;
    (b.x | (b.y << 8) | (k << 16)) as f32
}

fn building_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> Option<[f32; 4]> {
    let part = v[0].part;
    if rock(part) {
        return Some(rock_surface(v, p));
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
    let face = (p[1] - p[0]).cross(p[2] - p[0]);
    Some([
        c.x,
        c.y,
        c.z,
        encode_face(face, if district { k } else { -1. }),
    ])
}

fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Noise-free mean of Dev's `ridge_color` + snow + beach blend.
fn terrain_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    let centre = (p[0] + p[1] + p[2]) / 3.;
    let mut n = v
        .iter()
        .map(|a| Vec3::from(a.n))
        .sum::<Vec3>()
        .normalize_or_zero();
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

#[test]
fn octahedral_normals_preserve_plane_and_finish() {
    use glam::Vec2;
    for face in [
        Vec3::X,
        Vec3::NEG_X,
        Vec3::Y,
        Vec3::NEG_Y,
        Vec3::Z,
        Vec3::NEG_Z,
        Vec3::new(-0.6, 0.7, -0.4).normalize(),
    ] {
        for finish in [-1, 0, 1, 3, 32, 89, 253] {
            let packed = encode_face(face, finish as f32) as u32;
            assert_eq!((packed >> 16) as i32 - 2, finish);
            let (x, y) = ((packed & 255) as f32, (packed >> 8 & 255) as f32);
            let q = Vec2::new(x, y) * (2. / 255.) - Vec2::ONE;
            let mut n = q.extend(1. - q.abs().element_sum());
            if n.z < 0. {
                n.x = (1. - q.y.abs()).copysign(q.x);
                n.y = (1. - q.x.abs()).copysign(q.y);
            }
            assert!(n.normalize().dot(face) > 0.9998);
        }
    }
}

#[test]
fn sun_corridors_cover_real_hits_even_without_reflection_shells() {
    let mut b = TraceBuilder {
        classes: Default::default(),
        terrain: vec![],
        indices: vec![],
        open: CLASSES,
        cap: MOBILE_CAP,
    };
    use crate::period::TimeOfDay;
    let target = Vec3::new(127.95, 183., -3200.03);
    b.classes[1].push([target, target + Vec3::X, target + Vec3::Z], [0.; 4]);
    let mut headers = vec![[0., 0., 0., 0.]; 768 * 768];
    b.sun_bounds(&mut headers);
    for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
        let sun = time.sun();
        for n in 0..=11500 {
            let p = target - sun * (n as f32 * 0.1);
            let cell = |v: f32| ((v + 24576.) / 64.) as usize;
            let h = headers[cell(p.x) + 768 * cell(p.z)];
            let packed = h[3] as u32;
            let separate = h[2] as u32;
            let ceiling = match time {
                TimeOfDay::Day => separate & 4095,
                TimeOfDay::Dusk => separate >> 12,
                _ => packed >> 12,
            };
            assert_eq!(packed, 0);
            if p.y >= -8. {
                assert!(p.y < ceiling as f32 - 8.);
            }
        }
    }
    assert_eq!(headers[0][2] as u32, 0xff_ffff);
    assert_eq!(headers[384 * 768 + 384][2], 0.);
    assert!(headers.iter().all(|h| h[3] == 0.));
}

#[test]
fn mobile_shells_survive_later_pages_and_keep_surface_order() {
    use crate::world::Tile;
    let mut page = Mesh::default();
    for k in [0., 33., 43., 6., 35., 39., 44., 31., 46.] {
        for p in [Vec3::ZERO, Vec3::X, Vec3::Y] {
            page.indices.push(page.vertices.len() as u32);
            page.vertices.push(Vertex {
                p: (p + k * Vec3::Z).to_array(),
                part: 3.5,
                paint: [0.3, 0.4, 0.5, k],
                n: Vec3::Z.to_array(),
            });
        }
    }
    page.scenery.push(Tile {
        center: Vec3::ZERO,
        radius: 100.,
        reach: 5000.,
        id: 0,
        far: 0..page.indices.len() as u32,
    });
    let mut b = TraceBuilder {
        classes: Default::default(),
        terrain: vec![],
        indices: vec![],
        open: CLASSES,
        cap: MOBILE_CAP,
    };
    b.add(&page, false);
    assert_eq!(b.classes[2].len(), 5);
    assert_eq!(b.classes[3].len(), 2);
    b.fit(2_000_005);
    b.add(&page, false);
    assert_eq!(b.buildings(), 10);
    for (p, s) in b.classes[2]
        .points
        .chunks_exact(3)
        .zip(&b.classes[2].surfaces)
    {
        assert_eq!(p[0][2] as u32 + 2, (s[3] as u32) >> 16);
    }
    b.fit(2_000_009);
    assert_eq!(b.buildings(), 0);
    let v = &page.vertices[6];
    assert_eq!(trace_tier(2, DESKTOP_CAP, v), 2);
    assert_eq!(trace_tier(2, DESKTOP_CAP, &page.vertices[0]), 2);
    assert_eq!(trace_tier(3, MOBILE_CAP, v), 4);
    assert_eq!(trace_tier(1, MOBILE_CAP, v), 1);
}
/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/02/R2/G2/tmp/sve_trace.rs:

//! Static occluder / reflector set for native Metal ray tracing.
//!
//! Keep architecture and relief in separate Metal acceleration structures.
//! The height survey can reflect mountains without casting the coarse mesh's
//! shadow over the detailed ground beneath it. Buildings carry linear RGB
//! and an exactly representable normal/material key at buffer 3. Coral
//! preserves its own colour and uses -1. Independent aircraft models are
//! queried in model space, including the moving tails and landing gear.
//!
//! Excluded: water, roads/paving ribbons (their paint is UV data), emissive
//! lamps, animated/dynamic parts, trees, degenerate and non-finite faces.
//! There is no software intersection fallback: every failure is an `Err`.

#[path = "sve219.rs"]
mod g2;
#[path = "g2_generation.rs"]
mod g2_generation;

use super::ray::Rays;
use super::render::shared;
use crate::world::{Mesh, Vertex};
use glam::Vec3;
use metal::{Buffer, DeviceRef, RenderCommandEncoderRef};
use objc::runtime::{Object, BOOL, NO};
use objc::{msg_send, sel, sel_impl};

/// Fragment buffer index of the per-triangle `float4` surface table.
const SURFACE_INDEX: u64 = 3;
/// These limits apply to reflection / shadow geometry only. Rasterization
/// always draws the same detailed buildings and near terrain on both targets.
const MOBILE_CAP: usize = 5_800_000;
const DESKTOP_CAP: usize = 10_000_000;
/// Detail classes, coarse first: always-visible shells, then Kovik detail
/// tags 3 (10 km reach), 2 (5 km), 1 (2.5 km, finest). Finest goes first
/// when over budget.
// On constrained devices insert a separate priority tier between the
// 10 km shells and ordinary 5 km detail. Never split a tier at a page edge.
const CLASSES: usize = 5 + cfg!(all(test, target_os = "macos")) as usize;

#[cfg(all(test, target_os = "macos"))]
fn fine_tier(class: usize, tier: usize, v: &Vertex) -> usize {
    if class == 3 && v.part == 3.5 && matches!(v.paint[3], 6. | 14. | 43.) {
        3
    } else {
        tier + usize::from(tier >= 3)
    }
}

fn trace_tier(class: usize, cap: usize, v: &Vertex) -> usize {
    if class < 2 || cap >= 7_500_000 {
        return class;
    }
    // Survey roof membranes, masonry and timber cladding carry the
    // residential silhouette. Preserve both sides of the timber grain.
    if class == 2
        && (3.495..3.535).contains(&v.part)
        && matches!(v.paint[3], 6. | 35. | 39. | 43. | 44.)
    {
        return 2;
    }
    class + 1
}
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
    terrain: Vec<[f32; 3]>,
    indices: Vec<u32>,
    /// Number of building classes still accepted (finest dropped first).
    open: usize,
    cap: usize,
}

impl TraceBuilder {
    pub fn new(d: &DeviceRef) -> Self {
        Self {
            classes: Default::default(),
            terrain: Vec::new(),
            indices: Vec::new(),
            open: CLASSES,
            cap: device_cap(d),
        }
    }
}

pub(super) struct Trace {
    g2_generation: u32,
    rays: Rays,
    terrain: Rays,
    surfaces: Buffer,
    // JET03: one Vehicle BLAS per loaded airframe type (Arc07 at 0, Arc49
    // at 1 when present) plus the quadcopter. Selected per bind, no global.
    jets: Vec<Vehicle>,
    drone: Vehicle,
}

struct Vehicle {
    rays: Rays,
    paint: Buffer,
}
impl Vehicle {
    fn new(
        d: &DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        m: &Mesh,
    ) -> Result<Self, String> {
        let mut store = Store::default();
        // Per-rigid-part bounds are in the same unshifted frame as the
        // inverse-animated rays. Never approximate accepted intersections.
        let mut lo = [Vec3::splat(f32::INFINITY); 9];
        let mut hi = [-lo[0]; 9];
        for tri in m.indices.chunks_exact(3) {
            let Some(v) = corners(m, tri) else {
                continue;
            };
            let Some(p) = solid(&v) else {
                continue;
            };
            let part = v[0].part as usize;
            let group = match part {
                15 => 1 + usize::from(p[0].x > 0.),
                0..=2 | 9 | 14 | 20 => 0,
                3..=8 => part,
                _ => continue,
            };
            // Bound each local query to the enclosing sphere. Separating
            // rigid groups by 64 m keeps all nine in a single Metal BLAS.
            for pt in p {
                lo[group] = lo[group].min(pt);
                hi[group] = hi[group].max(pt);
            }
            let shift = Vec3::X * (group as f32 * 64.);
            let rgb = if part == 2 {
                Vec3::new(0.034, 0.096, 0.155)
            } else {
                (v.iter().map(|v| Vec3::from_slice(&v.paint)).sum::<Vec3>() / 3.)
                    .max(Vec3::ZERO)
                    .powf(1.78)
            };
            let face = (p[1] - p[0]).cross(p[2] - p[0]);
            store.push(
                p.map(|a| a + shift),
                rgb.extend(encode_face(face, 0.)).to_array(),
            );
        }
        let rays = Rays::build(d, q, gate, &store.points)?;
        // Store a fixed 18-word prefix before the material table. Pad for
        // the packed transform, interpolation and near-parallel directions.
        for i in 0..9 {
            let valid = lo[i].is_finite();
            let pad = Vec3::splat(0.08);
            store.surfaces.push(
                (if valid { lo[i] - pad } else { Vec3::ZERO })
                    .extend(valid as u8 as f32)
                    .to_array(),
            );
            store.surfaces.push(
                (if valid { hi[i] + pad } else { Vec3::ZERO })
                    .extend(0.)
                    .to_array(),
            );
        }
        store.surfaces.rotate_right(18);
        let paint = super::render::buffer(d, bytemuck::cast_slice(&store.surfaces))
            .ok_or("vehicle material allocation")?;
        Ok(Self { rays, paint })
    }
}

impl Trace {
    fn g2_bytes(&self) -> u32 {
        let n = self.rays.triangles();
        let original = n as u32 * 16;
        let bytes = self.surfaces.length() as usize;
        if self.g2_generation == 0 || bytes != 16 * (n + n.div_ceil(131072)) + 40 {
            return original;
        }
        // SAFETY: header is aligned and within the checked Shared allocation.
        // This Trace's material buffer is read-only after finish_fleet.
        let header = unsafe {
            std::slice::from_raw_parts(
                self.surfaces
                    .contents()
                    .cast::<u8>()
                    .add(bytes - 40)
                    .cast::<u32>(),
                8,
            )
        };
        g2::verified_size(bytes, header, n, self.g2_generation).unwrap_or(original)
    }

    /// Arc07 (or the only loaded type) when Arc49 is absent.
    fn vehicle(&self, quad: bool, arc49: bool) -> &Vehicle {
        if quad {
            &self.drone
        } else {
            self.jets.get(usize::from(arc49)).unwrap_or(&self.jets[0])
        }
    }
    /// Legacy entry: the first airframe given to `finish`/`finish_fleet`.
    #[allow(dead_code)] // JET03 legacy callers
    pub fn bind(&self, enc: &RenderCommandEncoderRef, quad: bool) {
        self.bind_for(enc, quad, false)
    }
    pub fn bind_for(&self, enc: &RenderCommandEncoderRef, quad: bool, arc49: bool) {
        self.rays.bind(enc, 2);
        enc.set_fragment_buffer(SURFACE_INDEX, Some(&self.surfaces), 0);
        self.terrain.bind(enc, 5);
        let plane = self.vehicle(quad, arc49);
        plane.rays.bind(enc, 6);
        enc.set_fragment_buffer(7, Some(&plane.paint), 0);
    }
    pub fn triangles(&self) -> usize {
        self.rays.triangles() + self.terrain.triangles()
    }
    #[allow(dead_code)] // JET03 legacy callers
    pub fn sizes(&self, block_count: usize, quad: bool) -> [u32; 3] {
        self.sizes_for(block_count, quad, false)
    }
    /// Must use the same (quad, arc49) as the paired `bind_for`.
    pub fn sizes_for(&self, block_count: usize, quad: bool, arc49: bool) -> [u32; 3] {
        [
            block_count as u32 * 16,
            self.g2_bytes(),
            (self.vehicle(quad, arc49).rays.triangles() + 18) as u32 * 16,
        ]
    }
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
            self.fit(self.cap);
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
        #[cfg(all(test, target_os = "macos"))]
        let extra = self.cap == MOBILE_CAP && std::env::var_os("SKYARC_FINE_CASTERS").is_some();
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
            let tier = trace_tier(class, self.cap, &v[0]);
            #[cfg(all(test, target_os = "macos"))]
            let tier = if extra {
                fine_tier(class, tier, &v[0])
            } else {
                tier
            };
            let class = tier;
            if class >= self.open {
                continue;
            }
            let Some(p) = solid(&v) else { continue };
            let Some(surface) = building_surface(&v, p) else {
                continue;
            };
            self.classes[class].push(p, surface);
        }
    }

    // Project the exact hardware blockers onto the receiving cells for
    // each sun. Additional classes removed later by the memory budget
    // can only make the upper bounds more conservative.
    pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {
        use crate::period::TimeOfDay;
        const N: i32 = 768;
        const CELL: f32 = 64.;
        let idx = |x: i32, z: i32| (x + z * N) as usize;
        let cell = |x: f32| ((x + 24576.) / CELL).floor() as i32;
        let mut tops = vec![f32::NEG_INFINITY; (N * N) as usize];
        for store in &self.classes {
            for t in store.points.chunks_exact(3) {
                let [a, b, c] = [Vec3::from(t[0]), Vec3::from(t[1]), Vec3::from(t[2])];
                let lo = a.min(b).min(c) - Vec3::splat(0.125);
                let hi = a.max(b).max(c) + Vec3::splat(0.125);
                for z in cell(lo.z).max(0)..=cell(hi.z).min(N - 1) {
                    for x in cell(lo.x).max(0)..=cell(hi.x).min(N - 1) {
                        let h = &mut tops[idx(x, z)];
                        *h = h.max(hi.y);
                    }
                }
            }
        }
        let project = |sun: Vec3| {
            let mut bounds = vec![0u16; tops.len()];
            for (i, top) in tops.iter().copied().enumerate() {
                if top <= -8. {
                    continue;
                }
                // Nearest sample on [0,1150] is within 32 m, and rounding
                // the horizontal offset moves it by at most another 32 m.
                for step in 0..=18 {
                    let offset = sun * (step as f32);
                    let h = top + 8. - sun.y * ((step as f32 - 0.5) * CELL).max(0.);
                    if h <= 0. {
                        break;
                    }
                    let h = h.ceil().min(4095.) as u16;
                    let x = i as i32 % N - offset.x.round() as i32;
                    let z = i as i32 / N - offset.z.round() as i32;
                    for j in (z - 1).max(0)..=(z + 1).min(N - 1) {
                        for k in (x - 1).max(0)..=(x + 1).min(N - 1) {
                            let b = &mut bounds[idx(k, j)];
                            *b = (*b).max(h);
                        }
                    }
                }
            }
            bounds
        };
        let day = project(TimeOfDay::Day.sun());
        let dusk = project(TimeOfDay::Dusk.sun());
        // The former third corridor is obsolete. Keep the low 12-bit
        // source field intact for the generic grid and the two live bounds in z.
        for (i, block) in blocks.iter_mut().take(tops.len()).enumerate() {
            let x = i as i32 % N;
            let z = i as i32 / N;
            // The reflection grid omits some real blockers. Its w cannot
            // tighten a bound derived from the hardware triangle stream.
            // Near the map boundary an off-grid caster may be within reach.
            let guard = x.min(z).min(N - 1 - x).min(N - 1 - z) < 20;
            let cap = |h: u16| if guard { 4095 } else { u32::from(h) };
            block[2] = (cap(day[i]) | (cap(dusk[i]) << 12)) as f32;
            debug_assert!((0.0..=4095.).contains(&block[3]) && block[3].fract() == 0.);
        }
    }

    fn add_terrain(&mut self, m: &Mesh) {
        let first = if self.cap < 7_500_000 {
            // Retain the actual surveyed heights, full detail on islands,
            // and the western extension (indices after m.cut).
            self.mobile_relief(crate::world::lighting::heights());
            m.cut as usize
        } else {
            self.indices.reserve(m.indices.len());
            0
        };
        for tri in m.indices[first..].chunks_exact(3) {
            let Some(v) = corners(m, tri) else { continue };
            if v[0].part == 7. || v[0].part >= 9.5 && !rock(v[0].part) {
                continue;
            }
            let Some(p) = solid(&v) else { continue };
            // Seabed below every water level never occludes or reflects.
            if p.iter().all(|q| q.y < -9.) {
                continue;
            }
            if rock(v[0].part) {
                self.classes[0].push(p, rock_surface(&v, p));
            } else if self.cap >= 7_500_000 {
                self.indices.extend_from_slice(tri);
            } else {
                self.terrain.extend(p.map(|a| a.to_array()));
            }
        }
    }

    // Spend mobile reflection triangles along the coast and in the
    // playable city/fjord. A coarse cell on the far side of a 2:1 seam
    // shares its midpoint with the fine cells so no bright slit appears.
    fn mobile_relief(&mut self, h: &[f32]) {
        use crate::world::{NODES, SPAN};
        const W: usize = (NODES - 1) / 4;
        let point = |x: usize, z: usize| {
            [
                x as f32 * 16. - SPAN,
                h[z * NODES + x],
                z as f32 * 16. - SPAN,
            ]
        };
        let mut fine = vec![false; W * W];
        for z in 0..W {
            for x in 0..W {
                let dx = x as f32 * 64. + 32. - SPAN;
                let dz = z as f32 * 64. + 32. - SPAN;
                let mut min = f32::INFINITY;
                let mut max = f32::NEG_INFINITY;
                for j in 0..=2 {
                    for i in 0..=2 {
                        let y = h[(4 * z + 2 * j) * NODES + 4 * x + 2 * i];
                        min = min.min(y);
                        max = max.max(y);
                    }
                }
                fine[z * W + x] = dx * dx + dz * dz < 10240. * 10240. || (min < 3. && max >= -9.);
            }
        }
        let mut push = |a: [f32; 3], b: [f32; 3], c: [f32; 3]| {
            if a[1].max(b[1]).max(c[1]) >= -9. {
                self.terrain.extend([a, b, c]);
            }
        };
        for z in 0..W {
            for x in 0..W {
                let (u, v) = (x * 4, z * 4);
                let k = z * W + x;
                if fine[k] {
                    for (a, b) in [(u, v), (u + 2, v), (u, v + 2), (u + 2, v + 2)] {
                        let (l, r) = (point(a, b + 2), point(a + 2, b));
                        push(point(a, b), l, r);
                        push(r, l, point(a + 2, b + 2));
                    }
                } else {
                    let split = [
                        x > 0 && fine[k - 1],
                        z + 1 < W && fine[k + W],
                        x + 1 < W && fine[k + 1],
                        z > 0 && fine[k - W],
                    ];
                    let corner = [
                        point(u, v),
                        point(u, v + 4),
                        point(u + 4, v + 4),
                        point(u + 4, v),
                    ];
                    let [a, b, c, d] = corner;
                    if !split.contains(&true) {
                        push(a, b, d);
                        push(d, b, c);
                        continue;
                    }
                    let mid = [
                        point(u, v + 2),
                        point(u + 2, v + 4),
                        point(u + 4, v + 2),
                        point(u + 2, v),
                    ];
                    let centre = point(u + 2, v + 2);
                    for i in 0..4 {
                        let (p, q) = (corner[i], corner[(i + 1) % 4]);
                        if split[i] {
                            push(p, mid[i], centre);
                            push(mid[i], q, centre);
                        } else {
                            push(p, q, centre);
                        }
                    }
                }
            }
        }
    }
    fn buildings(&self) -> usize {
        self.classes.iter().map(Store::len).sum()
    }

    /// Drops whole detail classes, finest first, until under `cap`.
    fn fit(&mut self, cap: usize) {
        let reserve = if !self.terrain.is_empty() || !self.indices.is_empty() {
            (self.terrain.len() + self.indices.len()) / 3
        } else {
            if self.cap < 7_500_000 {
                2_000_000
            } else {
                3_920_000
            }
        };
        while self.open > 1 && self.buildings() + reserve > cap {
            self.open -= 1;
            self.classes[self.open].clear();
        }
    }

    /// Streams everything into shared Metal buffers (no intermediate CPU
    /// concatenation) and builds the hardware structure. Blocks; call from a
    /// worker. Errors are final: the caller renders without ray tracing.
    #[allow(dead_code)] // JET03 legacy callers
    pub fn finish(
        self,
        d: &metal::DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        survey: &metal::BufferRef,
        proxy: &Mesh,
        drone: &Mesh,
    ) -> Result<Trace, String> {
        self.finish_fleet(d, q, gate, survey, std::slice::from_ref(proxy), drone)
    }
    /// `proxies[i]` is the ray proxy of airframe type i (0 = Arc07,
    /// 1 = Arc49), in the same order the scene's raster fleet uses.
    pub fn finish_fleet(
        mut self,
        d: &metal::DeviceRef,
        q: &metal::CommandQueueRef,
        gate: &super::render::Gate,
        survey: &metal::BufferRef,
        proxies: &[Mesh],
        drone: &Mesh,
    ) -> Result<Trace, String> {
        if proxies.is_empty() {
            return Err("trace: no airframe proxy".into());
        }
        super::ray::support(d)?;
        self.fit(self.cap);
        let count = (self.terrain.len() + self.indices.len()) / 3;
        let total = self.buildings();
        if count + total > self.cap {
            return Err(format!(
                "mandatory RT geometry {} exceeds budget {}",
                count + total,
                self.cap
            ));
        }
        let levels = self.classes.each_ref().map(Store::len);
        if total == 0 {
            return Err("trace: no static triangles".into());
        }
        if total > (1 << 24) {
            return Err(format!("trace: {total} triangles exceed Metal limits"));
        }
        // Build the largest AS before any other structures are resident.
        // Each input class is consumed in the original primitive order.
        let points = concatenate(
            d,
            total * 3,
            self.classes
                .each_mut()
                .map(|v| std::mem::take(&mut v.points)),
            &[],
        )?;
        let g2_generation = g2_generation::next("sve");
        let marks = if g2_generation != 0 && points.length() == (total * 36) as u64 {
            g2::build(
                self.classes.iter().flat_map(|v| v.surfaces.iter()),
                total,
                g2_generation,
            )
        } else {
            None
        };
        if g2_generation != 0 && marks.is_none() {
            eprintln!("G2 fallback: no proof for generation {g2_generation}");
        }
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(
            d,
            total,
            self.classes.map(|v| v.surfaces),
            marks.as_deref().unwrap_or_default(),
        )?;
        drop(marks);
        let terrain = if self.cap >= 7_500_000 {
            Rays::survey(d, q, gate, survey, &self.indices)?
        } else {
            let positions = super::render::buffer(d, bytemuck::cast_slice(&self.terrain))
                .ok_or("relief buffer allocation")?;
            drop(self.terrain);
            Rays::build_buffer(d, q, gate, positions, count)?
        };
        eprintln!(
            "A1 RT detail levels {:?} · relief {} · target {}",
            levels,
            terrain.triangles(),
            self.cap
        );
        let jets = proxies
            .iter()
            .map(|proxy| Vehicle::new(d, q, gate, proxy))
            .collect::<Result<Vec<_>, _>>()?;
        let drone = Vehicle::new(d, q, gate, drone)?;
        Ok(Trace {
            g2_generation,
            rays,
            terrain,
            surfaces,
            jets,
            drone,
        })
    }
}

fn concatenate<T: bytemuck::Pod>(
    d: &DeviceRef,
    count: usize,
    chunks: [Vec<T>; CLASSES],
    tail: &[u32],
) -> Result<Buffer, String> {
    let bytes = count
        .checked_mul(std::mem::size_of::<T>())
        .ok_or("ray: allocation overflow")?;
    let extra: &[u8] = bytemuck::cast_slice(tail);
    let (out, append) = if extra.is_empty() {
        (shared(d, bytes as u64)?, false)
    } else {
        match bytes
            .checked_add(extra.len())
            .and_then(|n| shared(d, n as u64).ok())
        {
            Some(buffer) => (buffer, true),
            None => {
                eprintln!("G2 fallback: optional surface extension unavailable");
                (shared(d, bytes as u64)?, false)
            }
        }
    };
    let mut offset = 0;
    for chunk in chunks {
        let src: &[u8] = bytemuck::cast_slice(&chunk);
        assert!(src.len() <= bytes - offset);
        // SAFETY: the new Shared allocation has no GPU users. The checked
        // range belongs to this chunk only, and the sources are distinct.
        unsafe {
            std::ptr::copy_nonoverlapping(
                src.as_ptr(),
                out.contents().cast::<u8>().add(offset),
                src.len(),
            );
        }
        offset += src.len();
    }
    assert_eq!(offset, bytes);
    if append {
        // SAFETY: append is set only for the checked extended allocation.
        // No existing material byte is overwritten or moved.
        unsafe {
            std::ptr::copy_nonoverlapping(
                extra.as_ptr(),
                out.contents().cast::<u8>().add(bytes),
                extra.len(),
            );
        }
    }
    Ok(out)
}

/// Triangle budget from the device's recommended working set (about a fifth
/// of it for the static trace set), never above the compile-time cap.
fn device_cap(d: &DeviceRef) -> usize {
    let cap = if super::mobile_profile() {
        MOBILE_CAP
    } else {
        DESKTOP_CAP
    };
    let obj = d as *const DeviceRef as *mut Object;
    let responds: BOOL =
        unsafe { msg_send![obj, respondsToSelector: sel!(recommendedMaxWorkingSetSize)] };
    if responds == NO {
        return cap;
    }
    let set: u64 = unsafe { msg_send![obj, recommendedMaxWorkingSetSize] };
    if set == 0 {
        return cap;
    }
    ((set / 5 / BYTES_PER_TRIANGLE) as usize).clamp(MOBILE_CAP, cap)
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
    (area2 > 1e-10).then_some(p)
}

/// Ridge/cliff landmarks that shade like terrain.
fn rock(part: f32) -> bool {
    part == 86. || part == 89.
}

fn rock_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    if v[0].part == 89. {
        let [r, g, b, _] = v[0].paint;
        [r, g, b, -1.]
    } else {
        terrain_surface(v, p)
    }
}

// Octahedral 8+8 bit normal and eight material bits fit exactly into the
// integer precision of float32. Reserve zero for the elevation field.
fn encode_face(normal: Vec3, finish: f32) -> f32 {
    let v = normal / normal.abs().element_sum();
    let mut q = v.truncate();
    if v.z < 0. {
        q = glam::Vec2::new(
            (1. - v.y.abs()).copysign(v.x),
            (1. - v.x.abs()).copysign(v.y),
        );
    }
    let b = ((q + glam::Vec2::ONE) * 127.5).round().as_uvec2();
    let k = (finish.round().clamp(-1., 253.) as i32 + 2) as u32;
    (b.x | (b.y << 8) | (k << 16)) as f32
}

fn building_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> Option<[f32; 4]> {
    let part = v[0].part;
    if rock(part) {
        return Some(rock_surface(v, p));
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
    let face = (p[1] - p[0]).cross(p[2] - p[0]);
    Some([
        c.x,
        c.y,
        c.z,
        encode_face(face, if district { k } else { -1. }),
    ])
}

fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Noise-free mean of Dev's `ridge_color` + snow + beach blend.
fn terrain_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    let centre = (p[0] + p[1] + p[2]) / 3.;
    let mut n = v
        .iter()
        .map(|a| Vec3::from(a.n))
        .sum::<Vec3>()
        .normalize_or_zero();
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

#[test]
fn octahedral_normals_preserve_plane_and_finish() {
    use glam::Vec2;
    for face in [
        Vec3::X,
        Vec3::NEG_X,
        Vec3::Y,
        Vec3::NEG_Y,
        Vec3::Z,
        Vec3::NEG_Z,
        Vec3::new(-0.6, 0.7, -0.4).normalize(),
    ] {
        for finish in [-1, 0, 1, 3, 32, 89, 253] {
            let packed = encode_face(face, finish as f32) as u32;
            assert_eq!((packed >> 16) as i32 - 2, finish);
            let (x, y) = ((packed & 255) as f32, (packed >> 8 & 255) as f32);
            let q = Vec2::new(x, y) * (2. / 255.) - Vec2::ONE;
            let mut n = q.extend(1. - q.abs().element_sum());
            if n.z < 0. {
                n.x = (1. - q.y.abs()).copysign(q.x);
                n.y = (1. - q.x.abs()).copysign(q.y);
            }
            assert!(n.normalize().dot(face) > 0.9998);
        }
    }
}

#[test]
fn sun_corridors_cover_real_hits_even_without_reflection_shells() {
    let mut b = TraceBuilder {
        classes: Default::default(),
        terrain: vec![],
        indices: vec![],
        open: CLASSES,
        cap: MOBILE_CAP,
    };
    use crate::period::TimeOfDay;
    let target = Vec3::new(127.95, 183., -3200.03);
    b.classes[1].push([target, target + Vec3::X, target + Vec3::Z], [0.; 4]);
    let mut headers = vec![[0., 0., 0., 0.]; 768 * 768];
    b.sun_bounds(&mut headers);
    for time in [TimeOfDay::Day, TimeOfDay::Dusk] {
        let sun = time.sun();
        for n in 0..=11500 {
            let p = target - sun * (n as f32 * 0.1);
            let cell = |v: f32| ((v + 24576.) / 64.) as usize;
            let h = headers[cell(p.x) + 768 * cell(p.z)];
            let packed = h[3] as u32;
            let separate = h[2] as u32;
            let ceiling = match time {
                TimeOfDay::Day => separate & 4095,
                TimeOfDay::Dusk => separate >> 12,
                _ => packed >> 12,
            };
            assert_eq!(packed, 0);
            if p.y >= -8. {
                assert!(p.y < ceiling as f32 - 8.);
            }
        }
    }
    assert_eq!(headers[0][2] as u32, 0xff_ffff);
    assert_eq!(headers[384 * 768 + 384][2], 0.);
    assert!(headers.iter().all(|h| h[3] == 0.));
}

#[test]
fn mobile_shells_survive_later_pages_and_keep_surface_order() {
    use crate::world::Tile;
    let mut page = Mesh::default();
    for k in [0., 33., 43., 6., 35., 39., 44., 31., 46.] {
        for p in [Vec3::ZERO, Vec3::X, Vec3::Y] {
            page.indices.push(page.vertices.len() as u32);
            page.vertices.push(Vertex {
                p: (p + k * Vec3::Z).to_array(),
                part: 3.5,
                paint: [0.3, 0.4, 0.5, k],
                n: Vec3::Z.to_array(),
            });
        }
    }
    page.scenery.push(Tile {
        center: Vec3::ZERO,
        radius: 100.,
        reach: 5000.,
        id: 0,
        far: 0..page.indices.len() as u32,
    });
    let mut b = TraceBuilder {
        classes: Default::default(),
        terrain: vec![],
        indices: vec![],
        open: CLASSES,
        cap: MOBILE_CAP,
    };
    b.add(&page, false);
    assert_eq!(b.classes[2].len(), 5);
    assert_eq!(b.classes[3].len(), 2);
    b.fit(2_000_005);
    b.add(&page, false);
    assert_eq!(b.buildings(), 10);
    for (p, s) in b.classes[2]
        .points
        .chunks_exact(3)
        .zip(&b.classes[2].surfaces)
    {
        assert_eq!(p[0][2] as u32 + 2, (s[3] as u32) >> 16);
    }
    b.fit(2_000_009);
    assert_eq!(b.buildings(), 0);
    let v = &page.vertices[6];
    assert_eq!(trace_tier(2, DESKTOP_CAP, v), 2);
    assert_eq!(trace_tier(2, DESKTOP_CAP, &page.vertices[0]), 2);
    assert_eq!(trace_tier(3, MOBILE_CAP, v), 4);
    assert_eq!(trace_tier(1, MOBILE_CAP, v), 1);
}
