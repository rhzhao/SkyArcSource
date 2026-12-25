//! One terrain queue and one residency policy for Dev and native Metal.
//! Each instance owns a single survey, its atlas, lighting and worker.
//! No geometry, pending results or budget information cross scene boundaries.
use crate::world::{self, lighting::Bake, Mesh, Tile, Vertex, TILE_COUNT};
use glam::Vec3;
use std::{
    collections::{HashMap, HashSet},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        mpsc::{channel, sync_channel, Receiver, Sender, SyncSender, TryRecvError, TrySendError},
        Arc,
    },
};

#[cfg(feature = "dev")]
mod gaps;
#[cfg(feature = "dev")]
pub(crate) use gaps::View;

pub(crate) const SLOTS: usize = 168;
pub(crate) const DETAIL: f32 = 6400.;
const LIMIT: u64 = 112 * 1024 * 1024;
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;
const QUEUED: usize = 5;
// Leave one extra completion ready on slow frames. Keep the same single
// worker and five request slots. Never wait for the worker during flight.
const READY: usize = 3;
// Bound the work left to do on the render thread. Always allow a single
// large mesh through, so a complex shoreline cannot stall the queue. A
// finished buffer needs no copying here, but counts towards READY and LIMIT.
const BATCH_LIMIT: u64 = 4 * 1024 * 1024;
// Even with a held completion, never have more requests in flight than
// the old five queued, one generating and two completed.
const IN_FLIGHT: usize = QUEUED + 1 + 2;

pub(crate) trait Page: Sized + Send + 'static {
    type Device: ?Sized;
    fn load(device: &Self::Device, mesh: Mesh) -> Result<Self, String>;
    fn bytes(&self) -> u64;
}

/// Index 65535 restarts a primitive in Metal's 16-bit format, so a page that
/// uses it needs wide indices. Same rule as Dev.
pub(crate) fn small_indices(m: &Mesh) -> bool {
    m.vertices.len() < 65536 || (m.vertices.len() == 65536 && m.indices.iter().all(|&i| i < 65535))
}

/// Budget charge of a streamed tile, taken before unused vertices are dropped
/// so that residency never depends on the compaction.
/// Dev also keeps a 16 B sun-ray record per tree. The hardware path has
/// none, but charging for it keeps the same tiles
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
fn near_tile(id: usize, bake: Bake, atlas: Option<u8>, remap: &mut Vec<u32>) -> (u64, Mesh) {
    let mut m = world::detailed_map(id, bake, atlas);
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

// Every nonempty near mesh includes the original lattice when charged.
// Even without a size survey we can rule out the last sliver of space.
const MIN_CHARGE: u64 = LATTICE as u64 * STRIDE;

fn plan(wanted: &mut Vec<(usize, f32)>, costs: &[Option<u64>; TILE_COUNT], mut budget: u64) {
    wanted.retain(|(id, _)| match costs[*id] {
        None => budget >= MIN_CHARGE,
        Some(cost) if cost > 0 && cost <= budget => {
            budget -= cost;
            true
        }
        _ => false,
    });
    wanted.truncate(SLOTS);
}

struct ResultTile<G> {
    id: usize,
    // None acknowledges cancellation. Never charge a cancelled job as empty.
    payload: Option<(u64, Ready<G>)>,
}

enum Ready<G> {
    /// Upload on the caller of `advance`, as Dev always does.
    Mesh(Mesh),
    /// Finished by the worker while the budget had never been used up.
    Page(G),
    /// Finished by the worker at any time, on a lease from `STAGED`.
    Staged(G, Lease),
}

pub(crate) type Load<G> = Box<dyn Fn(Mesh) -> Result<G, String> + Send>;

/// Charge of finished pages waiting for admission, on top of `LIMIT`.
/// A tile that does not fit goes back to the caller as a mesh, as before.
const STAGED: u64 = 8 * 1024 * 1024;
/// Charge of old pages waiting for release. The rest is released in place.
const RETIRED: u64 = LIMIT / 2;

/// A byte allowance. One thread takes leases, any thread may return them, so
/// the check in `lease` can refuse too much but never exceed `cap`.
struct Gate {
    open: AtomicBool,
    held: AtomicU64,
    peak: AtomicU64,
    cap: u64,
}
impl Gate {
    fn new(cap: u64) -> Arc<Self> {
        Arc::new(Self {
            open: AtomicBool::new(true),
            held: AtomicU64::new(0),
            peak: AtomicU64::new(0),
            cap,
        })
    }
    fn lease(self: &Arc<Self>, size: u64) -> Option<Lease> {
        if !self.open.load(Ordering::Acquire)
            || self.held.load(Ordering::Acquire).saturating_add(size) > self.cap
        {
            return None;
        }
        let held = self.held.fetch_add(size, Ordering::AcqRel) + size;
        self.peak.fetch_max(held, Ordering::Relaxed);
        Some(Lease(self.clone(), size))
    }
    #[cfg(any(test, feature = "dev"))]
    fn usage(&self) -> (u64, u64) {
        (
            self.held.load(Ordering::Acquire),
            self.peak.load(Ordering::Relaxed),
        )
    }
}
/// Returned on drop, also when a page is refused, late or lost with its scene.
struct Lease(Arc<Gate>, u64);
impl Drop for Lease {
    fn drop(&mut self) {
        self.0.held.fetch_sub(self.1, Ordering::AcqRel);
    }
}

struct Staging<G> {
    load: Load<G>,
    gate: Arc<Gate>,
    room: Arc<Rooms>,
}
/// Budget left for each tile when the last plan reached it. Only a hint: a
/// tile that no longer fits would be copied for nothing, and one refused by an
/// old plan arrives as a mesh and is uploaded by the caller, never later.
type Rooms = [AtomicU64; TILE_COUNT];
fn stage<G>(
    s: &Staging<G>,
    size: u64,
    mesh: Mesh,
    wanted: &AtomicBool,
    room: &AtomicU64,
    again: impl FnOnce() -> Mesh,
) -> Ready<G> {
    // Do not copy a tile the camera has left or the budget will refuse. Its
    // charge is still reported.
    if size == 0 || !wanted.load(Ordering::Relaxed) || size > room.load(Ordering::Relaxed) {
        return Ready::Mesh(mesh);
    }
    let Some(lease) = s.gate.lease(size) else {
        return Ready::Mesh(mesh);
    };
    match (s.load)(mesh) {
        Ok(page) => Ready::Staged(page, lease),
        Err(e) => {
            eprintln!("Terrain worker copy: {e}, using the render thread");
            s.gate.open.store(false, Ordering::Release);
            drop(lease);
            Ready::Mesh(again())
        }
    }
}

/// Releases pages on its own thread, so that a long survey cannot hold them.
struct Retire<G> {
    // The page is dropped before its lease.
    queue: Sender<(Ready<G>, Lease)>,
    gate: Arc<Gate>,
}
impl<G: Send + 'static> Retire<G> {
    fn start() -> Option<Self> {
        let (queue, old) = channel::<(Ready<G>, Lease)>();
        let thread = std::thread::Builder::new()
            .name("skyarc-retire".into())
            .spawn(move || old.into_iter().for_each(drop));
        if let Err(e) = thread {
            eprintln!("Terrain release thread unavailable, releasing in place: {e}");
            return None;
        }
        Some(Self {
            queue,
            gate: Gate::new(RETIRED),
        })
    }
}
// A closed queue hands the item back and it is dropped right here.
fn discard<G>(retire: &Option<Retire<G>>, size: u64, item: Ready<G>) {
    if let Some(r) = retire {
        if let Some(lease) = r.gate.lease(size) {
            let _ = r.queue.send((item, lease));
            return;
        }
    }
    drop(item);
}

