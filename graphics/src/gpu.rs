mod stream;
use crate::{
    session::{point, velocity, Session},
    world::{self, Mesh, Tile, Vertex},
};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Vec3};
use std::{ops::Range, sync::Arc};
use wgpu::{self as w, util::DeviceExt};
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
use winit::window::Window;
const SCENE: &str = concat!(
    include_str!("../shaders/waves.wgsl"),
    include_str!("../shaders/common.wgsl"),
    include_str!("../shaders/vapour.wgsl"),
    include_str!("../shaders/air.wgsl"),
    include_str!("../shaders/scene.wgsl"),
    include_str!("../shaders/spray.wgsl"),
    include_str!("../shaders/deck.wgsl")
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
    district: [f32; 16],
    eye: [f32; 4],
    origin: [f32; 4],
    sun: [f32; 4],
    controls: [f32; 4],
    power: [f32; 4],
    gear: [f32; 4],
    size: [f32; 4],
    direction: [f32; 4],
    pavement: [[f32; 4]; 3],
    flight: [f32; 4],
    panel: [f32; 4],
    engine: [f32; 4],
    seat: [f32; 4],
    page: [f32; 4],
    system: [f32; 4],
    tanks: [f32; 4],
    pulse: [f32; 4],
    aero: [f32; 4],
}
pub struct Gpu {
    pub device: w::Device,
    pub queue: w::Queue,
    pub format: w::TextureFormat,
    pub surface: Option<Arc<w::Surface<'static>>>,
    pub config: Option<w::SurfaceConfiguration>,
    pub name: String,
}
impl Gpu {
    pub(crate) fn instance() -> w::Instance {
        w::Instance::new(&w::InstanceDescriptor {
            backends: if cfg!(target_vendor = "apple") {
                w::Backends::METAL
            } else {
                w::Backends::VULKAN
            },
            ..Default::default()
        })
    }
    #[cfg(not(any(target_os = "ios", target_os = "visionos")))]
    pub async fn open(window: Option<Arc<Window>>, size: [u32; 2]) -> Self {
        let instance = Self::instance();
        let surface = window.map(|win| instance.create_surface(win).unwrap());
        Self::connect(instance, surface, size).await
    }
    #[cfg(any(target_os = "ios", target_os = "visionos"))]
    pub(crate) unsafe fn apple(layer: *mut std::ffi::c_void, size: [u32; 2]) -> Self {
        let instance = Self::instance();
        // SAFETY: UIView owns this CAMetalLayer throughout the bound session.
        let surface = unsafe {
            instance.create_surface_unsafe(w::SurfaceTargetUnsafe::CoreAnimationLayer(layer))
        }
        .expect("Apple display");
        pollster::block_on(Self::connect(instance, Some(surface), size))
    }
    async fn connect(
        instance: w::Instance,
        surface: Option<w::Surface<'static>>,
        size: [u32; 2],
    ) -> Self {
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
        eprintln!("SkyArc {}    {name}", env!("CARGO_PKG_VERSION"));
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
            surface: surface.map(Arc::new),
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
    glass_start: u32,
    casters: Range<u32>,

    tiles: Vec<Tile>,
    scenery: Vec<Tile>,
}
impl Geometry {
    fn upload(d: &w::Device, m: Mesh) -> Self {
        Self {
            v: array(d, "vertices", &m.vertices, w::BufferUsages::VERTEX),
            i: array(d, "indices", &m.indices, w::BufferUsages::INDEX),
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,

            tiles: m.tiles,
            scenery: m.scenery,
        }
    }
    fn bind(&self, p: &mut w::RenderPass) {
        p.set_vertex_buffer(0, self.v.slice(..));
        p.set_index_buffer(self.i.slice(..), w::IndexFormat::Uint32);
    }
    fn draw(&self, p: &mut w::RenderPass, ix: Range<u32>) {
        self.bind(p);
        if !ix.is_empty() {
            p.draw_indexed(ix, 0, 0..1);
        }
    }
}
pub struct Renderer {
    post: crate::post::Post,
    dim: [u32; 2],
    samples: u32,
    msaa: Option<w::TextureView>,
    depth: w::TextureView,
    shadow: w::TextureView,
    district: w::TextureView,
    district_pipe: w::RenderPipeline,
    shadow_cell: std::cell::Cell<Option<(i32, i32, bool)>>,
    weather: w::TextureView,
    shadow_layout: w::BindGroupLayout,
    compare: w::Sampler,
    clouds: w::RenderPipeline,
    uniforms: w::Buffer,
    instances: w::Buffer,
    eddies: w::Buffer,
    eddy_pipe: w::RenderPipeline,
    mist_pipe: w::RenderPipeline,
    land: Geometry,
    terrain: std::cell::RefCell<stream::Stream>,
    plane: Geometry,
    outfit: Geometry,
    canopy: w::RenderPipeline,
    medium: Geometry,
    proxy: Geometry,
    deck: Geometry,
    deck_pipe: w::RenderPipeline,
    glass_pipe: w::RenderPipeline,
    windscreen: w::RenderPipeline,
    grid: w::Buffer,
    water: Vec<world::water::Patch>,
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
    trees: w::RenderPipeline,
    sea_pipe: w::RenderPipeline,
    shade_pipe: w::RenderPipeline,
    plume_pipe: w::RenderPipeline,
    crest_pipe: w::RenderPipeline,
    spray_pipe: w::RenderPipeline,
}
#[derive(Clone, Copy)]
pub struct Settings {
    pub camera: u8,
    pub panel: crate::panel::Panel,
    pub orbit: f32,
    pub look: f32,
    pub day: bool,
    pub fx: bool,
    pub tracked: Option<(sky_view::Eye, Mat4)>,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            camera: 0,
            panel: Default::default(),
            orbit: 0.,
            look: 0.,
            day: false,
            fx: true,
            tracked: None,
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
    // Keep reflections under ~0.5 Mpx in the desktop view. The deck,
    // HUD, main image and history remain at the drawable's native resolution.
    let dim = size.map(|v| {
        if size[0] > 2000 {
            v.div_ceil(3)
        } else {
            v.div_ceil(2)
        }
    });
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
fn weather_target(
    d: &w::Device,
    size: [u32; 2],
    layout: &w::BindGroupLayout,
    shadow: &w::TextureView,
    compare: &w::Sampler,
    district: &w::TextureView,
) -> (w::TextureView, w::BindGroup) {
    let weather = view(&attachment(
        d,
        size.map(|x| {
            if size[0] > 2000 {
                (x * 2).div_ceil(5)
            } else {
                x.div_ceil(2)
            }
        }),
        w::TextureFormat::Rgba16Float,
        1,
        w::TextureUsages::TEXTURE_BINDING,
    ));
    use w::BindingResource::{Sampler, TextureView};
    let group = bind(
        d,
        layout,
        &[
            TextureView(shadow),
            Sampler(compare),
            TextureView(&weather),
            TextureView(district),
        ],
    );
    (weather, group)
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
        let (indices, patches) = world::water::grid();
        let grid = array(d, "water rings", &indices, w::BufferUsages::INDEX);
        let height = bytes_map(
            gpu,
            1025,
            w::TextureFormat::R32Float,
            bytemuck::cast_slice(heights),
        );
        let seed = crate::vapour::seed();
        let letters = crate::hud::instrument_font(gpu);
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
                tex(w::TextureSampleType::Float { filterable: true }),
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
                TextureView(&letters),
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
                TextureView(&letters),
            ],
        );
        let mirror_layout =
            group_layout(d, &[tex(w::TextureSampleType::Float { filterable: true })]);
        let (mirror, mirror_depth, mirror_group) = mirrored(gpu, size, &mirror_layout);
        let district = view(&attachment(
            d,
            [2048; 2],
            DEPTH,
            1,
            w::TextureUsages::TEXTURE_BINDING,
        ));
        let sh = group_layout(
            d,
            &[
                tex(w::TextureSampleType::Depth),
                w::BindingType::Sampler(w::SamplerBindingType::Comparison),
                tex(w::TextureSampleType::Float { filterable: true }),
                tex(w::TextureSampleType::Depth),
            ],
        );
        let (weather, shadow_group) = weather_target(d, size, &sh, &shadow, &compare, &district);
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
        let strips = [
            trail[0].clone(),
            w::VertexBufferLayout {
                array_stride: 48,
                step_mode: w::VertexStepMode::Instance,
                attributes: &w::vertex_attr_array![3=>Float32x4,4=>Float32x4,5=>Float32x4],
            },
        ];
        let make =
            |vs: &str, fs: &str, buffers: &[w::VertexBufferLayout], alpha: bool, samples: u32| {
                let shade = fs.is_empty();
                let sky_volume = fs == "cloud_fs";
                let targets = [Some(w::ColorTargetState {
                    format: if sky_volume {
                        w::TextureFormat::Rgba16Float
                    } else {
                        gpu.format
                    },
                    blend: if fs == "glass_fs" || fs == "windscreen_fs" {
                        Some(w::BlendState::PREMULTIPLIED_ALPHA_BLENDING)
                    } else if alpha {
                        Some(w::BlendState::ALPHA_BLENDING)
                    } else {
                        None
                    },
                    write_mask: w::ColorWrites::ALL,
                })];
                d.create_render_pipeline(&w::RenderPipelineDescriptor {
                    label: Some(vs),
                    layout: Some(if shade || sky_volume {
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
                    primitive: w::PrimitiveState {
                        // The airframe has open, mirrored skins. Cull closed cockpit solids only.
                        cull_mode: if vs == "deck_vs" {
                            Some(w::Face::Back)
                        } else {
                            None
                        },
                        ..Default::default()
                    },
                    depth_stencil: (!sky_volume).then_some(w::DepthStencilState {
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
        let clouds = make("sky_vs", "cloud_fs", &[], false, 1);
        let reflected = [
            make("air_vs", "air_fs", &packed, false, 1),
            make("land_vs", "mirror_land_fs", &packed, false, 1),
            make("sky_vs", "sky_fs", &[], false, 1),
        ];
        let pipe = |vs: &str, fs: &str, buffers: &[w::VertexBufferLayout], alpha: bool| {
            make(vs, fs, buffers, alpha, samples)
        };
        let canopy = pipe("air_vs", "canopy_fs", &packed, true);
        let deck_pipe = pipe("deck_vs", "deck_fs", &packed, false);
        let glass_pipe = pipe("glass_vs", "glass_fs", &[], true);
        let windscreen = pipe("windscreen_vs", "windscreen_fs", &[], true);
        let sky_pipe = pipe("sky_vs", "sky_fs", &[], false);
        let land_pipe = pipe("land_vs", "land_fs", &packed, false);
        let air_pipe = pipe("air_vs", "air_fs", &packed, false);
        let sea_pipe = pipe("sea_vs", "sea_fs", &[], false);
        let shade_pipe = pipe("shadow_vs", "", &packed, false);
        let spray_pipe = pipe("spray_vs", "spray_fs", &trail, true);
        let crest_pipe = pipe("crest_vs", "crest_fs", &strips, true);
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
            weather,
            compare,
            shadow_layout: sh,
            clouds,
            uniforms,
            instances,
            eddies: d.create_buffer(&w::BufferDescriptor {
                label: Some("Historical wing trails"),
                size: (crate::vapour::CAP * 48) as u64,
                usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            eddy_pipe: pipe("eddy_vs", "eddy_fs", &trail, true),
            mist_pipe: pipe("sky_vs", "mist_fs", &[], true),
            land,
            terrain: std::cell::RefCell::new(stream::Stream::new()),
            plane,
            outfit: Geometry::upload(d, world::decode(include_bytes!("../assets/outfit.mesh"))),
            canopy,
            medium: Geometry::upload(
                d,
                world::decode(include_bytes!("../assets/arc09-lod1.mesh")),
            ),
            proxy: Geometry::upload(
                d,
                world::decode(include_bytes!("../assets/arc09-lod2.mesh")),
            ),
            deck: Geometry::upload(d, world::decode(include_bytes!("../assets/cabin.mesh"))),
            deck_pipe,
            glass_pipe,
            windscreen,
            grid,
            water: patches,
            group,
            shadow_group,
            sky_pipe,
            air_pipe,
            land_pipe,
            trees: pipe("land_vs", "tree_fs", &packed, false),
            sea_pipe,
            shade_pipe,
            district,
            shadow_cell: std::cell::Cell::new(None),
            district_pipe: pipe("district_vs", "", &packed, false),
            plume_pipe,
            crest_pipe,
            spray_pipe,
        }
    }
    pub fn resize(&mut self, gpu: &Gpu, size: [u32; 2]) {
        self.post.resize(gpu, size);
        (self.weather, self.shadow_group) = weather_target(
            &gpu.device,
            size,
            &self.shadow_layout,
            &self.shadow,
            &self.compare,
            &self.district,
        );
        self.dim = size;
        (self.mirror, self.mirror_depth, self.mirror_group) =
            mirrored(gpu, size, &self.mirror_layout);
        (self.msaa, self.depth) = targets(gpu, size, self.samples);
    }
    pub fn prime(&self, gpu: &Gpu, session: &Session) {
        let s = session.sample();
        self.terrain
            .borrow_mut()
            .advance(&gpu.device, &self.land.tiles, s.p, s.v, true);
    }
    pub fn stats(&self) -> String {
        self.terrain.borrow().stats()
    }
    pub fn draw(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        output: &w::TextureView,
        session: &Session,
        settings: Settings,
        overlay: Option<(&crate::hud::Hud, u32)>,
    ) {
        self.draw_to(
            gpu,
            encoder,
            (output, None, true),
            session,
            settings,
            overlay,
        );
    }

    /// A spatial target preserves per-eye reverse-Z for compositor reprojection.
    pub(crate) fn draw_to(
        &self,
        gpu: &Gpu,
        encoder: &mut w::CommandEncoder,
        targets: (&w::TextureView, Option<&w::TextureView>, bool),
        session: &Session,
        settings: Settings,
        overlay: Option<(&crate::hud::Hud, u32)>,
    ) {
        let (output, spatial_depth, advance_terrain) = targets;
        let target = &self.post.target;
        let s = session.sample();
        // Freeze tile residency across a stereo pair and any companion display.
        if advance_terrain {
            self.terrain
                .borrow_mut()
                .advance(&gpu.device, &self.land.tiles, s.p, s.v, false);
        }
        let terrain = self.terrain.borrow();
        let aspect = self.dim[0] as f32 / self.dim[1] as f32;
        let cabin = settings.camera == 7;
        let (eye, vp) = if cabin {
            let base = sky_view::Eye::desktop(aspect);
            let manual = settings.head();
            // A runtime pose replaces mouse rotation. Never add camera sway
            // or advance flight for the second eye.
            settings
                .tracked
                .and_then(|(lens, pose)| lens.compose(s.q, pose))
                .unwrap_or_else(|| base.compose(s.q, manual).unwrap())
        } else {
            s.camera(settings.camera, settings.orbit, aspect)
        };
        // Frustum side planes in local coordinates. Off-axis lenses and
        // mirrored cameras have different planes, even with a shared pose.
        let planes = |m: Mat4| {
            let r = m.transpose();
            [
                r.w_axis + r.x_axis,
                r.w_axis - r.x_axis,
                r.w_axis + r.y_axis,
                r.w_axis - r.y_axis,
            ]
            .map(|a| a / a.truncate().length().max(1e-5))
        };
        let in_view = |sides: &[glam::Vec4; 4], tile: &Tile| {
            let center = (tile.center - s.p).extend(1.);
            sides.iter().all(|plane| plane.dot(center) >= -tile.radius)
        };
        let main_planes = planes(vp);
        let f = session.cur();
        let sun = world::lighting::light(settings.day);
        let light = Mat4::orthographic_rh(-18., 18., -18., 18., 0.01, 175.)
            * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y);
        // Quantise the light-space centre to one texel (2 m). Motion
        // between grid crossings must not resample stationary hangars.
        let light_basis = Mat4::look_to_rh(Vec3::ZERO, -sun, Vec3::Y);
        let cell = (
            (s.p.x / 192.).round() as i32,
            (s.p.z / 192.).round() as i32,
            settings.day,
        );
        let changed = self.shadow_cell.replace(Some(cell)) != Some(cell);
        let aim = light_basis.transform_vector3(Vec3::new(
            cell.0 as f32 * 192.,
            35.,
            cell.1 as f32 * 192.,
        ));
        let shift = light_basis.transform_vector3(s.p) - (aim * 0.5).round() * 2. - Vec3::Z * 3000.;
        let district = Mat4::orthographic_rh(-2048., 2048., -2048., 2048., 0.01, 6000.)
            * Mat4::from_translation(shift)
            * light_basis;
        let direction = s.v.normalize_or_zero();
        let mist = if settings.fx && !cabin {
            *session.mist.back().unwrap()
        } else {
            Default::default()
        };
        let trails = if settings.fx && !cabin {
            crate::vapour::segments(session, s)
        } else {
            Vec::new()
        };
        if !trails.is_empty() {
            gpu.queue
                .write_buffer(&self.eddies, 0, bytemuck::cast_slice(&trails));
        }
        let u = Uniforms {
            page: settings.panel.pack(),
            system: [f.state[16], f.state[50], f.state[53], f.state[54]],
            tanks: f.state[66..70].try_into().unwrap(),
            pulse: [mist.strength, mist.shed, mist.breakup, mist.phase],
            aero: [mist.wing, f.state[18], f.state[19], s.v.y],
            pavement: sky_world::FIELD,
            flight: [
                s.p.y,
                f.extra[7] as f32,
                f.extra[8] as f32,
                f.extra[9] as f32,
            ],
            panel: [
                s.v.length(),
                f.extra[10].to_degrees().round().rem_euclid(360.) as f32,
                f.extra[10] as f32,
                f.extra[0] as f32,
            ],
            engine: [
                f.state[48],
                f.state[49],
                f.state[54] / f.state[55].max(1.),
                f.state[17],
            ],
            seat: sky_view::SEAT
                .extend(if cabin { 1. } else { 0. })
                .to_array(),
            vp: vp.to_cols_array(),
            inv: vp.inverse().to_cols_array(),
            body: Mat4::from_quat(s.q).to_cols_array(),
            light: light.to_cols_array(),
            district: district.to_cols_array(),
            eye: eye.extend(s.time).to_array(),
            origin: s.p.extend(0.).to_array(),
            sun: sun.extend(if settings.day { 1. } else { 0.24 }).to_array(),
            controls: s.act,
            power: s.power,
            gear: s.wheel,
            size: [
                self.dim[0] as f32,
                self.dim[1] as f32,
                if session.live { 1. } else { 0. },
                if session.live && session.finished() {
                    2.
                } else if session.paused {
                    1.
                } else {
                    0.
                },
            ],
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
        let plane = if eye.length() > 37. && self.samples == 1 {
            &self.medium
        } else {
            &self.plane
        };
        let end = if s.act[3] > 0.01 {
            plane.len
        } else {
            plane.cut
        };
        let proxy_end = if s.act[3] > 0.01 {
            self.proxy.len
        } else {
            self.proxy.cut
        };
        let depth_ops = w::Operations {
            load: w::LoadOp::Clear(0.),
            store: w::StoreOp::Discard,
        };
        {
            let mut r = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("wind and extinction"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &self.weather,
                    resolve_target: None,
                    ops: w::Operations {
                        load: w::LoadOp::Clear(w::Color::BLACK),
                        store: w::StoreOp::Store,
                    },
                })],
                ..Default::default()
            });
            r.set_bind_group(0, &self.group, &[]);
            r.set_pipeline(&self.clouds);
            r.draw(0..3, 0..1);
        }
        let shadow_depth = w::Operations {
            load: w::LoadOp::Clear(1.),
            store: w::StoreOp::Store,
        };
        for (is_scene, target, pipe) in [
            (false, &self.shadow, &self.shade_pipe),
            (true, &self.district, &self.district_pipe),
        ] {
            if is_scene && !changed {
                continue;
            }
            let mut p = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("sun depth"),
                color_attachments: &[],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: target,
                    depth_ops: Some(shadow_depth),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            p.set_pipeline(pipe);
            p.set_bind_group(0, &self.group, &[]);
            if is_scene {
                self.land.draw(&mut p, self.land.casters.clone());
            } else {
                self.proxy.draw(&mut p, 0..proxy_end);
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
        if s.p.y < 1900. {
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
            self.proxy.draw(&mut r, 0..proxy_end);
            r.set_pipeline(&self.reflected[1]);
            self.land.bind(&mut r);
            let reflection_planes = planes(vp * reflect);
            for t in &self.land.scenery {
                if in_view(&reflection_planes, t) {
                    r.draw_indexed(t.far.clone(), 0, 0..1);
                }
            }
            for t in &self.land.tiles {
                if in_view(&reflection_planes, t) {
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
                view: spatial_depth.unwrap_or(&self.depth),
                depth_ops: Some(if spatial_depth.is_some() {
                    w::Operations {
                        load: depth_ops.load,
                        store: w::StoreOp::Store,
                    }
                } else {
                    depth_ops
                }),
                stencil_ops: None,
            }),
            timestamp_writes: None,
            occlusion_query_set: None,
        });
        p.set_bind_group(0, &self.group, &[]);
        p.set_bind_group(1, &self.shadow_group, &[]);
        p.set_pipeline(&self.air_pipe);
        if cabin {
            // The internal camera sees the outside airframe beyond the tub.
            self.medium.draw(&mut p, 0..self.medium.glass_start);
            p.set_pipeline(&self.deck_pipe);
            self.deck.draw(&mut p, 0..self.deck.len)
        } else {
            plane.draw(&mut p, 0..plane.glass_start);
            if end > plane.cut {
                p.draw_indexed(plane.cut..end, 0, 0..1);
            }
            self.outfit.draw(&mut p, 0..self.outfit.len);
        }
        p.set_pipeline(&self.land_pipe);
        self.land.bind(&mut p);
        for t in &self.land.scenery {
            if in_view(&main_planes, t) {
                p.draw_indexed(t.far.clone(), 0, 0..1);
            }
        }

        let visible = |tile: &Tile| in_view(&main_planes, tile);
        let fine = |tile: &Tile| {
            (tile.center - s.p).length() < stream::DETAIL && terrain.active.contains_key(&tile.id)
        };
        for tile in &self.land.tiles {
            if visible(tile) && !fine(tile) {
                p.draw_indexed(tile.far.clone(), 0, 0..1);
            }
        }
        for tile in &self.land.tiles {
            if visible(tile) && fine(tile) {
                let m = &terrain.active[&tile.id];
                m.draw(&mut p, 0..m.cut);
            }
        }
        p.set_pipeline(&self.sea_pipe);
        p.set_bind_group(2, &self.mirror_group, &[]);
        p.set_index_buffer(self.grid.slice(..), w::IndexFormat::Uint32);
        world::water::visible(
            &self.water,
            Vec3::new(eye.x, -s.p.y, eye.z),
            &main_planes,
            |range| p.draw_indexed(range, 0, 0..1),
        );
        // Keep cutout foliage separate from opaque terrain so the GPU can
        // reject covered fragments before they sample shadows or clouds.
        p.set_pipeline(&self.trees);
        for tile in &self.land.tiles {
            if visible(tile) && fine(tile) {
                let m = &terrain.active[&tile.id];
                if m.len > m.cut {
                    m.draw(&mut p, m.cut..m.len);
                }
            }
        }
        p.set_pipeline(&self.sky_pipe);
        p.draw(0..3, 0..1);
        if settings.fx && count > 0 {
            p.set_pipeline(&self.crest_pipe);
            p.set_vertex_buffer(0, self.instances.slice(..));
            p.set_vertex_buffer(1, self.instances.slice(48..));
            p.draw(0..144, 0..count as u32 - 1);
            p.set_pipeline(&self.spray_pipe);
            p.draw(0..6 * 2 * 37, 0..count as u32);
        }
        if !cabin {
            p.set_pipeline(&self.canopy);
            plane.draw(&mut p, plane.glass_start..plane.cut);
        }
        p.set_pipeline(&self.plume_pipe);
        p.draw(0..6 * 80, 0..1);
        if !trails.is_empty() {
            p.set_pipeline(&self.eddy_pipe);
            p.set_vertex_buffer(0, self.eddies.slice(..));
            p.draw(0..6, 0..trails.len() as u32);
        }
        if mist.strength.max(mist.shed).max(mist.wing) > 0.007 {
            p.set_pipeline(&self.mist_pipe);
            p.draw(0..3, 0..1);
        }
        if cabin {
            p.set_pipeline(&self.windscreen);
            p.draw(0..6 * 56 * 20, 0..1);
            p.set_pipeline(&self.glass_pipe);
            p.draw(0..6, 0..1);
        }
        drop(p);
        self.post.finish(encoder, output, overlay);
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
