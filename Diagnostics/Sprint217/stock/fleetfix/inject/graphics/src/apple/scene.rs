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

/// FleetFix R2. RT for this frame needs the selected type's own BLAS. The
/// first refusal per process is logged with the type; the build log already
/// carries the failure reason ("RT OFF for Arc49 only").
fn rt_for_type(ok: bool, quad: bool, arc49: bool) -> bool {
    use std::sync::atomic::{AtomicBool, Ordering};
    static LOGGED: AtomicBool = AtomicBool::new(false);
    if !ok && !LOGGED.swap(true, Ordering::Relaxed) {
        let name = if quad { "Quad" } else if arc49 { "Arc49" } else { "Arc07" };
        eprintln!("SkyArc A1 RT OFF while {name} selected • no BLAS for this type");
    }
    ok
}
/// FleetFix R1. true: the seat uniform (shader gate + BLAS choice) follows the
/// Session that already picks the raster mesh. false: Build 217 (pose.arc49).
const FLEET_SINGLE_SOURCE: bool = true;

/// ON8 B2. true: district shadow casters are chosen by the light-box side
/// planes only, which the (focus cell, time) cache key fully determines.
/// false: FleetFix/217 (also cut by camera distance and visibility, which
/// the key does not hold, so a cache hit could reuse a short caster set).
const DISTRICT_LIGHT_ONLY: bool = true;

