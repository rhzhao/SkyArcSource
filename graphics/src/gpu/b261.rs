//! Arc07 Dev experiment. Only main-view facade geometry changes. The captured
//! mesh, its independent shadow/mirror representations and the ray grid stay in
//! the same Renderer. A rejected page always uses the original draw sequence.
use super::{array, bind, Gpu, Mesh};
use crate::world::survey::{FacadeVertex, FACADE_STRIDE};
use glam::{Mat4, Vec3, Vec4};
use std::cell::RefCell;
use wgpu::{self as w, BufferUsages as U};

mod cpu;
mod loader;

const COMPUTE: &str = include_str!("b261/compute.wgsl");
const SENTINEL: f32 = 1.0e30;

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
struct Cluster {
    bounds: [f32; 4],
    own: [f32; 4],
    parent: [f32; 4],
    error: f32,
    parent_error: f32,
    first: u32,
    count: u32,
}
struct Data {
    vertices: Vec<u8>,
    indices: Vec<u32>,
    clusters: Vec<Cluster>,
}

#[repr(C)]
#[derive(Clone, Copy, Debug, bytemuck::Pod, bytemuck::Zeroable)]
struct Cut {
    side: [[f32; 4]; 4],
    eye: [f32; 4],
    origin: [f32; 4],
    extra: [f32; 4],
}
const _: () = assert!(size_of::<Cluster>() == 64 && size_of::<Cut>() == 112);

#[derive(Debug, Clone, Copy, PartialEq)]
struct Config {
    gpu: bool,
    tau: f32,
}
impl Config {
    fn parse(value: &str) -> Option<Self> {
        let (gpu, number) = match value.as_bytes().first()? {
            b'g' => (true, &value[1..]),
            b'c' => (false, &value[1..]),
            b'1' if value == "1" => (true, value),
            _ => return None,
        };
        let tau: f32 = number.parse().ok()?;
        (tau == 0. || (0.001..=10_000.).contains(&tau)).then_some(Self { gpu, tau })
    }

    fn cut(
        self,
        vp: Mat4,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> Option<Cut> {
        let scale = 0.5 * vp.row(1).truncate().length() * height as f32;
        let gain = if self.tau == 0. {
            SENTINEL
        } else {
            scale / self.tau
        };
        if !scale.is_finite()
            || scale <= 0.
            || !gain.is_finite()
            || !origin.is_finite()
            || !eye.is_finite()
            || !planes.iter().all(|v| v.is_finite())
            || !(cutoff > 0.)
        {
            return None;
        }
        Some(Cut {
            side: planes.map(|p| p.to_array()),
            eye: eye.extend(gain).to_array(),
            origin: origin.extend(0.55).to_array(),
            extra: [cutoff.min(SENTINEL), 0., 0., 0.],
        })
    }
}

// Broad phase only. Include every level and expand by a metre so a borderline
// page is always resolved by the per-cluster, per-view tests.
struct Bounds {
    center: Vec3,
    half: Vec3,
}

impl Bounds {
    fn visible(&self, cut: &Cut) -> bool {
        let local = self.center - Vec3::from_slice(&cut.origin);
        cut.side.iter().all(|&plane| {
            let n = Vec3::from_slice(&plane);
            n.dot(local) + plane[3] >= -n.abs().dot(self.half)
        })
    }
}

impl Data {
    // Each range is consumed at most once. A buffer sized for the whole page
    // therefore covers even an all-levels cut. Keep triangle order stable.
    fn validate(&mut self, limits: &w::Limits, gpu: bool) -> Result<Bounds, &'static str> {
        let bytes = self.vertices.len() as u64;
        let vertices = bytes / FACADE_STRIDE;
        let count = self.indices.len() as u64;
        let n = self.clusters.len() as u64;
        if vertices == 0
            || bytes % FACADE_STRIDE != 0
            || bytes > limits.max_buffer_size
            || count == 0
            || count % 3 != 0
            || count > u32::MAX as u64
            || 4 * count > limits.max_buffer_size
            || n == 0
            || n > count / 3
        {
            return Err("invalid vertex/index extent");
        }
        if gpu {
            let max_storage =
                u64::from(limits.max_storage_buffer_binding_size).min(limits.max_buffer_size);
            if 4 * count > max_storage
                || n * 64 > max_storage
                || n.div_ceil(4) > u64::from(limits.max_compute_workgroups_per_dimension)
            {
                return Err("page exceeds compute binding or dispatch limit");
            }
        }
        if self.indices.iter().any(|&i| u64::from(i) >= vertices) {
            return Err("index outside packed vertices");
        }
        let mut lo = Vec3::splat(f32::INFINITY);
        let mut hi = Vec3::splat(f32::NEG_INFINITY);
        let mut end = 0_u64;
        for c in &mut self.clusters {
            if u64::from(c.first) != end || !(1..=128).contains(&c.count) {
                return Err("cluster gap, overlap or size");
            }
            end += u64::from(c.count);
            for s in [c.bounds, c.own, c.parent] {
                if s[3] < 0. || !s.iter().all(|v| v.abs() <= 1.0e8) {
                    return Err("invalid bounding sphere");
                }
            }
            if c.parent_error == f32::INFINITY {
                c.parent_error = SENTINEL;
            }
            if !(0.0..=1.0e8).contains(&c.error)
                || !(c.parent_error > c.error
                    && (c.parent_error <= 1.0e8 || c.parent_error == SENTINEL))
            {
                return Err("non-monotone or invalid errors");
            }
            let center = Vec3::from_slice(&c.bounds);
            let extent = Vec3::splat(c.bounds[3]);
            lo = lo.min(center - extent);
            hi = hi.max(center + extent);
        }
        if end * 3 != count {
            return Err("cluster coverage does not match source indices");
        }
        Ok(Bounds {
            center: (lo + hi) * 0.5,
            half: (hi - lo) * 0.5 + Vec3::ONE,
        })
    }
}

