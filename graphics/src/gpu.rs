#[cfg(all(test, not(any(target_os = "ios", target_os = "visionos")), not(feature = "survey143")))]
mod benchmark;
#[cfg(all(test, target_os="macos",not(feature="survey143")))]
mod duo259;
#[cfg(all(test, target_os="macos",not(feature="survey143")))]
mod audit259;
#[cfg(all(test, target_os = "macos"))]
mod cloud_bench;
mod a05;
mod a10;
mod a10b;
mod city_switches;
#[cfg(all(test, not(feature = "survey143")))]
mod city_oracle;
mod city_cull;
mod c05;
#[cfg(all(test, target_os = "macos"))]
mod horizon_oracle;
mod layout259;
mod crowns;
mod d02;
mod d02_paint;
mod d02_diag;
mod flat259;
mod flight_rays;
pub(crate) mod geo;
mod mirror_window;
mod mixsets;
mod a07g;
mod a04b;
mod pages;
mod stream;
mod surf;
mod wall_cull;
mod traffic;
mod tree_cull;
use crate::world::survey::{FacadeVertex, MirrorFlags, SurveyVertex, SURVEY_STRIDE, FACADE_STRIDE};
use crate::{
    session::{point, velocity, Sample, Session},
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
    include_str!("../shaders/radiance.wgsl"),
    include_str!("../shaders/grove.wgsl"),
    include_str!("../shaders/city_rays.wgsl"),
    include_str!("../shaders/reflections.wgsl"),
    include_str!("../shaders/sun.wgsl"),
    include_str!("../shaders/district.wgsl"),
    include_str!("../shaders/vapour.wgsl"),
    include_str!("../shaders/air.wgsl"),
    include_str!("../shaders/scene.wgsl"),
    include_str!("../shaders/traffic.wgsl"),
    include_str!("../shaders/spray.wgsl"),
    include_str!("../shaders/deck.wgsl"),
    include_str!("../shaders/facade.wgsl")
);
/// Same material and shadow paths in flight and in the settled map.
/// Upscaling is a separate display choice handled by the Apple hosts.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(i8)]
enum SceneQuality {
    Economy = -1,
    Raster = 0,
    Rays = 1,
}
impl SceneQuality {
    fn resolve(economy: bool, preview: bool, rays_requested: bool) -> Self {
        if economy || preview { Self::Economy }
        else if rays_requested { Self::Rays }
        else { Self::Raster }
    }

    fn mirror(self, time: TimeOfDay, elevation: f32) -> f32 {
        match self {
            Self::Economy => 0.,
            _ => mirror_weight(elevation, time, self == Self::Rays),
        }
    }
}

#[test]
fn scene_quality_overrides_rays_only_for_economy_and_preview() {
    use SceneQuality::*;
    for manual in [false, true] {
        assert_eq!(SceneQuality::resolve(true, false, manual), Economy);
        assert_eq!(SceneQuality::resolve(false, true, manual), Economy);
        assert_eq!(SceneQuality::resolve(true, true, manual), Economy);
    }
    assert_eq!(SceneQuality::resolve(false, false, true), Rays);
    assert_eq!(SceneQuality::resolve(false, false, false), Raster);
    for time in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        assert_eq!(Economy.mirror(time, 10.), 0.);
        assert!(Rays.mirror(time, 565.) > 0.99);
    }
}

// Planar sea reflection by eye height. Ranges live in the period table:
// one 540→1050 m fade for every period with scene rays (Build157), and
// the Build156 RT-off flight ranges otherwise. Economy and map drag pass 0.
fn mirror_weight(height: f32, time: TimeOfDay, rays: bool) -> f32 {
    let look = time.look();
    (if rays { look.mirror_with_rays } else { look.mirror_fallback }).weight(height)
}

#[test]
fn mirror_fades_before_the_pass_stops() {
    for time in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        if time == TimeOfDay::Sunset {
            assert!(!time.direct_sun() && time.sun().y < 0.);
            assert_eq!(time.bake(), TimeOfDay::Night.bake());
        } else {
            assert_eq!(time.sun(), time.bake().direction(time.daylight()));
        }
        assert_eq!(mirror_weight(800., time, true), mirror_weight(800., TimeOfDay::Night, true));
        assert!(mirror_weight(1051., time, true) == 0. && mirror_weight(539., time, true) == 1.);
        for rays in [true, false] {
            let w = |h| mirror_weight(h, time, rays);
            assert_eq!(w(0.), 1.);
            assert_eq!(w(2171.), 0.);
            for h in 0..2200 {
                assert!((0.0..0.017).contains(&(w(h as f32) - w(h as f32 + 1.))));
            }
        }
    }
}

// Isolated A/B probes are only available on simulator profile launches.
// Compile out the chosen operation instead of branching on every fragment.
fn scene_source() -> std::borrow::Cow<'static, str> {
    c05::select(scene_base())
}
fn scene_base() -> std::borrow::Cow<'static, str> {
    city_switches::Switches::from_env().text(scene_source_original())
}
fn scene_source_original() -> std::borrow::Cow<'static, str> {
    #[cfg(all(test, target_os="macos",not(feature="survey143")))]
    if let Some(path) = std::env::var_os("S259_WGSL") {
        static SAVED:std::sync::OnceLock<String>=std::sync::OnceLock::new();
        let shader=SAVED.get_or_init(||std::fs::read_to_string(path).expect("259 shader")).clone();
        return shader.into();
    }
    #[cfg(all(target_os = "ios", target_abi = "sim"))]
    if std::env::args().any(|a| a == "--profile-simulator") {
        let mut shader = SCENE.to_owned();
        for (key, name, value) in [
            ("--skip-town", "town_sun", "1."),
            ("--skip-facades", "city_reflection", "background"),
            ("--skip-ridges", "ridge_eclipse", "0."),
            ("--skip-crowns", "canopy_visibility", "1."),
            ("--skip-rays", "scene_ray", "Bounce(12600.,vec3f(0.),0.)"),
            ("--skip-gi", "terrain_irradiance", "vec3f(0.)"),
            ("--skip-plane", "solar_depth", "1."),
        ] {
            if std::env::args().any(|a| a == key) {
                let start = shader.find(&format!("fn {name}(")).unwrap();
                let body = start + shader[start..].find('{').unwrap() + 1;
                let end = body + shader[body..].find("\n}").unwrap();
                shader.replace_range(body..end, &format!("return {value};"));
            }
        }
        if std::env::args().any(|a| a == "--skip-gi") {
            shader = shader.replace(
                "if g.optics.x>.5 && g.origin.w<.5 && dist<1550. && n.y<.9",
                "if false",
            );
        }
        return shader.into();
    }
    #[cfg(not(any()))]
    { SCENE.into() }
}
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
    tail: [f32; 4],
    flap: [f32; 4],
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
    climate: [f32; 4],
    optics: [f32; 4],
    atmosphere: [f32; 4],
    canopy_origin: [f32; 4],
    parallel_field: [f32; 4],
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
    #[cfg(target_vendor="apple")]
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
    #[cfg(all(test, target_os="macos",not(feature="survey143")))]
    audit259::upload(label, bytemuck::cast_slice(data));
    d.create_buffer_init(&w::util::BufferInitDescriptor {
        label: Some(label),
        contents: bytemuck::cast_slice(data),
        usage,
    })
}
// Most visible survey tiles share a contiguous interval of the same
// index buffer. Emit a single command for each run, respecting every gap.
fn runs<'a>(
    tiles: &'a [Tile],
    mut accept: impl FnMut(&'a Tile) -> bool,
    mut draw: impl FnMut(Range<u32>),
) {
    let mut range = 0..0;
    for t in tiles.iter().filter(|t| accept(t)) {
        if range.end != t.far.start {
            if !range.is_empty() {
                draw(range);
            }
            range = t.far.clone();
        } else {
            range.end = t.far.end;
        }
    }
    if !range.is_empty() {
        draw(range);
    }
}
// Populate the backend-provided mapping before the buffer becomes visible to
// the GPU. On discrete adapters wgpu can use staging and device-local memory.
fn packed_buffer<S, T: Pod>(
    d: &w::Device,
    label: &str,
    usage: w::BufferUsages,
    src: &[S],
    encode: impl Fn(&S) -> T,
) -> w::Buffer {
    let bytes = (src.len() * std::mem::size_of::<T>()) as u64;
    let size = bytes.next_multiple_of(w::COPY_BUFFER_ALIGNMENT);
    let buffer = d.create_buffer(&w::BufferDescriptor {
        size,
        label: Some(label),
        usage,
        mapped_at_creation: size > 0,
    });
    if size > 0 {
        let mut mapped = buffer.slice(..).get_mapped_range_mut();
        let (payload, padding) = mapped.split_at_mut(bytes as usize);
        for (target, item) in bytemuck::cast_slice_mut::<u8, T>(payload).iter_mut().zip(src) {
            *target = encode(item);
        }
        #[cfg(all(test, target_os="macos",not(feature="survey143")))]
        audit259::upload(label, payload);
        padding.fill(0);
        drop(mapped);
        buffer.unmap();
    }
    buffer
}

struct MirrorPipelines {
    opaque: w::RenderPipeline,
    clipped: w::RenderPipeline,
}

impl MirrorPipelines {
    fn draw(
        &self,
        pass: &mut w::RenderPass,
        tiles: &[Tile],
        flags: &[bool],
        visible: impl FnMut(&Tile) -> bool,
    ) {
        self.draw_with(None, pass, tiles, flags, &[], visible);
    }
    fn draw_with(
        &self,
        pure35_pipe: Option<&Self>,
        pass: &mut w::RenderPass,
        tiles: &[Tile],
        flags: &[bool],
        pure35: &[bool],
        visible: impl FnMut(&Tile) -> bool,
    ) {
        let mut mode = None;
        mixsets::mirror_runs(tiles, flags, pure35, visible, |dry, pure, ix| {
            let key = (dry, pure && pure35_pipe.is_some());
            if mode != Some(key) {
                let pipes = if key.1 { pure35_pipe.unwrap() } else { self };
                pass.set_pipeline(if dry { &pipes.opaque } else { &pipes.clipped });
                mode = Some(key);
            }
            pass.draw_indexed(ix, 0, 0..1);
        });
    }
}

struct CityPipelines {
    main: w::RenderPipeline,
    mirror: MirrorPipelines,
    depth: w::RenderPipeline,
}

struct MixedPure35Pipelines {
    main: w::RenderPipeline,
    mirror: MirrorPipelines,
}

