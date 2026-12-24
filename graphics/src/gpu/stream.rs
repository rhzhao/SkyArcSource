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
    complete: Receiver<(usize, Mesh)>,
    pending: HashSet<usize>,
    costs: [Option<u64>; TILE_COUNT],
    pub active: HashMap<usize, Geometry>,
    bytes: u64,
    peak: u64,
    loaded: usize,
    evicted: usize,
    misses: usize,
}
fn bytes(g: &Geometry) -> u64 {
    g.i.size() + g.v.size() + (g.stems.len() * 16) as u64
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
                while let Ok(id) = rx.recv() {
                    if tx.send((id, world::detailed_map(id, bake, atlas))).is_err() {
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
            bytes: 0,
            peak: 0,
            loaded: 0,
            evicted: 0,
            misses: 0,
        }
    }
    fn upload(&mut self, d: &w::Device, id: usize, m: Mesh) {
        let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
        let size = (m.vertices.len().saturating_sub(m.glass_start as usize) * 16
            + m.vertices.len() * std::mem::size_of::<world::Vertex>()
            + (m.indices.len() * width).next_multiple_of(4)) as u64;
        self.costs[id] = Some(if m.indices.is_empty() { 0 } else { size });
        if self.active.contains_key(&id)
            || self.active.len() >= SLOTS
            || self.bytes + size > LIMIT
            || m.indices.is_empty()
        {
            return;
        }
        let g = Geometry::upload(d, m);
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
                self.bytes -= bytes(g);
                self.evicted += 1;
                false
            } else {
                true
            }
        });
        let mut rejected = HashSet::new();
        for _ in 0..2 {
            let (id, m) = match self.complete.try_recv() {
                Ok(tile) => tile,
                Err(std::sync::mpsc::TryRecvError::Empty) => break,
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    panic!("terrain worker stopped")
                }
            };
            self.pending.remove(&id);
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
                self.upload(d, id, world::detailed_map(id, self.bake, self.atlas));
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
        format!("near_tiles={},uploads={},evictions={},resident_bytes={},peak_bytes={},limit_bytes={},fallback_tile_frames={}",self.active.len(),self.loaded,self.evicted,self.bytes,self.peak,LIMIT,self.misses)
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