/// Tile (camera-relative centre `c`) overlaps the district light box.
fn district_caster(sides: &[Vec4; 4], c: Vec3, radius: f32) -> bool {
    sides.iter().all(|side| side.dot(c.extend(1.)) >= -radius)
}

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
        let bake = Bake::Survey;
        let can_trace = ray::supported(d);
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut city = world::map_settlements(true, bake, Some(127));
        let mut pages = vec![];
        world::kovik::districts(&mut city, |m| {
            if let Some(b) = builder.as_mut() {
                b.add(&m, false)
            }
            pages.push(Geometry::district(d, m));
        });
        let mut pages = pages.into_iter().collect::<Result<Vec<_>, _>>()?;
        if let Some(b) = builder.as_mut() {
            b.add(&city, false)
        }
        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));
        let avenues = buffer(d, bytemuck::cast_slice(&city.street_trees));
        let mut blocks = city.reflection_grid();
        let block_count = blocks.len();
        pages.insert(0, Geometry::upload(d, city)?);
        let (terrain, heights) = world::terrain_for(bake);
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
                    let old = Programs::night_town(d).map_err(|error| {
                        eprintln!("SkyArc night town using regular hardware RT: {error}");
                    }).ok();
                    (None, old)
                }
            })
        } else {
            (None, None)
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
        Ok(Self {
            mist_test: MistTest::Normal,
            full_mirror: false,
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
    /// FleetFix R2: RT exists for this airframe type's own BLAS.
    pub fn supports_rt_for(&self, quad: bool, arc49: bool) -> bool {
        self.rt.as_ref().is_some_and(|rt| rt.1.traces(quad, arc49))
    }
    // While the camera is stationary, accept completed uploads without
    // submitting frames. Present once when the new terrain set has settled.
    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }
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
        self.inputs.bind(e);
        for (slot, t) in [
            (5, self.jet_depth(u)),
            (6, &targets.cloud),
            (7, &self.district),
            (9, &self.foliage),
            (10, targets.shock.as_ref().unwrap_or(&targets.cloud)),
        ] {
            e.set_fragment_texture(slot, Some(t));
        }
        self.bind_rays(e, u);
    }
    fn bind_rays(&self, e: &Encoder, u: &Uniforms) {
        let mut sizes = [self.block_count as u32 * 16, 0, 0];
        if let Some((_, accel)) = self.rt.as_ref().filter(|_| u.optics[0] > 0.5) {
            let quad = u.flap[3] > 0.5;
            let arc49 = u.seat[2] < -5.0;
            accel.bind_for(e, quad, arc49);
            sizes = accel.sizes_for(self.block_count, quad, arc49);
        }
        // Naga's buffer size table follows the original runtime array declarations.
        e.set_fragment_bytes(20, 12, sizes.as_ptr().cast());
        e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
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
            before.commit();
            before.wait_until_completed();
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
                settle.commit();
                settle.wait_until_completed();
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
            .filter(|_| v.rays && v.quality != 0 && !v.preview)
            // FleetFix R2: without its own BLAS this type takes the regular
            // raster library, quality 0 (the RT-off path); D/N/clear-dusk
            // RT libraries are then excluded by their hardware argument.
            .filter(|rt| rt_for_type(rt.1.traces(quad, arc49), quad, arc49));
        if session.is_some() {
            let failed = std::env::var_os("M217_FAIL49").is_some();
            assert_eq!(hardware.is_some(), !(failed && arc49));
            eprintln!("217 {} quad={} arc49={} hardware={}", if measured {"frame"} else {"warm"},quad,arc49,hardware.is_some());
        }
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);
        let quality = if v.preview || v.quality == 0 {
            -1
        } else {
            i8::from(hardware.is_some())
        };
        let mut u = frame::make(v.vp, eye, &s, session, t.size, time, quality, v.camera);
        // FleetFix R1: mesh, shader gate and BLAS from one source (the Session).
        if FLEET_SINGLE_SOURCE {
            frame::follow_session(&mut u, s.arc49, arc49);
        }
        if self.mist_test == MistTest::Clear {
            u.aero[0] = 0.;
            u.pulse = [0.; 4];
        }
        u.canopy_origin[0] = self.block_count as f32;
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
            send(e, &u);
            self.inputs.bind(e);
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
        send(e, &u);
        self.inputs.bind(e);
        triangle(e, &pipes.cloud, 3);
        e.end_encoding();
        if !map && direct {
            let e = pass(
                "Articulated aircraft sunlight",
                None,
                Some(self.jet_depth(&u)),
            );
            e.set_depth_stencil_state(&self.shade);
            send(e, &u);
            if let Some(solar) = &pipes.solar {
                self.bind_rays(e, &u);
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
                    m.casters.contains(&t.far.start)
                        && if DISTRICT_LIGHT_ONLY {
                            district_caster(&sides, t.center - s.p, t.radius)
                        } else {
                            visible(&sides, t)
                        }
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
                self.inputs.bind(e);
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
                self.leaves = Some(key);
            }
        }
        let mut sea =
            world::water::visible(&self.water, Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff)
                .peekable();
        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some();
        if self.planar_encoded {
            let rev = u.mirror();
            let sides = planes(Mat4::from_cols_array(&rev.vp));
            let e = pass(
                "Planar reflection",
                Some(&t.mirror),
                Some(&t.mirror_depth),
            );
            self.bind(e, &rev, t);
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
        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));
        self.bind(e, &u, t);
        e.set_fragment_texture(8, Some(&t.mirror));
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
        let town = if eligible_night {
            self.night_town.as_ref().unwrap_or(town)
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
        for (_, m) in &fine {
            m.draw(e, 0..m.cut);
        }
        e.set_render_pipeline_state(&pipes.sea);
        for i in sea {
            e.draw_indexed_primitives(
                TRI,
                i.len() as u64,
                MTLIndexType::UInt32,
                &self.grid,
                i.start as u64 * 4,
            );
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

/// ON8 B2 negative case (AN7, atlas150/01.z harbour group (0,1,-8)): Day,
/// visibility 3.5 km, same 192 m cell [4,-17], camera at 5600 m then 250 m.
#[test]
fn on8_district_casters_do_not_depend_on_the_camera() {
    let centre = Vec3::new(770.863, 34., -3316.382);
    let radius = 343.952;
    let cutoff: f32 = 3500. * 1.35;
    let mut picks = Vec::new();
    for h in [5600., 250.] {
        let p = Vec3::new(768., h, -3264.);
        let s = crate::session::Sample::map(p, 0.);
        let u = frame::make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
        let sides = planes(Mat4::from_cols_array(&u.district));
        let c = centre - p;
        // FleetFix/217 rule: light box AND camera range.
        let old = c.length_squared() <= (cutoff + radius).powi(2) && district_caster(&sides, c, radius);
        picks.push((([(p.x / 192.).round(), (p.z / 192.).round()]), old, district_caster(&sides, c, radius)));
    }
    // Same key, the old rule flips (stale cache hit), the new one does not.
    assert_eq!(picks[0].0, picks[1].0);
    assert_eq!((picks[0].1, picks[1].1), (false, true));
    assert_eq!((picks[0].2, picks[1].2), (true, true));
    // A tile outside the 4096 m light box is still dropped.
    let s = crate::session::Sample::map(Vec3::new(768., 250., -3264.), 0.);
    let u = frame::make(Mat4::IDENTITY, Vec3::ZERO, &s, None, [64, 64], TimeOfDay::Day, 1, 0);
    let sides = planes(Mat4::from_cols_array(&u.district));
    assert!(!district_caster(&sides, Vec3::new(9000., 0., 0.), radius));
}
