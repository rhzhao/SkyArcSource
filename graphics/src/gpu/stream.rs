//! Predictive terrain cache. One worker expands immutable survey data into
//! foreground geometry. Only the render thread touches the device.
use super::{w, world, Geometry, Mesh, Tile, Vec3};
use crate::world::TILE_COUNT;
use std::{
    collections::{HashMap, HashSet},
    sync::mpsc::{sync_channel, Receiver, SyncSender},
};
pub(super) const SLOTS: usize = 168;
const LIMIT: u64 = 112 * 1024 * 1024;
pub const DETAIL: f32 = 6400.;
pub struct Stream {
    atlas: Option<u8>,
    bake: world::lighting::Bake,
    candidates: Vec<(usize, f32)>,
    request: SyncSender<usize>,
    complete: Receiver<(usize, u64, Mesh)>,
    pending: HashSet<usize>,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
    // plan() and LIMIT count the survey's own size, so dropping unused
    // vertices never changes which tiles are resident. `bytes` is actual GPU occupancy.
    charged: u64,
    bytes: u64,
    peak: u64,
    loaded: usize,
    evicted: usize,
    misses: usize,
}
fn bytes(g: &Geometry) -> u64 {
    g.i.size() + g.v.size() + (g.stems.len() * 16) as u64
}
// Budget charge of a mesh. Shares Geometry::small_indices and 4-byte alignment with Geometry::page.
fn charge(m: &Mesh) -> u64 {
    if m.indices.is_empty() {
        return 0;
    }
    let width = if Geometry::small_indices(m) { 2 } else { 4 };
    (m.vertices.len().saturating_sub(m.glass_start as usize) * 16
        + m.vertices.len() * std::mem::size_of::<world::Vertex>()
        + (m.indices.len() * width).next_multiple_of(4)) as u64
}
// The 16 m corners every tile starts with, and its indices without shore or sea.
const LATTICE: usize = 65 * 65;
const PLAIN: usize = 64 * 64 * 6;
// A tile and its charge as surveyed. Both depend only on these arguments, which
// a Stream never changes, so neither a late result nor `costs` can be stale. A
// new time of day drops the Renderer with its Stream, worker and channels.
fn near_tile(
    id: usize,
    bake: world::lighting::Bake,
    atlas: Option<u8>,
    remap: &mut Vec<u32>,
) -> (u64, Mesh) {
    let mut m = world::detailed_map(id, bake, atlas);
    let cost = charge(&m);
    drop_unused(&mut m, remap);
    (cost, m)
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
// regenerate rejected outer tiles at display frequency (or per eye).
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
impl Stream {
    pub fn new(bake: world::lighting::Bake, atlas: Option<u8>) -> Self {
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                let mut remap = Vec::new();
                while let Ok(id) = rx.recv() {
                    let (cost, m) = near_tile(id, bake, atlas, &mut remap);
                    if tx.send((id, cost, m)).is_err() {
                        break;
                    }
                }
            })
            .expect("terrain worker");
        Self {
            bake,
            atlas,
            candidates: Vec::with_capacity(SLOTS),
            request,
            complete,
            pending: HashSet::new(),
            costs: [None; TILE_COUNT],
            active: HashMap::new(),
            charged: 0,
            bytes: 0,
            peak: 0,
            loaded: 0,
            evicted: 0,
            misses: 0,
        }
    }
    fn upload(&mut self, d: &w::Device, id: usize, cost: u64, m: Mesh) {
        self.costs[id] = Some(cost);
        if self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.charged + cost > LIMIT
            || m.indices.is_empty()
        {
            return;
        }
        let mut g = Geometry::upload(d, m);
        g.charge = cost;
        self.charged += g.charge;
        self.bytes += bytes(&g);
        self.peak = self.peak.max(self.bytes);
        self.active.insert(id, g);
        self.loaded += 1;
    }
    pub fn advance(&mut self, d: &w::Device, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {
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
        plan(&mut wanted, &self.costs, LIMIT);
        let mut keep = [false; TILE_COUNT];
        for &(id, _) in &wanted {
            keep[id] = true;
        }
        self.active.retain(|id, g| {
            if !keep[*id] {
                self.charged -= g.charge;
                self.bytes -= bytes(g);
                self.evicted += 1;
                false
            } else {
                true
            }
        });
        let mut rejected = HashSet::new();
        for _ in 0..2 {
            let (id, cost, m) = match self.complete.try_recv() {
                Ok(tile) => tile,
                Err(std::sync::mpsc::TryRecvError::Empty) => break,
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    panic!("terrain worker stopped")
                }
            };
            self.pending.remove(&id);
            if keep[id] {
                self.upload(d, id, cost, m);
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
                let (cost, m) = near_tile(id, self.bake, self.atlas, &mut remap);
                self.upload(d, id, cost, m);
            } else if !self.pending.contains(&id) {
                match self.request.try_send(id) {
                    Ok(()) => {}
                    Err(std::sync::mpsc::TrySendError::Full(_)) => break,
                    Err(std::sync::mpsc::TrySendError::Disconnected(_)) => {
                        panic!("terrain worker stopped")
                    }
                }
                self.pending.insert(id);
            }
        }
        self.candidates = wanted;
        self.misses += tiles
            .iter()
            .filter(|t| {
                (t.center - p).length_squared() < DETAIL * DETAIL
                    && !self.active.contains_key(&t.id)
            })
            .count();
    }
    // A rejected tile changes the following plan even if the last job just finished.
    pub(super) fn unsettled(&self) -> bool {
        !self.pending.is_empty() || self.candidates.iter().any(|(id, _)| !self.active.contains_key(id))
    }
    pub fn stats(&self) -> String {
        format!("near_tiles={},uploads={},evictions={},resident_bytes={},peak_bytes={},limit_bytes={},fallback_tile_frames={},charged_bytes={}",self.active.len(),self.loaded,self.evicted,self.bytes,self.peak,LIMIT,self.misses,self.charged)
    }
}

#[cfg(test)]
mod tests;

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