fn buffer(d: &w::Device, label: &str, size: u64, usage: U) -> w::Buffer {
    d.create_buffer(&w::BufferDescriptor {
        label: Some(label),
        size,
        usage,
        mapped_at_creation: false,
    })
}

struct Compute {
    layout: w::BindGroupLayout,
    params: w::Buffer,
    steps: [w::ComputePipeline; 3],
}

impl Compute {
    fn new(d: &w::Device) -> Option<Self> {
        let limits = d.limits();
        if limits.max_storage_buffers_per_shader_stage < 6
            || limits.max_bindings_per_bind_group < 7
            || limits.max_compute_workgroup_size_x < 128
            || limits.max_compute_invocations_per_workgroup < 128
            || limits.max_compute_workgroup_storage_size < 2048
        {
            eprintln!("[B261] insufficient compute resources, using original city");
            return None;
        }
        let entries = [0, 1, 2, 3, 4, 5, 6].map(|binding| w::BindGroupLayoutEntry {
            binding,
            visibility: w::ShaderStages::COMPUTE,
            ty: w::BindingType::Buffer {
                ty: if binding == 1 {
                    w::BufferBindingType::Uniform
                } else {
                    w::BufferBindingType::Storage {
                        read_only: matches!(binding, 0 | 4),
                    }
                },
                has_dynamic_offset: false,
                min_binding_size: None,
            },
            count: None,
        });
        let layout = d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
            label: Some("B261 cluster bindings"),
            entries: &entries,
        });
        let pipeline_layout = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: Some("B261 cluster pipeline layout"),
            bind_group_layouts: &[&layout],
            push_constant_ranges: &[],
        });
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("B261 stable cluster compaction"),
            source: w::ShaderSource::Wgsl(COMPUTE.into()),
        });
        let steps = ["lod_pick", "lod_scan", "lod_copy"].map(|entry| {
            d.create_compute_pipeline(&w::ComputePipelineDescriptor {
                label: Some(entry),
                layout: Some(&pipeline_layout),
                module: &module,
                entry_point: Some(entry),
                compilation_options: Default::default(),
                cache: None,
            })
        });
        let params = buffer(
            d,
            "B261 view",
            size_of::<Cut>() as u64,
            U::UNIFORM | U::COPY_DST,
        );
        Some(Self {
            layout,
            params,
            steps,
        })
    }

    fn upload(&self, d: &w::Device, data: &Data, output: &w::Buffer) -> Batch {
        let n = data.clusters.len() as u32;
        let blocks = n.div_ceil(128);
        let clusters = array(d, "B261 clusters", &data.clusters, U::STORAGE);
        let source = array(d, "B261 cluster indices", &data.indices, U::STORAGE);
        let offsets = buffer(d, "B261 offsets", 4 * u64::from(n + 1), U::STORAGE);
        let totals = buffer(
            d,
            "B261 block offsets",
            4 * u64::from(blocks + 1),
            U::STORAGE,
        );
        let args = buffer(
            d,
            "B261 indexed draw",
            20,
            U::STORAGE | U::INDIRECT | U::COPY_SRC,
        );
        let resources = [
            &clusters,
            &self.params,
            &offsets,
            &totals,
            &source,
            output,
            &args,
        ]
        .map(|b| b.as_entire_binding());
        // The bind group retains the source and scratch buffers.
        let group = bind(d, &self.layout, &resources);
        Batch::Gpu {
            group,
            args,
            dispatch: [blocks, 1, n.div_ceil(4)],
        }
    }

    fn select(
        &self,
        encoder: &mut w::CommandEncoder,
        queue: &w::Queue,
        cut: &Cut,
        draws: &[Draw<'_>],
    ) {
        if !draws.iter().any(|d| matches!(d, Draw::Page(..))) {
            return;
        }
        // Same submission boundary as the renderer's world uniform.
        queue.write_buffer(&self.params, 0, bytemuck::bytes_of(cut));
        let mut p = encoder.begin_compute_pass(&w::ComputePassDescriptor {
            label: Some("B261 select, scan, compact"),
            timestamp_writes: None,
        });
        for (i, step) in self.steps.iter().enumerate() {
            p.set_pipeline(step);
            for draw in draws {
                if let Draw::Page(
                    Page {
                        batch:
                            Batch::Gpu {
                                group, dispatch, ..
                            },
                        ..
                    },
                    _,
                ) = draw
                {
                    p.set_bind_group(0, group, &[]);
                    p.dispatch_workgroups(dispatch[i], 1, 1);
                }
            }
        }
    }
}

