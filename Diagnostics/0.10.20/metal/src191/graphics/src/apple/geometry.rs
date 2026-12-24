//! Geometry and predictive terrain streaming on Metal, with the same vertex
//! layouts, level of detail and budget as the Dev renderer. One worker expands
//! immutable survey data into foreground tiles. Only the caller of
//! [`Stream::advance`] touches the device.
use super::render::buffer;
use crate::world::{self, Mesh, Tile, Vertex, TILE_COUNT};
use bytemuck::Pod;
use glam::Vec3;
use metal::{Buffer, DeviceRef, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef};
use std::{
    collections::{HashMap, HashSet},
    ops::Range,
    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},
    time::Instant,
};
// TELEMETRY(render020-04): per-advance stream counters, diagnostic clone only.
const T_TILES: usize = 0;
const T_BYTES: usize = 1;
const T_BUILD_US: usize = 2;
const T_UPLOAD_US: usize = 3;
const T_EVICT: usize = 4;
const T_PENDING: usize = 5;
// Crown overhang beyond the tile bound, metres. Conservative.
const GROVE_MARGIN: f32 = 64.;
fn micros(t: Instant) -> u64 {
    t.elapsed().as_micros().min(u64::MAX as u128) as u64
}

pub(super) const SLOTS: usize = 168;
pub(super) const DETAIL: f32 = 6400.;
// Every fused district, as in Dev. Forest clearings depend on this mask.
const ATLAS: Option<u8> = Some(127);
const LIMIT: u64 = 112 * 1024 * 1024;
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;

use crate::world::survey::{FacadeVertex, MirrorFlags, SurveyVertex};
pub(super) use crate::world::survey::{FACADE_STRIDE, SURVEY_STRIDE};
// An empty page is legal and never drawn, but Metal has no empty buffers.
fn store<T: Pod>(d: &DeviceRef, data: &[T]) -> Result<Buffer, String> {
    let bytes: &[u8] = if data.is_empty() {
        &[0; 4]
    } else {
        bytemuck::cast_slice(data)
    };
    buffer(d, bytes)
        .ok_or_else(|| format!("Metal geometry allocation failed ({} bytes)", bytes.len()))
}

// Write the final representation directly into a fresh shared Metal
// allocation. The GPU cannot observe it until upload has returned.
fn pack<S, T: Pod>(
    d: &DeviceRef,
    input: &[S],
    convert: impl Fn(&S) -> T,
) -> Result<Buffer, String> {
    let bytes = input
        .len()
        .checked_mul(std::mem::size_of::<T>())
        .filter(|&n| n <= isize::MAX as usize)
        .ok_or("survey size overflow")?;
    if bytes == 0 {
        return store(d, &[0_u32]);
    }
    let dst = super::render::shared(d, bytes as u64)?;
    let ptr = dst.contents().cast::<T>();
    if ptr.is_null() {
        return Err("unmapped Metal buffer".into());
    }
    // SAFETY: one private-to-the-CPU writer, exactly input.len() elements.
    // write_unaligned does not read uninitialized memory or assume alignment.
    for (i, v) in input.iter().enumerate() {
        unsafe {
            ptr.add(i).write_unaligned(convert(v));
        }
    }
    Ok(dst)
}


// grove020: contiguous tree batches
const GROVE_BATCH: u32 = 64;

struct GroveBox {
    center: Vec3,
    extent: Vec3,
}

