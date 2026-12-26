//! Mac Dev Arc07 flight. Only main-view facade geometry changes. The captured
//! mesh, its independent shadow/mirror representations and the ray grid stay in
//! the same Renderer. A rejected generation retains the complete original city.
use super::{array, bind, Gpu, Mesh};
use crate::world::survey::{FacadeVertex, FACADE_STRIDE};
use glam::{Mat4, Vec3, Vec4};
use wgpu::{self as w, BufferUsages as U};

mod base;
mod base_loader;
#[cfg(test)]
mod cpu;
mod lens;
mod lifecycle;
#[path="b261/gate.rs"]
mod daily;
pub(super) mod startup;
pub(super) mod staged;
use startup::{timed,Phase};
mod pack;
const PACKED:&str=include_str!("b261/packed.wgsl");
mod k14_algorithm;
pub(super) mod key14;
pub(super) mod glow;
pub(super) mod glow_gpu;
#[cfg(all(test, target_os="macos", feature="dev", not(any(feature="survey143",feature="apple-native"))))]
mod glow_tests;
mod batches;
mod share;
mod capacity;
mod rescue;
pub(super) mod watch;
#[cfg(all(test, target_os="macos"))]
mod rescue_tests;
mod loader;
mod facade_guard;

#[cfg(test)]
const COMPUTE: &str = include_str!("b261/compute.wgsl");
#[cfg(test)]
const CLASSIC: &str = include_str!("b261/classic.wgsl");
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
    #[cfg(test)]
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
        // Both external and cockpit lenses are infinite reversed-Z. The
        // transformed depth numerator is a constant equal to the near plane.
        let vp=lens::normalize(vp,None)?;
        let depth = vp.row(2);
        if !depth.is_finite() || depth.w <= 0. || depth.truncate().length_squared() > 1e-12 {
            return None;
        }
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
            origin: origin.extend(depth.w).to_array(),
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
        let range = cut.extra[0];
        if range <= 1e18 {
            let delta = ((self.center-Vec3::from_slice(&cut.eye)).abs()-self.half).max(Vec3::ZERO);
            if delta.length_squared() > range*range {return false}
        }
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
        self.validate_stride(limits, gpu, FACADE_STRIDE)
    }
    fn validate_stride(&mut self, limits:&w::Limits, gpu:bool, stride:u64) -> Result<Bounds, &'static str> {
        let bytes = self.vertices.len() as u64;
        let vertices = bytes / stride;
        let count = self.indices.len() as u64;
        let n = self.clusters.len() as u64;
        if vertices == 0
            || bytes % stride != 0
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
                || n.div_ceil(4) > u64::from(limits.max_compute_workgroups_per_dimension.min(65535))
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

#[cfg(all(test,target_os="macos"))]
mod slim_tests;

struct Compute {
    slim:bool,
    #[cfg(all(test,target_os="macos"))]
    slim_calls:std::cell::Cell<u32>,
    #[cfg(all(test,target_os="macos"))]
    slim_probe:bool,
    packed:bool,
    copy_width:u32,
    layout: w::BindGroupLayout,
    params: w::Buffer,
    steps: [w::ComputePipeline; 4],
}

