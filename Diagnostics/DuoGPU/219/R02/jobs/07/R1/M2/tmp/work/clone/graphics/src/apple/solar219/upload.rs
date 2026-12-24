//! 07 / P2 · solar219 build, incremental upload and generation reclaim.
//!
//! Scope: only the town_sun city query table (P1 DIR + POOL). The caster set is
//! the final city AS point stream of the same snapshot, off-camera included.
//! Main view, shadow, mirror/reflection and RT bind the *same* {DIR, POOL} in a
//! frame; a DIR whose snapshot differs from the bound AS is never returned.
//!
//! Quality contract: banding only selects which triangles reach S1/S2 for a
//! strip. The selection is a conservative superset (PAD + one cell margin),
//! S1/S2 merge with order-free `max`, and strips commit in a fixed order, so
//! DIR and POOL bytes equal the single-threaded build for any thread count.
//!
//! Lifetime contract (P1 §6): a DIR is immutable after publish. POOL slots are
//! copy-on-write and written only while free, so one GPU POOL buffer serves all
//! generations. A slot is released only after every generation that referenced
//! it retired (not live and its last bound command buffer completed).
use super::index;
use super::layout::{
    self, DirBuf, Dirty, Fault, Policy, PoolBuf, Rect, Ticket, View, PAGE_SIDE, V,
};
use std::collections::{BTreeMap, VecDeque};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{mpsc, Condvar, Mutex};

/// C02 PAD in metres; binning adds one more whole cell on every side.
const BIN_PAD: f64 = 0.05;
/// C02 DOMAIN. Anything outside or non-finite rejects the whole build.
const DOMAIN: f32 = 32768.0;
/// DIR generations kept resident: live, one in flight, one being written.
const RING_MAX: usize = 4;

/// Device memory the table lives in. Metal: a StorageModeShared buffer,
/// `len = length()`, `ptr = contents()`. Only CPU writes go through `ptr`.
pub trait GpuMem: Send + Sync {
    fn len(&self) -> usize;
    fn ptr(&self) -> *mut u8;
}

