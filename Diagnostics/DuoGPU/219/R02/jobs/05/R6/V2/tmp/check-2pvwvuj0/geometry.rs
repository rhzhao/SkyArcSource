//! Geometry and predictive terrain streaming on Metal, with the same vertex
//! layouts, level of detail and budget as the Dev renderer. One worker expands
//! immutable survey data into foreground tiles. Only the caller of
//! [`Stream::advance`] touches the device.
use super::render::{buffer,map_cut219};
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
    gp219_out: &mut u32,
) -> Result<Buffer, String> {
    let bytes = input
        .len()
        .checked_mul(std::mem::size_of::<T>())
        .filter(|&n| n <= isize::MAX as usize)
        .ok_or("survey size overflow")?;
    if bytes == 0 {
        *gp219_out=super::gp219::crc(&[0u32]);
        return store(d, &[0_u32]);
    }
    let dst = super::render::shared(d, bytes as u64)?;
    let ptr = dst.contents().cast::<T>();
    if ptr.is_null() {
        return Err("unmapped Metal buffer".into());
    }
    // SAFETY: one private-to-the-CPU writer, exactly input.len() elements.
    // write_unaligned does not read uninitialized memory or assume alignment.
    let mut digest=super::gp219::active().then(flate2::Crc::new);
    for (i, v) in input.iter().enumerate() {
        let packed=convert(v);
        if let Some(crc)=&mut digest {crc.update(bytemuck::bytes_of(&packed));}
        unsafe {
            ptr.add(i).write_unaligned(packed);
        }
    }
    if let Some(crc)=digest {*gp219_out=crc.sum();}
    Ok(dst)
}

#[path = "v219.rs"]
pub(super) mod v219;

