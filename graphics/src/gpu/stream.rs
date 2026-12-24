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
    // plan() and LIMIT count the survey's own size, so compaction never
    // changes which tiles are resident. `bytes` is what they really occupy.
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
// Budget charge of the mesh exactly as detailed_map() returns it.
fn charge(m: &Mesh) -> u64 {
    if m.indices.is_empty() {
        return 0;
    }
    let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
    (m.vertices.len().saturating_sub(m.glass_start as usize) * 16
        + m.vertices.len() * std::mem::size_of::<world::Vertex>()
        + (m.indices.len() * width).next_multiple_of(4)) as u64
}
// The 16 m corners every tile starts with, and its indices without shore or sea.
const LATTICE: usize = 65 * 65;
const PLAIN: usize = 64 * 64 * 6;
fn near_tile(
    id: usize,
    bake: world::lighting::Bake,
    atlas: Option<u8>,
    cells: &mut Vec<u32>,
) -> (u64, Mesh) {
    let mut m = world::detailed_map(id, bake, atlas);
    let cost = charge(&m);
    let corner = |k: usize| k as f32 * 1024. - world::SPAN;
    compact(&mut m, [corner(id % world::SIDE), corner(id / world::SIDE)], cells);
    (cost, m)
}
fn bits(v: &world::Vertex) -> [u32; 11] {
    bytemuck::cast(*v)
}
// Drop ground vertices no triangle uses (sea bed, lattice nodes under a 2 m
// shore patch, midpoints of transition fans) and merge the shared edges of
// neighbouring patches. Only bit-identical vertices merge. Triangles keep their
// order, and the tree instances after the ground keep theirs.
//
// `cells` finds the last kept vertex in a 2 m cell. It is reused between tiles
// without clearing: an entry left by another tile is past the end of `order` or
// fails the comparison of all bits, and either way counts as empty.
fn compact(m: &mut Mesh, origin: [f32; 2], cells: &mut Vec<u32>) {
    const NODES: usize = 513;
    let ground = m.glass_start as usize;
    // Most inland tiles: every corner is used and no two share a place.
    if m.indices.is_empty() || (ground == LATTICE && m.indices.len() == PLAIN) {
        return;
    }
    if ground > m.vertices.len() || m.indices.iter().any(|&i| i as usize >= ground) {
        return;
    }
    // A bare lattice can have unused corners but no duplicates.
    let shared = ground != LATTICE;
    if shared && cells.is_empty() {
        *cells = vec![0; NODES * NODES];
    }
    let node = |a: f32, from: f32| (((a - from) * 0.5) as usize).min(NODES - 1);
    // New index plus one per old vertex, and the old index of each kept one.
    let mut moved = vec![0u32; ground];
    let mut order: Vec<u32> = Vec::new();
    for &i in &m.indices {
        let old = i as usize;
        if moved[old] != 0 {
            continue;
        }
        let v = &m.vertices[old];
        let cell = shared.then(|| node(v.p[0], origin[0]) + NODES * node(v.p[2], origin[1]));
        let twin = cell.map_or(0, |c| cells[c]);
        let same = twin != 0
            && order
                .get(twin as usize - 1)
                .is_some_and(|&k| bits(&m.vertices[k as usize]) == bits(v));
        moved[old] = if same {
            twin
        } else {
            order.push(i);
            let new = order.len() as u32;
            if let Some(c) = cell {
                cells[c] = new;
            }
            new
        };
    }
    let kept = order.len();
    let total = kept + m.vertices.len() - ground;
    // Geometry::page uses 16-bit indices up to 65536 vertices, trees included.
    // Metal reads 0xFFFF there as a restart marker, and the survey itself never
    // reaches it. Keep the original 32-bit tile rather than produce that index.
    if kept == ground || (kept > 65535 && total <= 65536) {
        return;
    }
    for i in &mut m.indices {
        *i = moved[*i as usize] - 1;
    }
    let mut packed: Vec<world::Vertex> = Vec::with_capacity(total);
    packed.extend(order.iter().map(|&k| m.vertices[k as usize]));
    packed.extend_from_slice(&m.vertices[ground..]);
    m.vertices = packed;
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
                let mut cells = Vec::new();
                while let Ok(id) = rx.recv() {
                    let (cost, m) = near_tile(id, bake, atlas, &mut cells);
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
        let g = Geometry::upload(d, m);
        self.charged += cost;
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
                self.charged -= self.costs[*id].unwrap_or(0);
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
        let mut cells = Vec::new();
        for &(id, _) in &wanted {
            if self.active.contains_key(&id) || rejected.contains(&id) {
                continue;
            }
            if settle {
                let (cost, m) = near_tile(id, self.bake, self.atlas, &mut cells);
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
mod compaction {
    use super::*;
    use crate::period::TimeOfDay;

    struct Survey {
        vertices: Vec<world::Vertex>,
        indices: Vec<u32>,
        ground: usize,
        cut: u32,
        casters: std::ops::Range<u32>,
    }
    fn copy(m: &Mesh) -> Survey {
        Survey {
            vertices: m.vertices.clone(),
            indices: m.indices.clone(),
            ground: m.glass_start as usize,
            cut: m.cut,
            casters: m.casters.clone(),
        }
    }
    // The same triangles and trees in the same order, bit for bit, and no
    // restart marker in a 16-bit index buffer.
    fn check(old: &Survey, new: &Mesh) {
        let ground = new.glass_start as usize;
        assert_eq!((old.cut, &old.casters), (new.cut, &new.casters));
        assert_eq!(old.indices.len(), new.indices.len());
        for (&a, &b) in old.indices.iter().zip(&new.indices) {
            assert!((b as usize) < ground);
            assert_eq!(bits(&old.vertices[a as usize]), bits(&new.vertices[b as usize]));
        }
        assert_eq!(old.vertices.len() - old.ground, new.vertices.len() - ground);
        for (a, b) in old.vertices[old.ground..].iter().zip(&new.vertices[ground..]) {
            assert_eq!(bits(a), bits(b));
        }
        assert!(new.vertices.len() > 65536 || new.indices.iter().all(|&i| i < 65535));
    }
    fn vertex(x: f32, shade: f32) -> world::Vertex {
        world::Vertex { p: [x, 1., 0.], n: [0., 1., 0.], paint: [shade, 0., 0., 0.], part: 0. }
    }
    fn mesh(vertices: Vec<world::Vertex>, indices: Vec<u32>, ground: usize) -> Mesh {
        let mut m = Mesh::default();
        m.vertices = vertices;
        m.indices = indices;
        m.glass_start = ground as u32;
        m
    }

    // Shores with forest, hills and the high lake, through one dirty table.
    #[test]
    fn tiles_draw_the_same_triangles_and_trees() {
        let (mut saved, mut plain) = (0, 0);
        let (mut cells, bake) = (Vec::new(), TimeOfDay::Dusk.bake());
        for (tx, tz) in [(2, 5), (5, 4), (3, 19), (-4, 4), (1, -4), (-9, -7), (13, -7)] {
            let id = (tz + world::SIDE as i32 / 2) as usize * world::SIDE
                + (tx + world::SIDE as i32 / 2) as usize;
            let source = world::detailed_map(id, bake, Some(127));
            let old = copy(&source);
            let (cost, new) = near_tile(id, bake, Some(127), &mut cells);
            assert_eq!(cost, charge(&source));
            assert!(charge(&new) <= cost);
            check(&old, &new);
            let clean = near_tile(id, bake, Some(127), &mut Vec::new()).1;
            assert_eq!(clean.indices, new.indices);
            plain += usize::from(old.ground == LATTICE && old.indices.len() == PLAIN);
            eprintln!("tile {id}: ground {} -> {}, {cost} -> {} B", old.ground, new.glass_start, charge(&new));
            saved += cost - charge(&new);
        }
        assert!(saved > 0 && plain > 0);
    }

    #[test]
    fn only_identical_bits_merge() {
        let v = vertex;
        let ground = vec![v(0., 0.), v(2., 0.), v(4., 0.), v(2., 0.), v(4., -0.), v(8., 0.)];
        let mut m = mesh(ground, vec![0, 1, 2, 3, 4, 0], 6);
        m.vertices.push(v(2., 7.));
        let old = copy(&m);
        // Entries of an earlier tile: in range but different, and out of range.
        let mut cells = vec![0; 513 * 513];
        cells[1] = 1;
        cells[2] = 900;
        compact(&mut m, [0.; 2], &mut cells);
        // 3 repeats 1. 4 differs from 2 in one sign bit. 5 is unused.
        assert_eq!(m.indices, [0, 1, 2, 1, 3, 0]);
        assert_eq!((m.glass_start, m.vertices.len()), (4, 5));
        check(&old, &m);
        // An empty tile, or an index outside the ground, stays as it is.
        let mut odd = mesh(vec![v(0., 0.); 4], vec![0, 1, 3], 3);
        compact(&mut odd, [0.; 2], &mut Vec::new());
        assert_eq!((odd.vertices.len(), odd.glass_start), (4, 3));
        let mut empty = mesh(vec![v(0., 0.); 4], vec![], 4);
        assert_eq!(charge(&empty), 0);
        compact(&mut empty, [0.; 2], &mut Vec::new());
        assert_eq!(empty.vertices.len(), 4);
    }

    #[test]
    fn plain_tiles_never_touch_the_table() {
        let corners = || (0..LATTICE).map(|k| vertex(k as f32, 0.)).collect::<Vec<_>>();
        let mut cells = Vec::new();
        let full = (0..PLAIN).map(|k| (k % LATTICE) as u32).collect();
        let mut m = mesh(corners(), full, LATTICE);
        let before = m.vertices.as_ptr();
        compact(&mut m, [0.; 2], &mut cells);
        assert_eq!((m.vertices.as_ptr(), m.vertices.len()), (before, LATTICE));
        // Partly under water: unused corners go, still without the table.
        let mut m = mesh(corners(), (0..3000).collect(), LATTICE);
        let old = copy(&m);
        compact(&mut m, [0.; 2], &mut cells);
        assert_eq!(m.glass_start, 3000);
        check(&old, &m);
        assert!(cells.is_empty());
    }

    // 65535 in a 16-bit buffer is Metal's restart marker.
    #[test]
    fn a_tile_that_would_need_index_65535_stays_uncompacted() {
        let mut cells = Vec::new();
        for (kept, trees, packed) in
            [(65535usize, 0usize, true), (65535, 1, true), (65536, 0, false), (65536, 1, true), (65537, 0, true)]
        {
            let ground = kept + 9;
            let all = (0..ground + trees).map(|k| vertex(k as f32 / 64., 0.)).collect();
            let mut m = mesh(all, (0..kept as u32).collect(), ground);
            let old = copy(&m);
            compact(&mut m, [0.; 2], &mut cells);
            let want = if packed { kept } else { ground };
            assert_eq!((m.glass_start as usize, m.vertices.len()), (want, want + trees), "{kept} {trees}");
            check(&old, &m);
        }
    }

    // CPU only. cargo test --release -- --ignored --nocapture every_survey_tile
    #[test]
    #[ignore = "full map scan of all survey tiles"]
    fn every_survey_tile_is_equivalent_and_free_of_restart_markers() {
        let bake = TimeOfDay::Dusk.bake();
        let threads = std::thread::available_parallelism().map_or(2, usize::from).min(6);
        let mut rows: Vec<_> = std::thread::scope(|scope| {
            let jobs: Vec<_> = (0..threads)
                .map(|first| {
                    scope.spawn(move || {
                        let mut cells = Vec::new();
                        let mut rows = vec![];
                        for id in (first..TILE_COUNT).step_by(threads) {
                            let start = std::time::Instant::now();
                            let mut m = world::detailed_map(id, bake, Some(127));
                            let made = start.elapsed().as_micros();
                            if m.indices.is_empty() {
                                continue;
                            }
                            let (old, cost) = (copy(&m), charge(&m));
                            let corner = |k: usize| k as f32 * 1024. - world::SPAN;
                            let start = std::time::Instant::now();
                            compact(&mut m, [corner(id % world::SIDE), corner(id / world::SIDE)], &mut cells);
                            let spent = start.elapsed().as_micros();
                            check(&old, &m);
                            rows.push((id, old.ground, m.glass_start, m.vertices.len(), cost, charge(&m), made, spent));
                        }
                        rows
                    })
                })
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
        rows.sort_unstable();
        println!("id,ground_before,ground_after,vertices_after,bytes_before,bytes_after,make_us,compact_us");
        for (id, a, b, all, before, after, made, spent) in &rows {
            println!("{id},{a},{b},{all},{before},{after},{made},{spent}");
        }
        assert!(rows.len() > 1000);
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
