//! A1 reuses Dev's world generator, including its native camera-relative
//! coordinate system. No second map, substitute facades or baked screen image.
use super::{
    effects::Effects,
    frame::{self, Uniforms},
    geometry::{self, Geometry, Stream},
    inputs::Inputs,
    pipeline::{Programs, CLOUD, COLOR, DEPTH},
    ray,
    render::{buffer, texture, Gate, View},
    trace::{Trace, TraceBuilder},
};
use crate::{
    period::TimeOfDay,
    session::Session,
    world::{self, lighting::Bake, Tile},
};
use glam::{Mat4, Vec3, Vec4};
use metal::*;
use std::{ops::Range, time::Instant};

type Encoder = RenderCommandEncoderRef;
const TRI: MTLPrimitiveType = MTLPrimitiveType::Triangle;

// Build 189 D, ported as a complete hardware library. Select once, before
// projection and reflection, so the entire command buffer uses one snapshot.
// A changed light, new feature bit or continuous clock keeps the generic path.
fn use_daylight(time: TimeOfDay, v: &View, flight: bool, hw: bool, u: &Uniforms) -> bool {
    let gain = match time {
        TimeOfDay::Day => 1.,
        TimeOfDay::Dusk => 0.24,
        _ => return false,
    };
    flight && !v.map && !v.preview && v.rays && v.quality == 1 && hw
        && u.origin[3] == 0. && u.sun[3] == gain && u.sun[1] > 0.
        && u.optics[0] == 1. && u.canopy_origin[3] == 0.
        && Vec3::from_slice(&u.sun) == time.sun()
}

fn use_clear_dusk(daylight: bool, time: TimeOfDay, u: &Uniforms) -> bool {
    daylight && time == TimeOfDay::Dusk && u.climate[0] == 0. && u.atmosphere[0] == 0.
}

#[test]
fn daylight_matches_only_validated_periods_and_frames() {
    use bytemuck::Zeroable;
    let mut u = Uniforms::zeroed();
    let mut v = View { pose: crate::session::Sample::map(Vec3::ZERO, 1.),
        eye: Vec3::ZERO, vp: Mat4::IDENTITY, quality: 1, period: 0,
        preview: false, rays: true, map: false, camera: 0 };
    u.optics[0] = 1.;
    for t in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        u.sun = t.sun().extend(t.look().intensity).to_array();
        u.canopy_origin[3] = t.look().bits() as f32;
        let check = |v: &View, u: &Uniforms| use_daylight(t, v, true, true, u);
        assert_eq!(check(&v, &u), t.direct_sun());
        assert_eq!(use_clear_dusk(check(&v, &u), t, &u), t == TimeOfDay::Dusk);
        assert!(!use_clear_dusk(false, t, &u));
        for (weather, range) in [(1., 0.), (2., 0.), (0., 16000.), (0., f32::NAN)] {
            let mut wet = u;
            wet.climate[0] = weather;
            wet.atmosphere[0] = range;
            assert!(!use_clear_dusk(check(&v, &wet), t, &wet));
        }
        assert!(!check(&v, &u.mirror()));
        assert!(!use_daylight(t, &v, false, true, &u));
        assert!(!use_daylight(t, &v, true, false, &u));
        v.preview = true;
        assert!(!check(&v, &u));
        v.preview = false;
        v.map = true;
        assert!(!check(&v, &u));
        v.map = false;
        for q in [0, 2] { v.quality = q; assert!(!check(&v, &u)); }
        v.quality = 1;
        u.canopy_origin[3] = 1.;
        assert!(!check(&v, &u));
        u.canopy_origin[3] = 0.;
        u.sun[3] = f32::EPSILON;
        assert!(!check(&v, &u));
    }
}

// The caller has already excluded preview, disabled RT and missing hardware.
// Check the actual frame too, in case future weather uses continuous sunlight.
#[cfg(any(target_os = "ios", test))]
fn use_night_town(
    time: TimeOfDay,
    quality: u8,
    flight: bool,
    hardware: bool,
    frame: &Uniforms,
) -> bool {
    time == TimeOfDay::Night
        && quality == 1
        && flight
        && hardware
        && frame.sun[3] == 0.
        && Vec3::from_slice(&frame.sun) == time.sun()
        && frame.canopy_origin[3] == 0.
        && frame.optics[..2] == [1., 1.]
        && frame.origin[3] == 0.
}

#[test]
fn night_town_requires_a_matching_main_flight_frame() {
    use bytemuck::Zeroable;
    let mut frame = Uniforms::zeroed();
    frame.optics[..2].fill(1.);
    let night = TimeOfDay::Night;
    frame.sun = night.sun().extend(0.).to_array();
    assert!(use_night_town(night, 1, true, true, &frame));
    for period in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset] {
        assert!(!use_night_town(period, 1, true, true, &frame));
    }
    for (quality, flight, rt) in [
        (0, true, true),
        (2, true, true),
        (1, false, true),
        (1, true, false),
    ] {
        assert!(!use_night_town(night, quality, flight, rt, &frame));
    }
    for i in 0..2 {
        frame.optics[i] = 0.;
        assert!(!use_night_town(night, 1, true, true, &frame));
        frame.optics[i] = 1.;
    }
    assert!(!use_night_town(night, 1, true, true, &frame.mirror()));
    frame.canopy_origin[3] = 23.;
    assert!(!use_night_town(night, 1, true, true, &frame));
    frame.canopy_origin[3] = 0.;
    frame.sun[0] = -frame.sun[0];
    assert!(!use_night_town(night, 1, true, true, &frame));
    frame.sun = night.sun().extend(0.).to_array();
    frame.sun[3] = f32::EPSILON;
    assert!(!use_night_town(night, 1, true, true, &frame));
}

struct Cars {
    v: Buffer,
    i: Buffer,
    nose: f32,
}
// leaf_vs uses immutable tree cards, the period and a snapped sun-space
// origin. Tile IDs fully determine their geometry for the life of a Scene.
#[derive(PartialEq)]
struct LeafKey {
    center: [f32; 4],
    specialized: bool,
    clear: bool,
    time: TimeOfDay,
    tiles: [u64; world::TILE_COUNT.div_ceil(64)],
}
impl LeafKey {
    fn mark(&mut self, id: usize) {
        self.tiles[id / 64] |= 1 << (id % 64);
    }
    fn contains(&self, id: usize) -> bool {
        self.tiles[id / 64] & (1 << (id % 64)) != 0
    }
}
pub(super) struct Scene {
    pub(super) mist_test: MistTest,
    pub(super) full_mirror: bool,
    proof218: Option<sea_proof::Relief>,
    pub(super) experiment218: super::lab218::Stats,
    pub(super) v3_probe: Option<Box<super::v3::Probe>>,
    pub(super) v3_active: bool,
    pub(super) receipt219: Option<geometry::v219::Receipt>,
    edges219: geometry::v219::Edges,
    pub(super) planar_encoded: bool,
    cover: super::mirror_crop::Cover,
    rects: Vec<[f32; 4]>,
    leaves: Option<LeafKey>,
    // Held only until the first draw. iOS uses its presentation queue.
    first_city: Option<CommandQueue>,
    raster: Programs,
    rt: Option<(Programs, Trace)>,
    daylight: Option<Programs>,
    clear_dusk: Option<Programs>,
    #[cfg(any(target_os = "ios", test))]
    nocturnal: Option<Programs>,
    #[cfg(any(target_os = "ios", test))]
    night_town: Option<RenderPipelineState>,
    #[cfg(any(target_os = "ios", test))]
    gp219_night: Option<RenderPipelineState>,
    gp219_leaf: Option<Box<serde_json::Value>>,
    gp219_world: [u32; 5],
    gp219_sources: Option<Box<serde_json::Value>>,
    gp219_installed: Option<Box<serde_json::Value>>,
    inputs: Inputs,
    block_count: usize,
    city: Vec<Geometry>,
    land: Geometry,
    stream: Stream,
    settle_at: Option<(Vec3, Vec3)>,
    avenues: Option<Buffer>,
    beacons: Option<Buffer>,
    // JET03: Arc07 at 0, Arc49 at 1 (feature builds only). Each frame
    // selects one set for shadow, mirror, RT, main image and cockpit.
    fleet: Vec<Airframe>,
    drone: Geometry,
    cars: Vec<Cars>,
    car_upload: super::render::Uploads,
    poses: Vec<[f32; 11]>,
    effects: Effects,
    water: Vec<world::water::Patch>,
    grid: Buffer,
    opaque: DepthStencilState,
    alpha: DepthStencilState,
    shade: DepthStencilState,
    linear: SamplerState,
    shadow: Texture,
    landing_depth: Option<Texture>,
    foliage: Texture,
    district: Texture,
    cell: Option<([f32; 2], TimeOfDay)>,
}
#[derive(Default, Clone, Copy, PartialEq)]
#[repr(u8)]
pub(super) enum MistTest {
    #[default]
    Normal,
    Direct,
    Clear,
}
pub(super) struct Targets {
    #[cfg(all(test,target_os="macos"))]
    xfull: Option<XFull231>,
    pub(super) gp219: Option<super::gp219::Targets>,
    image: Texture,
    depth: Texture,
    mirror: Texture,
    mirror_depth: Texture,
    cloud: Texture,
    shock: Option<Texture>,
    pub color: Texture,
    pub size: [u32; 2],
}
/// Avoid the former 1/2 to 1/3 discontinuity at 2000 px. A larger
/// input must never make the reflection coarser at the same aspect.
fn mirror_size(size: [u32; 2]) -> [u32; 2] {
    let longest = size[0].max(size[1]).max(3072);
    size.map(|n| (n * 1536).div_ceil(longest).max(1))
}
impl Targets {
    pub fn new(d: &DeviceRef, size: [u32; 2]) -> Option<Self> {
        let mirror = mirror_size(size);
        let weather = size.map(|n| {
            if size[0] > 2000 {
                (n * 2).div_ceil(5)
            } else {
                n.div_ceil(2)
            }
        });
        Some(Self {
            #[cfg(all(test,target_os="macos"))]
            xfull:None,
            gp219: super::gp219::Targets::new(d, size)?,
            image: texture(d, size, COLOR, false)?,
            depth: texture(d, size, DEPTH, false)?,
            mirror: texture(d, mirror, COLOR, false)?,
            mirror_depth: texture(d, mirror, DEPTH, false)?,
            cloud: texture(d, weather, CLOUD, false)?,
            shock: texture(d, size.map(|n| n.div_ceil(2)), CLOUD, false),
            color: texture(d, size, COLOR, false)?,
            size,
        })
    }
}
fn begin_pass<'a>(
    cmd: &'a CommandBufferRef,
    name: &str,
    color: Option<&TextureRef>,
    depth: Option<&TextureRef>,
    measured: bool,
) -> &'a Encoder {
    let pass = RenderPassDescriptor::new();
    if let Some(t) = color {
        let c = pass.color_attachments().object_at(0).unwrap();
        c.set_texture(Some(t));
        c.set_load_action(MTLLoadAction::Clear);
        c.set_store_action(MTLStoreAction::Store);
        // Off-screen samples outside a scissored, premultiplied shock
        // layer must have no opacity. Preserve the mirror's clear alpha.
        let alpha = if name == "Condensation" { 0. } else { 1. };
        c.set_clear_color(MTLClearColor::new(0., 0., 0., alpha));
    }
    if let Some(t) = depth {
        let z = pass.depth_attachment().unwrap();
        z.set_texture(Some(t));
        z.set_clear_depth(if color.is_some() { 0. } else { 1. });
        z.set_load_action(MTLLoadAction::Clear);
        z.set_store_action(if color.is_some() {
            MTLStoreAction::DontCare
        } else {
            MTLStoreAction::Store
        });
    }
    if measured {
        #[cfg(all(test, target_os = "macos"))]
        super::review::observe(pass, name);
        super::stages::attach(pass, name);
    }
    let e = cmd.new_render_command_encoder(pass);
    e.set_label(name);
    e
}
fn view_time(v: &View) -> TimeOfDay {
    [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ][v.period as usize]
}
fn planes(vp: Mat4) -> [Vec4; 4] {
    let m = vp.transpose();
    let w = m.w_axis;
    [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5))
}
fn send(e: &Encoder, u: &Uniforms) {
    let data = bytemuck::bytes_of(u);
    e.set_vertex_bytes(1, data.len() as u64, data.as_ptr().cast());
    e.set_fragment_bytes(1, data.len() as u64, data.as_ptr().cast());
}
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}
// Same uniforms, material functions, depth state and triangle order as
// the clipped pass. Only use the no-discard entry when every primitive
// in the run has been proved to survive both mirror clip conditions.
fn reflected_runs(
    m: &Geometry,
    e: &Encoder,
    tiles: &[Tile],
    flags: &[bool],
    opaque: &RenderPipelineStateRef,
    clipped: &RenderPipelineStateRef,
    visible: impl FnMut(&Tile) -> bool,
) {
    let mut mode = None;
    crate::world::survey::mirror_runs(tiles, flags, visible, |dry, ix| {
        if mode != Some(dry) {
            e.set_render_pipeline_state(if dry { opaque } else { clipped });
            mode = Some(dry);
        }
        m.draw(e, ix);
    });
}

