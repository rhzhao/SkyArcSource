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
};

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

pub(super) struct Geometry {
    pub v: Buffer,
    i: Buffer,
    index_type: MTLIndexType,
    /// Records from `glass_start` to the end: the tree instances of a near tile.
    tail: u32,
    pub len: u32,
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    pub above_water: MirrorFlags,
    /// Per scenery tile of a mixed page: every indexed vertex has part 3.5.
    pub pure35: Box<[bool]>,
    pub facade: bool,
    /// Bounds of this immutable page, allocated only for a city experiment.
    pub occ: Vec<[f32; 6]>,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false, false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = FacadeVertex::supports(&m);
        Self::page(d, m, compact, true)
    }
    /// The city base page also carries roads and vessels and cannot use the compact layout.
    pub fn city_base(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false, true)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool, city: bool) -> Result<Self, String> {
        let count = m.vertices.len();
        let small = small_indices(&m);
        let above_water = MirrorFlags::new(&m, facade);
        // Only the source vertices still tell 3.5 from its neighbours.
        let pure35 = if facade || !city {
            Default::default()
        } else {
            super::mixsets::classify_scenery(&m)
        };
        let occ = super::lab218::tile_boxes(&m.vertices, &m.indices, &m.scenery, facade);
        let v = if facade {
            pack(d, &m.vertices, FacadeVertex::encode)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d, &m.vertices, SurveyVertex::quantize)?
        } else {
            store(d, &m.vertices)?
        };
        drop(m.vertices);
        let (i, index_type) = if small {
            (pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)
        } else {
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        Ok(Self {
            v,
            i,
            index_type,
            tail: (count as u32).saturating_sub(m.glass_start),
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            above_water,
            pure35,
            facade,
            occ,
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
    /// Select the vessel's depth tile with Metal's base instance.
    /// Vertex and index buffers are the colour pass survey itself.
    pub(super) fn draw_vessel(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, slot: u64) {
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives_instanced_base_instance(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
            1,
            0,
            slot,
        );
    }
    pub(super) fn has_trees(&self) -> bool {
        self.tail != 0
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
}

/// Index 65535 restarts a primitive in Metal's 16-bit format, so a page that
/// uses it needs wide indices. Same rule as Dev.
fn small_indices(m: &Mesh) -> bool {
    m.vertices.len() < 65536 || (m.vertices.len() == 65536 && m.indices.iter().all(|&i| i < 65535))
}

/// Budget charge of a streamed tile, taken before unused vertices are dropped
/// so that residency never depends on the compaction.
/// Dev also keeps a 16 B sun-ray record per
/// tree. The hardware path has none, but charging for it keeps the same tiles
/// resident in both renderers whenever the budget is the limit.
fn cost(m: &Mesh) -> u64 {
    if m.indices.is_empty() {
        return 0;
    }
    let width = if small_indices(m) { 2 } else { 4 };
    let trees = m.vertices.len().saturating_sub(m.glass_start as usize) as u64;
    trees * 16
        + m.vertices.len() as u64 * STRIDE
        + (m.indices.len() as u64 * width).next_multiple_of(4)
}
// The 16 m corners every tile starts with, and its indices without shore or sea.
const LATTICE: usize = 65 * 65;
const PLAIN: usize = 64 * 64 * 6;
// A tile and its charge as surveyed.
fn near_tile(id: usize, bake: world::lighting::Bake, remap: &mut Vec<u32>) -> (u64, Mesh) {
    let mut m = world::detailed_map(id, bake, ATLAS);
    let size = cost(&m);
    drop_unused(&mut m, remap);
    (size, m)
}
// Drop ground vertices no triangle references (sea bed, lattice nodes under a
// 2 m shore patch, midpoints of transition fans). Never merges vertices: keeps
// survey vertex order, triangle order, and the tree tail intact, in place.
fn drop_unused(m: &mut Mesh, remap: &mut Vec<u32>) {
    let ground = m.glass_start as usize;
    if m.indices.is_empty() || (ground == LATTICE && m.indices.len() == PLAIN) {
        return;
    }
    if ground > m.vertices.len() || m.indices.iter().any(|&i| i as usize >= ground) {
        return;
    }
    remap.clear();
    remap.resize(ground, 0);
    let mut kept = 0usize;
    for &i in &m.indices {
        let slot = &mut remap[i as usize];
        if *slot == 0 {
            *slot = 1;
            kept += 1;
        }
    }
    if kept == ground {
        return;
    }
    let mut write = 0usize;
    for old in 0..ground {
        if remap[old] != 0 {
            remap[old] = write as u32;
            if write != old {
                m.vertices[write] = m.vertices[old];
            }
            write += 1;
        }
    }
    let trees = m.vertices.len() - ground;
    m.vertices.copy_within(ground.., kept);
    m.vertices.truncate(kept + trees);
    for i in &mut m.indices {
        *i = remap[*i as usize];
    }
    m.glass_start = kept as u32;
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
    bake: world::lighting::Bake,
    candidates: Vec<(usize, f32)>,
    request: SyncSender<usize>,
    complete: Receiver<(usize, u64, Mesh)>,
    jobs: HashSet<usize>,
    stopped: bool,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
    pub uploaded: (u32, u64),
    bytes: u64,
    limit: u64,
}
impl Stream {
    pub fn new(bake: world::lighting::Bake) -> Self {
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        let worker = std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                let mut remap = Vec::new();
                while let Ok(id) = rx.recv() {
                    let (size, m) = near_tile(id, bake, &mut remap);
                    if tx.send((id, size, m)).is_err() {
                        break;
                    }
                }
            });
        if let Err(ref e) = worker {
            eprintln!("Terrain worker unavailable, using base survey: {e}");
        }
        Self {
            bake,
            candidates: Vec::with_capacity(SLOTS),
            request,
            complete,
            jobs: HashSet::new(),
            stopped: worker.is_err(),
            costs: [None; TILE_COUNT],
            active: HashMap::new(),
            uploaded: (0, 0),
            bytes: 0,
            limit: LIMIT,
        }
    }
    fn upload(&mut self, d: &DeviceRef, id: usize, size: u64, m: Mesh) {
        self.costs[id] = Some(size);
        if size == 0
            || self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.bytes + size > self.limit
        {
            return;
        }
        match Geometry::upload(d, m) {
            Ok(g) => {
                self.bytes += size;
                self.active.insert(id, g);
                self.uploaded.0 += 1;
                self.uploaded.1 += size;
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
        self.uploaded = (0, 0);
        if self.stopped {
            return;
        }
        self.step(d, tiles, p, v, settle);
        // Each further pass knows more tile costs, or has a smaller limit.
        while settle && self.pending() {
            self.step(d, tiles, p, v, true);
        }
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
        self.active.retain(|id, _| {
            if !keep[*id] {
                self.bytes -= self.costs[*id].unwrap_or(0);
            }
            keep[*id]
        });
        let mut rejected = HashSet::new();
        // At most two uploads per frame. Settling waits for every queued job.
        let takes = if settle { self.jobs.len() } else { 2 };
        for _ in 0..takes {
            let tile = if settle {
                self.complete.recv().map_err(|_| TryRecvError::Disconnected)
            } else {
                self.complete.try_recv()
            };
            let (id, size, m) = match tile {
                Ok(tile) => tile,
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return self.stop(),
            };
            self.jobs.remove(&id);
            if keep[id] {
                self.upload(d, id, size, m);
                if !self.active.contains_key(&id) {
                    rejected.insert(id);
                }
            }
        }
        let mut remap = Vec::new();
        for &(id, _) in &wanted {
            if self.active.contains_key(&id) || rejected.contains(&id) {
                continue;
            }
            if settle {
                let (size, m) = near_tile(id, self.bake, &mut remap);
                self.upload(d, id, size, m);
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

    fn vertex(x: f32) -> Vertex {
        Vertex {
            p: [x, x * 0.5, -x],
            n: [0., 1., 0.],
            paint: [x; 4],
            part: 0.,
        }
    }
    // Every corner the GPU fetches, in draw order.
    fn corners(m: &Mesh) -> Vec<Vertex> {
        m.indices.iter().map(|&i| m.vertices[i as usize]).collect()
    }
    fn raw(v: &[Vertex]) -> &[u8] {
        bytemuck::cast_slice(v)
    }

    #[test]
    fn dropping_unused_ground_keeps_triangles_and_tree_tail() {
        let mut m = Mesh::default();
        m.vertices = (0..9).map(|i| vertex(i as f32)).collect();
        m.indices = vec![5, 1, 3, 3, 1, 6];
        (m.glass_start, m.cut, m.casters) = (7, 6, 1..2);
        let before = corners(&m);
        // Stale scratch from a larger tile must not leak into this one.
        let mut remap = vec![9; 40];
        drop_unused(&mut m, &mut remap);
        assert_eq!(raw(&corners(&m)), raw(&before));
        let kept: Vec<_> = [1., 3., 5., 6., 7., 8.].map(vertex).into();
        assert_eq!(raw(&m.vertices), raw(&kept));
        assert_eq!(m.indices, [2, 0, 1, 1, 0, 3]);
        assert_eq!((m.glass_start, m.cut, m.casters.clone()), (4, 6, 1..2));
        drop_unused(&mut m, &mut remap);
        assert_eq!(raw(&m.vertices), raw(&kept));
    }

    #[test]
    fn unexpected_layouts_are_left_alone() {
        // No triangles, an index into the tree tail, a tail past the end.
        for (indices, ground) in [(vec![], 3), (vec![0, 1, 4], 4), (vec![0, 1, 2], 9)] {
            let mut m = Mesh::default();
            m.vertices = (0..5).map(|i| vertex(i as f32)).collect();
            m.indices = indices.clone();
            m.glass_start = ground;
            let before = m.vertices.clone();
            drop_unused(&mut m, &mut Vec::new());
            assert_eq!(raw(&m.vertices), raw(&before));
            assert_eq!((m.indices, m.glass_start), (indices, ground));
        }
    }

    #[test]
    fn restart_index_never_reaches_a_narrow_buffer() {
        let mut m = Mesh::default();
        for (count, last, small) in [
            (65535, 65534, true),
            (65536, 65534, true),
            (65536, 65535, false),
            (65537, 0, false),
        ] {
            m.vertices = vec![vertex(0.); count];
            m.indices = vec![0, 1, last];
            assert_eq!(small_indices(&m), small, "{count} {last}");
        }
    }

    #[test]
    fn surveyed_tiles_draw_the_same_and_keep_their_charge() {
        let mut remap = Vec::new();
        let mut dropped = 0;
        for id in (0..TILE_COUNT).step_by(7) {
            let old = world::detailed_map(id, Default::default(), ATLAS);
            let (size, new) = near_tile(id, Default::default(), &mut remap);
            assert_eq!(size, cost(&old), "{id}");
            assert!(cost(&new) <= size, "{id}");
            assert_eq!(raw(&corners(&new)), raw(&corners(&old)), "{id}");
            assert_eq!(
                raw(&new.vertices[new.glass_start as usize..]),
                raw(&old.vertices[old.glass_start as usize..]),
                "{id}"
            );
            assert_eq!((new.cut, &new.casters), (old.cut, &old.casters), "{id}");
            assert!(new.tiles.is_empty() && new.scenery.is_empty(), "{id}");
            dropped += old.vertices.len() - new.vertices.len();
        }
        assert!(dropped > 0);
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