impl Geometry {
    fn grove_bounds(&self) -> &[GroveBox] {
        self.grove_boxes.get_or_init(|| {
            let first = self.glass_start as usize;
            let count = first + self.tail as usize;
            let base = self.v.contents().cast::<Vertex>();
            if base.is_null()
                || !base.is_aligned()
                || count as u64 * STRIDE != self.v.length()
                || !self.tiles.is_empty()
                || !self.scenery.is_empty()
            {
                return Box::default();
            }
            // SAFETY: streamed detail pages use store(&m.vertices) in a
            // shared buffer, never a packed survey format. Vertex is Pod.
            // Its size, alignment and full byte count are checked above.
            // This Geometry owns the immutable buffer throughout this read.
            let records = unsafe { std::slice::from_raw_parts(base, count) };
            let chunks = records[first..].chunks(GROVE_BATCH as usize);
            let mut bounds = Vec::with_capacity(chunks.len());
            for chunk in chunks {
                let mut lo = Vec3::splat(f32::INFINITY);
                let mut hi = Vec3::splat(f32::NEG_INFINITY);
                for v in chunk {
                    let root = Vec3::from(v.p);
                    let [height, radius, _] = v.n;
                    if !root.is_finite() || !(0.0..=128.).contains(&height)
                        || !(0.0..=128.).contains(&radius) || v.part != 2.
                    {
                        return Box::default();
                    }
                    // Rotated overhead square reaches sqrt(2)*r. The two
                    // inclined boughs fit inside (.89 + .14)*r. Both shaders
                    // keep Y between the root and the tip. Wind is per draw.
                    let side = Vec3::new(1.5 * radius, 0., 1.5 * radius);
                    lo = lo.min(root - side);
                    hi = hi.max(root + side + Vec3::Y * height);
                }
                bounds.push(GroveBox {
                    center: (lo + hi) * 0.5,
                    // Two metres for world-coordinate rounding, raster edges
                    // and differences in normalization of the sunlight axes.
                    extent: (hi - lo) * 0.5 + Vec3::splat(2.),
                });
            }
            bounds.into_boxed_slice()
        })
    }

    fn grove_runs(
        &self,
        enc: &RenderCommandEncoderRef,
        vertices: Range<u32>,
        count: u32,
        outside: impl Fn(&GroveBox) -> bool,
    ) {
        if count == 0 {
            return;
        }
        let draw = |start: u32, end: u32| {
            if start < end {
                // Keep vertex_index unchanged. Neither shader reads
                // instance_index, so the buffer offset selects the exact run.
                let offset = u64::from(self.glass_start + start) * STRIDE;
                enc.set_vertex_buffer(0, Some(&self.v), offset);
                enc.draw_primitives_instanced(
                    MTLPrimitiveType::Triangle,
                    u64::from(vertices.start),
                    vertices.len() as u64,
                    u64::from(end - start),
                );
            }
        };
        let mut start = 0;
        // Empty bounds (unsupported layout) leave the whole draw intact.
        // A partial final batch uses the full box but only its original prefix.
        for (i, b) in self.grove_bounds().iter().take(count.div_ceil(GROVE_BATCH) as usize).enumerate() {
            if outside(b) {
                let first = i as u32 * GROVE_BATCH;
                draw(start, first);
                start = first + GROVE_BATCH;
            }
        }
        draw(start, count);
    }

    pub(super) fn grove_camera(
        &self,
        enc: &RenderCommandEncoderRef,
        tile: &Tile,
        eye: Vec3,
        sides: &[glam::Vec4; 4],
        origin: Vec3,
        weather: f32,
    ) {
        let (vertices, instances) = world::grove::ranges(
            self.tail, self.casters.clone(), tile.center - eye, tile.radius,
        );
        if instances.start != 0 || !origin.is_finite() || !weather.is_finite()
            || sides.iter().any(|p| !p.is_finite())
        {
            return self.grove(enc, tile, eye);
        }
        // grove_vs: |wind| <= 1.37*(1+.66*|weather|), tip <= 1,
        // flex <= .28*|wind| and its Z multiplier is at most .34.
        let flex = 0.4 * (1. + 0.66 * weather.abs());
        let swing = Vec3::new(flex, 0., flex * 0.35);
        self.grove_runs(enc, vertices, instances.end, |b| {
            let center = (b.center - origin).extend(1.);
            let extent = b.extent + swing;
            sides.iter().any(|p| p.dot(center) < -p.truncate().abs().dot(extent))
        });
    }

    pub(super) fn grove_sun(
        &self,
        enc: &RenderCommandEncoderRef,
        sun: Vec3,
        center: [f32; 4],
    ) {
        let right = sun.cross(Vec3::Y);
        let origin = Vec3::from_slice(&center);
        if !origin.is_finite() || !(0.99..1.01).contains(&sun.length_squared())
            || right.length_squared() < 1e-4
        {
            return self.shadow_grove(enc);
        }
        // Match leaf_space exactly, including its snapped world-space center.
        // leaf_vs uses no camera-dependent thinning or wind. Offscreen trees
        // can still shadow a receiver so never apply camera planes here.
        let right = right.normalize();
        let up = right.cross(sun);
        self.grove_runs(enc, 0..12, self.tail, |b| {
            let misses = |axis: Vec3, mid: f32, half: f32| {
                (axis.dot(b.center) - mid).abs() > half + axis.abs().dot(b.extent)
            };
            misses(right, origin.x, 768.)
                || misses(up, origin.y, 768.)
                || misses(sun, origin.z, 2048.)
        });
    }
}

