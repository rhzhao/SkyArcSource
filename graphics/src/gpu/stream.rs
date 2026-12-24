//! Predictive terrain cache. One worker expands immutable survey data into
//! foreground geometry. Only the render thread touches the device.
use super::{w, world, Geometry, Mesh, Tile, Vec3};
use std::{
    collections::{HashMap, HashSet},
    sync::mpsc::{sync_channel, Receiver, SyncSender},
};
const SLOTS: usize = 88;
const LIMIT: u64 = 48 * 1024 * 1024;
pub const DETAIL: f32 = 4240.;
pub struct Stream {
    request: SyncSender<usize>,
    complete: Receiver<(usize, Mesh)>,
    pending: HashSet<usize>,
    costs: [Option<u64>; 1024],
    pub active: HashMap<usize, Geometry>,
    bytes: u64,
    peak: u64,
    loaded: usize,
    evicted: usize,
    misses: usize,
}
fn bytes(g: &Geometry) -> u64 {
    g.i.size() + g.v.size()
}
// Geometry cost is deterministic per survey tile. Upon discovering an
// oversized tile, replan in distance order on the next frame. Do not
// regenerate rejected outer tiles at display frequency (or per eye).
fn plan(wanted: &mut Vec<(usize, f32)>, costs: &[Option<u64>; 1024], mut budget: u64) {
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
    pub fn new() -> Self {
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                while let Ok(id) = rx.recv() {
                    if tx.send((id, world::detailed(id))).is_err() {
                        break;
                    }
                }
            })
            .expect("terrain worker");
        Self {
            request,
            complete,
            pending: HashSet::new(),
            costs: [None; 1024],
            active: HashMap::new(),
            bytes: 0,
            peak: 0,
            loaded: 0,
            evicted: 0,
            misses: 0,
        }
    }
    fn upload(&mut self, d: &w::Device, id: usize, m: Mesh) {
        let size =
            (m.vertices.len() * std::mem::size_of::<world::Vertex>() + m.indices.len() * 4) as u64;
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
        let mut wanted = Vec::with_capacity(90);
        for t in tiles {
            let dist = (t.center - p).length();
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
        let mut keep = [false; 1024];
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
            let Ok((id, m)) = self.complete.try_recv() else {
                break;
            };
            self.pending.remove(&id);
            if keep[id] {
                self.upload(d, id, m);
                if !self.active.contains_key(&id) {
                    rejected.insert(id);
                }
            }
        }
        for (id, _) in wanted {
            if self.active.contains_key(&id) || rejected.contains(&id) {
                continue;
            }
            if settle {
                self.upload(d, id, world::detailed(id));
            } else if !self.pending.contains(&id) {
                if self.request.try_send(id).is_err() {
                    break;
                }
                self.pending.insert(id);
            }
        }
        self.misses += tiles
            .iter()
            .filter(|t| (t.center - p).length() < DETAIL && !self.active.contains_key(&t.id))
            .count();
    }
    pub fn stats(&self) -> String {
        format!("near_tiles={},uploads={},evictions={},resident_bytes={},peak_bytes={},limit_bytes={},fallback_tile_frames={}",self.active.len(),self.loaded,self.evicted,self.bytes,self.peak,LIMIT,self.misses)
    }
}

#[test]
fn known_costs_evict_far_tiles_and_stop_impossible_retries() {
    let mut costs = [None; 1024];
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
