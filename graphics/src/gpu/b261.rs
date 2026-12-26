//! Arc07 Dev experiment. Only main-view facade geometry changes. The captured
//! mesh, its independent shadow/mirror representations and the ray grid stay in
//! the same Renderer. A rejected generation retains the complete original city.
use super::{array, bind, Gpu, Mesh};
use crate::world::survey::{FacadeVertex, FACADE_STRIDE};
use glam::{Mat4, Vec3, Vec4};
use std::cell::RefCell;
use wgpu::{self as w, BufferUsages as U};

mod base;
mod base_loader;
mod cpu;
mod lens;
mod lifecycle;
mod gate;
pub(super) mod startup;
use startup::{timed,Phase};
mod pack;
const PACKED:&str=include_str!("b261/packed.wgsl");
mod batches;
mod share;
mod capacity;
mod rescue;
#[cfg(all(test, target_os="macos"))]
mod rescue_tests;
mod gain;
mod loader;

const COMPUTE: &str = include_str!("b261/compute.wgsl");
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

struct Compute {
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
        let (source,copy_width)=match std::env::var("SKY261_B_COPY").as_deref(){
            Ok("classic") => (CLASSIC,4),
            Ok("compact")|Ok("")|Err(_) => (COMPUTE,32),
            _ => { eprintln!("[B261] unknown copy kernel"); return None }
        };
        let packed=std::env::var("SKY261_B_PACK").as_deref()==Ok("1");
        if packed && copy_width!=32 {
            eprintln!("[B261] source packing requires compact copy");
            return None
        }
        let source=if packed {PACKED} else {source};
        eprintln!("[B261] GPU clusters per copy workgroup {copy_width}, packed source={packed}");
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
        })
    }

    #[cfg(test)]
    fn upload(&self, d: &w::Device, data: &Data, output: &w::Buffer) -> Batch {
        let vertices=data.indices.iter().copied().max().unwrap_or(0).saturating_add(1);
        self.upload_inner(d,data,output,vertices).0
    }
    fn upload_inner(&self,d:&w::Device,data:&Data,output:&w::Buffer,vertices:u32)->(Batch,u64,u64){
        let mut valid=true;
        let encoded=self.packed.then(|| pack::encode(data).unwrap_or_else(|_|{
            valid=false;
            pack::Source::poison(data)
        }));
        let (records,indices)=encoded.as_ref().map_or((&data.clusters,&data.indices),|s|(&s.clusters,&s.words));
        let plan = rescue::Plan::build(records, indices.len(), self.packed, vertices);
        let valid = valid && plan.certified;
        let (batch, other) = self.upload_plan(d, &plan, indices, output);
        (batch, if valid {indices.len() as u64 * 4} else {0}, other)
    }

    // Production always uses the certified plan generated by upload_inner.
    // Geometry probes can independently damage the observed cluster records.
    fn upload_plan(&self, d:&w::Device, plan:&rescue::Plan, indices:&[u32], output:&w::Buffer)->(Batch,u64) {
        let n = plan.records.len() as u32;
        let blocks = n.div_ceil(128);
        let rules = plan.rules.len() as u32;
        let clusters = array(d, "B261 clusters", &plan.records, U::STORAGE);
        let receipts = array(d, "B261 leaf recovery", &plan.receipts, U::STORAGE);
        let groups = array(d, "B261 cut groups", &plan.rules, U::STORAGE);
        let source = array(d, "B261 cluster indices", indices, U::STORAGE);
        let offsets = buffer(d, "B261 offsets and cut", 4 * u64::from(n + 1 + rules), U::STORAGE);
        let totals = buffer(
            d,
            "B261 block offsets",
            4 * u64::from(blocks + 1),
            U::STORAGE,
        );
        // Indexed indirect args followed by a status word. Only the explicit
        // diagnostic trace reads it back. The copy kernel consumes it on GPU.
        let args = buffer(
            d,
            "B261 indexed draw",
            24,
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
    Cpu {
        retained: RefCell<cpu::Page>,
    },
}
fn build_profile(clusters: &[Cluster]) -> gain::PageProfile {
    build_profile_with_tiles(clusters, &[])
}
fn build_profile_with_tiles(clusters: &[Cluster], scenery: &[super::Tile]) -> gain::PageProfile {
    let recs: Vec<gain::ClusterRecord> = clusters
        .iter()
        .map(|c| gain::ClusterRecord {
            bounds: c.bounds,
            own: c.own,
            parent: c.parent,
            error: c.error,
            parent_error: c.parent_error,
            first: c.first,
            count: c.count,
        })
        .collect();
    let tiles: Vec<gain::StaticTile> = scenery
        .iter()
        .map(|t| gain::StaticTile {
            center: t.center.to_array(),
            radius: t.radius,
            reach: t.reach,
            tris: (t.far.end.saturating_sub(t.far.start)) / 3,
        })
        .collect();
    gain::PageProfile::from_clusters(0, 1, &recs).with_static_tiles(tiles)
}

struct Page {
    skipped:std::cell::Cell<u64>,
    capacity: u32,
    original: Option<w::Buffer>,
    source_bytes: u64,
    auxiliary: u64,
    profile: gain::PageProfile,
    bounds: Bounds,
    vertices: w::Buffer,
    output: w::Buffer,
    batch: Batch,
}

impl Page {
    #[allow(clippy::too_many_arguments)]
    fn load(
        archive:&loader::Archive,
        d: &w::Device,
        compute: Option<&Compute>,
        id: usize,
        mesh: &Mesh,
        memory:share::Memory,
        b5_enabled: bool,
    ) -> Result<Self, String> {
        if !FacadeVertex::supports(mesh) {
            return Err("mixed page".into());
        }
        let (data,original)=timed(Phase::Source,||archive.load(id,mesh,memory.share,d.limits().max_buffer_size))?;
        Self::upload_profiled(d,compute,data,false,original,memory,id,b5_enabled,&mesh.scenery)
    }
    #[allow(clippy::too_many_arguments)]
    fn upload(d:&w::Device, compute:Option<&Compute>, data:Data, survey:bool, original_map:Option<Vec<u32>>,memory:share::Memory,id:usize) -> Result<Self,String> {
        Self::upload_profiled(d,compute,data,survey,original_map,memory,id,false,&[])
    }
    #[allow(clippy::too_many_arguments)]
    fn upload_profiled(d:&w::Device, compute:Option<&Compute>, mut data:Data, survey:bool, original_map:Option<Vec<u32>>,memory:share::Memory,id:usize,b5_enabled:bool,scenery:&[super::Tile]) -> Result<Self,String> {
        timed(Phase::Upload,||{
        let stride=if survey{crate::world::survey::SURVEY_STRIDE}else{FACADE_STRIDE};
        let packed_leaf=memory.leaf && compute.is_some_and(|v|v.packed);
        let bounds=data.checked_upload(&d.limits(),compute.is_some(),packed_leaf,stride)?;
        let profile = if !b5_enabled {
            build_profile(&[])
        } else { build_profile_with_tiles(&data.clusters, scenery) };
        // Validate the final thresholds, including transition edits, before
        // allocating either side of the compact index stream.
        loader::strict_spheres(&data.clusters)?;
        let leaf=capacity::capacity(&data.clusters)?;
        let capacity=if memory.leaf {leaf} else {data.indices.len() as u32};
        let mut source_bytes=data.indices.len() as u64*4;
        let mut auxiliary=0u64;
        let original=if memory.share {
            let remap=original_map.ok_or("missing verified original indices")?;
            Some(array(d,"B261 original indices",&remap,U::INDEX))
        }else{None};
        debug_assert_eq!(survey,id==0);
        let vertices = array(d, "B261 facades", &data.vertices, U::VERTEX);
        let usage = if compute.is_some() {
            U::STORAGE
        } else {
            U::COPY_DST
        };
        let output = buffer(
            d,
            "B261 visible indices",
            u64::from(capacity)*4,
            U::INDEX | usage,
        );
        let batch = if let Some(compute) = compute {
            let vertex_limit=u32::try_from(data.vertices.len() as u64 / stride)
                .map_err(|_|"B261 vertex bound overflow")?;
            let (batch,actual,other)=compute.upload_inner(d,&data,&output,vertex_limit);
            if actual==0 || actual>source_bytes {return Err("invalid packed stream".into())}
            auxiliary=actual+other;
            source_bytes=actual;
            batch
        } else {
            Batch::Cpu {
                retained: RefCell::new(cpu::Page::new(data.clusters, data.indices)),
            }
        };
        Ok(Self {
            skipped:std::cell::Cell::new(0),
            capacity,
            original,
            source_bytes,
            auxiliary,
            profile,
            bounds,
            vertices,
            output,
            batch,
        })
        })
    }
}

pub(super) struct Scene {
    archive: loader::Archive,
    direct: bool,
    batches:Option<batches::Builder>,
    memory:share::Memory,
    base_mode: base::Mode,
    base_span: Option<std::ops::Range<usize>>,
    config: Config,
    compute: Option<Compute>,
    pages: Vec<Option<Page>>,
    scratch: RefCell<Vec<u32>>,
    b5_ctrl: RefCell<gain::GainController>,
    b5_log: RefCell<gain::LogState>,
    b5_frame: std::cell::Cell<u64>,
    b5_profiles: Vec<gain::PageProfile>,
    #[cfg(all(test, target_os = "macos"))]
    traces: std::cell::Cell<u32>,
}

impl Scene {
    pub(super) fn new(d: &w::Device, flight: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) || !flight {
            return None;
        }
        let gate::Request{config,memory,batch,direct,gain: b5_mode}=gate::read_mode(
            |v| gain::ControlMode::parse(Some(v),cfg!(test)),
            |&m| m != gain::ControlMode::Off,
        )?;
        let archive=loader::Archive::open().map_err(|e|eprintln!("[B261] original city, {e}")).ok()?;
        let compute = if config.gpu {
            Some(timed(Phase::Compute,||Compute::new(d))?)
        } else {
            None
        };
        Some(Self {
            archive,
            config,
            direct,
            compute,
            memory,
            batches:batches::Builder::new(batch),
            pages: vec![None],
            base_mode: base::Mode::read(),
            base_span: None,
            scratch: RefCell::new(Vec::new()),
            b5_ctrl: RefCell::new(gain::GainController::new_for_mode(b5_mode, if config.gpu {
                gain::ExecutionPath::GpuCompute
            } else {
                gain::ExecutionPath::CpuSelect
            })),
            b5_log: RefCell::new(gain::LogState::from_env()),
            b5_frame: std::cell::Cell::new(0),
            b5_profiles: Vec::new(),
            #[cfg(all(test, target_os = "macos"))]
            traces: std::cell::Cell::new(
                std::env::var("SKY261_B_TRACE")
                    .ok()
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(0),
            ),
        })
    }

    pub(super) fn b5_enabled(&self) -> bool {
        self.b5_ctrl.borrow().mode != gain::ControlMode::Off
    }

    fn finish_profiles(&mut self) {
        if self.b5_ctrl.borrow().mode == gain::ControlMode::Off { return }
        self.b5_profiles = self
            .pages
            .iter()
            .enumerate()
            .filter_map(|(pid, p)| {
                let mut prof = p.as_ref()?.profile.clone();
                prof.page_id = pid;
                Some(prof)
            })
            .collect();
        let c=self.b5_ctrl.borrow();
        eprintln!("[B261/B5] mode={} b6_mutex={} profiles={}", c.mode.label(),u8::from(c.b6_horizon_excluded),self.b5_profiles.len());
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn prepare(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        vp: Mat4,
        width: u32,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> Option<Frame<'_>> {
        self.prepare_local(gpu, encoder, vp, width, height, planes, origin, eye - origin, cutoff)
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn prepare_local(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        vp: Mat4,
        width: u32,
        height: u32,
        planes: [Vec4; 4],
        origin: Vec3,
        eye_local: Vec3,
        cutoff: f32,
    ) -> Option<Frame<'_>> {
        let eye = origin + eye_local;
        let vp=lens::normalize(vp,Some([width,height]))?;
        let (b5_mode, b6_excl) = {
            let c = self.b5_ctrl.borrow();
            (c.mode, c.b6_horizon_excluded)
        };
        let (cut, b5_state) = if b5_mode == gain::ControlMode::Off {
            (self.config.cut(vp, height, planes, origin, eye, cutoff)?, None)
        } else {
            let frame_id = self.b5_frame.get();
            self.b5_frame.set(frame_id.wrapping_add(1));
            let Ok(lens) = gain::ProjectionLens::from_infinite_reverse_z_rows(
                vp.row(0).to_array(),
                vp.row(1).to_array(),
                vp.row(2).to_array(),
                vp.row(3).to_array(),
                height,
                cutoff,
                gain::ViewKind::Main,
            ) else {
                return None;
            };
            let inp = gain::FrameInput {
                frame_id,
                view_id: 0,
                scene_revision: 1,
                eligibility: gain::FrameEligibility::mac_dev_arc07_flight(),
                lens,
                eye: eye.to_array(),
                origin: origin.to_array(),
                eye_local: Some(eye_local.to_array()),
                side_planes: planes.map(|p| p.to_array()),
                baseline_tau_px: self.config.tau,
                pages: &self.b5_profiles,
            };
            let dec = self.b5_ctrl.borrow_mut().plan_frame(&inp);
            let should_log = self.b5_log.borrow_mut().should_log(frame_id, &dec);
            if dec.action != gain::PolicyAction::UseAdaptiveDag {
                if should_log {
                    let orig_pages: Vec<usize> = (0..self.pages.len()).collect();
                    let path = if self.compute.is_some() {
                        gain::ExecutionPath::GpuCompute
                    } else {
                        gain::ExecutionPath::CpuSelect
                    };
                    eprintln!(
                        "{}",
                        dec.format_log_line(frame_id, b5_mode, path, b6_excl, &orig_pages, &[], None)
                    );
                }
                return None;
            }
            let mut use_dag = vec![false; self.pages.len()];
            for pd in &dec.page_decisions {
                if pd.page_id < use_dag.len() && pd.action == gain::PageAction::UseDag {
                    use_dag[pd.page_id] = true;
                }
            }
            let b5_cut = Cut {
                side: dec.cut.side,
                eye: dec.cut.eye,
                origin: dec.cut.origin,
                extra: dec.cut.extra,
            };
            (b5_cut, Some((frame_id, dec, should_log, use_dag)))
        };
        let mut draws = Vec::with_capacity(self.pages.len());
        let mut orig_pages = Vec::new();
        let mut empty_pages = Vec::new();
        let mut cpu_dag_tris = 0u64;
        for (pid, page) in self.pages.iter().enumerate() {
            let Some(page) = page else {
                orig_pages.push(pid);
                draws.push(Draw::Original);
                continue;
            };
            if let Some((_, _, _, ref use_dag)) = b5_state {
                if !use_dag[pid] {
                    orig_pages.push(pid);
                    draws.push(Draw::Original);
                    continue;
                }
            }
            if (page.capacity==0 && matches!(&page.batch, Batch::Gpu { .. })) || !page.bounds.visible(&cut)
                || self.batches.as_ref().is_some_and(|b|b.hidden(draws.len(),&cut)) {
                empty_pages.push(pid);
                draws.push(Draw::Empty);
                continue;
            }
            let count = match &page.batch {
                Batch::Gpu { .. } => 0,
                Batch::Cpu { retained } => {
                    let mut retained = retained.borrow_mut();
                    let count = retained.prepare(&cut, page.capacity, draws.len())?;
                    #[cfg(all(test, target_os = "macos"))]
                    if count == 0 && self.traces.get() > 0 {
                        eprintln!("[B3 trace] page={} mode={} first=0 indices=0 capacity={} uploaded_bytes=0 writes=0", draws.len(), retained.mode(), page.capacity);
                    }
                    if count == 0 {
                        empty_pages.push(pid);
                        draws.push(Draw::Empty);
                        continue;
                    }
                    cpu_dag_tris += u64::from(count / 3);
                    count
                }
            };
            draws.push(Draw::Page(page, count));
        }
        // B3/R3 preflight passed for every active page.
        if self.compute.is_none() {
            let mut scratch = self.scratch.borrow_mut();
            for (_id, draw) in draws.iter().enumerate() {
                let Draw::Page(page, _count) = draw else { continue };
                let Batch::Cpu { retained } = &page.batch else { continue };
                let mut retained = retained.borrow_mut();
                #[cfg(all(test, target_os = "macos"))]
                let mut uploads = (0u64, 0u32);
                retained.commit(&mut scratch, |first, part| {
                    gpu.queue.write_buffer(&page.output, u64::from(first) * 4, bytemuck::cast_slice(part));
                    #[cfg(all(test, target_os = "macos"))]
                    if self.traces.get() > 0 {
                        uploads.0 += part.len() as u64 * 4;
                        uploads.1 += 1;
                    }
                });
                #[cfg(all(test, target_os = "macos"))]
                if self.traces.get() > 0 {
                    eprintln!("[B3 trace] page={} mode={} first={} indices={} capacity={} uploaded_bytes={} writes={}", _id, retained.mode(), retained.range(*_count).start, _count, page.capacity, uploads.0, uploads.1);
                }
            }
        }
        if let Some((frame_id, dec, should_log, _)) = b5_state {
            if self.compute.is_none() && cpu_dag_tris > 0 {
                // Exact scope alignment: compare DAG-only observed tris against DAG-only predicted tris.
                self.b5_ctrl
                    .borrow_mut()
                    .observe_retired(gain::TelemetrySample {
                        frame_id,
                        view_id: 0,
                        scene_revision: 1,
                        generation: Some(dec.dispatched_generation),
                        observed_tris: cpu_dag_tris,
                        observed_frame_ms: None,
                        observed_geom_ms: None,
                    });
            }
            if should_log {
                let path = if self.compute.is_some() {
                    gain::ExecutionPath::GpuCompute
                } else {
                    gain::ExecutionPath::CpuSelect
                };
                eprintln!(
                    "{}",
                    dec.format_log_line(frame_id, b5_mode, path, b6_excl, &orig_pages, &empty_pages, None)
                );
            }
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
                    Batch::Cpu { retained } => pass.draw_indexed(retained.borrow().range(count), 0, 0..1),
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
                if let Batch::Gpu { args, .. } = &page.batch {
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
        "[B261 trace] mode={} eye={:?} gain={} inv_d_far={} triangles={triangles} pages={pages:?}",
        if compute.is_some() { "gpu" } else { "cpu" },
        &cut.eye[..3],
        cut.eye[3],
        cut.extra[1]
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
            ("Rule", 20), ("Commands",24),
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
            profile: build_profile(&data.clusters),
            bounds,
            vertices,
            output,
            batch,
        };
        let Batch::Gpu { args, .. } = &page.batch else {
            unreachable!()
        };
        let stage = buffer(
            &d,
            "B261 test readback",
            20 + bytes,
            U::COPY_DST | U::MAP_READ,
        );
        for (gain, clip, far, inv_d_far) in [
            (SENTINEL, 5., SENTINEL, 0.),
            (1., 0., SENTINEL, 0.),
            (20., 5., 1., 0.),
            (20., 5., SENTINEL, 0.),
            (20., 5., SENTINEL, 0.0005),
            (200., 5., SENTINEL, 0.002),
        ] {
            let cut = Cut {
                side: [[1., 0., 0., clip]; 4],
                eye: [0., 0., 0., gain],
                origin: [0., 0., 0., 0.55],
                extra: [far, inv_d_far, 0., 0.],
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