fn triangle(e: &Encoder, pipe: &RenderPipelineStateRef, n: u64) {
    e.set_render_pipeline_state(pipe);
    e.draw_primitives(TRI, 0, n);
}
fn depth(d: &DeviceRef, write: bool, reverse: bool) -> DepthStencilState {
    let z = DepthStencilDescriptor::new();
    z.set_depth_compare_function(if reverse {
        MTLCompareFunction::GreaterEqual
    } else {
        MTLCompareFunction::LessEqual
    });
    z.set_depth_write_enabled(write);
    d.new_depth_stencil_state(&z)
}

/// One aircraft's complete raster set. The proxy is the same mesh the
/// hardware Vehicle BLAS of this type was built from.
struct Airframe {
    jet: Geometry,
    mid: Geometry,
    proxy: Geometry,
    outfit: Geometry,
    deck: Geometry,
}
impl Airframe {
    /// `outfit` and `proxy` come from the same type's selectors that fed
    /// its Vehicle BLAS, so raster and RT consume one ordered range.
    fn load(d: &DeviceRef, arc49: bool, outfit: world::Mesh, proxy: world::Mesh) -> Result<Self, String> {
        Ok(Self {
            jet: skin(d, world::aircraft_for(arc49))?,
            mid: skin(d, world::medium_aircraft_for(arc49))?,
            proxy: Geometry::upload(d, proxy)?,
            outfit: Geometry::upload(d, outfit)?,
            deck: Geometry::upload(d, world::flight_deck_for(arc49))?,
        })
    }
}
/// Types loaded into this package: Arc07 always, Arc49 with the feature.
const FLEET: &[bool] = if cfg!(any()) { &[false, true] } else { &[false] };

fn skin(d: &DeviceRef, m: world::Mesh) -> Result<Geometry, String> {
    // All interpolated material IDs must stay below the daytime
    // navigation-light cutout. The cockpit uses air_fs separately.
    if !m.vertices.iter().all(|v| world::skin_finish(v.paint[3]) < 9.75) {
        return Err("Unexpected cutout material in opaque fuselage".into());
    }
    Geometry::upload(d, m)
}
impl Scene {
    #[cfg(target_os = "ios")]
    pub(super) fn display_queue(&mut self, queue: &CommandQueueRef) {
        self.first_city = Some(queue.to_owned());
    }