/// Cooperative cancellation, e.g. S6 `!ticket.cancelled() && tracker.current(&ticket)`.
pub trait Guard: Sync {
    fn live(&self) -> bool;
}
impl<F: Fn() -> bool + Sync> Guard for F {
    fn live(&self) -> bool {
        self()
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Plan {
    /// Strip height in fine rows, multiple of 8.
    pub strip_rows: u32,
    pub threads: usize,
    /// Rasterised strips allowed ahead of the committer (bounds scratch).
    pub window: usize,
    /// Fine row nearest the camera; its strips are built and committed first.
    pub focus_row: Option<u32>,
    /// Publish an intermediate generation after this many strips (0 = only at
    /// the end). Unbuilt cells stay UNKNOWN there, i.e. original city_query.
    pub first_publish: usize,
}
impl Default for Plan {
    fn default() -> Self {
        Self {
            strip_rows: 64,
            threads: 4,
            window: 8,
            focus_row: None,
            first_publish: 0,
        }
    }
}

/// What to rebuild. `Coarse` takes S6 `Plan::dirty()` linear coarse ids.
pub enum Scope<'a> {
    All,
    Coarse(&'a [u32]),
}

#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    /// Live now. `faulted` strips stayed UNKNOWN (original query).
    Published {
        gen: u64,
        strips: usize,
        faulted: usize,
        pages: usize,
        bytes: u64,
    },
    /// Built but every DIR ring slot is still in flight; `pump` publishes it.
    Pending {
        strips: usize,
    },
    /// Ticket died. Nothing was written to any GPU-visible byte.
    Cancelled,
    /// Another job of this profile still owns the POOL mirror.
    Busy,
    Rejected(Fault),
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Stats {
    pub uploaded_bytes: u64,
    pub uploaded_pages: u64,
    pub dir_bytes: u64,
    pub released_slots: u64,
    pub cancelled: u64,
    pub scratch_bytes: u64,
}

struct Ring<M> {
    mem: M,
    sun: [u32; 3],
    snapshot: u32,
    epoch: u32,
    gen: u64,
    last_use: u64,
}

/// One immutable {DIR, POOL} pair for one frame. Lengths are the real
/// buffer lengths (M2 `PairKey`), never fields read back from the table.
pub struct Bound<'a, M> {
    pub dir: &'a M,
    pub pool: &'a M,
    pub sun: [u32; 3],
    pub snapshot: u32,
    pub epoch: u32,
    pub dir_words: u32,
    pub pool_words: u32,
    /// False → bind with flags 0 (snapshot differs from the frame's AS).
    pub certified: bool,
}

struct Candidate {
    dir: DirBuf,
    written: Vec<u32>,
    view: View,
    snapshot: u32,
    strips: usize,
}

#[derive(Default)]
struct Scratch {
    band: Vec<[u16; 2]>,
    start: Vec<u32>,
    list: Vec<u32>,
    gather: Vec<Vec<V>>,
    planes: Vec<(Vec<f32>, Vec<f32>)>,
}
impl Scratch {
    fn bytes(&self) -> u64 {
        let p: usize = self
            .planes
            .iter()
            .map(|(a, b)| (a.capacity() + b.capacity()) * 4)
            .sum();
        let g: usize = self.gather.iter().map(|v| v.capacity() * 12).sum();
        (self.band.capacity() * 4 + self.start.capacity() * 4 + self.list.capacity() * 4 + p + g)
            as u64
    }
}

const FREE: u8 = 0;
const HELD: u8 = 1;
const ORPHAN: u8 = 2;

/// One light-direction profile (day or dusk): DIR ring + one POOL.
pub struct Solar<M: GpuMem> {
    alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
    page_cap: u32,
    flags: u32,
    /// CPU POOL mirror; None while a `Job` owns it (releases are deferred).
    pool: Option<PoolBuf>,
    deferred: Vec<u32>,
    gpu_pool: M,
    ring: Vec<Ring<M>>,
    live: Option<usize>,
    /// Newest generation of the previous AS snapshot. Pinned until a frame
    /// binds `live`, so a rebuild never strips the old AS of its table.
    prev: Option<usize>,
    prev_snapshot: u32,
    live_snapshot: u32,
    live_view: Option<View>,
    cpu_dir: Option<DirBuf>,
    next_gen: u64,
    next_epoch: u32,
    slot_state: Vec<u8>,
    ref_gen: Vec<u64>,
    orphans: VecDeque<(u64, u32)>,
    gens: VecDeque<(u64, usize)>,
    completed: u64,
    retired_upto: u64,
    pending: Option<Candidate>,
    scratch: Scratch,
    pub stats: Stats,
}

fn same_view(a: &View, b: &View) -> bool {
    let f = |x: f64| x.to_bits();
    a.grid == b.grid
        && f(a.dx) == f(b.dx)
        && f(a.dy) == f(b.dy)
        && a.u.map(f) == b.u.map(f)
        && a.v.map(f) == b.v.map(f)
        && a.d.map(f) == b.d.map(f)
        && f(a.u0) == f(b.u0)
        && f(a.v0) == f(b.v0)
        && a.s.map(f32::to_bits) == b.s.map(f32::to_bits)
}

impl<M: GpuMem> Solar<M> {
    /// `alloc(bytes)` returns zeroed shared device memory or None. Failure
    /// here means "no table": the caller keeps the original RT path.
    pub fn new(
        alloc: Box<dyn Fn(usize) -> Option<M> + Send + Sync>,
        page_cap: u32,
        flags: u32,
    ) -> Result<Self, Fault> {
        let pool = PoolBuf::new(page_cap)?;
        let gpu_pool = alloc(pool.bytes().len().max(16)).ok_or(Fault::Budget)?;
        Ok(Self {
            alloc,
            page_cap,
            flags,
            pool: Some(pool),
            deferred: Vec::new(),
            gpu_pool,
            ring: Vec::new(),
            live: None,
            prev: None,
            prev_snapshot: 0,
            live_snapshot: 0,
            live_view: None,
            cpu_dir: None,
            next_gen: 1,
            next_epoch: 1,
            slot_state: vec![FREE; page_cap as usize],
            ref_gen: vec![0; page_cap as usize],
            orphans: VecDeque::new(),
            gens: VecDeque::new(),
            completed: 0,
            retired_upto: 0,
            pending: None,
            scratch: Scratch::default(),
            stats: Stats::default(),
        })
    }

    pub fn gpu_pool(&self) -> &M {
        &self.gpu_pool
    }

    /// Frame boundary. `serial` is the command buffer serial (monotonic, from
    /// 1) that will read the table; `as_snapshot` the AS bound in that frame.
    ///
    /// * `Some(b)` with `b.certified`: the pair of this AS snapshot (the live
    ///   one, or the pinned previous one while the AS has not swapped yet).
    /// * `Some(b)` with `!b.certified`: a real resident pair of another
    ///   snapshot; bind it with flags 0 (binding.md: never a stub buffer).
    /// * `None`: no resident table at all → arm A / original library.
    ///
    /// Every returned pair records `serial` as its last use.
    pub fn acquire(&mut self, serial: u64, as_snapshot: u32) -> Option<Bound<'_, M>> {
        self.pump();
        let (i, certified) = if self.live.is_some() && self.live_snapshot == as_snapshot {
            // The AS has swapped to the live snapshot: the old pair retires.
            self.prev = None;
            (self.live?, true)
        } else if self.prev.is_some() && self.prev_snapshot == as_snapshot {
            (self.prev?, true)
        } else {
            (self.live?, false)
        };
        let r = &mut self.ring[i];
        r.last_use = r.last_use.max(serial);
        Some(Bound {
            dir: &r.mem,
            pool: &self.gpu_pool,
            sun: r.sun,
            snapshot: r.snapshot,
            epoch: r.epoch,
            dir_words: (r.mem.len() / 4) as u32,
            pool_words: (self.gpu_pool.len() / 4) as u32,
            certified,
        })
    }