// A positive-w convex box is conservatively bounded by its projected
// corners. Fall back to the entire screen if it crosses the eye plane.
fn mist_crop(clip: Mat4, dim: [u32; 2], wing_only: bool) -> Option<[u32; 4]> {
    let (low, high) = if wing_only {
        (Vec3::new(-8.52, -2.8, -5.66), Vec3::new(8.52, 3.18, 5.87))
    } else {
        (
            Vec3::new(-10.01, -8.51, -6.31),
            Vec3::new(10.01, 8.51, 15.01),
        )
    };
    let size = glam::Vec2::new(dim[0] as f32, dim[1] as f32);
    let (mut ll, mut ur) = (size, glam::Vec2::ZERO);
    for i in 0..8u32 {
        let p = Vec3::new(
            if i & 1 == 0 { low.x } else { high.x },
            if i & 2 == 0 { low.y } else { high.y },
            if i & 4 == 0 { low.z } else { high.z },
        );
        let h = clip * p.extend(1.);
        if h.w <= 0.00001 {
            return Some([0, 0, dim[0], dim[1]]);
        }
        let xy = glam::Vec2::new(h.x, -h.y);
        let uv = (xy * (0.5 / h.w) + glam::Vec2::splat(0.5)) * size;
        ll = ll.min(uv);
        ur = ur.max(uv);
    }
    let start = (ll.floor() - glam::Vec2::ONE)
        .clamp(glam::Vec2::ZERO, size)
        .as_uvec2();
    let end = (ur.ceil() + glam::Vec2::ONE)
        .clamp(glam::Vec2::ZERO, size)
        .as_uvec2();
    if end.x <= start.x || end.y <= start.y {
        return None;
    }
    Some([start.x, start.y, end.x - start.x, end.y - start.y])
}

struct Geometry {
    flat: Option<flat259::Page>,
    walls: wall_cull::Walls,
    facade: bool,
    pure35: Box<[bool]>,
    above_water: MirrorFlags,
    /// Empty unless SKY259_B02W is set.
    window: mirror_window::Boxes,
    stems: crowns::Stems,
    tree_chunks: tree_cull::Clusters,
    v: w::Buffer,
    i: w::Buffer,
    index_format: w::IndexFormat,
    len: u32,
    cut: u32,
    glass_start: u32,
    casters: Range<u32>,

    tiles: Vec<Tile>,
    scenery: Vec<Tile>,
    clusters: city_cull::Clusters,
}
impl Geometry {
    fn upload(d: &w::Device, m: Mesh) -> Self {
        Self::page(d, m, false)
    }
    #[cfg(not(feature = "survey143"))]
    fn district(d: &w::Device, m: Mesh, flats: &flat259::State, id: u32) -> Self {
        let facade = FacadeVertex::supports(&m);
        let flat = if facade { flats.load(d, id, &m) } else { None };
        let mut page = Self::page(d, m, facade);
        page.flat = flat;
        page
    }
    fn page(d: &w::Device, m: Mesh, facade: bool) -> Self {
        // First: this reorders indices, and B01 builds its boxes from their order.
        let mut m = m;
        let walls = wall_cull::Walls::for_page(&mut m, facade);
        let stems = crowns::stems(&m);
        // Only streamed tiles keep trees behind the ground vertices.
        let tree_chunks = if stems.is_empty() {
            tree_cull::Clusters::default()
        } else {
            tree_cull::Clusters::tile(&mut m)
        };
        let above_water = MirrorFlags::new(&m, facade);
        // Indices have their final order here, and nothing holds a vertex number yet.
        let mut m = m;
        layout259::apply(&mut m, facade);
        let pure35 = if !facade && !m.scenery.is_empty() {
            mixsets::classify_scenery(&m)
        } else {
            Box::new([])
        };
        let v = if facade {
            packed_buffer(d, "Facade", w::BufferUsages::VERTEX, &m.vertices, FacadeVertex::encode)
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            packed_buffer(d, "World survey", w::BufferUsages::VERTEX, &m.vertices, SurveyVertex::quantize)
        } else {
            array(d, "vertices", &m.vertices, w::BufferUsages::VERTEX)
        };
        let clusters = city_cull::Clusters::for_page(&m);
        let window = mirror_window::boxes(&m);
        let small = world::stream::small_indices(&m);
        drop(m.vertices);
        let (i, index_format) = if small {
            (
                packed_buffer(d, "local indices", w::BufferUsages::INDEX, &m.indices, |&i| i as u16),
                w::IndexFormat::Uint16,
            )
        } else {
            (
                array(d, "indices", &m.indices, w::BufferUsages::INDEX),
                w::IndexFormat::Uint32,
            )
        };
        Self {
            flat: None,
            v,
            i,
            index_format,
            walls,
            above_water,
            window,
            facade,
            pure35,
            stems,
            tree_chunks,
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,

            tiles: m.tiles,
            scenery: m.scenery,
            clusters,
        }
    }
    fn bind(&self, p: &mut w::RenderPass) {
        p.set_vertex_buffer(0, self.v.slice(..));
        p.set_index_buffer(self.i.slice(..), self.index_format);
    }
    fn draw(&self, p: &mut w::RenderPass, ix: Range<u32>) {
        self.bind(p);
        if !ix.is_empty() {
            p.draw_indexed(ix, 0, 0..1);
        }
    }
}
// A world build publishes every supported vehicle together. A switch only
// selects an immutable entry, even when an earlier frame is still in flight.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Model {
    Map,
    Quad,
    Jet { arc49: bool },
}
impl Model {
    fn available(map: bool) -> &'static [Self] {
        if map {
            &[Self::Map]
        } else {
            &[
                Self::Jet { arc49: false },
                Self::Quad,
            ]
        }
    }

    fn for_frame(session: Option<&Session>, sample: &Sample) -> Self {
        match session {
            None => Self::Map,
            Some(s) if s.is_quad() => Self::Quad,
            Some(s) => {
                debug_assert_eq!(s.is_arc49(), sample.arc49);
                Self::Jet {
                    arc49: sample.arc49,
                }
            }
        }
    }

    fn arc49(self) -> bool {
        self == Self::Jet { arc49: true }
    }

    fn camera(self, requested: u8) -> u8 {
        // A fixed-wing cockpit request can survive a switch for one frame.
        if self == Self::Quad && requested == 7 {
            0
        } else {
            requested
        }
    }
}

struct Jet {
    plane: Geometry,
    medium: Geometry,
    outfit: Geometry,
    deck: Geometry,
}
struct Vehicle {
    model: Model,
    jet: Option<Jet>,
    proxy: Geometry,
    group: w::BindGroup,
    mirror_frame: w::BindGroup,
}

// Terrain, lighting and the reflection grid are shared. Binding 7 contains
// the same static scene prefix plus the selected vehicle's local trees.
struct SceneBindings {
    base: w::BindGroupLayout,
    map: w::TextureView,
    sampler: w::Sampler,
    height: w::TextureView,
    letters: w::TextureView,
    grove: w::TextureView,
    ridge_mask: w::TextureView,
    twilight: w::TextureView,
}
impl SceneBindings {
    fn group(
        &self,
        d: &w::Device,
        frame: &w::Buffer,
        blocks: &w::Buffer,
        crowns: &w::Buffer,
        flight_bvh: &w::Buffer,
    ) -> w::BindGroup {
        use w::BindingResource::{Sampler, TextureView};
        bind(
            d,
            &self.base,
            &[
                frame.as_entire_binding(),
                TextureView(&self.map),
                Sampler(&self.sampler),
                TextureView(&self.height),
                TextureView(&self.letters),
                TextureView(&self.grove),
                blocks.as_entire_binding(),
                flight_bvh.as_entire_binding(),
                crowns.as_entire_binding(),
                TextureView(&self.ridge_mask),
                TextureView(&self.twilight),
            ],
        )
    }
}
pub struct Renderer {
    pub(crate) post: crate::post::Post,
    #[cfg(all(target_os = "ios", target_abi = "sim"))]
    pub(crate) world_triangles: std::cell::Cell<u64>,
    dim: [u32; 2],
    samples: u32,
    msaa: Option<w::TextureView>,
    depth: w::TextureView,
    street: u32,
    avenues: Option<w::Buffer>,
    #[cfg(test)]
    test_map_raster: bool,
    crown_cache: crowns::Cache,
    crowns: w::Buffer,
    shadow: w::TextureView,
    district: w::TextureView,
    vessel_depth: w::TextureView,
    vessel_pipe: w::RenderPipeline,
    vessels: Vec<world::vessels::Vessel>,
    solar_pipe: w::RenderPipeline,
    shadow_cell: std::cell::Cell<Option<(i32, i32, TimeOfDay)>>,
    #[cfg(debug_assertions)]
    omit_twilight: bool,
    weather: w::TextureView,
    shadow_layout: w::BindGroupLayout,
    compare: w::Sampler,
    clouds: w::RenderPipeline,
    uniforms: w::Buffer,
    instances: w::Buffer,
    coast: std::cell::RefCell<surf::Coast>,
    eddies: w::Buffer,
    eddy_pipe: w::RenderPipeline,
    mist_pipe: w::RenderPipeline,
    land: Geometry,
    sea_cut: Option<d02::SeaCut>,
    sea_paint: Option<d02_paint::Paint>,
    sea_diag: Option<d02_diag::Diag>,
    places: Vec<Geometry>,
    flats: flat259::State,
    wall_cull: wall_cull::Control,
    terrain: std::cell::RefCell<stream::Stream>,
    vehicles: Vec<Vehicle>,
    canopy: w::RenderPipeline,
    rotor: Option<w::RenderPipeline>,
    deck_pipe: w::RenderPipeline,
    glass_pipe: w::RenderPipeline,
    windscreen: w::RenderPipeline,
    grid: w::Buffer,
    water: Vec<world::water::Patch>,
    mirror: w::TextureView,
    mirror_depth: w::TextureView,
    mirror_buf: w::Buffer,
    mirror_layout: w::BindGroupLayout,
    mirror_group: w::BindGroup,
    reflected: [w::RenderPipeline; 2],
    shadow_group: w::BindGroup,
    sky_pipe: w::RenderPipeline,
    air_pipe: w::RenderPipeline,
    land_pipe: w::RenderPipeline,
    city: [CityPipelines; 2],
    city_pure35: Option<MixedPure35Pipelines>,
    city_cull: city_cull::Control,
    ridge_pipe: w::RenderPipeline,
    mirror_ridge: MirrorPipelines,
    mirror_window: Option<mirror_window::Filter>,
    trees: w::RenderPipeline,
    tree_cull: tree_cull::Control,
    sea_pipe: w::RenderPipeline,
    shade_pipe: w::RenderPipeline,
    plume_pipe: w::RenderPipeline,
    crest_pipe: w::RenderPipeline,
    spray_pipe: w::RenderPipeline,
    traffic: Option<traffic::Traffic>,
    beacons: w::Buffer,
    beacon_pipe: w::RenderPipeline,
}
pub use crate::period::TimeOfDay;
#[test]
fn daylight_cycle_reaches_an_unlit_night_and_resets() {
    let dusk = TimeOfDay::Day.next();
    assert_eq!(dusk, TimeOfDay::Dusk);
    let sunset = dusk.next();
    assert_eq!(sunset, TimeOfDay::Sunset);
    assert!(sunset.sun().y < 0. && dusk.direct_sun() && !sunset.direct_sun());
    assert!(!sunset.bake().needs(false) && !sunset.bake().needs(true));
    assert_eq!(sunset.next().look().intensity, 0.);
    assert_eq!(sunset.next().next(), TimeOfDay::Day);
}

