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

#[path = "leaf_hold.rs"]
pub(super) mod leaf_hold;
use leaf_hold::LeafHold;
#[path = "leaf_shared.rs"]
pub(super) mod leaf_shared;
#[path = "leaf_scissor.rs"]
pub(super) mod leaf_scissor;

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

/// Same-frame clear sunny daytime gate for K-family shared `< 4 m` tree body + shadow hub.
fn use_shared_low(time: TimeOfDay, v: &View, flight: bool, hw: bool, u: &Uniforms) -> bool {
    time == TimeOfDay::Day
        && use_daylight(time, v, flight, hw, u)
        && u.climate[0] == 0.
        && u.atmosphere[0] == 0.
}

/// Same-frame gate for M4 static city mirror tile culling: only clear day/dusk (0/1)
/// on Arc07 exterior chase view with hardware RT enabled and all distances intact.
/// Every other runtime case automatically stays on the original A submission path.
#[allow(clippy::too_many_arguments)]
fn use_mirror_taps(
    time: TimeOfDay,
    v: &View,
    flight: bool,
    hw: bool,
    arc49: bool,
    quad: bool,
    full_mirror: bool,
    u: &Uniforms,
) -> bool {
    use_daylight(time, v, flight, hw, u)
        && !arc49
        && !quad
        && !full_mirror
        && v.camera == 0
        && !time.look().strong_waves
        && u.climate[0] == 0.
        && u.atmosphere[0] == 0.
}

/// Per-frame clear-day RT Arc07 gate for ZHFM (Z scissor + M4 mirror + existing HFM library 52).
/// Outside clear sunny day RT Arc07, or if library 52 / M4 banks are unavailable or S/K hold
/// is active, atomically falls back to Original A (never library 53, never partial Z/M/HF).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct ZhfmGate {
    use_rival: bool,
    allow_mirror: bool,
    allow_scissor: bool,
    refused: bool,
}

fn zhfm_gate(
    clear_day: bool,
    mirror_eligible: bool,
    specialized: bool,
    clear_dusk: bool,
    rival_ready: bool,
    banks_ready: bool,
    hold_none: bool,
) -> ZhfmGate {
    if clear_day
        && mirror_eligible
        && specialized
        && !clear_dusk
        && rival_ready
        && banks_ready
        && hold_none
    {
        ZhfmGate {
            use_rival: true,
            allow_mirror: true,
            allow_scissor: true,
            refused: false,
        }
    } else {
        ZhfmGate {
            use_rival: false,
            allow_mirror: false,
            allow_scissor: false,
            refused: true,
        }
    }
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

#[test]
fn mirror_taps_only_on_clear_day_or_dusk_arc07_with_rt() {
    use bytemuck::Zeroable;
    let mut u = Uniforms::zeroed();
    let mut v = View {
        pose: crate::session::Sample::map(Vec3::ZERO, 1.),
        eye: Vec3::ZERO,
        vp: Mat4::IDENTITY,
        quality: 1,
        period: 0,
        preview: false,
        rays: true,
        map: false,
        camera: 0,
    };
    u.optics[0] = 1.;
    for t in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        u.sun = t.sun().extend(t.look().intensity).to_array();
        u.canopy_origin[3] = t.look().bits() as f32;
        let ok = matches!(t, TimeOfDay::Day | TimeOfDay::Dusk);
        assert_eq!(use_mirror_taps(t, &v, true, true, false, false, false, &u), ok);
        assert!(!use_mirror_taps(t, &v, true, true, true, false, false, &u));
        assert!(!use_mirror_taps(t, &v, true, true, false, true, false, &u));
        assert!(!use_mirror_taps(t, &v, true, true, false, false, true, &u));
        assert!(!use_mirror_taps(t, &v, false, true, false, false, false, &u));
        assert!(!use_mirror_taps(t, &v, true, false, false, false, false, &u));
        assert!(!use_mirror_taps(t, &v, true, true, false, false, false, &u.mirror()));
        for (weather, range) in [(1., 0.), (2., 0.), (0., 16000.), (0., f32::NAN)] {
            let mut wet = u;
            wet.climate[0] = weather;
            wet.atmosphere[0] = range;
            assert!(!use_mirror_taps(t, &v, true, true, false, false, false, &wet));
        }
        v.rays = false;
        assert!(!use_mirror_taps(t, &v, true, true, false, false, false, &u));
        v.rays = true;
        v.camera = 7;
        assert!(!use_mirror_taps(t, &v, true, true, false, false, false, &u));
        v.camera = 0;
        v.quality = 0;
        assert!(!use_mirror_taps(t, &v, true, true, false, false, false, &u));
        v.quality = 1;
    }
}