impl Compute {
    fn new(d: &w::Device) -> Option<Self> {
        let limits = d.limits();
        if limits.max_storage_buffers_per_shader_stage < 8
            || limits.max_bindings_per_bind_group < 9
            || limits.max_compute_workgroup_size_x < 128
            || limits.max_compute_invocations_per_workgroup < 128
            || limits.max_compute_workgroup_storage_size < 2048
        {
            eprintln!("[B261] insufficient compute resources, using original city");
            return None;
        }
        let entries = [0, 1, 2, 3, 4, 5, 6, 7, 8].map(|binding| w::BindGroupLayoutEntry {
            binding,
            visibility: w::ShaderStages::COMPUTE,
            ty: w::BindingType::Buffer {
                ty: if binding == 1 {
                    w::BufferBindingType::Uniform
                } else {
                    w::BufferBindingType::Storage {
                        read_only: matches!(binding, 0 | 4 | 7 | 8),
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
        let (source,copy_width,packed)=(PACKED,32u32,true);
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("B261 stable cluster compaction"),
            source: w::ShaderSource::Wgsl(source.into()),
        });
        let steps = ["lod_groups", "lod_pick", "lod_scan", "lod_copy"].map(|entry| {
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
            copy_width,
            packed,
            slim:true,
            #[cfg(all(test,target_os="macos"))]
            slim_calls:std::cell::Cell::new(0),
            #[cfg(all(test,target_os="macos"))]
            slim_probe:false,
        })
    }

    #[cfg(test)]
    fn upload(&self, d:&w::Device, data:&Data, output:&w::Buffer) -> Batch {
        let vertices=data.indices.iter().copied().max().unwrap_or(0).saturating_add(1);
        let owned=Data{vertices:Vec::new(),indices:data.indices.clone(),clusters:data.clusters.clone()};
        match self.upload_inner(d,owned,output,vertices) {
            Ok((batch,_,_)) => batch,
            Err(_) => {
                // Only deliberate malformed-input probes reach this branch.
                // Production rejects the whole unpublished page instead.
                let bad=pack::Source::poison(data);
                let plan=rescue::Plan::build(&bad.clusters,bad.words.len(),self.packed,vertices);
                self.upload_plan(d,&plan,&bad.words,output).0
            }
        }
    }

    fn upload_inner(&self,d:&w::Device,mut data:Data,output:&w::Buffer,vertices:u32)->Result<(Batch,u64,u64),String>{
        // Vertex and original-index create_buffer_init copies are complete.
        // The GPU binding cannot alias these owned host vectors.
        let source = if self.slim {
            if !self.packed {return Err("slim requires a packed compute kernel".into())}
            data.vertices=Vec::new();
            let source=pack::repack(data)?;
            #[cfg(all(test,target_os="macos"))]
            self.slim_calls.set(self.slim_calls.get().saturating_add(1));
            source
        } else if self.packed {
            pack::encode(&data)?
        } else {
            pack::Source{clusters:data.clusters,words:data.indices}
        };
        let plan=rescue::Plan::build(&source.clusters,source.words.len(),self.packed,vertices);
        if !plan.certified {return Err("uncertified compact source".into())}
        let (batch,other)=self.upload_plan(d,&plan,&source.words,output);
        Ok((batch,source.words.len() as u64*4,other))
    }

    // Production always uses the certified plan generated by upload_inner.
    // Geometry probes can independently damage the observed cluster records.
    fn upload_plan(&self, d:&w::Device, plan:&rescue::Plan, indices:&[u32], output:&w::Buffer)->(Batch,u64) {
        self.upload_for_shape(d, plan, indices, output, [0, 0])
    }
    // Only the diagnostic probes request a smaller scratch allocation.
    fn upload_for_shape(&self, d:&w::Device, plan:&rescue::Plan, indices:&[u32], output:&w::Buffer, trim:[u32;2])->(Batch,u64) {
        let n = plan.records.len() as u32;
        let blocks = n.div_ceil(128);
        let rules = plan.rules.len() as u32;
        let clusters = array(d, "B261 clusters", &plan.records, U::STORAGE);
        let receipts = array(d, "B261 leaf recovery", &plan.receipts, U::STORAGE);
        let groups = array(d, "B261 cut groups", &plan.rules, U::STORAGE);
        let source = array(d, "B261 cluster indices", indices, U::STORAGE);
        let (_,_,bytes)=scratch_bytes(n,rules,false,trim[0]);
        let offsets = buffer(d, "B261 offsets and cut",bytes,U::STORAGE);
        let totals = buffer(
            d,
            "B261 block offsets",
            4 * u64::from(blocks + 1 - trim[1]),
            U::STORAGE,
        );
        // The first 24 bytes retain the B4 draw and current status ABI.
        // Four more words hold cumulative per-owner recovery diagnostics.
        let args = array(
            d,
            "B261 indexed draw",
            &[0u32; 10],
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
            &receipts,
            &groups,
        ]
        .map(|b| b.as_entire_binding());
        let other = clusters.size() + receipts.size() + groups.size() + offsets.size()
            + totals.size() + args.size();
        let group = bind(d, &self.layout, &resources);
        (Batch::Gpu {
            group,
            args,
            dispatch: [rules.div_ceil(128), blocks, 1, n.div_ceil(self.copy_width)],
        }, other)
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
        dispatch: [u32; 4],
    },
}
struct Page {
    skipped:std::cell::Cell<u64>,
    capacity: u32,
    original: Option<w::Buffer>,
    source_bytes: u64,
    auxiliary: u64,
    bounds: Bounds,
    vertices: w::Buffer,
    output: w::Buffer,
    batch: Batch,
}

impl Page {
    fn load(
        archive:&loader::Archive,
        d: &w::Device,
        compute: Option<&Compute>,
        id: usize,
        mesh: &Mesh,
        memory:share::Memory,
    ) -> Result<Self, String> {
        if !FacadeVertex::supports(mesh) {
            return Err("mixed page".into());
        }
        let (data,original)=timed(Phase::Source,||archive.load(id,mesh,memory.share,d.limits().max_buffer_size))?;
        Self::upload(d,compute,data,false,original,memory,id)
    }
    #[allow(clippy::too_many_arguments)]
    fn upload(d:&w::Device, compute:Option<&Compute>, mut data:Data, survey:bool, original_map:Option<Vec<u32>>,memory:share::Memory,id:usize) -> Result<Self,String> {
        timed(Phase::Upload,||{
        let stride=if survey{crate::world::survey::SURVEY_STRIDE}else{FACADE_STRIDE};
        let packed_leaf=memory.leaf && compute.is_some_and(|v|v.packed);
        let bounds=data.checked_upload(&d.limits(),compute.is_some(),packed_leaf,stride)?;
        // Validate the final thresholds, including transition edits, before
        // allocating either side of the compact index stream.
        loader::strict_spheres(&data.clusters)?;
        let leaf=capacity::capacity(&data.clusters)?;
        let capacity=if memory.leaf {leaf} else {data.indices.len() as u32};
        let mut source_bytes=data.indices.len() as u64*4;
        let auxiliary;
        let original=if memory.share {
            let remap=original_map.ok_or("missing verified original indices")?;
            Some(array(d,"B261 original indices",&remap,U::INDEX))
        }else{None};
        debug_assert_eq!(survey,id==0);
        let vertices = array(d, "B261 facades", &data.vertices, U::VERTEX);
        let compute=compute.ok_or("missing GPU compactor")?;
        let usage=U::INDEX | U::STORAGE;
        #[cfg(all(test,target_os="macos"))]
        let usage=if compute.slim_probe {usage | U::COPY_SRC | U::COPY_DST} else {usage};
        let output = buffer(
            d,
            "B261 visible indices",
            u64::from(capacity)*4,
            usage,
        );
        let batch = {
            let vertex_limit=u32::try_from(data.vertices.len() as u64 / stride)
                .map_err(|_|"B261 vertex bound overflow")?;
            let (batch,actual,other)=compute.upload_inner(d,data,&output,vertex_limit)?;
            if actual==0 || actual>source_bytes {return Err("invalid packed stream".into())}
            auxiliary=actual+other;
            source_bytes=actual;
            batch
        };
        Ok(Self {
            skipped:std::cell::Cell::new(0),
            capacity,
            original,
            source_bytes,
            auxiliary,
            bounds,
            vertices,
            output,
            batch,
        })
        })
    }
}


// Only submitted live views advance Gauge's cadence. Warmup may have left
// faults in the GPU's sticky words, but owns no CPU map or active frame.
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
enum FlightObservation {
    #[default]
    Clean,
    Recorded { dirty: bool },
    Unobserved,
}
impl FlightObservation {
    // Closing can discard the encoded view before the queue submission.
    // Only previously submitted work can justify a new retirement copy.
    fn dirty(self) -> bool {
        matches!(self, Self::Unobserved | Self::Recorded { dirty: true })
    }
    fn recorded(self) -> Self {
        Self::Recorded { dirty: self.dirty() }
    }
    fn warmed(self) -> Self {
        if self == Self::Clean { self } else { Self::Unobserved }
    }
    fn count(self, last: bool) -> bool {
        matches!(self, Self::Recorded { .. }) || (last && self.dirty())
    }
    fn next(self, captured: bool) -> Self {
        if captured { Self::Clean } else { self.warmed() }
    }
}
impl Scene {
    pub(super) fn warmup_submitted(&self) {
        self.observation.set(self.observation.get().warmed());
    }
    pub(super) fn needs_final_observation(&self) -> bool {
        self.observation.get().dirty() && self.health().3 == 0
    }
    pub(super) fn observe_flight(
        &self, d: &w::Device, e: &mut w::CommandEncoder, last: bool,
    ) -> Option<watch::Ticket> {
        let activity = self.observation.get();
        if activity.count(last) {
            self.gauge.active();
        }
        let ticket = self.sample(d, e, last);
        self.observation.set(activity.next(ticket.is_some()));
        ticket
    }
}

pub(super) struct Scene {
    pub(super) k14: Option<key14::Mode>,
    pub(super) a3t: Option<super::a3t::Tracker>,
    pub(super) glow: Option<glow::Kind>,
    glow_common: bool,
    pools: Vec<glow::Pool>,
    gauge: watch::Gauge,
    observation: std::cell::Cell<FlightObservation>,
    stage:bool,
    archive: loader::Archive,
    direct: bool,
    batches:Option<batches::Builder>,
    memory:share::Memory,
    base_mode: base::Mode,
    base_span: Option<std::ops::Range<usize>>,
    config: Config,
    compute: Option<Compute>,
    pages: Vec<Option<Page>>,
    #[cfg(all(test, target_os = "macos"))]
    traces: std::cell::Cell<u32>,
}

impl Scene {
    pub(super) fn new(d: &w::Device, flight: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) || !flight {
            return None;
        }
        let config=Config{gpu:true,tau:daily::TAU};
        let memory=share::Memory{leaf:true,share:true};
        let (batch,direct)=(daily::BATCH,daily::DIRECT);
        let stage=true;
        #[cfg(test)]
        if ["ATLAS_REFERENCE","ATLAS_DISTRICTS"].iter().any(|k|std::env::var_os(k).is_some()){
            eprintln!("[B261] deferred bindings require embedded district sources, using original city");
            return None;
        }
        #[cfg(test)]
        if direct && ["ATLAS_REFERENCE","ATLAS_DISTRICTS"].iter().any(|k|std::env::var_os(k).is_some()) {
            eprintln!("[B261] direct binding requires immutable source pages, using original city");
            return None;
        }
        let archive=loader::Archive::open().and_then(|a|a.with_facade(config.tau)).map_err(|e|eprintln!("[B261] original city, {e}")).ok()?;
        let compute=Some(Compute::new(d)?);
        Some(Self {
            k14: if memory.share && memory.leaf && stage && batch > 1 && !direct {
                key14::choose()
            } else { None },
            gauge: watch::Gauge::default(),
            observation: std::cell::Cell::default(),
            archive,
            a3t: None,
            glow: None,
            glow_common: false,
            pools: Vec::new(),
            stage,
            config,
            direct,
            compute,
            memory,
            batches:batches::Builder::new(batch),
            pages: vec![None],
            base_mode: daily::BASE,
            base_span: None,
            #[cfg(all(test, target_os = "macos"))]
            traces: std::cell::Cell::new(
                std::env::var("SKY261_B_TRACE")
                    .ok()
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(0),
            ),
        })
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn prepare(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        vp: Mat4,
        width:u32,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> Option<Frame<'_>> {
        let vp=lens::normalize(vp,Some([width,height]))?;
        let cut = self.config.cut(vp, height, planes, origin, eye, cutoff)?;
        let mut draws = Vec::with_capacity(self.pages.len());
        for page in &self.pages {
            let Some(page) = page else {
                draws.push(Draw::Original);
                continue;
            };
            if page.capacity==0 || !page.bounds.visible(&cut)
                || self.batches.as_ref().is_some_and(|b|b.hidden(draws.len(),&cut)) {
                draws.push(Draw::Empty);
                continue;
            }
            draws.push(Draw::Page(page,0));
        }
        #[cfg(all(test, target_os = "macos"))]
        let tracing = self.traces.get() > 0;
        #[cfg(not(all(test, target_os = "macos")))]
        let tracing = false;
        if tracing {
            #[cfg(all(test, target_os = "macos"))]
            {
                self.traces.set(self.traces.get() - 1);
                trace(gpu, self.compute.as_ref(), &cut, &mut draws);
            }
        } else if let Some(compute) = &self.compute {
            compute.select(encoder, &gpu.queue, &cut, &draws);
            #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
            {
                static FIRST: std::sync::Once = std::sync::Once::new();
                if !FIRST.is_completed() {
                    let active = draws.iter().filter(|d| matches!(d, Draw::Page(_, _))).count();
                    if active > 0 {
                        FIRST.call_once(|| eprintln!(
                            "[B33] encoded mode=steady slots={} draws={active} leaf={}",
                            draws.len(), cut.eye[3] > 1e29
                        ));
                    }
                }
            }
            self.observation.set(self.observation.get().recorded());
        }
        Some(Frame {
            base_span: self.base_span.clone(),
            draws,
        })
    }
}

enum Draw<'a> {
    Original,
    Empty,
    Page(&'a Page, u32),
}
pub(super) struct Frame<'a> {
    base_span: Option<std::ops::Range<usize>>,
    draws: Vec<Draw<'a>>,
}
impl Scene {
    pub(super) fn owns_mixed_page(&self)->bool {self.base_span.is_some()}
    pub(super) fn batched(&self)->bool {self.batches.is_some()}
}
impl Frame<'_> {
    pub(super) fn skip(&self,id:usize)->bool {
        id!=0 && matches!(self.draws.get(id),Some(Draw::Empty))
    }
    // Called exactly once per original place, after selecting its main pipeline.
    pub(super) fn draw_page(&self,id:usize, pass: &mut w::RenderPass<'_>, submitted:&mut u64) -> bool {
        match self.draws.get(id) {
            None | Some(Draw::Original) => false,
            Some(Draw::Empty) => true,
            Some(Draw::Page(page, count)) => {
                pass.set_vertex_buffer(0, page.vertices.slice(..));
                pass.set_index_buffer(page.output.slice(..), w::IndexFormat::Uint32);
                // GPU count is available only on a separately traced frame.
                let count=*count;
                *submitted+=u64::from(count);
                match &page.batch {
                    Batch::Gpu { args, .. } => pass.draw_indexed_indirect(args, 0),
                }
                true
            }
        }
    }
}

// Geometry-only instrumentation. In a test build, SKY261_B_TRACE=N causes a
// separate synchronous submission for the first N active frames. Never time it.
#[cfg(all(test, target_os = "macos"))]
fn trace(gpu: &Gpu, compute: Option<&Compute>, cut: &Cut, draws: &mut [Draw<'_>]) {
    if let Some(compute) = compute {
        let d = &gpu.device;
        let mut encoder = d.create_command_encoder(&Default::default());
        compute.select(&mut encoder, &gpu.queue, cut, draws);
        let staging = buffer(
            d,
            "B261 diagnostic counts",
            24 * draws.len() as u64,
            U::MAP_READ | U::COPY_DST,
        );
        for (id, draw) in draws.iter().enumerate() {
            if let Draw::Page(page, _) = draw {
                {
                    let Batch::Gpu { args, .. } = &page.batch;
                    encoder.copy_buffer_to_buffer(args, 0, &staging, 24 * id as u64, 24);
                }
            }
        }
        gpu.queue.submit(Some(encoder.finish()));
        let words = read_u32(d, &staging);
        for (id,(draw, fields)) in draws.iter_mut().zip(words.chunks_exact(6)).enumerate() {
            if let Draw::Page(page, count) = draw {
                if fields[5] != 0 {
                    eprintln!("[B261 GPU recovery] page={id} status={} indices={} instances={}", fields[5], fields[0], fields[1]);
                }
                assert_eq!(
                    &fields[1..5],
                    &[1, 0, 0, 0],
                    "B261 invalid indirect arguments"
                );
                assert!(fields[0] % 3 == 0 && u64::from(fields[0]) * 4 <= page.output.size());
                *count = fields[0];
            }
        }
    }
    let mut pages = Vec::new();
    let mut triangles = 0u64;
    for (id, draw) in draws.iter().enumerate() {
        if let Draw::Page(_, count) = draw {
            pages.push((id, *count / 3));
            triangles += u64::from(*count / 3);
        }
    }
    eprintln!(
        "[B261 trace] mode={} eye={:?} gain={} triangles={triangles} pages={pages:?}",
        if compute.is_some() { "gpu" } else { "cpu" },
        &cut.eye[..3],
        cut.eye[3]
    );
}

#[cfg(all(test, target_os = "macos"))]
fn read_u32(d: &w::Device, buffer: &w::Buffer) -> Vec<u32> {
    let slice = buffer.slice(..);
    let (tx, rx) = std::sync::mpsc::channel();
    slice.map_async(w::MapMode::Read, move |status| {
        let _ = tx.send(status);
    });
    let _ = d.poll(w::Maintain::Wait);
    rx.recv()
        .expect("B261 map callback")
        .expect("B261 staging map");
    let words = bytemuck::cast_slice(&slice.get_mapped_range()).to_vec();
    buffer.unmap();
    words
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;

    fn sample_data(n: u32) -> Data {
        let mut indices = Vec::new();
        let mut clusters = Vec::new();
        for i in 0..n {
            let first = indices.len() as u32 / 3;
            let count = 1 + i % 128;
            indices.extend(first * 3..(first + count) * 3);
            let x = ((i % 7) as i32 - 3) as f32;
            let sphere = [x, 0., -10., 0.25];
            clusters.push(Cluster {
                bounds: sphere,
                own: sphere,
                parent: sphere,
                error: if i % 3 == 0 { 1. } else { 0. },
                parent_error: if i % 3 == 1 { 1. } else { f32::INFINITY },
                first,
                count,
            });
        }
        Data {
            vertices: vec![0; indices.len() * FACADE_STRIDE as usize],
            indices,
            clusters,
        }
    }

    #[test]
    fn b261_checked_data_rejects_partial_pages() {
        let limits = w::Limits::default();
        let mut good = sample_data(257);
        let bounds = good.validate(&limits, true).unwrap();
        assert_eq!(good.clusters[0].parent_error, SENTINEL);
        assert!(bounds.center.is_finite());
        for corrupt in [
            (|d: &mut Data| d.clusters[2].first -= 1) as fn(&mut Data),
            |d| d.clusters[2].count = 129,
            |d| d.clusters[1].parent_error = 0.,
            |d| d.clusters[0].bounds[2] = f32::NAN,
            |d| d.indices[0] = u32::MAX,
            |d| {
                d.indices.pop();
            },
            |d| {
                d.vertices.pop();
            },
            |d| {
                d.clusters.pop();
            },
        ] {
            let mut data = sample_data(3);
            corrupt(&mut data);
            assert!(data.validate(&limits, true).is_err());
        }
        let small = w::Limits {
            max_storage_buffer_binding_size: 127,
            ..limits
        };
        assert!(good.validate(&small, true).is_err());
        assert!(good.validate(&small, false).is_ok());
    }

    #[test]
    fn b261_cut_uses_world_eye_and_view_near() {
        for bad in ["", "0", "c", "g-1", "gNaN", "ginf", "c10001", "g0.00001"] {
            assert!(Config::parse(bad).is_none());
        }
        assert_eq!(Config::parse("g1"), Config::parse("1"));
        let origin = Vec3::new(101., 54., -700.);
        let eye = origin + Vec3::new(0., 2., 1.);
        let cfg = Config::parse("c2").unwrap();
        for near in [0.025, 0.55] {
            let vp = Mat4::perspective_infinite_reverse_rh(std::f32::consts::FRAC_PI_2, 1.7, near)
                * Mat4::look_to_rh(eye - origin, Vec3::new(1., 0., -1.).normalize(), Vec3::Y);
            let cut = cfg
                .cut(vp, 800, [Vec4::X; 4], origin, eye, f32::INFINITY)
                .unwrap();
            assert_eq!(&cut.origin[..3], &origin.to_array());
            assert!((cut.origin[3]-near).abs()<1e-5);
            assert_eq!(cut.eye[..3], eye.to_array());
            assert!((cut.eye[3] - 200.).abs() < 0.001);
            assert_eq!(cut.extra[0], SENTINEL);
            assert_eq!(
                Config::parse("g0")
                    .unwrap()
                    .cut(vp, 800, [Vec4::X; 4], origin, eye, 23.)
                    .unwrap()
                    .eye[3],
                SENTINEL
            );
        }
        assert!(cfg
            .cut(Mat4::IDENTITY, 800, [Vec4::X; 4], origin, eye, 1.)
            .is_none());
    }

    #[test]
    fn b261_shader_layout_and_entry_points() {
        for code in [COMPUTE,CLASSIC,PACKED] {
        let module = naga::front::wgsl::parse_str(code).unwrap();
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap();
        let mut bindings: Vec<_> = module
            .global_variables
            .iter()
            .filter_map(|(_, v)| v.binding.as_ref().map(|b| (b.group, b.binding)))
            .collect();
        bindings.sort_unstable();
        assert_eq!(bindings, (0..9).map(|b| (0, b)).collect::<Vec<_>>());
        for name in ["lod_groups", "lod_pick", "lod_scan", "lod_copy"] {
            let entry = module.entry_points.iter().find(|e| e.name == name).unwrap();
            assert_eq!(entry.workgroup_size, [128, 1, 1]);
        }
        for (name, size) in [
            ("Cut", size_of::<Cut>()),
            ("Cluster", size_of::<rescue::Record>()),
            ("Receipt", size_of::<rescue::Receipt>()),
            ("Rule", 20), ("Commands",40),
            ("Draw", 20),
        ] {
            let (_, ty) = module
                .types
                .iter()
                .find(|(_, t)| t.name.as_deref() == Some(name))
                .unwrap();
            assert!(matches!(ty.inner,naga::TypeInner::Struct {span,..} if span as usize == size));
        }
    }

    }
    // Geometry only. No textures or rendering. The integration owner schedules
    // this test separately from timings and visual review.
    #[test]
    #[ignore = "requires the Mac Dev GPU slot"]
    fn b261_metal_compaction_matches_ordered_cpu() {
        let instance = w::Instance::new(&w::InstanceDescriptor {
            backends: w::Backends::METAL,
            ..Default::default()
        });
        let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
        let (d, queue) =
            pollster::block_on(adapter.request_device(&Default::default(), None)).unwrap();
        let compute = Compute::new(&d).unwrap();
        let mut data = sample_data(257);
        let bounds = data.validate(&d.limits(), true).unwrap();
        let bytes = data.indices.len() as u64 * 4;
        let output = buffer(
            &d,
            "B261 test output",
            bytes,
            U::STORAGE | U::INDEX | U::COPY_SRC,
        );
        let batch = compute.upload(&d, &data, &output);
        let vertices = buffer(&d, "B261 test placeholder", 24, U::VERTEX);
        let page = Page {
            skipped:std::cell::Cell::new(0),
            capacity:data.indices.len() as u32,original:None,source_bytes:bytes,auxiliary:0,
            bounds,
            vertices,
            output,
            batch,
        };
        let Batch::Gpu { args, .. } = &page.batch;
        let stage = buffer(
            &d,
            "B261 test readback",
            20 + bytes,
            U::COPY_DST | U::MAP_READ,
        );
        for (gain, clip, far) in [
            (SENTINEL, 5., SENTINEL),
            (1., 0., SENTINEL),
            (20., 5., 1.),
            (20., 5., SENTINEL),
        ] {
            let cut = Cut {
                side: [[1., 0., 0., clip]; 4],
                eye: [0., 0., 0., gain],
                origin: [0., 0., 0., 0.55],
                extra: [far, 0., 0., 0.],
            };
            let mut expected = Vec::new();
            cpu::select(&data.clusters, &data.indices, &cut, &mut expected);
            let mut encoder = d.create_command_encoder(&Default::default());
            compute.select(&mut encoder, &queue, &cut, &[Draw::Page(&page, 0)]);
            encoder.copy_buffer_to_buffer(args, 0, &stage, 0, 20);
            encoder.copy_buffer_to_buffer(&page.output, 0, &stage, 20, bytes);
            queue.submit(Some(encoder.finish()));
            let words = read_u32(&d, &stage);
            assert_eq!(&words[..5], &[expected.len() as u32, 1, 0, 0, 0]);
            assert!(
                &words[5..5 + expected.len()] == expected.as_slice(),
                "B261 index order"
            );
        }
    }
}

#[cfg(all(test, target_os="macos"))]
mod fault_tests;

#[cfg(all(test,target_os="macos"))]
mod packed_tests;

// B6/r17. Lit windows across a cluster switch, see glow.rs.
impl Scene {
    pub(super) fn glow_start(&mut self, time: crate::period::TimeOfDay) {
        self.glow = self.k14.and_then(|_| glow_kind(time, std::env::var("SKY261_B6GLOW").ok().as_deref()));
        self.glow_common = self.glow.is_some() && std::env::var("SKY261_B6_COMMON").as_deref()==Ok("1");
        if self.glow_common { eprintln!("[B6A] common=1 source=MEND rooms=authored"); }
        if let Some(kind) = self.glow {
            eprintln!("[B6] glow={kind:?} time={time:?}");
        }
    }
    // The renderer belongs to one time of day. Should it be asked for another
    // one, take the original city instead of rows nobody can read.
    pub(super) fn glow_fits(&self, time: crate::period::TimeOfDay) -> bool {
        self.glow.is_none_or(|kind| glow_kind(time, Some("all")) == Some(kind))
    }
    pub(super) fn glow_night(&self, limits: &w::Limits) -> Option<Vec<(usize, Vec<u32>)>> {
        if self.glow != Some(glow::Kind::Night) { return None; }
        glow_gpu::words(&self.pools, limits)
    }
    pub(super) fn glow_shader(
        &self, text: &str, plan: Option<&mut super::a3t::Plan>, limits: &w::Limits,
    ) -> Option<String> {
        let kind = self.glow?;
        match kind {
            glow::Kind::Dusk => plan?.glow(&self.pools, limits.max_buffer_size
                .min(u64::from(limits.max_storage_buffer_binding_size)))?,
            glow::Kind::Night => { self.glow_night(limits)?; }
        }
        for p in &self.pools {
            eprintln!("[B6] owner={} rows={} records={} groups={}", p.owner, p.vertices,
                p.table.records.len(), p.table.groups.len() - 1);
        }
        if self.glow_common {
            glow::shade_common(text, kind, self.config.tau)
        } else {
            glow::shade(text, kind, self.config.tau)
        }
    }
}
fn glow_kind(time: crate::period::TimeOfDay, arm: Option<&str>) -> Option<glow::Kind> {
    use crate::period::TimeOfDay as T;
    if !cfg!(all(test, target_os="macos", feature="dev", not(any(feature="survey143",feature="apple-native")))) {
        return None;
    }
    match (time, arm?) {
        (T::Dusk | T::Sunset, "dusk" | "all") => Some(glow::Kind::Dusk),
        (T::Night, "all") => Some(glow::Kind::Night),
        _ => None,
    }
}

impl Scene {
    pub(super) fn a3t_owns_districts(&self) -> bool {
        !matches!(self.base_mode,base::Mode::Only)
    }
    pub(super) fn a3t_track(&mut self) -> Option<bool> {
        if !self.a3t_owns_districts() { return None; }
        let ok = self.batches.is_some() && self.memory.share && self.config.gpu && !self.direct;
        if ok { self.a3t=Some(super::a3t::Tracker::with_ancestry(true)); }
        Some(ok)
    }
}
impl Frame<'_> {
    pub(super) fn a3t_districts(&self)->bool{
        matches!(self.draws.get(1),Some(Draw::Page(..)|Draw::Empty))
    }
}

// (logical prefix in bytes, optional start of the protected-group tail, allocation size).
// A fault-injection probe must not hide its intentionally missing word inside the tail.
fn scratch_bytes(n:u32, rules:u32, protect:bool, short:u32)->(u64,Option<u64>,u64) {
    let prefix=4*(u64::from(n)+1+u64::from(rules));
    if short!=0 {
        let size=prefix.checked_sub(4*u64::from(short)).expect("invalid scratch test");
        return (prefix,None,size);
    }
    if protect { (prefix,Some(prefix),prefix+4*u64::from(rules.div_ceil(32))) }
    else { (prefix,None,prefix) }
}
#[test]
fn b261_scratch_prefix_is_independent_of_window_tail() {
    for rules in [1u32,2,31,32,33,65] {
        let prefix=4*(128+1+u64::from(rules));
        for protected in [true,false] {
            let (full,offset,size)=scratch_bytes(128,rules,protected,0);
            assert_eq!(full,prefix);
            assert_eq!(offset,protected.then_some(prefix));
            assert_eq!(size,if protected {prefix+4*((u64::from(rules)+31)/32)} else {prefix});
            assert_eq!(scratch_bytes(128,rules,protected,1),(prefix,None,prefix-4));
        }
    }
}