    #[cfg(target_os = "macos")]
    // Submit both city layouts with the real projection and viewport. Clearing
    // textures alone, or using a different viewport, leaves first-draw outliers.
    // Scissor the fragments only. The real passes clear these private targets.
    pub(super) fn prime_first(
        &self,
        cmd: &CommandBufferRef,
        t: &Targets,
        v: &View,
        data: &Uniforms,
    ) {
        let pipes = &self.raster;
        for depth in [&self.shadow, &self.district, &self.foliage].into_iter().chain(self.landing_depth.iter()) {
            begin_pass(cmd, "Discarded depth", None, Some(depth), false).end_encoding();
        }
        for rgb in [&t.mirror, &t.cloud] {
            begin_pass(cmd, "Discarded target", Some(rgb), None, false).end_encoding();
        }
        if let Some(layer) = &t.shock {
            begin_pass(cmd, "Condensation", Some(layer), None, false).end_encoding();
        }
        let mut u = *data;
        u.optics[0] = 0.;
        u.canopy_origin[0] = self.block_count as f32;
        let clip = planes(v.vp);
        let rect = MTLScissorRect {
            x: 32.min(t.image.width().saturating_sub(8)),
            y: 32.min(t.image.height().saturating_sub(8)),
            width: 8.min(t.image.width()),
            height: 8.min(t.image.height()),
        };
        let e = begin_pass(
            cmd,
            "City initialization",
            Some(&t.image),
            Some(&t.depth),
            false,
        );
        e.set_scissor_rect(rect);

        e.set_depth_stencil_state(&self.opaque);
        self.bind(e, &u, t);
        e.set_fragment_texture(8, Some(&t.mirror));
        for m in &self.city {
            let which = if m.facade { &pipes.facade } else { &pipes.town };
            e.set_render_pipeline_state(which);

            for tile in &m.scenery {
                let c = tile.center - v.pose.p;
                if !clip.iter().all(|a| a.dot(c.extend(1.)) >= -tile.radius) {
                    continue;
                }
                let range = tile.far.clone();
                if range.is_empty() {
                    continue;
                }
                m.draw(e, range);
            }
        }
        e.end_encoding();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn use_reference(&mut self) {
        self.daylight = None;
        self.clear_dusk = None;
        self.nocturnal = None;
        self.night_town = None;
        self.invalidate_shadows();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn legacy_night(&mut self, d: &DeviceRef) {
        // Keep D and the generic scene fixed while replaying the former
        // iOS mixed-town path. In a live build these states are exclusive.
        assert!(self.nocturnal.take().is_some() && self.night_town.is_none());
        self.night_town = Some(Programs::night_town(d).unwrap());
        self.invalidate_shadows();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn swap_night_reference(
        &mut self,
        other: &mut (Option<Programs>, Option<RenderPipelineState>),
    ) {
        assert!(self.nocturnal.is_some() ^ self.night_town.is_some());
        assert_ne!(self.nocturnal.is_some(), other.0.is_some());
        std::mem::swap(&mut self.nocturnal, &mut other.0);
        std::mem::swap(&mut self.night_town, &mut other.1);
        self.invalidate_shadows();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn swap_experiment(&mut self, programs: &mut Programs) {
        std::mem::swap(&mut self.rt.as_mut().expect("hardware RT").0, programs);
    }

    pub fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Result<Self, String> {
        let start = Instant::now();
        super::lab218::mark("scene_build_start", "");
        super::lab218::digest_begin();
        let bake = Bake::Survey;
        let can_trace = super::lab218::log_rt(d, ray::support(d));
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut city = world::map_settlements(true, bake, Some(127));
        let mut pages = vec![];
        world::kovik::districts(&mut city, |m| {
            super::lab218::digest_mesh(1, &m);
            if let Some(b) = builder.as_mut() {
                b.add(&m, false)
            }
            pages.push(Geometry::district(d, m));
        });
        let mut pages = pages.into_iter().collect::<Result<Vec<_>, _>>()?;
        if let Some(b) = builder.as_mut() {
            b.add(&city, false)
        }
        let mut gp219_world = [0; 5];
        if super::gp219::active() {
            gp219_world[0] = super::gp219::crc(&city.lights);
            gp219_world[1] = super::gp219::crc(&city.street_trees);
        }
        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));
        let avenues = buffer(d, bytemuck::cast_slice(&city.street_trees));
        super::lab218::digest_mesh(2, &city);
        let mut blocks = city.reflection_grid();
        let block_count = blocks.len();
        pages.insert(0, Geometry::upload(d, city)?);
        let (terrain, heights) = world::terrain_for(bake);
        super::lab218::digest_mesh(3, &terrain);
        if let Some(b) = builder.as_mut() {
            b.add(&terrain, true);
            b.sun_bounds(&mut blocks);
        }
        let land = Geometry::upload(d, terrain)?;
        let outfits: Vec<_> = FLEET.iter().map(|&arc49| world::outfit_for(arc49)).collect();
        let proxies: Vec<_> = FLEET
            .iter()
            .zip(&outfits)
            .map(|(&arc49, outfit)| world::aircraft_proxy_for(outfit, arc49))
            .collect();
        let drone = world::quad::model();
        let trace = (|| -> Result<_, String> {
            ray::support(d)?;
            let trace = builder
                .ok_or("RT unavailable")?
                .finish_fleet(d, q, &gate, &land.v, &proxies, &drone)?;
            eprintln!(
                "SkyArc A1 Metal hardware RT • {} triangles",
                trace.triangles()
            );
            Ok(trace)
        })()
        .map_err(|reason| eprintln!("SkyArc A1 RT OFF • {reason}"))
        .ok();
        // Each channel uses the same horizon integral as the Dev survey. At
        // sea bake at the waterline, never at the height of the submerged bed.
        let side = world::lighting::RIDGE_SIDE;
        let suns = [
            TimeOfDay::Sunset.sun(),
            TimeOfDay::Day.sun(),
            TimeOfDay::Dusk.sun(),
        ];
        let mut ridge = vec![[0u8; 4]; side * side];
        let threads = std::thread::available_parallelism()
            .map_or(2, usize::from)
            .clamp(1, 6);
        let chunk = ridge.len().div_ceil(threads);
        std::thread::scope(|scope| {
            for (idx, slab) in ridge.chunks_mut(chunk).enumerate() {
                scope.spawn(move || {
                    for (local, out) in slab.iter_mut().enumerate() {
                        let i = idx * chunk + local;
                        let x = (i % side) as f32 * 32. - world::SPAN;
                        let z = (i / side) as f32 * 32. - world::SPAN;
                        let height = heights[(i / side * world::NODES + i % side) * 2]
                            .max(0.)
                            .max(sky_world::water(x as f64, z as f64) as f32);
                        let p = Vec3::new(x, height, z);
                        for (channel, sun) in suns.iter().enumerate().skip(1) {
                            out[channel] = (world::lighting::eclipse(p, *sun) * 255.).round() as u8;
                        }
                    }
                });
            }
        });
        if super::gp219::active() {
            gp219_world[2] = super::gp219::crc(heights);
            gp219_world[3] = super::gp219::crc(&ridge);
            gp219_world[4] = super::gp219::crc(&blocks);
        }
        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;
        drop(blocks);
        drop(ridge);
        let (indices, water) = world::water::grid();
        let grid = buffer(d, bytemuck::cast_slice(&indices)).ok_or("water grid allocation")?;
        let cars = crate::traffic::for_map(true)
            .models
            .iter()
            .map(|m| {
                Ok::<_, String>(Cars {
                    nose: m
                        .vertices
                        .chunks_exact(40)
                        .map(|v| f32::from_le_bytes(v[8..12].try_into().unwrap()))
                        .fold(0., f32::max),
                    v: buffer(d, m.vertices).ok_or("traffic vertices")?,
                    i: buffer(d, m.triangles).ok_or("traffic indices")?,
                })
            })
            .collect::<Result<Vec<_>, _>>()?;
        let gp219_sources=super::gp219::active().then(|| {
            use super::gp219::crc;
            let models=crate::traffic::for_map(true).models.iter().map(|m|
                [m.vertices.len() as u64,crc(m.vertices) as u64,
                 m.triangles.len() as u64,crc(m.triangles) as u64]).collect::<Vec<_>>();
            Box::new(serde_json::json!({
                "water":[water.len(),indices.len(),crc(&indices) as usize],
                "cars":models,"block_count":block_count,
                "lights":beacons.as_ref().map_or(0,|b|b.length()),
                "trees":avenues.as_ref().map_or(0,|b|b.length()),
                "sun_channels":suns.map(|v| v.to_array().map(f32::to_bits))
            }))
        });
        let _s07_loader = super::solar219::LoaderMask::set(trace.as_ref().map_or(0, |t| t.s07_mask()));
        let raster = Programs::new(d, false)?;
        let rt = trace
            .map(|trace| Programs::new(d, true).map(|pipes| (pipes, trace)))
            .transpose()
            .map_err(|reason| eprintln!("SkyArc A1 RT OFF • {reason}"))
            .ok()
            .flatten();
        // This runs on the scene loader. Never compile during a period switch.
        #[cfg(any(target_os = "ios", test))]
        let (nocturnal, night_town) = if rt.is_some() && super::mobile_profile() {
            let start = Instant::now();
            let before = d.current_allocated_size();
            objc::rc::autoreleasepool(|| match Programs::nocturnal(d) {
                Ok(n) => {
                    eprintln!("SkyArc night N ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    (Some(n), None)
                }
                Err(e) => {
                    eprintln!("SkyArc night N unavailable, using existing town path: {e}");
                    let old = Programs::night_pair219(d).map_err(|error| {
                        eprintln!("SkyArc night town using regular hardware RT: {error}");
                    }).ok();
                    (None, old)
                }
            })
        } else {
            (None, None)
        };
        #[cfg(any(target_os = "ios", test))]
        let (night_town, gp219_night) = match night_town {
            Some((primary, replay)) => (Some(primary), replay),
            None => (None, None),
        };
        let daylight = rt.as_ref().and_then(|_| {
            let start = Instant::now();
            let before = d.current_allocated_size();
            let result = objc::rc::autoreleasepool(|| Programs::daylight(d));
            match result {
                Ok(library) => {
                    eprintln!("SkyArc daylight D ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    Some(library)
                }
                Err(e) => {
                    eprintln!("SkyArc daylight D using regular hardware RT: {e}");
                    None
                }
            }
        });
        let clear_dusk = daylight.as_ref().and_then(|_| {
            let start = Instant::now();
            let before = d.current_allocated_size();
            match objc::rc::autoreleasepool(|| Programs::clear_dusk(d)) {
                Ok(programs) => {
                    eprintln!("SkyArc clear dusk ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    Some(programs)
                }
                Err(e) => {
                    eprintln!("SkyArc clear dusk using daylight D: {e}");
                    None
                }
            }
        });
        let sampler = SamplerDescriptor::new();
        sampler.set_min_filter(MTLSamplerMinMagFilter::Linear);
        sampler.set_mag_filter(MTLSamplerMinMagFilter::Linear);
        eprintln!(
            "SkyArc A1 • {} city pages, {} city triangles, {} land triangles, {:?} build",
            pages.len(),
            pages.iter().map(|p| p.len as u64).sum::<u64>() / 3,
            land.len / 3,
            start.elapsed()
        );
        // 219 (C03): frozen scene resource fingerprint, read back by trials.
        super::lab218::freeze_resources([
            pages.len() as u64,
            pages.iter().map(|p| p.len as u64).sum::<u64>() / 3,
            land.len as u64 / 3,
            block_count as u64,
            rt.is_some() as u64,
        ]);
        Ok(Self {
            mist_test: MistTest::Normal,
            full_mirror: false,
            proof218: super::lab218::arm().sea().then(||sea_proof::Relief::new(heights)),
            experiment218: Default::default(),
            v3_probe: None,
            v3_active: false,
            receipt219: None,
            edges219: geometry::v219::Edges::new(matches!(super::lab218::arm(), super::lab218::Arm::V)),
            planar_encoded: false,
            cover: super::mirror_crop::Cover::new(heights),
            rects: Vec::new(),
            raster,
            rt,
            daylight,
            clear_dusk,
            #[cfg(any(target_os = "ios", test))]
            nocturnal,
            #[cfg(any(target_os = "ios", test))]
            night_town,
            #[cfg(any(target_os = "ios", test))]
            gp219_night,
            gp219_world,
            gp219_sources,
            gp219_installed: None,
            gp219_leaf: None,
            inputs,
            block_count,
            city: pages,
            land,
            stream: Stream::new(bake),
            settle_at: None,
            avenues,
            beacons,
            fleet: FLEET
                .iter()
                .zip(outfits.into_iter().zip(proxies))
                .map(|(&arc49, (outfit, proxy))| Airframe::load(d, arc49, outfit, proxy))
                .collect::<Result<_, _>>()?,
            drone: Geometry::upload(d, drone)?,
            cars,
            car_upload: Default::default(),
            poses: Vec::new(),
            effects: Default::default(),
            water,
            grid,
            opaque: depth(d, true, true),
            alpha: depth(d, false, true),
            shade: depth(d, true, false),
            linear: d.new_sampler(&sampler),
            foliage: texture(d, [1536; 2], DEPTH, false).ok_or("foliage depth")?,
            shadow: texture(d, [512; 2], DEPTH, false).ok_or("jet depth")?,
            // Low sun stretches only the vertical texel axis on the runway.
            // Allocation failure retains the normal flight target.
            landing_depth: texture(d, [512, 1536], DEPTH, false),
            district: texture(d, [2048; 2], DEPTH, false).ok_or("district depth")?,
            cell: None,
            leaves: None,
            first_city: Some(q.to_owned()),
        })
    }
    /// 07/M2: release this command buffer's frame selection (never committed).
    pub fn s07_abandon(&self, cmd: &CommandBufferRef) {
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_abandon(cmd);
        }
    }
    /// 07/M2 R11: false = do not commit or present this command buffer (C02
    /// NoCommit: world / AS / blocks / lights generations disagree).
    pub fn s07_committable(&self, cmd: &CommandBufferRef) -> bool {
        self.rt.as_ref().map_or(true, |(_, accel)| accel.s07_committable(cmd))
    }
    /// 07/M2: completion-side reclamation, called from every Renderer::poll.
    pub fn s07_poll(&self) {
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_poll();
        }
    }
    /// 07/M2: background, map switch, device / resource / GPU error.
    pub fn s07_cancel(&self, why: &str) {
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_cancel(why);
        }
    }
    /// 07/M2: inter-frame edit with a confirmed new scene number (no 218 caller).
    #[allow(dead_code)]
    pub fn s07_invalidate_before(&self, snapshot: u32) {
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_invalidate_before(snapshot);
        }
    }
    /// 07/M2: foreground again; optional host re-activation (default off).
    pub fn s07_resume(&self) {
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_resume();
        }
    }
    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {
        self.car_upload.cancel(cmd);
        self.effects.cancel_uploads(cmd);
    }
    pub fn invalidate_shadows(&mut self) {
        self.cell = None;
        self.leaves = None;
    }
    pub fn supports_rt(&self) -> bool {
        self.rt.is_some()
    }
    // While the camera is stationary, accept completed uploads without
    // submitting frames. Present once when the new terrain set has settled.
    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }
    pub(super) fn photo_tiles225(&self) -> Vec<usize> {
        let mut ids:Vec<_>=self.stream.active.keys().copied().collect();
        ids.sort_unstable();
        ids
    }
    pub fn streaming(&self) -> bool {
        self.stream.pending()
    }
    pub fn pump(&mut self, d: &DeviceRef) -> bool {
        let Some((focus, drift)) = self.settle_at else {
            return false;
        };
        self.stream
            .advance(d, &self.land.tiles, focus, drift, false);
        if self.stream.pending() {
            return false;
        }
        self.settle_at = None;
        true
    }
    fn jet_depth(&self, u: &Uniforms) -> &Texture {
        // The same predicate selects the caster and both receiver passes.
        // No sampling from a previous frame or from the other resolution.
        if u.sun[3] > 0. && u.sun[1] > 0. && u.sun[1] < 0.25 && u.controls[3] > 0.9
            && u.power[3] < 16. && u.flap[3] < 0.5 && u.canopy_origin[2] < 0.5
            && u.optics[0] >= 0.
        {
            return self.landing_depth.as_ref().unwrap_or(&self.shadow);
        }
        &self.shadow
    }
    fn bind(&self, e: &Encoder, u: &Uniforms, targets: &Targets) {
        send(e, u);
        let gp=targets.gp219.as_ref().filter(|x| x.requested.get());
        let samples=self.inputs.gp219_bind(e,gp.is_some());
        let textures=[
            (5, self.jet_depth(u)),
            (6, &targets.cloud),
            (7, &self.district),
            (9, &self.foliage),
            (10, targets.shock.as_ref().unwrap_or(&targets.cloud)),
        ];
        for (slot,t) in textures { e.set_fragment_texture(slot,Some(t)); }
        let sizes=self.bind_rays(e,u);
        if let Some(gp)=gp {
            let rays=self.rt.as_ref().filter(|_|u.optics[0]>0.5)
                .and_then(|(_,r)|r.gp219_binding(u.flap[3]>0.5,u.seat[2]< -5.0,sizes));
            gp.bind(u,samples,&textures,rays);
        }
    }
    fn bind_rays(&self, e: &Encoder, u: &Uniforms) -> [u32;3] {
        let mut sizes = [self.block_count as u32 * 16, 0, 0];
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.bind_s07(e);
        }
        if let Some((_, accel)) = self.rt.as_ref().filter(|_| u.optics[0] > 0.5) {
            let quad = u.flap[3] > 0.5;
            let arc49 = u.seat[2] < -5.0;
            accel.bind_for(e, quad, arc49);
            sizes = accel.sizes_for(self.block_count, quad, arc49);
        }
        // Naga's buffer size table follows the original runtime array declarations.
        e.set_fragment_bytes(20, 12, sizes.as_ptr().cast());
        e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
        sizes
    }
    #[allow(clippy::too_many_arguments)]
    fn traffic(
        cars: &[Cars],
        poses: &mut Vec<[f32; 11]>,
        upload: &mut super::render::Uploads,
        cmd: &CommandBufferRef,
        d: &DeviceRef,
        e: &Encoder,
        pipes: &Programs,
        eye: Vec3,
        time: f32,
        clip: &[Vec4; 4],
        cut: f32,
    ) -> Option<(Buffer, u64)> {
        let f = crate::traffic::for_map(true);
        poses.clear();
        poses.reserve(f.count);
        let mut groups = vec![];
        for (model, geo) in f.models.iter().zip(cars) {
            let start = poses.len();
            for car in &model.cars {
                let (pos, q) = f.pose(car, time);
                if crate::world::kovik::zone(pos.x, pos.z) & 127 != 0
                    || pos.distance_squared(eye) > cut.min(1350.).powi(2)
                    || clip.iter().any(|p| p.truncate().dot(pos - eye) < -8.)
                {
                    continue;
                }
                let [r, g, b] = car.tint;
                poses.push([pos.x, pos.y, pos.z, q.x, q.y, q.z, q.w, r, g, b, geo.nose]);
            }
            if start < poses.len() {
                groups.push((geo, start, poses.len() - start));
            }
        }
        let batch = upload.write(d, cmd, bytemuck::cast_slice(poses))?;
        e.set_render_pipeline_state(&pipes.traffic);
        for (g, start, n) in groups {
            e.set_vertex_buffer(0, Some(&g.v), 0);
            e.set_vertex_buffer(8, Some(&batch), start as u64 * 44);
            e.draw_indexed_primitives_instanced(
                TRI,
                g.i.length() / 4,
                MTLIndexType::UInt32,
                &g.i,
                0,
                n as u64,
            );
        }
        Some((batch, poses.len() as u64))
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn settle_only(&mut self, d: &DeviceRef, v: &View) {
        let (p, drift) = v.pose.streaming_focus(v.camera, v.eye);
        self.stream.advance(d, &self.land.tiles, p, drift, true);
        assert!(!self.stream.pending());
    }
    pub fn encode(
        &mut self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        t: &Targets,
        v: &View,
        session: Option<&Session>,
        settle: bool,
    ) {
        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);
        self.stream.advance(d, &self.land.tiles, focus, drift, settle);
        self.settle_at = self.stream.pending().then_some((focus, drift));
        // Initialize once per scene. No second stream advance, simulation
        // tick, drawable, presentation or pass counter sample.
        if let Some(queue) = self.first_city.take() {
            let started = Instant::now();
            let before = queue.new_command_buffer();
            before.set_label("Initialize scene");
            // A scissored raster draw leaves first-use differences on A20 Pro.
            // Use exactly the upcoming frame's pipelines, including D/N.
            #[cfg(target_os = "ios")]
            {
                for depth in [&self.shadow, &self.district, &self.foliage]
                    .into_iter().chain(self.landing_depth.iter())
                {
                    begin_pass(before, "Initialize depth", None, Some(depth), false).end_encoding();
                }
                begin_pass(before, "Initialize reflection", Some(&t.mirror), None, false).end_encoding();
                if let Some(layer) = &t.shock {
                    begin_pass(before, "Condensation", Some(layer), None, false).end_encoding();
                }
                self.encode_snapshot(d, before, t, v, session, false);
            }
            // On Mac the two raster layouts need a separate, clipped draw.
            // Priming with the full RT pass alone reproduced the outliers.
            #[cfg(target_os = "macos")]
            {
                let u = frame::make(v.vp, v.eye, &v.pose, session, t.size, view_time(v), 0, v.camera);
                self.prime_first(before, t, v, &u);
                // Exercise the real pipelines too, with the same first-frame
                // snapshot. The clipped raster draws alone miss RT first use.
                self.encode_snapshot(d, before, t, v, session, false);
            }
            // 07/M2 R12: C02 NoCommit -> never commit this snapshot.
            if self.s07_committable(before) {
                before.commit();
                before.wait_until_completed();
            } else {
                self.cancel_uploads(before); // 07/M2 R22: uploads never submitted
                self.s07_abandon(before);
            }
            let status = before.status();
            #[cfg(target_os = "macos")]
            let status = if status == MTLCommandBufferStatus::Completed {
                // On M5 Pro a single pass can shift the transient to the
                // second sample. Finish the second submission before using
                // its uploads and shadow keys on the presentation queue.
                self.invalidate_shadows();
                let settle = queue.new_command_buffer();
                settle.set_label("Stabilize first Mac scene");
                self.encode_snapshot(d, settle, t, v, session, false);
                if self.s07_committable(settle) {
                    settle.commit();
                    settle.wait_until_completed();
                } else {
                    self.cancel_uploads(settle); // 07/M2 R22: uploads never submitted
                    self.s07_abandon(settle);
                }
                settle.status()
            } else {
                status
            };
            eprintln!("Scene initialization {status:?} {:?}", started.elapsed());
            if status != MTLCommandBufferStatus::Completed {
                self.invalidate_shadows();
                eprintln!("Scene initialization failed, rebuilding shadows");
            }
        }
        self.encode_snapshot(d, cmd, t, v, session, true);
    }

    // This receipt is made at the pending-channel hand-off. It identifies
    // this immutable Scene only. Streamed pages and per-command products
    // have a separate observation at consumption, never a fake shared ID.
    fn gp219_static(&self) -> Option<serde_json::Value> {
        let jet=self.fleet.first()?;
        let trace=self.rt.as_ref()?.1.gp219_stamp.as_deref()?;
        let city=self.city.iter().map(|m|(m.gp219_input,m.gp219_packed)).collect::<Vec<_>>();
        let assets=self.gp219_sources.as_deref()?;
        let images=self.inputs.gp219_uploaded()?;
        let fleet=[&jet.jet,&jet.mid,&jet.proxy,&jet.outfit,&jet.deck]
            .map(|m| (m.gp219_input,m.gp219_packed));
        Some(serde_json::json!({
            "trace":trace,"world":self.gp219_world,"city":city,
            "land":[self.land.gp219_input,self.land.gp219_packed],"aircraft":fleet,
            "assets":assets,
            "images":images
        }))
    }
    pub(super) fn gp219_install(&mut self) {
        let Ok(lab)=serde_json::from_str::<serde_json::Value>(&super::lab218::meta_json()) else {return;};
        self.gp219_installed=self.gp219_static().map(|objects|Box::new(serde_json::json!({
            "content":lab["content"],"resources":lab["resources"],
            "site":"Renderer.pending.try_recv","serial":super::gp219::generation(),"objects":objects
        })));
    }
    fn gp219_leaf_inputs(&self, key: &LeafKey) -> Option<Box<serde_json::Value>> {
        let mut casters = Vec::new();
        for tile in &self.land.tiles {
            if key.contains(tile.id) {
                casters.push((tile.id, self.stream.active.get(&tile.id)?.gp219_input));
            }
        }
        Some(Box::new(serde_json::json!({
            "center": key.center.map(f32::to_bits), "clear": key.clear,
            "specialized": key.specialized, "trees": self.gp219_world[1], "casters": casters
        })))
    }

    fn gp219_snapshot(&self, u: &Uniforms, v: &View, mixed: bool) -> Option<serde_json::Value> {
        let trace = self.rt.as_ref()?.1.gp219_stamp.as_deref()?;
        let mut sources = self.gp219_sources.as_deref()?.clone();
        let installed=self.gp219_installed.as_deref()?;
        if installed["serial"].as_u64().unwrap_or(0)==0 ||
            installed["objects"]!=self.gp219_static()? {return None;}
        sources["installed"]=installed.clone();
        let jet = self.fleet.first()?;
        if u.direction[3] != 0. || u.flap[3] > 0.5 || u.seat[2] < -5.0 || u.optics[0] <= 0.5 {
            return None;
        }
        let mut active = self.stream.active.iter().map(|(key, m)| (*key, m.gp219_input)).collect::<Vec<_>>();
        active.sort_unstable_by_key(|p| p.0);
        let city = self.city.iter().map(|m| m.gp219_input).collect::<Vec<_>>();
        let mut pages=self.city.iter().skip(1).map(|m|(false,m.gp219_input)).collect::<Vec<_>>();
        pages.push((false,self.city.first()?.gp219_input));
        pages.push((true,self.land.gp219_input));
        if trace["pages"]!=serde_json::json!(pages) ||
            trace["proxy"]!=serde_json::json!(jet.proxy.gp219_input) {return None;}
        let mut resident=self.stream.active.iter().map(|(k,m)| (*k,m.gp219_packed)).collect::<Vec<_>>();
        resident.sort_unstable_by_key(|p|p.0);
        sources["packed"]=serde_json::json!({
            "city":self.city.iter().map(|m|m.gp219_packed).collect::<Vec<_>>(),
            "land":self.land.gp219_packed,"active":resident,
            "aircraft":[jet.jet.gp219_packed,jet.mid.gp219_packed,jet.proxy.gp219_packed,
                        jet.outfit.gp219_packed,jet.deck.gp219_packed]
        });
        let globals: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        let lib = self.experiment218.library;
        let time = view_time(v);
        let daylight = self.daylight.is_some() && use_daylight(time, v, true, true, u);
        let clear = self.clear_dusk.is_some() && use_clear_dusk(daylight, time, u);
        #[cfg(any(target_os = "ios", test))]
        let nocturnal = self.nocturnal.is_some() && use_night_town(time, v.quality, true, true, u);
        #[cfg(not(any(target_os = "ios", test)))]
        let nocturnal = false;
        let selected = if nocturnal { 4 } else if clear { 3 } else if daylight { 2 } else { 1 };
        if lib != selected { return None; }
        let leaves = if time.direct_sun() {
            let key = self.leaves.as_ref()?;
            let current = self.gp219_leaf_inputs(key)?;
            if key.time != time || key.center != u.leaf_center || key.specialized != daylight ||
                key.clear != clear || self.gp219_leaf.as_ref()? != &current { return None; }
            Some(current)
        } else { None };
        Some(serde_json::json!({
            "sources":sources, "foliage": leaves,
            "selection": [daylight, clear, nocturnal, mixed],
            "trace": trace, "world": self.gp219_world, "city": city, "land": self.land.gp219_input,
            "active": active, "aircraft": [jet.jet.gp219_input, jet.mid.gp219_input, jet.proxy.gp219_input,
                jet.outfit.gp219_input, jet.deck.gp219_input],
            "globals": globals, "camera": v.camera, "quality": v.quality, "period": v.period,
            "library": lib, "town": if mixed { 5 } else { lib }, "planar": self.planar_encoded,
            "uploads": self.stream.uploaded,
        }))
    }

    fn encode_snapshot(
        &mut self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        t: &Targets,
        v: &View,
        session: Option<&Session>,
        measured: bool,
    ) {
        let pass = |name: &str, color: Option<&TextureRef>, depth: Option<&TextureRef>| {
            begin_pass(cmd, name, color, depth, measured)
        };
        let time = view_time(v);
        let night = time == TimeOfDay::Night;
        let direct = time.direct_sun();
        let map = session.is_none();
        let s = v.pose;
        let eye = v.eye;
        let absolute = s.p + eye;
        let (focus, _) = s.streaming_focus(v.camera, eye);
        let quad = session.is_some_and(Session::is_quad);
        // Map and preview have no session: Arc07.
        let arc49 = session.is_some_and(Session::is_arc49);
        // Field borrow only: later passes mutate other Scene fields.
        let plane = self.fleet.get(usize::from(arc49)).unwrap_or(&self.fleet[0]);
        let cabin = !quad && !map && v.camera == 7;
        self.effects
            .prepare(d, cmd, session, s, eye, time, cabin, !v.preview);
        let hardware = self
            .rt
            .as_ref()
            .filter(|_| v.rays && v.quality != 0 && !v.preview);
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);
        let quality = if v.preview || v.quality == 0 {
            -1
        } else {
            i8::from(hardware.is_some())
        };
        let mut u = frame::make(v.vp, eye, &s, session, t.size, time, quality, v.camera);
        if self.mist_test == MistTest::Clear {
            u.aero[0] = 0.;
            u.pulse = [0.; 4];
        }
        u.canopy_origin[0] = self.block_count as f32;
        if let Some((_, accel)) = self.rt.as_ref() {
            accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);
            // Do not attempt a draw with proof buffer 11 missing. The host
            // still calls cancel_uploads and abandon on this unsubmitted cmd.
            if super::solar219::m2::proof_mode().0 && !accel.s07_committable(cmd) {
                return;
            }
        }
        let specialized = self.daylight.is_some() && use_daylight(time, v, !map, hardware.is_some(), &u);
        let pipes = self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes);
        let clear = self.clear_dusk.is_some() && use_clear_dusk(specialized, time, &u);
        let pipes = self.clear_dusk.as_ref().filter(|_| clear).unwrap_or(pipes);
        if clear {
            // Still 1 m per texel. Even on the snap boundary all receivers
            // plus a filter margin fit in the light plane (60+620+2 < 768).
            u.leaf_center = frame::leaf_center(time.sun(), absolute, 120.);
        }
        // Select once for every encoder. A night frame never creates a
        // foliage or district sunlight cache, so the daylight key stays valid.
        #[cfg(any(target_os = "ios", test))]
        let eligible_night = use_night_town(time, v.quality, !map && !v.map, hardware.is_some(), &u);
        #[cfg(any(target_os = "ios", test))]
        let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);
        let clip = planes(v.vp);
        let cutoff = if u.atmosphere[0] > 0. {
            u.atmosphere[0] * 1.35
        } else {
            f32::INFINITY
        };
        let visible = |sides: &[Vec4; 4], tile: &Tile| {
            let c = tile.center - s.p;
            (c - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides
                    .iter()
                    .all(|side| side.dot(c.extend(1.)) >= -tile.radius)
        };
        let range = |tile: &Tile, ratio: f32| {
            tile.center.distance_squared(absolute) <= (tile.reach * ratio + tile.radius).powi(2)
        };
        let proxy = if quad { &self.drone } else { &plane.proxy };
        let end = if s.act[3] > 0.01 {
            proxy.len
        } else {
            proxy.cut
        };
        // Separate the rapidly changing shock volume from the opaque
        // pass. Use the direct path for wings and allocation failure.
        // The w flag is set only after foliage bookkeeping (xyz is its origin).
        let mist = if u.pulse[0].max(u.pulse[1]).max(u.aero[0]) > 0.007 {
            mist_crop(
                v.vp * Mat4::from_quat(s.q),
                t.size,
                u.pulse[0] + u.pulse[1] <= 0.005,
            )
        } else {
            None
        };
        let shock = t.shock.as_ref().filter(|_| {
            self.mist_test == MistTest::Normal
                && u.aero[0] <= 0.006
                && eye.length() >= 24.
                && u.pulse[0] + u.pulse[1] > 0.005
                && mist.is_some()
        });
        if let (Some(layer), Some(bounds)) = (shock, mist) {
            let e = pass("Condensation", Some(layer), None);
            if let Some(gp)=&t.gp219 {gp.produced(cmd,10,layer);}
            send(e, &u);
            if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
                    gp.producer(10,&u,self.inputs.gp219_bind(e,true));
                } else { self.inputs.bind(e); }
            let [x, y, w, h] = layer_crop(bounds, t.size);
            e.set_scissor_rect(MTLScissorRect {
                x: x.into(),
                y: y.into(),
                width: w.into(),
                height: h.into(),
            });
            triangle(e, &pipes.shock, 3);
            e.end_encoding();
        }
        let e = pass("Cloud volume", Some(&t.cloud), None);
        if let Some(gp)=&t.gp219 {gp.produced(cmd,6,&t.cloud);}
        send(e, &u);
        if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
                    gp.producer(6,&u,self.inputs.gp219_bind(e,true));
                } else { self.inputs.bind(e); }
        triangle(e, &pipes.cloud, 3);
        e.end_encoding();
        let gp219_pass = t.gp219.as_ref().filter(|gp| measured && gp.requested.get());
        if !map && direct {
            let e = pass(
                "Articulated aircraft sunlight",
                None,
                Some(self.jet_depth(&u)),
            );
            e.set_depth_stencil_state(&self.shade);
            send(e, &u);
            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.produced(cmd,5,self.jet_depth(&u));
                gp.observe_pass(cmd, trace, &u, false);
            }
            if let Some(solar) = &pipes.solar {
                let sizes=self.bind_rays(e,&u);
                if let (Some(gp),Some((_,trace)))=(gp219_pass,hardware) {
                    gp.shadow_binding.set(trace.gp219_binding(u.flap[3]>0.5,u.seat[2]< -5.0,sizes));
                }
                triangle(e, solar, 3);
            } else {
                e.set_render_pipeline_state(&pipes.shadow);
                proxy.draw(e, 0..end);
            }
            e.end_encoding();
        }
        let cell = ([(focus.x / 192.).round(), (focus.z / 192.).round()], time);
        if hardware.is_none() && direct && self.cell != Some(cell) {
            let e = pass("District depth", None, Some(&self.district));
            e.set_depth_stencil_state(&self.shade);
            send(e, &u);

            let sides = planes(Mat4::from_cols_array(&u.district));
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade {
                    &pipes.facade_depth
                } else {
                    &pipes.district
                });
                subset(m, e, &m.scenery, |t| {
                    m.casters.contains(&t.far.start) && visible(&sides, t)
                });
            }
            e.end_encoding();
            self.cell = Some(cell);
        }
        if direct && quality >= 0 {
            let mut key = LeafKey {
                center: u.leaf_center,
                specialized,
                clear,
                time,
                tiles: [0; world::TILE_COUNT.div_ceil(64)],
            };
            for tile in &self.land.tiles {
                if tile.center.distance_squared(absolute) <= (tile.radius + 1250.).powi(2)
                    && self.stream.active.get(&tile.id).is_some_and(|g| !clear || g.has_trees())
                {
                    key.mark(tile.id);
                }
            }
            if self.leaves.as_ref() != Some(&key) {
                let e = pass("Foliage sunlight", None, Some(&self.foliage));
                e.set_depth_stencil_state(&self.shade);
                send(e, &u);
                if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
                    gp.producer(9,&u,self.inputs.gp219_bind(e,true));
                } else { self.inputs.bind(e); }
                e.set_render_pipeline_state(&pipes.foliage);
                if let Some(a) = &self.avenues {
                    e.set_vertex_buffer(0, Some(a), 0);
                    e.draw_primitives_instanced(TRI, 0, 12, a.length() / 44);
                }
                for tile in &self.land.tiles {
                    if key.contains(tile.id) {
                        self.stream.active[&tile.id].shadow_grove(e);
                    }
                }
                e.end_encoding();
                if t.gp219.is_some() {
                    if let Some(gp)=&t.gp219 {gp.produced(cmd,9,&self.foliage);}
                    self.gp219_leaf = self.gp219_leaf_inputs(&key);
                }
                self.leaves = Some(key);
            }
        }
        let mut sea =
            world::water::visible(&self.water, Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff)
                .peekable();
        // Match the tested 217 SEA guard. Never infer lake visibility from the planar pass.
        self.experiment218 = super::lab218::Stats::default();
        self.experiment218.library = if self.rt.as_ref().is_some_and(|(p,_)|std::ptr::eq(p,pipes)) {1}
            else if self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {2}
            else if self.clear_dusk.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {3} else {0};
        #[cfg(any(target_os = "ios", test))]
        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }
        self.experiment218.hidden_sea = self.proof218.is_some()
            && !self.full_mirror
            && !map && !v.map && !v.preview && !quad && !cabin && v.camera == 0
            && matches!(t.size,[2853,2007] | [1536,1081] | [2048,1440])
            && u.atmosphere[3] > 0.
            && sea.peek().is_some()
            && self.proof218.as_ref().is_some_and(|r|r.hidden(v.vp, eye, absolute, cutoff));
        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.experiment218.hidden_sea;
        if self.planar_encoded {
            let rev = u.mirror();
            let sides = planes(Mat4::from_cols_array(&rev.vp));
            let e = pass(
                "Planar reflection",
                Some(&t.mirror),
                Some(&t.mirror_depth),
            );
            self.bind(e, &rev, t);
            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.produced(cmd,8,&t.mirror);
                gp.observe_pass(cmd, trace, &rev, true);
            }
            e.set_depth_stencil_state(&self.opaque);
            if !self.full_mirror && !map && absolute.y >= 64. {
                self.cover.mask(
                    v.vp,
                    eye,
                    absolute,
                    night,
                    time.look().strong_waves,
                    mirror_size(t.size),
                    cutoff,
                    &mut self.rects,
                );
                for group in self.rects.chunks(200) {
                    e.set_render_pipeline_state(&pipes.covered);
                    let bytes = bytemuck::cast_slice::<_, u8>(group);
                    e.set_vertex_bytes(0, bytes.len() as u64, bytes.as_ptr().cast());
                    e.draw_primitives_instanced(TRI, 0, 6, group.len() as u64);
                }
            }
            // In daylight the ray hit already supplies the articulated reflection.
            // Night still needs the planar pass for the navigation lights.
            if !map && (hardware.is_none() || night) && sides.iter().all(|p| p.w >= -15.) {
                e.set_render_pipeline_state(&pipes.air);
                proxy.draw(e, 0..end);
            }

            for m in &self.city {
                let (opaque, clipped) = if m.facade {
                    (&pipes.facade, &pipes.facade_mirror)
                } else {
                    (&pipes.town, &pipes.mirror_land)
                };
                reflected_runs(
                    m,
                    e,
                    &m.scenery,
                    &m.above_water.scenery,
                    opaque,
                    clipped,
                    |t| visible(&sides, t) && range(t, 0.18),
                );
            }

            for (tiles, flags) in [
                (&self.land.scenery, &self.land.above_water.scenery),
                (&self.land.tiles, &self.land.above_water.tiles),
            ] {
                reflected_runs(
                    &self.land,
                    e,
                    tiles,
                    flags,
                    &pipes.ridge,
                    &pipes.mirror_ridge,
                    |t| visible(&sides, t),
                );
            }
            e.set_depth_stencil_state(&self.alpha);
            triangle(e, &pipes.sky, 3);
            e.end_encoding();
        }
        if let (Some(gp), Some(pipes)) = (&t.gp219, pipes.gp219.as_deref()) {
            #[cfg(any(target_os = "ios", test))]
            let mixed_night = eligible_night && self.night_town.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let mixed_night = false;
            #[cfg(any(target_os = "ios", test))]
            let has_town = !mixed_night || self.gp219_night.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let has_town = true;
            if gp.requested.get() && measured && has_town && !map && !v.map && !v.preview
                && !quad && !arc49 && hardware.is_some() && u.direction[3] == 0.
            {
                gp.before.set(self.gp219_snapshot(&u, v, mixed_night));
                let mut u = u;
                u.direction[3] = 219.;
                let mut gp_poses = Vec::new();
                let mut gp_upload = super::render::Uploads::default();
                let sea = world::water::visible(&self.water,
                    Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff);
                let e = begin_pass(cmd, "GP219 opaque", Some(&gp.primary), Some(&t.depth), false);

                self.bind(e, &u, t);
                e.set_fragment_texture(8, Some(&t.mirror));
        if let Some(gp)=&t.gp219 {gp.mirror_reader(&t.mirror);}
                e.set_depth_stencil_state(&self.opaque);
                let aircraft = !map && !(quad && v.camera == 0) && clip.iter().all(|a| a.w >= -15.);
                let body = if quad {
                    proxy
                } else if eye.length() > 37. {
                    &plane.mid
                } else {
                    &plane.jet
                };
                if cabin {
                    e.set_render_pipeline_state(&pipes.air);
                    plane.mid.draw(e, 0..plane.mid.glass_start);
                    e.set_render_pipeline_state(&pipes.deck);
                    e.set_front_facing_winding(MTLWinding::CounterClockwise);
                    e.set_cull_mode(MTLCullMode::Back);
                    plane.deck.draw(e, 0..plane.deck.len);
                    e.set_cull_mode(MTLCullMode::None);
                } else if aircraft {
                    if quad {
                        e.set_render_pipeline_state(&pipes.air);
                        proxy.draw(e, 0..end)
                    } else {
                        // Preserve the original depth ties when no shock is visible.
                        let shock_visible = u.pulse[0].max(u.pulse[1]) > 0.007;
                        e.set_render_pipeline_state(if shock_visible {
                            &pipes.skin
                        } else {
                            &pipes.air
                        });
                        body.draw(e, 0..body.glass_start);
                        if s.act[3] > 0.01 {
                            body.draw(e, body.cut..body.len)
                        }
                        e.set_render_pipeline_state(&pipes.air);
                        plane.outfit.draw(e, 0..plane.outfit.len);
                    }
                }

                let detail = if v.preview {
                    (0.42 * v.vp.row(1).truncate().length() / 1.73205).clamp(0.42, 1.)
                } else {
                    1.
                };
                let town = &pipes.town;
                #[cfg(any(target_os = "ios", test))]
                let town = if mixed_night {
                    self.gp219_night.as_ref().expect("GP219 checked paired town")
                } else {
                    town
                };
                for m in &self.city {
                    e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                    subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
                }
                let traffic = if map {
                    None
                } else {
                    Self::traffic(
                        &self.cars,
                        &mut gp_poses,
                        &mut gp_upload,
                        cmd,
                        d,
                        e,
                        pipes,
                        absolute,
                        s.time,
                        &clip,
                        cutoff,
                    )
                };
                e.set_render_pipeline_state(&pipes.ridge);
                subset(&self.land, e, &self.land.scenery, |t| visible(&clip, t));
                let mut fine = Vec::with_capacity(geometry::SLOTS);
                subset(&self.land, e, &self.land.tiles, |t| {
                    if !visible(&clip, t) {
                        return false;
                    }
                    if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {
                        if let Some(m) = self.stream.active.get(&t.id) {
                            fine.push((t, m));
                            return false;
                        }
                    }
                    true
                });
                e.set_render_pipeline_state(&pipes.land);
                if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
        for (_, m) in &fine {
                    m.draw(e, 0..m.cut);
                }
                e.set_render_pipeline_state(&pipes.sea);
                for i in sea {
            if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {gp.sea(&i);}
                    e.draw_indexed_primitives(
                        TRI,
                        i.len() as u64,
                        MTLIndexType::UInt32,
                        &self.grid,
                        i.start as u64 * 4,
                    );
                }
                e.set_render_pipeline_state(&pipes.grove);
                if let Some(a) = &self.avenues {
                    e.set_vertex_buffer(0, Some(a), 0);
                    e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44);
                }
                for (tile, m) in fine {
                    m.grove(e, tile, absolute);
                }
                e.set_depth_stencil_state(&self.alpha);
                triangle(e, &pipes.sky, 3);

                e.end_encoding();
                if gp_poses.len() as u64 == traffic.map_or(0, |(_, n)| n) {
                    gp.poses.set(Some(gp_poses));
                }
            }
        }
        // V3-219 observer: no state from the witness encoder flows into the main pass.
        if measured && self.v3_active && !map && !v.map && !v.preview {
            if let Some(mut probe) = self.v3_probe.take() {
                probe.pending = Some((|| {
                    if !v.vp.is_finite() || !v.rays || hardware.is_none() ||
                        geometry::v219::View::new(&u.vp,&u.origin).is_none() {
                        return Err("invalid VO camera or missing hardware RT".to_owned());
                    }
                    let mut slots = Vec::new();
                    let mut parents=Vec::new();
                    let mut expected=Vec::new();
                    let mut summary=super::v3::Summary::default();
                    let mut bad_parent = false;
                    for (page, m) in self.city.iter().enumerate() {
                        let runs=summary.page(page,m.generation219(),m.main_index_bytes219(),
                            m.scenery.iter().enumerate().filter_map(|(i,tile)| {
                                if !visible(&clip,tile) || !range(tile,1.) {return None;}
                                if page!=0 {parents.push((page,i,tile.far.clone()));}
                                Some((i,tile.far.clone(),tile.reach.to_bits()))
                            }))?;
                        expected.extend(runs.into_iter().map(|ix|super::v3::Draw {
                            object:m as *const Geometry as usize, generation:m.generation219(),
                            width:u64::from(m.main_index_bytes219()), range:ix,
                        }));
                        if page==0 && !m.facade {continue;}
                        if !m.facade || m.cuts219().is_none() {
                            return Err(format!("V3 missing cuts on page {page}"));
                        }
                        if !m.visit219(page, &u.vp, &u.origin,
                            |tile| visible(&clip, tile) && range(tile, 1.),
                            |parent, r| {
                                if page != r.page || !m.facade || parent.end > m.len ||
                                    m.scenery.get(r.tile).is_none_or(|t| t.far != parent) {
                                    bad_parent = true;
                                    return;
                                }
                                slots.push(super::v3::Slot {
                                    page, tile:r.tile, parent, first:r.first, count:r.count,
                                    bounds:r.bounds, plane:r.plane,
                                });
                            }) {
                            return Err(format!("V3 invalid visit page {page}"));
                        }
                    }
                    if bad_parent { return Err("V3 wrong parent or PSO".to_owned()); }
                    probe.issue(d, cmd, t.size, v.period, self.experiment218.library, slots, summary, expected, &parents, &self.city, pipes, &self.alpha, |e| {
                        // Same VS globals, ridge sampler, block table and lengths.
                        // No fragment execution, acceleration structure or RT lookup.
                        send(e,&u);
                        self.inputs.bind(e);
                        let sizes=hardware.unwrap().1.sizes_for(self.block_count,
                            u.flap[3]>0.5,u.seat[2]< -5.0);
                        e.set_vertex_bytes(20,12,sizes.as_ptr().cast());
                    },  )
                })());
                self.v3_probe = Some(probe);
            }
        }
        let ordinary_pipes=pipes;
        let x=t.xfull.as_ref().filter(|_|measured);
        if let Some(x)=x{
            assert!(self.xowner231(x.period).is_some_and(|p|std::ptr::eq(p,pipes)));
            assert!(!map && !v.map && !v.preview && !quad && !arc49 && v.camera==0 && v.period==x.period && v.quality==1 && v.rays && !night && !cabin && hardware.is_some());
            assert!(!self.v3_active && t.gp219.is_none() && self.rt.is_some());
            assert_eq!(super::lab218::arm(),super::lab218::Arm::F);
            x.count.set(x.count.get()+1);
        }
        let pipes=x.map_or(pipes,|x|&x.programs);
        let aux=x.filter(|x|x.aux.is_some());
        let e = if let Some(a)=aux {a.encoder(cmd,t)}else{pass("Survey and flight", Some(&t.image), Some(&t.depth))};
        self.bind(e, &u, t);
        e.set_fragment_texture(8, Some(&t.mirror));
        if let Some(gp)=&t.gp219 {gp.mirror_reader(&t.mirror);}
        if let Some(a)=aux{
            e.set_depth_stencil_state(&a.write);e.set_stencil_reference_value(0);
        }else{e.set_depth_stencil_state(&self.opaque);}
        let aircraft = !map && !(quad && v.camera == 0) && clip.iter().all(|a| a.w >= -15.);
        let body = if quad {
            proxy
        } else if eye.length() > 37. {
            &plane.mid
        } else {
            &plane.jet
        };
        if cabin {
            e.set_render_pipeline_state(&pipes.air);
            plane.mid.draw(e, 0..plane.mid.glass_start);
            e.set_render_pipeline_state(&pipes.deck);
            e.set_front_facing_winding(MTLWinding::CounterClockwise);
            e.set_cull_mode(MTLCullMode::Back);
            plane.deck.draw(e, 0..plane.deck.len);
            e.set_cull_mode(MTLCullMode::None);
        } else if aircraft {
            if quad {
                e.set_render_pipeline_state(&pipes.air);
                proxy.draw(e, 0..end)
            } else {
                // Preserve the original depth ties when no shock is visible.
                let shock_visible = u.pulse[0].max(u.pulse[1]) > 0.007;
                e.set_render_pipeline_state(if shock_visible {
                    &pipes.skin
                } else {
                    &pipes.air
                });
                body.draw(e, 0..body.glass_start);
                if s.act[3] > 0.01 {
                    body.draw(e, body.cut..body.len)
                }
                e.set_render_pipeline_state(&pipes.air);
                plane.outfit.draw(e, 0..plane.outfit.len);
            }
        }

        let detail = if v.preview {
            (0.42 * v.vp.row(1).truncate().length() / 1.73205).clamp(0.42, 1.)
        } else {
            1.
        };
        let town = &pipes.town;
        #[cfg(any(target_os = "ios", test))]
        let town = if eligible_night {
            self.night_town.as_ref().unwrap_or(town)
        } else {
            town
        };
        let v3_tap = measured && self.v3_active && self.v3_probe.as_ref().is_some_and(|p| p.pending.is_some());
        if v3_tap { geometry::v219::v3_begin(); super::v3::begin_calls(); }
        // V219 city begin
        use super::lab218::Arm;
        use geometry::v219::{self, Mode as CityMode};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let mut edges219 = false;
        if let Some(mode) = mode219.filter(|_| measured && !v.preview && !v.map && !map) {
            let cull = mode == CityMode::Cull;
            let mut audit = v219::Frame::default();
            let plan219 = (|| {
                if self.city.len() != v219::PAGES { return None; }
                let view = v219::View::new(&u.vp, &u.origin)?;
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                if cull { self.edges219.begin()?; }
                let mut counts = v219::Counts::default();
                let mut generations = [0u64; v219::PAGES];
                for (page, m) in self.city.iter().enumerate() {
                    let width = m.main_index_bytes219();
                    if !v219::layout(page, m.scenery.len(), m.len, width, m.index_bytes219(), mode)
                        || m.facade != (page != 0) { return None; }
                    let generation = m.generation219();
                    if page == 0 {
                        if generation != 0 { return None; }
                        if !cull { audit.check(0, width, 0, &m.scenery, selected, None)?; }
                        continue;
                    }
                    let table = m.cuts219()?;
                    if generations[..page].contains(&generation) { return None; }
                    generations[page] = generation;
                    let c = if cull {
                        self.edges219.plan(page, table, &m.scenery, &view, selected)?
                    } else {
                        table.audit(page, &m.scenery, mode, &view, selected, &mut audit)?
                    };
                    counts.add(c)?;
                }
                let ok = if cull { self.edges219.complete(&counts) } else { audit.valid(&counts) };
                ok.then_some(counts)
            })();
            edges219 = cull && plan219.is_some();
            let counts = plan219.unwrap_or(v219::Counts { rejected: u32::MAX, ..Default::default() });
            let stats = &mut self.experiment218;
            stats.batches = counts.batches;
            stats.rejected = counts.rejected;
            stats.selected = counts.selected;
            stats.triangles = counts.triangles;
            if !cull {
                self.receipt219 = Some(v219::Receipt::new(audit, counts, mode));
            }
        }
        // All pages, even the last one, must pass before the first city draw.
        // The original base survey always uses its own LOD and source buffer.
        if edges219 {
            let base = &self.city[0];
            e.set_render_pipeline_state(town);
            subset(base, e, &base.scenery, |t| visible(&clip, t) && range(t, detail));
            for (m, draws) in self.city[1..].iter().zip(self.edges219.pages()) {
                e.set_render_pipeline_state(&pipes.facade);
                for ix in draws { m.draw(e, ix.clone()); }
            }
        } else {
            #[cfg(all(test,target_os="macos"))]
            let routed=lab231(&self.city, e, pipes, town, aux.map(|a|u32::from(a.state!="N")), |t|visible(&clip,t) && range(t,detail),
                !map && !v.map && !v.preview && v.quality==1 && v.rays && !v3_tap && hardware.is_some(), measured);
            #[cfg(not(all(test,target_os="macos")))]
            let routed=false;
            if !routed {
                for m in &self.city {
                    e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                    subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
                }
            }
        }
        if v3_tap {
            let observed = geometry::v219::v3_end();
            let calls=super::v3::end_calls();
            if let Some(probe) = self.v3_probe.as_mut() {
                probe.check_visit(observed.as_deref(),calls.as_deref());
            }
        }
        // V219 city end
        if aux.is_some(){e.set_stencil_reference_value(0);}
        let traffic = if map {
            None
        } else {
            Self::traffic(
                &self.cars,
                &mut self.poses,
                &mut self.car_upload,
                cmd,
                d,
                e,
                pipes,
                absolute,
                s.time,
                &clip,
                cutoff,
            )
        };
        e.set_render_pipeline_state(&pipes.ridge);
        subset(&self.land, e, &self.land.scenery, |t| visible(&clip, t));
        let mut fine = Vec::with_capacity(geometry::SLOTS);
        subset(&self.land, e, &self.land.tiles, |t| {
            if !visible(&clip, t) {
                return false;
            }
            if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {
                if let Some(m) = self.stream.active.get(&t.id) {
                    fine.push((t, m));
                    return false;
                }
            }
            true
        });
        e.set_render_pipeline_state(&pipes.land);
        if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
        for (_, m) in &fine {
            m.draw(e, 0..m.cut);
        }
        e.set_render_pipeline_state(&pipes.sea);
        for i in sea {
            if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {gp.sea(&i);}
            e.draw_indexed_primitives(
                TRI,
                i.len() as u64,
                MTLIndexType::UInt32,
                &self.grid,
                i.start as u64 * 4,
            );
        }
        if let Some(gp) = &t.gp219 {
            let n = traffic.as_ref().map_or(0, |(_, n)| *n);
            if measured && gp.requested.get() {
                #[cfg(any(target_os = "ios", test))]
                let mixed = eligible_night && self.night_town.is_some();
                #[cfg(not(any(target_os = "ios", test)))]
                let mixed = false;
                gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n, &u, direct);
            }
        }
        if let Some((batch, n)) = traffic.filter(|_| night) {
            e.set_render_pipeline_state(&pipes.headlights);
            e.set_depth_stencil_state(&self.alpha);
            e.set_vertex_buffer(0, Some(&batch), 0);
            e.draw_primitives_instanced(TRI, 0, 30, n);
            e.set_depth_stencil_state(&self.opaque);
        }
        e.set_render_pipeline_state(&pipes.grove);
        if let Some(a) = &self.avenues {
            e.set_vertex_buffer(0, Some(a), 0);
            e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44);
        }
        for (tile, m) in fine {
            m.grove(e, tile, absolute);
        }
        if let Some(a)=aux{
            if let Some(resolve)=&a.resolve {
                e.set_depth_stencil_state(&a.read);
                e.set_stencil_reference_value(1);
                triangle(e,resolve,3);
                a.resolved.set(a.resolved.get()+1);
            }
            e.set_stencil_reference_value(0);
        }
        e.set_depth_stencil_state(&self.alpha);
        triangle(e, &pipes.sky, 3);
        if let Some(b) = &self.beacons {
            e.set_render_pipeline_state(&pipes.beacon);
            e.set_vertex_buffer(0, Some(b), 0);
            e.draw_primitives_instanced(TRI, 0, 6, b.length() / 16);
        }
        self.effects.waves(e, &pipes.crest, &pipes.spray);
        if aircraft && !cabin {
            e.set_render_pipeline_state(if quad { &pipes.rotor } else { &pipes.canopy });
            body.draw(
                e,
                if quad {
                    body.cut..body.len
                } else {
                    body.glass_start..body.cut
                },
            );
            if u.power[2] > 0.001 {
                triangle(e, &pipes.plume, 72)
            }
        }
        self.effects.eddies(e, &pipes.eddy);
        if let Some([x, y, w, h]) = mist {
            e.set_scissor_rect(MTLScissorRect {
                x: x.into(),
                y: y.into(),
                width: w.into(),
                height: h.into(),
            });
            if shock.is_some() {
                u.leaf_center[3] = 1.;
                send(e, &u);
            }
            triangle(e, &pipes.mist, 3);
            e.set_scissor_rect(MTLScissorRect {
                x: 0,
                y: 0,
                width: t.size[0].into(),
                height: t.size[1].into(),
            });
        }
        if cabin {
            triangle(e, &pipes.windscreen, 6 * 56 * 20);
            triangle(e, &pipes.glass, 6);
        }
        e.end_encoding();
        let pipes=ordinary_pipes;
        let e = pass("Edge AA and grade", Some(&t.color), None);
        e.set_fragment_texture(0, Some(&t.image));
        e.set_fragment_sampler_state(0, Some(&self.linear));
        triangle(e, &pipes.post, 3);
        e.end_encoding();
    }
}
// Map the main scissor to ceil-half dimensions, rounding outward even
// for odd input heights (1081 -> 541). Reserve two texels for filtering.
fn layer_crop([x, y, w, h]: [u32; 4], size: [u32; 2]) -> [u32; 4] {
    let axis = |i: u32, n: u32, length: u32| {
        let extent = length.div_ceil(2);
        let low = (i * extent / length).saturating_sub(2);
        let high = (((i + n) * extent).div_ceil(length) + 2).min(extent);
        (low, high - low)
    };
    let (x, w) = axis(x, w, size[0]);
    let (y, h) = axis(y, h, size[1]);
    [x, y, w, h]
}

