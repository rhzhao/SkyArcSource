//! GPU cluster choice: one compute encoder per view, then indirect draws.
use super::{Lod, Tally};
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
pub(super) struct Gpu {
    steps: Vec<ComputePipelineState>,
    clusters: Buffer,
    source: Buffer,
    bucket: Buffer,
    group: Buffer,
    groups: u32,
    n: u32,
    /// Lowered only by the overflow test.
    pub limit: std::cell::Cell<u32>,
    /// Main and mirror for one frame in flight. The laboratory waits for
    /// every frame, a client needs three of these.
    view: [Target; 2],
}
impl Gpu {
    pub fn new(d: &DeviceRef, lod: &Lod) -> Self {
        let options = CompileOptions::new();
        options.set_fast_math_enabled(false);
        let library = d.new_library_with_source(include_str!("lod01.metal"), &options).unwrap();
        let steps = ["lod_morph", "lod_pick", "lod_sum", "lod_scan", "lod_place", "lod_copy", "lod_draws"]
            .iter()
            .map(|n| d.new_compute_pipeline_state_with_function(&library.get_function(n, None).unwrap()).unwrap())
            .collect();
        let n: usize = lod.pages.iter().map(|p| p.clusters.len()).sum();
        let total: usize = lod.pages.iter().map(|p| p.ix.len()).sum();
        // Offsets and prefix sums are 32 bit on the GPU.
        assert!(total <= u32::MAX as usize && n < u32::MAX as usize);
        let clusters = shared(d, n as u64 * 64).unwrap();
        let source = shared(d, total as u64 * 4).unwrap();
        // SAFETY: fresh shared allocations of exactly this size, no GPU user.
        let (out, ix) = unsafe {
            (std::slice::from_raw_parts_mut(clusters.contents().cast::<[u32; 16]>(), n),
             std::slice::from_raw_parts_mut(source.contents().cast::<u32>(), total))
        };
        let (mut k, mut first) = (0, 0usize);
        let mut bucket = vec![];
        for p in &lod.pages {
            bucket.push(k as u32);
            let wet = p.dry.iter().position(|d| !d).unwrap_or(p.dry.len());
            assert!(p.dry[wet..].iter().all(|d| !d), "pages are sorted by clip state");
            bucket.push((k + wet) as u32);
            for c in &p.clusters {
                let s = |s: &sky_lod::dag::Sphere| [s.c[0], s.c[1], s.c[2], s.r].map(f32::to_bits);
                let (a, b, e) = (s(&c.bounds), s(&c.own), s(&c.parent));
                out[k] = [a[0], a[1], a[2], a[3], b[0], b[1], b[2], b[3], e[0], e[1], e[2], e[3],
                    c.error.to_bits(), c.parent_error.to_bits(), c.first + (first / 3) as u32, c.count];
                k += 1;
            }
            ix[first..first + p.ix.len()].copy_from_slice(&p.ix);
            first += p.ix.len();
        }
        bucket.push(k as u32);
        let n = n as u32;
        let group: Vec<[f32; 8]> = std::iter::once([0.; 8])
            .chain(lod.pages.iter().flat_map(|p| &p.groups).map(|g| [g.sphere.c[0], g.sphere.c[1], g.sphere.c[2], g.sphere.r, g.error, g.start, 0., 0.]))
            .collect();
        let view = || Target {
            amount: shared(d, group.len() as u64 * 4).unwrap(),
            offset: shared(d, u64::from(n + 1) * 4).unwrap(),
            block: shared(d, u64::from(n.div_ceil(BLOCK) + 1) * 4).unwrap(),
            index: shared(d, u64::from(CAPACITY) * 4).unwrap(),
            draw: shared(d, bucket.len() as u64 * 20).unwrap(),
        };
        Self {
            steps, clusters, source,
            bucket: crate::apple::render::buffer(d, bytemuck::cast_slice(&bucket)).unwrap(),
            group: crate::apple::render::buffer(d, bytemuck::cast_slice(&group)).unwrap(),
            groups: group.len() as u32,
            n, limit: CAPACITY.into(), view: [view(), view()],
        }
    }
    pub fn select(&self, cmd: &CommandBufferRef, mirror: bool, gain: f32, eye: Vec3, origin: Vec3, sides: &[Vec4; 4]) {
        let blocks = self.n.div_ceil(BLOCK);
        let buckets = (self.bucket.length() / 4 - 1) as u32;
        let cut = Cut {
            side: sides.map(|s| s.to_array()),
            eye: eye.extend(gain).to_array(),
            origin: origin.extend(0.55).to_array(),
            sizes: [self.n, blocks, buckets, self.limit.get()],
        };
        let t = &self.view[usize::from(mirror)];
        let e = cmd.new_compute_command_encoder();
        e.set_label(if mirror { "LOD mirror" } else { "LOD main" });
        e.set_bytes(1, std::mem::size_of::<Cut>() as u64, (&cut as *const Cut).cast());
        for (i, b) in [(0, &self.clusters), (2, &t.offset), (3, &t.block), (4, &self.source), (5, &t.index), (6, &self.bucket), (7, &t.draw), (8, &self.group), (9, &t.amount)] {
            e.set_buffer(i, Some(b), 0);
        }
        for (p, n) in self.steps.iter().zip([self.groups, self.n, blocks, 1, blocks, self.n, buckets]) {
            e.set_compute_pipeline_state(p);
            let w = p.thread_execution_width().min(u64::from(n));
            e.dispatch_threads(MTLSize::new(n.into(), 1, 1), MTLSize::new(w, 1, 1));
        }
        e.end_encoding();
    }
    pub fn draw(&self, e: &RenderCommandEncoderRef, lod: &Lod, mirror: bool, pipe: impl Fn(bool, bool) -> *const RenderPipelineStateRef) {
        let t = &self.view[usize::from(mirror)];
        for (n, page) in lod.pages.iter().enumerate() {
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
        let n = self.bucket.length() as usize / 4 - 1;
        // SAFETY: the frame has retired.
        let (draws, offset) = unsafe {
            (std::slice::from_raw_parts(t.draw.contents().cast::<[u32; 5]>(), n),
             std::slice::from_raw_parts(t.offset.contents().cast::<u32>(), self.n as usize + 1))
        };
        let good = draws.iter().all(|d| d[0] == 0 || (d[2] + d[0] <= self.limit.get() && offset.binary_search(&(d[2] + d[0])).is_ok()));
        (good, draws.iter().map(|d| d[0]).sum())
    }
    /// After the frame has retired.
    pub fn tally(&self, mirror: bool) -> Tally {
        let b = &self.view[usize::from(mirror)].block;
        // SAFETY: no command buffer is running.
        let total = unsafe { *b.contents().cast::<u32>().add(b.length() as usize / 4 - 1) };
        assert!(total <= CAPACITY, "index buffer overflow {total}");
        Tally { clusters: 0, triangles: u64::from(total) / 3, ms: 0. }
    }
}
/// Pixels per metre at one metre, over the tolerance.
pub(super) fn gain(vp: &Mat4, size: [u32; 2], tau: f32) -> f32 {
    let (w, h) = (size[0] as f32, size[1] as f32);
    sky_lod::footprint::Lens { cot: vp.row(1).truncate().length(), width: w, pixels: h, output: h }.scale() / tau
}