    /// Call from the completed handler (any status, errors included) of the
    /// command buffer `serial`. Requires in-order completion on one queue,
    /// or the caller passes the minimum completed watermark.
    pub fn complete(&mut self, serial: u64) {
        self.completed = self.completed.max(serial);
        self.reclaim();
    }

    /// Publish a pending candidate if a ring slot has retired meanwhile.
    pub fn pump(&mut self) {
        if let Some(c) = self.pending.take() {
            match self.publish(&c.dir, &c.written, c.view, c.snapshot) {
                Ok(_) => self.drop_unreferenced(&c.written),
                Err(()) => self.pending = Some(c),
            }
        }
    }

    pub fn free_slots(&self) -> usize {
        self.pool.as_ref().map_or(0, |p| p.free.len())
    }
    pub fn cpu_dir(&self) -> Option<&DirBuf> {
        self.cpu_dir.as_ref()
    }

    /// Debug gate (cheap enough for a diagnostic build, not for every frame):
    /// no DIR that is live or possibly in flight names a free or unknown slot,
    /// and the GPU POOL page header equals the CPU mirror for each such slot.
    pub fn audit(&self) -> Result<(), &'static str> {
        for (i, r) in self.ring.iter().enumerate() {
            if !self.pinned(i) && r.gen <= self.retired_upto {
                continue;
            }
            // SAFETY: read-only view of shared memory written before publish.
            let words =
                unsafe { std::slice::from_raw_parts(r.mem.ptr() as *const u32, r.mem.len() / 4) };
            for e in words[layout::HEAD_WORDS..].chunks_exact(layout::COARSE_WORDS) {
                if e[2] == 0 {
                    continue;
                }
                let s = e[2] - 1;
                if s >= self.page_cap
                    || self.slot_state[s as usize] == FREE
                    || self.pool.as_ref().is_some_and(|p| p.free.contains(&s))
                {
                    return Err("in-flight DIR names a free slot");
                }
                let rg = PoolBuf::page_bytes(s);
                let gpu = unsafe {
                    std::slice::from_raw_parts(self.gpu_pool.ptr().add(rg.start) as *const u32, 2)
                };
                if e[3] & 3 != 0 && gpu[0] != e[3] >> 2 {
                    return Err("GPU page code differs from DIR seal");
                }
            }
        }
        Ok(())
    }

    pub fn live_generation(&self) -> Option<u64> {
        self.live.map(|i| self.ring[i].gen)
    }

    /// Peak resident bytes this profile accounts for right now (CPU + GPU).
    pub fn resident_bytes(&self) -> u64 {
        let ring: usize = self.ring.iter().map(|r| r.mem.len()).sum();
        let cpu_dir = self.cpu_dir.as_ref().map_or(0, |d| d.words.capacity() * 4);
        let pend = self
            .pending
            .as_ref()
            .map_or(0, |c| c.dir.words.capacity() * 4);
        (ring + self.gpu_pool.len() + self.page_cap as usize * layout::PAGE_BYTES + cpu_dir + pend)
            as u64
            + self.scratch.bytes()
    }

    /// Drop retired DIR ring slots beyond `keep` and release scratch above
    /// what one more build needs. Never touches live or in-flight memory.
    pub fn trim(&mut self, keep: usize) {
        self.reclaim();
        let mut i = self.ring.len();
        while i > 0 && self.ring.len() > keep {
            i -= 1;
            if self.ring_free(i) {
                self.ring.swap_remove(i);
                if self.live == Some(self.ring.len()) {
                    self.live = Some(i);
                }
                if self.prev == Some(self.ring.len()) {
                    self.prev = Some(i);
                }
                for g in self.gens.iter_mut() {
                    if g.1 == self.ring.len() {
                        g.1 = i;
                    }
                }
            }
        }
        self.scratch.planes.truncate(1);
        self.scratch.gather.truncate(1);
    }

    fn pinned(&self, i: usize) -> bool {
        self.live == Some(i) || self.prev == Some(i)
    }

    fn ring_free(&self, i: usize) -> bool {
        !self.pinned(i) && self.ring[i].gen <= self.retired_upto
    }

    fn release_slot(&mut self, s: u32) {
        match &mut self.pool {
            Some(p) => p.release(s),
            None => self.deferred.push(s),
        }
    }

    fn flush_deferred(&mut self) {
        if let Some(p) = &mut self.pool {
            for s in self.deferred.drain(..) {
                p.release(s);
            }
        }
    }

    fn reclaim(&mut self) {
        while let Some(&(g, i)) = self.gens.front() {
            if self.pinned(i) && self.ring[i].gen == g {
                break;
            }
            if self.ring[i].gen == g && self.ring[i].last_use > self.completed {
                break;
            }
            self.gens.pop_front();
            self.retired_upto = g;
        }
        while let Some(&(g, s)) = self.orphans.front() {
            if g > self.retired_upto {
                break;
            }
            self.orphans.pop_front();
            self.release_slot(s);
            self.slot_state[s as usize] = FREE;
            self.ref_gen[s as usize] = 0;
            self.stats.released_slots += 1;
        }
    }

    /// Slots written by a build that no published generation references.
    fn drop_unreferenced(&mut self, written: &[u32]) {
        for &s in written {
            if (s as usize) < self.slot_state.len() && self.slot_state[s as usize] == FREE {
                self.release_slot(s);
                self.stats.released_slots += 1;
            }
        }
    }

    fn take_ring(&mut self, bytes: usize) -> Option<usize> {
        self.reclaim();
        let free = (0..self.ring.len()).find(|&i| self.ring_free(i));
        match free {
            Some(i) if self.ring[i].mem.len() == bytes => Some(i),
            Some(i) => {
                // Retired, so no GPU user: safe to replace (grid size changed).
                self.ring[i].mem = (self.alloc)(bytes)?;
                Some(i)
            }
            None if self.ring.len() < RING_MAX => {
                let mem = (self.alloc)(bytes)?;
                self.ring.push(Ring {
                    mem,
                    sun: [0; 3],
                    snapshot: 0,
                    epoch: 0,
                    gen: 0,
                    last_use: 0,
                });
                Some(self.ring.len() - 1)
            }
            None => None,
        }
    }

    /// Upload dirty POOL pages, copy the DIR into a retired ring slot, flip.
    /// Err(()) = no ring slot (or allocation failed): nothing became visible.
    fn publish(
        &mut self,
        dir: &DirBuf,
        written: &[u32],
        view: View,
        snapshot: u32,
    ) -> Result<u64, ()> {
        let Some(pool) = self.pool.take() else {
            return Err(());
        };
        let r = self.publish_from(&pool, dir, written, view, snapshot);
        self.pool = Some(pool);
        self.flush_deferred();
        r
    }

    /// `pool` is the CPU mirror holding the written pages (owned by a Job
    /// during an intermediate publish). Releases meanwhile are deferred.
    fn publish_from(
        &mut self,
        pool: &PoolBuf,
        dir: &DirBuf,
        written: &[u32],
        view: View,
        snapshot: u32,
    ) -> Result<u64, ()> {
        // Header must carry the caller's AS generation (validated before).
        if dir.words[16] != snapshot {
            return Err(());
        }
        let bytes = dir.bytes();
        let i = self.take_ring(bytes.len()).ok_or(())?;
        // 1. POOL pages first. Each written slot is FREE to every published
        //    DIR, so no in-flight frame reads these bytes.
        let pool = pool.bytes();
        let mut pages = 0u64;
        for &s in written {
            if self.slot_state[s as usize] != FREE {
                continue;
            }
            let r = PoolBuf::page_bytes(s);
            if r.end > pool.len() || r.end > self.gpu_pool.len() {
                return Err(());
            }
            // SAFETY: range checked; slot unreferenced by any published DIR.
            unsafe {
                std::ptr::copy_nonoverlapping(
                    pool.as_ptr().add(r.start),
                    self.gpu_pool.ptr().add(r.start),
                    r.len(),
                )
            };
            pages += 1;
            self.stats.uploaded_bytes += r.len() as u64;
        }
        self.stats.uploaded_pages += pages;
        // 2. Whole DIR into a retired slot (P1: DIR is uploaded whole).
        let ring = &mut self.ring[i];
        // SAFETY: slot retired (not live, last use completed) and sized.
        unsafe { std::ptr::copy_nonoverlapping(bytes.as_ptr(), ring.mem.ptr(), bytes.len()) };
        self.stats.uploaded_bytes += bytes.len() as u64;
        self.stats.dir_bytes += bytes.len() as u64;
        let gen = self.next_gen;
        self.next_gen += 1;
        ring.gen = gen;
        ring.sun = [dir.words[0], dir.words[1], dir.words[2]];
        ring.snapshot = snapshot;
        ring.epoch = dir.words[17];
        ring.last_use = 0;
        self.gens.push_back((gen, i));
        if let Some(l) = self.live {
            if self.live_snapshot != snapshot {
                self.prev = Some(l);
                self.prev_snapshot = self.live_snapshot;
            }
        }
        self.live = Some(i);
        self.live_snapshot = snapshot;
        self.live_view = Some(view);
        // 3. Reference scan: every page pointer of the new DIR is held by it.
        let cells = (dir.words.len() - layout::HEAD_WORDS) / layout::COARSE_WORDS;
        for ci in 0..cells {
            let e = dir.get(ci);
            if e.page != 0 && e.page <= self.page_cap {
                let s = (e.page - 1) as usize;
                self.slot_state[s] = HELD;
                self.ref_gen[s] = gen;
            }
        }
        // Held by an older generation only → orphan, released once retired.
        for s in 0..self.slot_state.len() {
            if self.slot_state[s] == HELD && self.ref_gen[s] < gen {
                self.slot_state[s] = ORPHAN;
                self.orphans.push_back((self.ref_gen[s], s as u32));
            }
        }
        match &mut self.cpu_dir {
            Some(d) => {
                d.words.clear();
                d.words.extend_from_slice(&dir.words);
            }
            None => {
                self.cpu_dir = Some(DirBuf {
                    words: dir.words.clone(),
                })
            }
        }
        self.reclaim();
        Ok(gen)
    }

    /// Supersede an unpublished candidate: its pages were never visible.
    fn drop_pending(&mut self) {
        if let Some(c) = self.pending.take() {
            self.drop_unreferenced(&c.written);
        }
    }

    /// Single owner: begin + run + end in one call (startup, tests).
    pub fn build(
        &mut self,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
    ) -> Outcome {
        let mut job = match self.begin(view, tris, snapshot, scope, plan, guard) {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(
            &mut job,
            tris,
            plan,
            policy,
            guard,
            &mut |mid, pages, pool| {
                let _ = self.publish_from(pool, mid, pages, *view, snapshot);
            },
        );
        self.end(job, r, guard)
    }

    /// Shared owner: the frame thread keeps calling `acquire`/`complete` on
    /// the same Mutex while this runs; the lock is held only in `begin`, the
    /// optional intermediate publish and `end`, never during rasterisation.
    pub fn build_shared(
        cell: &Mutex<Self>,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
    ) -> Outcome {
        let begun = cell
            .lock()
            .unwrap()
            .begin(view, tris, snapshot, scope, plan, guard);
        let mut job = match begun {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(
            &mut job,
            tris,
            plan,
            policy,
            guard,
            &mut |mid, pages, pool| {
                let mut s = cell.lock().unwrap();
                let _ = s.publish_from(pool, mid, pages, *view, snapshot);
                s.flush_deferred();
            },
        );
        cell.lock().unwrap().end(job, r, guard)
    }

    /// Short critical section: validate, fork/new the private DIR, plan
    /// strips, invalidate them, bin casters, and check out POOL + scratch.
    pub fn begin(
        &mut self,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        guard: &dyn Guard,
    ) -> Result<Job, Outcome> {
        self.reclaim();
        if self.pool.is_none() {
            // One job per profile: cancel the old ticket and await its `end`.
            return Err(Outcome::Busy);
        }
        self.drop_pending();
        let [w, h] = view.grid;
        if plan.strip_rows == 0
            || plan.strip_rows % PAGE_SIDE != 0
            || w == 0
            || h == 0
            || w % PAGE_SIDE != 0
            || h % PAGE_SIDE != 0
        {
            return Err(Outcome::Rejected(Fault::Grid));
        }
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Outcome::Rejected(Fault::Size));
        }
        if !guard.live() {
            return Err(Outcome::Cancelled);
        }
        let epoch = self.next_epoch;
        self.next_epoch = self.next_epoch.wrapping_add(1).max(1);
        let (cw, ch) = (w / PAGE_SIDE, h / PAGE_SIDE);
        // Incremental only for the same projection with a live CPU copy;
        // anything else (new sun, grid, first build) rebuilds every strip.
        let incremental = matches!(scope, Scope::Coarse(_))
            && self.cpu_dir.is_some()
            && self.live_view.is_some_and(|v| same_view(&v, view));
        let dir = match (&self.cpu_dir, incremental) {
            (Some(d), true) => d.fork(snapshot, epoch),
            _ => DirBuf::new(view, snapshot, epoch, self.page_cap, self.flags),
        };
        let mut dir = dir.map_err(Outcome::Rejected)?;
        let strips = match (&scope, incremental) {
            (Scope::Coarse(ids), true) => {
                dirty_strips(ids, cw, ch, plan.strip_rows).ok_or(Outcome::Rejected(Fault::Grid))?
            }
            _ => (0..h)
                .step_by(plan.strip_rows as usize)
                .map(|y| Rect {
                    x0: 0,
                    y0: y,
                    x1: w,
                    y1: (y + plan.strip_rows).min(h),
                })
                .collect(),
        };
        let strips = prioritise(strips, plan.focus_row);
        // The build's own ticket, fixed before any worker starts (S3 checks it).
        let ticket = dir.ticket();
        // index_strip only accepts UNKNOWN targets: clear every rebuilt rect.
        // `retired` is advisory: the reference scan in `publish` decides.
        let mut dirty = Dirty::default();
        for r in &strips {
            layout::invalidate(&mut dir, *r, &mut dirty.retired);
        }
        let mut scratch = std::mem::take(&mut self.scratch);
        if !strips.is_empty() {
            bin(&mut scratch, view, tris, plan).map_err(|f| {
                self.scratch = std::mem::take(&mut scratch);
                Outcome::Rejected(f)
            })?;
        }
        let pool = self.pool.take().expect("checked above");
        Ok(Job {
            dir,
            pool,
            scratch,
            strips,
            ticket,
            snapshot,
            view: *view,
            dirty,
            faulted: 0,
        })
    }

    /// Short critical section: check POOL + scratch back in, then publish
    /// (or park as Pending) or discard the private candidate.
    pub fn end(&mut self, job: Job, r: Result<(), Outcome>, guard: &dyn Guard) -> Outcome {
        let Job {
            mut dir,
            pool,
            scratch,
            strips,
            snapshot,
            view,
            dirty,
            faulted,
            ..
        } = job;
        self.pool = Some(pool);
        self.flush_deferred();
        self.scratch = scratch;
        self.stats.scratch_bytes = self.stats.scratch_bytes.max(self.scratch.bytes());
        self.reclaim();
        let r = if r.is_ok() && !guard.live() {
            Err(Outcome::Cancelled)
        } else {
            r
        };
        if let Err(o) = r {
            // Private candidate: release unreferenced slots, live untouched.
            self.drop_unreferenced(&dirty.pages);
            self.stats.cancelled += 1;
            return o;
        }
        dir.seal_header();
        self.finish(dir, dirty.pages, view, snapshot, strips.len(), faulted)
    }

    /// `snapshot` is the caller's AS generation, never the header's own word.
    fn finish(
        &mut self,
        dir: DirBuf,
        written: Vec<u32>,
        view: View,
        snapshot: u32,
        strips: usize,
        faulted: usize,
    ) -> Outcome {
        let words = self.page_cap as usize * layout::PAGE_WORDS;
        if let Err(f) = DirBuf::validate(&dir.words, words, view.s, snapshot) {
            self.drop_unreferenced(&written);
            return Outcome::Rejected(f);
        }
        let before = self.stats.uploaded_bytes;
        match self.publish(&dir, &written, view, snapshot) {
            Ok(gen) => {
                self.drop_unreferenced(&written);
                let bytes = self.stats.uploaded_bytes - before;
                Outcome::Published {
                    gen,
                    strips,
                    faulted,
                    pages: written.len(),
                    bytes,
                }
            }
            Err(()) => {
                self.pending = Some(Candidate {
                    dir,
                    written,
                    view,
                    snapshot,
                    strips,
                });
                Outcome::Pending { strips }
            }
        }
    }
}

