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
        wanted.truncate(SLOTS);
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
        for _ in 0..2 {
            let Ok((id, m)) = self.complete.try_recv() else {
                break;
            };
            self.pending.remove(&id);
            if keep[id] {
                self.upload(d, id, m);
            }
        }
        for (id, _) in wanted {
            if self.active.contains_key(&id) {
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
