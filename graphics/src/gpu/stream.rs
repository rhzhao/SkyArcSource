//! Predictive terrain cache. One worker expands immutable survey data into
//! foreground geometry. GPU resources stay with the renderer, including during background startup.
use super::{w, world, Geometry, Mesh, Tile, Vec3};
use crate::world::TILE_COUNT;
use std::{
    collections::{HashMap, HashSet},
    sync::mpsc::{sync_channel, Receiver, SyncSender},
};
pub(super) const SLOTS: usize = 168;
const LIMIT: u64 = 112 * 1024 * 1024;
pub const DETAIL: f32 = 6400.;
const CRITICAL: usize = 16;
#[derive(Clone, Copy, PartialEq)]
pub(super) enum Mode {
    Full,  // offline capture
    Start, // skyarc-prepare
    Fly,
}

#[derive(Clone, Copy, PartialEq)]
pub(super) struct View {
    pub focus: Vec3,
    pub velocity: Vec3,
    pub forward: Vec3,
}

impl View {
    // Preserve the full surrounding 3x3 even when looking behind the aircraft.
    // Within the existing search radius only change order, not coverage.
    fn score(self, center: Vec3, dist: f32, ahead: f32) -> f32 {
        let offset = center - self.focus;
        let direction = offset.normalize_or_zero();
        let near = (center.x / 1024. - (self.focus.x / 1024.).floor() - 0.5).abs() <= 1.
            && (center.z / 1024. - (self.focus.z / 1024.).floor() - 0.5).abs() <= 1.;
        let [x, z, half, length] = sky_world::FIELD[0];
        let parallel = [x - sky_world::PARALLEL[0], z, half, length];
        let runway = [sky_world::FIELD[0], parallel, sky_world::FJORD_FIELD[0]]
            .iter()
            .any(|&[x, z, half, length]| {
                (center.x - x).abs() <= half + 512. && (center.z - z).abs() <= length + 512.
            });
        let sight = direction.dot(self.forward).max(0.);
        let travel = direction
            .dot(self.velocity.clamp_length_max(430.) / 430.)
            .max(0.);
        dist.min(ahead + 0.17 * dist)
            - if near { 10000. } else { 0. }
            - (1. - dist / DETAIL).max(0.)
                * (950. * sight * sight + 700. * travel + if runway { 850. } else { 0. })
    }
}

fn missing(wanted: &[(usize, f32)], ready: impl Fn(usize) -> bool) -> usize {
    wanted
        .iter()
        .take(CRITICAL)
        .filter(|(id, _)| !ready(*id))
        .count()
}

pub struct Stream {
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
    pub fn new(bake: world::lighting::Bake) -> Self {
        let (request, rx) = sync_channel(5);
        let (tx, complete) = sync_channel(2);
        std::thread::Builder::new()
            .name("skyarc-terrain".into())
            .spawn(move || {
                while let Ok(id) = rx.recv() {
                    if tx.send((id, world::detailed_for(id, bake))).is_err() {
                        break;
                    }
                }
            })
            .expect("terrain worker");
        Self {
            bake,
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
    pub(super) fn advance(
        &mut self,
        d: &w::Device,
        tiles: &[Tile],
        view: View,
        mode: Mode,
    ) -> usize {
        let View {
            focus: p,
            velocity: v,
            ..
        } = view;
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
                wanted.push((t.id, view.score(t.center, dist, ahead)));
            }
        }
        wanted.sort_unstable_by(|a, b| a.1.total_cmp(&b.1).then(a.0.cmp(&b.0)));
        plan(&mut wanted, &self.costs, LIMIT);
        if mode == Mode::Start {
            wanted.truncate(CRITICAL);
        }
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
            if mode != Mode::Fly {
                self.upload(d, id, world::detailed_for(id, self.bake));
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
        let remaining = missing(&wanted, |id| {
            self.active.contains_key(&id) || self.costs[id] == Some(0)
        });
        self.candidates = wanted;
        self.misses += tiles
            .iter()
            .filter(|t| {
                (t.center - p).length_squared() < DETAIL * DETAIL
                    && !self.active.contains_key(&t.id)
            })
            .count();
        remaining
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

#[test]
fn wrong_residents_cannot_complete_a_jump() {
    let ids: Vec<_> = (8..40).map(|id| (id, 0.)).collect();
    assert_eq!(missing(&ids, |id| id < 16), 8);
    assert_eq!(missing(&ids, |id| (8..24).contains(&id)), 0);
}

#[test]
fn priority_tracks_turns_motion_and_airport_approach() {
    let mut view = View {
        focus: Vec3::new(1536., 100., 9728.),
        velocity: Vec3::ZERO,
        forward: Vec3::X,
    };
    let rank = |v: View, x: f32, z: f32| {
        let c = v.focus + Vec3::new(x, 0., z);
        v.score(
            c,
            c.distance(v.focus),
            c.distance(v.focus + v.velocity * 1.15),
        )
    };
    assert!(rank(view, 2048., 0.) < rank(view, -2048., 0.));
    view.forward = -Vec3::X;
    assert!(rank(view, 2048., 0.) > rank(view, -2048., 0.));
    assert!(rank(view, 0., -2048.) < rank(view, 0., 2048.));
    view.forward = Vec3::Y;
    view.velocity = Vec3::X * 430.;
    assert!(rank(view, 2048., 0.) < rank(view, -2048., 0.));
    assert!(rank(view, -1024., 1024.) < rank(view, 2048., 0.));
}