#[derive(Clone, Copy)]
pub struct Settings {
    pub camera: u8,
    pub panel: crate::panel::Panel,
    pub orbit: f32,
    pub look: f32,
    pub time_of_day: TimeOfDay,
    pub fx: bool,
    pub economy: bool,
    pub map_fov: f32,
    pub tracked: Option<(sky_view::Eye, Mat4)>,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            camera: 0,
            panel: Default::default(),
            orbit: 0.,
            look: 0.,
            time_of_day: TimeOfDay::Dusk,
            fx: true,
            economy: false,
            map_fov: 60f32.to_radians(),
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
    rect_map(gpu, [size, size], format, data)
}
fn rect_map(gpu: &Gpu, [width, height]: [u32; 2], format: w::TextureFormat, data: &[u8]) -> w::TextureView {
    #[cfg(all(test, target_os="macos",not(feature="survey143")))]
    audit259::upload(&format!("{width}x{height} {format:?}"), data);
    view(&gpu.device.create_texture_with_data(
        &gpu.queue,
        &w::TextureDescriptor {
            label: Some("terrain and noise"),
            size: w::Extent3d {
                width,
                height,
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
    vessel_depth: &w::TextureView,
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
            TextureView(vessel_depth),
        ],
    );
    (weather, group)
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum TwilightPolicy {
    PublicApi,
    DevFlight(TimeOfDay),
}
impl TwilightPolicy {
    fn omit_twilight(self) -> bool {
        matches!(self, Self::DevFlight(TimeOfDay::Day | TimeOfDay::Dusk))
    }
}
/// Dedicated single-period Dev flight wrapper: omits the 18 MiB `twilight_map` on
/// Day/Dusk and pins every `draw` to its construction period (zero per-frame check).
#[doc(hidden)]
pub struct FlightRenderer {
    renderer: Renderer,
    period: TimeOfDay,
}
impl FlightRenderer {
    pub fn new(gpu: &Gpu, size: [u32; 2], samples: u32, period: TimeOfDay, drone: bool) -> Self {
        Self {
            renderer: Renderer::for_single_period_flight(gpu, size, samples, period, drone),
            period,
        }
    }
    fn pin_settings(period: TimeOfDay, mut settings: Settings) -> Settings {
        settings.time_of_day = period;
        settings
    }
    pub fn resize(&mut self, gpu: &Gpu, size: [u32; 2]) {
        self.renderer.resize(gpu, size);
    }
    pub fn prime_view(&self, gpu: &Gpu, session: &Session, camera: u8) {
        self.renderer.prime_view(gpu, session, camera);
    }
    pub fn stats(&self) -> String {
        self.renderer.stats()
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
        self.renderer.draw(
            gpu,
            encoder,
            output,
            session,
            Self::pin_settings(self.period, settings),
            overlay,
        );
    }
}
impl Renderer {
    pub fn new(gpu: &Gpu, size: [u32; 2], samples: u32) -> Self {
        Self::build(gpu, size, samples, world::lighting::Bake::Survey, false,None)
    }
    pub fn for_period(gpu: &Gpu, size: [u32; 2], samples: u32, period: TimeOfDay) -> Self {
        Self::for_vehicle(gpu, size, samples, period, false)
    }
    /// Keep the host's initial vehicle hint for compatibility. The session
    /// selects the active vehicle on every draw, including after a reload.
    pub fn for_vehicle(gpu: &Gpu, size: [u32; 2], samples: u32, period: TimeOfDay, drone: bool) -> Self {
        Self::build(gpu, size, samples, period.bake(), drone,None)
    }
    pub(crate) fn for_single_period_flight(
        gpu: &Gpu,
        size: [u32; 2],
        samples: u32,
        period: TimeOfDay,
        drone: bool,
    ) -> Self {
        Self::build_with(gpu, size, samples, period.bake(), drone, None, TwilightPolicy::DevFlight(period))
    }
    pub(crate) fn atlas(gpu:&Gpu,size:[u32;2],period:TimeOfDay)->Self{
        Self::build(gpu,size,1,period.bake(),false,Some(127))
    }
    fn build(gpu: &Gpu, size: [u32; 2], samples: u32, bake: world::lighting::Bake, drone: bool, atlas:Option<u8>) -> Self {
        Self::build_with(gpu, size, samples, bake, drone, atlas, TwilightPolicy::PublicApi)
    }
    fn build_with(gpu: &Gpu, size: [u32; 2], samples: u32, bake: world::lighting::Bake, _drone: bool, atlas:Option<u8>, twilight_policy: TwilightPolicy) -> Self {
        let night_only = bake == world::lighting::Bake::Night;
        let d = &gpu.device;
        let scene=a07g::wrap(scene_source());
        let sea_rays=a04b::mode();
        let scene=if sea_rays==a04b::Mode::Off { scene } else { a04b::variant(&scene,sea_rays).into() };
        #[cfg(all(test, target_os="macos",not(feature="survey143")))]
        audit259::shader("shader", &scene);
        #[cfg(test)]
        if let Some(out)=std::env::var_os("S259_OUT") {
            std::fs::write(std::path::PathBuf::from(out).join(format!("active-{bake:?}.wgsl")),scene.as_bytes()).unwrap();
        }
        let geo_arm = geo::from_env();
        let geo_text = std::cell::RefCell::new(String::new());
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("Arc daylight"),
            source: w::ShaderSource::Wgsl(geo::tap(&geo_text, scene.clone())),
        });
        // The night renderer, shared with twilight, keeps the scene module.
        let city_pages = (!night_only).then(|| {
            let pages_source=pages::source(&scene);
            #[cfg(all(test, target_os="macos",not(feature="survey143")))]
            audit259::shader("pages", &pages_source);
            #[cfg(test)]
            if let Some(out)=std::env::var_os("S259_OUT") {
                std::fs::write(std::path::PathBuf::from(out).join(format!("pages-{bake:?}.wgsl")),pages_source.as_bytes()).unwrap();
            }
            d.create_shader_module(w::ShaderModuleDescriptor {
                label: Some("City pages"),
                source: w::ShaderSource::Wgsl(geo::tap(&geo_text, pages_source.into())),
            })
        });
        let geo_module = geo_arm.map(|arm| {
            assert_eq!(samples, 1, "B01 geo: single sample only");
            d.create_shader_module(w::ShaderModuleDescriptor {
                label: Some("B01 geo"),
                source: w::ShaderSource::Wgsl(arm.module(&geo_text.borrow()).into()),
            })
        });
        let (msaa, depth) = targets(gpu, size, samples);
        let shadow = view(&attachment(
            d,
            [if night_only { 1 } else { 512 }; 2],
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
            &[[0f32; 12]; 302 + surf::LIMIT],
            w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
        );
        // Both modes use the fused districts. Aircraft and traffic remain flight-only.
        #[cfg(feature = "survey143")]
        let districts = atlas;
        #[cfg(not(feature = "survey143"))]
        let districts = Some(127);
        let mut city = world::map_settlements(true,bake,districts);
        let mut places = Vec::new();
        let flats = flat259::State::new(atlas.is_none());
        #[cfg(not(feature = "survey143"))]
        if districts.is_some() {
            world::kovik::districts(&mut city, |page| {
                // The base mesh becomes number 0 below.
                let id = places.len() as u32 + 1;
                places.push(Geometry::district(d, page, &flats, id))
            });
        }
        let lights = std::mem::take(&mut city.lights);
        let scene_trees = flight_rays::SceneTrees::new(&city);
        let (mut terrain, heights) = world::terrain_for(bake);
        let sea_cut = d02::SeaCut::from_env(&mut terrain, scene_source);
        let paint_level = sea_cut.as_ref().map_or(d02::LEVEL, |c| c.level);
        let sea_lists = d02_paint::Lists::from_env(&terrain, paint_level);
        let sea_probe = d02_diag::Probe::from_env(&terrain);
        // Freeze both visibility data and height texture from these same posts.
        let ridge_mask = {
            let mut data = world::lighting::horizon::build(heights, bake);
            let side = if data.len() == 1 {1} else {world::NODES as u32};
            let rows = c05::append(&mut data, side);
            rect_map(gpu, [side, rows], w::TextureFormat::Rgba8Unorm, bytemuck::cast_slice(&data))
        };
        let mirror_window = if bake != TimeOfDay::Dusk.bake() || atlas.is_some() ||
             !scene.contains("let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));") ||
             scene.matches("textureSampleLevel(reflected,").count()!=SCENE.matches("textureSampleLevel(reflected,").count() {
            None
        } else {
            mirror_window::Filter::from_env(heights, &scene, samples)
        };
        let land = Geometry::upload(d, terrain);
        let vessels = city.vessels.clone();
        let switches = city_switches::Switches::from_env();
        let city_grid = switches.grid(city.reflection_grid(), scene_base);
        let tree_cull = tree_cull::Control::new(d, &city.street_trees, &scene);
        let (blocks,street,avenues,base)=Self::upload_city(d,city,city_grid.upload());
        places.insert(0, base);
        let (indices, patches) = world::water::grid();
        let grid = array(d, "water rings", &indices, w::BufferUsages::INDEX);
        let lake_arms = switches.lake;
        let height = if lake_arms.any() {
            let data = lake_arms.heights(heights, city_grid.headers());
            let size = [world::NODES as u32, (data.len() / world::NODES) as u32];
            rect_map(gpu, size, w::TextureFormat::R32Float, bytemuck::cast_slice(&data))
        } else {
            bytes_map(
                gpu,
                world::NODES as u32,
                w::TextureFormat::R32Float,
                bytemuck::cast_slice(heights),
            )
        };
        drop(city_grid);
        let seed = crate::vapour::seed();
        let letters = crate::hud::instrument_font(gpu);
        let grove = bytes_map(
            gpu,
            1024,
            w::TextureFormat::Rgba8Unorm,
            include_bytes!("../assets/grove.rgba8"),
        );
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
        let crowns = d.create_buffer(&w::BufferDescriptor {
            label: Some("Sun ray crown index"),
            size: if night_only { 16 } else { (crowns::WORDS * 16) as u64 },
            usage: w::BufferUsages::STORAGE | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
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
                tex(w::TextureSampleType::Float { filterable: true }),
                w::BindingType::Buffer {
                    ty: w::BufferBindingType::Storage { read_only: true },
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                w::BindingType::Buffer {
                    ty: w::BufferBindingType::Storage { read_only: true },
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                w::BindingType::Buffer {
                    ty: w::BufferBindingType::Storage { read_only: true },
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                tex(w::TextureSampleType::Float { filterable: true }),
                tex(w::TextureSampleType::Float { filterable: true }),
            ],
        );
        let omit_twilight = twilight_policy.omit_twilight();
        let twilight = if omit_twilight {
            bytes_map(gpu, 1, w::TextureFormat::Rg8Unorm, &[0; 2])
        } else {
            bytes_map(
                gpu,
                world::lighting::CLOUD_SIDE,
                w::TextureFormat::Rg8Unorm,
                world::lighting::CLOUDS,
            )
        };
        let shared = SceneBindings {
            base,
            map,
            sampler,
            height,
            letters,
            grove,
            ridge_mask,
            twilight,
        };
        let base = &shared.base;
        let mirror_buf = array(
            d,
            "reflection frame",
            &[Uniforms::zeroed()],
            w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
        );
        let vehicles = Model::available(atlas.is_some())
            .iter()
            .map(|&model| {
                let (jet, proxy) = match model {
                    Model::Map => (None, Mesh::default()),
                    // The quad shares one mesh across the exterior and proxy passes.
                    Model::Quad => (None, world::quad::model()),
                    Model::Jet { arc49 } => {
                        let details = world::outfit_for(arc49);
                        let proxy = world::aircraft_proxy_for(&details, arc49);
                        let jet = Jet {
                            plane: Geometry::upload(d, world::aircraft_for(arc49)),
                            medium: Geometry::upload(d, world::medium_aircraft_for(arc49)),
                            outfit: Geometry::upload(d, details),
                            deck: Geometry::upload(d, world::flight_deck_for(arc49)),
                        };
                        (Some(jet), proxy)
                    }
                };
                let flight_bvh = array(
                    d,
                    "Aircraft reflection trees",
                    &scene_trees.with_vehicle(model, &proxy),
                    w::BufferUsages::STORAGE,
                );
                let group = |frame| shared.group(d, frame, &blocks, &crowns, &flight_bvh);
                Vehicle {
                    model,
                    jet,
                    proxy: Geometry::upload(d, proxy),
                    group: group(&uniforms),
                    mirror_frame: group(&mirror_buf),
                }
            })
            .collect();
        drop(scene_trees);
        let mirror_layout =
            group_layout(d, &[tex(w::TextureSampleType::Float { filterable: true })]);
        let (mirror, mirror_depth, mirror_group) = mirrored(gpu, size, &mirror_layout);
        let district = view(&attachment(
            d,
            [if night_only { 1 } else { 4096 }; 2],
            DEPTH,
            1,
            w::TextureUsages::TEXTURE_BINDING,
        ));
        let vessel_depth = view(&attachment(
            d,
            [if night_only {1} else {world::vessels::side(vessels.len())};2],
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
                tex(w::TextureSampleType::Depth),
            ],
        );
        let (weather, shadow_group) = weather_target(d, size, &sh, &shadow, &compare, &district, &vessel_depth);
        let general = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[base, &sh],
            push_constant_ranges: &[],
        });
        let light = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&base],
            push_constant_ranges: &[],
        });
        let water = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[base, &sh, &mirror_layout],
            push_constant_ranges: &[],
        });
        let packed = [w::VertexBufferLayout {
            array_stride: std::mem::size_of::<Vertex>() as u64,
            step_mode: w::VertexStepMode::Vertex,
            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Float32x4,3=>Float32],
        }];
        let survey = [w::VertexBufferLayout {
            array_stride: SURVEY_STRIDE,
            step_mode: w::VertexStepMode::Vertex,
            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Sint8x4,2=>Float32,3=>Sint16x2,4=>Float32],
        }];
        let facade = [w::VertexBufferLayout {
            array_stride: FACADE_STRIDE,
            step_mode: w::VertexStepMode::Vertex,
            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Sint8x4,2=>Float32,3=>Sint16x2],
        }];
        let stems = [w::VertexBufferLayout {
            step_mode: w::VertexStepMode::Instance,
            ..packed[0].clone()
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
                let shade = fs.is_empty() || fs == "solar_depth";
                let sky_volume = fs == "cloud_fs";
                let targets = [Some(w::ColorTargetState {
                    format: if sky_volume {
                        w::TextureFormat::Rgba16Float
                    } else {
                        gpu.format
                    },
                    blend: if fs == "plume_fs" {
                        Some(w::BlendState {
                            color: w::BlendComponent {
                                src_factor: w::BlendFactor::One,
                                dst_factor: w::BlendFactor::One,
                                operation: w::BlendOperation::Add,
                            },
                            alpha: w::BlendComponent::OVER,
                        })
                    } else if fs == "glass_fs" || fs == "windscreen_fs" {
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
                    fragment: (!fs.is_empty()).then_some(w::FragmentState {
                        module: match &city_pages {
                            _ if fs.starts_with(geo::PREFIX) => geo_module.as_ref().unwrap(),
                            Some(module) if pages::ENTRIES.contains(&fs) => module,
                            _ => &shader,
                        },
                        entry_point: Some(fs),
                        targets: if shade { &[] } else { &targets },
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
                        depth_write_enabled: shade || (!alpha && vs != "sky_vs"),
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
        let pipe = |vs: &str, fs: &str, buffers: &[w::VertexBufferLayout], alpha: bool| {
            make(vs, fs, buffers, alpha, samples)
        };
        // Reflections always have one sample, even with a 4x main target.
        let mirrors = |vs: &str, fs: &str, clipped: &str, layout: &[w::VertexBufferLayout], main: &w::RenderPipeline| {
            MirrorPipelines {
                opaque: if samples == 1 { main.clone() } else { make(vs, fs, layout, false, 1) },
                clipped: make(vs, clipped, layout, false, 1),
            }
        };
        let city_pipes = |vs: &str, depth_vs: &str, layout: &[w::VertexBufferLayout]| {
            let [plain, clipped] = if vs == "facade_vs" && !night_only {
                pages::ENTRIES
            } else {
                ["land_fs", "mirror_land_fs"]
            };
            let main = pipe(vs, plain, layout, false);
            let geo_main = geo_arm.map(|arm| pipe(vs, arm.entry(vs, plain), layout, false));
            CityPipelines {
                mirror: mirrors(vs, plain, clipped, layout, geo::mirror(geo_arm, &geo_main, &main)),
                depth: pipe(depth_vs, "", layout, false),
                main: geo_main.unwrap_or(main),
            }
        };
        let has_mixed_pure35 = !night_only
            && places
                .iter()
                .any(|p| !p.facade && p.pure35.iter().any(|&v| v));
        // Construct the independent, expensive terrain and water pipelines
        // concurrently on first open. Leave the frame loop single-threaded.
        let (clouds, reflected, land_pipe, city_pipelines, city_pure35, deck_pipe, sea_pipe) =
            std::thread::scope(|scope| {
                let land = scope.spawn(|| pipe("land_vs", "land_fs", &packed, false));
                let town = scope.spawn(|| city_pipes("settlement_vs", "district_vs", &survey));
                let facades = scope.spawn(|| city_pipes("facade_vs", "facade_depth_vs", &facade));
                let mixed_pure35 = scope.spawn(|| {
                    has_mixed_pure35.then(|| {
                        let [plain, clipped] = pages::ENTRIES;
                        let main = pipe("settlement_vs", plain, &survey, false);
                        let geo_main = geo_arm.map(|arm| pipe("settlement_vs", arm.entry("settlement_vs", plain), &survey, false));
                        MixedPure35Pipelines {
                            mirror: mirrors("settlement_vs", plain, clipped, &survey, geo::mirror(geo_arm, &geo_main, &main)),
                            main: geo_main.unwrap_or(main),
                        }
                    })
                });
                let water = scope.spawn(|| {
                    (
                        pipe("deck_vs", "deck_fs", &packed, false),
                        pipe("sea_vs", "sea_fs", &[], false),
                    )
                });
                let clouds = make("sky_vs", "cloud_fs", &[], false, 1);
                let reflected = [
                    make("air_vs", "air_fs", &packed, false, 1),
                    make("sky_vs", "sky_fs", &[], false, 1),
                ];
                let (deck, sea) = water.join().unwrap();
                (
                    clouds,
                    reflected,
                    land.join().unwrap(),
                    [town.join().unwrap(), facades.join().unwrap()],
                    mixed_pure35.join().unwrap(),
                    deck,
                    sea,
                )
            });
        let canopy = pipe("air_vs", "canopy_fs", &packed, true);
        let rotor = atlas.is_none().then(|| pipe("air_vs", "rotor_fs", &packed, true));
        let glass_pipe = pipe("glass_vs", "glass_fs", &[], true);
        let windscreen = pipe("windscreen_vs", "windscreen_fs", &[], true);
        // The reflection and primary views use the same target format,
        // vertex layouts and depth state. Only MSAA requires distinct PSOs.
        let (air_pipe, sky_pipe) = if samples == 1 {
            (reflected[0].clone(), reflected[1].clone())
        } else {
            (
                pipe("air_vs", "air_fs", &packed, false),
                pipe("sky_vs", "sky_fs", &[], false),
            )
        };
        let ridge_pipe = pipe("ridge_vs", "ridge_fs", &survey, false);
        let mirror_ridge = mirrors("ridge_vs", "ridge_fs", "mirror_ridge_fs", &survey, &ridge_pipe);
        let sea_paint = sea_lists.map(|l| l.finish(d, &shader, &general, &survey, gpu.format, samples));
        let sea_diag = sea_probe.map(|l| l.finish(d, &shader, &general, &survey, &packed, size));
        let shade_pipe = pipe("shadow_vs", "", &packed, false);
        let spray_pipe = pipe("spray_vs", "spray_fs", &trail, true);
        let crest_pipe = pipe("crest_vs", "crest_fs", &strips, true);
        let plume_pipe = pipe("plume_vs", "plume_fs", &[], true);
        Self {
            post: crate::post::Post::new(gpu, size),
                    #[cfg(all(target_os = "ios", target_abi = "sim"))]
            world_triangles: std::cell::Cell::new(0),
            mirror,
            mirror_depth,
            mirror_buf,
            mirror_layout,
            mirror_group,
            reflected,
            dim: size,
            samples,
            msaa,
            depth,
            shadow,
            crowns,
            street,
            avenues,
            #[cfg(test)]
            test_map_raster: false,
            crown_cache: crowns::Cache::new(),
            weather,
            compare,
            shadow_layout: sh,
            clouds,
            uniforms,
            instances,
            coast: Default::default(),
            eddies: d.create_buffer(&w::BufferDescriptor {
                label: Some("Historical wing trails"),
                size: (crate::vapour::CAP * 48) as u64,
                usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            eddy_pipe: pipe("eddy_vs", "eddy_fs", &trail, true),
            mist_pipe: pipe("sky_vs", "mist_fs", &[], true),
            land,
            sea_cut,
            sea_paint,
            sea_diag,
            places,
            flats,
            wall_cull: wall_cull::Control::new(),
            terrain: std::cell::RefCell::new(stream::open(d,bake,districts,stream::Helpers::from_env())),
            vehicles,
            canopy,
            rotor,
            deck_pipe,
            glass_pipe,
            windscreen,
            grid,
            water: patches,
            shadow_group,
            sky_pipe,
            air_pipe,
            land_pipe,
            city: city_pipelines,
            city_pure35,
            city_cull: city_cull::Control::new(),
            ridge_pipe,
            mirror_ridge,
            mirror_window,
            trees: pipe("grove_vs", "tree_fs", &stems, false),
            tree_cull,
            sea_pipe,
            shade_pipe,
            district,
            vessel_depth,
            vessel_pipe: pipe("vessel_vs", "", &survey, false),
            vessels,
            shadow_cell: std::cell::Cell::new(None),
            #[cfg(debug_assertions)]
            omit_twilight,
            solar_pipe: pipe("sky_vs", "solar_depth", &[], false),
            plume_pipe,
            crest_pipe,
            spray_pipe,
            traffic: atlas.is_none().then(|| traffic::Traffic::new(districts,
                d,
                pipe(
                    "traffic_vs",
                    "traffic_fs",
                    &[
                        w::VertexBufferLayout {
                            array_stride: 40,
                            step_mode: w::VertexStepMode::Vertex,
                            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Float32x4],
                        },
                        w::VertexBufferLayout {
                            array_stride: 44,
                            step_mode: w::VertexStepMode::Instance,
                            attributes: &w::vertex_attr_array![3=>Float32x3,4=>Float32x4,5=>Float32x3],
                        },
                    ],
                    false,
                ),
                pipe(
                    "headlights_vs",
                    "headlights_fs",
                    &[w::VertexBufferLayout {
                        array_stride: 44,
                        step_mode: w::VertexStepMode::Instance,
                        attributes: &w::vertex_attr_array![0=>Float32x3,1=>Float32x4,2=>Float32x3,3=>Float32],
                    }],
                    true,
                ),
            )),
            beacons: array(
                d,
                "Rooftop lamp centres",
                if districts.is_some(){bytemuck::cast_slice(&lights)}else{world::beacon_data()},
                w::BufferUsages::VERTEX,
            ),
            beacon_pipe: pipe(
                "obstruction_vs",
                "obstruction_fs",
                &[w::VertexBufferLayout {
                    array_stride: 16,
                    step_mode: w::VertexStepMode::Instance,
                    attributes: &w::vertex_attr_array![0=>Float32x4],
                }],
                true,
            ),
        }
    }
    fn upload_city(d:&w::Device,city:Mesh,grid:&[[f32;4]])->(w::Buffer,u32,Option<w::Buffer>,Geometry){
        let blocks = array(
            d,
            "City reflection grid",
            grid,
            w::BufferUsages::STORAGE,
        );
        let street = u32::try_from(city.street_trees.len()).unwrap();
        let avenues = (street > 0).then(|| {
            array(
                d,
                "Street canopies",
                &city.street_trees,
                w::BufferUsages::VERTEX,
            )
        });
        (blocks,street,avenues,Geometry::upload(d, city))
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
            &self.vessel_depth,
        );
        self.dim = size;
        (self.mirror, self.mirror_depth, self.mirror_group) =
            mirrored(gpu, size, &self.mirror_layout);
        (self.msaa, self.depth) = targets(gpu, size, self.samples);
    }
    fn camera_frame(s: &Sample, settings: Settings, aspect: f32) -> (Vec3, Mat4) {
        if settings.camera == 7 {
            let base = sky_view::Eye::desktop(aspect);
            let manual = settings.head();
            // A runtime pose replaces mouse rotation. Never add camera sway
            // or advance flight for the second eye.
            settings
                .tracked
                .and_then(|(lens, pose)| lens.compose_for(s.q, pose, s.arc49))
                .unwrap_or_else(|| base.compose_for(s.q, manual, s.arc49).unwrap())
        } else {
            s.camera_at(settings.camera, settings.orbit, settings.look, aspect)
        }
    }

    pub fn prime(&self, gpu: &Gpu, session: &Session) {
        self.prime_view(gpu, session, 0);
    }
    pub fn prime_view(&self, gpu: &Gpu, session: &Session, camera: u8) {
        let s = session.sample();
        let eye = if camera >= 8 {
            s.camera(camera, 0., 1.).0
        } else {
            Vec3::ZERO
        };
        let (focus, velocity) = s.streaming_focus(camera, eye);
        self.terrain
            .borrow_mut()
            .advance(&gpu.device, &self.land.tiles, focus, velocity, true);
    }
    pub(crate) fn map_pending(&self) -> bool {
        self.terrain.borrow().pending()
    }

    // While the camera rests, service tile completions without a full render pass.
    pub(crate) fn pump_map(&self, gpu: &Gpu, position: Vec3) -> bool {
        let mut stream = self.terrain.borrow_mut();
        stream.advance(&gpu.device, &self.land.tiles, position, Vec3::ZERO, false);
        stream.pending()
    }

    pub fn stats(&self) -> String {
        self.terrain.borrow().stats() + &self.city_cull.report() + &self.wall_cull.report()
    }
    #[cfg(test)]
    #[allow(dead_code)]
    fn wall_cull(&self) -> &wall_cull::Control {
        &self.wall_cull
    }
    #[cfg(test)]
    #[allow(dead_code)]
    pub(crate) fn city_cull(&self) -> &city_cull::Control {
        &self.city_cull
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
        self.draw_scene(gpu,encoder,targets,Some(session),session.sample(),settings,overlay);
    }
    pub(crate) fn draw_map(&self,gpu:&Gpu,encoder:&mut w::CommandEncoder,output:&w::TextureView,pose:Sample,settings:Settings,pick_depth:Option<&w::TextureView>) {
        self.draw_scene(gpu,encoder,(output,pick_depth,true),None,pose,settings,None);
    }
    #[allow(clippy::too_many_arguments)]
    fn draw_scene(&self,gpu:&Gpu,encoder:&mut w::CommandEncoder,
        targets:(&w::TextureView,Option<&w::TextureView>,bool),session:Option<&Session>,s:Sample,
        settings:Settings,overlay:Option<(&crate::hud::Hud,u32)>) {
        let (output, spatial_depth, advance_terrain) = targets;
        let target = &self.post.target;

        let model = Model::for_frame(session, &s);
        let vehicle = self
            .vehicles
            .iter()
            .find(|v| v.model == model)
            .expect("map and flight require their respective renderer");
        let proxy = &vehicle.proxy;
        let map = model == Model::Map;
        let quad = model == Model::Quad;
        let settings = Settings {
            camera: model.camera(settings.camera),
            ..settings
        };
        let aspect = self.dim[0] as f32 / self.dim[1] as f32;
        let cabin = !map && settings.camera == 7;
        let (eye,vp)=if session.is_some(){Self::camera_frame(&s,settings,aspect)}else{
            let rotation=glam::Quat::from_rotation_y(-settings.orbit)*glam::Quat::from_rotation_x(settings.look);
            (Vec3::ZERO,Mat4::perspective_infinite_reverse_rh(settings.map_fov,aspect,0.15)*Mat4::from_quat(rotation.conjugate()))
        };
        #[cfg(all(test, target_os="macos",not(feature="survey143")))]
        let (eye,vp) = duo259::override_camera().unwrap_or((eye,vp));
        let preview = map && !settings.fx;
        let rays_requested = session.is_none_or(|v| v.rays);
        #[cfg(test)]
        let rays_requested = rays_requested && !(map && self.test_map_raster);
        let quality = SceneQuality::resolve(settings.economy, preview, rays_requested);
        let rays = quality == SceneQuality::Rays;
        // Build157: the settled map lights the ground exactly like balanced
        // flight (scene rays, no raster district cache). Economy and drag
        // keep the shared raster path, as economy flight does.
        let district_shadows = !rays;
        // Freeze tile residency across a stereo pair and any companion display.
        let (focus, drift) = s.streaming_focus(settings.camera, eye);
        if advance_terrain {
            self.terrain.borrow_mut().advance(&gpu.device, &self.land.tiles, focus, drift, false);
        }
        let terrain = self.terrain.borrow();
        #[cfg(debug_assertions)]
        assert!(
            !self.omit_twilight || settings.time_of_day != TimeOfDay::Sunset,
            "single-period Day/Dusk flight renderer omits twilight_map and cannot draw Sunset"
        );
        let night = settings.time_of_day == TimeOfDay::Night;
        let direct = settings.time_of_day.direct_sun();
        let crown_origin = if !direct || quality == SceneQuality::Economy {
            glam::Vec2::ZERO
        } else {
            self.crown_cache.update(
                &terrain,
                s.p + eye,
                settings.time_of_day,
                &gpu.queue,
                &self.crowns,
            )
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
        let visibility = session.map_or(0.,Session::visibility_m);
        let cutoff = if visibility > 0. {
            visibility * 1.35
        } else {
            f32::INFINITY
        };
        let mut sea_shot = self.sea_diag.as_ref().and_then(|d| d.begin());
        let cutoff = self.sea_diag.as_ref().map_or(cutoff, |d| d.cutoff(cutoff));
        let in_view = |sides: &[glam::Vec4; 4], tile: &Tile| {
            let center = (tile.center - s.p).extend(1.);
            (tile.center - s.p - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides.iter().all(|plane| plane.dot(center) >= -tile.radius)
        };
        let near_enough = |t: &Tile, ratio: f32| {
            (t.center - s.p - eye).length_squared() <= (t.reach * ratio + t.radius).powi(2)
        };
        let main_planes = planes(vp);
        // The normal non-RT fallback draws a second scene out to 1.9 km.
        // Economy uses the analytic water shading without a mirror pass.
        let mirror_mix = quality.mirror(settings.time_of_day, s.p.y + eye.y);
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        let mirror_mix = if std::env::args().any(|a| a == "--profile-simulator")
            && std::env::args().any(|a| a == "--skip-mirror")
        {
            0.
        } else {
            mirror_mix
        };
        let empty=sky_sim::Frame{tick:0,side_g:0.,state:[0.;76],extra:[0.;20],end:sky_sim::End::Flying};
        let f = session.map_or(&empty,Session::cur);
        let look = settings.time_of_day.look();
        let sun = settings.time_of_day.sun();
        let light = Mat4::orthographic_rh(-12., 12., -12., 12., 0.01, 2250.)
            * Mat4::look_at_rh(sun * 32., Vec3::ZERO, Vec3::Y);
        // Quantise the light-space centre to one texel (2 m). Motion
        // between grid crossings must not resample stationary hangars.
        let light_basis = Mat4::look_to_rh(Vec3::ZERO, -sun, Vec3::Y);
        let cell = (
            ((s.p.x + eye.x) / 192.).round() as i32,
            ((s.p.z + eye.z) / 192.).round() as i32,
            settings.time_of_day,
        );
        // Economy and map drag share the detailed raster shadow cache.
        let changed = self
            .shadow_cell
            .replace((district_shadows && direct).then_some(cell))
            != Some(cell);
        let aim = light_basis.transform_vector3(Vec3::new(
            cell.0 as f32 * 192.,
            35.,
            cell.1 as f32 * 192.,
        ));
        let shift = light_basis.transform_vector3(s.p) - (aim * 0.5).round() * 2. - Vec3::Z * 6000.;
        let district = Mat4::orthographic_rh(-4096., 4096., -4096., 4096., 0.01, 12000.)
            * Mat4::from_translation(shift)
            * light_basis;
        let direction = s.v.normalize_or_zero();
        let mist = if session.is_some() && settings.fx && !cabin && !quad {
            *session.unwrap().mist.back().unwrap()
        } else {
            Default::default()
        };
        let trails = if session.is_some() && settings.fx && !cabin && !quad {
            crate::vapour::segments(session.unwrap(), s)
        } else {
            Vec::new()
        };
        if !trails.is_empty() {
            gpu.queue
                .write_buffer(&self.eddies, 0, bytemuck::cast_slice(&trails));
        }
        let u = Uniforms {
            page: settings.panel.pack(),
            system: [s.wheel[1], f.state[50], s.wheel[2], f.state[54]],
            tanks: f.state[66..70].try_into().unwrap(),
            pulse: [mist.strength, mist.shed, mist.breakup, mist.phase],
            aero: [mist.wing, f.state[18], f.state[19], s.v.y],
            pavement: sky_world::FIELD,
            parallel_field: sky_world::PARALLEL,
            climate: [
                session.map_or(0.,|v|v.weather as f32),
                session.map_or(0.,|v|v.wind()[0]),
                session.map_or(0.,|v|v.wind()[2]),
                f.state[26],
            ],
            atmosphere: [
                visibility,
                look.purple_sky,
                if !direct || quality == SceneQuality::Economy { 0. } else { world::lighting::eclipse(s.p, sun) },
                mirror_mix,
            ],
            optics: [
                // -1: economy, 0: manual RT off, 1: scene rays.
                quality as i8 as f32,
                u8::from(cfg!(target_os = "ios")) as f32,
                session.map_or(0.,|v|v.cloud_drift[0]),
                session.map_or(0.,|v|v.cloud_drift[1]),
            ],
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
            seat: sky_view::seat_for(model.arc49())
                .extend(if cabin { 1. } else { 0. })
                .to_array(),
            vp: vp.to_cols_array(),
            inv: vp.inverse().to_cols_array(),
            body: Mat4::from_quat(s.q).to_cols_array(),
            light: light.to_cols_array(),
            district: district.to_cols_array(),
            eye: eye.extend(s.time).to_array(),
            origin: s.p.extend(0.).to_array(),
            canopy_origin: [crown_origin.x, crown_origin.y, u8::from(map) as f32, look.bits() as f32],
            sun: sun.extend(look.intensity).to_array(),
            controls: s.act,
            flap: [s.flap[0], s.flap[1], s.wheel[0], u8::from(quad) as f32],
            tail: [s.tail[0], s.tail[1], -0.012, 5.52],
            power: visual_power(s.power, f.extra[0] as f32),
            gear: s.visual_gear(session),
            size: [
                self.dim[0] as f32,
                self.dim[1] as f32,
                if session.is_some_and(|v|v.live) { 1. } else { 0. },
                if session.is_some_and(|v| v.live && v.finished()) {
                    2.
                } else if session.is_some_and(|v|v.paused) {
                    1.
                } else {
                    0.
                },
            ],
            direction: direction.extend(0.).to_array(),
        };
        gpu.queue
            .write_buffer(&self.uniforms, 0, bytemuck::bytes_of(&u));
        #[cfg(all(test, target_os="macos",not(feature="survey143")))]
        audit259::frame(&u, &trails, &settings, model);
        let mut history = [[0f32; 12]; 302 + surf::LIMIT];
        let mut count = 0;
        for f in session.into_iter().flat_map(|v| &v.frames) {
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
        let mut spray_count = count;
        if settings.fx && look.coast_spray {
            spray_count += self.coast.borrow_mut().gather(
                s.p + eye,
                s.p,
                sun,
                &mut history[count..count + surf::LIMIT],
            );
        }
        if settings.fx && spray_count > 0 {
            gpu.queue
                .write_buffer(&self.instances, 0, bytemuck::cast_slice(&history[..spray_count]));
        }
        #[cfg(all(test, target_os="macos",not(feature="survey143")))]
        audit259::instances(&history[..if settings.fx { spray_count } else { 0 }], count);
        // Keep projected detail for wide close-ups. Ground observation posts
        // often look entirely away from the sim aircraft. Do not submit
        // its body, glazing or exhaust there. Shadows and reflections retain
        // their own view and the light proxy even when the aircraft is offscreen.
        let air_visible = session.is_some() && !(quad && settings.camera == 0) && main_planes.iter().all(|a| a.w >= -15.);
        let plane = vehicle.jet.as_ref().map_or(proxy, |jet| {
            if eye.length() > 108. || (eye.length() > 37. && self.samples == 1) {
                &jet.medium
            } else {
                &jet.plane
            }
        });
        let end = if s.act[3] > 0.01 {
            plane.len
        } else {
            plane.cut
        };
        let proxy_end = if !quad && s.act[3] > 0.01 {
            proxy.len
        } else {
            proxy.cut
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
            r.set_bind_group(0, &vehicle.group, &[]);
            r.set_pipeline(&self.clouds);
            r.draw(0..3, 0..1);
        }
        let shadow_depth = w::Operations {
            load: w::LoadOp::Clear(1.),
            store: w::StoreOp::Store,
        };
        if direct && !self.vessels.is_empty() {
            let mut pass = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("Moored hulls in sunlight"),
                color_attachments: &[],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: &self.vessel_depth,
                    depth_ops: Some(shadow_depth),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            pass.set_pipeline(&self.vessel_pipe);
            pass.set_bind_group(0, &vehicle.group, &[]);
            self.places[0].bind(&mut pass);
            for (i, boat) in self.vessels.iter().enumerate() {
                let [x, y, w] = world::vessels::tile(i, self.vessels.len());
                pass.set_scissor_rect(x, y, w, w);
                let slot = i as u32;
                pass.draw_indexed(boat.indices.clone(), 0, slot..slot+1);
            }
        }
        for (is_scene, target, pipe) in [
            (false, &self.shadow, &self.shade_pipe),
            (true, &self.district, &self.city[0].depth),
        ] {
            if !direct || (is_scene && (!district_shadows || !changed)) || (!is_scene && map) {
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
            if rays && !is_scene {
                p.set_pipeline(&self.solar_pipe);
                p.set_bind_group(0, &vehicle.group, &[]);
                p.draw(0..3, 0..1);
                continue;
            }
            p.set_pipeline(pipe);
            p.set_bind_group(0, &vehicle.group, &[]);
            if is_scene {
                let light_planes = planes(district);
                for page in &self.places {
                    p.set_pipeline(&self.city[page.facade as usize].depth);
                    page.bind(&mut p);
                    runs(
                        &page.scenery,
                        |t| page.casters.contains(&t.far.start) && light_planes.iter().all(|plane|
                            plane.dot((t.center - s.p).extend(1.)) >= -t.radius),
                        |ix| p.draw_indexed(ix, 0, 0..1),
                    );
                }
            } else {
                if proxy_end > 0 { proxy.draw(&mut p, 0..proxy_end); }
            }
        }
        let mut sea = world::water::visible(
            &self.water, Vec3::new(eye.x, -s.p.y, eye.z), &main_planes, cutoff,
        ).peekable();
        if mirror_mix > 0. && sea.peek().is_some() {
            let reflect = Mat4::from_translation(Vec3::Y * (-2. * s.p.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            let mut rev = u;
            rev.vp = (vp * reflect).to_cols_array();
            rev.inv = (vp * reflect).inverse().to_cols_array();
            rev.eye[1] = -2. * s.p.y - eye.y;
            rev.origin[3] = 1.;
            gpu.queue
                .write_buffer(&self.mirror_buf, 0, bytemuck::bytes_of(&rev));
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
            r.set_bind_group(0, &vehicle.mirror_frame, &[]);
            r.set_bind_group(1, &self.shadow_group, &[]);
            r.set_pipeline(&self.reflected[0]);
            let reflection_planes = planes(vp * reflect);
            let mut window = self.mirror_window.as_ref().map(|f| {
                f.begin(&mirror_window::View {
                    time: settings.time_of_day,
                    rays,
                    map,
                    quad,
                    arc49: model.arc49(),
                    camera: settings.camera,
                    weather: session.map_or(0, |v| v.weather),
                    visibility,
                    vp,
                    local: eye,
                    origin: s.p,
                    reflected: vp * reflect,
                    size: self.dim,
                    cutoff,
                })
            });
            if !rays && reflection_planes.iter().all(|a| a.w >= -15.) {
                if proxy_end > 0 { proxy.draw(&mut r, 0..proxy_end); }
            }
            let flat_view = self.flats.view(
                flat259::Kind::Mirror, rays && !map, vp * reflect, flat259::mirror_size(self.dim), s.p, eye,
            );
            for page in &self.places {
                let pipes = &self.city[page.facade as usize].mirror;
                if self.flats.draw(
                    &mut r, page, flat_view.as_ref(),
                    |t| in_view(&reflection_planes, t) && near_enough(t, 0.18),
                    |dry| if dry { &pipes.opaque } else { &pipes.clipped },
                ).is_some() {
                    continue;
                }
                page.bind(&mut r);
                let pure = if !page.facade {
                    self.city_pure35.as_ref().map(|c| &c.mirror)
                } else {
                    None
                };
                self.city[page.facade as usize].mirror.draw_with(
                    pure,
                    &mut r,
                    &page.scenery,
                    &page.above_water.scenery,
                    &page.pure35,
                    |t| {
                        in_view(&reflection_planes, t)
                            && near_enough(t, 0.18)
                            && !window
                                .as_mut()
                                .is_some_and(|w| w.omits(&page.scenery, &page.window, t))
                    },
                );
            }
            if let Some(window) = window {
                window.finish();
            }
            self.land.bind(&mut r);
            for (tiles, flags) in [
                (&self.land.scenery, &self.land.above_water.scenery),
                (&self.land.tiles, &self.land.above_water.tiles),
            ] {
                self.mirror_ridge.draw(&mut r, tiles, flags, |t| in_view(&reflection_planes, t));
            }
            r.set_pipeline(&self.reflected[1]);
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
        p.set_bind_group(0, &vehicle.group, &[]);
        p.set_bind_group(1, &self.shadow_group, &[]);
        p.set_pipeline(&self.air_pipe);
        if cabin {
            // The internal camera sees the outside airframe beyond the tub.
            let jet = vehicle.jet.as_ref().unwrap();
            let medium = &jet.medium;
            medium.draw(&mut p, 0..medium.glass_start);
            p.set_pipeline(&self.deck_pipe);
            let deck = &jet.deck;
            deck.draw(&mut p, 0..deck.len)
        } else if air_visible && quad {
            if proxy_end > 0 { proxy.draw(&mut p, 0..proxy_end); }
        } else if air_visible {
            plane.draw(&mut p, 0..plane.glass_start);
            if end > plane.cut {
                p.draw_indexed(plane.cut..end, 0, 0..1);
            }
            if let Some(jet) = &vehicle.jet {
                jet.outfit.draw(&mut p, 0..jet.outfit.len);
            }
        }
        // The simulator counts actual indexed submissions, excluding effects,
        // aircraft, billboards, shadow and mirror work.
        let mut submitted = 0u64;
        // Retain every shell, road and nearby detail during navigation. Restore
        // distant glazing and trim on the first settled frame (also for picking).
        // Main image only. The mirror, sun and rays need these walls.
        let mut far_walls = self.wall_cull.begin(vp, self.dim, s.p, eye);
        let detail_range = if preview { (0.42 * (1.0472 / settings.map_fov)).clamp(0.42, 1.) } else { 1. };
        // Main image only. The mirror, shadow maps and rays keep every building.
        let mut city = self.city_cull.begin(vp, &main_planes, s.p, eye);
        let flat_view = self.flats.view(flat259::Kind::Main, rays && !map, vp, self.dim, s.p, eye);
        for page in &self.places {
            if let Some(n) = self.flats.draw(
                &mut p, page, flat_view.as_ref(),
                |t| in_view(&main_planes, t) && near_enough(t, detail_range),
                |_| &self.city[page.facade as usize].main,
            ) {
                submitted += n;
                continue;
            }
            p.set_pipeline(&self.city[page.facade as usize].main);
            page.bind(&mut p);
            if let Some(pure) = if !page.facade {
                self.city_pure35.as_ref()
            } else {
                None
            } {
                let mut bound_pure = false;
                mixsets::runs(
                    &page.scenery,
                    &page.pure35,
                    |t| in_view(&main_planes, t) && near_enough(t, detail_range),
                    |is_pure, ix| {
                        if is_pure != bound_pure {
                            p.set_pipeline(if is_pure {
                                &pure.main
                            } else {
                                &self.city[0].main
                            });
                            bound_pure = is_pure;
                        }
                        city.draw(&page.clusters, ix, |ix| {
                            submitted += ix.len() as u64;
                            p.draw_indexed(ix, 0, 0..1)
                        })
                    },
                );
            } else {
                runs(
                    &page.scenery,
                    |t| in_view(&main_planes, t) && near_enough(t, detail_range),
                    |ix| {
                        city.draw(&page.clusters, ix, |ix| {
                            far_walls.draw(&page.walls, ix, |ix| {
                                submitted += ix.len() as u64;
                                p.draw_indexed(ix, 0, 0..1)
                            })
                        })
                    },
                );
            }
        }
        self.city_cull.finish(city);
        self.wall_cull.finish(far_walls);

        if let Some(traffic) = &self.traffic {
            submitted += traffic.draw(&mut p, &gpu.queue, s.p + eye, s.time, &main_planes, cutoff);
        }
        let visible = |tile: &Tile| in_view(&main_planes, tile);
        let fine =
            |tile: &Tile| (tile.center - focus).length_squared() < stream::DETAIL * stream::DETAIL;
        // The two foreground passes share this same ordered list of tiny
        // resident tiles. Never traverse the full map once per forest pass.
        let mut near = [None; stream::SLOTS];
        let mut active_count = 0;
        // Main image only. The mirror above drew the original ranges.
        let sea_view = self.sea_cut.as_ref()
            .and_then(|c| c.view(s.p + eye, focus, cutoff, settings.tracked.is_some()));
        p.set_pipeline(&self.ridge_pipe);
        self.land.bind(&mut p);
        runs(
            &self.land.scenery,
            |t| in_view(&main_planes, t),
            |ix| {
                submitted += ix.len() as u64;
                if let Some(shot) = &mut sea_shot { shot.land(&ix); }
                p.draw_indexed(ix, 0, 0..1)
            },
        );
        d02::runs(
            sea_view.as_ref(),
            &self.land.tiles,
            |t| {
                if !visible(t) {
                    return false;
                }
                if !fine(t) {
                    return true;
                }
                let Some(mesh) = terrain.active.get(&t.id) else {
                    return true;
                };
                near[active_count] = Some((t, mesh));
                active_count += 1;
                false
            },
            |ix| {
                submitted += ix.len() as u64;
                if let Some(shot) = &mut sea_shot { shot.land(&ix); }
                p.draw_indexed(ix, 0, 0..1)
            },
        );
        // D03G. Same tiles, focus and planes as the loop above.
        terrain.note_view(&self.land.tiles, || world::stream::View {
            origin: s.p,
            eye,
            focus,
            vp,
            planes: main_planes,
            cutoff,
            size: self.dim,
            fine: active_count,
        });
        p.set_pipeline(&self.land_pipe);
        for (_, m) in near[..active_count].iter().flatten() {
            submitted += m.cut as u64;
            m.draw(&mut p, 0..m.cut);
        }
        p.set_pipeline(&self.sea_pipe);
        p.set_bind_group(2, &self.mirror_group, &[]);
        p.set_index_buffer(self.grid.slice(..), w::IndexFormat::Uint32);
        for range in sea {
            submitted += range.len() as u64;
            if let Some(shot) = &mut sea_shot { shot.sea(&range); }
            p.draw_indexed(range, 0, 0..1);
        }
        if night {
            if let Some(traffic) = &self.traffic { traffic.lights(&mut p); }
        }
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        self.world_triangles.set(submitted / 3);
        let _ = submitted;
        // Keep cutout foliage separate from opaque terrain so the GPU can
        // reject covered fragments before they sample shadows or clouds.
        p.set_pipeline(&self.trees);
        // Main image only. Shadows and reflections select their own trees.
        let mut grove = self.tree_cull.begin(&main_planes, s.p, eye, u.climate[0]);
        if let Some(avenues) = &self.avenues {
            if !grove.street(&gpu.queue, &mut p, self.street) {
                p.set_vertex_buffer(0, avenues.slice(..));
                p.draw(0..24, 0..self.street);
            }
        }
        for (tile, m) in near[..active_count].iter().flatten() {
            let stride = std::mem::size_of::<Vertex>() as u64;
            let start = u64::from(m.glass_start) * stride;
            if m.v.size() > start {
                let count = ((m.v.size() - start) / stride) as u32;
                let (vertices, instances) = world::grove::ranges(
                    count,
                    m.casters.clone(),
                    tile.center - s.p - eye,
                    tile.radius,
                );
                if instances.is_empty() {
                    continue;
                }
                p.set_vertex_buffer(0, m.v.slice(start..));
                grove.forest(&m.tree_chunks, vertices, instances, |v, i| p.draw(v, i));
            }
        }
        grove.finish();
        p.set_pipeline(&self.sky_pipe);
        p.draw(0..3, 0..1);
        if let Some(paint) = &self.sea_paint {
            paint.draw(&mut p, &self.land.v, sea_view.as_ref(), &self.land.tiles, |t| {
                visible(t) && !(fine(t) && terrain.active.contains_key(&t.id))
            });
        }
        // Depth-tested against the complete opaque city, before smoke and glazing.
        p.set_pipeline(&self.beacon_pipe);
        p.set_vertex_buffer(0, self.beacons.slice(..));
        p.draw(0..6, 0..(self.beacons.size() / 16) as u32);
        if settings.fx && count > 0 {
            p.set_pipeline(&self.crest_pipe);
            p.set_vertex_buffer(0, self.instances.slice(..));
            p.set_vertex_buffer(1, self.instances.slice(48..));
            // The crest is transparent after 0.63 s, but the mist lasts
            // over two seconds. Leave one preceding sample for interpolation.
            let first = history[..count]
                .partition_point(|v| s.time - v[7] > 0.64)
                .saturating_sub(1);
            if first + 1 < count {
                p.draw(0..144, first as u32..count as u32 - 1);
            }
        }
        if settings.fx && spray_count > 0 {
            p.set_pipeline(&self.spray_pipe);
            p.set_vertex_buffer(0, self.instances.slice(..));
            p.draw(0..6 * 2 * 37, 0..spray_count as u32);
        }
        if !cabin && air_visible {
            p.set_pipeline(if quad { self.rotor.as_ref().unwrap() } else { &self.canopy });
            let transparent = if quad { plane.cut..plane.len } else { plane.glass_start..plane.cut };
            plane.draw(&mut p, transparent);
        }
        if air_visible && !quad && !cabin && u.power[2] > 0.001 {
            p.set_pipeline(&self.plume_pipe);
            p.draw(0..6 * 6 * 2, 0..1);
        }
        if !trails.is_empty() {
            p.set_pipeline(&self.eddy_pipe);
            p.set_vertex_buffer(0, self.eddies.slice(..));
            p.draw(0..6, 0..trails.len() as u32);
        }
        if mist.strength.max(mist.shed).max(mist.wing) > 0.007 {
            if let Some([x, y, w, h]) = mist_crop(
                vp * Mat4::from_quat(s.q),
                self.dim,
                mist.strength + mist.shed <= 0.005,
            ) {
                p.set_scissor_rect(x, y, w, h);
                p.set_pipeline(&self.mist_pipe);
                p.draw(0..3, 0..1);
                p.set_scissor_rect(0, 0, self.dim[0], self.dim[1]);
            }
        }
        if cabin {
            p.set_pipeline(&self.windscreen);
            p.draw(0..6 * 56 * 20, 0..1);
            p.set_pipeline(&self.glass_pipe);
            p.draw(0..6, 0..1);
        }
        drop(p);
        if let (Some(diag), Some(shot)) = (&self.sea_diag, sea_shot) {
            diag.encode(encoder, shot, d02_diag::Scene {
                groups: [&vehicle.group, &self.shadow_group],
                land: &self.land,
                grid: &self.grid,
                near: near[..active_count].iter().flatten().map(|(t, m)| (t.id, *m)).collect(),
                seen: self.land.tiles.iter().map(|t| visible(t)).collect(),
                drawn: self.land.tiles.iter()
                    .map(|t| visible(t) && !(fine(t) && terrain.active.contains_key(&t.id)))
                    .collect(),
                backdrop: self.land.scenery.iter().map(|t| in_view(&main_planes, t)).collect(),
                local: eye,
                origin: s.p,
                focus,
                vp,
                cutoff,
                tracked: settings.tracked.is_some(),
                filter: sea_view.is_some(),
            });
        }
        self.post.finish(encoder, output, overlay);
    }
}

#[test]
fn shaders_are_valid_even_without_a_gpu() {
    for src in [
        scene_source().as_ref(),
        pages::source(&scene_source()).as_str(),
        include_str!("../shaders/post.wgsl"),
        include_str!("../shaders/hud.wgsl"),
    ] {
        let module = naga::front::wgsl::parse_str(src).unwrap();
        let info = naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap();
        // Dev uses Vulkan outside Apple. Shader creation runs on the destination
        // GPU, so cross-compiling Rust alone can't catch translation failures.
        for entry in &module.entry_points {
            let pipeline = naga::back::spv::PipelineOptions {
                shader_stage: entry.stage,
                entry_point: entry.name.clone(),
            };
            let code = naga::back::spv::write_vec(
                &module, &info, &Default::default(), Some(&pipeline),
            ).unwrap_or_else(|err| panic!("{}: {err:?}", entry.name));
            assert_eq!(code.first(), Some(&0x0723_0203));
        }
    }
}

#[cfg(test)]
mod static_upload_tests {
    use super::*;

    #[test]
    fn one_flight_roster_handles_switches_and_the_return_to_arc07() {
        let available = Model::available(false);
        let jet = Model::Jet { arc49: false };
        assert_eq!(available.len(), 2 + usize::from(cfg!(any())));
        assert!(available.contains(&jet) && available.contains(&Model::Quad));
        assert_eq!(available.iter().any(|m| m.arc49()), cfg!(any()));
        assert_eq!(Model::available(true), &[Model::Map]);
        assert_eq!(
            Model::for_frame(None, &Sample::map(Vec3::ZERO, 0.)),
            Model::Map
        );

        let mut session = Session::new(1, false);
        for model in available.iter().copied().chain([jet]) {
            session.reload(match model {
                Model::Jet { arc49 } => Session::for_jet(1, false, sky_sim::Profile::Arcade, arc49),
                Model::Quad => Session::quadcopter(1),
                Model::Map => unreachable!(),
            });
            let sample = session.sample();
            assert_eq!(Model::for_frame(Some(&session), &sample), model);
            assert_eq!(sample.arc49, model.arc49());
            let mut settings = Settings {
                camera: model.camera(7),
                ..Default::default()
            };
            let (eye, vp) = Renderer::camera_frame(&sample, settings, 1.6);
            assert!(vp.is_finite());
            if model == Model::Quad {
                assert_eq!(settings.camera, 0);
                assert_eq!(eye, sample.camera(0, 0., 1.6).0);
                continue;
            }
            assert_eq!(settings.camera, 7);
            let seat = sky_view::seat_for(model.arc49());
            assert_eq!(seat.z < -5., model.arc49());
            assert!(eye.abs_diff_eq(sample.q * seat, 1e-5));
            let lens = sky_view::Eye::desktop(1.6);
            let lean = Vec3::new(0.07, 0.01, -0.12);
            settings.tracked = Some((lens, Mat4::from_translation(lean)));
            let tracked = Renderer::camera_frame(&sample, settings, 1.6).0;
            assert!(tracked.abs_diff_eq(sample.q * (seat + lean), 1e-5));
            settings.tracked = Some((lens, Mat4::ZERO));
            assert_eq!(Renderer::camera_frame(&sample, settings, 1.6).0, eye);
        }
    }

    #[test]
    fn expanding_mist_keeps_the_near_plane_and_both_wings() {
        let vp = Mat4::perspective_infinite_reverse_rh(0.9, 1.8, 0.1);
        let size = [1728, 960];
        assert_eq!(mist_crop(vp, size, true), Some([0, 0, 1728, 960]));
        let far = vp * Mat4::from_translation(Vec3::new(0., 0., -54.));
        let [x, y, w, h] = mist_crop(far, size, true).unwrap();
        assert!(w < 1100 && h < 400);
        for p in [Vec3::new(-8.51, -2.79, -5.65), Vec3::new(8.51, 3.17, 5.86)] {
            let q = far.project_point3(p);
            let u = ((1. + q.x) * 864.) as u32;
            let v = ((1. - q.y) * 480.) as u32;
            assert!((x..x + w).contains(&u) && (y..y + h).contains(&v));
        }
    }
    #[test]
    fn residence4_public_api_counterexample_always_keeps_full_twilight_map() {
        // Counter-example: Capture::for_period(Day) / Renderer::for_period(Day) /
        // Renderer::for_vehicle(Day) / Renderer::new / Renderer::atlas / Renderer::build
        // all route through TwilightPolicy::PublicApi and MUST keep the full 3072^2 map
        // so drawing Sunset settings afterwards never panics or drops twilight clouds.
        assert!(!TwilightPolicy::PublicApi.omit_twilight());
        assert_eq!(
            world::lighting::CLOUDS.len(),
            (world::lighting::CLOUD_SIDE as usize) * (world::lighting::CLOUD_SIDE as usize) * 2
        );
    }
    #[test]
    fn residence4_dev_flight_policy_omits_only_day_and_dusk_and_pins_period() {
        assert!(TwilightPolicy::DevFlight(TimeOfDay::Day).omit_twilight());
        assert!(TwilightPolicy::DevFlight(TimeOfDay::Dusk).omit_twilight());
        assert!(!TwilightPolicy::DevFlight(TimeOfDay::Sunset).omit_twilight());
        assert!(!TwilightPolicy::DevFlight(TimeOfDay::Night).omit_twilight());

        for period in [
            TimeOfDay::Day,
            TimeOfDay::Dusk,
            TimeOfDay::Sunset,
            TimeOfDay::Night,
        ] {
            let look = period.look();
            let afterglow = look.purple_sky > 0.5 && look.intensity <= 0.;
            assert_eq!(afterglow, period == TimeOfDay::Sunset);
            if TwilightPolicy::DevFlight(period).omit_twilight() {
                assert!(!afterglow);
                assert!(period.direct_sun());
                assert_eq!(look.purple_sky, 0.);
                assert_ne!(period.bake(), world::lighting::Bake::Night);
            }
        }

        // Even if Sunset settings are passed to a Day/Dusk FlightRenderer, draw pins
        // settings.time_of_day to the construction period so afterglow() cannot fire.
        let rogue = Settings {
            time_of_day: TimeOfDay::Sunset,
            ..Default::default()
        };
        assert_eq!(
            FlightRenderer::pin_settings(TimeOfDay::Day, rogue).time_of_day,
            TimeOfDay::Day
        );
        assert_eq!(
            FlightRenderer::pin_settings(TimeOfDay::Dusk, rogue).time_of_day,
            TimeOfDay::Dusk
        );
        assert_eq!(
            FlightRenderer::pin_settings(TimeOfDay::Sunset, Settings::default()).time_of_day,
            TimeOfDay::Sunset
        );
    }
    #[test]
    fn merged_draws_preserve_an_invisible_gap() {
        let tiles: Vec<_> = (0..6usize)
            .map(|id| Tile {
                id,
                center: Vec3::ZERO,
                radius: 1.,
                reach: 100.,
                far: (id * 6) as u32..(id * 6 + 6) as u32,
            })
            .collect();
        let mut kept = vec![];
        runs(&tiles, |t| t.id != 2 && t.id != 5, |r| kept.push(r));
        assert_eq!(kept, vec![0..12, 18..30]);
    }
}

// Suppress the residual spool signal when leaving the boost detent.
// A single value drives the material, reflection proxy and plume draw.
fn visual_power(mut power: [f32;4], lever: f32) -> [f32;4] {
    power[2] = if lever > 1. { power[2].clamp(0., 1.) } else { 0. };
    power
}

#[test]
fn dry_throttle_has_no_emission_even_after_boost() {
    let p = [200., 1., 0.75, 40.];
    for t in [0., 0.29, 0.9, 1.] {
        assert_eq!(visual_power(p,t), [200.,1.,0.,40.]);
    }
    assert_eq!(visual_power(p,1.2), p);
}

#[test]
fn quad_separates_translucent_rotors_and_has_no_tree_instances() {
    let mesh = world::quad::model();
    assert!(crowns::stems(&mesh).is_empty());
    assert_eq!(mesh.indices.len() - mesh.cut as usize, 4 * 6);
    let mut rotors = [0; 4];
    for v in mesh.vertices.iter().filter(|v| v.part == 21.) {
        rotors[(v.p[0] > 0.) as usize + 2 * (v.p[2] > 0.) as usize] += 1;
    }
    assert!(rotors.iter().all(|&n| n > 0 && n == rotors[0]));
}