/// A private build. Owns the POOL mirror and scratch between `begin` and
/// `end`; nothing in it is GPU-visible until `end`/intermediate publish.
pub struct Job {
    dir: DirBuf,
    pool: PoolBuf,
    scratch: Scratch,
    strips: Vec<Rect>,
    ticket: Ticket,
    snapshot: u32,
    view: View,
    dirty: Dirty,
    faulted: usize,
}

type Planes = (Vec<f32>, Vec<f32>);
type Msg = (usize, Result<[u64; 2], Fault>, Planes);

impl Job {
    /// No lock held. Parallel raster per strip (worker-local planes), single
    /// writer `index_strip` in fixed strip order. `publish_mid(dir, pages,
    /// pool)` is called once after `plan.first_publish` strips.
    pub fn run(
        job: &mut Job,
        tris: &[V],
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
        publish_mid: &mut dyn FnMut(&DirBuf, &[u32], &PoolBuf),
    ) -> Result<(), Outcome> {
        let n = job.strips.len();
        if n == 0 {
            return Ok(());
        }
        let view = job.view;
        let view = &view;
        let snapshot = job.snapshot;
        let ticket = job.ticket;
        let threads = plan.threads.clamp(1, 64).min(n);
        let window = plan.window.max(threads);
        let row_band = plan.strip_rows;
        let Scratch {
            start,
            list,
            gather,
            planes,
            ..
        } = &mut job.scratch;
        let (start, list) = (&*start, &*list);
        gather.resize_with(gather.len().max(threads), Vec::new);
        let gathers = Mutex::new(std::mem::take(gather));
        let plane_pool = Mutex::new(std::mem::take(planes));
        let stop = AtomicBool::new(false);
        let next = AtomicUsize::new(0);
        let committed = Mutex::new(0usize);
        let wake = Condvar::new();
        let (tx, rx) = mpsc::channel::<Msg>();
        let strips = &job.strips;
        let dir = &mut job.dir;
        let pool = &mut job.pool;
        let dirty = &mut job.dirty;
        let faulted = &mut job.faulted;
        let mut fatal: Option<Fault> = None;
        let mut cancelled = false;
        std::thread::scope(|sc| {
            for _ in 0..threads {
                let tx = tx.clone();
                let (stop, next, committed, wake, plane_pool, gathers) =
                    (&stop, &next, &committed, &wake, &plane_pool, &gathers);
                sc.spawn(move || {
                    let mut gather = gathers.lock().unwrap().pop().unwrap_or_default();
                    loop {
                        if stop.load(Ordering::Acquire) || !guard.live() {
                            break;
                        }
                        let i = next.fetch_add(1, Ordering::AcqRel);
                        if i >= strips.len() {
                            break;
                        }
                        {
                            let mut c = committed.lock().unwrap();
                            while i >= *c + window && !stop.load(Ordering::Acquire) {
                                c = wake.wait(c).unwrap();
                            }
                        }
                        if stop.load(Ordering::Acquire) {
                            break;
                        }
                        let rect = strips[i];
                        let band = (rect.y0 / row_band) as usize;
                        let full = rect.x0 == 0 && rect.x1 == view.grid[0];
                        gather.clear();
                        for &t in &list[start[band] as usize..start[band + 1] as usize] {
                            let p = &tris[3 * t as usize..3 * t as usize + 3];
                            if full || touches_x(view, p, rect) {
                                gather.extend_from_slice(p);
                            }
                        }
                        if gather.is_empty() {
                            // S3 refuses empty input. A real AS triangle that
                            // misses this rect keeps the input an exact superset.
                            gather.extend_from_slice(&tris[0..3]);
                        }
                        let mut buf = plane_pool.lock().unwrap().pop().unwrap_or_default();
                        let len = rect.w() * rect.h();
                        buf.0.resize(len, 0.0);
                        buf.1.resize(len, 0.0);
                        let r = index::raster_strip(view, &gather, rect, &mut buf.0, &mut buf.1);
                        if tx.send((i, r, buf)).is_err() {
                            break;
                        }
                    }
                    gathers.lock().unwrap().push(gather);
                });
            }
            drop(tx);
            // Single writer in fixed strip order → deterministic DIR/POOL bytes.
            let mut held: BTreeMap<usize, (Result<[u64; 2], Fault>, Planes)> = BTreeMap::new();
            let mut k = 0usize;
            while k < n {
                if !guard.live() {
                    cancelled = true;
                    break;
                }
                let Some((r, buf)) = held.remove(&k) else {
                    match rx.recv() {
                        Ok((i, r, buf)) => {
                            held.insert(i, (r, buf));
                        }
                        // All workers left: only on a dead ticket.
                        Err(_) => cancelled = true,
                    }
                    if cancelled {
                        break;
                    }
                    continue;
                };
                match r {
                    Ok(_) => {
                        if let Err(f) = index::index_strip(
                            ticket, strips[k], &buf.0, &buf.1, dir, pool, policy, dirty,
                        ) {
                            fatal = Some(f);
                        }
                    }
                    // Raster fault (budget, size): that strip stays UNKNOWN.
                    Err(_) => *faulted += 1,
                }
                plane_pool.lock().unwrap().push(buf);
                if fatal.is_some() {
                    break;
                }
                k += 1;
                *committed.lock().unwrap() = k;
                wake.notify_all();
                if plan.first_publish > 0 && k == plan.first_publish && k < n && guard.live() {
                    // Progressive: nearest strips first, the rest stay UNKNOWN
                    // (original query). Ring busy → skipped, the final follows.
                    let mut mid = DirBuf {
                        words: dir.words.clone(),
                    };
                    mid.seal_header();
                    let words = pool.page_cap() as usize * layout::PAGE_WORDS;
                    if DirBuf::validate(&mid.words, words, view.s, snapshot).is_ok() {
                        publish_mid(&mid, &dirty.pages, pool);
                    }
                }
            }
            stop.store(true, Ordering::Release);
            wake.notify_all();
            for (_, (_, buf)) in std::mem::take(&mut held) {
                plane_pool.lock().unwrap().push(buf);
            }
        });
        while let Ok((_, _, buf)) = rx.try_recv() {
            plane_pool.lock().unwrap().push(buf);
        }
        *planes = plane_pool.into_inner().unwrap();
        *gather = gathers.into_inner().unwrap();
        match (cancelled || !guard.live(), fatal) {
            (true, _) => Err(Outcome::Cancelled),
            (false, Some(f)) => Err(Outcome::Rejected(f)),
            (false, None) => Ok(()),
        }
    }
}

