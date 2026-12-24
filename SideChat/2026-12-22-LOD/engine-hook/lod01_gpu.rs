//! GPU cluster choice: one compute encoder per view, then indirect draws.
use super::{Lod, Page, Tally};
use std::{cell::{Cell, RefCell}, sync::{Arc, Mutex}};
use crate::apple::render::shared;
use glam::{Mat4, Vec3, Vec4};
use metal::*;

/// Indices per view. A frame that wants more is drawn a little coarser.
const CAPACITY: u32 = 5_000_000 * 3;
const BLOCK: u32 = 512;

#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
struct Cut {
    side: [[f32; 4]; 4],
    eye: [f32; 4],
    origin: [f32; 4],
    sizes: [u32; 4],
}
struct Target {
    amount: Buffer,
    offset: Buffer,
    block: Buffer,
    index: Buffer,
    draw: Buffer,
    /// `Fit` in the shader.
    fit: Buffer,
}
/// Room for index lists and group slots. Pages come and go while flying, so
/// both are handed out piece by piece, from any thread.
pub(super) struct Store {
    source: Buffer,
    room: Room,
    group: Room,
}
/// Free runs of a numbered space, in order and never touching each other.
pub(super) struct Room(Mutex<Vec<[u64; 2]>>);
impl Room {
    pub fn new(from: u64, to: u64) -> Self {
        Self(Mutex::new(vec![[from, to]]))
    }
    /// First of `n` numbers in a row, from the first run that has them.
    pub fn take(&self, n: u64) -> Option<u64> {
        if n == 0 {
            return Some(0); // a page may have lost everything
        }
        let mut runs = self.0.lock().unwrap();
        let k = runs.iter().position(|r| r[1] - r[0] >= n)?;
        let first = runs[k][0];
        runs[k][0] += n;
        if runs[k][0] == runs[k][1] {
            runs.remove(k);
        }
        Some(first)
    }
    /// Only when no frame in flight reads them any more.
    pub fn give(&self, first: u64, n: u64) {
        if n == 0 {
            return;
        }
        let mut runs = self.0.lock().unwrap();
        let k = runs.partition_point(|r| r[0] < first);
        runs.insert(k, [first, first + n]);
        for k in [k + 1, k] {
            if k > 0 && k < runs.len() && runs[k - 1][1] >= runs[k][0] {
                assert!(runs[k - 1][1] == runs[k][0], "given back twice");
                runs[k - 1][1] = runs[k][1];
                runs.remove(k);
            }
        }
    }
}
// SAFETY: a shared allocation. Every piece is written once, by its owner,
// before the main thread makes it known to the GPU.
unsafe impl Send for Store {}
unsafe impl Sync for Store {}
impl Store {
    /// First of `n` group slots. Slot 0 is for triangles that never change.
    pub fn groups(&self, n: usize) -> Option<u32> {
        self.group.take(n as u64).map(|k| k as u32)
    }
    /// Copies a page's index lists and returns where they start.
    pub fn put(&self, ix: &[u32]) -> Option<u32> {
        let first = self.room.take(ix.len() as u64)?;
        // SAFETY: this range belongs to this call alone and is in bounds.
        unsafe { std::ptr::copy_nonoverlapping(ix.as_ptr(), self.source.contents().cast::<u32>().add(first as usize), ix.len()) };
        Some(first as u32)
    }
    /// Takes back what a page had. The caller has waited for all frames.
    pub fn free(&self, p: &Page) {
        self.room.give(p.base.into(), p.ix.len() as u64);
        self.ungroup(p.slot, p.groups.len());
    }
    pub fn ungroup(&self, first: u32, n: usize) {
        self.group.give(first.into(), n as u64);
    }
    /// Overwrites one triangle with nothing. Between frames only.
    pub fn erase(&self, triangle: u32) {
        assert!((u64::from(triangle) + 1) * 12 <= self.source.length());
        // SAFETY: in bounds, and no frame is in flight in the laboratory.
        unsafe { self.source.contents().cast::<[u32; 3]>().add(triangle as usize).write([0; 3]) };
    }
}
/// Slots are 16 bit in the vertex data.
const GROUPS: u32 = 1 << 16;
const CLUSTERS: u32 = 1 << 18;
const PAGES: u32 = 64;