#[test]
fn zhfm_gate_only_allows_clear_day_rt_arc07_with_library_52_and_atomic_fallback() {
    use bytemuck::Zeroable;
    let mut u = Uniforms::zeroed();
    let mut v = View {
        pose: crate::session::Sample::map(Vec3::ZERO, 1.),
        eye: Vec3::ZERO,
        vp: Mat4::IDENTITY,
        quality: 1,
        period: 0,
        preview: false,
        rays: true,
        map: false,
        camera: 0,
    };
    u.optics[0] = 1.;
    let active = ZhfmGate { use_rival: true, allow_mirror: true, allow_scissor: true, refused: false };
    let fallback = ZhfmGate { use_rival: false, allow_mirror: false, allow_scissor: false, refused: true };
    assert_eq!(super::phase242::number(super::pick240::Pick::Hf, false), 52);
    for t in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        u.sun = t.sun().extend(t.look().intensity).to_array();
        u.canopy_origin[3] = t.look().bits() as f32;
        let spec = use_daylight(t, &v, true, true, &u);
        let dusk = use_clear_dusk(spec, t, &u);
        let cday = use_shared_low(t, &v, true, true, &u);
        let melig = use_mirror_taps(t, &v, true, true, false, false, false, &u);
        let got = zhfm_gate(cday, melig, spec, dusk, true, true, true);
        assert_eq!(got, if t == TimeOfDay::Day { active } else { fallback });
    }
    // Reject arc49, drone, full_mirror, map, no-hw, preview, rain/fog, cockpit, eco on Day.
    let t = TimeOfDay::Day;
    u.sun = t.sun().extend(t.look().intensity).to_array();
    u.canopy_origin[3] = t.look().bits() as f32;
    let eval = |v: &View, u: &Uniforms, flight: bool, hw: bool, arc49: bool, quad: bool, full_m: bool| {
        let spec = use_daylight(t, v, flight, hw, u);
        let dusk = use_clear_dusk(spec, t, u);
        let cday = use_shared_low(t, v, flight, hw, u);
        let melig = use_mirror_taps(t, v, flight, hw, arc49, quad, full_m, u);
        zhfm_gate(cday, melig, spec, dusk, true, true, true)
    };
    assert_eq!(eval(&v, &u, true, true, false, false, false), active);
    for (flight, hw, arc49, quad, full_m) in [
        (false, true, false, false, false),
        (true, false, false, false, false),
        (true, true, true, false, false),
        (true, true, false, true, false),
        (true, true, false, false, true),
    ] {
        assert_eq!(eval(&v, &u, flight, hw, arc49, quad, full_m), fallback);
    }
    assert_eq!(eval(&v, &u.mirror(), true, true, false, false, false), fallback);
    for (weather, range) in [(1., 0.), (2., 0.), (0., 16000.), (0., f32::NAN)] {
        let mut wet = u;
        wet.climate[0] = weather;
        wet.atmosphere[0] = range;
        assert_eq!(eval(&v, &wet, true, true, false, false, false), fallback);
    }
    v.rays = false;
    assert_eq!(eval(&v, &u, true, true, false, false, false), fallback);
    v.rays = true;
    v.camera = 7;
    assert_eq!(eval(&v, &u, true, true, false, false, false), fallback);
    v.camera = 0;
    v.preview = true;
    assert_eq!(eval(&v, &u, true, true, false, false, false), fallback);
    v.preview = false;
    v.map = true;
    assert_eq!(eval(&v, &u, true, true, false, false, false), fallback);
    v.map = false;
    for q in [0, 2] {
        v.quality = q;
        assert_eq!(eval(&v, &u, true, true, false, false, false), fallback);
    }
    // Exhaustive 128-state table: only exact valid clear-day state activates; all others atomically fall back.
    for mask in 0u8..128 {
        let b = |k: u8| (mask >> k) & 1 == 1;
        let got = zhfm_gate(b(0), b(1), b(2), b(3), b(4), b(5), b(6));
        let ok = b(0) && b(1) && b(2) && !b(3) && b(4) && b(5) && b(6);
        assert_eq!(got, if ok { active } else { fallback }, "mask {mask:07b}");
    }
}