pub(super) struct Geometry {
    pub(super) gp219_input: [u32; 3],
    pub(super) gp219_packed: [u64; 6],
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
    pub facade: bool,
    hiz_solid219: super::hiz219::Targets219,
    // Owned by the same immutable GPU upload. No detached or reusable cache.
    generation219: u64,
    witness219: Option<Buffer>,
    cuts219: Option<Box<([usize; 3], v219::Page)>>,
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
        let gp219_input = super::gp219::mesh(&m);
        let count = m.vertices.len();
        use super::lab218::Arm;
        let arm219 = super::lab218::arm();
        let split219 = facade && (matches!(arm219, Arm::VS | Arm::VO)
            || (matches!(arm219, Arm::V) && v219::EDGE_ENABLED));
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // Witness-only alignment repair. Main, mirror and shadows use the
        // exact same index type, buffer contents and offsets as A.
        let wide_witness219 = facade && matches!(arm219, Arm::VO) && count <= 65536
            && m.scenery.iter().any(|t| t.far.start % 2 != 0);
        let witness219 = if wide_witness219 { store(d, &m.indices).ok() } else { None };
        let above_water = MirrorFlags::new(&m, facade);
        let cuts219 = if split219 && (!wide_witness219 || witness219.is_some()) {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery, generation219, count <= 65536, v219::shore)
        } else {
            None
        };
        let (mut gp_v,mut gp_i)=(0u32,0u32);

        let hiz_solid219 = if let Some(page) = cuts219.as_ref().filter(|_| facade && super::hiz219::enabled()) {
            // C04 can split a long structure into smaller pieces, all
            // carrying the original water/ribbon/ground veto. Never promote
            // a locally dry piece of a wet structure. Linear ordered scan.
            let mut vetoes = page.hiz_veto219().peekable();
            let odd_short = m.vertices.len() <= 65536 && m.scenery.iter().any(|t| t.far.start % 2 != 0);
            super::hiz219::Targets219::build(generation219, m.indices.len(), odd_short, |tri| {
                let first = (tri*3) as u32;
                while vetoes.peek().is_some_and(|r| r.end <= first) { vetoes.next(); }
                if vetoes.peek().is_some_and(|r| r.contains(&first)) { return false; }
                m.indices[tri*3..tri*3+3].iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    if !super::hiz219::target(v.part, v.paint[3]) || !v.p.iter().all(|x| x.is_finite()) {
                        return false;
                    }
                    let level = sky_world::kovik::stage(v.p[0] as f64, v.p[2] as f64)
                        .unwrap_or(0.).max(0.);
                    // Preserve both exact and V1-rounded waterline vetoes.
                    v.p[1] > v219::shore(v.p[0], v.p[2]) && (v.p[1] as f64) > level + 1.
                }))
            })
        } else {
            Default::default()
        };
        let v = if facade {
            pack(d,&m.vertices,FacadeVertex::encode,&mut gp_v)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d,&m.vertices,SurveyVertex::quantize,&mut gp_v)?
        } else {
            gp_v=if m.vertices.is_empty(){super::gp219::crc(&[0u32])}else{gp219_input[0]};
            store(d, &m.vertices)?
        };
        drop(m.vertices);
        let (i, index_type) = if count <= 65536 {
            (pack(d,&m.indices,|&i| i as u16,&mut gp_i)?, MTLIndexType::UInt16)
        } else {
            gp_i=if m.indices.is_empty(){super::gp219::crc(&[0u32])}else{gp219_input[1]};
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        let cuts219 = cuts219.map(|table| {
            let witness = witness219.as_ref().unwrap_or(&i);
            Box::new(([v.contents() as usize, i.contents() as usize, witness.contents() as usize], table))
        });
        Ok(Self {
            gp219_input,
            gp219_packed: [v.length(),gp_v as u64,i.length(),gp_i as u64,
                if index_type==MTLIndexType::UInt16 {2} else {4},facade as u64],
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
            hiz_solid219,
            facade,
            generation219,
            witness219,
            cuts219,
        })
    }
    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize,
                            self.witness_indices219().1.contents() as usize]
            && self.witness_indices219().1.length() == u64::from(self.len) * u64::from(self.index_bytes219())
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len, self.generation219, self.main_index_bytes219(),
                             [self.v.length(), self.i.length()]))
            .then_some(table)
    }

    pub(super) fn witness_indices219(&self) -> (MTLIndexType, &Buffer) {
        match &self.witness219 {
            Some(i) => (MTLIndexType::UInt32, i),
            None => (self.index_type, &self.i),
        }
    }

    #[allow(dead_code)]
    #[must_use = "a failed witness is not a zero-sample result"]
    pub(super) fn witness_draw219(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>)
        -> Result<(), &'static str> {
        let (ty, buf) = self.witness_indices219();
        let offset = u64::from(ix.start) * u64::from(self.index_bytes219());
        if ix.is_empty() || ix.start % 3 != 0 || ix.end % 3 != 0
            || ix.end > self.len || offset % 4 != 0 {
            return Err("V1 invalid witness range or alignment");
        }
        let (ids, table) = self.cuts219.as_deref().ok_or("V1 missing witness page")?;
        let width = match ty { MTLIndexType::UInt16 => 2u64, MTLIndexType::UInt32 => 4u64 };
        // The caller preflights all parents once. Recheck the actual immutable
        // bindings here in O(1), including the widened short-page companion.
        if !self.facade || width != u64::from(self.index_bytes219())
            || buf.length() != width * u64::from(self.len)
            || ids.contains(&0)
            || *ids != [self.v.contents() as usize, self.i.contents() as usize, buf.contents() as usize]
            || !table.matches_upload(self.len, self.generation219, self.main_index_bytes219(),
                                     [self.v.length(), self.i.length()]) {
            return Err("V1 stale witness binding or length");
        }
        Self::v3_emit(enc,&self.v,ty,buf,ix,None)
    }

    pub(super) fn index_bytes219(&self) -> u32 {
        if self.witness219.is_some() { 4 } else { self.main_index_bytes219() }
    }

    pub(super) fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    pub(super) fn generation219(&self) -> u64 {
        self.generation219
    }

    /// Invalidate before any future in-place editor writes any vertex,
    /// index or material. Only a fresh upload can enable culling again.
    #[allow(dead_code)]
    pub(super) fn invalidate219(&mut self) {
        self.generation219 = 0;
        self.cuts219 = None;
        self.hiz_solid219 = Default::default();
        self.witness219 = None;
    }

    /// Optional VO replay. Identical page, uniform, parent and plane tests.
    #[allow(dead_code)]
    pub(super) fn visit219(
        &self,
        page: usize,
        vp: &[f32; 16],
        origin: &[f32; 4],
        selected: impl FnMut(&Tile) -> bool,
        emit: impl FnMut(Range<u32>, v219::Record),
    ) -> bool {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit)
        } else {
            false
        }
    }


    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)
    }
    pub(super) fn v3_emit(e:&RenderCommandEncoderRef,v:&metal::BufferRef,ty:MTLIndexType,
        buf:&metal::BufferRef,ix:Range<u32>,indirect:Option<(&metal::BufferRef,usize,u64)>)->Result<(),&'static str> {
        let width=match ty {MTLIndexType::UInt32=>4u64,MTLIndexType::UInt16=>2u64};
        let offset=u64::from(ix.start)*width;
        if ix.is_empty() || ix.start%3!=0 || ix.end%3!=0 || offset%4!=0
            || u64::from(ix.end)*width>buf.length() || v.length()<24 {
            return Err("invalid indexed witness");
        }
        e.set_vertex_buffer(0,Some(v),0);
        if let Some((args,slot,at))=indirect {
            if args.contents().is_null() || args.length()%20!=0
                || (slot as u64).checked_mul(20)!=Some(at)
                || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid static argument binding")
            }
            // SAFETY: private immutable CPU-written full/control buffer only.
            // The GPU-written proposal buffer never enters this interface.
            let words=unsafe{args.contents().cast::<[u32;5]>().add(slot).read_unaligned()};
            if words != [ix.end-ix.start,1,ix.start,0,0] {
                return Err("static argument differs from expected index range")
            }
            e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,ty,buf,0,args,at);
        }else{
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle,ix.len() as u64,ty,buf,offset);
        }
        Ok(())
    }

    pub(super) fn v3_indirect(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, args:&metal::BufferRef,slot:usize,at:u64)
        -> Result<(), &'static str> {
        let (ty, buf) = self.witness_indices219();
        let offset = u64::from(ix.start) * u64::from(self.index_bytes219());
        if ix.is_empty() || ix.start % 3 != 0 || ix.end % 3 != 0
            || ix.end > self.len || offset % 4 != 0 {
            return Err("V1 invalid witness range or alignment");
        }
        let (ids, table) = self.cuts219.as_deref().ok_or("V1 missing witness page")?;
        let width = match ty { MTLIndexType::UInt16 => 2u64, MTLIndexType::UInt32 => 4u64 };
        // The caller preflights all parents once. Recheck the actual immutable
        // bindings here in O(1), including the widened short-page companion.
        if !self.facade || width != u64::from(self.index_bytes219())
            || buf.length() != width * u64::from(self.len)
            || ids.contains(&0)
            || *ids != [self.v.contents() as usize, self.i.contents() as usize, buf.contents() as usize]
            || !table.matches_upload(self.len, self.generation219, self.main_index_bytes219(),
                                     [self.v.length(), self.i.length()]) {
            return Err("V1 stale witness binding or length");
        }
        Self::v3_emit(enc,&self.v,ty,buf,ix,Some((args,slot,at)))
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
        super::v3::observe_draw(self,width,&ix);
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
                while let Ok(id) = rx.recv() {
                    let started=map_cut219::begin();
                    let tile=world::detailed_map(id,bake,ATLAS);
                    if let Some(t)=started {
                        map_cut219::event(map_cut219::Event::Expand{tile:id,start_s:t,charged_bytes:cost(&tile)});
                    }
                    if tx.send((id, tile)).is_err() {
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
    fn upload(&mut self, d: &DeviceRef, id: usize, m: Mesh) {
        let size = cost(&m);
        self.costs[id] = Some(size);
        if size == 0
            || self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.bytes + size > self.limit
        {
            if map_cut219::begin().is_some() {
                let reason=if size==0 {"empty"} else if self.active.contains_key(&id) {"resident"}
                    else if self.active.len()>=SLOTS {"slots"} else {"budget"};
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason,charged_bytes:size});
            }
            return;
        }
        let upload_start=map_cut219::begin();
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
        if let Some(t)=upload_start {
            map_cut219::event(map_cut219::Event::Upload{tile:id,start_s:t,charged_bytes:size,
                ok:self.active.contains_key(&id)});
        }
    }
    /// Plan residency around `p` moving at `v`, and take finished tiles.
    /// `settle` returns only once every tile that fits the budget is resident.
    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {
        let map_start=map_cut219::begin();
        self.uploaded = (0, 0);
        if self.stopped {
            if map_start.is_some(){map_cut219::invalid("terrain stopped");}
            return;
        }
        self.step(d, tiles, p, v, settle);
        // Each further pass knows more tile costs, or has a smaller limit.
        while settle && self.pending() {
            self.step(d, tiles, p, v, true);
        }
        if let Some(t)=map_start {
            let missing=map_cut219::Missing::collect(self.candidates.iter().filter_map(|(id,_)|
                (!self.active.contains_key(id)).then_some(*id)));
            map_cut219::event(map_cut219::Event::Stream{start_s:t,jobs:self.jobs.len(),
                missing,active:self.active.len(),wanted:self.candidates.len(),pending:self.pending(),
                uploads:self.uploaded.0,charged_bytes:self.uploaded.1,resident_bytes:self.bytes,
                settle,stopped:self.stopped});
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
            if !keep[id] && map_cut219::begin().is_some() {
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason:"outside_plan",charged_bytes:cost(&m)});
            }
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
                if map_cut219::begin().is_some(){map_cut219::event(map_cut219::Event::Request{tile:id});}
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
