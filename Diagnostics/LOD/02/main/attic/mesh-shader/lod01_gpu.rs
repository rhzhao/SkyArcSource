//! GPU cluster choice: one compute encoder per view, then indirect draws.
use super::{Lod, Page, Tally};
use std::{cell::Cell, sync::{atomic::{AtomicU32, AtomicU64, Ordering}, Arc}};
use crate::apple::render::shared;
use glam::{Mat4, Vec3, Vec4};
use metal::*;

/// Indices per view. Overflow is reported, never drawn past the end.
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
}
/// Room for index lists and group slots. Pages come and go while flying, so
/// both are handed out piece by piece, from any thread.
pub(super) struct Store {
    source: Buffer,
    room: u64,
    next: AtomicU64,
    group: AtomicU32,
}
// SAFETY: a shared allocation. Every piece is written once, by its owner,
// before the main thread makes it known to the GPU.
unsafe impl Send for Store {}
unsafe impl Sync for Store {}
impl Store {
    /// First of `n` group slots. Slot 0 is for triangles that never change.
    pub fn groups(&self, n: usize) -> u32 {
        let first = self.group.fetch_add(n as u32, Ordering::Relaxed);
        assert!(first + (n as u32) < GROUPS, "slots are 16 bit");
        first
    }
    /// Copies a page's index lists and returns where they start.
    pub fn put(&self, ix: &[u32]) -> u32 {
        let first = self.next.fetch_add(ix.len() as u64, Ordering::Relaxed);
        assert!(first + ix.len() as u64 <= self.room, "index store is full");
        // SAFETY: this range belongs to this call alone and is in bounds.
        unsafe { std::ptr::copy_nonoverlapping(ix.as_ptr(), self.source.contents().cast::<u32>().add(first as usize), ix.len()) };
        first as u32
    }
    /// Overwrites one triangle with nothing. Between frames only.
    pub fn erase(&self, triangle: u32) {
        assert!((u64::from(triangle) + 1) * 3 <= self.room);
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
    /// Per cluster: its first small mesh and how many. For mesh shaders.
    lets: Buffer,
    pub store: Arc<Store>,
    bucket: Buffer,
    group: Buffer,
    /// Records in use. All zero records in between are never chosen.
    n: Cell<u32>,
    pages: Cell<u32>,
    /// Lowered only by the overflow test.
    pub limit: std::cell::Cell<u32>,
    /// Main and mirror for one frame in flight. The laboratory waits for
    /// every frame, a client needs three of these.
    view: [Target; 2],
}
impl Gpu {
    /// `triangles` over all levels of all pages that will ever be placed.
    pub fn new(d: &DeviceRef, triangles: u64) -> Self {
        let options = CompileOptions::new();
        options.set_fast_math_enabled(false);
        let library = d.new_library_with_source(include_str!("lod01.metal"), &options).unwrap();
        let steps = ["lod_morph", "lod_pick", "lod_sum", "lod_scan", "lod_place", "lod_copy", "lod_draws", "lod_pick_lets", "lod_list", "lod_grids"]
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
        };
        let store = Store { source: zero(triangles * 12), room: triangles * 3, next: 0.into(), group: 1.into() };
        Self {
            steps,
            clusters: zero(u64::from(CLUSTERS) * 64),
            lets: zero(u64::from(CLUSTERS) * 8),
            store: Arc::new(store),
            bucket: zero(u64::from(PAGES * 2 + 1) * 4),
            group: zero(u64::from(GROUPS) * 32),
            n: 0.into(), pages: 0.into(),
            limit: CAPACITY.into(), view: [view(), view()],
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
    /// Makes a finished page visible from the next frame on. Its index lists
    /// are in place already. Call between frames.
    pub fn publish(&self, p: &Page) -> u32 {
        let (first, page) = (self.n.get(), self.pages.get());
        assert!(page < PAGES);
        for (k, c) in p.clusters.iter().enumerate() { self.record(first + k as u32, c, p.base); }
        for k in 0..p.groups.len() { self.slot(p, k); }
        if let Some(m) = &p.mesh {
            // SAFETY: in bounds as above, between frames.
            unsafe { std::ptr::copy_nonoverlapping(m.of.as_ptr(), self.lets.contents().cast::<[u32; 2]>().add(first as usize), m.of.len()) };
        }
        let wet = p.dry.iter().position(|d| !d).unwrap_or(p.dry.len());
        assert!(p.dry[wet..].iter().all(|d| !d), "pages are sorted by clip state");
        let end = first + p.clusters.len() as u32;
        // SAFETY: room for two starts per page and one end.
        unsafe { self.bucket.contents().cast::<u32>().add(page as usize * 2).cast::<[u32; 3]>().write([first, first + wet as u32, end]) };
        self.n.set(end);
        self.pages.set(page + 1);
        first
    }
    /// Takes a page out again. Its records become zero, its memory stays.
    pub fn retire(&self, first: u32, n: usize) {
        assert!(first as usize + n <= self.n.get() as usize);
        // SAFETY: in bounds, between frames.
        unsafe { std::ptr::write_bytes(self.clusters.contents().cast::<[u32; 16]>().add(first as usize), 0, n) };
    }
    /// Writes changed records again after an edit.
    pub fn refresh(&self, p: &Page, first: u32, clusters: &[u32], groups: &[u32]) {
        for &k in clusters { self.record(first + k, &p.clusters[k as usize], p.base); }
        for &k in groups { self.slot(p, k as usize); }
    }
    pub fn select(&self, cmd: &CommandBufferRef, mirror: bool, mesh: bool, gain: f32, eye: Vec3, origin: Vec3, sides: &[Vec4; 4]) {
        let n = self.n.get();
        let blocks = n.div_ceil(BLOCK);
        let buckets = self.pages.get() * 2;
        let groups = self.store.group.load(Ordering::Relaxed);
        if n == 0 { return; }
        let cut = Cut {
            side: sides.map(|s| s.to_array()),
            eye: eye.extend(gain).to_array(),
            origin: origin.extend(0.55).to_array(),
            sizes: [n, blocks, buckets, self.limit.get()],
        };
        let t = &self.view[usize::from(mirror)];
        let e = cmd.new_compute_command_encoder();
        e.set_label(if mirror { "LOD mirror" } else { "LOD main" });
        e.set_bytes(1, std::mem::size_of::<Cut>() as u64, (&cut as *const Cut).cast());
        for (i, b) in [(0, &self.clusters), (2, &t.offset), (3, &t.block), (4, &self.store.source), (5, &t.index), (6, &self.bucket), (7, &t.draw), (8, &self.group), (9, &t.amount), (10, &self.lets)] {
            e.set_buffer(i, Some(b), 0);
        }
        let steps = if mesh { [0, 7, 2, 3, 4, 8, 9] } else { [0, 1, 2, 3, 4, 5, 6] };
        for (p, n) in steps.map(|i| &self.steps[i]).into_iter().zip([groups, n, blocks, 1, blocks, n, buckets]) {
            e.set_compute_pipeline_state(p);
            let w = p.thread_execution_width().min(u64::from(n));
            e.dispatch_threads(MTLSize::new(n.into(), 1, 1), MTLSize::new(w, 1, 1));
        }
        e.end_encoding();
    }
    pub fn draw(&self, e: &RenderCommandEncoderRef, lod: &Lod, mirror: bool, mesh: bool, pipe: impl Fn(bool, bool) -> *const RenderPipelineStateRef) {
        let t = &self.view[usize::from(mirror)];
        if mesh {
            e.set_mesh_buffer(29, Some(&t.amount), 0);
            e.set_mesh_buffer(24, Some(&t.index), 0);
        }
        for (n, page) in lod.pages.borrow().iter().enumerate() {
            if mesh {
                let m = page.mesh.as_ref().expect("MESH was set before loading");
                for (i, b) in [(0, &page.v), (28, &page.m), (21, &m.lets), (22, &m.vertices), (23, &m.triangles)] {
                    e.set_mesh_buffer(i, Some(b), 0);
                }
                for dry in [true, false] {
                    // SAFETY: the pipelines outlive this encoder.
                    e.set_render_pipeline_state(unsafe { &*pipe(page.facade, dry || !mirror) });
                    let at = (2 * n + usize::from(!dry)) as u64 * 20;
                    e.set_mesh_buffer(25, Some(&t.draw), at);
                    let one = MTLSize::new(1, 1, 1);
                    e.draw_mesh_threadgroups_with_indirect_buffer(&t.draw, at, one, MTLSize::new(super::mesh::WIDTH, 1, 1));
                }
                continue;
            }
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
    /// Every draw must end on a cluster boundary inside the limit.
    pub fn draws_are_whole(&self, mirror: bool) -> (bool, u32) {
        let t = &self.view[usize::from(mirror)];
        let n = self.pages.get() as usize * 2;
        // SAFETY: the frame has retired.
        let (draws, offset) = unsafe {
            (std::slice::from_raw_parts(t.draw.contents().cast::<[u32; 5]>(), n),
             std::slice::from_raw_parts(t.offset.contents().cast::<u32>(), self.n.get() as usize + 1))
        };
        let good = draws.iter().all(|d| d[0] == 0 || (d[2] + d[0] <= self.limit.get() && offset.binary_search(&(d[2] + d[0])).is_ok()));
        (good, draws.iter().map(|d| d[0]).sum())
    }
    /// After the frame has retired.
    pub fn tally(&self, mirror: bool, mesh: bool) -> Tally {
        let b = &self.view[usize::from(mirror)].block;
        // SAFETY: no command buffer is running.
        let total = unsafe { *b.contents().cast::<u32>().add(self.n.get().div_ceil(BLOCK) as usize) };
        assert!(total <= CAPACITY, "index buffer overflow {total}");
        if mesh { return Tally { clusters: total.into(), triangles: 0, ms: 0. }; }
        Tally { clusters: 0, triangles: u64::from(total) / 3, ms: 0. }
    }
}
/// Pixels per metre at one metre, over the tolerance.
pub(super) fn gain(vp: &Mat4, size: [u32; 2], tau: f32) -> f32 {
    let (w, h) = (size[0] as f32, size[1] as f32);
    sky_lod::footprint::Lens { cot: vp.row(1).truncate().length(), width: w, pixels: h, output: h }.scale() / tau
}