/// First fill only. The worker may load pages itself while everything it has
/// ever surveyed fits in the budget together. Evictions, rejections and
/// cancellations give nothing back, so ready, queued and active pages cannot
/// exceed the budget and the caller needs no shared counter. Once closed it
/// stays closed: completions are in order, so every early page is admitted or
/// freed before the first later mesh is uploaded.
#[cfg_attr(not(feature = "apple-native"), allow(dead_code))]
struct Cold<G> {
    load: Box<dyn Fn(Mesh) -> Result<G, String> + Send>,
    spare: u64,
    /// Shared with the stream, which may only close it.
    open: Arc<AtomicBool>,
}

fn finish<G>(
    cold: &mut Option<Cold<G>>,
    size: u64,
    mesh: Mesh,
    wanted: &AtomicBool,
    again: impl FnOnce() -> Mesh,
) -> Ready<G> {
    let Some(c) = cold else {
        return Ready::Mesh(mesh);
    };
    if size > c.spare {
        *cold = None;
        return Ready::Mesh(mesh);
    }
    // Charge a cancelled page too. It may be wanted again on arrival.
    c.spare -= size;
    if size == 0 || !wanted.load(Ordering::Relaxed) {
        return Ready::Mesh(mesh);
    }
    // Last check before allocating. Requests queued before the stream closed
    // the gate stop here, so only a page already past it can still arrive.
    if !c.open.load(Ordering::Acquire) {
        *cold = None;
        return Ready::Mesh(mesh);
    }
    match (c.load)(mesh) {
        Ok(page) => Ready::Page(page),
        Err(e) => {
            eprintln!("Terrain worker upload: {e}, using the render thread");
            *cold = None;
            Ready::Mesh(again())
        }
    }
}