/// Band index lists (CSR) for the strip row bands. Conservative superset:
/// projected y range ± PAD ± one cell, x culled with the same margin.
fn bin(s: &mut Scratch, view: &View, tris: &[V], plan: &Plan) -> Result<(), Fault> {
    let n = tris.len() / 3;
    let bands = view.grid[1].div_ceil(plan.strip_rows) as usize;
    if bands >= u16::MAX as usize || n > u32::MAX as usize {
        return Err(Fault::Size);
    }
    s.band.clear();
    s.band.try_reserve(n).map_err(|_| Fault::Budget)?;
    s.band.resize(n, [1, 0]);
    let threads = plan.threads.clamp(1, 64);
    let chunk = n.div_ceil(threads).max(1);
    let bad = AtomicBool::new(false);
    let rows = plan.strip_rows as f64;
    std::thread::scope(|sc| {
        for (c, out) in s.band.chunks_mut(chunk).enumerate() {
            let bad = &bad;
            sc.spawn(move || {
                let base = c * chunk;
                for (j, o) in out.iter_mut().enumerate() {
                    let p = &tris[3 * (base + j)..3 * (base + j) + 3];
                    if !p
                        .iter()
                        .flatten()
                        .all(|x| x.is_finite() && x.abs() <= DOMAIN)
                    {
                        bad.store(true, Ordering::Relaxed);
                        return;
                    }
                    *o = band_range(view, p, rows);
                }
            });
        }
    });
    if bad.load(Ordering::Relaxed) {
        return Err(Fault::NonFinite);
    }
    s.start.clear();
    s.start.resize(bands + 1, 0);
    for b in &s.band {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                s.start[k as usize + 1] += 1;
            }
        }
    }
    for k in 0..bands {
        s.start[k + 1] += s.start[k];
    }
    let total = s.start[bands] as usize;
    s.list.clear();
    s.list.try_reserve(total).map_err(|_| Fault::Budget)?;
    s.list.resize(total, 0);
    let mut fill: Vec<u32> = s.start[..bands].to_vec();
    for (t, b) in s.band.iter().enumerate() {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                let f = &mut fill[k as usize];
                s.list[*f as usize] = t as u32;
                *f += 1;
            }
        }
    }
    Ok(())
}

