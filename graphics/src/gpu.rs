use crate::{
    session::{point, velocity, Session},
    world::{self, Mesh, Tile, Vertex},
};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Vec3};
use std::{ops::Range, sync::Arc};
use wgpu::{self as w, util::DeviceExt};
use winit::window::Window;
const SCENE: &str = concat!(
    include_str!("../shaders/waves.wgsl"),
    include_str!("../shaders/common.wgsl"),
    include_str!("../shaders/air.wgsl"),
    include_str!("../shaders/scene.wgsl"),
    include_str!("../shaders/spray.wgsl")
);
pub const OUTPUT: w::TextureFormat = w::TextureFormat::Rgba8UnormSrgb;
const DEPTH: w::TextureFormat = w::TextureFormat::Depth32Float;
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
struct Uniforms {
    vp: [f32; 16],
    inv: [f32; 16],
    body: [f32; 16],
    light: [f32; 16],
    eye: [f32; 4],
    origin: [f32; 4],
    sun: [f32; 4],
    controls: [f32; 4],
    power: [f32; 4],
    gear: [f32; 4],
    size: [f32; 4],
    direction: [f32; 4],
}
pub struct Gpu {
    pub device: w::Device,
    pub queue: w::Queue,
    pub format: w::TextureFormat,
    pub surface: Option<w::Surface<'static>>,
    pub config: Option<w::SurfaceConfiguration>,
    pub name: String,
}
impl Gpu {
    pub async fn open(window: Option<Arc<Window>>, size: [u32; 2]) -> Self {
        let instance = w::Instance::new(&w::InstanceDescriptor {
            backends: if cfg!(target_vendor = "apple") {
                w::Backends::METAL
            } else {
                w::Backends::VULKAN
            },
            ..Default::default()
        });
        let surface = window.map(|win| instance.create_surface(win).unwrap());
        let adapter = instance
            .request_adapter(&w::RequestAdapterOptions {
                compatible_surface: surface.as_ref(),
                power_preference: w::PowerPreference::HighPerformance,
                force_fallback_adapter: false,
            })
            .await
            .expect("No compatible native GPU found");
        let info = adapter.get_info();
        let name = format!("{} / {:?}", info.name, info.backend);
        eprintln!("SkyArc 0.9    {name}");
        let (device, queue) = adapter
            .request_device(&w::DeviceDescriptor::default(), None)
            .await
            .unwrap();
        let config = surface.as_ref().map(|surface| {
            let mut c = surface
                .get_default_config(&adapter, size[0], size[1])
                .unwrap();
            c.format = surface
                .get_capabilities(&adapter)
                .formats
                .into_iter()
                .find(|f| f.is_srgb())
                .unwrap_or(c.format);
            c.present_mode = w::PresentMode::AutoVsync;
            surface.configure(&device, &c);
            c
        });
        let format = config.as_ref().map_or(OUTPUT, |c| c.format);
        Self {
            device,
            queue,
            surface,
            config,
            format,
            name,
        }
    }
    pub fn resize(&mut self, dim: [u32; 2]) {
        if let (Some(cfg), Some(surface)) = (&mut self.config, &self.surface) {
            cfg.width = dim[0];
            cfg.height = dim[1];
            surface.configure(&self.device, cfg);
        }
    }
}
pub fn attachment(
    d: &w::Device,
    size: [u32; 2],
    format: w::TextureFormat,
    count: u32,
    extra: w::TextureUsages,
) -> w::Texture {
    d.create_texture(&w::TextureDescriptor {
        label: Some("SkyArc attachment"),
        size: w::Extent3d {
            width: size[0],
            height: size[1],
            depth_or_array_layers: 1,
        },
        mip_level_count: 1,
        sample_count: count,
        dimension: w::TextureDimension::D2,
        format,
        usage: w::TextureUsages::RENDER_ATTACHMENT | extra,
        view_formats: &[],
    })
}
fn view(t: &w::Texture) -> w::TextureView {
    t.create_view(&Default::default())
}
fn array<T: Pod>(d: &w::Device, label: &str, data: &[T], usage: w::BufferUsages) -> w::Buffer {
    d.create_buffer_init(&w::util::BufferInitDescriptor {
        label: Some(label),
        contents: bytemuck::cast_slice(data),
        usage,
    })
}
struct Geometry {
    v: w::Buffer,
    i: w::Buffer,
    len: u32,
    cut: u32,
    hull: u32,
    tiles: Vec<Tile>,
}
impl Geometry {
    fn upload(d: &w::Device, m: Mesh) -> Self {
        Self {
            v: array(d, "vertices", &m.vertices, w::BufferUsages::VERTEX),
            i: array(d, "indices", &m.indices, w::BufferUsages::INDEX),
            len: m.indices.len() as u32,
            cut: m.gear,
            hull: m.hull,
            tiles: m.tiles,
        }
    }
    fn draw(&self, p: &mut w::RenderPass, ix: Range<u32>) {
        p.set_vertex_buffer(0, self.v.slice(..));
        p.set_index_buffer(self.i.slice(..), w::IndexFormat::Uint32);
        p.draw_indexed(ix, 0, 0..1);
    }
}
pub struct Renderer {
    post: crate::post::Post,
    dim: [u32; 2],
    samples: u32,
    msaa: Option<w::TextureView>,
    depth: w::TextureView,
    shadow: w::TextureView,
    uniforms: w::Buffer,
    instances: w::Buffer,
    land: Geometry,
    plane: Geometry,
    grid: w::Buffer,
    mirror: w::TextureView,
    mirror_depth: w::TextureView,
    mirror_buf: w::Buffer,
    mirror_frame: w::BindGroup,
    mirror_layout: w::BindGroupLayout,
    mirror_group: w::BindGroup,
    reflected: [w::RenderPipeline; 3],
    group: w::BindGroup,
    shadow_group: w::BindGroup,
    sky_pipe: w::RenderPipeline,
    air_pipe: w::RenderPipeline,
    land_pipe: w::RenderPipeline,
    sea_pipe: w::RenderPipeline,
    shade_pipe: w::RenderPipeline,
    plume_pipe: w::RenderPipeline,
    crest_pipe: w::RenderPipeline,
    spray_pipe: w::RenderPipeline,
}
#[derive(Clone, Copy)]
pub struct Settings {
    pub camera: u8,
    pub orbit: f32,
    pub day: bool,
    pub fx: bool,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            camera: 0,
            orbit: 0.,
            day: false,
            fx: true,
        }
    }
}
fn targets(gpu: &Gpu, size: [u32; 2], samples: u32) -> (Option<w::TextureView>, w::TextureView) {
    let d = &gpu.device;
    let empty = w::TextureUsages::empty();
    (
        (samples > 1).then(|| view(&attachment(d, size, gpu.format, samples, empty))),
        view(&attachment(d, size, DEPTH, samples, empty)),
    )
}
fn bytes_map(gpu: &Gpu, size: u32, format: w::TextureFormat, data: &[u8]) -> w::TextureView {
    view(&gpu.device.create_texture_with_data(
        &gpu.queue,
        &w::TextureDescriptor {
            label: Some("terrain and noise"),
            size: w::Extent3d {
                width: size,
                height: size,
                depth_or_array_layers: 1,
            },
            mip_level_count: 1,
            sample_count: 1,
            dimension: w::TextureDimension::D2,
            format,
            usage: w::TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        },
        w::util::TextureDataOrder::LayerMajor,
        data,
    ))
}
pub fn group_layout(d: &w::Device, types: &[w::BindingType]) -> w::BindGroupLayout {
    let entries: Vec<_> = types
        .iter()
        .enumerate()
        .map(|(i, ty)| w::BindGroupLayoutEntry {
            binding: i as u32,
            visibility: w::ShaderStages::VERTEX_FRAGMENT,
            ty: *ty,
            count: None,
        })
        .collect();
    d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
        label: None,
        entries: &entries,
    })
}
pub fn bind(
    d: &w::Device,
    layout: &w::BindGroupLayout,
    data: &[w::BindingResource],
) -> w::BindGroup {
    let entries: Vec<_> = data
        .iter()
        .enumerate()
        .map(|(i, r)| w::BindGroupEntry {
            binding: i as u32,
            resource: r.clone(),
        })
        .collect();
    d.create_bind_group(&w::BindGroupDescriptor {
        label: None,
        layout,
        entries: &entries,
    })
}
pub fn tex(sample_type: w::TextureSampleType) -> w::BindingType {
    w::BindingType::Texture {
        sample_type,
        view_dimension: w::TextureViewDimension::D2,
        multisampled: false,
    }
}
fn mirrored(
    gpu: &Gpu,
    size: [u32; 2],
    layout: &w::BindGroupLayout,
) -> (w::TextureView, w::TextureView, w::BindGroup) {
    let d = &gpu.device;
    let dim = [(size[0] / 2).max(1), (size[1] / 2).max(1)];
    let mirror = view(&attachment(
        d,
        dim,
        gpu.format,
        1,
        w::TextureUsages::TEXTURE_BINDING,
    ));
    let depth = view(&attachment(d, dim, DEPTH, 1, w::TextureUsages::empty()));
    let group = bind(d, layout, &[w::BindingResource::TextureView(&mirror)]);
    (mirror, depth, group)
}
impl Renderer {
    pub fn new(gpu: &Gpu, size: [u32; 2], samples: u32) -> Self {
        let d = &gpu.device;
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("Arc daylight"),
            source: w::ShaderSource::Wgsl(SCENE.into()),
        });
        let (msaa, depth) = targets(gpu, size, samples);
        let shadow = view(&attachment(
            d,
            [1536; 2],
            DEPTH,
            1,
            w::TextureUsages::TEXTURE_BINDING,
        ));
        let uniforms = array(
            d,
            "world frame",
            &[Uniforms::zeroed()],
            w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
        );
        let instances = array(
            d,
            "history",
            &[[0f32; 12]; 302],
            w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
        );
        let plane = Geometry::upload(d, world::aircraft());
        let (terrain, heights) = world::terrain();
        let land = Geometry::upload(d, terrain);
        let grid = array(d, "water rings", &world::grid(384), w::BufferUsages::INDEX);
        let height = bytes_map(
            gpu,
            1025,
            w::TextureFormat::R32Float,
            bytemuck::cast_slice(&heights),
        );
        let mut rng = 723899_u32;
        let seed: Vec<u8> = (0..65536)
            .map(|_| {
                rng = rng.wrapping_mul(1664525).wrapping_add(1013904223);
                (rng >> 24) as u8
            })
            .collect();
        let noise: Vec<u8> = (0..65536)
            .flat_map(|i| {
                [
                    seed[i],
                    seed[(((i / 256 + 17) % 256) * 256) + (i + 37) % 256],
                ]
            })
            .collect();
        let map = bytes_map(gpu, 256, w::TextureFormat::Rg8Unorm, &noise);
        let sampler = d.create_sampler(&w::SamplerDescriptor {
            address_mode_u: w::AddressMode::Repeat,
            address_mode_v: w::AddressMode::Repeat,
            mag_filter: w::FilterMode::Linear,
            min_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let compare = d.create_sampler(&w::SamplerDescriptor {
            compare: Some(w::CompareFunction::LessEqual),
            mag_filter: w::FilterMode::Linear,
            min_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let base = group_layout(
            d,
            &[
                w::BindingType::Buffer {
                    ty: w::BufferBindingType::Uniform,
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                tex(w::TextureSampleType::Float { filterable: true }),
                w::BindingType::Sampler(w::SamplerBindingType::Filtering),
                tex(w::TextureSampleType::Float { filterable: false }),
            ],
        );
        use w::BindingResource::{Sampler, TextureView};
        let group = bind(
            d,
            &base,
            &[
                uniforms.as_entire_binding(),
                TextureView(&map),
                Sampler(&sampler),
                TextureView(&height),
            ],
        );
        let mirror_buf = array(
            d,
            "reflection frame",
            &[Uniforms::zeroed()],
            w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
        );
        let mirror_frame = bind(
            d,
            &base,
            &[
                mirror_buf.as_entire_binding(),
                TextureView(&map),
                Sampler(&sampler),
                TextureView(&height),
            ],
        );
        let mirror_layout =
            group_layout(d, &[tex(w::TextureSampleType::Float { filterable: true })]);
        let (mirror, mirror_depth, mirror_group) = mirrored(gpu, size, &mirror_layout);
        let sh = group_layout(
            d,
            &[
                tex(w::TextureSampleType::Depth),
                w::BindingType::Sampler(w::SamplerBindingType::Comparison),
            ],
        );
        let shadow_group = bind(d, &sh, &[TextureView(&shadow), Sampler(&compare)]);
        let general = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&base, &sh],
            push_constant_ranges: &[],
        });
        let light = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&base],
            push_constant_ranges: &[],
        });
        let water = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&base, &sh, &mirror_layout],
            push_constant_ranges: &[],
        });
        let packed = [w::VertexBufferLayout {
            array_stride: std::mem::size_of::<Vertex>() as u64,
            step_mode: w::VertexStepMode::Vertex,
            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Float32x4,3=>Float32],
        }];
        let trail = [w::VertexBufferLayout {
            array_stride: 48,
            step_mode: w::VertexStepMode::Instance,
            attributes: &w::vertex_attr_array![0=>Float32x4,1=>Float32x4,2=>Float32x4],
        }];
        let make =
            |vs: &str, fs: &str, buffers: &[w::VertexBufferLayout], alpha: bool, samples: u32| {
                let shade = fs.is_empty();
                let targets = [Some(w::ColorTargetState {
                    format: gpu.format,
                    blend: if alpha {
                        Some(w::BlendState::ALPHA_BLENDING)
                    } else {
                        None
                    },
                    write_mask: w::ColorWrites::ALL,
                })];
                d.create_render_pipeline(&w::RenderPipelineDescriptor {
                    label: Some(vs),
                    layout: Some(if shade {
                        &light
                    } else if vs == "sea_vs" {
                        &water
                    } else {
                        &general
                    }),
                    vertex: w::VertexState {
                        module: &shader,
                        entry_point: Some(vs),
                        buffers,
                        compilation_options: Default::default(),
                    },
                    fragment: (!shade).then_some(w::FragmentState {
                        module: &shader,
                        entry_point: Some(fs),
                        targets: &targets,
                        compilation_options: Default::default(),
                    }),
                    primitive: w::PrimitiveState::default(),
                    depth_stencil: Some(w::DepthStencilState {
                        format: DEPTH,
                        depth_write_enabled: !alpha && vs != "sky_vs",
                        depth_compare: if shade {
                            w::CompareFunction::LessEqual
                        } else {
                            w::CompareFunction::GreaterEqual
                        },
                        stencil: Default::default(),
                        bias: Default::default(),
                    }),
                    multisample: w::MultisampleState {
                        count: if shade { 1 } else { samples },
                        ..Default::default()
                    },
                    multiview: None,
                    cache: None,
                })
            };
        let reflected = [
            make("air_vs", "air_fs", &packed, false, 1),
            make("land_vs", "land_fs", &packed, false, 1),
            make("sky_vs", "sky_fs", &[], false, 1),
        ];
        let pipe = |vs: &str, fs: &str, buffers: &[w::VertexBufferLayout], alpha: bool| {
            make(vs, fs, buffers, alpha, samples)
        };
        let sky_pipe = pipe("sky_vs", "sky_fs", &[], false);
        let land_pipe = pipe("land_vs", "land_fs", &packed, false);
        let air_pipe = pipe("air_vs", "air_fs", &packed, false);
        let sea_pipe = pipe("sea_vs", "sea_fs", &[], false);
        let shade_pipe = pipe("shadow_vs", "", &packed, false);
        let spray_pipe = pipe("spray_vs", "spray_fs", &trail, true);
        let crest_pipe = pipe("crest_vs", "crest_fs", &trail, true);
        let plume_pipe = pipe("plume_vs", "spray_fs", &[], true);
        Self {
            post: crate::post::Post::new(gpu, size),
            mirror,
            mirror_depth,
            mirror_buf,
            mirror_frame,
            mirror_layout,
            mirror_group,
            reflected,
            dim: size,
            samples,
            msaa,
            depth,
            shadow,
            uniforms,
            instances,
            land,
            plane,
            grid,
            group,
            shadow_group,
            sky_pipe,
            air_pipe,
            land_pipe,
            sea_pipe,
            shade_pipe,
            plume_pipe,
            crest_pipe,
            spray_pipe,
        }
    }
    pub fn resize(&mut self, gpu: &Gpu, size: [u32; 2]) {
        self.post.resize(gpu, size);
        self.dim = size;
        (self.mirror, self.mirror_depth, self.mirror_group) =
            mirrored(gpu, size, &self.mirror_layout);
        (self.msaa, self.depth) = targets(gpu, size, self.samples);
    }
    pub fn draw(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        output: &w::TextureView,
        session: &Session,
        settings: Settings,
    ) {
        let target = &self.post.target;
        let s = session.sample();
        let (eye, vp) = s.camera(
            settings.camera,
            settings.orbit,
            self.dim[0] as f32 / self.dim[1] as f32,
        );
        let sun = if settings.day {
            Vec3::new(0.63, 0.92, 0.42)
        } else {
            Vec3::new(-0.46, 0.162, -1.)
        }
        .normalize();
        let light = Mat4::orthographic_rh(-12.5, 12.5, -12.5, 12.5, 0.01, 175.)
            * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y);
        let direction = s.v.normalize_or_zero();
        let u = Uniforms {
            vp: vp.to_cols_array(),
            inv: vp.inverse().to_cols_array(),
            body: Mat4::from_quat(s.q).to_cols_array(),
            light: light.to_cols_array(),
            eye: eye.extend(s.time).to_array(),
            origin: s.p.extend(0.).to_array(),
            sun: sun.extend(if settings.day { 1. } else { 0.24 }).to_array(),
            controls: s.act,
            power: s.power,
            gear: s.wheel,
            size: [self.dim[0] as f32, self.dim[1] as f32, 0., 0.],
            direction: direction.extend(0.).to_array(),
        };
        gpu.queue
            .write_buffer(&self.uniforms, 0, bytemuck::bytes_of(&u));
        let mut history = [[0f32; 12]; 302];
        let mut count = 0;
        for f in &session.frames {
            if f.extra[14] <= 0. || f.tick as f32 > s.time * 120. + 0.001 {
                continue;
            }
            let p = point(f) - s.p;
            let v = velocity(f) * Vec3::new(1., 0., 1.);
            let dir = v.normalize_or_zero();
            history[count] = [
                p.x,
                -s.p.y,
                p.z,
                f.tick as f32,
                dir.x,
                dir.z,
                v.length(),
                f.tick as f32 / 120.,
                f.extra[15] as f32,
                f.extra[16] as f32,
                f.extra[17] as f32,
                f.extra[18] as f32,
            ];
            count += 1;
        }
        if count > 0 {
            gpu.queue
                .write_buffer(&self.instances, 0, bytemuck::cast_slice(&history[..count]));
        }
        let end = if s.act[3] > 0.01 {
            self.plane.len
        } else {
            self.plane.cut
        };
        let depth_ops = w::Operations {
            load: w::LoadOp::Clear(0.),
            store: w::StoreOp::Discard,
        };
        let shadow_depth = w::Operations {
            load: w::LoadOp::Clear(1.),
            store: w::StoreOp::Store,
        };
        {
            let mut p = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("sun depth"),
                color_attachments: &[],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: &self.shadow,
                    depth_ops: Some(shadow_depth),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            p.set_pipeline(&self.shade_pipe);
            p.set_bind_group(0, &self.group, &[]);
            self.plane.draw(&mut p, 0..self.plane.hull);
            if end > self.plane.cut {
                p.draw_indexed(self.plane.cut..end, 0, 0..1);
            }
        }
        let reflect = Mat4::from_translation(Vec3::Y * (-2. * s.p.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let mut rev = u;
        rev.vp = (vp * reflect).to_cols_array();
        rev.inv = (vp * reflect).inverse().to_cols_array();
        rev.eye[1] = -2. * s.p.y - eye.y;
        rev.origin[3] = 1.;
        gpu.queue
            .write_buffer(&self.mirror_buf, 0, bytemuck::bytes_of(&rev));
        {
            let mut r = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("planar reflection"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &self.mirror,
                    resolve_target: None,
                    ops: w::Operations {
                        load: w::LoadOp::Clear(w::Color::BLACK),
                        store: w::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: &self.mirror_depth,
                    depth_ops: Some(depth_ops),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            r.set_bind_group(0, &self.mirror_frame, &[]);
            r.set_bind_group(1, &self.shadow_group, &[]);
            r.set_pipeline(&self.reflected[0]);
            self.plane.draw(&mut r, 0..self.plane.hull);
            r.set_pipeline(&self.reflected[1]);
            self.land.draw(&mut r, self.land.cut..self.land.len);
            for t in &self.land.tiles {
                let d = t.center - s.p - eye;
                if d.dot(-eye.normalize_or_zero()) + t.radius * 1.6 > d.length() * 0.46 {
                    r.draw_indexed(t.far.clone(), 0, 0..1);
                }
            }
            r.set_pipeline(&self.reflected[2]);
            r.draw(0..3, 0..1);
        }
        let mut p = encoder.begin_render_pass(&w::RenderPassDescriptor {
            label: Some("coast"),
            color_attachments: &[Some(w::RenderPassColorAttachment {
                view: self.msaa.as_ref().unwrap_or(target),
                resolve_target: self.msaa.as_ref().map(|_| target),
                ops: w::Operations {
                    load: w::LoadOp::Clear(w::Color::BLACK),
                    store: if self.msaa.is_none() {
                        w::StoreOp::Store
                    } else {
                        w::StoreOp::Discard
                    },
                },
            })],
            depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                view: &self.depth,
                depth_ops: Some(depth_ops),
                stencil_ops: None,
            }),
            timestamp_writes: None,
            occlusion_query_set: None,
        });
        p.set_bind_group(0, &self.group, &[]);
        p.set_bind_group(1, &self.shadow_group, &[]);
        p.set_pipeline(&self.air_pipe);
        self.plane.draw(&mut p, 0..end);
        p.set_pipeline(&self.land_pipe);
        self.land.draw(&mut p, self.land.cut..self.land.len);
        let forward = -eye.normalize_or_zero();
        for tile in &self.land.tiles {
            let delta = tile.center - s.p - eye;
            let len = delta.length();
            if delta.dot(forward) + tile.radius * 1.6 < len * 0.46 {
                continue;
            }
            p.draw_indexed(
                if len < 5700. {
                    tile.near.clone()
                } else {
                    tile.far.clone()
                },
                0,
                0..1,
            );
        }
        p.set_pipeline(&self.sea_pipe);
        p.set_bind_group(2, &self.mirror_group, &[]);
        p.set_index_buffer(self.grid.slice(..), w::IndexFormat::Uint32);
        p.draw_indexed(0..384 * 384 * 6, 0, 0..1);
        p.set_pipeline(&self.sky_pipe);
        p.draw(0..3, 0..1);
        if settings.fx && count > 0 {
            p.set_pipeline(&self.crest_pipe);
            p.set_vertex_buffer(0, self.instances.slice(..));
            p.draw(0..144, 0..count as u32);
            p.set_pipeline(&self.spray_pipe);
            p.draw(0..6 * 2 * 37, 0..count as u32);
        }
        p.set_pipeline(&self.plume_pipe);
        p.draw(0..6 * 80, 0..1);
        drop(p);
        self.post.finish(encoder, output);
    }
}

#[test]
fn shaders_are_valid_even_without_a_gpu() {
    for src in [
        SCENE,
        include_str!("../shaders/post.wgsl"),
        include_str!("../shaders/hud.wgsl"),
    ] {
        let module = naga::front::wgsl::parse_str(src).unwrap();
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap();
    }
}