enum Batch {
    Gpu {
        group: w::BindGroup,
        args: w::Buffer,
        dispatch: [u32; 3],
    },
    Cpu {
        clusters: Vec<Cluster>,
        indices: Vec<u32>,
    },
}
struct Page {
    bounds: Bounds,
    vertices: w::Buffer,
    output: w::Buffer,
    batch: Batch,
}

impl Page {
    fn load(
        d: &w::Device,
        compute: Option<&Compute>,
        id: usize,
        mesh: &Mesh,
    ) -> Result<Self, String> {
        if !FacadeVertex::supports(mesh) {
            return Err("mixed page".into());
        }
        let mut data = loader::load(id, mesh, true)?;
        let bounds = data.validate(&d.limits(), compute.is_some())?;
        let vertices = array(d, "B261 facades", &data.vertices, U::VERTEX);
        let usage = if compute.is_some() {
            U::STORAGE
        } else {
            U::COPY_DST
        };
        let output = buffer(
            d,
            "B261 visible indices",
            data.indices.len() as u64 * 4,
            U::INDEX | usage,
        );
        let batch = if let Some(compute) = compute {
            compute.upload(d, &data, &output)
        } else {
            Batch::Cpu {
                clusters: data.clusters,
                indices: data.indices,
            }
        };
        Ok(Self {
            bounds,
            vertices,
            output,
            batch,
        })
    }
}