pub(super) struct Geometry {
    pub v: Buffer,
    i: Buffer,
    index_type: MTLIndexType,
    /// Records from `glass_start` to the end: the tree instances of a near tile.
    tail: u32,
    grove_boxes: std::sync::OnceLock<Box<[GroveBox]>>,
    pub len: u32,
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    pub above_water: MirrorFlags,
    pub facade: bool,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = FacadeVertex::supports(&m);
        Self::page(d, m, compact)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool) -> Result<Self, String> {
        let count = m.vertices.len();
        let above_water = MirrorFlags::new(&m, facade);
        let v = if facade {
            pack(d, &m.vertices, FacadeVertex::encode)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d, &m.vertices, SurveyVertex::quantize)?
        } else {
            store(d, &m.vertices)?
        };
        drop(m.vertices);
        let (i, index_type) = if count <= 65536 {
            (pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)
        } else {
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        Ok(Self {
            v,
            i,
            index_type,
            tail: (count as u32).saturating_sub(m.glass_start),
            grove_boxes: std::sync::OnceLock::new(),
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            above_water,
            facade,
        })
    }
    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        if ix.is_empty() {
            return;
        }
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );
    }
    pub fn shadow_grove(&self, enc: &RenderCommandEncoderRef) {
        if self.tail == 0 {
            return;
        }
        enc.set_vertex_buffer(0, Some(&self.v), u64::from(self.glass_start) * STRIDE);
        enc.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 12, self.tail.into());
    }
    /// Trees of a streamed tile. Vertex buffer 0 holds one 44 B `Vertex` per
    /// instance. `eye` is the absolute world position of the camera.
    pub fn grove(&self, enc: &RenderCommandEncoderRef, tile: &Tile, eye: Vec3) {
        let (vertices, instances) = world::grove::ranges(
            self.tail,
            self.casters.clone(),
            tile.center - eye,
            tile.radius,
        );
        if instances.is_empty() {
            return;
        }
        enc.set_vertex_buffer(0, Some(&self.v), u64::from(self.glass_start) * STRIDE);
        enc.draw_primitives_instanced(
            MTLPrimitiveType::Triangle,
            u64::from(vertices.start),
            vertices.len() as u64,
            instances.len() as u64,
        );
    }
    /// Frustum-tested `grove`, in the caller's original order. `sides` are the
    /// main-view planes from `planes(vp)`, `origin` the floating origin `s.p`.
    #[allow(dead_code)]
    pub fn grove_visible(
        &self,
        enc: &RenderCommandEncoderRef,
        tile: &Tile,
        eye: Vec3,
        sides: &[glam::Vec4; 4],
        origin: Vec3,
    ) -> bool {
        let c = (tile.center - origin).extend(1.);
        let r = tile.radius + GROVE_MARGIN;
        if !sides.iter().all(|s| s.dot(c) >= -r) {
            return false;
        }
        self.grove(enc, tile, eye);
        true
    }
}

/// Budget charge of a streamed tile. Dev also keeps a 16 B sun-ray record per
/// tree. The hardware path has none, but charging for it keeps the same tiles
/// resident in both renderers whenever the budget is the limit.
fn cost(m: &Mesh) -> u64 {
    if m.indices.is_empty() {
        return 0;
    }
    let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
    let trees = m.vertices.len().saturating_sub(m.glass_start as usize) as u64;
    trees * 16
        + m.vertices.len() as u64 * STRIDE
        + (m.indices.len() as u64 * width).next_multiple_of(4)
}
// Geometry cost is deterministic per survey tile. Upon discovering an
// oversized tile, replan in distance order on the next frame. Do not
// regenerate rejected outer tiles at display frequency.
fn plan(wanted: &mut Vec<(usize, f32)>, costs: &[Option<u64>; TILE_COUNT], mut budget: u64) {
    wanted.retain(|(id, _)| match costs[*id] {
        None => true,
        Some(cost) if cost > 0 && cost <= budget => {
            budget -= cost;
            true
        }
        _ => false,
    });
    wanted.truncate(SLOTS);
}