/// Band range [lo, hi] of one triangle, or [1, 0] when it misses the grid.
fn band_range(view: &View, p: &[V], rows: f64) -> [u16; 2] {
    let [w, h] = view.grid;
    let rx = BIN_PAD / view.dx + 1.0;
    let ry = BIN_PAD / view.dy + 1.0;
    let q = [view.project(p[0]), view.project(p[1]), view.project(p[2])];
    let (mut x0, mut x1, mut y0, mut y1) = (
        f64::INFINITY,
        f64::NEG_INFINITY,
        f64::INFINITY,
        f64::NEG_INFINITY,
    );
    for a in q {
        x0 = x0.min(a[0]);
        x1 = x1.max(a[0]);
        y0 = y0.min(a[1]);
        y1 = y1.max(a[1]);
    }
    if !(x1 + rx >= 0.0 && x0 - rx < w as f64 && y1 + ry >= 0.0 && y0 - ry < h as f64) {
        return [1, 0];
    }
    let r0 = (y0 - ry).floor().max(0.0);
    let r1 = (y1 + ry).floor().min(h as f64 - 1.0);
    [(r0 / rows) as u16, (r1 / rows) as u16]
}

/// Same margin as `band_range`, against the rect's x span.
fn touches_x(view: &View, p: &[V], rect: Rect) -> bool {
    let rx = BIN_PAD / view.dx + 1.0;
    let xs = [
        view.project(p[0])[0],
        view.project(p[1])[0],
        view.project(p[2])[0],
    ];
    let lo = xs[0].min(xs[1]).min(xs[2]);
    let hi = xs[0].max(xs[1]).max(xs[2]);
    hi + rx >= rect.x0 as f64 && lo - rx < rect.x1 as f64
}