#[test]
fn shared_low_only_on_clear_day_with_rt() {
    use bytemuck::Zeroable;
    let mut u = Uniforms::zeroed();
    let mut v = View {
        pose: crate::session::Sample::map(Vec3::ZERO, 1.),
        eye: Vec3::ZERO,
        vp: Mat4::IDENTITY,
        quality: 1,
        period: 0,
        preview: false,
        rays: true,
        map: false,
        camera: 0,
    };
    u.optics[0] = 1.;
    for t in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        u.sun = t.sun().extend(t.look().intensity).to_array();
        u.canopy_origin[3] = t.look().bits() as f32;
        assert_eq!(use_shared_low(t, &v, true, true, &u), t == TimeOfDay::Day);
        assert!(!use_shared_low(t, &v, false, true, &u));
        assert!(!use_shared_low(t, &v, true, false, &u));
        assert!(!use_shared_low(t, &v, true, true, &u.mirror()));
        for (weather, range) in [(1., 0.), (2., 0.), (0., 16000.), (0., f32::NAN)] {
            let mut wet = u;
            wet.climate[0] = weather;
            wet.atmosphere[0] = range;
            assert!(!use_shared_low(t, &v, true, true, &wet));
        }
        v.rays = false;
        assert!(!use_shared_low(t, &v, true, true, &u));
        v.rays = true;
        v.quality = 0;
        assert!(!use_shared_low(t, &v, true, true, &u));
        v.quality = 1;
        v.map = true;
        assert!(!use_shared_low(t, &v, true, true, &u));
        v.map = false;
        v.preview = true;
        assert!(!use_shared_low(t, &v, true, true, &u));
        v.preview = false;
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
type LeafTiles = [u64; world::TILE_COUNT.div_ceil(64)];
#[derive(PartialEq)]
struct LeafKey {
    center: [f32; 4],
    // Day flight thins low plants from here instead of the centre.
    hub: Option<Vec3>,
    // K-family: body and shadow both thin `< 4 m` plants from `hub` with MARGIN.
    shared_low: bool,
    specialized: bool,
    clear: bool,
    time: TimeOfDay,
    tiles: LeafTiles,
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
    pub(super) planar_encoded: bool,
    cover: super::mirror_crop::Cover,
    /// 239, only if the switch was on at load.
    banks: Option<super::mirror_crop::Cover>,
    rects: Vec<[f32; 4]>,
    leaves: Option<LeafKey>,
    // Outlives `leaves`: a forced redraw must reproduce the same map.
    // None after any frame that did not use it.
    leaf_hold: Option<LeafHold>,
    leaf_tiles: Option<LeafTiles>,
    // Saved before each measured frame so `cancel_uploads` keeps retry idempotence.
    prev_leaf_hold: Option<LeafHold>,
    prev_leaf_tiles: Option<LeafTiles>,
    leaf_scissor: leaf_scissor::State,
    prev_leaf_scissor: leaf_scissor::State,
    low_avenues: Option<[Vec3; 2]>,
    /// K-family arms only: low street plants and the two shared-hub pipelines.
    low_street: Vec<[f32; 4]>,
    shared_low: Option<[RenderPipelineState; 2]>,
    // Held only until the first draw. iOS uses its presentation queue.
    first_city: Option<CommandQueue>,
    raster: Programs,
    rt: Option<(Programs, Trace)>,
    daylight: Option<Programs>,
    // What was compiled for day and clear dusk, not what was asked for.
    picks: [super::pick240::Pick; 2],
    // Second set of a trial beside the two A libraries, None otherwise.
    rival: Option<super::phase242::Rival>,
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
    vessels: Vec<world::vessels::Vessel>,
    vessel_depth: Texture,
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
        for depth in [&self.shadow, &self.district, &self.foliage, &self.vessel_depth].into_iter().chain(self.landing_depth.iter()) {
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
        // Always A. Another arm is built beside it, see phase242.rs.
        let asked = super::pick240::Pick::A;
        let mut picks = [super::pick240::Pick::A; 2];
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
        let low_avenues = leaf_hold::low_bounds(&city.street_trees);
        let low_street = if super::rt240::shared_low() {
            leaf_shared::list(&city.street_trees)
        } else {
            Vec::new()
        };
        let mut blocks = city.reflection_grid();
        let block_count = blocks.len();
        let vessels = std::mem::take(&mut city.vessels);
        let vessel_side = world::vessels::side(vessels.len());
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
        let ridge = world::lighting::horizon::build(heights, bake);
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
            let result = objc::rc::autoreleasepool(|| super::pick240::load(d, asked, false));
            match result {
                Ok((library, got)) => {
                    picks[0] = got;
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
            match objc::rc::autoreleasepool(|| super::pick240::load(d, asked, true)) {
                Ok((programs, got)) => {
                    picks[1] = got;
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
        // Both sets live as long as the scene. Nothing compiles during the flight, and
        // ordinary launches build no second set.
        let rival = daylight.as_ref().and(clear_dusk.as_ref()).and_then(|_| super::rt240::second())
            .and_then(|asked| super::phase242::Rival::build(d, asked));
        // K-family arms only. On compile failure, fall back atomically to A (never S) and flag refused242.
        let shared_low = daylight.as_ref().filter(|_| super::rt240::shared_low()).and_then(|_| {
            match objc::rc::autoreleasepool(|| Programs::shared_low(d)) {
                Ok(pipes) => {
                    eprintln!("Duo240 shared low hub ready");
                    Some(pipes)
                }
                Err(e) => {
                    eprintln!("Duo240 shared low hub REJECTED, falling back to A: {e}");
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
            proof218: super::lab218::arm().sea().then(||sea_proof::Relief::new(heights)),
            experiment218: Default::default(),
            planar_encoded: false,
            cover: super::mirror_crop::Cover::new(heights),
            banks: super::rt240::mirror().then(|| super::mirror_crop::Cover::banks(heights)).flatten(),
            rects: Vec::new(),
            raster,
            rt,
            daylight,
            picks,
            rival,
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
            foliage: texture(d, [3072; 2], DEPTH, false).ok_or("foliage depth")?,
            shadow: texture(d, [512; 2], DEPTH, false).ok_or("jet depth")?,
            // Low sun stretches only the vertical texel axis on the runway.
            // Allocation failure retains the normal flight target.
            landing_depth: texture(d, [512, 1536], DEPTH, false),
            district: texture(d, [4096; 2], DEPTH, false).ok_or("district depth")?,
            vessels,
            vessel_depth: texture(d, [vessel_side; 2], DEPTH, false).ok_or("vessel depth")?,
            cell: None,
            leaves: None,
            leaf_hold: None,
            leaf_tiles: None,
            prev_leaf_hold: None,
            prev_leaf_tiles: None,
            leaf_scissor: leaf_scissor::State::default(),
            prev_leaf_scissor: leaf_scissor::State::default(),
            low_avenues,
            low_street,
            shared_low,
            first_city: Some(q.to_owned()),
        })
    }
    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {
        self.car_upload.cancel(cmd);
        self.effects.cancel_uploads(cmd);
        self.leaf_hold = self.prev_leaf_hold;
        self.leaf_tiles = self.prev_leaf_tiles;
        self.leaf_scissor = self.prev_leaf_scissor;
    }
    pub fn invalidate_shadows(&mut self) {
        self.cell = None;
        self.leaves = None;
        self.leaf_scissor = leaf_scissor::State::default();
    }
    pub fn supports_rt(&self) -> bool {
        self.rt.is_some()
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
            (13, &self.vessel_depth),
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
            let arc49 = false;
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
                for depth in [&self.shadow, &self.district, &self.foliage, &self.vessel_depth]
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
        if super::rt240::enabled() {super::rt240::clear();}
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
        let specialized = self.daylight.is_some() && use_daylight(time, v, !map, hardware.is_some(), &u);
        let pipes = self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes);
        let clear = self.clear_dusk.is_some() && use_clear_dusk(specialized, time, &u);
        let pipes = self.clear_dusk.as_ref().filter(|_| clear).unwrap_or(pipes);
        // `specialized` and `clear` do not depend on the library. The uniforms, LeafHold and the
        // foliage key below are therefore the same for both, and a swap redraws nothing.
        let wanted242 = super::rt240::candidate();
        if measured {
            self.prev_leaf_hold = self.leaf_hold;
            self.prev_leaf_tiles = self.leaf_tiles;
            self.prev_leaf_scissor = self.leaf_scissor;
        }
        let clear_day = use_shared_low(time, v, !map, hardware.is_some(), &u);
        let shadow_day = time == TimeOfDay::Day
            && direct
            && quality >= 0
            && !map
            && !v.map
            && Vec3::from_slice(&u.sun) == time.sun();
        let mirror_eligible = use_mirror_taps(
            time,
            v,
            !map,
            hardware.is_some(),
            arc49,
            quad,
            self.full_mirror,
            &u,
        );
        // Single coherent decision for K / M / F and their intersections (KM, KFM, KFRM).
        // When K is off, behavior matches lab244 identically. When K is on and any required
        // component is abnormal/unavailable, reject atomically back to OriginalA (never S).
        let blend = leaf_shared::select_blend(leaf_shared::BlendInput {
            want_k: super::rt240::shared_low(),
            want_s: super::rt240::shadow(),
            want_m: super::rt240::mirror(),
            want_f: wanted242,
            clear_day,
            shadow_day,
            mirror_eligible,
            specialized,
            clear_dusk: clear,
            k_pipes_ready: self.shared_low.is_some(),
            f_rival_ready: self.rival.is_some(),
            m_banks_ready: self.banks.is_some(),
        });
        let zhfm = super::rt240::scissor_day_only().then(|| {
            zhfm_gate(
                clear_day,
                mirror_eligible,
                specialized,
                clear,
                self.rival.is_some(),
                self.banks.is_some(),
                blend.foliage == leaf_shared::FoliageMode::OriginalA,
            )
        });
        let use_rival = zhfm.map_or(blend.use_rival, |g| g.use_rival);
        let allow_mirror = zhfm.map_or(blend.allow_mirror, |g| g.allow_mirror);
        let pipes = self.rival.as_ref().filter(|_| use_rival)
            .map_or(pipes, |r| r.pipes(if zhfm.is_some() { false } else { clear }));
        let asked242 = if zhfm.is_some() {
            (time == TimeOfDay::Day).then(|| super::phase242::number(super::rt240::asked(), false))
        } else {
            matches!(time, TimeOfDay::Day | TimeOfDay::Dusk).then(||
                super::phase242::number(super::rt240::asked(), use_clear_dusk(true, time, &u)))
        };
        if clear {
            // Still 1 m per texel. Even on the snap boundary all receivers
            // plus a filter margin fit in the light plane (60+1240+2 < 1536).
            u.leaf_center = frame::leaf_center(time.sun(), absolute, 120.);
        }
        let use_shared = blend.foliage == leaf_shared::FoliageMode::SharedK;
        let mut next_leaf_tiles: Option<LeafTiles> = None;
        let hold = match blend.foliage {
            leaf_shared::FoliageMode::SharedK => {
                let sides = planes(v.vp);
                Some(LeafHold::shared(
                    self.leaf_hold,
                    time.sun(),
                    absolute,
                    |h| {
                        let mut tiles = [0; world::TILE_COUNT.div_ceil(64)];
                        for tile in &self.land.tiles {
                            if h.reaches(tile.center, tile.radius)
                                && self.stream.active.get(&tile.id).is_some_and(Geometry::has_trees)
                            {
                                tiles[tile.id / 64] |= 1 << (tile.id % 64);
                            }
                        }
                        let changed = self.leaf_tiles.is_some_and(|prev| prev != tiles);
                        next_leaf_tiles = Some(tiles);
                        changed
                    },
                    |hub| {
                        self.low_avenues
                            .iter()
                            .chain(self.stream.active.values().filter_map(|g| g.low.as_ref()))
                            .all(|b| leaf_hold::same(b, absolute, hub, leaf_shared::MARGIN))
                    },
                    |old, new| {
                        let street = self.low_avenues.iter().map(|b| (b, self.low_street.as_slice()));
                        let tiles = self.stream.active.values().filter_map(|g| {
                            g.low.as_ref().map(|b| (b, g.low_plants.as_slice()))
                        });
                        leaf_shared::crowd(street.chain(tiles), old, new, |p| {
                            leaf_shared::sees(&sides, time.sun(), s.p, p)
                        })
                    },
                ))
            }
            leaf_shared::FoliageMode::ShadowS => Some(LeafHold::follow(
                self.leaf_hold,
                time.sun(),
                absolute,
                |hub| {
                    self.low_avenues
                        .iter()
                        .chain(self.stream.active.values().filter_map(|g| g.low.as_ref()))
                        .all(|b| leaf_hold::unaffected(b, absolute, hub))
                },
            )),
            leaf_shared::FoliageMode::OriginalA => None,
        };
        // Also with None: the switch, map, preview, fallback to A or another period end
        // the history, so a later run at this place starts like the first one.
        self.leaf_hold = hold;
        self.leaf_tiles = next_leaf_tiles;
        if let Some(h) = &hold {
            u.leaf_center = h.uniform();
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
        // Use the same wave phase and camera as the settlement pass.
        // The mapping and geometry belong to this scene, not a global cache.
        if direct && !self.vessels.is_empty() {
            let e = pass("Vessel depth", None, Some(&self.vessel_depth));
            e.set_depth_stencil_state(&self.shade);
            send(e, &u);
            self.inputs.bind(e);
            // The generated vertex entry reads the runtime-sized blocks array.
            // A depth-only pass has no fragment table and no RT buffers.
            let sizes = [self.block_count as u32 * 16, 0, 0];
            e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
            e.set_render_pipeline_state(self.raster.vessel.as_ref().expect("raster vessel pipeline"));
            for (slot, ship) in self.vessels.iter().enumerate() {
                let [x, y, w] = world::vessels::tile(slot, self.vessels.len());
                e.set_scissor_rect(MTLScissorRect {
                    x: x.into(), y: y.into(), width: w.into(), height: w.into(),
                });
                self.city[0].draw_vessel(e, ship.indices.clone(), slot as u64);
            }
            e.end_encoding();
        }
        let cell = ([(absolute.x / 192.).round(), (absolute.z / 192.).round()], time);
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
                    // Offscreen and fog-hidden buildings still cast into view.
                    // Cache membership depends on the light cell and time only.
                    m.casters.contains(&t.far.start) && sides.iter().all(|side|
                        side.dot((t.center - s.p).extend(1.)) >= -t.radius)
                });
            }
            e.end_encoding();
            self.cell = Some(cell);
        }
        let z_want = super::rt240::scissor();
        if direct && quality >= 0 {
            let mut key = LeafKey {
                center: u.leaf_center,
                hub: hold.as_ref().map(|h| h.hub),
                shared_low: hold.is_some() && use_shared,
                specialized,
                clear,
                time,
                tiles: next_leaf_tiles.unwrap_or([0; world::TILE_COUNT.div_ceil(64)]),
            };
            if next_leaf_tiles.is_none() {
                for tile in &self.land.tiles {
                    if hold.as_ref().map_or_else(
                        || tile.center.distance_squared(absolute) <= (tile.radius + 2060.).powi(2),
                        |h| h.reaches(tile.center, tile.radius),
                    )
                        && self.stream.active.get(&tile.id)
                            .is_some_and(|g| (!clear && hold.is_none()) || g.has_trees())
                    {
                        key.mark(tile.id);
                    }
                }
            }
            let scissor_active = z_want && hold.is_none() && zhfm.is_none_or(|g| g.allow_scissor);
            if !scissor_active && self.leaf_scissor.valid.is_some() {
                if self.leaf_scissor.valid != Some(leaf_scissor::Rect::FULL) {
                    self.leaves = None;
                }
                self.leaf_scissor = leaf_scissor::State::default();
            }
            if super::rt240::force() && hold.is_some() {self.leaves = None;}
            let mut z_need = leaf_scissor::Rect::EMPTY;
            let mut z_key_hit = false;
            let scissor_draw = if scissor_active {
                z_need = leaf_scissor::required_rect(v.vp, eye, absolute, time.sun(), u.leaf_center);
                z_key_hit = self.leaves.as_ref() == Some(&key);
                self.leaf_scissor.plan(z_need, z_key_hit, clear, super::rt240::scissor_force())
            } else if self.leaves.as_ref() != Some(&key) {
                Some(leaf_scissor::Rect::FULL)
            } else {
                None
            };
            let mut z_submitted_area = 0u32;
            let mut z_mtl_bad = false;
            if let Some(draw_rect) = scissor_draw {
                let e = pass("Foliage sunlight", None, Some(&self.foliage));
                if measured && super::rt240::enabled() {
                    super::rt240::redrawn();
                }
                e.set_depth_stencil_state(&self.shade);
                if let Some(h) = &hold {
                    // leaf_vs alone reads this copy. Receivers keep `u`.
                    let mut cast = u;
                    cast.leaf_center[3] = if use_shared { leaf_shared::MARGIN } else { 1. };
                    cast.eye = h.hub.extend(u.eye[3]).to_array();
                    send(e, &cast);
                    // No receiver looks beyond this square, see leaf_hold.rs.
                    let edge = u64::from(leaf_hold::SIDE / 2 - leaf_hold::HALF);
                    let side = u64::from(2 * leaf_hold::HALF);
                    e.set_scissor_rect(MTLScissorRect { x: edge, y: edge, width: side, height: side });
                } else {
                    send(e, &u);
                    if scissor_active {
                        let mtl = draw_rect.to_mtl();
                        let side = u64::from(leaf_scissor::SIDE);
                        z_mtl_bad = mtl.width == 0
                            || mtl.height == 0
                            || mtl.x.saturating_add(mtl.width) > side
                            || mtl.y.saturating_add(mtl.height) > side;
                        z_submitted_area = mtl.width.saturating_mul(mtl.height).min(u64::from(u32::MAX)) as u32;
                        e.set_scissor_rect(mtl);
                    }
                }
                self.inputs.bind(e);
                e.set_render_pipeline_state(match self.shared_low.as_ref().filter(|_| use_shared) {
                    Some([_, leaves]) if hold.is_some() => leaves,
                    _ => &pipes.foliage,
                });
                if let Some(a) = &self.avenues {
                    e.set_vertex_buffer(0, Some(a), 0);
                    e.draw_primitives_instanced(TRI, 0, 12, a.length() / 44);
                }
                for tile in &self.land.tiles {
                    // Keep every original caster, including refined shoreline and off-screen trees.
                    if key.contains(tile.id) {
                        self.stream.active[&tile.id].shadow_grove(e);
                    }
                }
                e.end_encoding();
                self.leaves = Some(key);
                if scissor_active {
                    self.leaf_scissor.valid = Some(draw_rect);
                }
            }
            if measured && z_want && super::rt240::enabled() {
                use super::rt240::ZMode;
                let full_area = leaf_scissor::SIDE * leaf_scissor::SIDE;
                let (used, mode, area, bad) = if !scissor_active {
                    (false, ZMode::Off, 0, true)
                } else if let Some(draw_rect) = scissor_draw {
                    let is_full = draw_rect == leaf_scissor::Rect::FULL;
                    let rect_bad = z_mtl_bad
                        || draw_rect.is_empty()
                        || draw_rect.x1 > leaf_scissor::SIDE
                        || draw_rect.y1 > leaf_scissor::SIDE
                        || !draw_rect.contains(z_need)
                        || (is_full && z_submitted_area != full_area)
                        || (!is_full && (z_submitted_area == 0 || z_submitted_area >= full_area));
                    let mode = if is_full { ZMode::FullFallback } else { ZMode::Clipped };
                    (true, mode, z_submitted_area, rect_bad)
                } else if z_need.is_empty() {
                    (true, ZMode::NoUpdate, 0, false)
                } else {
                    let hit_bad = super::rt240::scissor_force()
                        || !z_key_hit
                        || !self.leaf_scissor.valid.is_some_and(|valid| valid.contains(z_need));
                    (true, ZMode::CacheHit, 0, hit_bad)
                };
                super::rt240::scissor_receipt(used, mode, area, bad);
            }
        } else if measured && z_want && super::rt240::enabled() {
            super::rt240::scissor_receipt(
                false,
                super::rt240::ZMode::NoUpdate,
                0,
                zhfm.is_some_and(|g| g.refused),
            );
        }
        let mut sea =
            world::water::visible(&self.water, Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff)
                .peekable();
        // Match the tested 217 SEA guard. Never infer lake visibility from the planar pass.
        self.experiment218 = super::lab218::Stats::default();
        self.experiment218.library = if self.rt.as_ref().is_some_and(|(p,_)|std::ptr::eq(p,pipes)) {1}
            else if self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {2+self.picks[0].code()}
            else if self.clear_dusk.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {3+self.picks[1].code()} else {0};
        #[cfg(any(target_os = "ios", test))]
        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }
        let rival242 = self.rival.as_ref().and_then(|r| r.number(pipes));
        if let Some(n) = rival242 { self.experiment218.library = n; }
        self.experiment218.use242 = super::phase242::Use::new(
            asked242, self.experiment218.library, wanted242, rival242.is_some());
        if blend.refused || zhfm.is_some_and(|g| g.refused) {
            self.experiment218.use242.refused = true;
        }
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
            e.set_depth_stencil_state(&self.opaque);
            // M4: mirror pre-mask always uses original A's cover.mask verbatim.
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
            // M4: decide static city tile submission from same-frame evidence only,
            // gated to clear day/dusk (0/1) Arc07 hardware-RT test routes. Every
            // other case falls back to the original submission path automatically.
            let mut taps = self
                .banks
                .as_ref()
                .filter(|_| {
                    allow_mirror
                        // Never leave M active after an unavailable F/K or a library mismatch.
                        && !self.experiment218.use242.refused
                })
                .and_then(|c| {
                    c.taps(
                        v.vp,
                        eye,
                        absolute,
                        Mat4::from_cols_array(&rev.vp),
                        s.p,
                        night,
                        time.look().strong_waves,
                        mirror_size(t.size),
                        cutoff,
                    )
                });
            if taps.is_some() && measured && super::rt240::enabled() {
                super::rt240::mirror_used();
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
                let (mut total240,mut skipped240) = (0u64,0u64);
                reflected_runs(
                    m,
                    e,
                    &m.scenery,
                    &m.above_water.scenery,
                    opaque,
                    clipped,
                    |t| {
                        if !visible(&sides,t) || !range(t,0.18) {return false;}
                        let count=t.far.len() as u64 / 3;
                        total240+=count;
                        let cut=taps.as_mut().is_some_and(|k|m.static_box(t).is_some_and(|b| k.unread(b)));
                        if cut {skipped240+=count;}
                        !cut
                    },
                );
                if measured && super::rt240::enabled() {super::rt240::reflect(total240,skipped240);}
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
        if super::lab218::arm().city() && !v.preview && !v.map && !map && v.vp.is_finite() {
            let [near,far]=super::lab218::depth_planes(v.vp);
            let p6=[clip[0],clip[1],clip[2],clip[3],near,far];
            let stats=&mut self.experiment218;
            // Count conservative candidates only. All drawing, including
            // index bundling and primitive order, uses the baseline loop.
            for m in &self.city {
                for (i,tile) in m.scenery.iter().enumerate() {
                    if !visible(&clip,tile) || !range(tile,detail) { continue; }
                    stats.batches+=1;
                    stats.selected+=tile.far.len() as u64 / 3;
                    if m.occ.len()==m.scenery.len() && super::lab218::reject(&m.occ[i],s.p,&p6) {
                        stats.rejected+=1;
                        stats.triangles+=tile.far.len() as u64 / 3;
                    }
                }
            }
        }
        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            let mut main240=0u64;
            subset(m,e,&m.scenery,|t|{
                let take=visible(&clip,t)&&range(t,detail);
                if take {main240+=t.far.len() as u64/3;}
                take
            });
            if measured && super::rt240::enabled() {super::rt240::main_pass(main240);}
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
        // K-family (clear day only): vertex stage uses the exact hub + margin of this frame's
        // foliage map. Fragment stage keeps `u` so tree_fs samples leafDepth with map centre.
        let shared = self.shared_low.as_ref().filter(|_| use_shared).zip(hold.as_ref());
        if let Some(([plants, _], h)) = shared {
            let mut body = u;
            body.leaf_center = h.hub.extend(leaf_shared::MARGIN).to_array();
            let data = bytemuck::bytes_of(&body);
            e.set_vertex_bytes(1, data.len() as u64, data.as_ptr().cast());
            e.set_render_pipeline_state(plants);
            if measured && super::rt240::enabled() {
                super::rt240::shared_used();
            }
        } else {
            e.set_render_pipeline_state(&pipes.grove);
        }
        if let Some(a) = &self.avenues {
            e.set_vertex_buffer(0, Some(a), 0);
            e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44);
        }
        for (tile, m) in fine {
            m.grove(e, tile, absolute, if shared.is_some() { leaf_shared::FARTHER } else { 0. });
        }
        if shared.is_some() {
            let data = bytemuck::bytes_of(&u);
            e.set_vertex_bytes(1, data.len() as u64, data.as_ptr().cast());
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