pub(super) struct Stream {
    pub upload_four:bool,
    bake: world::lighting::Bake,
    candidates: Vec<(usize, f32)>,
    request: SyncSender<usize>,
    complete: Receiver<(usize, Mesh, u64)>,
    jobs: HashSet<usize>,
    stopped: bool,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
    bytes: u64,
    limit: u64,
    tele: [u64; 6],
}
impl Stream {
    pub fn new(bake: world::lighting::Bake) -> Self {
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        let worker = std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                while let Ok(id) = rx.recv() {
                    let t = Instant::now();
                    let m = world::detailed_map(id, bake, ATLAS);
                    if tx.send((id, m, micros(t))).is_err() {
                        break;
                    }
                }
            });
        if let Err(ref e) = worker {
            eprintln!("Terrain worker unavailable, using base survey: {e}");
        }
        Self {
            upload_four:false,
            bake,
            candidates: Vec::with_capacity(SLOTS),
            request,
            complete,
            jobs: HashSet::new(),
            stopped: worker.is_err(),
            costs: [None; TILE_COUNT],
            active: HashMap::new(),
            bytes: 0,
            limit: LIMIT,
            tele: [0; 6],
        }
    }
    fn upload(&mut self, d: &DeviceRef, id: usize, m: Mesh) {
        let size = cost(&m);
        self.costs[id] = Some(size);
        if size == 0
            || self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.bytes + size > self.limit
        {
            return;
        }
        let t = Instant::now();
        let page = Geometry::upload(d, m);
        self.tele[T_UPLOAD_US] += micros(t);
        match page {
            Ok(g) => {
                self.bytes += size;
                self.tele[T_TILES] += 1;
                self.tele[T_BYTES] += g.v.length() + g.i.length();
                self.active.insert(id, g);
            }
            // Out of memory: live within what is resident now. The next plan
            // trades the farthest tiles for nearer ones.
            Err(e) => {
                eprintln!("Terrain tile {id}: {e}");
                self.limit = self.bytes;
            }
        }
    }
    /// Plan residency around `p` moving at `v`, and take finished tiles.
    /// `settle` returns only once every tile that fits the budget is resident.
    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {
        self.tele = [0; 6];
        if self.stopped {
            return;
        }
        self.step(d, tiles, p, v, settle);
        // Each further pass knows more tile costs, or has a smaller limit.
        while settle && self.pending() {
            self.step(d, tiles, p, v, true);
        }
        if !self.stopped {
            let waiting = (self.candidates.iter())
                .filter(|(id, _)| !self.active.contains_key(id) && !self.jobs.contains(id))
                .count();
            self.tele[T_PENDING] = (self.jobs.len() + waiting) as u64;
        }
    }
    /// Counters of the last `advance`: tiles uploaded, GPU buffer bytes,
    /// mesh build us (sync, plus async charged when taken), upload us,
    /// evicted tiles, pending tiles. See bench/render020/phone/stream.py.
    #[allow(dead_code)]
    pub fn telemetry(&self) -> [u64; 6] {
        self.tele
    }
    fn stop(&mut self) {
        eprintln!("Terrain worker disconnected, retaining the last tiles and base survey");
        self.stopped = true;
        self.jobs.clear();
        self.candidates.clear();
    }
    fn step(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {
        let future = p + v.clamp_length_max(430.) * 1.15;
        let mut wanted = std::mem::take(&mut self.candidates);
        wanted.clear();
        for t in tiles {
            let squared = (t.center - p).length_squared();
            if squared > (DETAIL + 1000.).powi(2) {
                continue;
            }
            let dist = squared.sqrt();
            let ahead = (t.center - future).length();
            if dist < DETAIL + 350.
                || ahead < DETAIL + 450.
                || (dist < DETAIL + 810. && self.active.contains_key(&t.id))
            {
                wanted.push((t.id, dist.min(ahead + 0.17 * dist)));
            }
        }
        wanted.sort_unstable_by(|a, b| a.1.total_cmp(&b.1));
        plan(&mut wanted, &self.costs, self.limit);
        let mut keep = [false; TILE_COUNT];
        for &(id, _) in &wanted {
            keep[id] = true;
        }
        let evict = &mut self.tele[T_EVICT];
        self.active.retain(|id, _| {
            if !keep[*id] {
                self.bytes -= self.costs[*id].unwrap_or(0);
                *evict += 1;
            }
            keep[*id]
        });
        let mut rejected = HashSet::new();
        // At most two uploads per frame. Settling waits for every queued job.
        let takes = if settle { self.jobs.len() } else if self.upload_four {4} else {2};
        for _ in 0..takes {
            let tile = if settle {
                self.complete.recv().map_err(|_| TryRecvError::Disconnected)
            } else {
                self.complete.try_recv()
            };
            let (id, m, built) = match tile {
                Ok(tile) => tile,
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return self.stop(),
            };
            self.jobs.remove(&id);
            self.tele[T_BUILD_US] += built;
            if keep[id] {
                self.upload(d, id, m);
                if !self.active.contains_key(&id) {
                    rejected.insert(id);
                }
            }
        }
        for &(id, _) in &wanted {
            if self.active.contains_key(&id) || rejected.contains(&id) {
                continue;
            }
            if settle {
                let t = Instant::now();
                let m = world::detailed_map(id, self.bake, ATLAS);
                self.tele[T_BUILD_US] += micros(t);
                self.upload(d, id, m);
            } else if !self.jobs.contains(&id) {
                match self.request.try_send(id) {
                    Ok(()) => {}
                    Err(TrySendError::Full(_)) => break,
                    Err(TrySendError::Disconnected(_)) => return self.stop(),
                }
                self.jobs.insert(id);
            }
        }
        self.candidates = wanted;
    }
    /// Another `advance` would change residency. A rejected tile counts, as it
    /// alters the following plan even if the last job just finished.
    pub fn pending(&self) -> bool {
        if self.stopped {
            return false;
        }
        !self.jobs.is_empty()
            || self
                .candidates
                .iter()
                .any(|(id, _)| !self.active.contains_key(id))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_costs_evict_far_tiles_and_stop_impossible_retries() {
        let mut costs = [None; TILE_COUNT];
        for (id, size) in [12, 5, 0, 6, 2, 6].into_iter().enumerate() {
            costs[id] = Some(size)
        }
        let mut wanted: Vec<_> = (0..7).map(|i| (i, i as f32)).collect();
        plan(&mut wanted, &costs, 11);
        assert_eq!(wanted.iter().map(|x| x.0).collect::<Vec<_>>(), [1, 3, 6]);
        // A closer priority now replaces a more expensive resident.
        let mut moved = vec![(4, 1.), (1, 2.), (3, 3.)];
        plan(&mut moved, &costs, 11);
        assert_eq!(moved, [(4, 1.), (1, 2.)]);
    }

    #[test]
    #[ignore = "native Metal device"]
    fn settling_fills_the_budget_and_leaves_nothing_queued() {
        objc::rc::autoreleasepool(|| {
            let d = metal::Device::system_default().unwrap();
            let tiles: Vec<_> = (0..TILE_COUNT)
                .map(|id| Tile {
                    id,
                    center: Vec3::new(
                        (id % world::SIDE) as f32 * 1024. + 512. - world::SPAN,
                        0.,
                        (id / world::SIDE) as f32 * 1024. + 512. - world::SPAN,
                    ),
                    radius: 760.,
                    reach: 0.,
                    far: 0..0,
                })
                .collect();
            let mut s = Stream::new(Default::default());
            s.advance(&d, &tiles, Vec3::ZERO, Vec3::ZERO, false);
            assert!(s.pending());
            for x in [0., 9000.] {
                s.advance(&d, &tiles, Vec3::X * x, Vec3::ZERO, true);
                assert!(!s.pending() && !s.active.is_empty());
                let charged: u64 = s.active.keys().map(|&id| s.costs[id].unwrap()).sum();
                let resident: u64 = (s.active.values())
                    .map(|g| g.v.length() + g.i.length())
                    .sum();
                assert!(charged == s.bytes && charged <= LIMIT && resident <= charged);
                eprintln!("{} tiles, {resident} of {charged} B", s.active.len());
            }
            // Losing a worker must leave a stable fallback, not an
            // exception or a never-ending stream of redraw requests.
            let last = s.active.len();
            s.complete = sync_channel(1).1;
            s.jobs.insert(0);
            s.advance(&d, &tiles, Vec3::X * 9000., Vec3::ZERO, true);
            assert!(s.stopped && !s.pending() && s.active.len() == last);
        });
    }
}