/// S6 coarse ids → page-aligned rects, one per strip band (x span of its
/// dirty cells). Rebuilding clean cells inside a span is a full recompute
/// from the complete caster set, so it reproduces their old values.
fn dirty_strips(ids: &[u32], cw: u32, ch: u32, rows: u32) -> Option<Vec<Rect>> {
    let per = rows / PAGE_SIDE;
    let bands = ch.div_ceil(per) as usize;
    let mut span = vec![(u32::MAX, 0u32); bands];
    for &ci in ids {
        if ci >= cw * ch {
            return None;
        }
        let (cx, cy) = (ci % cw, ci / cw);
        let b = &mut span[(cy / per) as usize];
        b.0 = b.0.min(cx);
        b.1 = b.1.max(cx + 1);
    }
    Some(
        span.iter()
            .enumerate()
            .filter(|(_, s)| s.0 < s.1)
            .map(|(b, s)| Rect {
                x0: s.0 * PAGE_SIDE,
                x1: s.1 * PAGE_SIDE,
                y0: b as u32 * rows,
                y1: ((b as u32 + 1) * rows).min(ch * PAGE_SIDE),
            })
            .collect(),
    )
}

/// Stable: nearest strip to the camera row first, ties by original order.
fn prioritise(mut strips: Vec<Rect>, focus: Option<u32>) -> Vec<Rect> {
    if let Some(f) = focus {
        strips.sort_by_key(|r| {
            let c = (r.y0 + r.y1) / 2;
            c.abs_diff(f)
        });
    }
    strips
}