pub(crate) struct Stream<G> {
    bake: Bake,
    atlas: Option<u8>,
    candidates: Vec<(usize, f32)>,
    request: SyncSender<usize>,
    complete: Receiver<ResultTile<G>>,
    // Closed for good by `close_early`. False from the start without `Cold`.
    early: Arc<AtomicBool>,
    // Both None unless started by `helped`.
    staging: Option<Arc<Gate>>,
    room: Option<Arc<Rooms>>,
    retire: Option<Retire<G>>,
    #[cfg(any(test, feature = "dev"))]
    staged: usize,
    // Retain at most one over-budget completion, still counted in jobs.
    batch: Vec<(usize, u64, Ready<G>)>,
    jobs: HashSet<usize>,
    wanted: Arc<[AtomicBool; TILE_COUNT]>,
    stopped: bool,
    costs: Box<[Option<u64>; TILE_COUNT]>,
    pub(crate) active: HashMap<usize, G>,
    // Pages and charge admitted this step, whichever thread wrote them.
    pub(crate) uploaded: (u32, u64),
    // Pre-compaction charge controls residency. The measured buffers are
    // smaller but do not buy additional tiles or a larger selection radius.
    bytes: u64,
    limit: u64,
    resident: u64,
    peak: u64,
    loaded: usize,
    evicted: usize,
    #[cfg(feature = "dev")]
    misses: usize,
    // Observes only. None without SKY259_D03G.
    #[cfg(feature = "dev")]
    gaps: gaps::Slot,
}
impl<G> Stream<G> {
    /// One way. Queued requests lose early loading too. At most one page, the
    /// one the worker is already writing, is still allocated by the worker.
    pub(crate) fn close_early(&self) {
        self.early.store(false, Ordering::Release);
    }
    /// Also one way, after a failure or for a scene that is gone. A settle
    /// does not need it: leases do not depend on what the caller loads.
    fn close_staging(&self) {
        if let Some(gate) = &self.staging {
            gate.open.store(false, Ordering::Release);
        }
    }
}
impl<G> Drop for Stream<G> {
    fn drop(&mut self) {
        // Do not start another early page for a scene that is gone.
        self.close_early();
        self.close_staging();
        for id in &self.jobs {
            self.wanted[*id].store(false, Ordering::Relaxed);
        }
    }
}
impl<G: Page> Stream<G> {
    /// Every page is uploaded by the caller of `advance`.
    #[cfg_attr(not(feature = "dev"), allow(dead_code))]
    pub(crate) fn new(bake: Bake, atlas: Option<u8>) -> Self {
        let limit = LIMIT;
        #[cfg(feature = "dev")]
        let limit = gaps::limit(limit);
        Self::start(bake, atlas, limit, None)
    }
    /// The worker loads the first fill with `load`, which must be safe to
    /// call off the render thread and must not submit GPU work.
    #[cfg_attr(not(feature = "apple-native"), allow(dead_code))]
    pub(crate) fn cold(
        bake: Bake,
        atlas: Option<u8>,
        load: impl Fn(Mesh) -> Result<G, String> + Send + 'static,
    ) -> Self {
        let load = Box::new(load);
        Self::start(
            bake,
            atlas,
            LIMIT,
            Some(Cold {
                load,
                spare: LIMIT,
                open: Arc::new(AtomicBool::new(true)),
            }),
        )
    }
    /// Same tiles, order and budget as `new`. With `load` the worker also
    /// fills the buffers. With `retire` another thread releases old pages.
    #[cfg_attr(not(feature = "dev"), allow(dead_code))]
    pub(crate) fn helped(
        bake: Bake,
        atlas: Option<u8>,
        load: Option<Load<G>>,
        retire: bool,
    ) -> Self {
        let limit = LIMIT;
        #[cfg(feature = "dev")]
        let limit = gaps::limit(limit);
        Self::launch(bake, atlas, limit, None, load, retire)
    }
    fn start(bake: Bake, atlas: Option<u8>, limit: u64, cold: Option<Cold<G>>) -> Self {
        Self::launch(bake, atlas, limit, cold, None, false)
    }
    fn launch(
        bake: Bake,
        atlas: Option<u8>,
        limit: u64,
        mut cold: Option<Cold<G>>,
        load: Option<Load<G>>,
        retire: bool,
    ) -> Self {
        let staging = load.map(|load| Staging {
            load,
            gate: Gate::new(STAGED),
            room: Arc::new(std::array::from_fn(|_| AtomicU64::new(0))),
        });
        let room = staging.as_ref().map(|s| s.room.clone());
        let gate = staging.as_ref().map(|s| s.gate.clone());
        let early = cold.as_ref().map(|c| c.open.clone()).unwrap_or_default();
        let (request, rx) = sync_channel::<usize>(QUEUED);
        let (tx, complete) = sync_channel(READY);
        let wanted = Arc::new(std::array::from_fn::<_, TILE_COUNT, _>(|_| {
            AtomicBool::new(false)
        }));
        let current = wanted.clone();
        let worker = std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                let mut remap = Vec::new();
                while let Ok(id) = rx.recv() {
                    // This is only a hint. Admission always checks the latest
                    // plan, even if the camera moves during mesh generation.
                    let payload = current[id].load(Ordering::Relaxed).then(|| {
                        let (size, mesh) = near_tile(id, bake, atlas, &mut remap);
                        let again = || near_tile(id, bake, atlas, &mut remap).1;
                        let ready = match &staging {
                            Some(s) => stage(s, size, mesh, &current[id], &s.room[id], again),
                            None => finish(&mut cold, size, mesh, &current[id], again),
                        };
                        (size, ready)
                    });
                    if tx.send(ResultTile { id, payload }).is_err() {
                        break;
                    }
                }
            });
        if let Err(ref e) = worker {
            eprintln!("Terrain worker unavailable, using base survey: {e}");
        }
        Self {
            bake,
            atlas,
            candidates: Vec::with_capacity(SLOTS),
            request,
            complete,
            early,
            staging: gate,
            room,
            retire: if retire { Retire::start() } else { None },
            #[cfg(any(test, feature = "dev"))]
            staged: 0,
            batch: Vec::with_capacity(READY),
            jobs: HashSet::with_capacity(IN_FLIGHT),
            wanted,
            stopped: worker.is_err(),
            costs: Box::new([None; TILE_COUNT]),
            active: HashMap::new(),
            uploaded: (0, 0),
            bytes: 0,
            limit,
            resident: 0,
            peak: 0,
            loaded: 0,
            evicted: 0,
            #[cfg(feature = "dev")]
            misses: 0,
            #[cfg(feature = "dev")]
            gaps: gaps::open(bake, atlas, limit),
        }
    }
    fn upload(&mut self, d: &G::Device, id: usize, size: u64, ready: Ready<G>) {
        self.costs[id] = Some(size);
        if size == 0
            || self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.bytes + size > self.limit
        {
            return discard(&self.retire, size, ready);
        }
        let page = match ready {
            Ready::Page(g) => Ok(g),
            Ready::Staged(g, lease) => {
                // From here on `bytes` pays for the page.
                drop(lease);
                #[cfg(any(test, feature = "dev"))]
                {
                    self.staged += 1;
                }
                Ok(g)
            }
            Ready::Mesh(m) => G::load(d, m),
        };
        match page {
            Ok(g) => {
                self.resident += g.bytes();
                self.peak = self.peak.max(self.resident);
                self.loaded += 1;
                self.bytes += size;
                self.active.insert(id, g);
                self.uploaded.0 += 1;
                self.uploaded.1 += size;
            }
            Err(e) => {
                eprintln!("Terrain tile {id}: {e}");
                self.limit = self.bytes;
                self.close_early();
                self.close_staging();
            }
        }
    }
    pub(crate) fn advance(
        &mut self,
        d: &G::Device,
        tiles: &[Tile],
        p: Vec3,
        v: Vec3,
        settle: bool,
    ) {
        self.uploaded = (0, 0);
        #[cfg(feature = "dev")]
        {
            if let Some(g) = &self.gaps {
                g.borrow_mut().begin(p, self.misses);
            }
        }
        if self.stopped {
            return;
        }
        self.step(d, tiles, p, v, settle);
        while settle && self.pending() {
            self.step(d, tiles, p, v, true);
        }
        #[cfg(feature = "dev")]
        {
            self.misses += tiles
                .iter()
                .filter(|t| {
                    (t.center - p).length_squared() < DETAIL * DETAIL
                        && !self.active.contains_key(&t.id)
                })
                .count();
        }
    }
    #[cfg(all(test, feature = "apple-native"))]
    pub(crate) fn simulate_disconnect(&mut self) {
        self.complete = sync_channel(1).1;
        self.jobs.insert(0);
    }
    #[cfg(all(test, feature = "apple-native"))]
    pub(crate) fn accounting(&self) -> (u64, u64, u64, bool) {
        (
            self.active.keys().map(|&id| self.costs[id].unwrap()).sum(),
            self.bytes,
            self.limit,
            self.stopped,
        )
    }
    fn stop(&mut self) {
        eprintln!("Terrain worker disconnected, retaining the last tiles and base survey");
        self.close_early();
        self.close_staging();
        self.stopped = true;
        self.jobs.clear();
        self.batch.clear();
        self.candidates.clear();
    }
    /// The same eviction as in `step`, but the pages leave this thread.
    fn retire_outside(&mut self, keep: &[bool; TILE_COUNT]) {
        let mut gone = [0; SLOTS];
        let mut count = 0;
        for &id in self.active.keys().filter(|&&id| !keep[id]) {
            gone[count] = id;
            count += 1;
        }
        for id in &gone[..count] {
            let g = self.active.remove(id).unwrap();
            let size = self.costs[*id].unwrap();
            self.bytes -= size;
            self.resident -= g.bytes();
            self.evicted += 1;
            discard(&self.retire, size, Ready::Page(g));
        }
    }
    #[cfg(all(test, feature = "dev"))]
    pub(crate) fn evictions(&self) -> usize {
        self.evicted
    }
    /// Return the number of completions admitted this step. A deferred page
    /// stays first in line. We learn its cost only when we can upload it so
    /// that we never evict an outer page one frame early.
    fn take_batch(&mut self, settle: bool, in_range: &[bool; TILE_COUNT]) -> Result<usize, ()> {
        debug_assert!(self.batch.len() <= 1);
        let mut charge = 0;
        // Bound the number drained even on a camera cut. Cancelled jobs
        // and pages outside the new view need no copy or admission slot.
        for i in 0..IN_FLIGHT {
            if self.jobs.is_empty()
                || self.batch.len() >= READY
                || (!settle && charge >= BATCH_LIMIT)
            {
                break;
            }
            if i != 0 || self.batch.is_empty() {
                let received = if settle {
                    self.complete.recv().map_err(|_| TryRecvError::Disconnected)
                } else {
                    self.complete.try_recv()
                };
                let item = match received {
                    Ok(item) => item,
                    Err(TryRecvError::Empty) => break,
                    Err(TryRecvError::Disconnected) => return Err(()),
                };
                let Some((size, ready)) = item.payload else {
                    self.jobs.remove(&item.id);
                    continue;
                };
                self.batch.push((item.id, size, ready));
            }
            let (id, size, ready) = self.batch.last().unwrap();
            if !in_range[*id] {
                self.jobs.remove(id);
                self.costs[*id] = Some(*size);
                if let Some((_, size, stale)) = self.batch.pop() {
                    discard(&self.retire, size, stale);
                }
                continue;
            }
            if matches!(ready, Ready::Mesh(_)) {
                if !settle && charge > 0 && charge + size > BATCH_LIMIT {
                    return Ok(self.batch.len() - 1);
                }
                charge += size;
            }
            self.jobs.remove(id);
            self.costs[*id] = Some(*size);
        }
        Ok(self.batch.len())
    }
    fn step(&mut self, d: &G::Device, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {
        let future = p + v.clamp_length_max(430.) * 1.15;
        let mut wanted = std::mem::take(&mut self.candidates);
        wanted.clear();
        let mut keep = [false; TILE_COUNT];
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
                keep[t.id] = true;
                wanted.push((t.id, dist.min(ahead + 0.17 * dist)));
            }
        }
        wanted.sort_unstable_by(|a, b| a.1.total_cmp(&b.1));

        // Discover the real costs BEFORE allocating GPU buffers. A new near
        // tile can now replace an outer one on the same frame. The old order
        // rejected it and had to generate the very same mesh again.
        let count = match self.take_batch(settle, &keep) {
            Ok(count) => count,
            Err(()) => return self.stop(),
        };
        let step_limit = self.limit;
        #[cfg(feature = "dev")]
        {
            if let Some(g) = &self.gaps {
                g.borrow_mut().planned(&wanted, &self.costs, step_limit);
            }
        }
        plan(&mut wanted, &self.costs, step_limit);
        if let Some(room) = &self.room {
            // Written before a new tile is requested below.
            let mut left = step_limit;
            for &(id, _) in &wanted {
                room[id].store(left, Ordering::Relaxed);
                left -= self.costs[id].unwrap_or(0);
            }
        }
        keep.fill(false);
        for &(id, _) in &wanted {
            keep[id] = true;
        }
        #[cfg(feature = "dev")]
        {
            if let Some(g) = &self.gaps {
                let mut g = g.borrow_mut();
                g.checked(&wanted);
                // Every page outside the plan goes below, on either path.
                for &id in self.active.keys().filter(|&&id| !keep[id]) {
                    g.evicted(id);
                }
            }
        }
        for &id in &self.jobs {
            self.wanted[id].store(keep[id], Ordering::Relaxed);
        }
        if self.retire.is_some() {
            self.retire_outside(&keep);
        } else {
            self.active.retain(|id, g| {
                if !keep[*id] {
                    self.bytes -= self.costs[*id].unwrap();
                    self.resident -= g.bytes();
                    self.evicted += 1;
                }
                keep[*id]
            });
        }
        let mut ready = std::mem::take(&mut self.batch);
        for (id, size, page) in ready.drain(..count) {
            if keep[id] {
                self.upload(d, id, size, page);
            } else {
                discard(&self.retire, size, page);
            }
        }
        self.batch = ready;
        if self.limit < step_limit {
            // Allocation failed. Replan under the new limit before issuing
            // any more work. A synchronous caller loops through step again.
            for &id in &self.jobs {
                self.wanted[id].store(false, Ordering::Relaxed);
            }
            self.candidates = wanted;
            return;
        }
        if settle && !self.jobs.is_empty() {
            // Drain the queue in bounded batches before building synchronous
            // pages. Do not keep all queued meshes in memory or build twice.
            self.candidates = wanted;
            return;
        }
        let mut remap = Vec::new();
        for &(id, _) in &wanted {
            if self.active.contains_key(&id) {
                continue;
            }
            if settle {
                // No job is running here. The worker never sees this page.
                self.close_early();
                let (size, m) = near_tile(id, self.bake, self.atlas, &mut remap);
                self.upload(d, id, size, Ready::Mesh(m));
                if self.limit < step_limit {
                    break;
                }
            } else if self.jobs.len() >= IN_FLIGHT {
                break;
            } else if !self.jobs.contains(&id) {
                self.wanted[id].store(true, Ordering::Relaxed);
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
    pub(crate) fn pending(&self) -> bool {
        !self.stopped
            && (!self.jobs.is_empty()
                || self
                    .candidates
                    .iter()
                    .any(|(id, _)| !self.active.contains_key(id)))
    }
    /// D03G. The view is only built when gaps are being recorded.
    #[cfg(feature = "dev")]
    pub(crate) fn note_view(&self, tiles: &[Tile], view: impl FnOnce() -> View) {
        if let Some(g) = &self.gaps {
            g.borrow_mut().scan(self, tiles, &view());
        }
    }
    #[cfg(feature = "dev")]
    pub(crate) fn stats(&self) -> String {
        let mut s = format!("near_tiles={},uploads={},evictions={},resident_bytes={},peak_bytes={},limit_bytes={},fallback_tile_frames={},charged_bytes={}",self.active.len(),self.loaded,self.evicted,self.resident,self.peak,LIMIT,self.misses,self.bytes);
        if let Some(g) = &self.staging {
            let (held, peak) = g.usage();
            s += &format!(",staged_pages={},staged_bytes={held},staged_peak={peak}", self.staged);
        }
        if let Some(r) = &self.retire {
            let (held, peak) = r.gate.usage();
            s += &format!(",retiring_bytes={held},retiring_peak={peak}");
        }
        s
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const ATLAS: Option<u8> = Some(127);

    #[test]
    fn known_costs_evict_far_tiles_and_stop_impossible_retries() {
        let mut costs = [None; TILE_COUNT];
        for (id, size) in [12, 5, 0, 6, 2, 6].into_iter().enumerate() {
            costs[id] = Some(size * MIN_CHARGE);
        }
        let mut wanted: Vec<_> = (0..7).map(|i| (i, i as f32)).collect();
        plan(&mut wanted, &costs, 11 * MIN_CHARGE);
        assert_eq!(wanted.iter().map(|x| x.0).collect::<Vec<_>>(), [1, 3]);
        let mut moved = vec![(4, 1.), (1, 2.), (3, 3.)];
        plan(&mut moved, &costs, 11 * MIN_CHARGE);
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

    // Bytes alive in all fake pages of one test, and their highest total.
    #[derive(Default)]
    struct Gauge(std::sync::Mutex<(u64, u64)>);
    struct Fake(Arc<Gauge>, u64, Mesh);
    impl Fake {
        fn new(gauge: &Arc<Gauge>, m: Mesh) -> Self {
            let size = cost(&m);
            let mut g = gauge.0.lock().unwrap();
            g.0 += size;
            g.1 = g.1.max(g.0);
            Self(gauge.clone(), size, m)
        }
    }
    impl Drop for Fake {
        fn drop(&mut self) {
            self.0 .0.lock().unwrap().0 -= self.1;
        }
    }
    impl Page for Fake {
        type Device = Arc<Gauge>;
        fn load(d: &Arc<Gauge>, m: Mesh) -> Result<Self, String> {
            Ok(Self::new(d, m))
        }
        fn bytes(&self) -> u64 {
            self.1
        }
    }

    #[test]
    fn early_pages_spend_the_budget_once_and_then_stop() {
        let made = Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let start = |spare, fail: bool| {
            let made = made.clone();
            Some(Cold {
                load: Box::new(move |m: Mesh| -> Result<u32, String> {
                    made.fetch_add(1, Ordering::Relaxed);
                    if fail {
                        Err("full".into())
                    } else {
                        Ok(m.cut)
                    }
                }),
                spare,
                open: Arc::new(AtomicBool::new(true)),
            })
        };
        let mesh = || Mesh {
            cut: 7,
            ..Default::default()
        };
        let (yes, no) = (AtomicBool::new(true), AtomicBool::new(false));
        let unused = || -> Mesh { panic!("surveyed twice") };
        let mut cold = start(10, false);
        assert!(matches!(
            finish(&mut cold, 4, mesh(), &yes, unused),
            Ready::Page(7)
        ));
        // Cancelled and empty pages are not allocated, the former still counts.
        assert!(matches!(
            finish(&mut cold, 4, mesh(), &no, unused),
            Ready::Mesh(_)
        ));
        assert!(matches!(
            finish(&mut cold, 0, mesh(), &yes, unused),
            Ready::Mesh(_)
        ));
        assert_eq!(cold.as_ref().unwrap().spare, 2);
        // The first page that does not fit closes the path for smaller ones.
        assert!(matches!(
            finish(&mut cold, 3, mesh(), &yes, unused),
            Ready::Mesh(_)
        ));
        assert!(cold.is_none());
        assert!(matches!(
            finish(&mut cold, 1, mesh(), &yes, unused),
            Ready::Mesh(_)
        ));
        assert_eq!(made.load(Ordering::Relaxed), 1);
        // A failed allocation hands the same survey to the render thread.
        let mut cold = start(10, true);
        let Ready::Mesh(m) = finish(&mut cold, 4, mesh(), &yes, mesh) else {
            panic!("failed page delivered")
        };
        assert!(m.cut == 7 && cold.is_none());
        assert_eq!(made.load(Ordering::Relaxed), 2);
    }

    #[test]
    fn ready_and_active_pages_share_one_budget() {
        // Small enough to close the early path within a dozen tiles or so.
        const SMALL: u64 = 24 * 1024 * 1024;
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
        let gauge = Arc::new(Gauge::default());
        let (device, early) = (gauge.clone(), Arc::new(AtomicBool::new(false)));
        let seen = early.clone();
        let load: Box<dyn Fn(Mesh) -> Result<Fake, String> + Send> = Box::new(move |m| {
            seen.store(true, Ordering::Relaxed);
            Ok(Fake::new(&device, m))
        });
        let open = Arc::new(AtomicBool::new(true));
        let cold = Some(Cold {
            load,
            spare: SMALL,
            open,
        });
        let mut s = Stream::<Fake>::start(Bake::Survey, ATLAS, SMALL, cold);
        let home = Vec3::new(-825., 534., -2490.);
        let start = std::time::Instant::now();
        let step = |s: &mut Stream<Fake>, p: Vec3| {
            assert!(start.elapsed().as_secs() < 30, "worker did not converge");
            s.advance(&gauge, &tiles, p, Vec3::ZERO, false);
            assert!(!s.stopped && s.bytes <= SMALL);
            std::thread::sleep(std::time::Duration::from_millis(2));
        };
        while s.loaded == 0 {
            step(&mut s, home);
        }
        assert!(early.load(Ordering::Relaxed));
        let mut remap = Vec::new();
        for (&id, page) in &s.active {
            let (_, m) = near_tile(id, Bake::Survey, ATLAS, &mut remap);
            assert_eq!(raw(&page.2.vertices), raw(&m.vertices), "{id}");
            assert_eq!(page.2.indices, m.indices, "{id}");
        }
        // Leave before the first fill is complete, then return and finish it.
        for _ in 0..60 {
            step(&mut s, home.with_x(9000.));
        }
        step(&mut s, home);
        while s.pending() {
            step(&mut s, home);
        }
        assert!(!s.active.is_empty());
        s.advance(&gauge, &tiles, home.with_x(9000.), Vec3::ZERO, true);
        assert!(!s.pending() && !s.early.load(Ordering::Relaxed));
        let (_, peak) = *gauge.0.lock().unwrap();
        assert!(peak <= SMALL, "{peak} of {SMALL} B at once");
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
            let (size, new) = near_tile(id, Default::default(), ATLAS, &mut remap);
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
    // Synchronous fixtures inject completions using the real admission
    // channel. No renderer, GPU device or wall-clock assumptions.
    struct FakePage;
    impl Page for FakePage {
        type Device = bool;
        fn load(fail: &bool, _: Mesh) -> Result<Self, String> {
            if *fail {
                Err("injected failure".into())
            } else {
                Ok(Self)
            }
        }
        fn bytes(&self) -> u64 {
            MIN_CHARGE
        }
    }
    fn view(ids: &[usize]) -> Vec<Tile> {
        ids.iter()
            .enumerate()
            .map(|(rank, &id)| Tile {
                id,
                center: Vec3::X * (rank as f32 * 10. + 1.),
                radius: 1.,
                reach: f32::INFINITY,
                far: 0..0,
            })
            .collect()
    }
    fn inject(s: &mut Stream<FakePage>, pages: &[(usize, Option<u64>)]) {
        let (tx, rx) = sync_channel(pages.len());
        s.complete = rx;
        for &(id, bytes) in pages {
            assert!(s.jobs.insert(id));
            tx.send(ResultTile {
                id,
                payload: bytes.map(|b| (b, Ready::Mesh(Mesh::default()))),
            })
            .unwrap();
        }
    }
    #[test]
    fn prepared_pages_still_pay_residency_but_do_not_delay_copies() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        let (tx, rx) = sync_channel(READY);
        s.complete = rx;
        s.limit = 2 * BATCH_LIMIT + MIN_CHARGE;
        for (id, size, page) in [
            (0, BATCH_LIMIT, Ready::Page(FakePage)),
            (1, BATCH_LIMIT, Ready::Page(FakePage)),
            (2, MIN_CHARGE, Ready::Mesh(Mesh::default())),
        ] {
            s.jobs.insert(id);
            tx.send(ResultTile {
                id,
                payload: Some((size, page)),
            })
            .unwrap();
        }
        s.advance(&false, &view(&[0, 1, 2]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (3, s.limit));
        assert_eq!((s.bytes, s.active.len()), (s.limit, 3));
        assert!(!s.pending());
    }
    // Quick to survey, and never empty.
    const LAND: [usize; 5] = [977, 930, 929, 1170, 1075];
    #[test]
    fn failed_upload_stops_early_loading_of_queued_requests() {
        let (entered, inside) = std::sync::mpsc::channel();
        let (release, hold) = std::sync::mpsc::channel::<()>();
        let mut s = Stream::<FakePage>::cold(Bake::Survey, ATLAS, move |_| {
            let _ = entered.send(());
            let _ = hold.recv();
            Ok(FakePage)
        });
        s.advance(&false, &view(&LAND), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.jobs.len(), LAND.len());
        // The first page is past the gate, the other four are in the queue
        // and stay wanted. Now the render thread runs out of memory.
        let wait = std::time::Duration::from_secs(30);
        inside.recv_timeout(wait).unwrap();
        s.upload(&true, 0, MIN_CHARGE, Ready::Mesh(Mesh::default()));
        assert_eq!(s.limit, 0);
        drop(release);
        for (i, id) in LAND.into_iter().enumerate() {
            let tile = s.complete.recv_timeout(wait).unwrap();
            let (size, ready) = tile.payload.unwrap();
            assert!(tile.id == id && size > 0);
            assert_eq!(matches!(ready, Ready::Page(_)), i == 0, "{id}");
        }
        assert!(inside.try_recv().is_err(), "loaded after the gate closed");
    }
    #[test]
    fn settling_disconnecting_and_dropping_close_early_loading() {
        let start = || {
            let s = Stream::<FakePage>::cold(Bake::Survey, ATLAS, |_| Ok(FakePage));
            let gate = s.early.clone();
            assert!(gate.load(Ordering::Relaxed));
            (s, gate)
        };
        let tiles = view(&LAND[..1]);
        let (mut s, gate) = start();
        s.advance(&false, &tiles, Vec3::ZERO, Vec3::ZERO, true);
        assert!(!gate.load(Ordering::Relaxed) && s.active.len() == 1);
        let (mut s, gate) = start();
        inject(&mut s, &[]);
        s.jobs.insert(LAND[0]);
        s.advance(&false, &tiles, Vec3::ZERO, Vec3::ZERO, false);
        assert!(!gate.load(Ordering::Relaxed) && s.stopped);
        let (s, gate) = start();
        drop(s);
        assert!(!gate.load(Ordering::Relaxed));
        // Dev never opens it.
        let s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        assert!(!s.early.load(Ordering::Relaxed));
    }
    #[test]
    fn completed_inner_page_replaces_outer_in_the_same_frame() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        s.limit = 2 * MIN_CHARGE;
        s.upload(&false, 1, 2 * MIN_CHARGE, Ready::Mesh(Mesh::default()));
        inject(&mut s, &[(0, Some(MIN_CHARGE))]);
        s.advance(&false, &view(&[0, 1]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (1, MIN_CHARGE));
        assert!(s.active.contains_key(&0) && !s.active.contains_key(&1));
        assert_eq!((s.bytes, s.resident), (MIN_CHARGE, MIN_CHARGE));
        assert_eq!((s.evicted, s.loaded), (1, 2));
        assert!(!s.pending());
        s.advance(&false, &view(&[0, 1]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (0, 0));
    }
    #[test]
    fn cut_drops_late_meshes_and_cancelled_jobs_do_not_mark_empty() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        inject(&mut s, &[(0, None), (1, Some(MIN_CHARGE)), (2, Some(0))]);
        s.advance(&false, &view(&[2]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (0, 0));
        assert_eq!(&s.costs[..3], &[None, Some(MIN_CHARGE), Some(0)]);
        assert!(s.active.is_empty() && !s.pending());
        let mut retry = vec![(0, 0.), (1, 1.), (2, 2.)];
        plan(&mut retry, &s.costs, MIN_CHARGE);
        assert_eq!(retry, vec![(0, 0.), (1, 1.)]);
        plan(&mut retry, &s.costs, MIN_CHARGE - 1);
        assert!(retry.is_empty());
    }
    #[test]
    fn deferred_mesh_is_accounted_once_and_large_meshes_make_progress() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        let big = BATCH_LIMIT + 1;
        inject(
            &mut s,
            &[(0, Some(MIN_CHARGE)), (1, Some(big)), (2, Some(MIN_CHARGE))],
        );
        let tiles = view(&[0, 1, 2]);
        for expected in [MIN_CHARGE, big, MIN_CHARGE] {
            s.advance(&false, &tiles, Vec3::ZERO, Vec3::ZERO, false);
            assert_eq!(s.uploaded, (1, expected));
            assert_eq!(
                s.bytes,
                s.active.keys().map(|&id| s.costs[id].unwrap()).sum::<u64>()
            );
            assert_eq!(s.active.len() + s.jobs.len(), 3);
        }
        assert_eq!(s.loaded, 3);
        assert!(s.batch.is_empty() && !s.pending());
    }
    #[test]
    fn small_batch_accepts_three_and_a_cut_cannot_install_deferred_work() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        let small = MIN_CHARGE;
        inject(
            &mut s,
            &[(0, Some(small)), (1, Some(small)), (2, Some(small))],
        );
        s.advance(&false, &view(&[0, 1, 2]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (3, 3 * small));
        assert!(!s.pending());
        inject(&mut s, &[(3, Some(small)), (4, Some(BATCH_LIMIT))]);
        s.advance(&false, &view(&[3, 4]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (1, small));
        assert!(s.pending() && s.costs[4].is_none());
        s.advance(&false, &[], Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!((s.bytes, s.resident, s.uploaded), (0, 0, (0, 0)));
        assert!(!s.pending());
    }
    #[test]
    fn cut_frees_the_entire_copy_budget_for_new_pages() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        let small = MIN_CHARGE;
        inject(
            &mut s,
            &[
                (0, Some(small)),
                (1, Some(BATCH_LIMIT)),
                (2, None),
                (3, Some(small)),
                (4, Some(small)),
                (5, Some(small)),
            ],
        );
        s.advance(&false, &view(&[0, 1]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.batch.len(), 1);
        s.advance(&false, &view(&[3, 4, 5]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!(s.uploaded, (3, 3 * small));
        assert!(!s.pending() && s.batch.is_empty());
        assert_eq!(s.costs[1], Some(BATCH_LIMIT));
        assert_eq!(s.costs[2], None);
    }
    #[test]
    fn allocation_failure_invalidates_the_plan_immediately() {
        let tiles = view(&LAND[..2]);
        for settle in [true, false] {
            let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
            inject(&mut s, &[(LAND[0], Some(MIN_CHARGE))]);
            s.step(&true, &tiles, Vec3::ZERO, Vec3::ZERO, settle);
            assert!(s.jobs.is_empty() && s.costs[LAND[1]].is_none());
            assert_eq!(s.limit, 0);
            s.advance(&false, &tiles, Vec3::ZERO, Vec3::ZERO, true);
            assert!(!s.pending());
        }
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        s.step(&true, &tiles, Vec3::ZERO, Vec3::ZERO, true);
        assert!(s.costs[LAND[0]].is_some() && s.costs[LAND[1]].is_none());
    }
    #[test]
    fn allocation_failure_converges_to_a_stable_fallback() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        inject(&mut s, &[(1, Some(MIN_CHARGE))]);
        s.advance(&true, &view(&[1]), Vec3::ZERO, Vec3::ZERO, true);
        assert_eq!((s.limit, s.bytes, s.loaded), (0, 0, 0));
        assert!(!s.pending() && !s.stopped && s.active.is_empty());
    }
    // D03. The real worker and survey, with fake buffers that count bytes.
    fn d03_map() -> Vec<Tile> {
        (0..TILE_COUNT)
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
            .collect()
    }
    #[test]
    fn d03_cuts_and_reversals_settle_on_the_same_land() {
        const SMALL: u64 = 24 * 1024 * 1024;
        let tiles = d03_map();
        let home = Vec3::new(-825., 534., -2490.);
        let nearby = |s: &Stream<Fake>| {
            let mut ids: Vec<_> = s.active.keys().copied().collect();
            // Beyond DETAIL a tile may stay because it was already there.
            ids.retain(|&id| (tiles[id].center - home).length() < DETAIL);
            ids.sort_unstable();
            ids
        };
        let plain = Arc::new(Gauge::default());
        let mut fresh = Stream::<Fake>::start(Bake::Survey, ATLAS, SMALL, None);
        fresh.advance(&plain, &tiles, home, Vec3::ZERO, true);
        for (copy, retire) in [(true, false), (false, true), (true, true)] {
            let gauge = Arc::new(Gauge::default());
            let device = gauge.clone();
            let load: Load<Fake> = Box::new(move |m| Ok(Fake::new(&device, m)));
            let load = copy.then_some(load);
            let mut s = Stream::launch(Bake::Survey, ATLAS, SMALL, None, load, retire);
            let start = std::time::Instant::now();
            let step = |s: &mut Stream<Fake>, p: Vec3, v: Vec3| {
                assert!(start.elapsed().as_secs() < 60, "worker did not converge");
                s.advance(&gauge, &tiles, p, v, false);
                assert!(!s.stopped && s.bytes <= SMALL);
                assert_eq!(
                    s.bytes,
                    s.active.keys().map(|&id| s.costs[id].unwrap()).sum::<u64>()
                );
                std::thread::sleep(std::time::Duration::from_millis(2));
            };
            while s.loaded < 3 {
                step(&mut s, home, Vec3::ZERO);
            }
            for n in 0..90 {
                // Cut away and back, then turn around every fifth step.
                let p = if n / 15 % 2 == 0 { home.with_x(9000.) } else { home };
                let v = Vec3::X * if n / 5 % 2 == 0 { 430. } else { -430. };
                step(&mut s, p, v);
            }
            step(&mut s, home, Vec3::ZERO);
            while s.pending() {
                step(&mut s, home, Vec3::ZERO);
            }
            assert!(s.evicted > 0);
            assert_eq!(s.staging.is_some(), copy);
            if let Some(gate) = &s.staging {
                assert!(s.staged > 0 && gate.usage().1 <= STAGED);
                assert_eq!(gate.usage().0, 0, "a lease outlived its page");
            }
            s.advance(&gauge, &tiles, home, Vec3::ZERO, true);
            if let Some(gate) = &s.staging {
                assert!(gate.open.load(Ordering::Relaxed), "a settle must not close it");
            }
            assert_eq!(nearby(&s), nearby(&fresh));
            for id in nearby(&s) {
                let (a, b) = (&s.active[&id].2, &fresh.active[&id].2);
                assert_eq!(raw(&a.vertices), raw(&b.vertices), "{id}");
                assert_eq!(a.indices, b.indices, "{id}");
            }
            let extra = u64::from(copy) * STAGED + u64::from(retire) * RETIRED;
            let peak = gauge.0.lock().unwrap().1;
            assert!(peak <= SMALL + extra, "{peak}");
            // Worker and release thread give everything back, once.
            drop(s);
            while gauge.0.lock().unwrap().0 != 0 {
                assert!(start.elapsed().as_secs() < 60, "pages leaked");
                std::thread::sleep(std::time::Duration::from_millis(2));
            }
        }
    }
    #[test]
    fn d03_cancelled_oversized_and_failed_copies_return_the_mesh() {
        let made = Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let staging = |cap, fail: bool| {
            let made = made.clone();
            Staging::<u32> {
                load: Box::new(move |m| {
                    made.fetch_add(1, Ordering::Relaxed);
                    if fail { Err("full".into()) } else { Ok(m.cut) }
                }),
                gate: Gate::new(cap),
                room: Arc::new(std::array::from_fn(|_| AtomicU64::new(0))),
            }
        };
        let mesh = || Mesh { cut: 7, ..Default::default() };
        let unused = || -> Mesh { panic!("surveyed twice") };
        let (yes, no) = (AtomicBool::new(true), AtomicBool::new(false));
        let (room, tight) = (AtomicU64::new(100), AtomicU64::new(3));
        let s = staging(10, false);
        assert!(matches!(stage(&s, 4, mesh(), &no, &room, unused), Ready::Mesh(_)));
        assert!(matches!(stage(&s, 0, mesh(), &yes, &room, unused), Ready::Mesh(_)));
        assert!(matches!(stage(&s, 11, mesh(), &yes, &room, unused), Ready::Mesh(_)));
        // The plan has no room for it.
        assert!(matches!(stage(&s, 4, mesh(), &yes, &tight, unused), Ready::Mesh(_)));
        assert_eq!((made.load(Ordering::Relaxed), s.gate.usage()), (0, (0, 0)));
        let first = stage(&s, 6, mesh(), &yes, &room, unused);
        assert!(matches!(first, Ready::Staged(7, _)));
        // Full, and open again as soon as the first page is gone.
        assert!(matches!(stage(&s, 5, mesh(), &yes, &room, unused), Ready::Mesh(_)));
        discard(&None, 6, first);
        let second = stage(&s, 5, mesh(), &yes, &room, unused);
        assert!(matches!(second, Ready::Staged(7, _)));
        drop(second);
        assert_eq!(s.gate.usage(), (0, 6));
        s.gate.open.store(false, Ordering::Release);
        assert!(matches!(stage(&s, 1, mesh(), &yes, &room, unused), Ready::Mesh(_)));
        let s = staging(10, true);
        let Ready::Mesh(m) = stage(&s, 4, mesh(), &yes, &room, mesh) else {
            panic!("failed page delivered")
        };
        assert_eq!((m.cut, s.gate.usage().0), (7, 0));
        assert!(!s.gate.open.load(Ordering::Relaxed));
    }
    fn d03_inject(s: &mut Stream<FakePage>, gate: &Arc<Gate>, ids: &[usize]) {
        let (tx, rx) = sync_channel(ids.len());
        s.complete = rx;
        for &id in ids {
            assert!(s.jobs.insert(id));
            let page = Ready::Staged(FakePage, gate.lease(MIN_CHARGE).unwrap());
            tx.send(ResultTile { id, payload: Some((MIN_CHARGE, page)) }).unwrap();
        }
    }
    #[test]
    fn d03_late_arrivals_are_freed_and_wanted_ones_admitted_once() {
        let gate = Gate::new(STAGED);
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        s.staging = Some(gate.clone());
        // Finished for the old view, received after the cut.
        d03_inject(&mut s, &gate, &[0, 1]);
        s.advance(&false, &view(&[]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!((s.uploaded, s.active.len(), s.bytes), ((0, 0), 0, 0));
        assert_eq!(gate.usage().0, 0);
        assert!(!s.pending() && s.costs[0] == Some(MIN_CHARGE));
        // In range, but nearer tiles use up the budget first.
        s.limit = 2 * MIN_CHARGE;
        d03_inject(&mut s, &gate, &[0, 1, 2]);
        s.advance(&false, &view(&[0, 1, 2]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!((s.uploaded, s.staged), ((2, 2 * MIN_CHARGE), 2));
        assert!(!s.active.contains_key(&2) && !s.pending());
        assert_eq!(gate.usage().0, 0);
        s.advance(&false, &view(&[0, 1, 2]), Vec3::ZERO, Vec3::ZERO, false);
        assert_eq!((s.uploaded, s.loaded), ((0, 0), 2));
    }
    #[test]
    fn d03_the_plan_tells_the_worker_what_still_fits() {
        let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        let room: Arc<Rooms> = Arc::new(std::array::from_fn(|_| AtomicU64::new(0)));
        s.room = Some(room.clone());
        s.limit = 5 * MIN_CHARGE;
        inject(&mut s, &[(0, Some(2 * MIN_CHARGE)), (1, Some(MIN_CHARGE))]);
        s.advance(&false, &view(&[0, LAND[0], 1]), Vec3::ZERO, Vec3::ZERO, false);
        // An unknown tile sees what the nearer ones leave, active or not.
        let left = [0, LAND[0], 1].map(|id| room[id].load(Ordering::Relaxed) / MIN_CHARGE);
        assert_eq!(left, [5, 3, 3]);
        assert_eq!(s.bytes, 3 * MIN_CHARGE);
    }
    #[test]
    fn d03_failure_disconnect_and_drop_close_staging() {
        let start = || {
            let mut s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
            let gate = Gate::new(STAGED);
            s.staging = Some(gate.clone());
            (s, gate)
        };
        let closed = |g: &Gate| !g.open.load(Ordering::Relaxed);
        let (mut s, gate) = start();
        s.upload(&true, 0, MIN_CHARGE, Ready::Mesh(Mesh::default()));
        assert!(closed(&gate) && s.limit == 0);
        let (mut s, gate) = start();
        d03_inject(&mut s, &gate, &[]);
        s.jobs.insert(0);
        s.advance(&false, &view(&[0]), Vec3::ZERO, Vec3::ZERO, false);
        assert!(closed(&gate) && s.stopped);
        let (s, gate) = start();
        drop(s);
        assert!(closed(&gate));
        // Off by default.
        let s = Stream::<FakePage>::new(Bake::Survey, ATLAS);
        assert!(s.staging.is_none() && s.retire.is_none());
    }
    #[test]
    fn d03_releases_are_bounded_and_survive_a_lost_thread() {
        let gauge = Arc::new(Gauge::default());
        let page = || {
            let vertices = vec![vertex(0.); 3];
            let m = Mesh { vertices, indices: vec![0, 1, 2], ..Default::default() };
            Ready::Page(Fake::new(&gauge, m))
        };
        let alive = || gauge.0.lock().unwrap().0;
        let Ready::Page(one) = page() else { unreachable!() };
        let size = one.1;
        drop(one);
        let (queue, old) = channel();
        let gate = Gate::new(size);
        let retire = Some(Retire { queue, gate: gate.clone() });
        discard(&retire, size, page());
        assert_eq!((alive(), gate.usage().0), (size, size));
        // The allowance is spent, so the second page is released in place.
        discard(&retire, size, page());
        assert_eq!(alive(), size);
        drop(old.recv().unwrap());
        assert!(old.try_recv().is_err());
        assert_eq!((alive(), gate.usage().0), (0, 0));
        drop(old);
        discard(&retire, size, page());
        assert_eq!((alive(), gate.usage().0), (0, 0));
    }
    #[test]
    fn stale_completions_do_not_cross_scene_boundaries() {
        let mut old = Stream::<FakePage>::new(Bake::Night, None);
        inject(&mut old, &[(1, Some(MIN_CHARGE))]);
        let new = Stream::<FakePage>::new(Bake::Sun(true), ATLAS);
        drop(old);
        assert!(new.costs.iter().all(Option::is_none));
        assert!(new.active.is_empty() && !new.pending());
    }
}
