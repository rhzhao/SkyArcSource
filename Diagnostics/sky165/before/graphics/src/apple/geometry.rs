//! Geometry and predictive terrain streaming on Metal, with the same vertex
//! layouts, level of detail and budget as the Dev renderer. One worker expands
//! immutable survey data into foreground tiles. Only the caller of
//! [`Stream::advance`] touches the device.
use super::render::buffer;
use crate::world::{self, Mesh, Tile, Vertex, TILE_COUNT};
use bytemuck::{Pod, Zeroable};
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

// Static world positions, road UVs and boat offsets keep their full bits.
// 28 B per vertex vs 44 B in the editor. The last signed byte stores the
// material family. A zero normal requests reconstruction on a flat facet.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct SurveyVertex {
    xyz: [f32; 3],
    normal_class: [i8; 4],
    u: f32,
    vw: [i16; 2],
    info: f32,
}
pub(super) const SURVEY_STRIDE: u64 = std::mem::size_of::<SurveyVertex>() as u64;
const _: () =
    assert!(SURVEY_STRIDE == 28 && std::mem::offset_of!(SurveyVertex, xyz) == 0 && STRIDE == 44);
impl SurveyVertex {
    fn quantize(v: &Vertex) -> Self {
        let [nx, ny, nz] = if v.n == [0.6, -0.8, 0.] {
            [0; 3]
        } else {
            v.n.map(|k| (k * 127.).round() as i8)
        };
        let class = if v.part == 3.5 { 127 } else { v.part as i8 };
        let [u, v1, w, info] = v.paint;
        let vw = [v1, w].map(|f| (f * 1024.).round() as i16);
        Self {
            xyz: v.p,
            normal_class: [nx, ny, nz, class],
            u,
            vw,
            info,
        }
    }
}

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

// Standalone Kovik faces all have part=3.5 and an integer material.
// Use the former class byte for that material. Keep every other bit and
// index in place; no vertex merging, welding or triangle reordering.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct FacadeVertex {
    xyz: [f32; 3],
    normal_material: [i8; 4],
    u: f32,
    vw: [i16; 2],
}
pub(super) const FACADE_STRIDE: u64 = std::mem::size_of::<FacadeVertex>() as u64;
const _: () = assert!(FACADE_STRIDE == 24);
impl FacadeVertex {
    fn eligible(v: &Vertex) -> bool {
        let k = v.paint[3];
        v.part == 3.5 && (k as i8 as f32).to_bits() == k.to_bits()
    }
    fn encode(v: &Vertex) -> Self {
        let mut packed = SurveyVertex::quantize(v);
        packed.normal_class[3] = packed.info as i8;
        Self {
            xyz: packed.xyz,
            normal_material: packed.normal_class,
            u: packed.u,
            vw: packed.vw,
        }
    }
}

fn static_dry(v: &Vertex) -> bool {
    v.p[1] > 1.0
        && matches!(
            v.part,
            0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.
        )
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
    pub above_water: HashSet<u32>,
    pub facade: bool,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = !m.scenery.is_empty()
            && m.tiles.is_empty()
            && m.vertices.iter().all(FacadeVertex::eligible);
        Self::page(d, m, compact)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool) -> Result<Self, String> {
        let count = m.vertices.len();
        // Evaluate before packing. The 1 m guard keeps the no-discard path
        // well away from roundoff in camera-relative interpolation. Moving
        // props, enlarged lamps and RT-only exclusions stay on the original
        // path. Both coarse ground and architecture keep the exact same LOD.
        let above_water = m
            .tiles
            .iter()
            .chain(&m.scenery)
            .filter(|t| {
                // The mixed scenery pages contain coplanar, distance-limited
                // facade details. Changing discard/early depth on those runs
                // changes reflected pixels in moving views. Leave them intact.
                (facade || !m.tiles.is_empty() || !t.reach.is_finite())
                    && !t.far.is_empty()
                    && m.indices[t.far.start as usize..t.far.end as usize]
                        .iter()
                        .all(|&i| static_dry(&m.vertices[i as usize]))
            })
            .map(|t| t.far.start)
            .collect();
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
    bake: world::lighting::Bake,
    candidates: Vec<(usize, f32)>,
    request: SyncSender<usize>,
    complete: Receiver<(usize, Mesh)>,
    jobs: HashSet<usize>,
    stopped: bool,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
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
                while let Ok(id) = rx.recv() {
                    if tx.send((id, world::detailed_map(id, bake, ATLAS))).is_err() {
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
            bytes: 0,
            limit: LIMIT,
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
        match Geometry::upload(d, m) {
            Ok(g) => {
                self.bytes += size;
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
            let (id, m) = match tile {
                Ok(tile) => tile,
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return self.stop(),
            };
            self.jobs.remove(&id);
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
                self.upload(d, id, world::detailed_map(id, self.bake, ATLAS));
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
    fn packed_vertices_preserve_survey_positions_and_custom_materials() {
        for (part, tag) in [(3.5, 127), (85., 85), (83., 83), (93., 93)] {
            let v = Vertex {
                p: [24339.074, 99.29, -17820.],
                n: [0.6, -0.8, 0.],
                paint: [7545.564, -4.391, 19.6, 16777215.],
                part,
            };
            let p = SurveyVertex::quantize(&v);
            assert_eq!(p.xyz, v.p);
            assert_eq!(p.normal_class, [0, 0, 0, tag]);
            assert_eq!((p.u, p.info), (v.paint[0], v.paint[3]));
            for i in 0..2 {
                assert!((f32::from(p.vw[i]) / 1024. - v.paint[i + 1]).abs() <= 0.00049);
            }
        }
    }

    #[test]
    fn compact_facades_keep_every_input_bit_the_shader_consumes() {
        let mut v = Vertex {
            p: [24_339.074, 99.29, -17_820.],
            n: [0.143, -0.81, 0.560],
            paint: [7545.564, -4.391, 19.6, 0.],
            part: 3.5,
        };
        for k in i8::MIN..=i8::MAX {
            v.paint[3] = f32::from(k);
            assert!(FacadeVertex::eligible(&v));
            let old = SurveyVertex::quantize(&v);
            let f = FacadeVertex::encode(&v);
            assert_eq!(old.xyz, f.xyz);
            assert_eq!(old.normal_class[3], 127);
            assert_eq!(&old.normal_class[..3], &f.normal_material[..3]);
            assert_eq!(
                (old.u, old.vw, old.info),
                (f.u, f.vw, f32::from(f.normal_material[3]))
            );
        }
        for k in [-129., -0., 0.5, 128., f32::NAN] {
            v.paint[3] = k;
            assert!(!FacadeVertex::eligible(&v));
        }
        v.paint[3] = 0.;
        v.part = 3.;
        assert!(!FacadeVertex::eligible(&v));
    }

    #[test]
    fn mirror_fast_path_excludes_moving_and_waterline_vertices() {
        let mut v = Vertex {
            p: [0., 1.01, 0.],
            n: [0.; 3],
            paint: [0.; 4],
            part: 3.5,
        };
        assert!(static_dry(&v));
        for part in [4., 6., 10., 57., 70., 83., 87., 88., 91., 101.] {
            v.part = part;
            assert!(!static_dry(&v));
        }
        v.part = 0.;
        for y in [-1., 0., 1., f32::NAN] {
            v.p[1] = y;
            assert!(!static_dry(&v));
        }
    }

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
