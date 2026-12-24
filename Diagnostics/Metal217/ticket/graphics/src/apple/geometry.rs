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
    time::{Duration, Instant},
};

pub(super) const SLOTS: usize = 168;
pub(super) const DETAIL: f32 = 6400.;
// Every fused district, as in Dev. Forest clearings depend on this mask.
const ATLAS: Option<u8> = Some(127);
const LIMIT: u64 = 112 * 1024 * 1024;
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;

// Materials 211 STREAM probe. Off unless SKYARC_STREAM211 names a CSV path.
// One row per Stream::advance. It observes and never alters residency.
// disk_read_bytes is 0 by construction: release streaming expands embedded
// survey data and opens no file.
#[derive(Default)]
struct StreamRow {
    wait_ns: u64,
    gen_worker: u64,
    gen_worker_ns: u64,
    gen_inline: u64,
    gen_inline_ns: u64,
    stale: u64,
    stale_ns: u64,
    uploads: u64,
    upload_ns: u64,
    upload_resident: u64,
    upload_charged: u64,
    upload_skipped: u64,
    upload_failed: u64,
    rejected: u64,
    evicted: u64,
    evicted_bytes: u64,
    requested: u64,
    queue_full: u64,
}
struct StreamProbe {
    out: std::io::BufWriter<std::fs::File>,
    epoch: Instant,
    seq: u64,
    row: StreamRow,
}
fn ns(d: Duration) -> u64 {
    u64::try_from(d.as_nanos()).unwrap_or(u64::MAX)
}
fn us(ns: u64) -> f64 {
    ns as f64 / 1000.
}
impl StreamProbe {
    const HEAD: &'static str = "seq,t_ms,settle,steps,advance_us,disk_read_bytes,wait_us,\
gen_worker,gen_worker_us,gen_inline,gen_inline_us,stale,stale_gen_us,uploads,upload_us,\
upload_resident_bytes,upload_charged_bytes,upload_skipped,upload_failed,rejected,evicted,\
evicted_bytes,requested,queue_full,jobs_in_flight,active,charged_bytes,limit_bytes,pending,stopped\n";
    fn open() -> Option<Self> {
        use std::io::Write;
        let path = std::env::var_os("SKYARC_STREAM211").filter(|p| !p.is_empty())?;
        let opened = std::fs::File::create(&path).map(std::io::BufWriter::new);
        match opened.and_then(|mut out| out.write_all(Self::HEAD.as_bytes()).map(|()| out)) {
            Ok(out) => Some(Self {
                out,
                epoch: Instant::now(),
                seq: 0,
                row: StreamRow::default(),
            }),
            Err(e) => {
                eprintln!("SKYARC_STREAM211 {path:?}: {e}");
                None
            }
        }
    }
    #[allow(clippy::too_many_arguments)]
    fn emit(
        &mut self,
        settle: bool,
        steps: u32,
        began: Instant,
        jobs: usize,
        active: usize,
        bytes: u64,
        limit: u64,
        pending: bool,
        stopped: bool,
    ) -> std::io::Result<()> {
        use std::io::Write;
        let r = std::mem::take(&mut self.row);
        let t_ms = began.saturating_duration_since(self.epoch).as_secs_f64() * 1000.;
        writeln!(
            self.out,
            "{},{t_ms:.3},{},{steps},{:.1},0,{:.1},{},{:.1},{},{:.1},{},{:.1},{},{:.1},{},{},{},{},{},{},{},{},{},{jobs},{active},{bytes},{limit},{},{}",
            self.seq,
            u8::from(settle),
            us(ns(began.elapsed())),
            us(r.wait_ns),
            r.gen_worker,
            us(r.gen_worker_ns),
            r.gen_inline,
            us(r.gen_inline_ns),
            r.stale,
            us(r.stale_ns),
            r.uploads,
            us(r.upload_ns),
            r.upload_resident,
            r.upload_charged,
            r.upload_skipped,
            r.upload_failed,
            r.rejected,
            r.evicted,
            r.evicted_bytes,
            r.requested,
            r.queue_full,
            u8::from(pending),
            u8::from(stopped),
        )?;
        self.seq += 1;
        self.out.flush()
    }
}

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
    complete: Receiver<(usize, Mesh, Duration)>,
    jobs: HashSet<usize>,
    stopped: bool,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
    pub uploaded: (u32, u64),
    bytes: u64,
    limit: u64,
    probe: Option<StreamProbe>,
}
impl Stream {
    pub fn new(bake: world::lighting::Bake) -> Self {
        let probe = StreamProbe::open();
        // TILE04: the readiness probe also needs per-tile generation time.
        let timed = probe.is_some() || super::tile04::on();
        // O04: ticket ledger switch, observe only.
        let o04_on = super::o04::on();
        if o04_on {
            super::o04::stream_new();
        }
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        let worker = std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                // O04: the n-th receive on this FIFO channel is ticket q<n>.
                let mut o04_seq = 0_u64;
                while let Ok(id) = rx.recv() {
                    let o04_recv = o04_on.then(Instant::now);
                    if let Some(at) = o04_recv {
                        o04_seq += 1;
                        super::o04::received(o04_seq, id, at);
                    }
                    let o04_gen = o04_on.then(Instant::now);
                    let t = timed.then(Instant::now);
                    let m = world::detailed_map(id, bake, ATLAS);
                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());
                    let o04_made = o04_on.then(Instant::now);
                    // TILE04: observe only.
                    if super::tile04::on() {
                        super::tile04::generated(id, made);
                    }
                    let o04_hand = o04_on.then(Instant::now);
                    if tx.send((id, m, made)).is_err() {
                        break;
                    }
                    // O04: observe only.
                    if let (Some(gb), Some(ge), Some(hb)) = (o04_gen, o04_made, o04_hand) {
                        super::o04::handed(o04_seq, id, gb, ge, hb, Instant::now());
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
            probe,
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
            // TILE04: observe only, same order as the condition above.
            if super::tile04::on() {
                let why = if size == 0 {
                    "empty"
                } else if self.active.contains_key(&id) {
                    "resident"
                } else if self.active.len() >= SLOTS {
                    "slots"
                } else {
                    "budget"
                };
                super::tile04::skip(id, size, why);
            }
            // O04: observe only, same order as the condition above.
            if super::o04::on() {
                let why = if size == 0 {
                    "empty"
                } else if self.active.contains_key(&id) {
                    "resident"
                } else if self.active.len() >= SLOTS {
                    "slots"
                } else {
                    "budget"
                };
                super::o04::skip(id, size, why);
            }
            if let Some(p) = self.probe.as_mut() {
                p.row.upload_skipped += 1;
            }
            return;
        }
        let t = (self.probe.is_some() || super::tile04::on() || super::o04::on()).then(Instant::now);
        let uploaded = Geometry::upload(d, m);
        // O04: upload time only, before any probe writes.
        let o04_took = if super::o04::on() { t.map(|t| t.elapsed()) } else { None };
        if let (Some(p), Some(t)) = (self.probe.as_mut(), t) {
            p.row.upload_ns += ns(t.elapsed());
            match &uploaded {
                Ok(g) => {
                    p.row.uploads += 1;
                    p.row.upload_charged += size;
                    p.row.upload_resident += g.v.length() + g.i.length();
                }
                Err(_) => p.row.upload_failed += 1,
            }
        }
        // TILE04: observe only.
        if let (true, Some(t)) = (super::tile04::on(), t) {
            let resident = uploaded.as_ref().ok().map(|g| g.v.length() + g.i.length());
            super::tile04::uploaded(id, size, t.elapsed(), resident);
        }
        // O04: observe only.
        if super::o04::on() {
            super::o04::uploaded(id, size, o04_took, uploaded.is_ok());
        }
        match uploaded {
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
        let began = self.probe.is_some().then(Instant::now);
        let mut steps = 0_u32;
        if !self.stopped {
            self.step(d, tiles, p, v, settle);
            steps += 1;
            // Each further pass knows more tile costs, or has a smaller limit.
            while settle && self.pending() {
                self.step(d, tiles, p, v, true);
                steps += 1;
            }
        }
        if let Some(began) = began {
            self.report(settle, steps, began);
        }
        // TILE04: observe only.
        if super::tile04::on() {
            super::tile04::advance(&self.tile04_view(tiles, p, v), settle, steps);
        }
        // O04: observe only.
        if super::o04::on() {
            super::o04::advance(&self.candidates, settle, steps);
        }
    }
    fn report(&mut self, settle: bool, steps: u32, began: Instant) {
        let pending = self.pending();
        let (jobs, active) = (self.jobs.len(), self.active.len());
        let (bytes, limit, stopped) = (self.bytes, self.limit, self.stopped);
        let Some(p) = self.probe.as_mut() else {
            return;
        };
        let written = p.emit(
            settle, steps, began, jobs, active, bytes, limit, pending, stopped,
        );
        if let Err(e) = written {
            eprintln!("SKYARC_STREAM211 write failed, probe off: {e}");
            self.probe = None;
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
                if let Some(p) = self.probe.as_mut() {
                    p.row.evicted += 1;
                    p.row.evicted_bytes += self.costs[*id].unwrap_or(0);
                }
            }
            keep[*id]
        });
        let mut rejected = HashSet::new();
        // At most two uploads per frame. Settling waits for every queued job.
        let takes = if settle { self.jobs.len() } else { 2 };
        for _ in 0..takes {
            let waited = self.probe.is_some().then(Instant::now);
            let tile = if settle {
                self.complete.recv().map_err(|_| TryRecvError::Disconnected)
            } else {
                self.complete.try_recv()
            };
            // O04: take instant, before any probe work.
            let o04_take = (tile.is_ok() && super::o04::on()).then(Instant::now);
            if let (Some(p), Some(t)) = (self.probe.as_mut(), waited) {
                p.row.wait_ns += ns(t.elapsed());
            }
            let (id, m, made) = match tile {
                Ok(tile) => tile,
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return self.stop(),
            };
            self.jobs.remove(&id);
            // TILE04: observe only. keep[id] false means dropped as stale.
            if super::tile04::on() {
                super::tile04::complete(id, made, keep[id], cost(&m));
            }
            // O04: observe only. keep[id] false means dropped as stale.
            if let Some(at) = o04_take {
                super::o04::take(id, at, keep[id], cost(&m));
            }
            if let Some(p) = self.probe.as_mut() {
                p.row.gen_worker += 1;
                p.row.gen_worker_ns += ns(made);
                // Finished after leaving the plan: dropped, never written back.
                if !keep[id] {
                    p.row.stale += 1;
                    p.row.stale_ns += ns(made);
                }
            }
            if keep[id] {
                self.upload(d, id, m);
                if !self.active.contains_key(&id) {
                    rejected.insert(id);
                    if let Some(p) = self.probe.as_mut() {
                        p.row.rejected += 1;
                    }
                }
            }
        }
        for &(id, _) in &wanted {
            if self.active.contains_key(&id) || rejected.contains(&id) {
                continue;
            }
            if settle {
                let o04_t = super::o04::on().then(Instant::now); // O04
                let t = self.probe.is_some().then(Instant::now);
                let m = world::detailed_map(id, self.bake, ATLAS);
                // O04: observe only.
                if let Some(t0) = o04_t {
                    super::o04::inline(id, t0, Instant::now());
                }
                if let (Some(p), Some(t)) = (self.probe.as_mut(), t) {
                    p.row.gen_inline += 1;
                    p.row.gen_inline_ns += ns(t.elapsed());
                }
                self.upload(d, id, m);
            } else if !self.jobs.contains(&id) {
                // O04: bracket the real send. The call and its arms are unchanged.
                let o04_t = super::o04::on().then(Instant::now);
                let o04_sent = self.request.try_send(id);
                if let Some(t0) = o04_t {
                    let t1 = Instant::now();
                    let state = match &o04_sent {
                        Ok(()) => super::o04::Sent::Ok,
                        Err(TrySendError::Full(_)) => super::o04::Sent::Full,
                        Err(TrySendError::Disconnected(_)) => super::o04::Sent::Gone,
                    };
                    super::o04::send(id, t0, t1, state);
                }
                match o04_sent {
                    Ok(()) => {
                        if let Some(p) = self.probe.as_mut() {
                            p.row.requested += 1;
                        }
                    }
                    Err(TrySendError::Full(_)) => {
                        // TILE04: observe only.
                        if super::tile04::on() {
                            super::tile04::queue_full(id);
                        }
                        if let Some(p) = self.probe.as_mut() {
                            p.row.queue_full += 1;
                        }
                        break;
                    }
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

// TILE04 read-only views for the readiness probe (bench/render031/TILE04).
// Same predicate as step(). Never mutates the stream.
impl Stream {
    pub(super) fn tile04_sets(&self) -> (&HashSet<usize>, &[(usize, f32)]) {
        (&self.jobs, &self.candidates)
    }
    pub(super) fn tile04_budget(&self) -> (u64, u64, bool) {
        (self.bytes, self.limit, self.stopped)
    }
    pub(super) fn tile04_view(&self, tiles: &[Tile], p: Vec3, v: Vec3) -> super::tile04::StreamView<'_> {
        use super::tile04::{AHEAD, HOLD, NEAR};
        let future = p + v.clamp_length_max(430.) * 1.15;
        let planned: HashSet<usize> = self.candidates.iter().map(|c| c.0).collect();
        let mut wanted = Vec::with_capacity(planned.len());
        for t in tiles.iter().filter(|t| planned.contains(&t.id)) {
            let dist = (t.center - p).length();
            let ahead = (t.center - future).length();
            let mut why = 0_u8;
            if dist < DETAIL + 350. {
                why |= NEAR;
            }
            if ahead < DETAIL + 450. {
                why |= AHEAD;
            }
            if dist < DETAIL + 810. && self.active.contains_key(&t.id) {
                why |= HOLD;
            }
            wanted.push((t.id, why, dist, ahead));
        }
        let mut active: Vec<(usize, u64)> = (self.active.keys())
            .map(|&id| (id, self.costs[id].unwrap_or(0)))
            .collect();
        active.sort_unstable();
        super::tile04::StreamView {
            wanted,
            jobs: &self.jobs,
            active,
        }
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