pub(super) struct Scene {
    config: Config,
    compute: Option<Compute>,
    pages: Vec<Option<Page>>,
    scratch: RefCell<Vec<u32>>,
}

impl Scene {
    pub(super) fn new(d: &w::Device, flight: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) || !flight {
            return None;
        }
        let config = Config::parse(&std::env::var("SKY261_B").ok()?)?;
        let compute = if config.gpu {
            Some(Compute::new(d)?)
        } else {
            None
        };
        Some(Self {
            config,
            compute,
            pages: vec![None], // Page zero also draws ships. It always follows the original path.
            scratch: RefCell::new(Vec::new()),
        })
    }

    pub(super) fn add(&mut self, d: &w::Device, id: usize, mesh: &Mesh) {
        assert_eq!(id, self.pages.len(), "B261 district order");
        let page = Page::load(d, self.compute.as_ref(), id, mesh)
            .map_err(|reason| {
                eprintln!("[B261] original page {id:02}: {reason}");
            })
            .ok();
        self.pages.push(page);
    }

    pub(super) fn finish(self, terrain: &Mesh) -> Option<Self> {
        let loaded = self.pages.iter().flatten().count();
        if loaded == 0 {
            eprintln!("[B261] no compatible pages, using original city");
            return None;
        }
        if let Err(reason) = loader::terrain_valid(terrain) {
            eprintln!("[B261] rejected whole hierarchy: {reason}");
            return None;
        }
        let vertex_bytes: u64 = self.pages.iter().flatten().map(|p| p.vertices.size()).sum();
        let index_bytes: u64 = self.pages.iter().flatten().map(|p| p.output.size()).sum();
        eprintln!("[B261] {:?}, {loaded}/{} districts, packed vertices {vertex_bytes} B, index capacity {index_bytes} B per copy", self.config, self.pages.len()-1);
        Some(self)
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn prepare(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        vp: Mat4,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> Option<Frame<'_>> {
        let cut = self.config.cut(vp, height, planes, origin, eye, cutoff)?;
        let mut draws = Vec::with_capacity(self.pages.len());
        for page in &self.pages {
            let Some(page) = page else {
                draws.push(Draw::Original);
                continue;
            };
            if !page.bounds.visible(&cut) {
                draws.push(Draw::Empty);
                continue;
            }
            let count = match &page.batch {
                Batch::Gpu { .. } => 0,
                Batch::Cpu { clusters, indices } => {
                    let mut scratch = self.scratch.borrow_mut();
                    scratch.clear();
                    cpu::select(clusters, indices, &cut, &mut scratch);
                    if scratch.is_empty() {
                        draws.push(Draw::Empty);
                        continue;
                    }
                    gpu.queue
                        .write_buffer(&page.output, 0, bytemuck::cast_slice(&scratch));
                    scratch.len() as u32
                }
            };
            draws.push(Draw::Page(page, count));
        }
        if let Some(compute) = &self.compute {
            compute.select(encoder, &gpu.queue, &cut, &draws);
        }
        Some(Frame {
            draws: draws.into_iter(),
        })
    }
}

enum Draw<'a> {
    Original,
    Empty,
    Page(&'a Page, u32),
}
pub(super) struct Frame<'a> {
    draws: std::vec::IntoIter<Draw<'a>>,
}
impl Frame<'_> {
    // Called exactly once per original place, after selecting its main pipeline.
    pub(super) fn draw_next(&mut self, pass: &mut w::RenderPass<'_>) -> bool {
        match self.draws.next() {
            None | Some(Draw::Original) => false,
            Some(Draw::Empty) => true,
            Some(Draw::Page(page, count)) => {
                pass.set_vertex_buffer(0, page.vertices.slice(..));
                pass.set_index_buffer(page.output.slice(..), w::IndexFormat::Uint32);
                match &page.batch {
                    Batch::Gpu { args, .. } => pass.draw_indexed_indirect(args, 0),
                    Batch::Cpu { .. } => pass.draw_indexed(0..count, 0, 0..1),
                }
                true
            }
        }
    }
}