pub(super) struct Gpu {
    steps: Vec<ComputePipelineState>,
    clusters: Buffer,
    pub store: Arc<Store>,
    bucket: Buffer,
    group: Buffer,
    /// Records in use. All zero records in between are never chosen.
    n: Cell<u32>,
    /// By page: its records, first and one past the last.
    pages: RefCell<Vec<[u32; 2]>>,
    /// Group slots of published pages end here.
    slots: Cell<u32>,
    /// Lowered only by the overflow test.
    pub limit: std::cell::Cell<u32>,
    /// Main and mirror for one frame in flight. The laboratory waits for
    /// every frame, a client needs three of these.
    view: [Target; 2],
    /// Asked for in the last frame.
    gain: [Cell<f32>; 2],
}
impl Gpu {
    /// `triangles` over all levels of all pages that will ever be placed.
    pub fn new(d: &DeviceRef, triangles: u64) -> Self {
        let options = CompileOptions::new();
        options.set_fast_math_enabled(false);
        let library = d.new_library_with_source(include_str!("lod01.metal"), &options).unwrap();
        let steps = ["lod_begin", "lod_pick", "lod_sum", "lod_scan", "lod_check", "lod_want", "lod_choose", "lod_morph", "lod_place", "lod_copy", "lod_draws"]
            .iter()
            .map(|n| d.new_compute_pipeline_state_with_function(&library.get_function(n, None).unwrap()).unwrap())
            .collect();
        // Offsets and prefix sums are 32 bit on the GPU.
        assert!(triangles * 3 <= u64::from(u32::MAX));
        // Fresh shared memory is zero and takes no space until it is used.
        let zero = |bytes: u64| shared(d, bytes).unwrap();
        let view = || Target {
            amount: zero(u64::from(GROUPS) * 4),
            offset: zero(u64::from(CLUSTERS + 1) * 4),
            block: zero(u64::from(CLUSTERS.div_ceil(BLOCK) + 1) * 4),
            index: zero(u64::from(CAPACITY) * 4),
            draw: zero(u64::from(PAGES) * 2 * 20),
            fit: zero(256),
        };
        let store = Store { source: zero(triangles * 12), room: Room::new(0, triangles * 3), group: Room::new(1, GROUPS.into()) };
        Self {
            steps,
            clusters: zero(u64::from(CLUSTERS) * 64),
            store: Arc::new(store),
            bucket: zero(u64::from(PAGES * 2 + 1) * 4),
            group: zero(u64::from(GROUPS) * 32),
            n: 0.into(), pages: Default::default(), slots: 1.into(),
            limit: CAPACITY.into(), view: [view(), view()], gain: Default::default(),
        }
    }
    fn record(&self, i: u32, c: &sky_lod::dag::Cluster, base: u32) {
        let s = |s: &sky_lod::dag::Sphere| [s.c[0], s.c[1], s.c[2], s.r].map(f32::to_bits);
        let (a, b, e) = (s(&c.bounds), s(&c.own), s(&c.parent));
        let words = [a[0], a[1], a[2], a[3], b[0], b[1], b[2], b[3], e[0], e[1], e[2], e[3],
            c.error.to_bits(), c.parent_error.to_bits(), base / 3 + c.first, c.count];
        assert!(i < CLUSTERS);
        // SAFETY: in bounds. Only between frames, see `publish`.
        unsafe { self.clusters.contents().cast::<[u32; 16]>().add(i as usize).write(words) };
    }
    fn slot(&self, p: &Page, k: usize) {
        let g = &p.groups[k];
        let words = [g.sphere.c[0], g.sphere.c[1], g.sphere.c[2], g.sphere.r, g.error, g.start, 0., 0.];
        // SAFETY: `Store::groups` checked the slot. Only between frames.
        unsafe { self.group.contents().cast::<[f32; 8]>().add(p.slot as usize + k).write(words) };
    }
    /// First record of a page.
    pub fn first(&self, at: usize) -> u32 {
        self.pages.borrow()[at][0]
    }
    /// Makes a finished page visible from the next frame on. Its index lists
    /// are in place already. Call between frames.
    pub fn publish(&self, p: &Page) {
        let (first, at) = (self.n.get(), self.pages.borrow().len());
        assert!(at < PAGES as usize);
        let end = first + p.clusters.len() as u32;
        self.pages.borrow_mut().push([first, end]);
        self.n.set(end);
        self.fill(at, p);
    }
    /// Puts a page that was built again in the place of the old one. False
    /// when it has more clusters than fit there.
    pub fn swap(&self, at: usize, p: &Page) -> bool {
        let [first, end] = self.pages.borrow()[at];
        if p.clusters.len() as u32 > end - first {
            return false;
        }
        // SAFETY: in bounds, between frames.
        unsafe { std::ptr::write_bytes(self.clusters.contents().cast::<[u32; 16]>().add(first as usize), 0, (end - first) as usize) };
        self.fill(at, p);
        true
    }
    fn fill(&self, page: usize, p: &Page) {
        let [first, end] = self.pages.borrow()[page];
        self.slots.set(self.slots.get().max(p.slot + p.groups.len() as u32));
        for (k, c) in p.clusters.iter().enumerate() { self.record(first + k as u32, c, p.base); }
        for k in 0..p.groups.len() { self.slot(p, k); }
        let wet = p.dry.iter().position(|d| !d).unwrap_or(p.dry.len());
        assert!(p.dry[wet..].iter().all(|d| !d), "pages are sorted by clip state");
        // SAFETY: room for two starts per page and one end.
        unsafe { self.bucket.contents().cast::<u32>().add(page * 2).cast::<[u32; 3]>().write([first, first + wet as u32, end]) };
    }
    /// Writes changed records again after an edit.
    pub fn refresh(&self, p: &Page, first: u32, clusters: &[u32], groups: &[u32]) {
        for &k in clusters { self.record(first + k, &p.clusters[k as usize], p.base); }
        for &k in groups { self.slot(p, k as usize); }
    }
    pub fn select(&self, cmd: &CommandBufferRef, mirror: bool, gain: f32, eye: Vec3, origin: Vec3, sides: &[Vec4; 4]) {
        let n = self.n.get();
        let blocks = n.div_ceil(BLOCK);
        let buckets = self.pages.borrow().len() as u32 * 2;
        let groups = self.slots.get();
        if n == 0 { return; }
        let cut = Cut {
            side: sides.map(|s| s.to_array()),
            eye: eye.extend(gain).to_array(),
            origin: origin.extend(0.55).to_array(),
            sizes: [n, blocks, buckets, self.limit.get()],
        };
        self.gain[usize::from(mirror)].set(gain);
        let t = &self.view[usize::from(mirror)];
        let e = cmd.new_compute_command_encoder();
        e.set_label(if mirror { "LOD mirror" } else { "LOD main" });
        e.set_bytes(1, std::mem::size_of::<Cut>() as u64, (&cut as *const Cut).cast());
        for (i, b) in [(0, &self.clusters), (2, &t.offset), (3, &t.block), (4, &self.store.source), (5, &t.index), (6, &self.bucket), (7, &t.draw), (8, &self.group), (9, &t.amount), (10, &t.fit)] {
            e.set_buffer(i, Some(b), 0);
        }
        let [begin, pick, sum, scan, check, want, choose, morph, place, copy, draws] = &self.steps[..] else { unreachable!() };
        let run = |p: &ComputePipelineState, n: u32| {
            e.set_compute_pipeline_state(p);
            let w = p.thread_execution_width().min(u64::from(n));
            e.dispatch_threads(MTLSize::new(n.into(), 1, 1), MTLSize::new(w, 1, 1));
        };
        // Nothing happens here unless `lod_check` found the buffer too small.
        let again = |p: &ComputePipelineState, at: u64, w: u64| {
            e.set_compute_pipeline_state(p);
            e.dispatch_thread_groups_indirect(&t.fit, 8 + at * 12, MTLSize::new(w, 1, 1));
        };
        for (p, n) in [(begin, 1), (pick, n), (sum, blocks), (scan, 1), (check, 1)] { run(p, n); }
        for (p, at, w) in [(want, 3, 32), (choose, 2, 1), (pick, 1, 32), (sum, 0, 32), (scan, 2, 1)] { again(p, at, w); }
        for (p, n) in [(morph, groups), (place, blocks), (copy, n), (draws, buckets)] { run(p, n); }
        e.end_encoding();
    }
    pub fn draw(&self, e: &RenderCommandEncoderRef, lod: &Lod, mirror: bool, pipe: impl Fn(bool, bool) -> *const RenderPipelineStateRef) {
        let t = &self.view[usize::from(mirror)];
        for (n, page) in lod.pages.borrow().iter().enumerate() {
            e.set_vertex_buffer(0, Some(&page.v), 0);
            // Read only by the pipelines that change shapes.
            e.set_vertex_buffer(28, Some(&page.m), 0);
            e.set_vertex_buffer(29, Some(&t.amount), 0);
            for dry in [true, false] {
                // SAFETY: the pipelines outlive this encoder.
                e.set_render_pipeline_state(unsafe { &*pipe(page.facade, dry || !mirror) });
                let at = (2 * n + usize::from(!dry)) as u64 * 20;
                e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle, MTLIndexType::UInt32, &t.index, 0, &t.draw, at);
            }
        }
    }
    pub fn indices(&self, mirror: bool) -> *const u32 {
        self.view[usize::from(mirror)].index.contents().cast()
    }
    /// The indices of the last frame. After it has retired.
    pub fn chosen(&self, mirror: bool, count: u32) -> Vec<u32> {
        assert!(count <= CAPACITY);
        // SAFETY: in bounds, no command buffer is running.
        unsafe { std::slice::from_raw_parts(self.indices(mirror), count as usize) }.to_vec()
    }
    /// Every draw must begin where its page does, end on a cluster boundary
    /// inside the limit, and show it once.
    pub fn draws_are_whole(&self, mirror: bool) -> (bool, u32) {
        let t = &self.view[usize::from(mirror)];
        let n = self.pages.borrow().len() * 2;
        // SAFETY: the frame has retired.
        let (draws, offset, bucket) = unsafe {
            (std::slice::from_raw_parts(t.draw.contents().cast::<[u32; 5]>(), n),
             std::slice::from_raw_parts(t.offset.contents().cast::<u32>(), self.n.get() as usize + 1),
             std::slice::from_raw_parts(self.bucket.contents().cast::<u32>(), n + 1))
        };
        let good = draws.iter().zip(bucket.windows(2)).all(|(d, b)| {
            let own = &offset[b[0] as usize..=b[1] as usize];
            let end = d[2] + d[0];
            d[1] == 1 && d[3..] == [0, 0] && (d[0] == 0 || (d[2] == own[0] && end <= self.limit.get() && own.binary_search(&end).is_ok()))
        });
        (good, draws.iter().map(|d| d[0]).sum())
    }
    /// How much coarser than asked the last frame was, to fit into the index
    /// buffer, and how many indices it would have taken.
    pub fn fit(&self, mirror: bool) -> (f32, u32) {
        let t = &self.view[usize::from(mirror)];
        // SAFETY: no command buffer is running.
        let [used, wanted] = unsafe { t.fit.contents().cast::<[u32; 2]>().read() };
        let (asked, used) = (self.gain[usize::from(mirror)].get(), f32::from_bits(used));
        (if asked == used { 1. } else { asked / used }, wanted)
    }
    /// After the frame has retired.
    pub fn tally(&self, mirror: bool) -> Tally {
        let b = &self.view[usize::from(mirror)].block;
        // SAFETY: no command buffer is running.
        let total = unsafe { *b.contents().cast::<u32>().add(self.n.get().div_ceil(BLOCK) as usize) };
        let (relaxed, wanted) = self.fit(mirror);
        if relaxed > 1. { eprintln!("room for {} of {} triangles: tolerance x{relaxed:.3}", self.limit.get() / 3, wanted / 3); }
        // Beyond the last step whole clusters are left out.
        if total > self.limit.get() { eprintln!("index buffer overflow: {} of {} triangles", self.limit.get() / 3, total / 3); }
        Tally { clusters: 0, triangles: u64::from(total) / 3, ms: 0. }
    }
}
/// Pixels per metre at one metre, over the tolerance.
pub(super) fn gain(vp: &Mat4, size: [u32; 2], tau: f32) -> f32 {
    let (w, h) = (size[0] as f32, size[1] as f32);
    sky_lod::footprint::Lens { cot: vp.row(1).truncate().length(), width: w, pixels: h, output: h }.scale() / tau
}

/// Space comes back in any order and is used again.
#[test]
#[ignore = "no device needed, run with the others"]
fn lod01_room_is_used_again() {
    let r = Room::new(1, 101);
    let a: Vec<u64> = (0..10).map(|_| r.take(10).unwrap()).collect();
    assert_eq!((a[0], a[9], r.take(1)), (1, 91, None));
    for k in [3, 5, 4] { r.give(a[k], 10); }
    assert_eq!((r.take(31), r.take(30), r.take(1)), (None, Some(a[3]), None));
    r.give(a[3], 30);
    for k in [9, 0, 8, 1, 7, 2, 6] { r.give(a[k], 10); }
    assert_eq!(*r.0.lock().unwrap(), vec![[1, 101]]);
    r.take(100);
    assert_eq!((r.take(1), r.take(0)), (None, Some(0)));
}