#[test]
fn cropped_layer_contains_the_full_filter_footprint() {
    for len in [1u32, 3, 1536, 1081, 2007, 2853] {
        let target = len.div_ceil(2);
        for start in 0..len {
            for run in [1, (len - start).min(317), len - start] {
                let [lo, _, w, _] = layer_crop([start, start, run, run], [len, len]);
                assert!(w > 0 && lo + w <= target);
                for pixel in [start, start + run - 1] {
                    let sample = (pixel as f64 + 0.5) * target as f64 / len as f64 - 0.5;
                    assert!(lo <= sample.floor().max(0.) as u32);
                    assert!(lo + w > (sample.ceil() as u32).min(target - 1));
                }
            }
        }
    }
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

#[test]
fn mirrors_scale_monotonically() {
    assert_eq!(mirror_size([1536, 960]), [768, 480]);
    assert_eq!(mirror_size([2112, 1320]), [1056, 660]);
    assert_eq!(mirror_size([2560, 4096]), [960, 1536]);
    let mut last = 0;
    for n in 1..=8192 {
        let current = mirror_size([n, n])[0];
        assert!(current >= last && current <= 1536);
        last = current;
    }
}

// SEA-sea_proof-v1 · bench/render025/SEA. Proves from the static terrain
// posts and the camera alone that no sea_fs fragment can pass the main depth
// test. Only sea_fs samples the planar mirror, so a proved frame may skip the
// "Planar reflection" encoder. Every doubt returns false and keeps the pass.
// Dynamic objects only add occluders and are ignored. The proof never uses
// the previous frame, a camera id or a fixed location.
pub(super) mod sea_proof {
    use glam::{Mat4, Vec2, Vec3, Vec4};
    use std::cell::RefCell;
    use std::f32::consts::{FRAC_PI_2, FRAC_PI_4, PI, TAU};

    // Same definitions as world::{NODES, SPAN}.
    const NODES: usize = sky_world::relief::NODES;
    const SPAN: f32 = sky_world::HALF_EXTENT as f32;
    // world::water patches bound every displaced sea vertex by |y| <= 3.5 m
    // (sea_vs reaches 3.334 m). sea_vs never moves vertices in x or z.
    const WAVE: f32 = 3.5;
    // sea_vs grid_axis(+-1) = 65 + 850 + 35000 m, centred on the camera.
    const GRID: f32 = 35916.;
    // Base cell: 4 x 4 survey intervals (64 m). Fallback (32 m) and fine
    // (16 m) terrain triangles both interpolate posts inside one base cell,
    // so the minimum post bounds the rendered surface from below unless a
    // 16 m interval is refined to the 2 m shoreline patch (then unknown).
    const STEP: usize = 4;
    const CELL: f32 = 16. * STEP as f32;
    // Cells whose lowest post is not above this are left unknown, which
    // also skips the refinement query for coasts and the sea floor.
    const FLOOR: f32 = 8.;
    // Screen cells, adaptive split depth and tested ray heights.
    const W: usize = 64;
    const H: usize = 48;
    const DEPTH: u32 = 3;
    const LEVELS: usize = 8;
    // Horizon profile: azimuth bins and geometric distance rings.
    const BINS: usize = 360;
    const RING0: f32 = 24.;
    const RATIO: f32 = 1.08;

    fn refines(h: &[f32], x: usize, z: usize) -> bool {
        let k = z * NODES + x;
        sky_world::relief::refine(
            x as f32 * 16. - SPAN,
            z as f32 * 16. - SPAN,
            [h[k], h[k + 1], h[k + NODES], h[k + NODES + 1]],
        )
    }

    pub(crate) struct Relief {
        heights: &'static [f32],
        // (side, lower bounds); level 0 is the 64 m grid, then 2 x 2 minima.
        // NEG_INFINITY marks unknown or outside cells.
        pyramid: Vec<(usize, Vec<f32>)>,
    }

    impl Relief {
        pub(crate) fn new(heights: &'static [f32]) -> Self {
            let side = (NODES - 1) / STEP;
            let mut base = vec![f32::NEG_INFINITY; side * side];
            if heights.len() == NODES * NODES {
                let threads = std::thread::available_parallelism()
                    .map_or(2, usize::from)
                    .clamp(1, 6);
                let rows = side.div_ceil(threads);
                std::thread::scope(|scope| {
                    for (k, chunk) in base.chunks_mut(rows * side).enumerate() {
                        scope.spawn(move || {
                            for (r, row) in chunk.chunks_mut(side).enumerate() {
                                let z0 = (k * rows + r) * STEP;
                                for (i, out) in row.iter_mut().enumerate() {
                                    let x0 = i * STEP;
                                    let mut low = f32::INFINITY;
                                    for z in z0..=z0 + STEP {
                                        for x in x0..=x0 + STEP {
                                            low = low.min(heights[z * NODES + x]);
                                        }
                                    }
                                    // NaN and low cells stay unknown.
                                    if !(low > FLOOR) || !low.is_finite() {
                                        continue;
                                    }
                                    let refined = (z0..z0 + STEP)
                                        .any(|z| (x0..x0 + STEP).any(|x| refines(heights, x, z)));
                                    if !refined {
                                        *out = low;
                                    }
                                }
                            }
                        });
                    }
                });
            }
            let mut pyramid = vec![(side, base)];
            loop {
                let (s, prev) = pyramid.last().unwrap();
                let s = *s;
                if s <= 1 {
                    break;
                }
                let n = s.div_ceil(2);
                let mut next = vec![f32::NEG_INFINITY; n * n];
                for j in 0..n {
                    for i in 0..n {
                        let mut m = f32::INFINITY;
                        for (dx, dz) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                            let (x, z) = (2 * i + dx, 2 * j + dz);
                            m = m.min(if x < s && z < s { prev[z * s + x] } else { f32::NEG_INFINITY });
                        }
                        next[j * n + i] = m;
                    }
                }
                pyramid.push((n, next));
            }
            Self { heights, pyramid }
        }

        // Lower bound of the rendered terrain over a world x/z box. Uses a
        // superset of cells, so the result never exceeds the true minimum.
        pub(crate) fn lowest(&self, lo: Vec2, hi: Vec2) -> f32 {
            if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
                return f32::NEG_INFINITY;
            }
            let side = self.pyramid[0].0 as f32;
            let a = (lo + SPAN) / CELL;
            let b = (hi + SPAN) / CELL;
            if a.min_element() < 0. || b.max_element() >= side {
                return f32::NEG_INFINITY;
            }
            let (mut a, mut b) = (a.as_uvec2(), b.as_uvec2());
            for (s, data) in &self.pyramid {
                if b.x - a.x <= 3 && b.y - a.y <= 3 {
                    let mut m = f32::INFINITY;
                    for z in a.y..=b.y {
                        for x in a.x..=b.x {
                            m = m.min(data[z as usize * s + x as usize]);
                        }
                    }
                    return m;
                }
                a /= 2;
                b /= 2;
            }
            f32::NEG_INFINITY
        }

        // The eye must be above the rendered surface. Within +-96 m every
        // post is 32 m lower and no interval is refined, so any terrain
        // crossing is at least 32 m away (beyond the 0.55 m near plane).
        fn clear(&self, eye: Vec3) -> bool {
            if self.heights.len() != NODES * NODES {
                return false;
            }
            let lo = ((Vec2::new(eye.x, eye.z) - 96. + SPAN) / 16.).floor();
            let hi = ((Vec2::new(eye.x, eye.z) + 96. + SPAN) / 16.).ceil();
            if lo.min_element() < 0. || hi.max_element() > (NODES - 1) as f32 {
                return false;
            }
            let (lo, hi) = (lo.as_uvec2(), hi.as_uvec2());
            for z in lo.y..=hi.y {
                for x in lo.x..=hi.x {
                    if !(self.heights[z as usize * NODES + x as usize] < eye.y - 32.) {
                        return false;
                    }
                }
            }
            for z in lo.y..hi.y {
                for x in lo.x..hi.x {
                    if refines(self.heights, x as usize, z as usize) {
                        return false;
                    }
                }
            }
            true
        }

        /// `vp`, `local`: main-pass matrix and camera in its coordinates (as
        /// Cover::mask). `eye`: world camera. `cutoff`: Scene terrain range.
        pub(crate) fn hidden(&self, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {
            if !vp.is_finite()
                || !local.is_finite()
                || !eye.is_finite()
                || cutoff.is_nan()
                || cutoff <= 0.
                || eye.y < 64.
                || local.length_squared() > 256. * 256.
                || !self.clear(eye)
            {
                return false;
            }
            let inv = vp.inverse();
            // Homogeneous w is affine in screen x,y. Require a finite,
            // front-facing perspective ray across the entire clip rectangle.
            if !inv.is_finite() { return false; }
            for x in [-1., 1.] {
                for y in [-1., 1.] {
                    let h = inv * Vec4::new(x,y,0.5,1.);
                    if !h.is_finite() || h.w <= 0. { return false; }
                }
            }
            let dir = |x: f32, y: f32| {
                let h = inv * Vec4::new(x, y, 0.5, 1.);
                h.truncate() - local * h.w
            };
            let d = dir(0., 0.);
            if !d.is_finite() || !(0.98..1.02).contains(&d.length()) {
                return false;
            }
            let p = Probe {
                d,
                dx: dir(1., 0.) - d,
                dy: dir(0., 1.) - d,
                eye,
                cutoff: cutoff * 0.999,
                levels: std::array::from_fn(|k| {
                    let t = (LEVELS - 1 - k) as f32 / (LEVELS - 1) as f32;
                    WAVE + 1.5 + (eye.y - 40. - WAVE - 1.5) * t * t.sqrt()
                }),
                bins: RefCell::new(vec![None; BINS]),
            };
            if !p.dx.is_finite() || !p.dy.is_finite() {
                return false;
            }
            // Every test only gets easier for a smaller cell, so one
            // unprovable single ray rejects the frame early (open sea).
            for j in 0..=12 {
                for i in 0..=16 {
                    let v = p.d + p.dx * (i as f32 / 8. - 1.) + p.dy * (j as f32 / 6. - 1.);
                    if !self.proved(&p, &[v; 4]) {
                        return false;
                    }
                }
            }
            // A margin of 0.002 NDC covers raster rounding at the edges.
            let (sx, sy) = (2.004 / W as f32, 2.004 / H as f32);
            for j in 0..H {
                for i in 0..W {
                    let x = -1.002 + i as f32 * sx;
                    let y = -1.002 + j as f32 * sy;
                    if !self.cell(&p, x, y, sx, sy, DEPTH) {
                        return false;
                    }
                }
            }
            true
        }

        fn cell(&self, p: &Probe, x: f32, y: f32, sx: f32, sy: f32, depth: u32) -> bool {
            let at = |u: f32, v: f32| p.d + p.dx * u + p.dy * v;
            let c = [at(x, y), at(x + sx, y), at(x, y + sy), at(x + sx, y + sy)];
            if self.proved(p, &c) {
                return true;
            }
            if depth == 0 {
                return false;
            }
            let (hx, hy) = (sx * 0.5, sy * 0.5);
            self.cell(p, x, y, hx, hy, depth - 1)
                && self.cell(p, x + hx, y, hx, hy, depth - 1)
                && self.cell(p, x, y + hy, hx, hy, depth - 1)
                && self.cell(p, x + hx, y + hy, hx, hy, depth - 1)
        }

        // Directions are affine across the screen, so every ray of the cell
        // is a positive combination of the four corners.
        fn proved(&self, p: &Probe, c: &[Vec3; 4]) -> bool {
            // 1. Every ray rises: it never reaches the sea band.
            if c.iter().all(|v| v.y > 0.) {
                return true;
            }
            // 2. Every ray reaches y = WAVE outside the sea grid. a.v is a
            // linear minorant of max(|x|, |z|), so corners bound the cell.
            let lift = p.eye.y - WAVE;
            if [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z]
                .iter()
                .any(|a| c.iter().all(|v| GRID * -v.y < lift * a.dot(*v)))
            {
                return true;
            }
            // 3. Every ray is below drawn terrain at one height h > WAVE.
            // It is above the sea band before that point and behind
            // terrain after it. Projective extrema lie at the corners.
            if !c.iter().all(|v| v.y < -1e-6) {
                return self.profiled(p, c);
            }
            let xz = Vec2::new(p.eye.x, p.eye.z);
            for &h in &p.levels {
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                for v in c {
                    let q = Vec2::new(v.x, v.z) * ((p.eye.y - h) / -v.y);
                    lo = lo.min(q);
                    hi = hi.max(q);
                }
                // Scene draws terrain tiles within `cutoff` of the camera.
                let far = lo.abs().max(hi.abs()).extend(p.eye.y - h).length();
                if !(far < p.cutoff) {
                    continue;
                }
                if self.lowest(xz + lo - 2., xz + hi + 2.) > h + 0.5 {
                    return true;
                }
            }
            self.profiled(p, c)
        }

        // 4. Horizon profile. Each ray's slope s = -y/|xz| and azimuth lie in
        // bounds taken from the corners (y and q.u linear, |q| convex). A ray
        // of a bin is blocked by ring [r0, r1] when a point at d in the ring
        // has WAVE < eye.y - s d < lb, i.e. (eye.y-lb)/r1 < s < (eye.y-WAVE)/r0.
        fn profiled(&self, p: &Probe, c: &[Vec3; 4]) -> bool {
            let mid = Vec2::new(c.iter().map(|v| v.x).sum(), c.iter().map(|v| v.z).sum());
            if !(mid.length() > 1e-4) {
                return false;
            }
            let u = mid.normalize();
            let base = u.y.atan2(u.x);
            let (mut low, mut up) = (f32::INFINITY, 0f32);
            let (mut ya, mut yb) = (f32::INFINITY, f32::NEG_INFINITY);
            let (mut amin, mut amax) = (0f32, 0f32);
            for v in c {
                let q = Vec2::new(v.x, v.z);
                low = low.min(q.dot(u));
                up = up.max(q.length());
                ya = ya.min(-v.y);
                yb = yb.max(-v.y);
                let mut a = q.y.atan2(q.x) - base;
                if a > PI {
                    a -= TAU;
                } else if a <= -PI {
                    a += TAU;
                }
                amin = amin.min(a);
                amax = amax.max(a);
            }
            // Corners in one open half-plane: the cone is convex and narrow.
            if !(low > 1e-4) || !(amax - amin < 1.4) || !up.is_finite() {
                return false;
            }
            let s1 = if yb > 0. { yb / low } else { yb / up };
            let s0 = if ya > 0. { ya / up } else { ya / low };
            if !(s1 > 0.) {
                return s1 <= 0.;
            }
            let step = TAU / BINS as f32;
            let first = ((base + amin - 1e-4 + PI) / step).floor() as i64;
            let last = ((base + amax + 1e-4 + PI) / step).floor() as i64;
            let mut bins = p.bins.borrow_mut();
            for k in first..=last {
                let b = k.rem_euclid(BINS as i64) as usize;
                if bins[b].is_none() {
                    bins[b] = Some(self.coverage(p, b));
                }
                let ok = bins[b]
                    .as_ref()
                    .unwrap()
                    .iter()
                    .any(|&(a, z)| a < s0 && s1 < z);
                if !ok {
                    return false;
                }
            }
            true
        }

        // Merged open slope intervals blocked for every ray of bin b.
        fn coverage(&self, p: &Probe, b: usize) -> Vec<(f32, f32)> {
            let step = TAU / BINS as f32;
            let f0 = -PI + b as f32 * step - 1e-4;
            let f1 = -PI + (b + 1) as f32 * step + 1e-4;
            let lift = p.eye.y - WAVE;
            let cheb = |f: f32| f.cos().abs().max(f.sin().abs());
            let mut cmin = cheb(f0).min(cheb(f1));
            for k in -4..=4 {
                let a = FRAC_PI_4 + k as f32 * FRAC_PI_2;
                if a > f0 && a < f1 {
                    cmin = cmin.min(cheb(a));
                }
            }
            // Rays reaching y = WAVE beyond the sea grid, and all rising rays.
            let mut iv = vec![(f32::NEG_INFINITY, lift * cmin / GRID * 0.999)];
            let (u0, u1) = (Vec2::new(f0.cos(), f0.sin()), Vec2::new(f1.cos(), f1.sin()));
            let xz = Vec2::new(p.eye.x, p.eye.z);
            let mut r0 = RING0;
            while r0 < GRID * std::f32::consts::SQRT_2 {
                let r1 = r0 * RATIO;
                // Scene draws terrain tiles within `cutoff`; every point of
                // the ray before y = WAVE is within hypot(r1, lift).
                if !(r1.hypot(lift) < p.cutoff) {
                    break;
                }
                let n = ((r1 - r0) / (r1 * (f1 - f0)).max(48.)).ceil().clamp(1., 4.) as usize;
                let mut lb = f32::INFINITY;
                for i in 0..n {
                    let ra = r0 + (r1 - r0) * i as f32 / n as f32;
                    let rb = r0 + (r1 - r0) * (i + 1) as f32 / n as f32;
                    let mut lo = (u0 * ra).min(u0 * rb).min(u1 * ra).min(u1 * rb);
                    let mut hi = (u0 * ra).max(u0 * rb).max(u1 * ra).max(u1 * rb);
                    for k in -2..=2 {
                        let a = k as f32 * FRAC_PI_2;
                        if a > f0 && a < f1 {
                            let q = Vec2::new(a.cos(), a.sin()) * rb;
                            lo = lo.min(q);
                            hi = hi.max(q);
                        }
                    }
                    lb = lb.min(self.lowest(xz + lo - 2., xz + hi + 2.));
                    if !(lb > WAVE + 0.5) {
                        break;
                    }
                }
                if lb > WAVE + 0.5 {
                    let a = (p.eye.y - lb) / r1;
                    iv.push((a + a.abs() * 1e-4 + 1e-7, lift / r0 * (1. - 1e-4)));
                }
                r0 = r1;
            }
            iv.sort_by(|x, y| x.0.total_cmp(&y.0));
            let mut out: Vec<(f32, f32)> = Vec::with_capacity(iv.len());
            for (a, z) in iv {
                if !(a < z) {
                    continue;
                }
                match out.last_mut() {
                    Some(last) if a < last.1 => last.1 = last.1.max(z),
                    _ => out.push((a, z)),
                }
            }
            out
        }
    }

    struct Probe {
        d: Vec3,
        dx: Vec3,
        dy: Vec3,
        eye: Vec3,
        cutoff: f32,
        levels: [f32; LEVELS],
        bins: RefCell<Vec<Option<Vec<(f32, f32)>>>>,
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        fn relief(h: f32) -> Relief {
            let heights: &'static [f32] = Box::leak(vec![h; NODES * NODES].into_boxed_slice());
            Relief::new(heights)
        }
        // Camera at the origin of the matrix coordinates (local = 0).
        fn view(_eye: Vec3, pitch: f32) -> Mat4 {
            let fwd = glam::Quat::from_rotation_x(pitch.to_radians()) * Vec3::NEG_Z;
            Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1.42, 0.55)
                * Mat4::look_at_rh(Vec3::ZERO, fwd, Vec3::Y)
        }
        #[test]
        fn sky_is_hidden_and_flat_sea_is_not() {
            let low = relief(-20.);
            let eye = Vec3::new(100., 800., 200.);
            assert!(low.hidden(view(eye, 60.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(!low.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(!low.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::NAN));
            assert!(!low.hidden(view(eye, 60.), Vec3::ZERO, Vec3::splat(f32::NAN), 1e9));
        }
        #[test]
        fn plateau_hides_until_eye_or_range_fails() {
            let high = relief(600.);
            let eye = Vec3::new(100., 900., 200.);
            // Lowest ray 40 + 21.5 deg down meets the plateau within 300 m.
            assert!(high.hidden(view(eye, -40.), Vec3::ZERO, eye, f32::INFINITY));
            // Horizon in view: a 600 m plateau blocks every ray before the
            // world edge that could reach the sea grid (slope > 0.0121 vs
            // grid miss below 0.0249). A 100 m plateau leaves slopes
            // 0.025..0.032 reaching sea beyond the edge: keep the pass.
            assert!(high.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            let flat = relief(100.);
            assert!(!flat.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(flat.hidden(view(eye, -40.), Vec3::ZERO, eye, f32::INFINITY));
            // Terrain beyond cutoff is not drawn.
            assert!(!high.hidden(view(eye, -40.), Vec3::ZERO, eye, 200.));
            // Eye below the surface, or too close above it.
            let under = Vec3::new(100., 620., 200.);
            assert!(!high.hidden(view(under, -40.), Vec3::ZERO, under, f32::INFINITY));
        }
        #[test]
        fn lowest_is_conservative_and_rejects_outside() {
            let r = relief(50.);
            assert_eq!(r.lowest(Vec2::splat(-SPAN - 1.), Vec2::ZERO), f32::NEG_INFINITY);
            assert_eq!(r.lowest(Vec2::ZERO, Vec2::splat(SPAN)), f32::NEG_INFINITY);
            assert_eq!(r.lowest(Vec2::splat(f32::NAN), Vec2::ZERO), f32::NEG_INFINITY);
            assert!(r.lowest(Vec2::ZERO, Vec2::splat(5000.)) <= 50.);
        }
    }
}

impl Scene {
    pub(super) fn v3_city(&self)->&[Geometry]{ &self.city }
    pub(super) fn v3_close(&mut self,why:&str) {
        self.v3_active=false;
        if let Some(mut probe)=self.v3_probe.take() {probe.fail(why);}
        super::v3::abort(why);
        if let Some((p,_))=self.rt.as_mut(){p.v3_depth=None; }
        for p in self.daylight.iter_mut().chain(self.clear_dusk.iter_mut()) {
            p.v3_depth=None; 
        }
        #[cfg(any(target_os = "ios", test))]
        if let Some(p)=self.nocturnal.as_mut(){p.v3_depth=None; }
    }
}

// Entire file is confined to a non-shipping, offline, unit-test copy.
#[cfg(all(test, target_os="macos"))]
pub(super) struct Lab231 {
    mode: String,
    capture: bool,
    pub uses: usize,
    pub switches: usize,
    pub pages: usize,
    pub frames: usize,
    pub trace: Vec<(usize,u32,u32,u32,bool)>,
    pub source: &'static str,
    pub profile: u8,
}
#[cfg(all(test, target_os="macos"))]
thread_local! {
    static LAB: std::cell::RefCell<Option<Lab231>> = const { std::cell::RefCell::new(None) };
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn arm231(mode:&str,capture:bool) {
    assert!(matches!(mode,"F"|"TILE"|"HLP"|"P1A"|"P1B"));
    LAB.with(|a|{
        assert!(a.borrow().is_none());
        *a.borrow_mut()=Some(Lab231{mode:mode.to_string(),capture,uses:0,switches:0,pages:0,
            frames:0,trace:Vec::with_capacity(1024),source:"",profile:0});
    });
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn retire231()->Lab231 {LAB.with(|a|a.borrow_mut().take().unwrap())}
#[cfg(all(test, target_os="macos"))]
fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef, mark:Option<u32>,
          select:impl Fn(&Tile)->bool, enabled:bool,measured:bool)->bool {
    LAB.with(|cell|{
        let mut borrow=cell.borrow_mut();
        let Some(r)=borrow.as_mut() else {return false};
        assert!(enabled && city.len()==23);
        if measured {assert_eq!(r.frames,0); r.frames+=1;}
        // First-use initialization uses the same PSO, but no initialization sample enters the trace.
        if !measured {assert_eq!(r.frames,0);}
        let extra=matches!(r.mode.as_str(),"HLP"|"P1A"|"P1B");
        assert_eq!(extra,pipes.option231.is_some());
        if let Some((tag,lib,src,_))=pipes.option231.as_ref(){
            assert_eq!(*tag, if r.mode=="HLP" {"HLP"} else {"FC"});
            r.source=src;r.profile=*lib;
        }
        let mut prev=None;
        for (page,m) in city.iter().enumerate() {
            assert_eq!(m.facade,page!=0);
            if page==0 {
                e.set_render_pipeline_state(town);
                subset(m,e,&m.scenery,&select);continue
            }
            if page==1 {if let Some(m)=mark {e.set_stencil_reference_value(m);}}
            let alt=match r.mode.as_str() {
                "P1A"=>(13..=17).contains(&page),
                "P1B"=>page!=19,
                "HLP"=>true,
                "F"|"TILE"=>false,
                _=>unreachable!(),
            };
            r.pages+=1;
            if prev.is_some_and(|v|v!=alt){r.switches+=1;}
            prev=Some(alt);
            let chosen=if alt {&pipes.option231.as_ref().unwrap().3} else {&pipes.facade};
            e.set_render_pipeline_state(chosen);
            let split=r.mode=="TILE";
            let mut emit=|ix:Range<u32>| {
                if ix.is_empty(){return}
                assert!(ix.start%3==0 && ix.end%3==0 && ix.end<=m.len);
                m.draw(e,ix.clone());
                if alt {r.uses+=1}
                if measured && r.capture { r.trace.push((page,ix.start,ix.end,m.main_index_bytes219(),alt)); }
            };
            let mut ix=0..0;
            for t in m.scenery.iter().filter(|t|select(t)) {
                if split {emit(t.far.clone());continue}
                if ix.end != t.far.start {
                    emit(ix);ix=t.far.clone()
                } else {ix.end=t.far.end;}
            }
            emit(ix);
        }
        assert_eq!(r.pages,22);
        assert!(r.switches<=2);
        if !measured {r.uses=0;r.switches=0;r.pages=0;}
        true
    })
}

#[cfg(all(test,target_os="macos"))]
impl Targets {
    pub(super) fn inputs231(&self)->[(&'static str,&TextureRef);2] {
        [("main",&self.image),("planar",&self.mirror)]
    }
}

#[cfg(all(test,target_os="macos"))]
struct XFull231 {
    state:String,
    programs:Programs,
    resolve:Option<RenderPipelineState>,
    aux:Option<[Texture;5]>,
    write:DepthStencilState,
    read:DepthStencilState,
    count:std::cell::Cell<u32>,
    resolved:std::cell::Cell<u32>,
    period:u8,
    arm:&'static str,
    resolve_sha:String,
    store_sha:String,
}
#[cfg(all(test,target_os="macos"))]
impl Scene {
    /// The F program set that encode() selects for a clear period. X variants replace this one only.
    fn xowner231(&self,period:u8)->Option<&Programs> {
        match period {0=>self.daylight.as_ref(),1=>self.clear_dusk.as_ref(),_=>None}
    }
}
/// Read back after a completed frame. Every field was checked against the bound pipelines.
#[cfg(all(test,target_os="macos"))]
pub(super) struct XEvidence231<'a> {
    pub applied:u32,
    pub store_sha:&'a str,
    pub arm:&'a str,
    pub resolve_sha:&'a str,
}
#[cfg(all(test,target_os="macos"))]
impl Targets {
    pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,period:u8,kind:&str,arm:&'static str){
        assert!(self.xfull.is_none() && self.size==[1536,1081]);
        assert!(s.supports_rt() && s.daylight.is_some());
        if kind=="F" {assert_eq!(arm,"none");return}
        let super::pipeline::XBuild231{programs,resolve,arm,resolve_sha,store_sha}=
            s.xowner231(period).expect("library of the period").xfull231(d,period,kind,arm).unwrap();
        let rgba=MTLPixelFormat::RGBA32Float;
        let aux=(kind!="B").then(||[rgba,rgba,rgba,MTLPixelFormat::RG32Float,MTLPixelFormat::Depth32Float_Stencil8].map(|format|{
            let td=TextureDescriptor::new();
            td.set_width(1536); td.set_height(1081);
            td.set_pixel_format(format);
            td.set_usage(MTLTextureUsage::RenderTarget);
            td.set_storage_mode(MTLStorageMode::Memoryless);
            d.new_texture(&td)
        }));
        let ds=|screen:bool|{
            let dd=DepthStencilDescriptor::new();
            dd.set_depth_write_enabled(!screen);
            dd.set_depth_compare_function(if screen{MTLCompareFunction::Always}else{MTLCompareFunction::GreaterEqual});
            let s=StencilDescriptor::new();
            s.set_stencil_compare_function(if screen{MTLCompareFunction::Equal}else{MTLCompareFunction::Always});
            s.set_depth_stencil_pass_operation(if screen{MTLStencilOperation::Keep}else{MTLStencilOperation::Replace});
            dd.set_front_face_stencil(Some(&*s));
            dd.set_back_face_stencil(Some(&*s));
            d.new_depth_stencil_state(&dd)
        };
        self.xfull=Some(XFull231{state:kind.into(),programs,resolve,aux,write:ds(false),read:ds(true),count:std::cell::Cell::new(0),
            resolved:std::cell::Cell::new(0),period,arm,resolve_sha,store_sha});
    }
    pub(super) fn full_evidence(&self,period:u8,kind:&str,arm:&str)->XEvidence231<'_>{
        use super::pipeline::{xentry231,X_SHA231};
        if kind=="F"{
            assert!(self.xfull.is_none() && arm=="none");
            return XEvidence231{applied:0,store_sha:"none",arm:"none",resolve_sha:"none"}
        }
        let x=self.xfull.as_ref().unwrap();
        assert_eq!(x.state,kind);
        assert_eq!(x.resolve.is_some(),matches!(kind,"D"|"N"));
        assert_eq!(x.aux.is_some(),kind!="B");
        assert_eq!(x.arm,arm);
        assert_eq!(x.period,period);
        let pins=&X_SHA231[usize::from(period)];
        assert_eq!(x.store_sha,pins[0]);
        let facade=match kind {"B"=>"facade_fs","C"=>"x2_facade_fs60",_=>"x2_store60"};
        assert_eq!(x.programs.facade.label(),format!("xfull-{kind}-facade_vs-{facade}"));
        let (entry,digest)=match xentry231(x.arm) {
            None=>(None,"none"),
            Some((entry,slot))=>(Some(entry),pins[slot]),
        };
        assert_eq!(x.resolve_sha,digest);
        assert_eq!(x.resolve.as_ref().map(|p|p.label().to_string()),
            entry.map(|name|format!("xfull-{kind}-x2_screen-{name}")));
        assert_eq!(x.resolved.get(),if entry.is_some(){x.count.get()}else{0});
        XEvidence231{applied:x.count.get(),store_sha:&x.store_sha,arm:x.arm,resolve_sha:&x.resolve_sha}
    }
}
#[cfg(all(test,target_os="macos"))]
impl XFull231{
    fn encoder<'a>(&self,cmd:&'a CommandBufferRef,t:&Targets)->&'a Encoder{
        let pics=self.aux.as_ref().unwrap();
        let rp=RenderPassDescriptor::new();
        for (i,tgt) in [&t.image,&pics[0],&pics[1],&pics[2],&pics[3]].into_iter().enumerate(){
            let a=rp.color_attachments().object_at(i as u64).unwrap();
            a.set_texture(Some(tgt));a.set_load_action(MTLLoadAction::Clear);
            a.set_clear_color(MTLClearColor::new(0.,0.,0.,if i==0{1.}else{0.}));
            a.set_store_action(if i==0{MTLStoreAction::Store}else{MTLStoreAction::DontCare});
        }
        let z=rp.depth_attachment().unwrap();
        z.set_texture(Some(&pics[4]));z.set_clear_depth(0.);
        z.set_load_action(MTLLoadAction::Clear);z.set_store_action(MTLStoreAction::DontCare);
        let st=rp.stencil_attachment().unwrap();
        st.set_texture(Some(&pics[4]));st.set_clear_stencil(0);
        st.set_load_action(MTLLoadAction::Clear);st.set_store_action(MTLStoreAction::DontCare);
        super::review::observe(rp,"Survey and flight");
        super::stages::attach(rp,"Survey and flight");
        let e=cmd.new_render_command_encoder(rp);
        e.set_label("Survey and flight");
        e
    }
}
